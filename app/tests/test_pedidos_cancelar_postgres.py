"""Cancelación atómica de pedidos con PostgreSQL aislado."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock
from time import monotonic, sleep
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import event, text
from sqlalchemy.exc import SQLAlchemyError

from app.main import app
from app.schemas.pedido import PedidoUpdateEstado
from app.schemas.variante import MAX_STOCK
from app.services.pedido_service import cambiar_estado_pedido
from app.tests import test_http_postgres as infrastructure


class CancelOrderPostgresTests(infrastructure.PostgresHttpTests):
    def prepare_order(self):
        customer=self.customer()
        variants=[]
        with self.engine.begin() as conn:
            for name in ('Zapatilla Sol','Bota Luna'):
                product=conn.scalar(text('INSERT INTO productos(nombre,precio) VALUES (:n,49.90) RETURNING id'),{'n':name})
                variants.append(conn.scalar(text("INSERT INTO variantes(producto_id,talla,color,stock) "
                    "VALUES (:p,'38','negro',5) RETURNING id"),{'p':product}))
        payload={'cliente_id':customer,'detalles':[
            {'variante_id':variants[0],'cantidad':2},{'variante_id':variants[1],'cantidad':1}]}
        response=self.client.post('/pedidos/',json=payload)
        self.assertEqual(response.status_code,201)
        return response.json(),variants,payload

    def stocks(self):
        with self.engine.connect() as conn:
            return conn.execute(text('SELECT stock FROM variantes ORDER BY id')).scalars().all()

    def history(self):
        with self.engine.connect() as conn:
            return (conn.execute(text('SELECT id,cliente_id,fecha_creacion FROM pedidos ORDER BY id')).all(),
                    conn.execute(text('SELECT * FROM detalles_pedido ORDER BY id')).all())

    def state(self,order):
        with self.engine.connect() as conn:
            return conn.scalar(text('SELECT estado FROM pedidos WHERE id=:id'),{'id':order['id']})

    def cancel(self,order):
        return self.client.patch(f"/pedidos/{order['id']}/estado",json={'estado':'cancelado'})

    def test_multiple_lines_repetition_inactive_records_and_historical_prices(self):
        order,variants,payload=self.prepare_order()
        before=self.history()
        with self.engine.begin() as conn:
            conn.execute(text('UPDATE productos SET precio=99.99,activo=false'))
            conn.execute(text('UPDATE variantes SET activo=false'))
            conn.execute(text('UPDATE clientes SET activo=false'))
        for _ in range(2):
            response=self.cancel(order)
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.json(),dict(order,estado='cancelado'))
            self.assertEqual(self.stocks(),[5,5])
            self.assertEqual(self.history(),before)
        with self.engine.connect() as conn:
            self.assertEqual(conn.scalar(text('SELECT count(*) FROM variantes WHERE activo')),0)
        self.assertEqual(self.state(order),'cancelado')

    def test_overflow_in_last_variant_rolls_back_the_whole_cancellation(self):
        order,variants,payload=self.prepare_order()
        with self.engine.begin() as conn:
            conn.execute(text('UPDATE variantes SET stock=:s WHERE id=:id'),{'s':MAX_STOCK,'id':variants[1]})
        before=self.history()
        response=self.cancel(order)
        self.assertEqual(response.status_code,409)
        self.assertEqual(self.state(order),'pendiente')
        self.assertEqual(self.stocks(),[3,MAX_STOCK])
        self.assertEqual(self.history(),before)

    def test_commit_failure_rolls_back_state_and_all_returned_units(self):
        order,variants,payload=self.prepare_order()
        before=self.history()
        with self.factory() as session:
            with patch.object(session,'commit',side_effect=SQLAlchemyError('fallo ficticio')):
                with self.assertRaises(SQLAlchemyError):
                    cambiar_estado_pedido(session,order['id'],PedidoUpdateEstado(estado='cancelado'))
        self.assertEqual(self.state(order),'pendiente')
        self.assertEqual(self.stocks(),[3,4])
        self.assertEqual(self.history(),before)

    def test_completed_order_cannot_be_cancelled(self):
        order,variants,payload=self.prepare_order()
        completed=self.client.patch(f"/pedidos/{order['id']}/estado",json={'estado':'completado'})
        self.assertEqual(completed.status_code,200)
        self.assertEqual(self.cancel(order).status_code,409)
        self.assertEqual(self.state(order),'completado')
        self.assertEqual(self.stocks(),[3,4])

    def test_missing_order_is_404(self):
        response=self.client.patch('/pedidos/999999/estado',json={'estado':'cancelado'})
        self.assertEqual(response.status_code,404)

    def concurrent_requests(self,table,row_id,requests):
        barrier=Barrier(3)
        guard=Lock()
        pids=[]
        column='pedidos.estado' if table=='pedidos' else 'variantes.stock'

        def capture(conn,cursor,statement,parameters,context,executemany):
            if 'FOR UPDATE' in statement.upper() and column in statement:
                with guard:
                    pids.append(conn.connection.driver_connection.info.backend_pid)

        def timeouts(dialect,conn_rec,cargs,cparams):
            cparams['options']=cparams.get('options','')+' -c lock_timeout=8000 -c statement_timeout=10000'

        def request(method,path,body):
            with TestClient(app,raise_server_exceptions=False) as client:
                barrier.wait(timeout=5)
                return client.request(method,path,json=body)

        event.listen(self.engine,'before_cursor_execute',capture)
        event.listen(self.engine,'do_connect',timeouts)
        try:
            with self.engine.connect() as holder:
                holder.execute(text(f'SELECT id FROM {table} WHERE id=:id FOR UPDATE'),{'id':row_id})
                with ThreadPoolExecutor(max_workers=2) as pool:
                    futures=[pool.submit(request,*args) for args in requests]
                    try:
                        barrier.wait(timeout=5)
                        waiting=0
                        deadline=monotonic()+5
                        while monotonic()<deadline:
                            with guard:
                                ids=list(pids)
                            if len(ids)==2:
                                with self.engine.connect() as observer:
                                    waiting=observer.scalar(text("SELECT count(*) FROM pg_stat_activity "
                                        "WHERE pid IN (:a,:b) AND wait_event_type='Lock'"),{'a':ids[0],'b':ids[1]})
                                if waiting==2:
                                    break
                            sleep(0.02)
                        self.assertEqual(waiting,2)
                    finally:
                        holder.rollback()
                    return [future.result(timeout=12) for future in futures]
        finally:
            event.remove(self.engine,'before_cursor_execute',capture)
            event.remove(self.engine,'do_connect',timeouts)

    def test_two_cancellations_of_same_order_return_units_only_once(self):
        order,variants,payload=self.prepare_order()
        before=self.history()
        request=('PATCH',f"/pedidos/{order['id']}/estado",{'estado':'cancelado'})
        responses=self.concurrent_requests('pedidos',order['id'],[request,request])
        self.assertEqual([r.status_code for r in responses],[200,200])
        self.assertEqual(self.stocks(),[5,5])
        self.assertEqual(self.history(),before)
        self.assertEqual(self.state(order),'cancelado')

    def test_cancelling_two_orders_preserves_both_returns_to_shared_variants(self):
        first,variants,payload=self.prepare_order()
        second=self.client.post('/pedidos/',json=payload)
        self.assertEqual(second.status_code,201)
        second=second.json()
        self.assertEqual(self.stocks(),[1,3])
        requests=[('PATCH',f"/pedidos/{o['id']}/estado",{'estado':'cancelado'}) for o in (first,second)]
        responses=self.concurrent_requests('variantes',variants[0],requests)
        self.assertEqual([r.status_code for r in responses],[200,200])
        self.assertEqual(self.stocks(),[5,5])
        self.assertEqual([self.state(o) for o in (first,second)],['cancelado','cancelado'])

    def test_cancellation_and_replenishment_preserve_both_increments(self):
        order,variants,payload=self.prepare_order()
        requests=[('PATCH',f"/pedidos/{order['id']}/estado",{'estado':'cancelado'}),
                  ('POST',f'/variantes/{variants[0]}/stock/reposiciones',{'cantidad':2})]
        responses=self.concurrent_requests('variantes',variants[0],requests)
        self.assertEqual([r.status_code for r in responses],[200,200])
        self.assertEqual(self.stocks(),[7,5])
        self.assertEqual(self.state(order),'cancelado')

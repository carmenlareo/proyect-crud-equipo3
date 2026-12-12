"""Finalización de pedidos en esquema temporal de zapateria_test."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock
from time import monotonic, sleep
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import event, text
from sqlalchemy.exc import SQLAlchemyError

from app.main import app
from app.schemas.pedido import PedidoUpdateEstado
from app.services.pedido_service import cambiar_estado_pedido
from app.tests import test_http_postgres as infrastructure


class CompleteOrderPostgresTests(infrastructure.PostgresHttpTests):
    def order(self):
        customer = self.customer()
        with self.engine.begin() as conn:
            product = conn.scalar(text(
                "INSERT INTO productos(nombre,precio) VALUES ('Zapatilla Sol',49.90) RETURNING id"))
            variant = conn.scalar(text(
                "INSERT INTO variantes(producto_id,talla,color,stock) "
                "VALUES (:p,'38','negro',5) RETURNING id"), {'p': product})
        response = self.client.post('/pedidos/', json={'cliente_id': customer,
            'detalles': [{'variante_id': variant, 'cantidad': 2}]})
        self.assertEqual(response.status_code, 201)
        return response.json()

    def snapshot(self):
        with self.engine.connect() as conn:
            return (conn.execute(text('SELECT * FROM variantes ORDER BY id')).all(),
                    conn.execute(text('SELECT * FROM detalles_pedido ORDER BY id')).all(),
                    conn.execute(text('SELECT id,cliente_id,fecha_creacion FROM pedidos ORDER BY id')).all())

    def state(self, order):
        with self.engine.connect() as conn:
            return conn.scalar(text('SELECT estado FROM pedidos WHERE id=:id'), {'id': order['id']})

    def change(self, order, state):
        return self.client.patch(f"/pedidos/{order['id']}/estado", json={'estado': state})

    def test_completion_and_repetition_preserve_stock_and_history(self):
        order = self.order()
        before = self.snapshot()
        with self.engine.begin() as conn:
            conn.execute(text('UPDATE productos SET precio=99.99'))
        for _ in range(2):
            response = self.change(order, 'completado')
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), dict(order, estado='completado'))
            self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.state(order), 'completado')

    def test_completed_order_cannot_be_cancelled_or_reopened(self):
        order = self.order()
        self.assertEqual(self.change(order, 'completado').status_code, 200)
        before = self.snapshot()
        for state in ('pendiente', 'cancelado'):
            with self.subTest(state=state):
                self.assertEqual(self.change(order, state).status_code, 409)
                self.assertEqual(self.state(order), 'completado')
                self.assertEqual(self.snapshot(), before)

    def test_cancelled_order_cannot_be_completed_or_reopened(self):
        order = self.order()
        self.assertEqual(self.change(order, 'cancelado').status_code, 200)
        before = self.snapshot()
        for state in ('completado', 'pendiente'):
            with self.subTest(state=state):
                self.assertEqual(self.change(order, state).status_code, 409)
                self.assertEqual(self.state(order), 'cancelado')
                self.assertEqual(self.snapshot(), before)

    def test_missing_order_is_404(self):
        response = self.client.patch('/pedidos/999999/estado', json={'estado': 'completado'})
        self.assertEqual(response.status_code, 404)

    def test_completion_does_not_require_current_catalogue_or_customer_to_be_active(self):
        order = self.order()
        with self.engine.begin() as conn:
            for table in ('clientes', 'productos', 'variantes'):
                conn.execute(text(f'UPDATE {table} SET activo=false'))
        before = self.snapshot()
        self.assertEqual(self.change(order, 'completado').status_code, 200)
        self.assertEqual(self.snapshot(), before)

    def test_commit_failure_rolls_back_state(self):
        order = self.order()
        before = self.snapshot()
        with self.factory() as session:
            with patch.object(session, 'commit', side_effect=SQLAlchemyError('fallo ficticio')):
                with self.assertRaises(SQLAlchemyError):
                    cambiar_estado_pedido(session, order['id'], PedidoUpdateEstado(estado='completado'))
        self.assertEqual(self.state(order), 'pendiente')
        self.assertEqual(self.snapshot(), before)

    def concurrent_changes(self, order, states):
        barrier = Barrier(3)
        guard = Lock()
        pids = []

        def capture(conn, cursor, statement, parameters, context, executemany):
            if 'FOR UPDATE' in statement.upper() and 'pedidos.estado' in statement:
                with guard:
                    pids.append(conn.connection.driver_connection.info.backend_pid)

        def timeouts(dialect, conn_rec, cargs, cparams):
            cparams['options'] = cparams.get('options', '') + ' -c lock_timeout=8000 -c statement_timeout=10000'

        def request(state):
            with TestClient(app, raise_server_exceptions=False) as client:
                barrier.wait(timeout=5)
                return client.patch(f"/pedidos/{order['id']}/estado", json={'estado': state})

        event.listen(self.engine, 'before_cursor_execute', capture)
        event.listen(self.engine, 'do_connect', timeouts)
        try:
            with self.engine.connect() as holder:
                holder.execute(text('SELECT id FROM pedidos WHERE id=:id FOR UPDATE'), {'id': order['id']})
                with ThreadPoolExecutor(max_workers=2) as pool:
                    futures = [pool.submit(request, state) for state in states]
                    try:
                        barrier.wait(timeout=5)
                        deadline = monotonic() + 5
                        waiting = 0
                        while monotonic() < deadline:
                            with guard:
                                ids = list(pids)
                            if len(ids) == 2:
                                with self.engine.connect() as observer:
                                    waiting = observer.scalar(text(
                                        "SELECT count(*) FROM pg_stat_activity WHERE pid IN (:a,:b) "
                                        "AND wait_event_type='Lock'"), {'a': ids[0], 'b': ids[1]})
                                if waiting == 2:
                                    break
                            sleep(0.02)
                        self.assertEqual(waiting, 2)
                    finally:
                        holder.rollback()
                    return [future.result(timeout=12) for future in futures]
        finally:
            event.remove(self.engine, 'before_cursor_execute', capture)
            event.remove(self.engine, 'do_connect', timeouts)

    def test_concurrent_completion_is_idempotent(self):
        order = self.order()
        before = self.snapshot()
        responses = self.concurrent_changes(order, ('completado', 'completado'))
        self.assertEqual([r.status_code for r in responses], [200, 200])
        self.assertEqual(self.state(order), 'completado')
        self.assertEqual(self.snapshot(), before)
        for response in responses:
            self.assertEqual(response.json(), dict(order, estado='completado'))

    def test_completion_and_cancellation_cannot_both_change_a_pending_order(self):
        order = self.order()
        responses = self.concurrent_changes(order, ('completado', 'cancelado'))
        self.assertEqual(sorted(r.status_code for r in responses), [200, 409])
        state = self.state(order)
        self.assertIn(state, ('completado', 'cancelado'))
        with self.engine.connect() as conn:
            self.assertEqual(conn.scalar(text('SELECT stock FROM variantes')), 3 if state == 'completado' else 5)

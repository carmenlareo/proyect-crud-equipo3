"""Creación atómica de pedidos con PostgreSQL aislado."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock
from time import monotonic, sleep
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import event, text
from sqlalchemy.exc import SQLAlchemyError

from app.main import app
from app.schemas.pedido import PedidoCreate
from app.services.pedido_service import crear_pedido
from app.tests import test_http_postgres as infrastructure


class OrderCreationPostgresTests(infrastructure.PostgresHttpTests):
    def variant(self, nombre='Zapatilla Sol', stock=5, precio='49.90'):
        with self.engine.begin() as conn:
            product = conn.scalar(text('INSERT INTO productos(nombre,precio) VALUES (:n,:p) RETURNING id'),
                                  {'n': nombre, 'p': precio})
        response = self.client.post('/variantes/', json={
            'producto_id': product, 'talla': '38', 'color': 'negro', 'stock': stock})
        self.assertEqual(response.status_code, 201)
        return response.json()

    def counts_and_stock(self):
        with self.engine.connect() as conn:
            return (conn.scalar(text('SELECT count(*) FROM pedidos')),
                    conn.scalar(text('SELECT count(*) FROM detalles_pedido')),
                    conn.execute(text('SELECT id,stock FROM variantes ORDER BY id')).all())

    def test_create_groups_variants_and_returns_historical_totals(self):
        customer = self.customer()
        first = self.variant()
        second = self.variant('Bota Luna', precio='19.99')
        payload = {'cliente_id': customer, 'detalles': [
            {'variante_id': first['id'], 'cantidad': 1},
            {'variante_id': second['id'], 'cantidad': 3},
            {'variante_id': first['id'], 'cantidad': 1}]}
        response = self.client.post('/pedidos/', json=payload)
        self.assertEqual(response.status_code, 201)
        order = response.json()
        self.assertEqual(order['estado'], 'pendiente')
        self.assertEqual(order['total'], '159.77')
        self.assertEqual(len(order['detalles']), 2)
        self.assertEqual([d['cantidad'] for d in order['detalles']], [2, 3])
        self.assertEqual([d['subtotal'] for d in order['detalles']], ['99.80', '59.97'])
        with self.engine.begin() as conn:
            self.assertEqual(conn.execute(text('SELECT stock FROM variantes ORDER BY id')).scalars().all(), [3, 2])
            conn.execute(text('UPDATE productos SET precio=99.99'))
        historical = self.client.get(f"/pedidos/{order['id']}")
        self.assertEqual(historical.status_code, 200)
        self.assertEqual(historical.json()['total'], '159.77')
        self.assertEqual([d['precio_unitario'] for d in historical.json()['detalles']], ['49.90', '19.99'])

    def test_last_invalid_line_rejects_entire_order(self):
        customer = self.customer()
        first = self.variant()
        second = self.variant('Bota Luna', stock=1)
        before = self.counts_and_stock()
        for last_id, quantity, expected in ((second['id'], 2, 409), (999999, 1, 404)):
            with self.subTest(expected=expected):
                response = self.client.post('/pedidos/', json={'cliente_id': customer, 'detalles': [
                    {'variante_id': first['id'], 'cantidad': 2},
                    {'variante_id': last_id, 'cantidad': quantity}]})
                self.assertEqual(response.status_code, expected)
                self.assertEqual(self.counts_and_stock(), before)

    def test_inactive_customer_variant_or_product_rejects_without_changes(self):
        customer = self.customer()
        variant = self.variant()
        payload = {'cliente_id': customer, 'detalles': [{'variante_id': variant['id'], 'cantidad': 1}]}
        before = self.counts_and_stock()
        for table, row_id in (('clientes', customer), ('variantes', variant['id']),
                              ('productos', variant['producto_id'])):
            with self.subTest(table=table):
                with self.engine.begin() as conn:
                    conn.execute(text(f'UPDATE {table} SET activo=false WHERE id=:id'), {'id': row_id})
                self.assertEqual(self.client.post('/pedidos/', json=payload).status_code, 409)
                self.assertEqual(self.counts_and_stock(), before)
                with self.engine.begin() as conn:
                    conn.execute(text(f'UPDATE {table} SET activo=true WHERE id=:id'), {'id': row_id})

    def test_repeated_quantities_are_checked_as_a_sum(self):
        customer = self.customer()
        variant = self.variant(stock=3)
        before = self.counts_and_stock()
        response = self.client.post('/pedidos/', json={'cliente_id': customer, 'detalles': [
            {'variante_id': variant['id'], 'cantidad': 2}, {'variante_id': variant['id'], 'cantidad': 2}]})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.counts_and_stock(), before)

    def test_commit_failure_rolls_back_order_details_and_stock(self):
        customer = self.customer()
        variant = self.variant()
        before = self.counts_and_stock()
        data = PedidoCreate(cliente_id=customer, detalles=[{'variante_id': variant['id'], 'cantidad': 2}])
        with self.factory() as session:
            with patch.object(session, 'commit', side_effect=SQLAlchemyError('fallo ficticio')):
                with self.assertRaises(SQLAlchemyError):
                    crear_pedido(session, data)
        self.assertEqual(self.counts_and_stock(), before)

    def test_repeating_successful_request_creates_another_order(self):
        customer = self.customer()
        variant = self.variant()
        payload = {'cliente_id': customer, 'detalles': [{'variante_id': variant['id'], 'cantidad': 1}]}
        first = self.client.post('/pedidos/', json=payload)
        second = self.client.post('/pedidos/', json=payload)
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 201)
        self.assertNotEqual(first.json()['id'], second.json()['id'])
        self.assertEqual(self.counts_and_stock(), (2, 2, [(variant['id'], 3)]))

    def test_concurrent_orders_cannot_sell_the_same_units_twice(self):
        customer = self.customer()
        first = self.variant(stock=1)
        second = self.variant('Bota Luna', stock=1)
        barrier = Barrier(3)
        guard = Lock()
        pids = []

        def capture(conn, cursor, statement, parameters, context, executemany):
            if 'FOR UPDATE' in statement.upper() and 'variantes.stock' in statement:
                with guard:
                    pids.append(conn.connection.driver_connection.info.backend_pid)

        def timeouts(dialect, conn_rec, cargs, cparams):
            cparams['options'] = cparams.get('options', '') + ' -c lock_timeout=8000 -c statement_timeout=10000'

        def request(reverse):
            lines = [{'variante_id': first['id'], 'cantidad': 1},
                     {'variante_id': second['id'], 'cantidad': 1}]
            with TestClient(app, raise_server_exceptions=False) as client:
                barrier.wait(timeout=5)
                return client.post('/pedidos/', json={'cliente_id': customer,
                                   'detalles': list(reversed(lines)) if reverse else lines})

        event.listen(self.engine, 'before_cursor_execute', capture)
        event.listen(self.engine, 'do_connect', timeouts)
        try:
            with self.engine.connect() as holder:
                holder.execute(text('SELECT id FROM variantes WHERE id=:id FOR UPDATE'), {'id': first['id']})
                with ThreadPoolExecutor(max_workers=2) as pool:
                    futures = [pool.submit(request, reverse) for reverse in (False, True)]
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
                    responses = [future.result(timeout=12) for future in futures]
            self.assertEqual(sorted(r.status_code for r in responses), [201, 409])
            self.assertEqual(self.counts_and_stock(), (1, 2, [(first['id'], 0), (second['id'], 0)]))
        finally:
            event.remove(self.engine, 'before_cursor_execute', capture)
            event.remove(self.engine, 'do_connect', timeouts)

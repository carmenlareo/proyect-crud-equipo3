"""#36: movimientos y concurrencia real en esquema temporal de zapateria_test."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock
from time import monotonic, sleep

from fastapi.testclient import TestClient
from sqlalchemy import event, text

from app.main import app
from app.schemas.variante import MAX_STOCK
from app.tests import test_http_postgres as infrastructure


class StockPostgresTests(infrastructure.PostgresHttpTests):
    def variant(self, stock=5, activo=True):
        with self.engine.begin() as conn:
            product = conn.scalar(text(
                "INSERT INTO productos(nombre,precio) VALUES ('Zapatilla Sol',49.90) RETURNING id"))
        response = self.client.post('/variantes/', json={
            'producto_id': product, 'talla': '38', 'color': 'negro',
            'stock': stock, 'activo': activo})
        self.assertEqual(response.status_code, 201)
        return response.json()

    def stock(self, variant):
        with self.engine.connect() as conn:
            return conn.scalar(text('SELECT stock FROM variantes WHERE id=:id'), {'id': variant['id']})

    def move(self, variant, operation, amount):
        return self.client.post(f"/variantes/{variant['id']}/stock/{operation}", json={'cantidad': amount})

    def test_movements_preserve_identity_state_and_order_history(self):
        variant = self.variant(activo=False)
        customer = self.customer()
        with self.engine.begin() as conn:
            order = conn.scalar(text('INSERT INTO pedidos(cliente_id) VALUES (:c) RETURNING id'), {'c': customer})
            conn.execute(text('INSERT INTO detalles_pedido(pedido_id,variante_id,cantidad,precio_unitario) '
                              'VALUES (:p,:v,2,49.90)'), {'p': order, 'v': variant['id']})
            before_orders = conn.execute(text('SELECT * FROM pedidos')).all()
            before_details = conn.execute(text('SELECT * FROM detalles_pedido')).all()
        for operation, amount, expected in (
            ('reposiciones', 3, 8), ('ajustes', -2, 6), ('ajustes', 1, 7),
            ('reposiciones', 2, 9), ('reposiciones', 2, 11), ('ajustes', -11, 0),
        ):
            with self.subTest(operation=operation, amount=amount):
                response = self.move(variant, operation, amount)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), dict(variant, stock=expected))
                self.assertEqual(self.stock(variant), expected)
        with self.engine.connect() as conn:
            self.assertEqual(conn.execute(text('SELECT * FROM pedidos')).all(), before_orders)
            self.assertEqual(conn.execute(text('SELECT * FROM detalles_pedido')).all(), before_details)

    def test_insufficient_stock_rolls_back_and_next_request_succeeds(self):
        variant = self.variant()
        response = self.move(variant, 'ajustes', -6)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.stock(variant), 5)
        self.assertEqual(self.move(variant, 'reposiciones', 1).status_code, 200)
        self.assertEqual(self.stock(variant), 6)

    def test_integer_limits_and_overflow_do_not_change_stock(self):
        variant = self.variant(stock=MAX_STOCK)
        for operation in ('reposiciones', 'ajustes'):
            with self.subTest(operation=operation):
                self.assertEqual(self.move(variant, operation, 1).status_code, 409)
                self.assertEqual(self.stock(variant), MAX_STOCK)
        self.assertEqual(self.move(variant, 'ajustes', -MAX_STOCK).status_code, 200)
        self.assertEqual(self.stock(variant), 0)
        self.assertEqual(self.move(variant, 'reposiciones', MAX_STOCK).status_code, 200)
        self.assertEqual(self.stock(variant), MAX_STOCK)

    def test_missing_variant_returns_404_for_both_operations(self):
        for operation in ('reposiciones', 'ajustes'):
            with self.subTest(operation=operation):
                response = self.client.post(f'/variantes/999999/stock/{operation}', json={'cantidad': 1})
                self.assertEqual(response.status_code, 404)

    def test_patch_cannot_overwrite_stock_even_when_changing_state(self):
        variant = self.variant()
        for data in ({'stock': 0}, {'stock': 9, 'activo': False}):
            with self.subTest(data=data):
                response = self.client.patch(f"/variantes/{variant['id']}", json=data)
                self.assertEqual(response.status_code, 422)
                self.assertEqual(self.client.get(f"/variantes/{variant['id']}").json(), variant)

    def concurrent_moves(self, variant, movements):
        """Prueba que DOS peticiones están bloqueadas en PostgreSQL antes de soltarlas."""
        barrier = Barrier(3)
        guard = Lock()
        backend_pids = []

        def capture(conn, cursor, statement, parameters, context, executemany):
            # FastAPI ejecuta las rutas síncronas en hilos de AnyIO.
            # Distinguir la consulta ORM de las dos peticiones por sus columnas,
            # no por el nombre del hilo; el bloqueo auxiliar solo selecciona id.
            if 'FOR UPDATE' in statement.upper() and 'variantes.stock' in statement:
                with guard:
                    backend_pids.append(conn.connection.driver_connection.info.backend_pid)

        def timeouts(dialect, conn_rec, cargs, cparams):
            cparams['options'] = (cparams.get('options', '') +
                                 ' -c lock_timeout=8000 -c statement_timeout=10000')

        def request(operation, amount):
            with TestClient(app, raise_server_exceptions=False) as client:
                barrier.wait(timeout=5)
                return client.post(f"/variantes/{variant['id']}/stock/{operation}",
                                   json={'cantidad': amount})

        event.listen(self.engine, 'before_cursor_execute', capture)
        event.listen(self.engine, 'do_connect', timeouts)
        try:
            with self.engine.connect() as holder:
                holder.execute(text('SELECT id FROM variantes WHERE id=:v FOR UPDATE'), {'v': variant['id']})
                with ThreadPoolExecutor(max_workers=2, thread_name_prefix='stock-') as pool:
                    futures = [pool.submit(request, *movement) for movement in movements]
                    try:
                        barrier.wait(timeout=5)
                        deadline = monotonic() + 5
                        waiting = 0
                        while monotonic() < deadline:
                            with guard:
                                pids = list(backend_pids)
                            if len(pids) == 2:
                                with self.engine.connect() as observer:
                                    waiting = observer.scalar(text(
                                        "SELECT count(*) FROM pg_stat_activity "
                                        "WHERE pid IN (:a,:b) AND wait_event_type='Lock'"),
                                        {'a': pids[0], 'b': pids[1]})
                                if waiting == 2:
                                    break
                            sleep(0.02)
                        self.assertEqual(waiting, 2, 'Las dos peticiones deben coincidir esperando el bloqueo')
                    finally:
                        holder.rollback()  # Libera la fila también si falla la comprobación.
                    return [future.result(timeout=12) for future in futures]
        finally:
            event.remove(self.engine, 'before_cursor_execute', capture)
            event.remove(self.engine, 'do_connect', timeouts)

    def test_concurrent_replenishments_keep_both_increments(self):
        variant = self.variant()
        responses = self.concurrent_moves(variant, [('reposiciones', 3), ('reposiciones', 4)])
        self.assertEqual([r.status_code for r in responses], [200, 200])
        self.assertEqual(self.stock(variant), 12)
        self.assertIn(sorted(r.json()['stock'] for r in responses), ([8, 12], [9, 12]))

    def test_concurrent_decrements_allow_only_one_when_stock_is_insufficient(self):
        variant = self.variant()
        responses = self.concurrent_moves(variant, [('ajustes', -4), ('ajustes', -4)])
        self.assertEqual(sorted(r.status_code for r in responses), [200, 409])
        self.assertEqual(self.stock(variant), 1)
        self.assertEqual(next(r for r in responses if r.status_code == 200).json()['stock'], 1)

    def test_concurrent_replenishment_and_adjustment_preserve_both_changes(self):
        variant = self.variant()
        responses = self.concurrent_moves(variant, [('reposiciones', 3), ('ajustes', -4)])
        self.assertEqual([r.status_code for r in responses], [200, 200])
        self.assertEqual(self.stock(variant), 4)

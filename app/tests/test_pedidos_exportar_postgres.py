"""CSV con JWT real y propietarios distintos en PostgreSQL aislado.

RUN_HTTP_POSTGRES=1 python -m unittest app.tests.test_pedidos_exportar_postgres -v
"""
import csv
from io import StringIO

from sqlalchemy import text

from app.api.dependencies import get_current_user
from app.main import app
from app.services.auth_service import create_access_token
from app.tests import test_http_postgres as infrastructure


class ExportPermissionsPostgresTests(infrastructure.PostgresHttpTests):
    def prepare_orders(self):
        owners, customers, orders = [], [], []
        with self.engine.begin() as conn:
            for name in ('ana', 'bea'):
                owner = conn.scalar(text(
                    "INSERT INTO usuarios(email,nombre,password_hash) "
                    "VALUES (:email,:name,'unused') RETURNING id"),
                    {'email': name+'@example.com', 'name': name})
                customer = conn.scalar(text(
                    "INSERT INTO clientes(email,nombre,usuario_id) "
                    "VALUES (:email,:name,:owner) RETURNING id"),
                    {'email': name+'@example.com', 'name': name, 'owner': owner})
                owners.append(owner)
                customers.append(customer)
            product = conn.scalar(text(
                "INSERT INTO productos(nombre,precio) VALUES ('Zapatilla Sol',25) RETURNING id"))
            variant = conn.scalar(text(
                "INSERT INTO variantes(producto_id,talla,color,stock) "
                "VALUES (:p,'38','negro',10) RETURNING id"), {'p': product})
        for customer in customers:
            response = self.client.post('/pedidos/', json={
                'cliente_id': customer, 'detalles': [{'variante_id': variant, 'cantidad': 1}]})
            self.assertEqual(response.status_code, 201)
            orders.append(response.json()['id'])
        app.dependency_overrides.pop(get_current_user, None)
        return owners, customers, orders

    def headers(self, owner, role='usuario'):
        return {'Authorization': 'Bearer '+create_access_token(owner, role)}

    def csv_ids(self, response):
        self.assertEqual(response.status_code, 200)
        return [int(row['id']) for row in csv.DictReader(StringIO(response.content.decode('utf-8-sig')))]

    def test_jwt_csv_and_list_return_only_owned_orders(self):
        owners, customers, orders = self.prepare_orders()
        for index, owner in enumerate(owners):
            headers = self.headers(owner)
            self.assertEqual(self.csv_ids(self.client.get('/pedidos/exportar', headers=headers)), [orders[index]])
            page = self.client.get('/pedidos/', headers=headers).json()
            self.assertEqual(page['total'], 1)
            self.assertEqual([item['id'] for item in page['items']], [orders[index]])
            self.assertEqual(self.csv_ids(self.client.get('/pedidos/exportar', headers=headers,
                params={'cliente_id': customers[1-index]})), [])
            self.assertEqual(self.client.get(f'/pedidos/{orders[1-index]}', headers=headers).status_code, 403)

    def test_real_admin_can_export_all_and_anonymous_cannot(self):
        owners, _, orders = self.prepare_orders()
        with self.engine.begin() as conn:
            conn.execute(text("UPDATE usuarios SET rol='admin' WHERE id=:id"), {'id': owners[0]})
        self.assertEqual(set(self.csv_ids(self.client.get('/pedidos/exportar',
            headers=self.headers(owners[0], 'admin')))), set(orders))
        self.assertEqual(self.client.get('/pedidos/exportar').status_code, 401)

    def test_csv_uses_database_role_instead_of_forged_role_claim(self):
        owners, _, orders = self.prepare_orders()
        # A signed token with a stale/different claim must not grant admin rights.
        self.assertEqual(self.csv_ids(self.client.get('/pedidos/exportar',
            headers=self.headers(owners[0], 'admin'))), [orders[0]])

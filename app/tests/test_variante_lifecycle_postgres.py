"""#35: HTTP y PostgreSQL real en esquema temporal de zapateria_test."""
from sqlalchemy import text

from app.tests import test_http_postgres as infrastructure


class VarianteLifecyclePostgresTests(infrastructure.PostgresHttpTests):
    def variant(self, nombre="Zapatilla Sol", talla="38", color="negro", activo=True):
        with self.engine.begin() as conn:
            product = conn.scalar(text(
                "INSERT INTO productos(nombre,precio) VALUES (:n,49.90) RETURNING id"),
                {"n": nombre})
        response = self.client.post("/variantes/", json={
            "producto_id": product, "talla": talla, "color": color,
            "stock": 5, "activo": activo})
        self.assertEqual(response.status_code, 201)
        return response.json()

    def test_lookup_id_sku_and_missing(self):
        variant = self.variant(activo=False)
        self.assertEqual(self.client.get(f"/variantes/{variant['id']}").json(), variant)
        self.assertEqual(self.client.get(f"/variantes/sku/{variant['sku']}").json(), variant)
        for path in ("/variantes/sku/NO-EXISTE", "/variantes/sku/sol-38-neg",
                     "/variantes/999999"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 404)

    def test_filters_product_and_pagination(self):
        active = self.variant()
        inactive = self.variant("Bota Luna", activo=False)
        cases = [("", [active, inactive]), ("?activo=true", [active]),
                 ("?activo=false", [inactive]), ("?solo_activas=true", [active]),
                 ("?solo_activas=true&activo=true", [active]),
                 ("?skip=1&limit=1", [inactive]),
                 (f"?activo=false&producto_id={active['producto_id']}", []),
                 (f"?activo=false&producto_id={inactive['producto_id']}", [inactive])]
        for query, expected in cases:
            with self.subTest(query=query):
                response = self.client.get("/variantes/" + query)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), expected)

    def test_deactivate_reactivate_preserves_sales_stock_and_identity(self):
        variant = self.variant()
        customer = self.customer()
        with self.engine.begin() as conn:
            order = conn.scalar(text(
                "INSERT INTO pedidos(cliente_id) VALUES (:c) RETURNING id"), {"c": customer})
            conn.execute(text("INSERT INTO detalles_pedido(pedido_id,variante_id,cantidad,precio_unitario) "
                              "VALUES (:p,:v,2,49.90)"), {"p": order, "v": variant['id']})
            before = conn.execute(text("SELECT * FROM detalles_pedido")).all()
            orders_before = conn.execute(text("SELECT * FROM pedidos")).all()
        for state in (False, False, True, True):
            response = self.client.patch(f"/variantes/{variant['id']}", json={"activo": state})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), dict(variant, activo=state))
        with self.engine.connect() as conn:
            self.assertEqual(conn.execute(text("SELECT * FROM detalles_pedido")).all(), before)
            self.assertEqual(conn.execute(text("SELECT * FROM pedidos")).all(), orders_before)
            self.assertEqual(conn.scalar(text("SELECT count(*) FROM variantes")), 1)

    def test_patch_missing_and_rejected_identity_preserve_variant(self):
        variant = self.variant()
        self.assertEqual(self.client.patch("/variantes/999999", json={"activo": False}).status_code, 404)
        for data in ({"sku": "NUEVO"}, {"producto_id": 999}, {"talla": "39"},
                     {"color": "rojo"}, {"activo": None}, {"stock": None}):
            with self.subTest(data=data):
                self.assertEqual(self.client.patch(f"/variantes/{variant['id']}", json=data).status_code, 422)
                self.assertEqual(self.client.get(f"/variantes/{variant['id']}").json(), variant)
        response = self.client.patch(f"/variantes/{variant['id']}", json={})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), variant)

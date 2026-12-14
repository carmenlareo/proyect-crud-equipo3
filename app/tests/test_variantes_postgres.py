"""Pruebas SKU con la infraestructura aislada y opt-in de #18.

RUN_HTTP_POSTGRES=1 python -m unittest app.tests.test_variantes_postgres -v
"""
from sqlalchemy import event, text

from app.tests import test_http_postgres as infrastructure


class VarianteSkuPostgresTests(infrastructure.PostgresHttpTests):
    def test_insert_omits_sku_and_returns_trigger_value(self):
        with self.engine.begin() as conn:
            product=conn.scalar(text(
                "INSERT INTO productos(nombre,precio) VALUES ('Bota Luna',39.90) RETURNING id"))
        insert_statements=[]
        def capture(conn,cursor,statement,parameters,context,executemany):
            if statement.lstrip().upper().startswith('INSERT INTO VARIANTES'):
                insert_statements.append(statement)
        event.listen(self.engine,'before_cursor_execute',capture)
        try:
            response=self.client.post('/variantes/',json={
                'producto_id':product,'talla':'40','color':'rojo','stock':3})
        finally:
            event.remove(self.engine,'before_cursor_execute',capture)
        self.assertEqual(response.status_code,201)
        self.assertEqual(response.json()['sku'],'LUNA-40-ROJ')
        self.assertEqual(len(insert_statements),1)
        columns=insert_statements[0].split('VALUES',1)[0].lower()
        self.assertNotIn('sku',columns)
        with self.engine.connect() as conn:
            self.assertEqual(conn.scalar(text('SELECT sku FROM variantes')),'LUNA-40-ROJ')

    def test_reject_manual_sku_without_insertion(self):
        response=self.client.post('/variantes/',json={
            'producto_id':1,'talla':'38','color':'negro','stock':1,'sku':'MANUAL'})
        self.assertEqual(response.status_code,422)
        with self.engine.connect() as conn:
            self.assertEqual(conn.scalar(text('SELECT count(*) FROM variantes')),0)


    def test_todas_las_combinaciones_generan_sku_y_rechazan_duplicados(self):
        modelos = [('Zapatilla Sol','SOL'),('Zapato Terra','TERRA'),('Bota Luna','LUNA')]
        tallas = ['36','37','38','39','40']
        colores = [('negro','NEG'),('blanco','BLA'),('rojo','ROJ')]
        sku_recibidos = set()
        primera_peticion = None
        for nombre_modelo,codigo_modelo in modelos:
            with self.engine.begin() as conn:
                producto_id = conn.scalar(text(
                    'INSERT INTO productos(nombre,precio) VALUES (:nombre,49.90) RETURNING id'
                ),{'nombre':nombre_modelo})
            for talla in tallas:
                for color,codigo_color in colores:
                    with self.subTest(modelo=nombre_modelo,talla=talla,color=color):
                        peticion = {'producto_id':producto_id,'talla':talla,'color':color,'stock':5}
                        respuesta = self.client.post('/variantes/',json=peticion)
                        self.assertEqual(respuesta.status_code,201)
                        variante = respuesta.json()
                        self.assertEqual(variante['sku'],f'{codigo_modelo}-{talla}-{codigo_color}')
                        self.assertEqual(variante['producto_id'],producto_id)
                        self.assertEqual(variante['talla'],talla)
                        self.assertEqual(variante['color'],color)
                        self.assertEqual(variante['stock'],5)
                        self.assertNotIn(variante['sku'],sku_recibidos)
                        sku_recibidos.add(variante['sku'])
                        if primera_peticion is None:
                            primera_peticion = peticion.copy()
        self.assertEqual(len(sku_recibidos),45)
        duplicate = self.client.post('/variantes/',json=primera_peticion)
        self.assertEqual(duplicate.status_code,409)
        with self.engine.connect() as conn:
            self.assertEqual(conn.scalar(text('SELECT count(*) FROM variantes')),45)
            self.assertEqual(conn.scalar(text('SELECT sum(stock) FROM variantes')),225)

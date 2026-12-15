import csv
from io import StringIO

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user
from app.main import app
from app.modelos.usuario import Usuario


def _build_admin_user() -> Usuario:
    return Usuario(
        id=1,
        email="admin.test@example.com",
        nombre="Admin Test",
        password_hash="hashed_password",
        rol="admin",
        activo=True,
    )


@pytest.fixture
def admin_client(client: TestClient) -> Generator[TestClient, None, None]:
    saved = app.dependency_overrides.copy()
    admin_user = _build_admin_user()
    app.dependency_overrides[get_current_user] = lambda: admin_user
    try:
        yield client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)


def crear_pedido_para_filtro(admin_client, cliente_id, variante_id):
    respuesta = admin_client.post(
        "/pedidos/",
        json={
            "cliente_id": cliente_id,
            "detalles": [{"variante_id": variante_id, "cantidad": 1}],
        },
    )
    assert respuesta.status_code == 201
    return respuesta.json()


def test_listar_pedidos_vacio_devuelve_lista_vacia(admin_client):
    respuesta = admin_client.get("/pedidos/")

    assert respuesta.status_code == 200
    assert respuesta.json() == {
        "items": [],
        "total": 0,
        "skip": 0,
        "limit": 100,
    }


def test_consultar_pedido_inexistente_devuelve_404(admin_client):
    respuesta = admin_client.get("/pedidos/999999")

    assert respuesta.status_code == 404


def test_consultar_pedido_muestra_cliente_variante_e_importes(admin_client):
    cliente = admin_client.post(
        "/clientes/",
        json={"nombre": "Ana López", "email": "ana.pedido38@example.com"},
    )
    assert cliente.status_code == 201
    cliente_id = cliente.json()["id"]

    producto = admin_client.post(
        "/productos/",
        json={"nombre": "Zapatilla Sol", "precio": "25.00"},
    )
    assert producto.status_code == 201

    variante = admin_client.post(
        "/variantes/",
        json={
            "producto_id": producto.json()["id"],
            "talla": "38",
            "color": "negro",
            "stock": 3,
        },
    )
    assert variante.status_code == 201

    pedido = admin_client.post(
        "/pedidos/",
        json={
            "cliente_id": cliente_id,
            "detalles": [
                {"variante_id": variante.json()["id"], "cantidad": 2}
            ],
        },
    )
    assert pedido.status_code == 201
    pedido_id = pedido.json()["id"]

    actualizacion = admin_client.patch(
        f"/productos/{producto.json()['id']}",
        json={"precio": "30.00"},
    )
    assert actualizacion.status_code == 200
    assert actualizacion.json()["precio"] == "30.00"

    detalle = admin_client.get(f"/pedidos/{pedido_id}")
    assert detalle.status_code == 200
    datos = detalle.json()

    assert datos["cliente"] == {"id": cliente_id, "nombre": "Ana López"}
    assert datos["estado"] == "pendiente"
    assert datos["fecha_creacion"]
    assert datos["detalles"][0]["variante"] == {
        "id": variante.json()["id"],
        "producto": "Zapatilla Sol",
        "sku": variante.json()["sku"],
        "talla": "38",
        "color": "negro",
    }
    assert datos["detalles"][0]["cantidad"] == 2
    assert datos["detalles"][0]["precio_unitario"] == "25.00"
    assert datos["detalles"][0]["subtotal"] == "50.00"
    assert datos["total"] == "50.00"

    listado = admin_client.get("/pedidos/")
    assert listado.status_code == 200
    assert listado.json()["items"][0]["cliente"] == datos["cliente"]
    assert listado.json()["items"][0]["total"] == "50.00"
    assert listado.json()["total"] == 1


def test_listar_pedidos_rechaza_parametros_invalidos(admin_client):
    consultas_invalidas = [
        "skip=-1",
        "limit=0",
        "limit=201",
        "cliente_id=0",
        "estado=no_valido",
        "fecha_desde=no-es-fecha",
        "fecha_desde=2026-12-11T10:00:00",
        (
            "fecha_desde=2026-12-11T12:00:00%2B01:00"
            "&fecha_hasta=2026-12-11T10:00:00%2B01:00"
        ),
    ]

    for consulta in consultas_invalidas:
        respuesta = admin_client.get(f"/pedidos/?{consulta}")
        assert respuesta.status_code == 422, consulta


def test_listar_pedidos_filtra_por_cliente_estado_fechas_y_pagina_total(admin_client):
    cliente_a = admin_client.post(
        "/clientes/",
        json={"nombre": "Ana", "email": "ana.filtros@example.com"},
    )
    cliente_b = admin_client.post(
        "/clientes/",
        json={"nombre": "Bea", "email": "bea.filtros@example.com"},
    )
    assert cliente_a.status_code == 201
    assert cliente_b.status_code == 201

    producto = admin_client.post(
        "/productos/",
        json={"nombre": "Zapatilla Sol", "precio": "25.00"},
    )
    assert producto.status_code == 201

    variante = admin_client.post(
        "/variantes/",
        json={
            "producto_id": producto.json()["id"],
            "talla": "38",
            "color": "negro",
            "stock": 5,
        },
    )
    assert variante.status_code == 201
    variante_id = variante.json()["id"]

    ana_id = cliente_a.json()["id"]
    pedido_ana_1 = crear_pedido_para_filtro(admin_client, ana_id, variante_id)
    pedido_bea = crear_pedido_para_filtro(
        admin_client, cliente_b.json()["id"], variante_id
    )
    pedido_ana_2 = crear_pedido_para_filtro(admin_client, ana_id, variante_id)

    for pedido in (pedido_ana_1, pedido_ana_2):
        cambio = admin_client.patch(
            f"/pedidos/{pedido['id']}/estado",
            json={"estado": "completado"},
        )
        assert cambio.status_code == 200

    parametros_pagina_1 = {"cliente_id": ana_id, "skip": 0, "limit": 1}
    pagina_1 = admin_client.get("/pedidos/", params=parametros_pagina_1)
    pagina_2 = admin_client.get(
        "/pedidos/",
        params={"cliente_id": ana_id, "skip": 1, "limit": 1},
    )

    assert pagina_1.status_code == 200
    assert pagina_2.status_code == 200
    datos_1 = pagina_1.json()
    datos_2 = pagina_2.json()
    assert datos_1["total"] == datos_2["total"] == 2
    assert datos_1["skip"] == 0
    assert datos_1["limit"] == 1
    assert datos_2["skip"] == 1
    assert datos_2["limit"] == 1
    assert len(datos_1["items"]) == len(datos_2["items"]) == 1

    pedidos_ana = datos_1["items"] + datos_2["items"]
    claves = [(p["fecha_creacion"], p["id"]) for p in pedidos_ana]
    assert claves == sorted(claves, reverse=True)
    repetida = admin_client.get("/pedidos/", params=parametros_pagina_1)
    assert repetida.json()["items"][0]["id"] == datos_1["items"][0]["id"]

    completados = admin_client.get(
        "/pedidos/", params={"estado": "completado"}
    )
    assert completados.status_code == 200
    assert completados.json()["total"] == 2
    ids_completados = {p["id"] for p in completados.json()["items"]}
    assert ids_completados == {pedido_ana_1["id"], pedido_ana_2["id"]}
    assert pedido_bea["id"] not in ids_completados
    assert all(p["estado"] == "completado" for p in completados.json()["items"])

    fecha = pedido_ana_1["fecha_creacion"]
    por_fecha = admin_client.get(
        "/pedidos/",
        params={"fecha_desde": fecha, "fecha_hasta": fecha},
    )
    assert por_fecha.status_code == 200
    assert por_fecha.json()["total"] == 1
    assert por_fecha.json()["items"][0]["id"] == pedido_ana_1["id"]

    combinados = admin_client.get(
        "/pedidos/",
        params={
            "cliente_id": ana_id,
            "estado": "completado",
            "fecha_desde": fecha,
            "fecha_hasta": fecha,
        },
    )
    assert combinados.status_code == 200
    assert combinados.json()["total"] == 1
    assert combinados.json()["items"][0]["id"] == pedido_ana_1["id"]

def test_exportar_pedidos_csv_respeta_filtros_y_no_pagina(admin_client):
    cliente = admin_client.post(
        "/clientes/",
        json={
            "nombre": '=2+2, "cliente"',
            "email": "formula.csv@example.com",
        },
    )
    otro_cliente = admin_client.post(
        "/clientes/",
        json={"nombre": "Otra", "email": "otra.csv@example.com"},
    )
    assert cliente.status_code == otro_cliente.status_code == 201

    producto = admin_client.post(
        "/productos/",
        json={"nombre": "Zapatilla Sol", "precio": "25.00"},
    )
    assert producto.status_code == 201

    variante = admin_client.post(
        "/variantes/",
        json={
            "producto_id": producto.json()["id"],
            "talla": "38",
            "color": "negro",
            "stock": 5,
        },
    )
    assert variante.status_code == 201

    pedido_1 = crear_pedido_para_filtro(
        admin_client, cliente.json()["id"], variante.json()["id"]
    )
    pedido_2 = crear_pedido_para_filtro(
        admin_client, cliente.json()["id"], variante.json()["id"]
    )
    pedido_ajeno = crear_pedido_para_filtro(
        admin_client, otro_cliente.json()["id"], variante.json()["id"]
    )

    for pedido in (pedido_1, pedido_2):
        cambio = admin_client.patch(
            f"/pedidos/{pedido['id']}/estado",
            json={"estado": "completado"},
        )
        assert cambio.status_code == 200

    respuesta = admin_client.get(
        "/pedidos/exportar",
        params={
            "cliente_id": cliente.json()["id"],
            "estado": "completado",
            "fecha_desde": min(
                pedido_1["fecha_creacion"], pedido_2["fecha_creacion"]
            ),
            "fecha_hasta": max(
                pedido_1["fecha_creacion"], pedido_2["fecha_creacion"]
            ),
            "skip": 1,
            "limit": 1,
        },
    )

    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"].startswith("text/csv")
    assert respuesta.headers["content-disposition"] == (
        'attachment; filename="pedidos.csv"'
    )
    assert respuesta.content.startswith(b"\xef\xbb\xbf")

    filas = list(
        csv.DictReader(
            StringIO(respuesta.content.decode("utf-8-sig"))
        )
    )

    assert list(filas[0]) == [
        "id",
        "fecha_creacion",
        "cliente",
        "estado",
        "total",
]
    assert {int(fila["id"]) for fila in filas} == {
        pedido_1["id"],
        pedido_2["id"],
    }
    assert pedido_ajeno["id"] not in {int(fila["id"]) for fila in filas}
    assert all(fila["estado"] == "completado" for fila in filas)
    assert all(fila["total"] == "25.00" for fila in filas)
    assert all(fila["cliente"] == '\'=2+2, "cliente"' for fila in filas)


def test_exportar_pedidos_sin_resultados_devuelve_solo_cabecera(admin_client):
    respuesta = admin_client.get(
        "/pedidos/exportar",
        params={"cliente_id": 999999},
    )

    assert respuesta.status_code == 200
    filas = list(
        csv.reader(StringIO(respuesta.content.decode("utf-8-sig")))
    )
    assert filas == [[
        "id",
        "fecha_creacion",
        "cliente",
        "estado",
        "total",
    ]]


def test_exportar_pedidos_rechaza_filtros_invalidos(admin_client):
    consultas_invalidas = [
        {"cliente_id": 0},
        {"estado": "desconocido"},
        {"fecha_desde": "2026-12-11T10:00:00"},
        {
            "fecha_desde": "2026-12-11T12:00:00+01:00",
            "fecha_hasta": "2026-12-11T10:00:00+01:00",
        },
    ]

    for parametros in consultas_invalidas:
        respuesta = admin_client.get("/pedidos/exportar", params=parametros)
        assert respuesta.status_code == 422, parametros

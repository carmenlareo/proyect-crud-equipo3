from decimal import Decimal

import pytest


def crear_modelo(admin_client):
    respuesta = admin_client.post(
        "/productos/",
        json={
            "nombre": "Zapatilla Sol",
            "marca": "Marca original",
            "descripcion": "Descripción original",
            "precio": "49.90",
        },
    )
    assert respuesta.status_code == 201
    return respuesta.json()


def test_actualizar_precio(admin_client):
    producto = crear_modelo(admin_client)

    respuesta = admin_client.patch(
        f"/productos/{producto['id']}",
        json={"precio": "59.90"},
    )

    assert respuesta.status_code == 200
    actualizado = respuesta.json()

    assert Decimal(actualizado["precio"]) == Decimal("59.90")
    assert actualizado["nombre"] == producto["nombre"]
    assert actualizado["marca"] == producto["marca"]
    assert actualizado["descripcion"] == producto["descripcion"]
    assert actualizado["activo"] is True

    consulta = admin_client.get(f"/productos/{producto['id']}")
    assert consulta.status_code == 200
    assert consulta.json() == actualizado


def test_actualizar_marca_y_descripcion(admin_client):
    producto = crear_modelo(admin_client)

    respuesta = admin_client.patch(
        f"/productos/{producto['id']}",
        json={
            "marca": "Nueva marca",
            "descripcion": "Nueva descripción",
        },
    )

    assert respuesta.status_code == 200
    actualizado = respuesta.json()

    assert actualizado["marca"] == "Nueva marca"
    assert actualizado["descripcion"] == "Nueva descripción"
    assert actualizado["nombre"] == producto["nombre"]
    assert actualizado["precio"] == producto["precio"]


def test_limpiar_campos_opcionales(admin_client):
    producto = crear_modelo(admin_client)

    respuesta = admin_client.patch(
        f"/productos/{producto['id']}",
        json={"marca": None, "descripcion": None},
    )

    assert respuesta.status_code == 200
    assert respuesta.json()["marca"] is None
    assert respuesta.json()["descripcion"] is None


def test_actualizar_producto_inexistente(admin_client):
    respuesta = admin_client.patch(
        "/productos/999999",
        json={"precio": "59.90"},
    )

    assert respuesta.status_code == 404


def test_actualizacion_vacia(admin_client):
    producto = crear_modelo(admin_client)

    respuesta = admin_client.patch(
        f"/productos/{producto['id']}",
        json={},
    )

    assert respuesta.status_code == 200
    assert respuesta.json() == producto

@pytest.mark.parametrize(
    "cambios",
    [
        {"precio": "0"},
        {"precio": "-10.50"},
        {"precio": "49.999"},
        {"precio": "49,90"},
        {"precio": "abc"},
        {"precio": None},
        {"nombre": None},
        {"nombre": ""},
        {"nombre": "   "},
        {"nombre": "A" * 151},
        {"activo": None},
        {"activo": "incorrecto"},
        {"marca": "A" * 81},
    ],
)

def test_actualizacion_invalida(admin_client, cambios):
    producto = crear_modelo(admin_client)

    respuesta = admin_client.patch(
        f"/productos/{producto['id']}",
        json=cambios,
    )

    assert respuesta.status_code == 422

    consulta = admin_client.get(f"/productos/{producto['id']}")
    assert consulta.status_code == 200
    assert consulta.json() == producto


def test_cambiar_nombre_no_permitido(admin_client):
    producto = crear_modelo(admin_client)

    respuesta = admin_client.patch(
        f"/productos/{producto['id']}",
        json={
            "nombre": "Zapato Terra",
            "precio": "69.90",
        },
    )

    assert respuesta.status_code == 409

    consulta = admin_client.get(f"/productos/{producto['id']}")
    assert consulta.status_code == 200
    assert consulta.json() == producto


def test_enviar_mismo_nombre_permitido(admin_client):
    producto = crear_modelo(admin_client)

    respuesta = admin_client.patch(
        f"/productos/{producto['id']}",
        json={"nombre": "Zapatilla Sol"},
    )

    assert respuesta.status_code == 200
    assert respuesta.json() == producto

def test_desactivar_y_reactivar_modelo(admin_client):
    producto = crear_modelo(admin_client)
    producto_id = producto["id"]

    respuesta = admin_client.patch(
        f"/productos/{producto_id}",
        json={"activo": False},
    )

    assert respuesta.status_code == 200
    assert respuesta.json()["activo"] is False
    assert respuesta.json()["id"] == producto_id

    consulta = admin_client.get(f"/productos/{producto_id}")
    assert consulta.status_code == 200
    assert consulta.json()["activo"] is False

    listado = admin_client.get("/productos/")
    assert listado.status_code == 200
    assert len(listado.json()) == 1
    assert listado.json()[0]["activo"] is False

    activos = admin_client.get("/productos/?solo_activos=true")
    assert activos.status_code == 200
    assert activos.json() == []

    reactivacion = admin_client.patch(
        f"/productos/{producto_id}",
        json={"activo": True},
    )

    assert reactivacion.status_code == 200
    assert reactivacion.json() == producto

    activos = admin_client.get("/productos/?solo_activos=true")
    assert activos.status_code == 200
    assert activos.json() == [producto]


@pytest.mark.parametrize("estado", [True, False])
def test_repetir_estado_del_modelo(admin_client, estado):
    producto = crear_modelo(admin_client)
    ruta = f"/productos/{producto['id']}"

    primera = admin_client.patch(ruta, json={"activo": estado})
    segunda = admin_client.patch(ruta, json={"activo": estado})

    assert primera.status_code == 200
    assert segunda.status_code == 200
    assert primera.json() == segunda.json()
    assert segunda.json()["activo"] is estado

def crear_variante(admin_client, producto_id):
    respuesta = admin_client.post(
        "/variantes/",
        json={
            "producto_id": producto_id,
            "talla": "38",
            "color": "negro",
            "stock": 10,
        },
    )

    assert respuesta.status_code == 201
    return respuesta.json()


def test_desactivar_modelo_conserva_variante(admin_client):
    producto = crear_modelo(admin_client)
    variante = crear_variante(admin_client, producto["id"])

    ruta_producto = f"/productos/{producto['id']}"
    ruta_variante = f"/variantes/{variante['id']}"

    assert variante["sku"] == "SOL-38-NEG"

    respuesta = admin_client.patch(
        ruta_producto,
        json={"activo": False},
    )
    assert respuesta.status_code == 200

    consulta = admin_client.get(ruta_variante)
    assert consulta.status_code == 200
    assert consulta.json() == variante

    disponibles = admin_client.get(
        "/variantes/?disponible=true"
    )
    assert disponibles.status_code == 200
    assert disponibles.json() == []

    no_disponibles = admin_client.get(
        "/variantes/?disponible=false"
    )
    assert no_disponibles.status_code == 200
    assert no_disponibles.json() == [variante]

    respuesta = admin_client.patch(
        ruta_producto,
        json={"activo": True},
    )
    assert respuesta.status_code == 200

    consulta = admin_client.get(ruta_variante)
    assert consulta.status_code == 200
    assert consulta.json() == variante

    disponibles = admin_client.get(
        "/variantes/?disponible=true"
    )
    assert disponibles.status_code == 200
    assert disponibles.json() == [variante]

def test_modelo_conserva_historial_de_pedidos(admin_client):
    producto = crear_modelo(admin_client)
    variante = crear_variante(admin_client, producto["id"])

    cliente = admin_client.post(
        "/clientes/",
        json={
            "nombre": "Ana López",
            "email": "ana.historial@example.com",
        },
    )
    assert cliente.status_code == 201

    datos_pedido = {
        "cliente_id": cliente.json()["id"],
        "detalles": [
            {
                "variante_id": variante["id"],
                "cantidad": 2,
            }
        ],
    }

    respuesta = admin_client.post(
        "/pedidos/",
        json=datos_pedido,
    )
    assert respuesta.status_code == 201
    pedido = respuesta.json()

    assert Decimal(pedido["total"]) == Decimal("99.80")

    ruta_producto = f"/productos/{producto['id']}"
    ruta_pedido = f"/pedidos/{pedido['id']}"
    ruta_variante = f"/variantes/{variante['id']}"

    stock_anterior = admin_client.get(ruta_variante)
    assert stock_anterior.status_code == 200
    assert stock_anterior.json()["stock"] == 8

    actualizacion = admin_client.patch(
        ruta_producto,
        json={"precio": "59.90", "activo": False},
    )
    assert actualizacion.status_code == 200

    historial = admin_client.get(ruta_pedido)
    assert historial.status_code == 200
    assert historial.json() == pedido

    nuevo_pedido = admin_client.post(
        "/pedidos/",
        json=datos_pedido,
    )
    assert nuevo_pedido.status_code == 409

    stock = admin_client.get(ruta_variante)
    assert stock.status_code == 200
    assert stock.json()["stock"] == 8

    reactivacion = admin_client.patch(
        ruta_producto,
        json={"activo": True},
    )
    assert reactivacion.status_code == 200

    nuevo_pedido = admin_client.post(
        "/pedidos/",
        json=datos_pedido,
    )
    assert nuevo_pedido.status_code == 201

    nuevo = nuevo_pedido.json()

    assert Decimal(
        nuevo["detalles"][0]["precio_unitario"]
    ) == Decimal("59.90")

    assert Decimal(nuevo["total"]) == Decimal("119.80")

    historial = admin_client.get(ruta_pedido)
    assert historial.status_code == 200
    assert historial.json() == pedido

    stock = admin_client.get(ruta_variante)
    assert stock.status_code == 200
    assert stock.json()["stock"] == 6

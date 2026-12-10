def test_listar_pedidos_vacio_devuelve_lista_vacia(client):
    respuesta = client.get("/pedidos/")

    assert respuesta.status_code == 200
    assert respuesta.json() == []


def test_consultar_pedido_inexistente_devuelve_404(client):
    respuesta = client.get("/pedidos/999999")

    assert respuesta.status_code == 404


def test_consultar_pedido_muestra_cliente_variante_e_importes(client):
    cliente = client.post(
        "/clientes/",
        json={"nombre": "Ana López", "email": "ana.pedido38@example.com"},
    )
    assert cliente.status_code == 201
    cliente_id = cliente.json()["id"]

    producto = client.post(
        "/productos/",
        json={"nombre": "Zapatilla Sol", "precio": "25.00"},
    )
    assert producto.status_code == 201

    variante = client.post(
        "/variantes/",
        json={
            "producto_id": producto.json()["id"],
            "talla": "38",
            "color": "negro",
            "stock": 3,
        },
    )
    assert variante.status_code == 201

    pedido = client.post(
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

    actualizacion = client.patch(
    f"/productos/{producto.json()['id']}",
    json={"precio": "30.00"},
)
    assert actualizacion.status_code == 200
    assert actualizacion.json()["precio"] == "30.00"

    detalle = client.get(f"/pedidos/{pedido_id}")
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

    listado = client.get("/pedidos/")
    assert listado.status_code == 200
    assert listado.json()[0]["cliente"] == datos["cliente"]
    assert listado.json()[0]["total"] == "50.00"
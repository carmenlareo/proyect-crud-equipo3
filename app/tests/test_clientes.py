def test_registrar_cliente_valido(client):
    respuesta = client.post(
        "/clientes/",
        json={
            "nombre": " Ana López ",
            "email": "ANA@example.com",
        },
    )

    assert respuesta.status_code == 201
    cliente = respuesta.json()
    assert cliente["nombre"] == "Ana López"
    assert cliente["email"] == "ana@example.com"
    assert cliente["telefono"] is None
    assert isinstance(cliente["id"], int)


def test_registrar_email_duplicado_devuelve_409(client):
    primera = client.post(
        "/clientes/",
        json={"nombre": "Ana", "email": "ANA@example.com"},
    )
    segunda = client.post(
        "/clientes/",
        json={"nombre": "Ana María", "email": "ana@example.com"},
    )

    assert primera.status_code == 201
    assert segunda.status_code == 409


def test_registrar_email_invalido_devuelve_422(client):
    respuesta = client.post(
        "/clientes/",
        json={"nombre": "Ana", "email": "esto-no-es-un-email"},
    )

    assert respuesta.status_code == 422


def test_registrar_nombre_vacio_devuelve_422(client):
    respuesta = client.post(
        "/clientes/",
        json={"nombre": "   ", "email": "ana.espacios@example.com"},
    )

    assert respuesta.status_code == 422


def test_actualizar_cliente_valido_devuelve_datos_actualizados(client):
    creado = client.post(
        "/clientes/",
        json={"nombre": "Ana", "email": "ana.actualizar@example.com"},
    )
    assert creado.status_code == 201
    cliente_id = creado.json()["id"]

    respuesta = client.patch(
        f"/clientes/{cliente_id}",
        json={
            "nombre": " Ana María ",
            "email": "ANA.MARIA@example.com",
            "telefono": " 600123456 ",
        },
    )

    assert respuesta.status_code == 200
    assert respuesta.json()["nombre"] == "Ana María"
    assert respuesta.json()["email"] == "ana.maria@example.com"
    assert respuesta.json()["telefono"] == "600123456"


def test_actualizar_email_duplicado_devuelve_409(client):
    primero = client.post(
        "/clientes/",
        json={"nombre": "Ana", "email": "ana.duplicado@example.com"},
    )
    segundo = client.post(
        "/clientes/",
        json={"nombre": "Bea", "email": "bea.duplicado@example.com"},
    )
    assert primero.status_code == 201
    assert segundo.status_code == 201

    cliente_id = primero.json()["id"]
    respuesta = client.patch(
        f"/clientes/{cliente_id}",
        json={"email": "BEA.DUPLICADO@example.com"},
    )

    assert respuesta.status_code == 409
    consulta = client.get(f"/clientes/{cliente_id}")
    assert consulta.json()["email"] == "ana.duplicado@example.com"


def test_actualizar_cliente_rechaza_datos_invalidos(client):
    creado = client.post(
        "/clientes/",
        json={"nombre": "Ana", "email": "ana.validacion@example.com"},
    )
    cliente_id = creado.json()["id"]

    for datos in [{"nombre": "   "}, {"email": "esto-no-es-un-email"}]:
        respuesta = client.patch(f"/clientes/{cliente_id}", json=datos)
        assert respuesta.status_code == 422

    consulta = client.get(f"/clientes/{cliente_id}")
    assert consulta.json()["nombre"] == "Ana"
    assert consulta.json()["email"] == "ana.validacion@example.com"


def test_actualizar_y_desactivar_cliente_inexistente_devuelve_404(client):
    actualizacion = client.patch(
        "/clientes/999999",
        json={"nombre": "Nombre nuevo"},
    )
    desactivacion = client.delete("/clientes/999999")

    assert actualizacion.status_code == 404
    assert desactivacion.status_code == 404


def test_desactivar_y_reactivar_cliente_conserva_filtros(client):
    creado = client.post(
        "/clientes/",
        json={"nombre": "Ana", "email": "ana.estado@example.com"},
    )
    cliente_id = creado.json()["id"]

    desactivacion = client.delete(f"/clientes/{cliente_id}")
    assert desactivacion.status_code == 200
    assert desactivacion.json()["activo"] is False

    todos = client.get("/clientes/")
    activos = client.get("/clientes/?solo_activos=true")
    assert any(cliente["id"] == cliente_id for cliente in todos.json())
    assert all(cliente["id"] != cliente_id for cliente in activos.json())

    reactivacion = client.patch(
        f"/clientes/{cliente_id}",
        json={"activo": True},
    )
    assert reactivacion.status_code == 200
    assert reactivacion.json()["activo"] is True

    activos = client.get("/clientes/?solo_activos=true")
    assert any(cliente["id"] == cliente_id for cliente in activos.json())


def test_desactivar_cliente_con_pedido_conserva_historial(client):
    cliente = client.post(
        "/clientes/",
        json={"nombre": "Ana", "email": "ana.pedido@example.com"},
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
            "stock": 2,
        },
    )
    assert variante.status_code == 201

    pedido = client.post(
        "/pedidos/",
        json={
            "cliente_id": cliente_id,
            "detalles": [
                {"variante_id": variante.json()["id"], "cantidad": 1}
            ],
        },
    )
    assert pedido.status_code == 201
    pedido_id = pedido.json()["id"]

    desactivacion = client.delete(f"/clientes/{cliente_id}")
    assert desactivacion.status_code == 200
    assert desactivacion.json()["activo"] is False

    pedido_consultado = client.get(f"/pedidos/{pedido_id}")
    assert pedido_consultado.status_code == 200
    assert pedido_consultado.json()["cliente_id"] == cliente_id


def test_actualizar_cliente_rechaza_nulos_en_campos_no_nulos(client):
    creado = client.post(
        "/clientes/",
        json={"nombre": "Ana", "email": "ana.nulos@example.com"},
    )
    cliente_id = creado.json()["id"]

    for datos in [{"nombre": None}, {"email": None}, {"activo": None}]:
        respuesta = client.patch(f"/clientes/{cliente_id}", json=datos)
        assert respuesta.status_code == 422
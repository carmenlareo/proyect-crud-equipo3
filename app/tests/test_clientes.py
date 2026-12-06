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
import pytest

def test_listar_clientes_vacio_devuelve_lista_vacia(client):
    respuesta = client.get("/clientes/")

    assert respuesta.status_code == 200
    assert respuesta.json() == []


@pytest.mark.parametrize("parametro", ["skip=-1", "limit=0", "limit=201"])
def test_listar_clientes_rechaza_limites_invalidos(client, parametro):
    respuesta = client.get(f"/clientes/?{parametro}")

    assert respuesta.status_code == 422


def test_consultar_cliente_inexistente_devuelve_404(client):
    respuesta = client.get("/clientes/999999")

    assert respuesta.status_code == 404


def test_listar_clientes_pagina_en_orden_estable(client):
    for nombre, email in [
        ("Ana", "ana.pagina@example.com"),
        ("Bea", "bea.pagina@example.com"),
        ("Carmen", "carmen.pagina@example.com"),
    ]:
        respuesta = client.post(
            "/clientes/",
            json={"nombre": nombre, "email": email},
        )
        assert respuesta.status_code == 201

    todos = client.get("/clientes/?skip=0&limit=3")
    assert todos.status_code == 200
    ids = [cliente["id"] for cliente in todos.json()]
    assert ids == sorted(ids)

    pagina = client.get("/clientes/?skip=1&limit=1")
    assert [cliente["nombre"] for cliente in pagina.json()] == ["Bea"]


def test_listar_clientes_incluye_inactivos_y_puede_filtrar_activos(client):
    for nombre, email, activo in [
        ("Activa", "activa.filtro@example.com", True),
        ("Inactiva", "inactiva.filtro@example.com", False),
    ]:
        respuesta = client.post(
            "/clientes/",
            json={"nombre": nombre, "email": email, "activo": activo},
        )
        assert respuesta.status_code == 201

    todos = client.get("/clientes/")
    assert [cliente["nombre"] for cliente in todos.json()] == ["Activa", "Inactiva"]

    activos = client.get("/clientes/?solo_activos=true")
    assert [cliente["nombre"] for cliente in activos.json()] == ["Activa"]
    
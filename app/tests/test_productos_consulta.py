import pytest

def test_listar_productos_vacio(admin_client):
    response = admin_client.get("/productos/")

    assert response.status_code == 200
    assert response.json() == []

def test_consultar_producto_inexistente(admin_client):
    response = admin_client.get("/productos/999999")

    assert response.status_code == 404

def test_consultar_producto_existente(admin_client):
    response_crear = admin_client.post(
        "/productos/",
        json={
            "nombre": "Zapatilla Sol",
            "precio": "49.90",
        },
    )

    assert response_crear.status_code == 201
    producto_id = response_crear.json()["id"]

    response = admin_client.get(f"/productos/{producto_id}")

    assert response.status_code == 200
    assert response.json() == response_crear.json()

def test_listar_productos_paginacion(admin_client):
    productos = [
        {"nombre": "Zapatilla Sol", "precio": "49.90"},
        {"nombre": "Zapato Terra", "precio": "69.90"},
        {"nombre": "Bota Luna", "precio": "89.90"},
    ]

    ids = []

    for producto in productos:
        response = admin_client.post("/productos/", json=producto)
        assert response.status_code == 201
        ids.append(response.json()["id"])

    response = admin_client.get("/productos/")

    assert response.status_code == 200
    assert [p["id"] for p in response.json()] == ids

    response = admin_client.get("/productos/?skip=1&limit=1")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == ids[1]
    assert response.json()[0]["nombre"] == "Zapato Terra"

@pytest.mark.parametrize(
    "parametros",
    [
        "skip=-1",
        "limit=0",
        "limit=201",
    ],
)
def test_listar_productos_paginacion_invalida(admin_client, parametros):
    response = admin_client.get(f"/productos/?{parametros}")

    assert response.status_code == 422


def test_listar_productos_solo_activos(admin_client):
    response_activo = admin_client.post(
        "/productos/",
        json={
            "nombre": "Zapatilla Sol",
            "precio": "49.90",
            "activo": True,
        },
    )
    assert response_activo.status_code == 201

    response_inactivo = admin_client.post(
        "/productos/",
        json={
            "nombre": "Bota Luna",
            "precio": "89.90",
            "activo": False,
        },
    )
    assert response_inactivo.status_code == 201

    response = admin_client.get("/productos/")

    assert response.status_code == 200
    assert len(response.json()) == 2

    response = admin_client.get("/productos/?solo_activos=true")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["nombre"] == "Zapatilla Sol"
    assert response.json()[0]["activo"] is True
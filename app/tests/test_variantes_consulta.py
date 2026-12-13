import pytest

def test_listar_variantes_vacio(client):
    response = client.get("/variantes/")

    assert response.status_code == 200
    assert response.json() == []

def test_consultar_variante_existente(client):
    response_producto = client.post(
        "/productos/",
        json={
            "nombre": "Zapatilla Sol",
            "precio": "49.90",
        },
    )
    assert response_producto.status_code == 201
    producto_id = response_producto.json()["id"]

    response_variante = client.post(
        "/variantes/",
        json={
            "producto_id": producto_id,
            "talla": "38",
            "color": "negro",
            "stock": 5,
        },
    )
    assert response_variante.status_code == 201
    variante_id = response_variante.json()["id"]

    response = client.get(f"/variantes/{variante_id}")

    assert response.status_code == 200
    assert response.json() == response_variante.json()
    assert response.json()["sku"] == "SOL-38-NEG"


def test_consultar_variante_por_sku(client):
    response_producto = client.post(
        "/productos/",
        json={
            "nombre": "Zapato Terra",
            "precio": "69.90",
        },
    )
    assert response_producto.status_code == 201
    producto_id = response_producto.json()["id"]

    response_variante = client.post(
        "/variantes/",
        json={
            "producto_id": producto_id,
            "talla": "37",
            "color": "blanco",
            "stock": 4,
        },
    )
    assert response_variante.status_code == 201

    response = client.get("/variantes/sku/TERRA-37-BLA")

    assert response.status_code == 200
    assert response.json() == response_variante.json()


@pytest.mark.parametrize(
    "ruta",
    [
        "/variantes/999999",
        "/variantes/sku/SOL-38-NEG",
    ],
)
def test_consultar_variante_inexistente(client, ruta):
    response = client.get(ruta)

    assert response.status_code == 404


def test_listar_variantes_por_modelo(client):
    productos = [
        {"nombre": "Zapatilla Sol", "precio": "49.90"},
        {"nombre": "Zapato Terra", "precio": "69.90"},
    ]

    ids = []

    for producto in productos:
        response = client.post("/productos/", json=producto)
        assert response.status_code == 201
        ids.append(response.json()["id"])

    for producto_id in ids:
        response = client.post(
            "/variantes/",
            json={
                "producto_id": producto_id,
                "talla": "38",
                "color": "negro",
                "stock": 5,
            },
        )
        assert response.status_code == 201

    response = client.get(f"/variantes/?producto_id={ids[0]}")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["producto_id"] == ids[0]
    assert response.json()[0]["sku"] == "SOL-38-NEG"


def test_listar_variantes_por_talla(client):
    response_producto = client.post(
        "/productos/",
        json={
            "nombre": "Zapatilla Sol",
            "precio": "49.90",
        },
    )
    assert response_producto.status_code == 201
    producto_id = response_producto.json()["id"]

    for talla in ["36", "38", "40"]:
        response = client.post(
            "/variantes/",
            json={
                "producto_id": producto_id,
                "talla": talla,
                "color": "negro",
                "stock": 5,
            },
        )
        assert response.status_code == 201

    response = client.get("/variantes/?talla=38")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["talla"] == "38"
    assert response.json()[0]["sku"] == "SOL-38-NEG"


def test_listar_variantes_por_color(client):
    response_producto = client.post(
        "/productos/",
        json={
            "nombre": "Bota Luna",
            "precio": "89.90",
        },
    )
    assert response_producto.status_code == 201
    producto_id = response_producto.json()["id"]

    for color in ["negro", "blanco", "rojo"]:
        response = client.post(
            "/variantes/",
            json={
                "producto_id": producto_id,
                "talla": "40",
                "color": color,
                "stock": 5,
            },
        )
        assert response.status_code == 201

    response = client.get("/variantes/?color=rojo")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["color"] == "rojo"
    assert response.json()[0]["sku"] == "LUNA-40-ROJ"


def test_listar_variantes_filtros_combinados(client):
    response_producto = client.post(
        "/productos/",
        json={
            "nombre": "Zapatilla Sol",
            "precio": "49.90",
        },
    )
    assert response_producto.status_code == 201
    producto_id = response_producto.json()["id"]

    variantes = [
        {"talla": "38", "color": "negro"},
        {"talla": "38", "color": "blanco"},
        {"talla": "40", "color": "negro"},
        {"talla": "40", "color": "blanco"},
    ]

    for variante in variantes:
        response = client.post(
            "/variantes/",
            json={
                "producto_id": producto_id,
                "talla": variante["talla"],
                "color": variante["color"],
                "stock": 5,
            },
        )
        assert response.status_code == 201

    response = client.get("/variantes/?talla=38&color=negro")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["sku"] == "SOL-38-NEG"


def test_listar_variantes_disponibles(client):
    response_sol = client.post(
        "/productos/",
        json={
            "nombre": "Zapatilla Sol",
            "precio": "49.90",
            "activo": True,
        },
    )
    assert response_sol.status_code == 201
    sol_id = response_sol.json()["id"]

    response_luna = client.post(
        "/productos/",
        json={
            "nombre": "Bota Luna",
            "precio": "89.90",
            "activo": False,
        },
    )
    assert response_luna.status_code == 201
    luna_id = response_luna.json()["id"]

    variantes = [
        {
            "producto_id": sol_id,
            "talla": "38",
            "color": "negro",
            "stock": 5,
            "activo": True,
        },
        {
            "producto_id": sol_id,
            "talla": "38",
            "color": "blanco",
            "stock": 0,
            "activo": True,
        },
        {
            "producto_id": sol_id,
            "talla": "40",
            "color": "negro",
            "stock": 5,
            "activo": False,
        },
        {
            "producto_id": luna_id,
            "talla": "40",
            "color": "rojo",
            "stock": 5,
            "activo": True,
        },
    ]

    for variante in variantes:
        response = client.post("/variantes/", json=variante)
        assert response.status_code == 201

    response = client.get("/variantes/?disponible=true")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["sku"] == "SOL-38-NEG"

    response = client.get("/variantes/?disponible=false")

    assert response.status_code == 200
    assert len(response.json()) == 3
    assert [v["sku"] for v in response.json()] == [
        "SOL-38-BLA",
        "SOL-40-NEG",
        "LUNA-40-ROJ",
    ]


@pytest.mark.parametrize(
    "parametros",
    [
        "talla=35",
        "talla=41",
        "talla=38.5",
        "color=verde",
        "disponible=abc",
    ],
)
def test_listar_variantes_filtros_invalidos(client, parametros):
    response = client.get(f"/variantes/?{parametros}")

    assert response.status_code == 422


def test_listar_variantes_paginacion(client):
    response_producto = client.post(
        "/productos/",
        json={
            "nombre": "Zapatilla Sol",
            "precio": "49.90",
        },
    )
    assert response_producto.status_code == 201
    producto_id = response_producto.json()["id"]

    ids = []

    for talla in ["40", "36", "38"]:
        response = client.post(
            "/variantes/",
            json={
                "producto_id": producto_id,
                "talla": talla,
                "color": "negro",
                "stock": 5,
            },
        )
        assert response.status_code == 201
        ids.append(response.json()["id"])

    response = client.get("/variantes/")

    assert response.status_code == 200
    assert [v["id"] for v in response.json()] == ids

    response = client.get("/variantes/?skip=1&limit=1")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == ids[1]
    assert response.json()[0]["sku"] == "SOL-36-NEG"


def test_listar_variantes_filtrado_y_paginacion(client):
    response_producto = client.post(
        "/productos/",
        json={
            "nombre": "Zapatilla Sol",
            "precio": "49.90",
        },
    )
    assert response_producto.status_code == 201
    producto_id = response_producto.json()["id"]

    variantes = [
        {"talla": "36", "color": "blanco"},
        {"talla": "37", "color": "negro"},
        {"talla": "38", "color": "blanco"},
        {"talla": "40", "color": "negro"},
    ]

    for variante in variantes:
        response = client.post(
            "/variantes/",
            json={
                "producto_id": producto_id,
                "talla": variante["talla"],
                "color": variante["color"],
                "stock": 5,
            },
        )
        assert response.status_code == 201

    response = client.get(
        "/variantes/?color=negro&skip=1&limit=1"
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["sku"] == "SOL-40-NEG"


@pytest.mark.parametrize(
    "parametros",
    [
        "skip=-1",
        "limit=0",
        "limit=201",
    ],
)
def test_listar_variantes_paginacion_invalida(client, parametros):
    response = client.get(f"/variantes/?{parametros}")

    assert response.status_code == 422


def test_listar_variantes_por_estado(client):
    response_producto = client.post(
        "/productos/",
        json={
            "nombre": "Zapatilla Sol",
            "precio": "49.90",
        },
    )
    assert response_producto.status_code == 201
    producto_id = response_producto.json()["id"]

    for talla, activo in [("38", True), ("40", False)]:
        response = client.post(
            "/variantes/",
            json={
                "producto_id": producto_id,
                "talla": talla,
                "color": "negro",
                "stock": 5,
                "activo": activo,
            },
        )
        assert response.status_code == 201

    response = client.get("/variantes/")
    assert response.status_code == 200
    assert len(response.json()) == 2

    response = client.get("/variantes/?activo=true")
    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["sku"] == "SOL-38-NEG"

    response = client.get("/variantes/?activo=false")
    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["sku"] == "SOL-40-NEG"

    response = client.get("/variantes/?solo_activas=true")
    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["sku"] == "SOL-38-NEG"


def test_listar_variantes_filtros_contradictorios(client):
    response = client.get(
        "/variantes/?solo_activas=true&activo=false"
    )

    assert response.status_code == 422


def test_variantes_precio_comun_y_stock_independiente(client):
    response_producto = client.post(
        "/productos/",
        json={
            "nombre": "Zapatilla Sol",
            "precio": "49.90",
        },
    )
    assert response_producto.status_code == 201
    producto_id = response_producto.json()["id"]

    for talla, stock in [("38", 5), ("40", 12)]:
        response = client.post(
            "/variantes/",
            json={
                "producto_id": producto_id,
                "talla": talla,
                "color": "negro",
                "stock": stock,
            },
        )
        assert response.status_code == 201

    response = client.get(
        f"/variantes/?producto_id={producto_id}"
    )

    assert response.status_code == 200
    variantes = response.json()

    assert len(variantes) == 2
    assert variantes[0]["stock"] == 5
    assert variantes[1]["stock"] == 12

    for variante in variantes:
        assert variante["producto_id"] == producto_id

        response = client.get(
            f"/productos/{variante['producto_id']}"
        )

        assert response.status_code == 200
        assert response.json()["precio"] == "49.90"

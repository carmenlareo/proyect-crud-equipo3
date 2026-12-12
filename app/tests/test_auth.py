from datetime import timedelta
import pytest

from app.config.settings import settings
from app.modelos.usuario import Usuario
from app.services.auth_service import create_access_token, hash_password
from app.tests.conftest import TEST_DB_NAME, get_db_test


def _assert_zapateria_test() -> None:
    assert TEST_DB_NAME == "zapateria_test"


def _crear_usuario(*, email: str, activo: bool, rol: str = "usuario") -> Usuario:
    _assert_zapateria_test()
    db = next(get_db_test())
    try:
        user = Usuario(
            email=email,
            nombre="Usuario Test",
            password_hash=hash_password("PasswordSegura123!"),
            rol=rol,
            activo=activo,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user
    finally:
        db.close()


@pytest.fixture
def usuario_activo() -> Usuario:
    return _crear_usuario(email="activo@zapateria.es", activo=True)


@pytest.fixture
def usuario_inactivo() -> Usuario:
    return _crear_usuario(email="inactivo@zapateria.es", activo=False)


def test_login_valido_y_me(client, usuario_activo):
    response = client.post(
        "/auth/login",
        data={
            "username": "  ACTIVO@ZAPATERIA.ES  ",
            "password": "PasswordSegura123!",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert "access_token" in body
    assert body["token_type"] == "bearer"

    me_response = client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    
    assert me_response.status_code == 200
    me_data = me_response.json()
    assert me_data["email"] == usuario_activo.email
    assert me_data["activo"] is True


def test_login_credenciales_invalidas_no_revela_existencia(client, usuario_activo):
    resp_wrong_pass = client.post(
        "/auth/login",
        data={"username": usuario_activo.email, "password": "ClaveIncorrecta!"},
    )
    resp_unknown_user = client.post(
        "/auth/login",
        data={"username": "noexiste@zapateria.es", "password": "ClaveIncorrecta!"},
    )

    assert resp_wrong_pass.status_code == 401
    assert resp_unknown_user.status_code == 401
    assert resp_wrong_pass.json()["detail"] == resp_unknown_user.json()["detail"]


def test_login_usuario_inactivo_rechazado(client, usuario_inactivo):
    response = client.post(
        "/auth/login",
        data={
            "username": usuario_inactivo.email,
            "password": "PasswordSegura123!",
        },
    )
    assert response.status_code == 401


def test_token_ausente_alterado_o_caducado(client, usuario_activo):
    # 1. Ausente
    sin_token = client.get("/auth/me")
    assert sin_token.status_code == 401

    # 2. Alterado / inválido
    token_alterado = client.get(
        "/auth/me",
        headers={"Authorization": "Bearer token.alterado.invalido"},
    )
    assert token_alterado.status_code == 401

    # 3. Caducado
    token_caducado = create_access_token(
        subject=usuario_activo.id,
        rol=usuario_activo.rol,
        expires_delta=timedelta(minutes=-5),
    )
    caducado_resp = client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {token_caducado}"},
    )
    assert caducado_resp.status_code == 401
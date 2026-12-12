"""Validación PATCH sin base de datos ni conftest destructivo."""
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user
from app.config.config import get_db
from app.main import app
from app.modelos.usuario import Usuario
from app.schemas.variante import VarianteUpdate


def _admin_user() -> Usuario:
    return Usuario(
        id=1,
        email="admin@test.com",
        nombre="Admin Test",
        password_hash="hashed_password",
        rol="admin",
        activo=True,
    )

def _regular_user() -> Usuario:
    return Usuario(
        id=2,
        email="usuario@test.com",
        nombre="Usuario Test",
        password_hash="hashed_password",
        rol="user",  # o el rol no-admin que use tu modelo/esquema
        activo=True,
    )


@pytest.mark.parametrize("data", [
    {"activo": None}, {"stock": None}, {"activo": "false"}, {"activo": 0},
    {"stock": True}, {"stock": "2"}, {"stock": 2.0}, {"stock": -1}, {"stock": 0}, {"stock": 5},
    {"sku": "OTRO"}, {"producto_id": 2}, {"talla": "39"}, {"color": "rojo"},
])
def test_invalid_patch_never_writes(data):
    saved = app.dependency_overrides.copy()
    session = Mock()
    admin = _admin_user()
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_current_user] = lambda: admin
    try:
        with TestClient(app) as client:
            response = client.patch("/variantes/1", json=data)
        assert response.status_code == 422
        session.get.assert_not_called()
        session.commit.assert_not_called()
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)


@pytest.mark.parametrize("data", [{}, {"activo": False}, {"activo": True}])
def test_only_explicit_fields_are_updated(data):
    assert VarianteUpdate(**data).model_dump(exclude_unset=True) == data


def test_conflicting_filters_do_not_query_database():
    saved = app.dependency_overrides.copy()
    session = Mock()
    admin = _admin_user()
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_current_user] = lambda: admin
    try:
        with TestClient(app) as client:
            response = client.get("/variantes/?solo_activas=true&activo=false")
        assert response.status_code == 422
        session.scalars.assert_not_called()
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)

def test_regular_user_cannot_patch_variante():
    saved = app.dependency_overrides.copy()
    session = Mock()
    regular = _regular_user()
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_current_user] = lambda: regular
    try:
        with TestClient(app) as client:
            response = client.patch("/variantes/1", json={"stock": 5})
        assert response.status_code == 403
        session.get.assert_not_called()
        session.commit.assert_not_called()
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)
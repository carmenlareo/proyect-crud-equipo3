from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.sql import Select

from app.api.dependencies import get_current_user
from app.config.config import get_db
from app.main import app
from app.modelos.usuario import Usuario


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
        rol="usuario",
        activo=True,
    )


def _build_memory_session():
    session = Mock()
    records = []
    next_id = 1

    def _add(obj):
        nonlocal next_id
        if getattr(obj, "activo", None) is None:
            obj.activo = True
        if getattr(obj, "id", None) is None:
            obj.id = next_id
            next_id += 1
        if obj not in records:
            records.append(obj)

    def _refresh(obj):
        if getattr(obj, "id", None) is None:
            nonlocal next_id
            obj.id = next_id
            next_id += 1

    class _ScalarsResult:
        def __init__(self, items):
            self._items = items

        def all(self):
            return list(self._items)

    def _scalars(stmt):
        items = list(records)

        if isinstance(stmt, Select):
            compiled = stmt.compile()
            sql_compiled = str(compiled).lower()
            params = dict(getattr(compiled, "params", {}) or {})

            # 1. Filtro por 'activo' (soporta .is_(True), .is_(False) y == True/False)
            where_text = " ".join(str(c) for c in stmt._where_criteria).lower()
            if "activo" in where_text or "activo" in sql_compiled:
                if "is true" in sql_compiled or "activo is true" in sql_compiled:
                    items = [item for item in items if bool(getattr(item, "activo", True)) is True]
                elif "is false" in sql_compiled or "activo is false" in sql_compiled:
                    items = [item for item in items if bool(getattr(item, "activo", True)) is False]
                else:
                    bool_values = [v for v in params.values() if isinstance(v, bool)]
                    if bool_values:
                        target_activo = bool_values[0]
                        items = [
                            item for item in items
                            if bool(getattr(item, "activo", True)) is target_activo
                        ]

            # 2. Orden por id ascendente si está presente
            if stmt._order_by_clauses:
                items = sorted(items, key=lambda item: getattr(item, "id", 0))

            # 3. Paginación: offset (skip) y limit
            offset_val = 0
            limit_val = None

            if stmt._offset_clause is not None:
                raw_offset = getattr(stmt._offset_clause, "value", None)
                if isinstance(raw_offset, int):
                    offset_val = raw_offset
                else:
                    for k, v in params.items():
                        if "offset" in str(k).lower() and isinstance(v, int):
                            offset_val = v
                            break

            if stmt._limit_clause is not None:
                raw_limit = getattr(stmt._limit_clause, "value", None)
                if isinstance(raw_limit, int):
                    limit_val = raw_limit
                else:
                    for k, v in params.items():
                        if "limit" in str(k).lower() and isinstance(v, int):
                            limit_val = v
                            break

            if offset_val > 0:
                items = items[offset_val:]
            if isinstance(limit_val, int) and limit_val >= 0:
                items = items[:limit_val]

        return _ScalarsResult(items)

    session.add.side_effect = _add
    session.refresh.side_effect = _refresh
    session.scalars.side_effect = _scalars
    return session


def test_listar_clientes_vacio_devuelve_lista_vacia():
    saved = app.dependency_overrides.copy()
    session = Mock()
    session.scalars.return_value.all.return_value = []
    admin = _admin_user()
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_current_user] = lambda: admin
    try:
        with TestClient(app) as client:
            respuesta = client.get("/clientes/")
        assert respuesta.status_code == 200
        assert respuesta.json() == []
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)


@pytest.mark.parametrize("parametro", ["skip=-1", "limit=0", "limit=201"])
def test_listar_clientes_rechaza_limites_invalidos(parametro):
    saved = app.dependency_overrides.copy()
    session = Mock()
    admin = _admin_user()
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_current_user] = lambda: admin
    try:
        with TestClient(app) as client:
            respuesta = client.get(f"/clientes/?{parametro}")
        assert respuesta.status_code == 422
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)


def test_consultar_cliente_inexistente_devuelve_404():
    saved = app.dependency_overrides.copy()
    session = Mock()
    session.get.return_value = None
    admin = _admin_user()
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_current_user] = lambda: admin
    try:
        with TestClient(app) as client:
            respuesta = client.get("/clientes/999999")
        assert respuesta.status_code == 404
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)


def test_listar_clientes_pagina_en_orden_estable():
    saved = app.dependency_overrides.copy()
    session = _build_memory_session()
    admin = _admin_user()
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_current_user] = lambda: admin
    try:
        with TestClient(app) as client:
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
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)


def test_listar_clientes_incluye_inactivos_y_puede_filtrar_activos():
    saved = app.dependency_overrides.copy()
    session = _build_memory_session()
    admin = _admin_user()
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_current_user] = lambda: admin
    try:
        with TestClient(app) as client:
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
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)
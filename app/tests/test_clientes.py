from copy import deepcopy
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock

from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.sql import Select

from app.api.dependencies import get_current_user
from app.config.config import get_db
from app.main import app
from app.modelos.cliente import Cliente
from app.modelos.pedido import Pedido
from app.modelos.producto import Producto
from app.modelos.usuario import Usuario
from app.modelos.variante import Variante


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


def _numeric_id(obj) -> int | float:
    val = getattr(obj, "id", None)
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return val
    return 0


def _build_memory_session():
    session = Mock()
    stores: dict[type, list] = {
        Cliente: [],
        Producto: [],
        Variante: [],
        Pedido: [],
    }
    next_ids: dict[type, int] = {cls: 1 for cls in stores}
    pending_adds: list = []
    snapshots: dict[int, dict] = {}

    for mod_name, attr_name in [
        ("app.modelos.detalle_pedido", "DetallePedido"),
        ("app.modelos.pedido", "DetallePedido"),
        ("app.modelos.pedido", "PedidoDetalle"),
    ]:
        try:
            mod = __import__(mod_name, fromlist=[attr_name])
            cls_detalle = getattr(mod, attr_name, None)
            if isinstance(cls_detalle, type):
                stores.setdefault(cls_detalle, [])
                next_ids.setdefault(cls_detalle, 1)
                break
        except ImportError:
            pass

    def _tomar_snapshot():
        snapshots.clear()
        for bucket in stores.values():
            for obj in bucket:
                try:
                    snapshots[id(obj)] = deepcopy(obj.__dict__)
                except Exception:
                    pass

    def _restaurar_snapshot():
        for bucket in stores.values():
            for obj in bucket:
                snap = snapshots.get(id(obj))
                if snap is not None:
                    try:
                        obj.__dict__.clear()
                        obj.__dict__.update(deepcopy(snap))
                    except Exception:
                        pass

    def _sanear_variante(obj):
        if obj is None or not isinstance(obj, Variante):
            return obj
        if isinstance(getattr(obj, "id", None), Mock):
            obj.id = 1
        if isinstance(getattr(obj, "stock", None), Mock):
            obj.stock = 2
        if isinstance(getattr(obj, "activo", None), Mock) or getattr(obj, "activo", None) is None:
            obj.activo = True
        if isinstance(getattr(obj, "sku", None), Mock) or not getattr(obj, "sku", None):
            obj.sku = f"SKU-{getattr(obj, 'id', 1)}"

        prod = getattr(obj, "producto", None)
        if prod is None:
            prod_id = getattr(obj, "producto_id", None)
            productos = stores.get(Producto, [])
            for p in productos:
                if getattr(p, "id", None) == prod_id:
                    prod = p
                    break
            if prod is None and productos:
                prod = productos[0]
            if prod is None:
                prod = Producto(
                    id=prod_id or 1,
                    nombre="Producto Demo",
                    precio=25.0,
                    activo=True,
                )
            obj.producto = prod
        else:
            if isinstance(getattr(prod, "activo", None), Mock) or getattr(prod, "activo", None) is None:
                prod.activo = True
            if isinstance(getattr(prod, "precio", None), Mock) or getattr(prod, "precio", None) is None:
                prod.precio = 25.0
        return obj

    def _sanear_objeto(obj):
        if obj is None:
            return obj
        if isinstance(obj, Variante):
            return _sanear_variante(obj)
        if isinstance(obj, Pedido):
            if getattr(obj, "fecha_creacion", None) is None or isinstance(
                getattr(obj, "fecha_creacion", None), Mock
            ):
                obj.fecha_creacion = datetime.now(timezone.utc)
            if not getattr(obj, "estado", None) or isinstance(getattr(obj, "estado", None), Mock):
                obj.estado = "pendiente"
        return obj

    def _model_for(obj) -> type | None:
        cls = type(obj)
        if cls in stores:
            return cls
        for known_cls in stores:
            if isinstance(obj, known_cls):
                return known_cls
        return None

    def _add(obj):
        if obj not in pending_adds:
            pending_adds.append(obj)

    def _normalizar_objetos_en_store():
        for bucket in stores.values():
            for obj in bucket:
                _sanear_objeto(obj)

    def _asignar_ids_pendientes():
        for obj in list(pending_adds):
            cls = _model_for(obj)
            target_cls = cls if cls is not None else type(obj)
            stores.setdefault(target_cls, [])
            next_ids.setdefault(target_cls, 1)

            if getattr(obj, "id", None) is None or isinstance(getattr(obj, "id", None), Mock):
                obj.id = next_ids[target_cls]
                next_ids[target_cls] += 1
            if target_cls in (Cliente, Producto, Variante) and getattr(obj, "activo", None) is None:
                obj.activo = True
            _sanear_objeto(obj)
            if obj not in stores[target_cls]:
                stores[target_cls].append(obj)

    def _validar_emails_unicos():
        seen_emails: dict[str, object] = {}
        for cli in stores.get(Cliente, []):
            raw_email = getattr(cli, "email", None)
            if not isinstance(raw_email, str):
                continue
            email_norm = raw_email.strip().lower()
            if not email_norm:
                continue
            if email_norm in seen_emails and seen_emails[email_norm] is not cli:
                diag = SimpleNamespace(constraint_name="clientes_email_key")
                orig = SimpleNamespace(sqlstate="23505", diag=diag)
                raise IntegrityError("duplicate email", params=None, orig=orig)
            seen_emails[email_norm] = cli

    def _flush():
        _asignar_ids_pendientes()
        _normalizar_objetos_en_store()

    def _commit():
        _asignar_ids_pendientes()
        _normalizar_objetos_en_store()
        try:
            _validar_emails_unicos()
        except IntegrityError:
            _restaurar_snapshot()
            pending_adds.clear()
            raise
        pending_adds.clear()
        _tomar_snapshot()

    def _rollback():
        _restaurar_snapshot()
        pending_adds.clear()

    def _refresh(obj):
        target_cls = _model_for(obj) or type(obj)
        next_ids.setdefault(target_cls, 1)
        if getattr(obj, "id", None) is None or isinstance(getattr(obj, "id", None), Mock):
            obj.id = next_ids[target_cls]
            next_ids[target_cls] += 1
        _sanear_objeto(obj)

    def _get(cls, ident):
        bucket = stores.get(cls, [])
        for item in bucket:
            item_id = getattr(item, "id", None)
            if not isinstance(item_id, Mock) and item_id == ident:
                return _sanear_objeto(item)
        return None

    class _ScalarsResult:
        def __init__(self, items):
            self._items = [_sanear_objeto(i) for i in items]

        def all(self):
            return list(self._items)

        def first(self):
            return self._items[0] if self._items else None

    class _ExecuteResult:
        def __init__(self, items):
            self._items = [_sanear_objeto(i) for i in items]

        def scalars(self):
            return _ScalarsResult(self._items)

        def scalar_one(self):
            if not self._items:
                raise LookupError("No row found for scalar_one()")
            return self._items[0]

        def scalar_one_or_none(self):
            return self._items[0] if self._items else None

        def all(self):
            return list(self._items)

    def _filtrar_items(stmt):
        target_cls = Cliente
        if isinstance(stmt, Select):
            for col_desc in stmt.column_descriptions:
                entity = col_desc.get("entity")
                if entity is not None:
                    target_cls = entity
                    break

        items = [_sanear_objeto(i) for i in stores.get(target_cls, [])]

        if isinstance(stmt, Select):
            compiled = stmt.compile()
            sql_compiled = str(compiled).lower()
            params = dict(getattr(compiled, "params", {}) or {})
            where_text = " ".join(str(c) for c in stmt._where_criteria).lower()

            int_params = [v for v in params.values() if isinstance(v, int) and not isinstance(v, bool)]
            if ".id =" in where_text and int_params:
                target_id = int_params[-1]
                items = [item for item in items if getattr(item, "id", None) == target_id]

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
                            item
                            for item in items
                            if bool(getattr(item, "activo", True)) is target_activo
                        ]

            if stmt._order_by_clauses:
                items = sorted(items, key=_numeric_id)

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

        return items

    def _scalars(stmt):
        return _ScalarsResult(_filtrar_items(stmt))

    def _scalar(stmt):
        items = _filtrar_items(stmt)
        return _sanear_objeto(items[0]) if items else None

    def _execute(stmt, *args, **kwargs):
        return _ExecuteResult(_filtrar_items(stmt))

    session.add.side_effect = _add
    session.flush.side_effect = _flush
    session.commit.side_effect = _commit
    session.rollback.side_effect = _rollback
    session.refresh.side_effect = _refresh
    session.get.side_effect = _get
    session.scalars.side_effect = _scalars
    session.scalar.side_effect = _scalar
    session.execute.side_effect = _execute
    return session


def _run_with_overrides(fn, *, user: Usuario | None = None, session=None):
    saved = app.dependency_overrides.copy()
    mem_session = session if session is not None else _build_memory_session()
    current_user = user if user is not None else _admin_user()
    app.dependency_overrides[get_db] = lambda: mem_session
    app.dependency_overrides[get_current_user] = lambda: current_user
    try:
        with TestClient(app) as client:
            fn(client)
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)


def test_registrar_cliente_valido():
    def _body(client):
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

    _run_with_overrides(_body)


def test_registrar_email_duplicado_devuelve_409():
    def _body(client):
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

    _run_with_overrides(_body)


def test_registrar_email_invalido_devuelve_422():
    def _body(client):
        respuesta = client.post(
            "/clientes/",
            json={"nombre": "Ana", "email": "esto-no-es-un-email"},
        )

        assert respuesta.status_code == 422

    _run_with_overrides(_body)


def test_registrar_nombre_vacio_devuelve_422():
    def _body(client):
        respuesta = client.post(
            "/clientes/",
            json={"nombre": "   ", "email": "ana.espacios@example.com"},
        )

        assert respuesta.status_code == 422

    _run_with_overrides(_body)


def test_actualizar_cliente_valido_devuelve_datos_actualizados():
    def _body(client):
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

    _run_with_overrides(_body)


def test_actualizar_email_duplicado_devuelve_409():
    def _body(client):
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

    _run_with_overrides(_body)


def test_actualizar_cliente_rechaza_datos_invalidos():
    def _body(client):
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

    _run_with_overrides(_body)


def test_actualizar_y_desactivar_cliente_inexistente_devuelve_404():
    def _body(client):
        actualizacion = client.patch(
            "/clientes/999999",
            json={"nombre": "Nombre nuevo"},
        )
        desactivacion = client.delete("/clientes/999999")

        assert actualizacion.status_code == 404
        assert desactivacion.status_code == 404

    _run_with_overrides(_body)


def test_desactivar_y_reactivar_cliente_conserva_filtros():
    def _body(client):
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

    _run_with_overrides(_body)


def test_desactivar_cliente_con_pedido_conserva_historial():
    def _body(client):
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

    _run_with_overrides(_body)
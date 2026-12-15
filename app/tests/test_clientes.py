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
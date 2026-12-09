# app/api/routers/pedido.py
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_admin
from app.config.config import get_db
from app.schemas.pedido import (
    EstadoPedido,
    PedidoCreate,
    PedidoOut,
    PedidoUpdateEstado,
)
from app.services import pedido_service

router = APIRouter(prefix="/pedidos", tags=["Pedidos"])


@router.post(
    "/",
    response_model=PedidoOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(get_current_user)],
)
def crear_pedido(datos: PedidoCreate, db: Session = Depends(get_db)) -> PedidoOut:
    try:
        return pedido_service.crear_pedido(db, datos)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get(
    "/",
    response_model=list[PedidoOut],
    dependencies=[Depends(require_admin)],
)
def listar_pedidos(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    estado: EstadoPedido | None = None,
    db: Session = Depends(get_db),
) -> list[PedidoOut]:
    return pedido_service.listar_pedidos(
        db,
        skip=skip,
        limit=limit,
        estado=estado,
    )


@router.get(
    "/{pedido_id}",
    response_model=PedidoOut,
    dependencies=[Depends(get_current_user)],
)
def obtener_pedido(pedido_id: int, db: Session = Depends(get_db)) -> PedidoOut:
    pedido = pedido_service.obtener_pedido(db, pedido_id)
    if pedido is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pedido no encontrado")
    return pedido


@router.patch(
    "/{pedido_id}/estado",
    response_model=PedidoOut,
    dependencies=[Depends(require_admin)],
)
def cambiar_estado_pedido(
    pedido_id: int, datos: PedidoUpdateEstado, db: Session = Depends(get_db)
) -> PedidoOut:
    pedido = pedido_service.cambiar_estado_pedido(db, pedido_id, datos)
    if pedido is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pedido no encontrado")
    return pedido
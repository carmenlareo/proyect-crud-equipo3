from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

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
    "/", response_model=PedidoOut, status_code=status.HTTP_201_CREATED,
    summary="Crear pedido con descuento seguro de stock",
    description="Cliente, producto y variantes deben estar activos. Agrupa variantes repetidas. "
                "Toma precios del servidor y guarda pedido, líneas y stock en una transacción. "
                "Devuelve subtotales y total históricos. No deduplica reintentos de la petición.",
    responses={404: {"description": "Cliente o variante inexistente"},
               409: {"description": "Registro inactivo o stock insuficiente"},
               422: {"description": "Cantidades, identificadores o campos inválidos"}},
)
def crear_pedido(datos: PedidoCreate, db: Session = Depends(get_db)) -> PedidoOut:
    return pedido_service.crear_pedido(db, datos)


@router.get("/", response_model=list[PedidoOut])
def listar_pedidos(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    estado: EstadoPedido | None = None,
    db: Session = Depends(get_db),
) -> list[PedidoOut]:
    return pedido_service.listar_pedidos(db, skip=skip, limit=limit, estado=estado)


@router.get("/{pedido_id}", response_model=PedidoOut)
def obtener_pedido(pedido_id: int, db: Session = Depends(get_db)) -> PedidoOut:
    pedido = pedido_service.obtener_pedido(db, pedido_id)
    if pedido is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pedido no encontrado")
    return pedido


@router.patch(
    "/{pedido_id}/estado", response_model=PedidoOut,
    summary="Cambiar el estado de un pedido pendiente",
    description='Enviar {"estado": "cancelado"} para cancelar y devolver todas las unidades una vez. '
                "Repetir el estado actual devuelve 200 sin repetir efectos. "
                "No se permite cambiar un estado terminal por otro ni reabrir el pedido. "
                "Completar conserva el stock ya descontado.",
    responses={404: {"description": "Pedido inexistente"},
               409: {"description": "Transición inválida o devolución fuera del límite"},
               422: {"description": "Estado inválido o campos adicionales"}},
)
def cambiar_estado_pedido(
    pedido_id: int, datos: PedidoUpdateEstado, db: Session = Depends(get_db)
) -> PedidoOut:
    pedido = pedido_service.cambiar_estado_pedido(db, pedido_id, datos)
    if pedido is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pedido no encontrado")
    return pedido
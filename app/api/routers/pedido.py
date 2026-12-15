import csv
from io import StringIO
from fastapi.responses import Response

# app/api/routers/pedido.py
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_roles
from app.config.config import get_db
from app.modelos.usuario import Usuario
from app.schemas.pedido import (
    EstadoPedido,
    PedidoCreate,
    PedidoOut,
    PedidoPagina,
    PedidoUpdateEstado,
)
from app.services import pedido_service

router = APIRouter(prefix="/pedidos", tags=["Pedidos"])


@router.post(
    "/",
    response_model=PedidoOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles("admin", "usuario"))],
    summary="Crear pedido con descuento seguro de stock",
    description=(
        "Cliente, producto y variantes deben estar activos. Agrupa variantes repetidas. "
        "Toma precios del servidor y guarda pedido, líneas y stock en una transacción. "
        "Devuelve subtotales y total históricos. No deduplica reintentos de la petición."
    ),
    responses={
        403: {"description": "El cliente no está vinculado al usuario actual"},
        404: {"description": "Cliente o variante inexistente"},
        409: {"description": "Registro inactivo o stock insuficiente"},
        422: {"description": "Cantidades, identificadores o campos inválidos"},
    },
)
def crear_pedido(
    datos: PedidoCreate,
    current_user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PedidoOut:
    return pedido_service.crear_pedido(db, datos, current_user=current_user)


@router.get(
    "/",
    response_model=PedidoPagina,
    dependencies=[Depends(require_roles("admin", "usuario"))],
    summary="Filtrar y paginar pedidos",
    description=(
        "Filtra opcionalmente por cliente, estado y rango de fechas. "
        "Si el rol es 'usuario', solo devuelve los pedidos asociados a su ficha de cliente. "
        "fecha_desde y fecha_hasta deben ser fechas ISO 8601 con zona horaria; "
        "ambos límites son inclusivos y fecha_desde no puede superar fecha_hasta. "
        "Los resultados se ordenan por fecha de creación e ID descendentes. "
        "total cuenta todas las coincidencias filtradas antes de aplicar skip y limit."
    ),
    responses={422: {"description": "Parámetros de consulta inválidos"}},
)
def listar_pedidos(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    cliente_id: int | None = Query(default=None, gt=0),
    estado: EstadoPedido | None = None,
    fecha_desde: datetime | None = None,
    fecha_hasta: datetime | None = None,
    current_user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PedidoPagina:
    fechas = (fecha_desde, fecha_hasta)
    if any(fecha is not None and fecha.utcoffset() is None for fecha in fechas):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Las fechas deben incluir zona horaria",
        )
    if fecha_desde is not None and fecha_hasta is not None and fecha_desde > fecha_hasta:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="fecha_desde no puede ser posterior a fecha_hasta",
        )

    return pedido_service.listar_pedidos(
        db,
        current_user=current_user,
        skip=skip,
        limit=limit,
        cliente_id=cliente_id,
        estado=estado,
        fecha_desde=fecha_desde,
        fecha_hasta=fecha_hasta,
    )


def _proteger_formula_csv(valor: str) -> str:
    if valor.lstrip().startswith(("=", "+", "-", "@")):
        return f"'{valor}"
    return valor


@router.get(
    "/exportar",
    response_class=Response,
    response_model=None,
    dependencies=[Depends(require_roles("admin", "usuario"))],
    summary="Exportar pedidos a CSV",
    description=(
        "Descarga los pedidos permitidos para el usuario actual que coinciden con los filtros de cliente, "
        "estado y fechas. No aplica skip ni limit. El archivo pedidos.csv se "
        "genera en UTF-8 con BOM e incluye las columnas id, fecha_creacion, "
        "cliente, estado y total histórico."
    ),
    responses={
        200: {
            "description": "Archivo CSV descargable",
            "content": {
                "text/csv": {
                    "schema": {"type": "string", "format": "binary"}
                }
            },
        },
        422: {"description": "Parámetros de consulta inválidos"},
    },
)
def exportar_pedidos_csv(
    cliente_id: int | None = Query(default=None, gt=0),
    estado: EstadoPedido | None = None,
    fecha_desde: datetime | None = None,
    fecha_hasta: datetime | None = None,
    current_user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    fechas = (fecha_desde, fecha_hasta)
    if any(fecha is not None and fecha.utcoffset() is None for fecha in fechas):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Las fechas deben incluir zona horaria",
        )
    if fecha_desde is not None and fecha_hasta is not None and fecha_desde > fecha_hasta:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="fecha_desde no puede ser posterior a fecha_hasta",
        )

    pedidos = pedido_service.listar_pedidos_para_exportar(
        db,
        current_user=current_user,
        cliente_id=cliente_id,
        estado=estado,
        fecha_desde=fecha_desde,
        fecha_hasta=fecha_hasta,
    )

    archivo = StringIO(newline="")
    writer = csv.writer(archivo)
    writer.writerow(["id", "fecha_creacion", "cliente", "estado", "total"])

    for pedido in pedidos:
        datos = PedidoOut.model_validate(pedido)
        writer.writerow(
            [
                datos.id,
                datos.fecha_creacion.isoformat(),
                _proteger_formula_csv(datos.cliente.nombre),
                datos.estado,
                f"{datos.total:.2f}",
            ]
        )

    return Response(
        content=archivo.getvalue().encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="pedidos.csv"'},
    )


@router.get(
    "/{pedido_id}",
    response_model=PedidoOut,
    dependencies=[Depends(require_roles("admin", "usuario"))],
    summary="Consultar pedido por ID",
    responses={
        403: {"description": "El pedido no pertenece al usuario actual"},
        404: {"description": "Pedido no encontrado"},
    },
)
def obtener_pedido(
    pedido_id: int,
    current_user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PedidoOut:
    pedido = pedido_service.obtener_pedido(db, pedido_id, current_user=current_user)
    if pedido is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pedido no encontrado")
    return pedido


@router.patch(
    "/{pedido_id}/estado",
    response_model=PedidoOut,
    dependencies=[Depends(require_roles("admin", "usuario"))],
    summary="Cambiar el estado de un pedido pendiente",
    description=(
        'Enviar {"estado": "cancelado"} para cancelar y devolver todas las unidades una vez. '
        "Repetir el estado actual devuelve 200 sin repetir efectos. "
        "No se permite cambiar un estado terminal por otro ni reabrir el pedido. "
        "Completar conserva el stock ya descontado."
    ),
    responses={
        403: {"description": "El pedido no pertenece al usuario actual"},
        404: {"description": "Pedido inexistente"},
        409: {"description": "Transición inválida o devolución fuera del límite"},
        422: {"description": "Estado inválido o campos adicionales"},
    },
)
def cambiar_estado_pedido(
    pedido_id: int,
    datos: PedidoUpdateEstado,
    current_user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PedidoOut:
    pedido = pedido_service.cambiar_estado_pedido(
        db, pedido_id, datos, current_user=current_user
    )
    if pedido is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pedido no encontrado")
    return pedido

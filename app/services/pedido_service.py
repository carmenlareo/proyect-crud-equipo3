from app.services.events import EventNotice, publish_committed
from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.modelos.cliente import Cliente
from app.modelos.detalle_pedido import DetallePedido
from app.modelos.pedido import Pedido
from app.modelos.usuario import Usuario
from app.modelos.variante import Variante
from app.schemas.pedido import (
    PedidoCreate,
    PedidoOut,
    PedidoPagina,
    PedidoUpdateEstado,
)
from app.schemas.variante import MAX_STOCK
from app.utils.exceptions import ConflictoError, RecursoNoEncontradoError


def _es_admin(usuario: Usuario) -> bool:
    return usuario.rol == "admin"


def _usuario_es_dueno_pedido(db: Session, pedido: Pedido, usuario: Usuario | None) -> bool:
    if usuario is None or _es_admin(usuario):
        return True
    cliente = pedido.cliente or db.get(Cliente, pedido.cliente_id)
    return cliente is not None and cliente.usuario_id == usuario.id


def crear_pedido(
    db: Session,
    datos: PedidoCreate,
    current_user: Usuario | None = None,
) -> PedidoOut:
    try:
        cliente = db.get(Cliente, datos.cliente_id)
        if cliente is None:
            raise RecursoNoEncontradoError("El cliente indicado no existe")
        if not cliente.activo:
            raise ConflictoError("El cliente está inactivo")

        if current_user is not None and not _es_admin(current_user):
            # The supplied ID is not proof of ownership. An unlinked legacy
            # customer must not be claimed by placing an order.
            if cliente.usuario_id != current_user.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="No tienes permiso para crear pedidos con este cliente",
                )

        lineas = []
        # El schema agrupa las repetidas; ordenar también aquí fija el orden de bloqueo.
        for item in sorted(datos.detalles, key=lambda detalle: detalle.variante_id):
            variante = db.scalar(
                select(Variante)
                .options(selectinload(Variante.producto))
                .where(Variante.id == item.variante_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if variante is None:
                raise RecursoNoEncontradoError(f"La variante {item.variante_id} no existe")
            if not variante.activo or not variante.producto.activo:
                raise ConflictoError(f"La variante {variante.sku} o su producto no están activos")
            if variante.stock < item.cantidad:
                raise ConflictoError(
                    f"Stock insuficiente para {variante.sku}: disponible {variante.stock}, solicitado {item.cantidad}"
                )
            lineas.append((variante, item.cantidad))

        pedido = Pedido(cliente_id=cliente.id, estado="pendiente", detalles=[])
        db.add(pedido)
        for variante, cantidad in lineas:
            variante.stock -= cantidad
            pedido.detalles.append(
                DetallePedido(
                    variante_id=variante.id,
                    cantidad=cantidad,
                    precio_unitario=variante.producto.precio,
                )
            )

        db.flush()  # Obtiene IDs y fecha, sin confirmar todavía.
        resultado = PedidoOut.model_validate(pedido)
        db.commit()
        publish_committed(db, [EventNotice(type='stock.changed', id=line.variante_id)
            for line in resultado.detalles] + [EventNotice(type='pedido.changed', id=resultado.id)])
        return resultado
    except Exception:
        db.rollback()
        raise


def _filtros_pedidos(
    cliente_id: int | None,
    estado: str | None,
    fecha_desde: datetime | None,
    fecha_hasta: datetime | None,
    current_user: Usuario | None = None,
) -> list:
    filtros = []
    if current_user is not None and not _es_admin(current_user):
        filtros.append(Pedido.cliente.has(Cliente.usuario_id == current_user.id))
    if cliente_id is not None:
        filtros.append(Pedido.cliente_id == cliente_id)
    if estado is not None:
        filtros.append(Pedido.estado == estado)
    if fecha_desde is not None:
        filtros.append(Pedido.fecha_creacion >= fecha_desde)
    if fecha_hasta is not None:
        filtros.append(Pedido.fecha_creacion <= fecha_hasta)
    return filtros


def _consulta_pedidos():
    return (
        select(Pedido)
        .options(
            selectinload(Pedido.cliente),
            selectinload(Pedido.detalles)
            .selectinload(DetallePedido.variante)
            .selectinload(Variante.producto),
        )
        .order_by(Pedido.fecha_creacion.desc(), Pedido.id.desc())
    )


def listar_pedidos(
    db: Session,
    current_user: Usuario | None = None,
    skip: int = 0,
    limit: int = 100,
    cliente_id: int | None = None,
    estado: str | None = None,
    fecha_desde: datetime | None = None,
    fecha_hasta: datetime | None = None,
) -> PedidoPagina:
    filtros = _filtros_pedidos(cliente_id, estado, fecha_desde, fecha_hasta, current_user)
    total = db.scalar(select(func.count(Pedido.id)).where(*filtros)) or 0
    stmt = _consulta_pedidos().where(*filtros).offset(skip).limit(limit)
    items = list(db.scalars(stmt).all())
    return PedidoPagina(items=items, total=total, skip=skip, limit=limit)


def listar_pedidos_para_exportar(
    db: Session,
    current_user: Usuario | None = None,
    cliente_id: int | None = None,
    estado: str | None = None,
    fecha_desde: datetime | None = None,
    fecha_hasta: datetime | None = None,
) -> list[Pedido]:
    filtros = _filtros_pedidos(cliente_id, estado, fecha_desde, fecha_hasta, current_user)
    stmt = _consulta_pedidos().where(*filtros)
    return list(db.scalars(stmt).all())


def obtener_pedido(
    db: Session,
    pedido_id: int,
    current_user: Usuario | None = None,
) -> Pedido | None:
    stmt = (
        select(Pedido)
        .options(
            selectinload(Pedido.cliente),
            selectinload(Pedido.detalles),
        )
        .where(Pedido.id == pedido_id)
    )
    pedido = db.execute(stmt).scalar_one_or_none()
    if pedido is None:
        return None

    if not _usuario_es_dueno_pedido(db, pedido, current_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes permiso para consultar este pedido",
        )

    return pedido


def cambiar_estado_pedido(
    db: Session,
    pedido_id: int,
    datos: PedidoUpdateEstado,
    current_user: Usuario | None = None,
) -> PedidoOut | None:
    try:
        # Compartir el bloqueo con los demás cambios de estado evita que una
        # cancelación concurrente reabra o modifique un pedido ya completado.
        pedido = db.scalar(
            select(Pedido)
            .options(
                selectinload(Pedido.cliente),
                selectinload(Pedido.detalles),
            )
            .where(Pedido.id == pedido_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if pedido is None:
            return None

        if not _usuario_es_dueno_pedido(db, pedido, current_user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No tienes permiso para modificar este pedido",
            )

        nuevo_estado = datos.estado
        changed = pedido.estado != nuevo_estado
        if changed:
            if pedido.estado != "pendiente":
                raise ConflictoError("Solo se puede cambiar el estado de un pedido pendiente")

            if nuevo_estado == "cancelado":
                # Pedido y variantes permanecen bloqueados hasta confirmar toda la devolución.
                for detalle in sorted(pedido.detalles, key=lambda linea: linea.variante_id):
                    variante = db.scalar(
                        select(Variante)
                        .where(Variante.id == detalle.variante_id)
                        .with_for_update()
                        .execution_options(populate_existing=True)
                    )
                    if variante is None:
                        raise ConflictoError("No se puede devolver stock: falta una variante del pedido")
                    nuevo_stock = variante.stock + detalle.cantidad
                    if nuevo_stock > MAX_STOCK:
                        raise ConflictoError("La devolución supera el máximo de stock permitido")
                    variante.stock = nuevo_stock
            pedido.estado = nuevo_estado

        db.flush()
        resultado = PedidoOut.model_validate(pedido)
        db.commit()  # Libera el bloqueo, también si se repite el mismo estado.
        if changed:
            notices = [EventNotice(type='pedido.changed', id=resultado.id)]
            if nuevo_estado == 'cancelado':
                notices += [EventNotice(type='stock.changed', id=line.variante_id) for line in resultado.detalles]
            publish_committed(db, notices)
        return resultado
    except Exception:
        db.rollback()
        raise

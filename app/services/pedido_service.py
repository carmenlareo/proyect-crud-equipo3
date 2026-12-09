from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.utils.exceptions import ConflictoError, RecursoNoEncontradoError
from app.modelos.cliente import Cliente
from app.modelos.detalle_pedido import DetallePedido
from app.modelos.pedido import Pedido
from app.modelos.variante import Variante
from app.schemas.pedido import PedidoCreate, PedidoUpdateEstado


def crear_pedido(db: Session, datos: PedidoCreate) -> Pedido:
    cliente = db.get(Cliente, datos.cliente_id)
    if cliente is None:
        raise RecursoNoEncontradoError("El cliente indicado no existe")
    if not cliente.activo:
        raise ConflictoError("El cliente está inactivo")

    try:
        pedido = Pedido(cliente_id=datos.cliente_id, estado="pendiente")
        db.add(pedido)
        db.flush()  # Obtiene pedido.id antes de insertar detalles

        for item in datos.detalles:
            stmt = (
                select(Variante)
                .options(selectinload(Variante.producto))
                .where(Variante.id == item.variante_id)
                .with_for_update()
            )
            variante = db.scalar(stmt)
            if variante is None:
                raise RecursoNoEncontradoError(f"La variante {item.variante_id} no existe")
            if not variante.activo or not variante.producto.activo:
                raise ConflictoError(f"La variante {variante.sku} o su producto no están activos")
            if variante.stock < item.cantidad:
                raise ConflictoError(
                    f"Stock insuficiente para {variante.sku}: disponible {variante.stock}, solicitado {item.cantidad}"
                )

            variante.stock -= item.cantidad

            detalle = DetallePedido(
                pedido_id=pedido.id,
                variante_id=variante.id,
                cantidad=item.cantidad,
                precio_unitario=variante.producto.precio,
            )
            db.add(detalle)

        db.commit()
    except Exception:
        db.rollback()
        raise

    stmt_pedido = (
        select(Pedido)
        .options(selectinload(Pedido.detalles))
        .where(Pedido.id == pedido.id)
    )
    return db.execute(stmt_pedido).scalar_one()


def listar_pedidos(
    db: Session,
    skip: int = 0,
    limit: int = 100,
    estado: str | None = None,
) -> list[Pedido]:
    stmt = select(Pedido).options(selectinload(Pedido.detalles))
    if estado is not None:
        stmt = stmt.where(Pedido.estado == estado)
    stmt = stmt.order_by(Pedido.fecha_creacion.desc(), Pedido.id.desc()).offset(skip).limit(limit)
    return list(db.scalars(stmt).all())


def obtener_pedido(db: Session, pedido_id: int) -> Pedido | None:
    stmt = (
        select(Pedido)
        .options(selectinload(Pedido.detalles))
        .where(Pedido.id == pedido_id)
    )
    return db.execute(stmt).scalar_one_or_none()


def cambiar_estado_pedido(
    db: Session,
    pedido_id: int,
    datos: PedidoUpdateEstado,
) -> Pedido | None:
    pedido = obtener_pedido(db, pedido_id)
    if pedido is None:
        return None

    nuevo_estado = datos.estado
    if pedido.estado == nuevo_estado:
        return pedido

    # Si se cancela un pedido que no estaba cancelado, devolvemos el stock
    if nuevo_estado == "cancelado" and pedido.estado != "cancelado":
        try:
            for detalle in pedido.detalles:
                variante = db.scalar(
                    select(Variante)
                    .where(Variante.id == detalle.variante_id)
                    .with_for_update()
                )
                if variante is not None:
                    variante.stock += detalle.cantidad
            pedido.estado = nuevo_estado
            db.commit()
        except IntegrityError:
            db.rollback()
            raise
    else:
        pedido.estado = nuevo_estado
        db.commit()

    db.refresh(pedido)
    return pedido
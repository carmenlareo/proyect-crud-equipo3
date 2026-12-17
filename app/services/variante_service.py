from app.services.events import EventNotice, publish_committed
from sqlalchemy import and_, select
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import Session

from app.utils.exceptions import ConflictoError, RecursoNoEncontradoError
from app.modelos.producto import Producto
from app.modelos.variante import Variante
from app.schemas.variante import (
    MAX_STOCK,
    ColorPermitido,
    TallaPermitida,
    VarianteCreate,
    VarianteOut,
    VarianteUpdate,
)


def crear_variante(db: Session, datos: VarianteCreate) -> Variante:
    producto = db.get(Producto, datos.producto_id)
    if producto is None:
        raise RecursoNoEncontradoError("El producto indicado no existe")

    # Omitimos sku: PostgreSQL lo genera mediante trg_sku_variante.
    variante = Variante(
        producto_id=datos.producto_id,
        talla=datos.talla,
        color=datos.color,
        stock=datos.stock,
        activo=datos.activo,
    )
    db.add(variante)
    try:
        db.commit()
    except (IntegrityError, ProgrammingError):
        db.rollback()
        raise

    db.refresh(variante)
    publish_committed(db, [EventNotice(type='stock.changed', id=variante.id)])
    return variante


def listar_variantes(
    db: Session,
    skip: int = 0,
    limit: int = 100,
    producto_id: int | None = None,
    solo_activas: bool = False,
    activo: bool | None = None,
    talla: TallaPermitida | None = None,
    color: ColorPermitido | None = None,
    disponible: bool | None = None,
) -> list[Variante]:
    stmt = select(Variante)
    if producto_id is not None:
        stmt = stmt.where(Variante.producto_id == producto_id)
    if activo is not None:
        stmt = stmt.where(Variante.activo.is_(activo))
    elif solo_activas:
        stmt = stmt.where(Variante.activo.is_(True))
    if talla is not None:
        stmt = stmt.where(Variante.talla == talla)
    if color is not None:
        stmt = stmt.where(Variante.color == color)
    if disponible is not None:
        stmt = stmt.join(Variante.producto)
        condicion_disponible = and_(
            Producto.activo.is_(True),
            Variante.activo.is_(True),
            Variante.stock > 0,
        )
        if disponible:
            stmt = stmt.where(condicion_disponible)
        else:
            stmt = stmt.where(~condicion_disponible)
    stmt = stmt.order_by(Variante.id.asc()).offset(skip).limit(limit)
    return list(db.scalars(stmt).all())


def obtener_variante(db: Session, variante_id: int) -> Variante | None:
    return db.get(Variante, variante_id)


def obtener_variante_por_sku(db: Session, sku: str) -> Variante | None:
    return db.scalar(select(Variante).where(Variante.sku == sku))


def actualizar_variante(
    db: Session,
    variante_id: int,
    datos: VarianteUpdate,
) -> Variante | None:
    variante = db.get(Variante, variante_id)
    if variante is None:
        return None

    cambios = datos.model_dump(exclude_unset=True)
    for campo, valor in cambios.items():
        setattr(variante, campo, valor)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise

    db.refresh(variante)
    return variante

def cambiar_stock(db: Session, variante_id: int, cantidad: int) -> VarianteOut:
    """Aplica una variación bajo bloqueo de fila hasta commit o rollback."""
    try:
        variante = db.scalar(
            select(Variante)
            .where(Variante.id == variante_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if variante is None:
            raise RecursoNoEncontradoError("Variante no encontrada")

        nuevo_stock = variante.stock + cantidad
        if nuevo_stock < 0:
            raise ConflictoError("Stock insuficiente para aplicar el ajuste")
        if nuevo_stock > MAX_STOCK:
            raise ConflictoError("El resultado supera el máximo de stock permitido")

        variante.stock = nuevo_stock
        db.flush()
        # Captura el resultado de ESTA operación antes de liberar el bloqueo.
        resultado = VarianteOut.model_validate(variante)
        db.commit()
        publish_committed(db, [EventNotice(type='stock.changed', id=resultado.id)])
        return resultado
    except Exception:
        db.rollback()
        raise

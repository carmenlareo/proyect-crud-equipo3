from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import Session

from app.utils.exceptions import RecursoNoEncontradoError
from app.modelos.producto import Producto
from app.modelos.variante import Variante
from app.schemas.variante import VarianteCreate, VarianteUpdate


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
    return variante


def listar_variantes(
    db: Session,
    skip: int = 0,
    limit: int = 100,
    producto_id: int | None = None,
    solo_activas: bool = False,
    activo: bool | None = None,
) -> list[Variante]:
    stmt = select(Variante)
    if producto_id is not None:
        stmt = stmt.where(Variante.producto_id == producto_id)
    if activo is not None:
        stmt = stmt.where(Variante.activo.is_(activo))
    elif solo_activas:
        stmt = stmt.where(Variante.activo.is_(True))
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
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import Session

from app.modelos.producto import Producto
from app.modelos.variante import Variante
from app.schemas.variante import VarianteCreate, VarianteUpdate


def crear_variante(db: Session, datos: VarianteCreate) -> Variante:
    producto = db.get(Producto, datos.producto_id)
    if producto is None:
        raise LookupError("El producto indicado no existe")

    # El trigger trg_sku_variante sobreescribirá sku en PostgreSQL antes de insertar
    variante = Variante(
        producto_id=datos.producto_id,
        sku="",
        talla=datos.talla,
        color=datos.color,
        stock=datos.stock,
        activo=datos.activo,
    )
    db.add(variante)
    try:
        db.commit()
    except (IntegrityError, ProgrammingError) as exc:
        db.rollback()
        raise ValueError(f"No se pudo crear la variante: {exc.orig}") from exc

    db.refresh(variante)
    return variante


def listar_variantes(
    db: Session,
    skip: int = 0,
    limit: int = 100,
    producto_id: int | None = None,
    solo_activas: bool = False,
) -> list[Variante]:
    stmt = select(Variante)
    if producto_id is not None:
        stmt = stmt.where(Variante.producto_id == producto_id)
    if solo_activas:
        stmt = stmt.where(Variante.activo.is_(True))
    stmt = stmt.order_by(Variante.id.asc()).offset(skip).limit(limit)
    return list(db.scalars(stmt).all())


def obtener_variante(db: Session, variante_id: int) -> Variante | None:
    return db.get(Variante, variante_id)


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
    except IntegrityError as exc:
        db.rollback()
        raise ValueError(f"No se pudo actualizar la variante: {exc.orig}") from exc

    db.refresh(variante)
    return variante
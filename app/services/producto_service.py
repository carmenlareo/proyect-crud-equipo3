from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modelos.producto import Producto
from app.schemas.producto import ProductoCreate, ProductoUpdate
from app.utils.exceptions import ConflictoError


def crear_producto(db: Session, datos: ProductoCreate) -> Producto:
    producto = Producto(
        nombre=datos.nombre,
        marca=datos.marca,
        descripcion=datos.descripcion,
        precio=datos.precio,
        activo=datos.activo,
    )
    db.add(producto)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise
    db.refresh(producto)
    return producto


def listar_productos(
    db: Session,
    skip: int = 0,
    limit: int = 100,
    solo_activos: bool = False,
) -> list[Producto]:
    stmt = select(Producto)
    if solo_activos:
        stmt = stmt.where(Producto.activo.is_(True))
    stmt = stmt.order_by(Producto.id.asc()).offset(skip).limit(limit)
    return list(db.scalars(stmt).all())


def obtener_producto(db: Session, producto_id: int) -> Producto | None:
    return db.get(Producto, producto_id)


def actualizar_producto(
    db: Session,
    producto_id: int,
    datos: ProductoUpdate,
) -> Producto | None:
    producto = db.get(Producto, producto_id)
    if producto is None:
        return None

    cambios = datos.model_dump(exclude_unset=True)

    if "nombre" in cambios and cambios["nombre"] != producto.nombre:
        raise ConflictoError(
            "No se puede cambiar el nombre del modelo porque "
            "forma parte de su identidad y de la generación del SKU"
        )

    for campo, valor in cambios.items():
        setattr(producto, campo, valor)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise
    db.refresh(producto)
    return producto
from fastapi import HTTPException
from app.modelos.usuario import Usuario
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.utils.exceptions import ConflictoError
from app.modelos.cliente import Cliente
from app.schemas.cliente import ClienteCreate, ClienteUpdate


def crear_cliente(
    db: Session, datos: ClienteCreate, current_user: Usuario | None = None,
) -> Cliente:
    owner = None
    if current_user is not None and current_user.rol != "admin":
        if datos.email != current_user.email:
            raise HTTPException(status_code=403, detail="Solo puedes crear una ficha con el correo de tu cuenta")
        owner = current_user.id
    cliente = Cliente(
        nombre=datos.nombre,
        email=datos.email,
        telefono=datos.telefono,
        activo=datos.activo,
        usuario_id=owner,
    )
    db.add(cliente)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        # Solo la restricción del email identifica este conflicto concreto.
        diagnostic = getattr(exc.orig, "diag", None)
        if (getattr(exc.orig, "sqlstate", None) == "23505"
                and getattr(diagnostic, "constraint_name", None) == "clientes_email_key"):
            raise ConflictoError("Ya existe un cliente con ese email") from None
        raise
    db.refresh(cliente)
    return cliente


def listar_clientes(
    db: Session,
    skip: int = 0,
    limit: int = 100,
    solo_activos: bool = False,
) -> list[Cliente]:
    stmt = select(Cliente)
    if solo_activos:
        stmt = stmt.where(Cliente.activo.is_(True))
    stmt = stmt.order_by(Cliente.id.asc()).offset(skip).limit(limit)
    return list(db.scalars(stmt).all())


def obtener_cliente(db: Session, cliente_id: int) -> Cliente | None:
    return db.get(Cliente, cliente_id)


def obtener_cliente_por_usuario(db: Session, usuario_id: int) -> Cliente | None:
    stmt = select(Cliente).where(Cliente.usuario_id == usuario_id)
    return db.scalar(stmt)


def actualizar_cliente(
    db: Session,
    cliente_id: int,
    datos: ClienteUpdate,
) -> Cliente | None:
    cliente = db.get(Cliente, cliente_id)
    if cliente is None:
        return None

    cambios = datos.model_dump(exclude_unset=True)
    for campo, valor in cambios.items():
        setattr(cliente, campo, valor)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        # Solo la restricción del email identifica este conflicto concreto.
        diagnostic = getattr(exc.orig, "diag", None)
        if (getattr(exc.orig, "sqlstate", None) == "23505"
                and getattr(diagnostic, "constraint_name", None) == "clientes_email_key"):
            raise ConflictoError("Ya existe un cliente con ese email") from None
        raise
    db.refresh(cliente)
    return cliente


def desactivar_cliente(db: Session, cliente_id: int) -> Cliente | None:
    cliente = db.get(Cliente, cliente_id)
    if cliente is None:
        return None
    cliente.activo = False
    db.commit()
    db.refresh(cliente)
    return cliente
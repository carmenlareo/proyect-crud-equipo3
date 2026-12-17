from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_roles
from app.config.config import get_db
from app.modelos.usuario import Usuario
from app.schemas.cliente import ClienteCreate, ClienteOut, ClienteUpdate
from app.services import cliente_service

router = APIRouter(prefix="/clientes", tags=["Clientes"])


@router.post(
    "/",
    response_model=ClienteOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles("admin", "usuario"))],
    summary="Registrar cliente",
    description="El administrador registra fichas; el usuario solo crea su propia ficha nueva, "
                "con su correo de cuenta y vinculada por el servidor. No reclama fichas anteriores.",
    responses={409: {"description": "Ya existe un cliente con ese correo electrónico."}},
)
def crear_cliente(
    datos: ClienteCreate,
    current_user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ClienteOut:
    try:
        return cliente_service.crear_cliente(db, datos, current_user=current_user)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get(
    "/",
    response_model=list[ClienteOut],
    dependencies=[Depends(require_roles("admin"))],
    summary="Listar clientes",
    description=(
        "Devuelve clientes ordenados por ID ascendente. Incluye activos e "
        "inactivos por defecto; usa solo_activos=true para filtrar los activos. "
        "skip debe ser >= 0 y limit debe estar entre 1 y 200."
    ),
)
def listar_clientes(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    solo_activos: bool = False,
    db: Session = Depends(get_db),
) -> list[ClienteOut]:
    return cliente_service.listar_clientes(
        db, skip=skip, limit=limit, solo_activos=solo_activos
    )


@router.get(
    "/me",
    response_model=ClienteOut,
    dependencies=[Depends(require_roles("admin", "usuario"))],
    summary="Consultar ficha de cliente del usuario actual",
    description="Devuelve la ficha de cliente vinculada al usuario autenticado.",
    responses={404: {"description": "El usuario no tiene una ficha de cliente asociada"}},
)
def obtener_mi_cliente(
    current_user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ClienteOut:
    cliente = cliente_service.obtener_cliente_por_usuario(db, current_user.id)
    if cliente is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="El usuario no tiene una ficha de cliente asociada. Solicita al administrador que revise la vinculación.",
        )
    return cliente


@router.get(
    "/{cliente_id}",
    response_model=ClienteOut,
    dependencies=[Depends(require_roles("admin"))],
    summary="Consultar cliente por ID",
    responses={404: {"description": "Cliente no encontrado"}},
)
def obtener_cliente(cliente_id: int, db: Session = Depends(get_db)) -> ClienteOut:
    cliente = cliente_service.obtener_cliente(db, cliente_id)
    if cliente is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cliente no encontrado",
        )
    return cliente


@router.patch(
    "/{cliente_id}",
    response_model=ClienteOut,
    dependencies=[Depends(require_roles("admin"))],
    summary="Actualizar o reactivar cliente",
    description=(
        "Actualiza los campos enviados. El correo se normaliza. "
        'Para reactivar un cliente, envía {"activo": true}.'
    ),
    responses={
        404: {"description": "Cliente no encontrado"},
        409: {"description": "El correo ya está en uso"},
        422: {"description": "Datos inválidos"},
    },
)
def actualizar_cliente(
    cliente_id: int, datos: ClienteUpdate, db: Session = Depends(get_db)
) -> ClienteOut:
    try:
        cliente = cliente_service.actualizar_cliente(db, cliente_id, datos)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    if cliente is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cliente no encontrado")
    return cliente


@router.delete(
    "/{cliente_id}",
    response_model=ClienteOut,
    dependencies=[Depends(require_roles("admin"))],
    summary="Desactivar cliente",
    description=(
        "Desactiva el cliente sin borrar su historial. "
        "Puede reactivarse mediante PATCH con {'activo': true}."
    ),
    responses={404: {"description": "Cliente no encontrado"}},
)
def desactivar_cliente(cliente_id: int, db: Session = Depends(get_db)) -> ClienteOut:
    cliente = cliente_service.desactivar_cliente(db, cliente_id)
    if cliente is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cliente no encontrado")
    return cliente
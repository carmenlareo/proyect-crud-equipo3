from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import require_admin
from app.config.config import get_db
from app.schemas.variante import VarianteCreate, VarianteOut, VarianteUpdate
from app.services import variante_service

router = APIRouter(prefix="/variantes", tags=["Variantes"])


@router.post(
    "/",
    response_model=VarianteOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
    summary="Crear variante con SKU automático",
    description="Tallas 36–40, colores negro/blanco/rojo y stock entero no negativo. "
    "No enviar sku: lo genera PostgreSQL. Stock omitido: 0.",
    responses={
        404: {"description": "Producto inexistente"},
        409: {"description": "Variante o SKU duplicado"},
        422: {"description": "Entrada inválida o campos adicionales, incluido SKU manual"},
    },
)
def crear_variante(datos: VarianteCreate, db: Session = Depends(get_db)) -> VarianteOut:
    try:
        return variante_service.crear_variante(db, datos)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get(
    "/",
    response_model=list[VarianteOut],
    summary="Listar variantes por estado",
    description="Sin filtro de estado devuelve todas. activo=true: activas; "
    "activo=false: inactivas. Conserva solo_activas por compatibilidad.",
    responses={422: {"description": "Filtros contradictorios o parámetros inválidos"}},
)
def listar_variantes(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    producto_id: int | None = None,
    solo_activas: bool = False,
    activo: bool | None = Query(default=None, description="true: activas; false: inactivas"),
    db: Session = Depends(get_db),
) -> list[VarianteOut]:
    if solo_activas and activo is False:
        raise HTTPException(status_code=422, detail="solo_activas=true contradice activo=false")
    return variante_service.listar_variantes(
        db,
        skip=skip,
        limit=limit,
        producto_id=producto_id,
        solo_activas=solo_activas,
        activo=activo,
    )


@router.get(
    "/sku/{sku}",
    response_model=VarianteOut,
    summary="Consultar variante por SKU",
    description="Coincidencia exacta y sensible a mayúsculas. Incluye variantes inactivas.",
    responses={404: {"description": "SKU inexistente"}},
)
def obtener_variante_por_sku(sku: str, db: Session = Depends(get_db)) -> VarianteOut:
    variante = variante_service.obtener_variante_por_sku(db, sku)
    if variante is None:
        raise HTTPException(status_code=404, detail="Variante no encontrada")
    return variante


@router.get(
    "/{variante_id}",
    response_model=VarianteOut,
    summary="Consultar variante por ID, incluso inactiva",
    responses={404: {"description": "Variante inexistente"}},
)
def obtener_variante(variante_id: int, db: Session = Depends(get_db)) -> VarianteOut:
    variante = variante_service.obtener_variante(db, variante_id)
    if variante is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Variante no encontrada")
    return variante


@router.patch(
    "/{variante_id}",
    response_model=VarianteOut,
    dependencies=[Depends(require_admin)],
    summary="Actualizar stock o activar/desactivar variante",
    description='Enviar {"activo": false} para desactivar o {"activo": true} para reactivar. '
    "No elimina registros ni cambia su identidad. Los campos omitidos se conservan; "
    "no se admite null ni campos adicionales. Stock: entero no negativo.",
    responses={
        404: {"description": "Variante inexistente"},
        422: {"description": "Campo inválido o intento de cambiar la identidad"},
    },
)
def actualizar_variante(
    variante_id: int, datos: VarianteUpdate, db: Session = Depends(get_db)
) -> VarianteOut:
    try:
        variante = variante_service.actualizar_variante(db, variante_id, datos)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    if variante is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Variante no encontrada")
    return variante
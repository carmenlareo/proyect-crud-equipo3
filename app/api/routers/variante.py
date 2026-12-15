from pydantic import TypeAdapter
from app.services.catalog_cache import CatalogCache, get_catalog_cache, read_catalog
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import require_roles
from app.config.config import get_db
from app.schemas.variante import (
    AjusteStock,
    ColorPermitido,
    ReposicionStock,
    TallaPermitida,
    VarianteCreate,
    VarianteOut,
    VarianteUpdate,
)
from app.services import variante_service

router = APIRouter(prefix="/variantes", tags=["Variantes"])


@router.post(
    "/",
    response_model=VarianteOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles("admin"))],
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
    summary="Consultar y paginar variantes de calzado",
    description=(
        "Devuelve las variantes ordenadas por ID ascendente. "
        "Permite filtrar por modelo (producto_id), talla, "
        "color, estado y disponibilidad. "
        "Una variante está disponible cuando el modelo y "
        "la variante están activos y su stock es mayor que cero. "
        "Los filtros se aplican antes de la paginación. "
        "Sin filtros devuelve todas las variantes. "
        "Conserva solo_activas por compatibilidad. "
        "El precio se consulta en el modelo asociado."
    ),
    responses={
        422: {
            "description": "Filtros contradictorios o parámetros inválidos"
        },
    },
)
def listar_variantes(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    producto_id: int | None = None,
    solo_activas: bool = False,
    activo: bool | None = Query(default=None, description="true: activas; false: inactivas"),
    talla: TallaPermitida | None = Query(
        default=None,
        description="Filtrar por talla del 36 al 40",
    ),
    color: ColorPermitido | None = Query(
        default=None,
        description="Filtrar por color: negro, blanco o rojo",
    ),
    disponible: bool | None = Query(
        default=None,
        description=(
            "true: variantes disponibles; "
            "false: variantes no disponibles. "
            "Sin valor devuelve ambas."
        ),
    ),
    catalog: CatalogCache | None = Depends(get_catalog_cache),
    db: Session = Depends(get_db),
) -> list[VarianteOut]:
    if solo_activas and activo is False:
        raise HTTPException(status_code=422, detail="solo_activas=true contradice activo=false")
    parameters = dict(skip=skip, limit=limit, producto_id=producto_id,
        solo_activas=solo_activas, activo=activo, talla=talla, color=color, disponible=disponible)
    return read_catalog(catalog, db, 'variantes', parameters, TypeAdapter(list[VarianteOut]),
        lambda: variante_service.listar_variantes(db, **parameters))


@router.get(
    "/sku/{sku}",
    response_model=VarianteOut,
    summary="Consultar variante por SKU",
    description="Coincidencia exacta y sensible a mayúsculas. Incluye variantes inactivas.",
    responses={404: {"description": "SKU inexistente"}},
)
def obtener_variante_por_sku(sku: str, db: Session = Depends(get_db),
                     catalog: CatalogCache | None = Depends(get_catalog_cache)) -> VarianteOut:
    variante = read_catalog(catalog, db, 'variante_sku', {'sku': sku},
        TypeAdapter(VarianteOut | None), lambda: variante_service.obtener_variante_por_sku(db, sku))
    if variante is None:
        raise HTTPException(status_code=404, detail="Variante no encontrada")
    return variante


@router.get(
    "/{variante_id}",
    response_model=VarianteOut,
    summary="Consultar variante por ID, incluso inactiva",
    responses={404: {"description": "Variante inexistente"}},
)
def obtener_variante(variante_id: int, db: Session = Depends(get_db),
                     catalog: CatalogCache | None = Depends(get_catalog_cache)) -> VarianteOut:
    variante = read_catalog(catalog, db, 'variante', {'variante_id': variante_id},
        TypeAdapter(VarianteOut | None), lambda: variante_service.obtener_variante(db, variante_id))
    if variante is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Variante no encontrada")
    return variante


@router.patch(
    "/{variante_id}",
    response_model=VarianteOut,
    dependencies=[Depends(require_roles("admin"))],
    summary="Activar o desactivar variante",
    description='Enviar {"activo": false} para desactivar o {"activo": true} para reactivar. '
                "No elimina registros ni cambia su identidad. Los campos omitidos se conservan; "
                "no se admite null ni campos adicionales. Para stock, usar reposiciones o ajustes.",
    responses={404: {"description": "Variante inexistente"},
               422: {"description": "Campo inválido o intento de cambiar la identidad"}},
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


@router.post(
    "/{variante_id}/stock/reposiciones",
    response_model=VarianteOut,
    dependencies=[Depends(require_roles("admin"))],
    summary="Reponer unidades de una variante",
    description="Suma cantidad al stock actual bajo bloqueo de fila. Entero positivo. "
                "Disponible también para variantes inactivas. Repetir una petición vuelve a sumar.",
    responses={404: {"description": "Variante inexistente"},
               409: {"description": "El resultado supera el límite de stock"},
               422: {"description": "Cantidad inválida o campos adicionales"}},
)
def reponer_stock(
    variante_id: int, datos: ReposicionStock, db: Session = Depends(get_db)
) -> VarianteOut:
    return variante_service.cambiar_stock(db, variante_id, datos.cantidad)


@router.post(
    "/{variante_id}/stock/ajustes",
    response_model=VarianteOut,
    dependencies=[Depends(require_roles("admin"))],
    summary="Ajustar unidades de una variante",
    description="Aplica una diferencia al stock actual: positiva suma, negativa resta. "
                "Entero distinto de cero. Nunca fija un valor absoluto. "
                "Disponible también para variantes inactivas. Repetir una petición repite el ajuste.",
    responses={404: {"description": "Variante inexistente"},
               409: {"description": "Stock insuficiente o resultado fuera del límite"},
               422: {"description": "Cantidad inválida o campos adicionales"}},
)
def ajustar_stock(
    variante_id: int, datos: AjusteStock, db: Session = Depends(get_db)
) -> VarianteOut:
    return variante_service.cambiar_stock(db, variante_id, datos.cantidad)

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.config.config import get_db
from app.schemas.variante import VarianteCreate, VarianteOut, VarianteUpdate
from app.services import variante_service

router = APIRouter(prefix="/variantes", tags=["Variantes"])


@router.post(
    "/", response_model=VarianteOut, status_code=status.HTTP_201_CREATED,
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
    return variante_service.crear_variante(db, datos)


@router.get("/", response_model=list[VarianteOut])
def listar_variantes(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    producto_id: int | None = None,
    solo_activas: bool = False,
    db: Session = Depends(get_db),
) -> list[VarianteOut]:
    return variante_service.listar_variantes(
        db,
        skip=skip,
        limit=limit,
        producto_id=producto_id,
        solo_activas=solo_activas,
    )


@router.get("/{variante_id}", response_model=VarianteOut)
def obtener_variante(variante_id: int, db: Session = Depends(get_db)) -> VarianteOut:
    variante = variante_service.obtener_variante(db, variante_id)
    if variante is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Variante no encontrada")
    return variante


@router.patch("/{variante_id}", response_model=VarianteOut)
def actualizar_variante(
    variante_id: int, datos: VarianteUpdate, db: Session = Depends(get_db)
) -> VarianteOut:
    variante = variante_service.actualizar_variante(db, variante_id, datos)

    if variante is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Variante no encontrada")
    return variante
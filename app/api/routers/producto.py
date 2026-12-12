from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import require_roles
from app.config.config import get_db
from app.schemas.producto import ProductoCreate, ProductoOut, ProductoUpdate
from app.services import producto_service

router = APIRouter(prefix="/productos", tags=["Productos"])


@router.post(
    "/",
    response_model=ProductoOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles("admin"))],
    summary="Registrar modelo de calzado",
    description=(
        "Registra un modelo de calzado con precio positivo. "
        "La marca y la descripción son opcionales. "
        "El producto está activo por defecto. "
        "El catálogo inicial incluye Zapatilla Sol, "
        "Zapato Terra y Bota Luna. "
        "Se pueden registrar nombres adicionales, pero "
        "para crear sus variantes será necesario ampliar "
        "el mapa de prefijos SKU del trigger de la base de datos."
    ),
)
def crear_producto(datos: ProductoCreate, db: Session = Depends(get_db)) -> ProductoOut:
    try:
        return producto_service.crear_producto(db, datos)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/", response_model=list[ProductoOut])
def listar_productos(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    solo_activos: bool = False,
    db: Session = Depends(get_db),
) -> list[ProductoOut]:
    return producto_service.listar_productos(
        db, skip=skip, limit=limit, solo_activos=solo_activos
    )


@router.get("/{producto_id}", response_model=ProductoOut)
def obtener_producto(producto_id: int, db: Session = Depends(get_db)) -> ProductoOut:
    producto = producto_service.obtener_producto(db, producto_id)
    if producto is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Producto no encontrado")
    return producto


@router.patch(
    "/{producto_id}",
    response_model=ProductoOut,
    dependencies=[Depends(require_roles("admin"))],
)
def actualizar_producto(
    producto_id: int, datos: ProductoUpdate, db: Session = Depends(get_db)
) -> ProductoOut:
    try:
        producto = producto_service.actualizar_producto(db, producto_id, datos)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    if producto is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Producto no encontrado")
    return producto
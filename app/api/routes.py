# app/api/routes.py
from fastapi import APIRouter

from app.api.ws import router as websocket_router
from app.api.routers import auth, cliente, pedido, producto, variante

router = APIRouter()


@router.get("/health", tags=["Health"])
def health_check():
    return {"status": "ok"}


router.include_router(auth.router)
router.include_router(cliente.router)
router.include_router(producto.router)
router.include_router(variante.router)
router.include_router(pedido.router)
router.include_router(websocket_router)

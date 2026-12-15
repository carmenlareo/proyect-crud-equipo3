# Inicializa la aplicacion

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import router
from app.utils.exceptions import registrar_exception_handlers
from app.utils.logger import configure_logging, get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    logger.info("API iniciada")
    try:
        yield
    finally:
        logger.info("API detenida")


app = FastAPI(
    title="API de Gestión de Zapatería",
    description="API REST para gestionar clientes, productos, variantes y pedidos.",
    version="1.0.0",
    lifespan=lifespan,
    responses={
        401: {"description": "Se requiere una cuenta activa y un token válido"},
        403: {"description": "Rol sin permiso o recurso de otro usuario"},
        404: {"description": "Recurso no encontrado"},
        409: {"description": "Duplicado o conflicto con los datos existentes"},
        422: {"description": "Datos de entrada no válidos"},
        500: {"description": "Error interno sin detalles privados"},
    },
)

registrar_exception_handlers(app)

app.include_router(router)

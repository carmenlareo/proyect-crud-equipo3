# Inicializa la aplicacion

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import router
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
)

app.include_router(router)

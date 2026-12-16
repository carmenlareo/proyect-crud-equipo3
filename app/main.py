# Inicializa la aplicacion

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.config.config import SessionLocal
from app.config.cache import CacheSettings
from app.config.events import EventSettings
from app.services.events import EventHub
from app.services.cache import create_cache
from app.services.catalog_cache import CatalogCache, REVISION_SQL
from app.utils.exceptions import registrar_exception_handlers
from app.utils.logger import configure_logging, get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    cache_settings = CacheSettings()
    event_settings = EventSettings()
    catalog = CatalogCache(create_cache(cache_settings))
    events = None
    try:
        if catalog.cache.enabled or event_settings.WS_ENABLED:
            # Explicit installation is required; startup never creates/alters tables.
            with SessionLocal() as db:
                incarnation, _ = db.execute(REVISION_SQL).one()
        if event_settings.WS_ENABLED:
            events = EventHub(event_settings, cache_settings, incarnation)
            await events.start()
        app.state.events = events
        app.state.catalog_cache = catalog
        logger.info("API iniciada")
        yield
    finally:
        app.state.events = None
        if events is not None:
            await events.close()
        catalog.close()
        app.state.catalog_cache = None
        logger.info("API detenida")


app = FastAPI(
    title="Vico · API de zapatería",
    description="API REST de Vico para gestionar clientes, productos, variantes y pedidos. "
                "El canal opcional /ws/events se documenta en docs/websockets.md.",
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

# Localiza frontend desde la ubicación de este archivo.
FRONTEND_DIR = Path(__file__).resolve().parents[1] / "frontend"

# Publica únicamente los archivos de la interfaz.
app.mount(
    "/interfaz",
    StaticFiles(directory=str(FRONTEND_DIR), html=True),
    name="interfaz",
)
# Inicializa la aplicacion

from fastapi import FastAPI

from app.api.routes import router

app = FastAPI(
    title="API de Gestión de Zapatería",
    description="API REST para gestionar clientes, productos, variantes y pedidos.",
    version="1.0.0",
)

app.include_router(router)

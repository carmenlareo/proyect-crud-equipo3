from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.utils.logger import logger


class RecursoNoEncontradoError(Exception):
    def __init__(self, mensaje: str = "Recurso no encontrado") -> None:
        self.mensaje = mensaje
        super().__init__(self.mensaje)


class ReglaNegocioError(Exception):
    def __init__(self, mensaje: str, codigo_estado: int = 400) -> None:
        self.mensaje = mensaje
        self.codigo_estado = codigo_estado
        super().__init__(self.mensaje)


def registrar_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(RecursoNoEncontradoError)
    async def manejar_no_encontrado(
        request: Request, exc: RecursoNoEncontradoError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=404,
            content={"detail": exc.mensaje},
        )

    @app.exception_handler(LookupError)
    async def manejar_lookup_error(request: Request, exc: LookupError) -> JSONResponse:
        return JSONResponse(
            status_code=404,
            content={"detail": str(exc) or "Recurso no encontrado"},
        )

    @app.exception_handler(ReglaNegocioError)
    async def manejar_regla_negocio(
        request: Request, exc: ReglaNegocioError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.codigo_estado,
            content={"detail": exc.mensaje},
        )

    @app.exception_handler(ValueError)
    async def manejar_value_error(request: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content={"detail": str(exc) or "Solicitud inválida"},
        )

    @app.exception_handler(SQLAlchemyError)
    async def manejar_error_db(request: Request, exc: SQLAlchemyError) -> JSONResponse:
        logger.exception("Error de base de datos en %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": "Error interno al operar con la base de datos"},
        )
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.utils.logger import get_logger

logger = get_logger(__name__)


class RecursoNoEncontradoError(Exception):
    def __init__(self, mensaje: str = "Recurso no encontrado") -> None:
        self.mensaje = mensaje
        super().__init__(self.mensaje)


class ReglaNegocioError(Exception):
    def __init__(self, mensaje: str, codigo_estado: int = 400) -> None:
        self.mensaje = mensaje
        self.codigo_estado = codigo_estado
        super().__init__(self.mensaje)

class ConflictoError(ReglaNegocioError):
    def __init__(
        self,
        mensaje: str = "La operación entra en conflicto con los datos existentes",
    ) -> None:
        super().__init__(mensaje=mensaje, codigo_estado=409)

def registrar_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(RecursoNoEncontradoError)
    async def manejar_no_encontrado(
        request: Request, exc: RecursoNoEncontradoError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=404,
            content={"detail": exc.mensaje},
        )

    @app.exception_handler(ReglaNegocioError)
    async def manejar_regla_negocio(
        request: Request, exc: ReglaNegocioError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.codigo_estado,
            content={"detail": exc.mensaje},
        )

    @app.exception_handler(SQLAlchemyError)
    async def manejar_error_db(request: Request, exc: SQLAlchemyError) -> JSONResponse:
        logger.exception("Error de base de datos en la API")
        return JSONResponse(
            status_code=500,
            content={"detail": "Error interno al operar con la base de datos"},
        )

    @app.exception_handler(Exception)
    async def manejar_error_inesperado(request: Request, exc: Exception) -> JSONResponse:
        # No incluir mensaje, URL, parámetros o datos privados en la respuesta.
        logger.exception("Error inesperado en la API")
        return JSONResponse(
            status_code=500,
            content={"detail": "Error interno del servidor"},
        )


    @app.exception_handler(IntegrityError)
    async def manejar_conflicto_db(request: Request, exc: IntegrityError) -> JSONResponse:
        code = getattr(exc.orig, "sqlstate", None)
        if code in {"23505", "23503"}:
            return JSONResponse(
                status_code=409,
                content={"detail": "La operación entra en conflicto con los datos existentes"},
            )
        return await manejar_error_db(request, exc)

    @app.exception_handler(RequestValidationError)
    async def manejar_validacion(request: Request, exc: RequestValidationError) -> JSONResponse:
        # Conservar campo y tipo, sin input, body, contexto ni mensajes de terceros.
        errors = [
            {"loc": list(error["loc"]), "type": error["type"],
             "msg": "Dato de entrada no válido"}
            for error in exc.errors()
        ]
        return JSONResponse(status_code=422, content={"detail": errors})

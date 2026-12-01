"""Configuración central de los mensajes de la aplicación."""

from copy import copy
import logging
from threading import RLock
import time

LOGGER_NAME = "zapateria"
HANDLER_NAME = "zapateria.console"
LOG_FORMAT = "%(asctime)sZ | %(levelname)s | %(name)s | %(message)s"
LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
_configuration_lock = RLock()


class SafeFormatter(logging.Formatter):
    """Oculta detalles de excepciones; el mensaje debe evitar datos privados."""

    converter = time.gmtime

    def format(self, record: logging.LogRecord) -> str:
        # Otro handler puede haber calculado exc_text antes: no reutilizarlo.
        safe_record = copy(record)
        safe_record.exc_text = None
        return super().format(safe_record)

    def formatException(self, exc_info) -> str:
        return f"Excepción: {exc_info[0].__name__} (detalles omitidos)"

    def formatStack(self, stack_info: str) -> str:
        return "Pila de ejecución omitida"


def configure_logging(level: str = "INFO") -> logging.Logger:
    """Configurar una única salida a consola para zapateria y sus hijos."""
    if not isinstance(level, str) or level.upper() not in LEVELS:
        raise ValueError("Nivel de logging no válido")
    with _configuration_lock:
        logger = logging.getLogger(LOGGER_NAME)
        handler = next((item for item in logger.handlers if item.name == HANDLER_NAME), None)
        if handler is None:
            handler = logging.StreamHandler()
            handler.set_name(HANDLER_NAME)
            logger.addHandler(handler)
        handler.setLevel(logging.NOTSET)
        handler.setFormatter(SafeFormatter(LOG_FORMAT, datefmt="%Y-%m-%dT%H:%M:%S"))
        logger.setLevel(level.upper())
        logger.disabled = False
        logger.propagate = False
        return logger


def get_logger(module: str) -> logging.Logger:
    """Obtener un hijo que hereda el nivel y la salida centrales."""
    return logging.getLogger(f"{LOGGER_NAME}.{module}")

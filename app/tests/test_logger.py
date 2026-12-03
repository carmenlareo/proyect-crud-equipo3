"""Pruebas de consola y ciclo de vida; no necesitan PostgreSQL."""

import io
import logging
import re

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.utils.logger import HANDLER_NAME, configure_logging, get_logger, SafeFormatter


@pytest.fixture(autouse=True)
def restore_logging():
    logger = logging.getLogger("zapateria")
    old_handlers = logger.handlers[:]
    old_state = logger.level, logger.propagate, logger.disabled
    logger.handlers = []
    yield
    for handler in logger.handlers[:]:
        logger.removeHandler(handler)
        handler.close()
    logger.handlers = old_handlers
    logger.setLevel(old_state[0])
    logger.propagate, logger.disabled = old_state[1:]


def test_format_and_module_name(capsys):
    configure_logging()
    get_logger("catalogo").info("Catálogo actualizado")
    assert re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z \| INFO \| zapateria.catalogo \| Catálogo actualizado\n",
        capsys.readouterr().err,
    )


def test_repeated_configuration_does_not_duplicate_messages(capsys):
    for _ in range(3):
        logger = configure_logging()
    get_logger("prueba").warning("Aviso único")
    assert len([h for h in logger.handlers if h.name == HANDLER_NAME]) == 1
    assert capsys.readouterr().err.count("Aviso único") == 1


def test_level_can_be_changed_without_duplicate_handler(capsys):
    logger = get_logger("niveles")
    configure_logging("WARNING")
    logger.info("Mensaje descartado")
    logger.error("Error visible")
    output = capsys.readouterr().err
    assert "Mensaje descartado" not in output
    assert "Error visible" in output
    configure_logging("debug")
    logger.debug("Detalle técnico")
    assert "DEBUG" in capsys.readouterr().err


@pytest.mark.parametrize("level", ["TRACE", "", 42, None])
def test_invalid_level_does_not_change_configuration(level):
    logger = configure_logging("WARNING")
    handlers = logger.handlers[:]
    with pytest.raises(ValueError):
        configure_logging(level)
    assert logger.level == logging.WARNING
    assert logger.handlers == handlers


def test_root_handlers_are_preserved_and_do_not_duplicate_output(capsys):
    root = logging.getLogger()
    original = root.handlers[:]
    configure_logging()
    get_logger("prueba").info("Operación completada")
    assert root.handlers == original
    assert capsys.readouterr().err.count("Operación completada") == 1


def test_exception_details_and_cached_traceback_are_not_exposed(capsys):
    configure_logging()
    logger = get_logger("prueba")
    try:
        raise ValueError("password=ficticia correo=persona@example.test")
    except ValueError:
        logger.exception("No se pudo completar la operación")
    output = capsys.readouterr().err
    assert "ValueError (detalles omitidos)" in output
    assert "ficticia" not in output
    assert "persona@example.test" not in output
    assert "Traceback" not in output

    record = logging.LogRecord("zapateria.prueba", logging.ERROR, __file__, 1, "Fallo", (), None)
    record.exc_text = "Texto privado calculado por otro formatter"
    record.stack_info = "Pila con información privada"
    rendered = SafeFormatter("%(message)s").format(record)
    assert "privad" not in rendered
    assert "Pila de ejecución omitida" in rendered
    assert record.exc_text == "Texto privado calculado por otro formatter"


def test_fastapi_lifecycle_and_existing_endpoints(capsys):
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}
        assert client.get("/docs").status_code == 200
        assert client.get("/openapi.json").status_code == 200
    output = capsys.readouterr().err
    assert output.count("API iniciada") == 1
    assert output.count("API detenida") == 1

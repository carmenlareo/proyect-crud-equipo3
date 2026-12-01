# Mensajes de la aplicación (logging)

El proyecto usa `logging`, incluido en Python. Los mensajes salen por la consola
(stderr), con fecha UTC, nivel, módulo y mensaje. No se crean archivos de logs.

```text
2026-12-01T10:00:00Z | INFO | zapateria.app.main | API iniciada
```

## Arrancar y comprobar

Desde la raíz del repositorio, con el entorno virtual y requirements.txt instalados:

```bash
python -m uvicorn app.main:app --port 8000
```

Al arrancar aparece `API iniciada`. Abre `http://127.0.0.1:8000/docs` o
`http://127.0.0.1:8000/health`. Al detener con Ctrl+C aparece `API detenida`.
Estos mensajes acreditan el ciclo de vida HTTP; no comprueban la conexión a PostgreSQL.

## Usarlo en una funcionalidad

```python
from app.utils.logger import get_logger

logger = get_logger(__name__)

# Dentro de la operación, después de que termine correctamente:
logger.info("Operación completada")
```

Cada módulo pide su logger con `get_logger(__name__)`. No añade handlers ni llama
a `basicConfig()`. Todos los loggers `zapateria.*` heredan la configuración central.
Los mensajes de Uvicorn y otras bibliotecas conservan su propia configuración.

En una operación de base de datos, registrar éxito después del commit. Gestionar
rollback y respuestas HTTP corresponde a la capa de errores/sesiones, no al logger.
No añadir endpoints ficticios para demostrar logging.

## Niveles

| Nivel | Uso |
|---|---|
| DEBUG | Detalles técnicos sin información privada. Oculto por defecto. |
| INFO | Arranque, cierre y operaciones completadas. |
| WARNING | Situaciones previstas que requieren atención. |
| ERROR | Una operación no pudo completarse. |
| CRITICAL | Fallo grave que impide continuar. |

El punto central llama a `configure_logging()` con INFO por defecto. Para una
sesión de diagnóstico, el equipo puede cambiar esa llamada a
`configure_logging("DEBUG")`; no hace falta instalar paquetes. La conexión con
variables de entorno se coordina con quien realiza #19 y no se añade otra
configuración de `.env` en esta tarea.

## Información privada

Escribir mensajes fijos y breves. No incluir contraseñas, tokens, cabeceras,
cuerpos de peticiones, correos completos, teléfonos, cadenas de conexión,
objetos de clientes o usuarios, ni SQL con parámetros.

Si se necesita registrar una excepción dentro de un bloque `except`:

```python
logger.exception("No se pudo completar la operación")
```

El formatter muestra el tipo de excepción y oculta su texto y traceback. También
oculta las pilas solicitadas con `stack_info=True`. Esto reduce exposición desde
errores de terceros, pero **no limpia datos privados introducidos directamente
en el mensaje**. Por ejemplo, nunca usar `logger.error(str(error))`, ni pasar un
objeto privado con `%s`. Este control solo afecta al handler de la aplicación;
no filtra mensajes de bibliotecas o handlers añadidos por otras herramientas.

## Pruebas

```bash
python -m pytest app/tests/test_logger.py -q
```

No requieren base de datos: comprueban formato, niveles, configuración repetida,
ausencia de duplicados, respeto de handlers globales, ocultación de detalles de
errores y arranque/cierre con `/health`, `/docs` y `/openapi.json` disponibles.

Referencia: [logging de Python](https://docs.python.org/3.12/library/logging.html)
y [lifespan de FastAPI](https://fastapi.tiangolo.com/advanced/events/).

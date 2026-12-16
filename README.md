# Vico — Proyecto CRUD del Equipo 3

Proyecto colaborativo del Bootcamp de Inteligencia Artificial.

## Integrantes

- Carmen
- Iván
- Octavio
- Valentina

## Vico: catálogo y pedidos

API REST desarrollada con FastAPI, SQLAlchemy y PostgreSQL
para gestionar Vico, una tienda de calzado.

Funcionalidades implementadas:

- Registro, consulta y actualización de clientes.
- Registro, consulta, actualización y desactivación de modelos.
- Gestión de variantes por talla y color.
- Generación automática de SKU.
- Consulta, filtrado y paginación del catálogo.
- Gestión de existencias, reposiciones y ajustes.
- Creación, consulta, filtrado y paginación de pedidos.
- Gestión de estados y cancelación de pedidos.
- Exportación de pedidos a CSV.
- Conservación del historial y precios de venta.
- Documentación interactiva mediante Swagger.
- Pruebas automatizadas con pytest.

## Modelo de datos y base de desarrollo

- [Diagrama, diccionario de campos y mantenimiento](docs/modelo-datos/README.md).
- [Diagrama SVG](docs/modelo-datos/diagrama-zapateria.svg).
- [Documento HTML responsive](docs/modelo-datos/modelo-zapateria.html).
- [Crear la base local, cargar ejemplos y comprobar restricciones](database/README.md).
- [Enunciado original](Enunciado/README.md).

El SQL de inicialización se aplica una sola vez sobre
una base de desarrollo vacía llamada `zapateria_dev`.

Cada integrante prepara su propia base local.
No se comparten contraseñas en el código.

La carga inicial contiene dos clientes ficticios,
tres modelos y seis variantes.

## Requisitos previos

- Git.
- Python 3.12.
- PostgreSQL 18.
- pgAdmin o psql.
- Una terminal.
- Visual Studio Code (recomendado).

Entorno de referencia verificado:

- Sistema operativo: macOS.
- Python: 3.12.10.
- Terminal: zsh.

## Cómo arrancar la API

### 1. Clonar el repositorio

```bash
git clone https://github.com/carmenlareo/proyect-crud-equipo3.git
```

### 2. Entrar en la carpeta del proyecto

```bash
cd proyect-crud-equipo3
```

### 3. Seleccionar la rama de integración

```bash
git switch develop
```

### 4. Crear el entorno virtual

```bash
python3 -m venv .venv
```

### 5. Activar el entorno virtual

En macOS o Linux:

```bash
source .venv/bin/activate
```

En Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

### 6. Instalar las dependencias

```bash
python -m pip install -r requirements.txt
```

Comprobar las dependencias instaladas:

```bash
python -m pip check
```

Resultado esperado:

```text
No broken requirements found.
```

### 7. Configurar PostgreSQL

Preparar la base de desarrollo y configurar las
variables de entorno siguiendo la guía:

[Configuración de PostgreSQL](database/README.md).

El archivo `.env` debe permanecer en la raíz del proyecto
y no debe publicarse en GitHub.

### 8. Iniciar el servidor

Desde la raíz del proyecto, con el entorno virtual activo:

```bash
python -m uvicorn app.main:app --reload
```

La API estará disponible en:

http://127.0.0.1:8000

### 9. Abrir Swagger

Abrir en el navegador:

http://127.0.0.1:8000/docs

Swagger permite consultar los endpoints, sus parámetros,
esquemas y códigos de respuesta, así como ejecutar
peticiones HTTP.

### 10. Comprobar el funcionamiento de la API

En Swagger:

1. Abrir el apartado Health.
2. Seleccionar `GET /health`.
3. Pulsar `Try it out`.
4. Pulsar `Execute`.

Resultado comprobado:

Código HTTP: `200 OK`.

```json
{
  "status": "ok"
}
```

Esta operación comprueba que la API responde,
pero no verifica por sí sola la conexión a PostgreSQL.

### 11. Detener el servidor

En la terminal donde se ejecuta Uvicorn,
pulsar `Ctrl + C`.

Para salir del entorno virtual:

```bash
deactivate
```

## Cómo ejecutar las pruebas

Con Python 3.12 y Docker Desktop iniciado con contenedores Linux, desde la raíz:

```bash
python scripts/verify_advanced.py
```

El ejecutor crea PostgreSQL y Redis temporales exclusivos, prepara los datos,
ejecuta toda la suite y elimina sus contenedores. No modifica `zapateria_dev`.
Activa internamente `RUN_FULL_POSTGRES_TESTS=1`; la suite completa se bloquea
sin esa opción para evitar recrear una base compartida por accidente.

Resultado del 15/12/2026 en Windows, Python 3.12.10 y Docker Linux:
**525 pruebas y 138 subpruebas superadas, sin errores, fallos ni casos omitidos**.
Duración de pytest: 76,72 s. No se comprobó una instalación desde cero del entorno.

Consulta la [guía avanzada](docs/verificacion-avanzado.md), su matriz de evidencias
y el [historial de pruebas](docs/pruebas.md). Los informes completos se guardan
localmente en `output/advanced-verification/` y no se publican en Git.

## Ejemplo de uso

### Consultar variantes disponibles del catálogo

Este ejemplo permite buscar calzado de talla 38,
color negro y disponible para la venta.

1. Iniciar la API.
2. Abrir Swagger en http://127.0.0.1:8000/docs.
3. Buscar el apartado Variantes.
4. Seleccionar `GET /variantes/`.
5. Pulsar `Try it out`.
6. Introducir los siguientes parámetros:

| Parámetro | Valor |
| --- | --- |
| skip | 0 |
| limit | 10 |
| talla | 38 |
| color | negro |
| disponible | true |

Mantener los demás parámetros con sus valores
predeterminados.

7. Pulsar `Execute`.

Petición equivalente:

```bash
curl -X GET "http://127.0.0.1:8000/variantes/?skip=0&limit=10&talla=38&color=negro&disponible=true"
```

Resultado comprobado el 14/12/2026:

Código HTTP: `200 OK`.

```json
[]
```

La lista vacía indica que no existen variantes que
cumplan todos los filtros seleccionados.

Si existen coincidencias, la API devuelve una lista
de variantes con su identificador, producto, SKU,
talla, color, stock y estado activo.

Una variante está disponible cuando su modelo está
activo, la propia variante está activa y su stock
es mayor que cero.

Esta consulta no modifica los datos de la tienda.

## Documentación adicional

- [Modelo de datos](docs/modelo-datos/README.md).
- [Configuración de PostgreSQL](database/README.md).
- [Pruebas automatizadas](docs/pruebas.md).
- [Gestión de variantes](docs/variantes.md).
- [Gestión de pedidos](docs/pedidos.md).
- [Errores HTTP](docs/errores-http.md).
- [Sistema de logging](docs/logging.md).

## Verificación avanzada reproducible

La [guía de verificación avanzada](docs/verificacion-avanzado.md) incluye la matriz
de evidencias, las versiones verificadas y el ejecutor `python scripts/verify_advanced.py`.
Utiliza PostgreSQL y Redis temporales propios y no modifica la base de desarrollo.

## Interfaz web

Con la API arrancada, abrir http://127.0.0.1:8000/interfaz/ .
La [guía de interfaz](docs/interfaz.md) explica preparación de cuentas, sesión,
navegación, clientes, catálogo, stock, pedidos, CSV y actualización automática.
Las pruebas de interfaz se ejecutan con Node.js 22, sin paquetes adicionales.

## Presentación del equipo

- [Presentación HTML de la API](docs/presentacion/presentacion-api-vico.html).
- [Guion detallado para los cuatro integrantes](docs/presentacion/guia-equipo.html).
- [Guion en PDF](docs/presentacion/guion-equipo-vico.pdf).

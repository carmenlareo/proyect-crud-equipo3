# Interfaz web de Vico — Equipo 3

## Alcance

HTML, CSS y JavaScript sin librerías de interfaz ni compilación adicional.
Diseño minimalista con fondo marfil y acentos pastel, catálogo del Equipo 3:
Sol, Terra y Luna. No incorpora marcas ni datos del proyecto personal.

Incluye navegación adaptable, formulario de acceso, identificación de la cuenta,
cierre de sesión, carga, errores y caducidad. Las operaciones completas de
clientes, catálogo y pedidos se siguen en #54; sus estados vacíos se implementarán
con esas pantallas. Esta entrega no añade registro público de administradores.

## Preparación y arranque

1. Usar Python 3.12 y el entorno virtual del proyecto.
2. Instalar `python -m pip install -r requirements.txt`.
3. Configurar el `.env` privado siguiendo `.env.example` y `docs/autenticar.md`.
4. Preparar las tablas de acceso con `database/004_usuarios.sql` y el vínculo de
   clientes con `database/005_sqlcliente_usuario.sql`, si todavía faltan.
   No repetir 005 sobre una base que ya tenga clientes.usuario_id.
5. Desde la raíz ejecutar `python -m uvicorn app.main:app --reload`.
6. Abrir http://127.0.0.1:8000/interfaz/ . Swagger continúa en /docs y el estado
   del servicio en /health. No abrir index.html directamente para probar el login.

FastAPI publica únicamente frontend/ mediante /interfaz/. La ruta se calcula
desde app/main.py y no depende del directorio de trabajo para localizar recursos.
No se monta la raíz del repositorio ni se publican .env o scripts/.

## Cuenta inicial de cada instalación local

Ejecutar desde la raíz `python -m scripts.create_local_admin`.
El programa muestra la base de destino y solicita correo, nombre y contraseña
oculta con confirmación. Exige al menos 12 caracteres y como máximo 72 bytes UTF-8
para bcrypt. No escribir credenciales en el código ni compartirlas en Git.

Usa ensure_initial_admin del proyecto, que guarda el hash bcrypt. Si la cuenta
ya existe, la conserva y muestra su rol y estado; no restablece su contraseña.
Los datos ADMIN_* se establecen solo en el proceso y no se escriben en .env.
Se requiere una terminal con entrada de contraseña oculta. Si getpass advierte
que no puede ocultarla, cancelar y utilizar una terminal compatible (p. ej. PowerShell).

Cada compañero con PostgreSQL local independiente prepara su base y cuenta.
Las cuentas no se comparten por hacer pull. En una base compartida, coordinar
las altas y roles; no crear un administrador para cada persona por defecto.

## Sesión y permisos

- POST /auth/login recibe formulario URL-encoded: username es el correo y
  password es la contraseña, sin recortarla ni transformarla.
- GET /auth/me valida el token y devuelve la cuenta antes de mostrarla.
- El token permanece en una variable de memoria, sin localStorage, sessionStorage
  ni cookies. Recargar la página elimina el estado de acceso de esta interfaz.
- No se añade renovación automática. El cliente lee exp solo para actualizar
  la pantalla; la firma, caducidad, cuenta activa y permisos los valida la API.
- La pantalla comprueba la caducidad cada segundo y al volver a una pestaña
  visible; los temporizadores pueden retrasarse en segundo plano.
- Cerrar sesión borra el estado y token de esta página. No revoca globalmente
  un JWT ya emitido; la API continúa aplicando su validez y estado de cuenta.
- Los roles existentes son admin y usuario. Cliente es la ficha de negocio.
  La etiqueta de rol mostrada no concede permisos.

Las peticiones usan rutas relativas del mismo origen que la interfaz: no se
necesita habilitar CORS para este montaje. En despliegue público se debe servir
la interfaz y API mediante HTTPS. Si se separan sus orígenes, configurar los
orígenes exactos en CORS y revisar la gestión de sesión antes de desplegar.
No se ha realizado ni verificado ese despliegue en #53.

## Navegación y accesibilidad

Por encima de 900 px se muestran los enlaces de navegación. Hasta 900 px aparece
un botón Menú que despliega el panel, actualiza aria-expanded y mueve el foco al
primer enlace. Escape cierra y devuelve el foco; Tab/Shift+Tab recorren los
controles del panel. También cierra al elegir sección, pulsar fuera o cambiar
al diseño de escritorio. Sin JavaScript se conservan los enlaces visibles.

Incluye etiquetas asociadas a campos, enlace para saltar al contenido, foco
visible, mensajes aria-live, indicador aria-busy y preferencia de movimiento
reducido. Las credenciales y los tokens no se imprimen ni se incluyen en URLs.

## Comprobaciones y límites

Iván confirmó funcionamiento del inicio y cierre de sesión desde la interfaz.
Se revisaron sintaxis JavaScript, estructura HTML, IDs, referencias y sangría.
La prueba aislada de lógica del menú cubrió anchos 1366, 901, 900, 768 y 390 px,
apertura, Escape y cierre exterior; no equivale a renderizado en navegador.

No se recibió una confirmación individual de la lista manual de teclado, campos
obligatorios, contraseña incorrecta y reintento, Escape, tamaños pequeños y zoom
al 200 %. Mantenerla pendiente de revisión; no darla por superada por copiar
la plantilla. Pendiente también prueba de caducidad en navegador real y cuenta
de rol usuario. No se afirma una auditoría completa de accesibilidad.

Pruebas automatizadas de publicación estática: app/tests/test_frontend.py.
Cubren HTML/CSS/JS, redirección de ruta, conservación de /health y /openapi.json,
y rechazo de archivos privados y recorridos fuera del directorio montado.
Para la suite conjunta PostgreSQL/Redis usar `python scripts/verify_advanced.py`;
Actions ejecuta la suite completa en servicios exclusivos.

## Archivos

| Archivo | Responsabilidad |
|---|---|
| frontend/index.html | Estructura, navegación, formulario y panel de cuenta |
| frontend/css/styles.css | Paleta, distribución, foco y adaptación |
| frontend/js/app.js | Menú, peticiones, sesión, errores y caducidad |
| app/main.py | Montaje de archivos estáticos en /interfaz/ |
| scripts/create_local_admin.py | Preparación interactiva de la cuenta inicial |

No guardar capturas con contraseñas o tokens. La integración de esta PR no
sustituye las comprobaciones manuales pendientes antes de cerrar #53.

## Clientes: listado, paginación y alta — #54

Después de autenticar una cuenta admin se muestra la sección Clientes, con un
formulario de alta y listado de nombre, correo, teléfono opcional y estado.
Incluye fichas activas e inactivas. Una cuenta usuario no solicita ni muestra
el listado general ni puede enviar este formulario de administración.

### Paginación

La interfaz muestra 20 registros por página y consulta
`GET /clientes/?skip=0&limit=21` para la primera. El registro adicional permite
habilitar Siguiente sin inventar un total que esta API no devuelve. Las páginas
siguientes usan skip=20, skip=40, etc. Los botones se bloquean durante la carga;
Anterior se deshabilita en la primera y Siguiente cuando no hay un registro extra.
Actualizar listado conserva la página. Si quedó vacía por cambios externos,
se recupera la primera. El número de página solo cambia tras una respuesta válida.

### Alta de cliente

El formulario solicita nombre obligatorio, correo válido obligatorio y teléfono
opcional. Valida en el navegador los campos requeridos, formato y longitudes;
rechaza nombres compuestos solo por espacios. Envía `POST /clientes/` como JSON:
nombre recortado, correo normalizado, teléfono vacío como null y activo=true.
No envía id ni usuario_id: las reglas de vínculo y permisos las aplica la API.

Durante el envío se bloquean los campos y el botón para evitar dobles envíos.
Tras confirmar el alta se limpia el formulario y se consulta la primera página.
El orden del listado es ID ascendente: si el nuevo cliente queda en una página
posterior, sigue accesible con Siguiente. Un fallo al refrescar no cambia el
mensaje de alta confirmada; el listado comunica su propio error por separado.

Un 409 indica correo duplicado y marca el campo. Los errores conservan los datos
para corregirlos; un 422 pide revisar el formulario. Ante un fallo de conexión,
timeout o error de servidor no se reenvía automáticamente el POST: actualizar y
comprobar antes de intentarlo otra vez, porque la escritura pudo confirmarse.

### Editar, desactivar y reactivar

Cada fila ofrece Editar y Desactivar o Reactivar según su estado. Editar carga
los datos del listado en el mismo formulario, cambia el título y ofrece Guardar
cambios y Cancelar edición. Si se intenta cambiar de ficha o cancelar habiendo
modificaciones sin guardar, se pide confirmación para descartarlas.

Guardar una edición envía PATCH /clientes/{id} con nombre, correo y teléfono
(null para retirarlo). No envía activo ni usuario_id: editar datos de una ficha
inactiva no la reactiva ni cambia su vínculo. El listado recupera la misma página
tras confirmar la edición. Duplicados y errores conservan el formulario.

Desactivar y Reactivar abren un diálogo con el nombre del cliente y una explicación.
Cancelar o Escape cierran sin enviar peticiones. El foco inicial está en Cancelar
y al cerrar retorna al botón que abrió el diálogo. Desactivar usa DELETE, que en
esta API es una desactivación lógica; Reactivar usa PATCH con {"activo": true}.
La ficha y sus pedidos se conservan, y las filas inactivas siguen en el listado.

Durante una escritura se bloquean las acciones competidoras de esta pestaña.
El diálogo no se cierra con Escape mientras una petición de cambio de estado
está pendiente, para no aparentar que una escritura enviada se ha cancelado.
Un 401 cierra la sesión y limpia también la edición y la confirmación. Las
respuestas tardías de edición o estado no modifican la pantalla de otra sesión.

Los mensajes de edición/alta, cambio de estado y consulta se mantienen separados:
un fallo al refrescar no presenta como fallida una escritura ya confirmada.
La API actual no ofrece control de versiones para edición simultánea entre
administradores; si dos guardan los mismos campos, prevalece la última escritura.

### Sesión y peticiones

frontend/js/api.js limita el destino al mismo origen, añade Bearer y trata timeout,
red y estados HTTP. Debe cargarse antes de app.js. Un 401 termina la sesión.
Al salir o caducar se limpian filas, formulario, mensajes y paginación. Los
identificadores de operación invalidan respuestas antiguas tanto de lectura como
de alta: no pueden volver a mostrar datos ni sobrescribir una sesión posterior.

### Comprobaciones

Pruebas de lógica JavaScript con Node.js, sin paquetes adicionales:

```bash
node --test frontend/tests/clients.test.cjs
```

Resultado del 16/12/2026: 40 pruebas superadas. Cubren peticiones, roles, estados,
paginación, límites, alta, normalización, teléfono opcional, duplicados, validación,
doble envío, errores, 401 y respuestas tardías. Usan dobles del DOM y fetch y no
se conectan a bases; no sustituyen las pruebas de presentación en navegador.
Las 9 pruebas de publicación estática también pasan.

En navegador contra Uvicorn y PostgreSQL desechable se verificaron páginas de
20, 20 y 5 clientes, navegación hacia atrás, alta sin teléfono, confirmación y
limpieza del formulario, recuperación de la primera página, última página de
6 tras el alta, duplicado sin crear otra ficha, nombre en blanco y solo espacios.
Se comprobó el diseño de una columna a 390 px sin desbordamiento de la página,
y la eliminación de formulario y listado al cerrar sesión. La prueba terminó
con 46 clientes ficticios y una sola ficha para el correo del alta; los servicios
temporales se eliminaron. No se modificaron clientes reales de zapateria_dev.

La actualización en tiempo real de #54 se describe al final de esta guía. Estos resultados no cierran por sí solos la issue completa.


Verificación de edición y estado (16/12/2026): las 40 pruebas JavaScript y las 9
pruebas de publicación estática pasan. En navegador con API/PostgreSQL temporales
se comprobó editar nombre, correo y teléfono, conflicto por correo duplicado,
confirmación de descarte, cancelar una desactivación, desactivar, editar una ficha
inactiva retirando el teléfono sin reactivarla, y reactivar. Se verificaron foco
inicial en Cancelar, cierre por Escape con retorno de foco y diálogo sin
desbordamiento a 390 px. Al salir se limpiaron formulario y confirmación.

La verificación SQL final conservó 45 clientes ficticios, usuario_id de la ficha,
un pedido pendiente y su línea con cantidad y precio histórico intactos. Se
eliminaron los servicios desechables; no se modificó zapateria_dev. No se repitió
la suite PostgreSQL completa por estos cambios exclusivos de interfaz.


## Catálogo de modelos y variantes (#54)

`frontend/js/catalogo.js` contiene el controlador del catálogo; `app.js` lo abre
al iniciar sesión y lo limpia al salir. El orden de carga es api.js, catalogo.js,
app.js. HTML define los formularios y CSS mantiene el estilo pastel de Vico.

El administrador puede registrar los modelos que falten entre Zapatilla Sol,
Zapato Terra y Bota Luna. Puede editar precio, marca y descripción. El nombre
se conserva porque identifica el SKU. El precio en EUR es común a todas las
variantes; modificarlo no modifica el precio histórico de pedidos ya registrados.
La interfaz excluye los nombres existentes al preparar el formulario, pero la
API no garantiza unicidad del nombre ante altas simultáneas de otros escritores.

Las tarjetas se muestran de seis en seis, después de leer todas las páginas de
modelos de la API (200 por petición). Las variantes se consultan por modelo,
talla, color, estado y disponibilidad. Su paginación solicita 21 registros y
muestra 20 para detectar si existe una página siguiente, sin inventar un total.

El alta de variante envía modelo, talla 36–40, color negro/blanco/rojo y stock
inicial entero no negativo. PostgreSQL genera el SKU: no se introduce manualmente
ni se asigna un precio diferente. Un duplicado muestra el error y conserva el
formulario. Las reposiciones y ajustes se realizan con sus acciones específicas, descritas abajo.

Desactivar y reactivar modelos o variantes requiere confirmación. Solo se cambia
activo: se conservan SKU, stock e historial. Un modelo inactivo hace que sus
variantes no estén disponibles. El usuario normal consulta modelos y variantes
activos y no tiene formularios ni acciones de administración. La API sigue
aplicando los permisos, independientemente de los controles visibles.

Las escrituras bloquean envíos repetidos. Los errores de consulta y de escritura
se presentan por separado; no se reintenta automáticamente una escritura cuyo
resultado es incierto. Cerrar sesión invalida las respuestas pendientes y limpia
formularios, tablas y confirmaciones.

### Verificación del catálogo

```bash
node --test frontend/tests/clients.test.cjs frontend/tests/catalog.test.cjs
python -m pytest -p no:cacheprovider --noconftest app/tests/test_frontend.py -q
```

El 16/12/2026 pasaron 60 pruebas JavaScript (40 de clientes y 20 de catálogo).
Las pruebas del catálogo cubren roles, filtros, paginación, precio común, alta,
edición, duplicados, estado, bloqueos de envío y respuestas tardías. Las pruebas
de publicación incluyen también api.js y catalogo.js.

En navegador con API y PostgreSQL desechables se verificaron registro de Terra
y Luna, edición del precio de Sol, creación de SOL-38-ROJ, desactivación y
reactivación de modelo y variante, filtros de talla/color, limpieza al salir y
ocultación de administración para usuario. SQL confirmó stock 4 y 3 intacto,
modelos/variantes activos y precio histórico 49.90 conservado cuando el precio
actual pasó a 59.95. No se modificaron datos de zapateria_dev ni el esquema SQL.

La integración de avisos se describe más adelante. Los resultados de un bloque no cierran por sí solos la issue completa.


## Reposiciones y ajustes de stock (#54)

### Uso desde la interfaz

1. Iniciar sesión como administrador, abrir Catálogo y pulsar Ver variantes.
2. En la fila del SKU, elegir Reponer o Ajustar. Ambas opciones están disponibles
   también para variantes inactivas; cambiar existencias no las reactiva.
3. Reponer recibe un entero positivo: con stock 4, introducir 5 propone 9.
   Ajustar recibe una diferencia distinta de cero: con stock 9, introducir -2
   propone 7. Introducir 7 sumaría siete; no fija el stock final en siete.
4. Revisar SKU, stock mostrado y resultado previsto. Pulsar Confirmar stock
   envía la operación. Cancelar o Escape cierra sin guardarla.
5. Tras confirmación de la API se muestra el stock devuelto por el servidor y
   se vuelve a consultar la página de variantes, conservando sus filtros.
   Si deja de haber resultados en esa página, se recupera la primera.

El resultado previo es orientativo: otra persona o un pedido pueden cambiar
el stock entre la consulta y la confirmación. La API aplica la diferencia al
stock real bajo bloqueo de fila y rechaza el resultado negativo o superior a
2.147.483.647. La interfaz no envía un stock absoluto calculado en el navegador.

### Archivos y peticiones

- frontend/index.html: diálogo nativo, campo entero, ayuda, previsión y mensajes
  accesibles; título del listado enfocable tras guardar y refrescar las filas.
- frontend/js/catalogo.js: botones exclusivos del administrador, validación,
  cálculo orientativo, envío, actualización y limpieza al terminar la sesión.
- frontend/css/styles.css: separación de los botones en la tabla; se conserva
  el diálogo responsive existente y la identidad pastel de Vico.
- frontend/tests/catalog.test.cjs: casos de stock junto a los del catálogo.

Se reutiliza requestApi y las rutas existentes, sin modificar API ni SQL:

```text
POST /variantes/{id}/stock/reposiciones  {"cantidad": 5}
POST /variantes/{id}/stock/ajustes       {"cantidad": -2}
```

Durante el envío se bloquean las acciones del catálogo y los controles del
diálogo, incluido Escape. La autorización del servidor sigue siendo obligatoria.
Un 409 explica stock insuficiente o límite excedido y permite corregir la
cantidad. Un 401 termina la sesión y limpia el diálogo. Las respuestas de una
sesión anterior se descartan. Si falla la consulta posterior, se conserva el
mensaje de escritura confirmada y se presenta por separado el error de lectura.

Estas rutas no son idempotentes: repetir un envío vuelve a aplicar la diferencia.
Ante fallo de red, respuesta inválida o error del servidor, se cierra el diálogo,
se avisa de que el resultado no pudo confirmarse y se consulta el listado. No
se reintenta automáticamente: debe revisarse el stock antes de otra operación.
Esto evita el doble clic en esta pestaña; no garantiza una sola aplicación de
peticiones repetidas desde otras pestañas o clientes.

### Comprobaciones del bloque de stock

El 16/12/2026 pasaron 70 pruebas JavaScript (40 de clientes y 30 de catálogo,
10 de ellas nuevas para stock) y 11 pruebas de publicación estática. Se cubren
reposiciones, diferencias negativas, cantidades inválidas, permisos, variantes
inactivas, cancelación, conflictos, doble envío, Escape durante escritura, fallo
incierto y respuesta tardía tras cerrar sesión.

En navegador con Uvicorn y PostgreSQL desechables: stock 4 + 5 = 9; ajuste -2 = 7;
ajuste -8 rechazado por la API; ajuste -7 = 0 y disponibilidad negativa; reposición
+2 de una variante desactivada conserva su estado inactivo. El diálogo se verificó
a 390 px (337 px de ancho, sin desbordamiento de página) y Escape canceló sin envío.
SQL final: stock 2 y variante inactiva, 45 clientes ficticios, pedido y precio
histórico 49.90 intactos. Se eliminaron servidor y base temporales. No se modificó
zapateria_dev ni se repitió la suite PostgreSQL completa por este cambio de interfaz.


## Pedidos desde la interfaz (#54)

### Crear un pedido paso a paso

1. Iniciar sesión y abrir Pedidos en la cabecera. La sesión debe seguir vigente.
2. El administrador elige una ficha de cliente activa. Un usuario normal usa
   su ficha vinculada, consultada mediante GET /clientes/me: no puede seleccionar
   otra. Si no tiene ficha activa, el formulario lo explica y bloquea la creación,
   conservando la consulta de sus pedidos. El administrador puede revisar la
   vinculación. Este bloque no crea ni reclama automáticamente fichas.
3. Elegir un modelo activo; después una variante activa disponible. El selector
   muestra SKU, talla, color y existencias consultadas. Las opciones se recuperan
   de todas las páginas necesarias de la API, de 200 en 200.
4. Introducir unidades enteras positivas y pulsar Añadir al pedido. Añadir la
   misma variante acumula cantidades en una línea, respetando el límite de
   2.147.483.647. Pueden combinarse distintas variantes y modelos. Quitar elimina
   una línea del borrador; para cambiar su cantidad, quitarla y añadirla de nuevo.
5. Revisar pedido abre una confirmación con cliente, SKU y cantidades. Volver
   sin guardar o Escape conserva el borrador y no envía la creación.
6. Confirmar pedido envía únicamente cliente_id y detalles (variante_id y cantidad).
   No envía SKU, precio, subtotal, total ni estado. El servidor toma sus precios
   actuales, valida registros y existencias y descuenta stock en su transacción.
   Los precios del selector y las existencias son informativos, no una reserva.
7. Si la API confirma, se vacía el borrador, se muestra el nuevo detalle con
   precios/subtotales/total históricos y se actualizan listado y catálogo.

Actualizar clientes y modelos del pedido vuelve a consultar opciones sin borrar
las líneas ya preparadas. Permite recuperar fichas recién creadas o reactivadas.
Las variantes o cantidades del borrador aún pueden quedar obsoletas; la API las
valida al confirmar. Los borradores solo viven en memoria y se pierden al recargar
la página, cerrar sesión o caducar. No se almacenan tokens ni borradores en disco.

### Consultar, completar y cancelar

- El listado muestra ID, cliente, fecha local, estado y total histórico. Usa el
  total de coincidencias de la API y páginas de 20, ordenadas por fecha/ID
  descendentes. El administrador puede filtrar también por cliente, incluidos
  clientes inactivos para consultar su historial. El usuario ve solo sus pedidos.
- Estado y fechas están disponibles para ambos roles. Los campos datetime-local
  se interpretan en la zona del navegador y se envían como fechas ISO con zona
  UTC. Ambos límites son inclusivos, hasta los segundos introducidos. Una fecha
  inicial posterior a la final se rechaza antes de consultar.
- Ver detalle consulta el pedido y muestra cada SKU, cantidades, precios unitarios,
  subtotales y total devueltos por la API; no recalcula usando precios del catálogo.
- Un pedido pendiente ofrece Completar y Cancelar con confirmación. Completar
  envía estado completado y conserva el stock previamente descontado. Cancelar
  envía estado cancelado y devuelve las unidades una vez, según la API existente.
  Los estados terminales no ofrecen reabrir ni otra transición. Los permisos
  corresponden a las reglas actuales: admin sobre todos; usuario sobre los suyos.

### Peticiones y archivos

`frontend/js/pedidos.js` concentra opciones, borrador, filtros, paginación, detalle,
confirmaciones y tratamiento de errores. Se carga después de api.js y antes de
app.js. app.js conecta su apertura y limpieza al ciclo de sesión y actualiza el
catálogo tras una operación que pueda modificar stock. index.html contiene la
sección y el diálogo; styles.css reutiliza la identidad pastel y el contenedor
de tabla con desplazamiento horizontal propio en pantallas pequeñas.

```text
GET /pedidos/?skip=0&limit=20[&cliente_id=...&estado=...&fecha_desde=...&fecha_hasta=...]
GET /pedidos/{id}
POST /pedidos/              {"cliente_id":1,"detalles":[{"variante_id":1,"cantidad":2}]}
PATCH /pedidos/{id}/estado  {"estado":"completado"} o {"estado":"cancelado"}
```

Durante una escritura se bloquean las acciones de Pedidos y la cancelación del
diálogo. Esto no bloquea operaciones de otras pestañas o secciones: la API es
la que protege las transacciones. Los identificadores de consulta evitan que
respuestas antiguas sobrescriban filtros/detalles recientes. El cierre de sesión
invalida también respuestas de escrituras pendientes y elimina datos privados.

Un conflicto 409 conserva el borrador y explica revisar stock, registros activos
y estado; se puede volver al formulario para corregir. 403 y 404 muestran sus
mensajes sin afirmar que se haya guardado. Un 401 termina la sesión. Los errores
de refresco se muestran separados del resultado confirmado de escritura.

La creación no deduplica reintentos. Ante fallo de red, respuesta inválida o error
500, se cierra la confirmación, se consulta el listado y el catálogo, se explica
el resultado incierto y se retira el borrador enviado para evitar volver a pulsar
Confirmar con los mismos datos. No hay reintento automático: hay que comprobar
los pedidos antes de preparar otro. En un cambio de estado incierto se vuelve a
consultar también ese pedido. No se promete deduplicación entre pestañas/clientes.

### Verificación

```bash
node --test frontend/tests/clients.test.cjs frontend/tests/catalog.test.cjs frontend/tests/orders.test.cjs
python -m pytest -p no:cacheprovider --noconftest app/tests/test_frontend.py -q
```

El 16/12/2026 pasaron 91 pruebas JavaScript (40 clientes, 30 catálogo/stock,
21 pedidos) y 12 de publicación estática. Se comprobaron roles, ausencia de ficha,
líneas repetidas, cantidades/límites, quitar líneas, confirmación y cancelación,
contrato sin precios del cliente, importes históricos, estados terminales,
filtros/fechas/paginación, 409, fallo incierto, doble envío, 401, limpieza de sesión
y detalle tardío. Son pruebas de controlador con DOM simulado, complementadas
por las siguientes pruebas reales de navegador/API/PostgreSQL aislados.

En la base temporal se prepararon 23 pedidos ficticios y dos variantes con stock
4 y 6. El navegador verificó páginas de 20 y 3; creación de un pedido con dos
líneas (2 x 49.90 = 99.80 y 3 x 49.90 = 149.70; total 249.50), su cancelación,
rechazo de 99 unidades por stock insuficiente, creación de otro por una unidad y
su finalización, filtro por estado, fechas válidas y rango invertido.

Con usuario normal se verificó que solo veía los tres pedidos de su ficha,
cliente preseleccionado y bloqueado, ausencia del filtro administrativo de cliente,
creación y cancelación de un pedido propio. Escape conservó el borrador sin envío;
al salir desaparecieron listado, detalle, diálogo y borrador. A 390 px se comprobó
un diálogo de 337 px y página sin desbordamiento tras corregir el contenedor de tabla.

SQL final confirmó pedidos nuevos 24 cancelado, 25 completado, 26 cancelado,
stock 3 y 6 (solo quedó descontada la unidad del completado), líneas/precios 49.90
conservados y 45 clientes ficticios intactos. Se eliminaron la API y PostgreSQL
temporales. No se modificó zapateria_dev ni el esquema/backend. No se repitió
la suite PostgreSQL completa por este cambio de interfaz.

La integración de avisos se describe más adelante. Este bloque no publica los cambios en GitHub ni cierra por sí solo #54.


## Exportación CSV de pedidos (#54)

1. Iniciar sesión y abrir Pedidos.
2. Seleccionar cliente (solo admin), estado y fechas que se quieran exportar.
   No es necesario pulsar Filtrar pedidos: se usan los valores seleccionados en
   ese momento, aunque el listado todavía corresponda a otros filtros anteriores.
3. Pulsar Descargar CSV de pedidos. Mientras se prepara se bloquean el botón y
   los filtros para evitar envíos repetidos. Los mensajes de descarga son
   independientes del listado y de la creación/cambio de estado.
4. Revisar las descargas del navegador: el nombre propuesto es pedidos.csv.
   El navegador puede añadir un sufijo si ya existe un archivo con ese nombre.

La petición GET /pedidos/exportar utiliza la misma construcción de filtros que
el listado, sin skip ni limit: exporta todas las coincidencias permitidas por la
cuenta. El usuario normal no envía filtro administrativo de cliente y la API
restringe el resultado a su ficha vinculada. La exportación es de solo lectura.

Se conserva el CSV del servidor: columnas id, fecha_creacion, cliente, estado y
total histórico, codificación UTF-8 con BOM, importes decimales y protección de
nombres que pudieran interpretarse como fórmulas. Las fechas del archivo están
serializadas por la API; el listado las presenta en hora local del navegador.
Si no hay coincidencias, el CSV sigue incluyendo su cabecera.

api.js admite responseType: blob para esta descarga, manteniendo JSON por defecto
para las demás llamadas. Primero comprueba el estado HTTP y el tipo text/csv; no
convierte una página de error HTML/JSON en un supuesto archivo CSV. Usa Bearer en
la cabecera de la petición, nunca en la URL de descarga. pedidos.js crea un enlace
temporal a ese archivo y propone su nombre; retira el enlace tras activarlo y
libera la URL al cabo de 60 segundos o antes al limpiar la sesión.

El mensaje confirma que se ha iniciado la descarga, no que el usuario haya guardado
el archivo en una carpeta concreta. Un 401 termina la sesión. Otros errores
permiten volver a pulsar sin crear archivos vacíos ni reintentar automáticamente.
Si la respuesta llega después de salir o cambiar de sesión, no inicia una descarga.
El tiempo de espera conserva el límite de 15 segundos del cliente HTTP existente.

El 16/12/2026 pasaron 105 pruebas JavaScript (14 nuevas de exportación) y 12 de
publicación estática. Se cubren filtros sin paginación, autenticación, permisos,
cabecera sin resultados, rango de fechas inválido, tipos de respuesta, archivo
vacío, errores HTTP/red, doble clic, respuesta tardía y liberación de URL temporal.

En navegador se comprobó el mensaje de descarga iniciada contra Uvicorn y
PostgreSQL desechables. El contenido se verificó leyendo la respuesta HTTP real:
23 pedidos completos frente a los 20 visibles, 22 al filtrar cliente/estado,
ninguno más la cabecera con filtro sin coincidencias y uno propio con usuario
normal. Se comprobaron BOM, acentos, coma/comillas en el nombre, prefijo protector
de fórmulas y total histórico 49.90. No se verificó una ruta final de guardado del
navegador. Se retiraron los servicios temporales sin modificar zapateria_dev.

## Imagen original de la portada

frontend/images/vico-zapatilla-logo-transparente.png es una imagen generada para la portada
mediante la herramienta de generación de imágenes integrada. Presenta una zapatilla
con emblema y logotipo VICO, fondo transparente y tonos crema, salvia, melocotón y lavanda. HTML incluye
texto alternativo y dimensiones para reservar espacio; CSS la coloca junto al
lema en escritorio y debajo de él en móvil, manteniendo el acceso en su columna.
La imagen no se añade como producto ni altera el catálogo o sus colores acordados.

Se verificó carga real del PNG y composición en escritorio; a 390 px la imagen
mide 343 px de ancho, queda debajo del lema y no produce desbordamiento de página.

<details>
<summary>Prompt utilizado para crear el recurso</summary>

Create a NEW substantially redesigned original sneaker hero asset for Spanish shoe brand Vico. Photorealistic premium product cutout, ONE entire low top contemporary sneaker in side three-quarter view with toe pointing right. Cleaner, more striking and sculptural design than the reference: ivory upper, large pale sage suede panels, elegant flowing layered sole, subtle lavender heel accent and peach lace eyelet, natural laces. Most important: a clearly visible ORIGINAL dark sage V-shaped abstract wing/step emblem on the outer side panel, plus the exact readable brand word 'VICO' embossed below or next to the emblem and on tongue. No other brand logos. Genuine transparent alpha background, absolutely NO solid background, NO rectangle, NO floor, NO backdrop, NO checkerboard painted into image. Shoe isolated with crisp clean edges, generously fill frame with only 6 percent clear padding, no cropped parts. Premium fashion studio lighting, realistic leather texture and seams. Reference is only for the existing soft pastel palette; redesign its silhouette and branding completely. Landscape framing.

</details>


## Actualización automática de stock y pedidos (#54)

### Funcionamiento

Al iniciar sesión aparece un panel de estado y se abre /ws/events en el mismo
origen, mediante ws en HTTP o wss en HTTPS. El JWT permanece en memoria y se
envía en el primer mensaje authenticate, nunca en la URL o en almacenamiento.
El canal no recibe órdenes para crear pedidos ni modificar stock: todas las
lecturas y escrituras siguen pasando por la API REST y sus permisos.

- stock.changed provoca una nueva consulta del catálogo y de las opciones de
  variantes del pedido. pedido.changed provoca consulta del listado y, si está
  abierto, del detalle del pedido mostrado.
- ready (protocolo 1), resync y heartbeat solicitan recuperar las vistas por REST.
  Los avisos se agrupan durante 350 ms para evitar una consulta por cada línea.
- Se conservan página, filtros, borrador, cantidades y selecciones que sigan
  disponibles. Los formularios de modelo/variante no se reinician. Las opciones
  de variantes se mantienen visibles mientras llega su actualización.
- Si hay una escritura, exportación, confirmación o consulta pendiente, o el foco
  está en un formulario de pedidos o acciones que serían reemplazadas, se difiere
  el refresco. Se reintenta comprobar si ya es posible al cabo de un segundo.
  Por tanto, editar puede retrasar temporalmente la actualización visible.
- Los detalles actualizados automáticamente no toman el foco del usuario.
  Si una opción deja de estar disponible, su selección no se conserva como válida;
  el borrador se mantiene y la API valida sus líneas al confirmar.

### Conexión y recuperación

El panel distingue avisos conectados, canal sin notificaciones inmediatas,
reconexión y modo periódico. Reconectar avisos permite un intento manual.
Los fallos transitorios reintentan con esperas de 1, 2, 4, 8, 16 y hasta 30
segundos. Un cierre 1008 o protocolo incompatible detiene los reintentos
automáticos del canal; no supone por sí solo cerrar sesión, porque también puede
significar canal desactivado u origen no habilitado. Un 401 de REST sí finaliza
la sesión y limpia datos, temporizadores y conexión.

Sin conexión o sin Redis siguen disponibles los botones manuales y la recuperación
por REST. Cada 30 segundos se solicita una actualización de respaldo; el heartbeat
del servidor puede pedirla antes. Se difieren las consultas mientras la pestaña
está oculta y se solicita resincronización al volver a ella o recuperar la red.
El cliente vigila que la autenticación no tarde más de 10 segundos y que el canal
no permanezca 90 segundos sin mensajes válidos. No registra tokens o mensajes
privados en consola. Las respuestas de una sesión anterior se descartan.

Los avisos no son una reserva de stock ni una garantía de entrega de cada evento.
Pueden perderse; por eso REST es la fuente de verdad y existe recuperación
periódica. Cambios realizados directamente en SQL se recuperan mediante consultas,
no inventan avisos de API. Solo se actualizan automáticamente catálogo/pedidos;
el listado administrativo de clientes conserva su botón de actualización.

### Archivos

- frontend/js/realtime.js: autenticación del canal, agrupación, recuperación,
  reconexión, estado y ciclo de sesión/página.
- frontend/js/app.js: arranque/cierre del controlador y coordinación de vistas.
- frontend/js/catalogo.js y pedidos.js: comprobación de disponibilidad para
  refrescar y recuperación que conserva los datos introducidos.
- frontend/index.html y css/styles.css: panel de estado y botón de reconexión.
- frontend/tests/realtime.test.cjs: protocolo, temporizadores y recuperación;
  tests de catálogo/pedidos comprueban conservación de formularios y foco.

### Requisitos y estado local

Para avisos inmediatos hacen falta la revisión existente
`database/006_cache_catalogo.sql`, Redis, WS_ENABLED=true y el origen de la
interfaz en WS_ALLOWED_ORIGINS. La instalación no es automática al arrancar.
Seguir docs/websockets.md y docs/events.env.example; no volver a ejecutar 001.
No se ha añadido una migración ni modificado el protocolo del servidor.

Comprobación de desarrollo del 16/12/2026: WS_ENABLED sigue en su valor por
defecto false, falta la revisión 006 en zapateria_dev y no responde Redis en su
URL configurada. No se modificaron esa base ni el .env. En ese entorno la interfaz
funciona mediante recuperación periódica; los avisos inmediatos requieren preparar
esos requisitos y reiniciar FastAPI. No confundir este estado con la prueba
completa realizada en el entorno temporal aislado.

### Comprobaciones

```bash
node --test frontend/tests/clients.test.cjs frontend/tests/catalog.test.cjs frontend/tests/orders.test.cjs frontend/tests/realtime.test.cjs
python -m pytest -p no:cacheprovider --noconftest app/tests/test_frontend.py -q
```

El 16/12/2026 pasaron 128 pruebas JavaScript (18 del controlador de avisos y 5
nuevas de conservación de vistas, además de las 105 anteriores) y 13 pruebas de
publicación estática. Se comprueban autenticación sin token en URL, ws/wss,
protocolo, mensajes inválidos, avisos agrupados, recuperación sin canal, cierres,
espera progresiva, falta de respuesta, pestaña oculta, red, sesión y consultas
que no deben sustituir borradores o foco.

En navegador con Uvicorn, PostgreSQL y Redis desechables se verificó conexión
real ready con notificaciones disponibles. Una reposición +3 y un pedido externo
por una unidad actualizaron el stock de 4 a 6 y el listado de 23 a 24 sin recargar.
Las repeticiones llevaron el stock a 8 y 10 y el listado a 25 y 26. Se conservaron
el borrador SOL-38-ROJ por dos unidades y el precio de modelo sin guardar; tras
corregir la reconstrucción de opciones y cargar la versión actualizada, también
se conservó la variante seleccionada. Reconectar avisos volvió a autenticar y
salir ocultó el panel y limpió la sesión. La caducidad recibió 401 en REST.
Se eliminaron las bases y servicios temporales de esas pruebas.

## Verificación final de la entrega #54

El 16/12/2026 se ejecutó `python scripts/verify_advanced.py` con PostgreSQL y
Redis desechables: **538 pruebas y 138 subpruebas correctas**, sin fallos.
La base exclusiva de esa ejecución fue `zapateria_test`; el ejecutor eliminó
únicamente sus contenedores al finalizar. `zapateria_dev` no se modificó.

También pasaron las **128 pruebas JavaScript**, la comprobación sintáctica de
los cinco módulos y `git diff --check`. GitHub Actions ejecuta ahora ambas
suites: Python con servicios aislados y JavaScript con Node.js 22, sin npm.
Los recursos CSS/JS incluyen una versión en su URL para recuperar esta entrega
aunque el navegador conserve archivos anteriores.

La presentación HTML, el guion HTML y su PDF se conservan en
[docs/presentacion](presentacion/LEEME.txt). No se publican credenciales ni
los registros locales de pruebas. La evidencia de integración y el estado
actual de entrega se consultan en la PR vinculada a #54.

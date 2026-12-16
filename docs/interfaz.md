# Interfaz web — Equipo 3 (#53)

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

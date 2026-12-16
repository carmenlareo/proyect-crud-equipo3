"use strict";

// Buscamos los elementos que ya existen en el HTML.
const header = document.querySelector(".site-header");
const menuButton = document.getElementById("menu-toggle");
const navigation = document.getElementById("main-navigation");

// Debe coincidir con el punto de cambio definido en el CSS.
const smallScreen = window.matchMedia("(max-width: 900px)");

function isMenuOpen() {
  return menuButton.getAttribute("aria-expanded") === "true";
}

function closeMenu(returnFocus = true) {
  menuButton.setAttribute("aria-expanded", "false");
  menuButton.textContent = "Menú";

  if (returnFocus && smallScreen.matches) {
    menuButton.focus();
  }
}

function openMenu() {
  menuButton.setAttribute("aria-expanded", "true");
  menuButton.textContent = "Cerrar";

  const firstLink = navigation.querySelector("a[href]");

  if (firstLink) {
    firstLink.focus();
  }
}

function updateNavigation() {
  const focusWasInsideMenu = navigation.contains(document.activeElement);
  const focusWasOnButton = document.activeElement === menuButton;

  // En escritorio ocultamos el botón; los enlaces quedan visibles.
  menuButton.hidden = !smallScreen.matches;
  closeMenu(false);

  if (smallScreen.matches && focusWasInsideMenu) {
    menuButton.focus();
  } else if (!smallScreen.matches && focusWasOnButton) {
    navigation.querySelector("a[href]")?.focus();
  }
}

// Abrir o cerrar al pulsar el botón.
menuButton.addEventListener("click", () => {
  if (isMenuOpen()) {
    closeMenu();
  } else {
    openMenu();
  }
});

// Cerrar al pulsar fuera de la cabecera.
document.addEventListener("click", (event) => {
  if (isMenuOpen() && !header.contains(event.target)) {
    closeMenu(false);
  }
});

// Cerrar al elegir una sección y llevar el foco a su contenido.
navigation.addEventListener("click", (event) => {
  const link = event.target.closest("a[href^='#']");

  if (!link || !smallScreen.matches || !isMenuOpen()) {
    return;
  }

  closeMenu(false);

  const destinationId = link.getAttribute("href").slice(1);
  const destination = document.getElementById(destinationId);

  if (destination) {
    destination.setAttribute("tabindex", "-1");
    destination.focus({ preventScroll: true });
  }
});

// Escape cierra el panel. Tab mantiene el foco en sus controles.
document.addEventListener("keydown", (event) => {
  if (!smallScreen.matches || !isMenuOpen()) {
    return;
  }

  if (event.key === "Escape") {
    event.preventDefault();
    closeMenu();
    return;
  }

  if (event.key !== "Tab") {
    return;
  }

  const controls = [
    menuButton,
    ...Array.from(navigation.querySelectorAll("a[href]")).filter((link) => !link.hidden),
  ];

  const firstControl = controls[0];
  const lastControl = controls[controls.length - 1];

  if (event.shiftKey && document.activeElement === firstControl) {
    event.preventDefault();
    lastControl.focus();
  } else if (!event.shiftKey && document.activeElement === lastControl) {
    event.preventDefault();
    firstControl.focus();
  }
});

// Adaptar el menú cuando cambia el tamaño de la ventana.
smallScreen.addEventListener("change", updateNavigation);

// Activamos los estilos del menú cuando su comportamiento está preparado.
updateNavigation();
header.setAttribute("data-menu-ready", "");
// ==================================================
// Inicio y cierre de sesión
// ==================================================

const loginForm = document.getElementById("login-form");
const loginSubmit = document.getElementById("login-submit");
const loginStatus = document.getElementById("login-status");
const loginTitle = document.getElementById("login-title");
const loginDescription = document.getElementById("login-description");

const emailInput = document.getElementById("email");
const passwordInput = document.getElementById("password");

const sessionPanel = document.getElementById("session-panel");
const sessionName = document.getElementById("session-name");
const sessionRole = document.getElementById("session-role");
const logoutButton = document.getElementById("logout-button");

// No guardamos el token en archivos ni en localStorage.
let accessToken = null;
let currentAccount = null;
let sessionExpiresAt = 0;
let sessionTimer = null;
let loginInProgress = false;

function showLoginMessage(message, isError = false) {
  loginStatus.textContent = message;
  loginStatus.dataset.state = isError ? "error" : "info";
}

// Enviar una petición a la API, con un límite de espera.
async function authRequest(path, options, unauthorizedMessage) {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 15000);

  try {
    let response;

    try {
      response = await fetch(path, {
        ...options,
        cache: "no-store",
        signal: controller.signal,
      });
    } catch (error) {
      if (error.name === "AbortError") {
        throw new Error("El servidor tarda demasiado en responder.");
      }

      throw new Error(
        "No se puede conectar con el servidor. Comprueba que FastAPI sigue abierto."
      );
    }

    if (response.status === 401) {
      throw new Error(unauthorizedMessage);
    }

    if (response.status === 403) {
      throw new Error("Tu cuenta no tiene permiso para acceder.");
    }

    if (!response.ok) {
      throw new Error(
        "No se ha podido completar el acceso. Inténtalo de nuevo."
      );
    }

    try {
      return await response.json();
    } catch {
      throw new Error("El servidor ha enviado una respuesta no válida.");
    }
  } finally {
    window.clearTimeout(timeout);
  }
}

// Leer la fecha de caducidad para actualizar la pantalla.
// La validación del token y los permisos la realiza la API.
function readExpiration(token) {
  try {
    const encodedPayload = token.split(".")[1];
    const base64 = encodedPayload.replace(/-/g, "+").replace(/_/g, "/");
    const payload = JSON.parse(atob(base64));

    if (!Number.isFinite(payload.exp)) {
      throw new Error();
    }

    return payload.exp * 1000;
  } catch {
    throw new Error("No se ha podido leer la caducidad de la sesión.");
  }
}

function endSession(message, isError = false) {
  accessToken = null;
  currentAccount = null;
  sessionExpiresAt = 0;

  realtimeController.stop();
  resetClients();
  catalogController.reset();
  ordersController.reset();
  document.getElementById("orders-nav").hidden = true;
  closeMenu(false);
  document.getElementById("catalog-nav").hidden = true;

  window.clearInterval(sessionTimer);
  sessionTimer = null;

  sessionPanel.hidden = true;
  sessionName.textContent = "";
  sessionRole.textContent = "";

  loginForm.hidden = false;
  passwordInput.value = "";

  loginTitle.textContent = "Iniciar sesión";
  loginDescription.textContent =
    "Introduce el correo y la contraseña de tu cuenta.";

  showLoginMessage(message, isError);
  emailInput.focus();
}

function checkExpiration() {
  if (accessToken && Date.now() >= sessionExpiresAt) {
    endSession("Tu sesión ha caducado. Vuelve a iniciar sesión.", true);
  }
}

loginForm.addEventListener("submit", async (event) => {
  // Evitar que el navegador envíe el formulario y recargue la página.
  event.preventDefault();

  if (loginInProgress) {
    return;
  }

  loginInProgress = true;
  loginSubmit.disabled = true;
  loginSubmit.textContent = "Entrando…";
  loginForm.setAttribute("aria-busy", "true");
  showLoginMessage("Comprobando tus datos…");

  try {
    // La API espera username y password como formulario.
    const formData = new URLSearchParams({
      username: emailInput.value.trim(),
      password: passwordInput.value,
    });

    const tokenData = await authRequest(
      "/auth/login",
      {
        method: "POST",
        body: formData,
      },
      "Correo o contraseña incorrectos, o cuenta inactiva."
    );

    if (
      typeof tokenData.access_token !== "string" ||
      tokenData.token_type?.toLowerCase() !== "bearer"
    ) {
      throw new Error("La respuesta de acceso no es válida.");
    }

    // Antes de mostrar la cuenta, la consultamos con su token.
    const account = await authRequest(
      "/auth/me",
      {
        headers: {
          Authorization: `Bearer ${tokenData.access_token}`,
        },
      },
      "No se ha podido validar la sesión. Vuelve a entrar."
    );

    const expiration = readExpiration(tokenData.access_token);

    if (expiration <= Date.now()) {
      throw new Error("La sesión ha caducado. Vuelve a entrar.");
    }

    accessToken = tokenData.access_token;
    sessionExpiresAt = expiration;
    currentAccount = account;

    sessionName.textContent = `Hola, ${account.nombre}.`;
    sessionRole.textContent =
      account.rol === "admin"
        ? "Cuenta de administrador"
        : "Cuenta de usuario";

    loginTitle.textContent = "Mi espacio";
    loginDescription.textContent = "Has accedido correctamente.";

    loginForm.hidden = true;
    sessionPanel.hidden = false;
    sessionPanel.focus();

    sessionTimer = window.setInterval(checkExpiration, 1000);

    if (account.rol === "admin") {
      void loadClients();
    }
    document.getElementById("catalog-nav").hidden = false;
    void catalogController.open();
    document.getElementById("orders-nav").hidden = false;
    void ordersController.open();
    realtimeController.start();
  } catch (error) {
    endSession(error.message, true);
  } finally {
    passwordInput.value = "";

    loginInProgress = false;
    loginSubmit.disabled = false;
    loginSubmit.textContent = "Entrar";
    loginForm.removeAttribute("aria-busy");
  }
});

logoutButton.addEventListener("click", () => {
  endSession("Has cerrado sesión.");
});

// Comprobar la caducidad al volver a una pestaña que estaba en segundo plano.
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) {
    checkExpiration();
  }
});

// Habilitar el formulario únicamente cuando se sirve mediante HTTP o HTTPS.
if (["http:", "https:"].includes(window.location.protocol)) {
  loginSubmit.disabled = false;
} else {
  showLoginMessage(
    "Abre esta página desde http://127.0.0.1:8000/interfaz/",
    true
  );
}
// ==================================================
// Clientes del administrador: listado, páginas y alta
// ==================================================

const clientsSection = document.getElementById("clients-section");
const clientsStatus = document.getElementById("clients-status");
const clientsBody = document.getElementById("clients-body");
const clientsTableWrapper = document.getElementById("clients-table-wrapper");
const clientsRefresh = document.getElementById("clients-refresh");
const clientsPagination = document.getElementById("clients-pagination");
const clientsPrevious = document.getElementById("clients-previous");
const clientsNext = document.getElementById("clients-next");
const clientsPageLabel = document.getElementById("clients-page-label");

const clientsCreateForm = document.getElementById("clients-create-form");
const clientsCreateFields = document.getElementById("clients-create-fields");
const clientsCreateSubmit = document.getElementById("clients-create-submit");
const clientsCreateStatus = document.getElementById("clients-create-status");
const clientNameInput = document.getElementById("client-name");
const clientEmailInput = document.getElementById("client-email");
const clientPhoneInput = document.getElementById("client-phone");

const clientEditorTitle = document.getElementById("clients-create-title");
const clientEditCancel = document.getElementById("client-edit-cancel");
const clientsActionStatus = document.getElementById("clients-action-status");
const clientStateDialog = document.getElementById("client-state-dialog");
const clientStateForm = document.getElementById("client-state-form");
const clientStateTitle = document.getElementById("client-state-title");
const clientStateDescription = document.getElementById("client-state-description");
const clientStateConfirm = document.getElementById("client-state-confirm");
const clientStateCancel = document.getElementById("client-state-cancel");
const clientStateStatus = document.getElementById("client-state-status");

let editingClientId = null;
let clientEditorBaseline = { nombre: "", email: "", telefono: "" };
let clientActionButtons = [];
let pendingClientState = null;
let clientsChangingState = false;
let clientsStateId = 0;

const CLIENTS_PAGE_SIZE = 20;
let clientsPage = 0;
let clientsHasNext = false;
let clientsLoading = false;
let clientsLoadId = 0;
let clientsCreateId = 0;
let clientsCreating = false;

function updateClientsPagination() {
  const writing = clientsCreating || clientsChangingState;
  clientsPageLabel.textContent = `Página ${clientsPage + 1}`;
  clientsPrevious.disabled = clientsLoading || writing || clientsPage === 0;
  clientsNext.disabled = clientsLoading || writing || !clientsHasNext;
  clientsRefresh.disabled = clientsLoading || writing;
  clientsCreateFields.disabled = writing;
  for (const { button, validId } of clientActionButtons) {
    button.disabled = writing || !validId;
  }
}

function clearClientFieldErrors() {
  for (const input of [clientNameInput, clientEmailInput, clientPhoneInput]) {
    input.removeAttribute("aria-invalid");
  }
}

function showClientCreateMessage(message, state = "info") {
  clientsCreateStatus.textContent = message;
  clientsCreateStatus.dataset.state = state;
}

function resetClients() {
  // Invalidar también respuestas pendientes del alta de otra sesión.
  clientsLoadId += 1;
  clientsCreateId += 1;
  clientsStateId += 1;
  clientsChangingState = false;
  pendingClientState = null;
  if (clientStateDialog.open) clientStateDialog.close();
  clientStateForm.removeAttribute("aria-busy");
  clientStateConfirm.disabled = false;
  clientStateCancel.disabled = false;
  clientStateStatus.textContent = "";
  clientStateDescription.textContent = "";
  clientStateTitle.textContent = "Cambiar estado del cliente";
  clientStateConfirm.textContent = "Confirmar";
  clientsActionStatus.textContent = "";
  clientsActionStatus.dataset.state = "info";
  clientsPage = 0;
  clientsHasNext = false;
  clientsLoading = false;
  clientsCreating = false;

  clientsSection.hidden = true;
  clientsTableWrapper.hidden = true;
  clientsPagination.hidden = true;
  clientsBody.replaceChildren();
  clientActionButtons = [];
  clientsStatus.textContent = "";
  clientsStatus.dataset.state = "info";
  clientsSection.removeAttribute("aria-busy");

  resetClientEditor();
  clientsCreateForm.removeAttribute("aria-busy");
  clientsCreateFields.disabled = false;
  clientsCreateSubmit.disabled = false;
  clientsCreateSubmit.textContent = "Crear cliente";
  clearClientFieldErrors();
  showClientCreateMessage("");
  updateClientsPagination();
}

function renderClients(clients) {
  const fragment = document.createDocumentFragment();
  clientActionButtons = [];
  for (const client of clients) {
    const row = document.createElement("tr");
    row.dataset.clientId = String(client.id);
    const values = [
      client.nombre, client.email, client.telefono ?? "—",
      client.activo ? "Activo" : "Inactivo",
    ];
    for (const value of values) {
      const cell = document.createElement("td");
      cell.textContent = String(value ?? "—");
      row.append(cell);
    }
    const actions = document.createElement("td");
    const group = document.createElement("div");
    group.className = "client-row-actions";
    for (const action of ["edit", "state"]) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "button button-secondary";
      button.textContent = action === "edit" ? "Editar" : client.activo ? "Desactivar" : "Reactivar";
      button.setAttribute("aria-label", `${button.textContent} a ${client.nombre}`);
      button.addEventListener("click", () => {
        if (action === "edit") startClientEdit(client);
        else openClientStateDialog(client);
      });
      clientActionButtons.push({ button, validId: Number.isInteger(client.id) });
      group.append(button);
    }
    actions.append(group);
    row.append(actions);
    fragment.append(row);
  }
  clientsBody.replaceChildren(fragment);
  updateClientsPagination();
}

async function loadClients(page = clientsPage) {
  if (!accessToken || currentAccount?.rol !== "admin") return;
  if (!Number.isInteger(page) || page < 0) return;

  const loadId = ++clientsLoadId;
  clientsLoading = true;
  clientsSection.hidden = false;
  clientsTableWrapper.hidden = true;
  clientsBody.replaceChildren();
  clientActionButtons = [];
  clientsSection.setAttribute("aria-busy", "true");
  clientsStatus.dataset.state = "info";
  clientsStatus.textContent = "Cargando clientes…";
  updateClientsPagination();

  try {
    // Un registro extra permite saber si existe otra página sin inventar un total.
    const query = new URLSearchParams({
      skip: String(page * CLIENTS_PAGE_SIZE),
      limit: String(CLIENTS_PAGE_SIZE + 1),
    });
    const clients = await requestApi(`/clientes/?${query}`, { token: accessToken });
    if (loadId !== clientsLoadId) return;
    if (!Array.isArray(clients)) {
      throw new Error("El listado recibido no tiene el formato esperado.");
    }

    // Si otra operación vació la página, recuperar la primera con una sola consulta.
    if (clients.length === 0 && page > 0) {
      await loadClients(0);
      return;
    }

    clientsPage = page;
    clientsHasNext = clients.length > CLIENTS_PAGE_SIZE;
    const visibleClients = clients.slice(0, CLIENTS_PAGE_SIZE);
    clientsPagination.hidden = visibleClients.length === 0;

    if (visibleClients.length === 0) {
      clientsStatus.textContent = "No hay clientes registrados.";
      return;
    }

    renderClients(visibleClients);
    clientsTableWrapper.hidden = false;
    const first = page * CLIENTS_PAGE_SIZE + 1;
    const last = first + visibleClients.length - 1;
    clientsStatus.textContent = `Mostrando clientes ${first}–${last}.`;
  } catch (error) {
    if (loadId !== clientsLoadId) return;
    if (error.status === 401) {
      endSession("Tu sesión ya no es válida. Vuelve a entrar.", true);
      return;
    }
    clientsStatus.dataset.state = "error";
    clientsStatus.textContent = error.message;
  } finally {
    if (loadId === clientsLoadId) {
      clientsLoading = false;
      clientsSection.removeAttribute("aria-busy");
      updateClientsPagination();
    }
  }
}

async function createClient(event) {
  event.preventDefault();
  if (!accessToken || currentAccount?.rol !== "admin" || clientsCreating || clientsChangingState) return;
  if (!clientsCreateForm.reportValidity()) return;

  clearClientFieldErrors();
  const nombre = clientNameInput.value.trim();
  const email = clientEmailInput.value.trim().toLowerCase();
  const telefono = clientPhoneInput.value.trim() || null;

  if (!nombre) {
    clientNameInput.setAttribute("aria-invalid", "true");
    showClientCreateMessage("Escribe un nombre que no contenga solo espacios.", "error");
    clientNameInput.focus();
    return;
  }

  const targetId = editingClientId;
  const editing = targetId !== null;
  const page = clientsPage;
  let saved = false;
  const createId = ++clientsCreateId;
  clientsCreating = true;
  clientsCreateFields.disabled = true;
  clientsCreateSubmit.disabled = true;
  clientsCreateSubmit.textContent = "Guardando…";
  clientsCreateForm.setAttribute("aria-busy", "true");
  showClientCreateMessage(editing ? "Guardando cambios…" : "Guardando cliente…");
  updateClientsPagination();

  try {
    const created = await requestApi(editing ? `/clientes/${targetId}` : "/clientes/", {
      token: accessToken,
      method: editing ? "PATCH" : "POST",
      headers: { "Content-Type": "application/json" },
      // Editar datos no debe reactivar una ficha ni alterar su vínculo de usuario.
      body: JSON.stringify(editing
        ? { nombre, email, telefono }
        : { nombre, email, telefono, activo: true }),
    });
    if (createId !== clientsCreateId) return;
    if (!created || !Number.isInteger(created.id)) {
      throw new Error("No se ha podido confirmar la respuesta del alta.");
    }

    saved = true;
    resetClientEditor();
    showClientCreateMessage(editing
      ? "Cliente actualizado correctamente." : "Cliente creado correctamente.", "success");
    // Un fallo al refrescar no convierte una escritura confirmada en una fallida.
    await loadClients(editing ? page : 0);
  } catch (error) {
    if (createId !== clientsCreateId) return;
    if (error.status === 401) {
      endSession("Tu sesión ya no es válida. Vuelve a entrar.", true);
      return;
    }
    if (error.status === 409) {
      clientEmailInput.setAttribute("aria-invalid", "true");
      showClientCreateMessage("Ya existe un cliente con ese correo electrónico.", "error");
    } else if (error.status === 404 && editing) {
      showClientCreateMessage("Este cliente ya no está disponible. Cancela la edición y actualiza el listado.", "error");
    } else if (error.status === 422) {
      showClientCreateMessage("Revisa el nombre, el correo y el teléfono del cliente.", "error");
    } else if (!error.status || error.status >= 500) {
      showClientCreateMessage(
        editing
          ? "No se han podido confirmar los cambios. Comprueba la ficha antes de reintentarlo."
          : "No se ha podido confirmar el alta. Actualiza el listado antes de volver a enviarla.",
        "error"
      );
    } else {
      showClientCreateMessage(error.message, "error");
    }
  } finally {
    if (createId === clientsCreateId) {
      clientsCreating = false;
      clientsCreateFields.disabled = false;
      clientsCreateSubmit.disabled = false;
      clientsCreateSubmit.textContent = editingClientId === null ? "Crear cliente" : "Guardar cambios";
      clientsCreateForm.removeAttribute("aria-busy");
      updateClientsPagination();
      if (saved) clientNameInput.focus();
      else if (clientEmailInput.getAttribute("aria-invalid") === "true") clientEmailInput.focus();
    }
  }
}

clientsRefresh.addEventListener("click", () => {
  if (!clientsCreating && !clientsChangingState) void loadClients();
});
clientsPrevious.addEventListener("click", () => {
  if (!clientsLoading && !clientsCreating && !clientsChangingState && clientsPage > 0) void loadClients(clientsPage - 1);
});
clientsNext.addEventListener("click", () => {
  if (!clientsLoading && !clientsCreating && !clientsChangingState && clientsHasNext) void loadClients(clientsPage + 1);
});
clientsCreateForm.addEventListener("submit", createClient);
for (const input of [clientNameInput, clientEmailInput, clientPhoneInput]) {
  input.addEventListener("input", () => input.removeAttribute("aria-invalid"));
}

function clientEditorIsDirty() {
  return clientNameInput.value !== clientEditorBaseline.nombre ||
    clientEmailInput.value !== clientEditorBaseline.email ||
    clientPhoneInput.value !== clientEditorBaseline.telefono;
}

function resetClientEditor() {
  editingClientId = null;
  clientEditorBaseline = { nombre: "", email: "", telefono: "" };
  clientsCreateForm.reset();
  clientEditorTitle.textContent = "Nuevo cliente";
  clientEditCancel.hidden = true;
  clientsCreateSubmit.textContent = "Crear cliente";
  clearClientFieldErrors();
  showClientCreateMessage("");
}

function startClientEdit(client) {
  if (!accessToken || currentAccount?.rol !== "admin" ||
      clientsCreating || clientsChangingState || !Number.isInteger(client.id)) return;
  if (clientEditorIsDirty() && !window.confirm(
    "Hay cambios sin guardar en el formulario. ¿Quieres descartarlos para editar esta ficha?"
  )) return;

  editingClientId = client.id;
  clientEditorBaseline = {
    nombre: client.nombre,
    email: client.email,
    telefono: client.telefono ?? "",
  };
  clientNameInput.value = clientEditorBaseline.nombre;
  clientEmailInput.value = clientEditorBaseline.email;
  clientPhoneInput.value = clientEditorBaseline.telefono;
  clientEditorTitle.textContent = "Editar cliente";
  clientsCreateSubmit.textContent = "Guardar cambios";
  clientEditCancel.hidden = false;
  clearClientFieldErrors();
  showClientCreateMessage(`Editando la ficha de ${client.nombre}.`);
  clientNameInput.focus();
}

function cancelClientEditing() {
  if (clientsCreating || clientsChangingState) return;
  if (clientEditorIsDirty() && !window.confirm(
    "¿Quieres descartar los cambios sin guardar de esta ficha?"
  )) return;
  resetClientEditor();
  clientNameInput.focus();
}

function openClientStateDialog(client) {
  if (!accessToken || currentAccount?.rol !== "admin" ||
      clientsCreating || clientsChangingState || !Number.isInteger(client.id)) return;
  pendingClientState = { id: client.id, nombre: client.nombre, activo: !client.activo };
  clientStateTitle.textContent = client.activo ? "Desactivar cliente" : "Reactivar cliente";
  clientStateDescription.textContent = client.activo
    ? `¿Quieres desactivar a ${client.nombre}? Su ficha y su historial se conservarán.`
    : `¿Quieres reactivar a ${client.nombre}? La ficha volverá a estar activa.`;
  clientStateConfirm.textContent = client.activo ? "Desactivar" : "Reactivar";
  clientStateConfirm.disabled = false;
  clientStateCancel.disabled = false;
  clientStateStatus.textContent = "";
  clientStateStatus.dataset.state = "info";
  clientStateDialog.showModal();
  // La acción inicial del teclado es cancelar, no cambiar el estado.
  clientStateCancel.focus();
}

async function confirmClientState(event) {
  event.preventDefault();
  if (!accessToken || currentAccount?.rol !== "admin" || !pendingClientState ||
      clientsCreating || clientsChangingState) return;

  const operation = { ...pendingClientState };
  const stateId = ++clientsStateId;
  const page = clientsPage;
  clientsChangingState = true;
  clientStateConfirm.disabled = true;
  clientStateCancel.disabled = true;
  clientStateForm.setAttribute("aria-busy", "true");
  clientStateStatus.textContent = "Guardando estado…";
  updateClientsPagination();

  try {
    // DELETE es desactivación lógica en esta API; no elimina la ficha.
    const updated = await requestApi(`/clientes/${operation.id}`, {
      token: accessToken,
      method: operation.activo ? "PATCH" : "DELETE",
      ...(operation.activo ? {
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ activo: true }),
      } : {}),
    });
    if (stateId !== clientsStateId) return;
    if (!updated || updated.id !== operation.id || updated.activo !== operation.activo) {
      throw new Error("No se ha podido confirmar el estado del cliente.");
    }

    clientStateDialog.close();
    pendingClientState = null;
    clientsActionStatus.dataset.state = "success";
    clientsActionStatus.textContent = operation.activo
      ? "Cliente reactivado correctamente."
      : "Cliente desactivado. Su ficha y su historial se conservan.";
    await loadClients(page);
    if (stateId === clientsStateId) {
      (clientsTableWrapper.hidden ? clientsRefresh : clientsTableWrapper).focus();
    }
  } catch (error) {
    if (stateId !== clientsStateId) return;
    if (error.status === 401) {
      endSession("Tu sesión ya no es válida. Vuelve a entrar.", true);
      return;
    }
    clientStateStatus.dataset.state = "error";
    clientStateStatus.textContent = error.status === 404
      ? "Este cliente ya no está disponible. Cierra y actualiza el listado."
      : !error.status || error.status >= 500
        ? "No se ha podido confirmar el cambio. Cierra y actualiza el listado antes de reintentarlo."
        : error.message;
  } finally {
    if (stateId === clientsStateId) {
      clientsChangingState = false;
      clientStateConfirm.disabled = false;
      clientStateCancel.disabled = false;
      clientStateForm.removeAttribute("aria-busy");
      updateClientsPagination();
    }
  }
}

clientEditCancel.addEventListener("click", cancelClientEditing);
clientStateForm.addEventListener("submit", confirmClientState);
clientStateCancel.addEventListener("click", () => {
  if (!clientsChangingState) clientStateDialog.close();
});
clientStateDialog.addEventListener("cancel", (event) => {
  // Escape no debe aparentar que una escritura enviada se ha cancelado.
  if (clientsChangingState) event.preventDefault();
});
clientStateDialog.addEventListener("close", () => {
  if (!clientsChangingState) pendingClientState = null;
});


const catalogController = createCatalogController({
  getSession: () => ({ token: accessToken, account: currentAccount }),
  onUnauthorized: () => endSession("Tu sesión ya no es válida. Vuelve a entrar.", true),
});

const ordersController = createOrdersController({
  getSession: () => ({ token: accessToken, account: currentAccount }),
  onUnauthorized: () => endSession("Tu sesión ya no es válida. Vuelve a entrar.", true),
  onStockChanged: () => { void catalogController.refresh(); },
});

const realtimeController = createRealtimeController({
  getSession: () => ({ token: accessToken, account: currentAccount }),
  onRefresh: async (work) => {
    if (!catalogController.canRefresh() || !ordersController.canRefresh()) return false;
    await Promise.all([
      ...(work.stock || work.full ? [catalogController.reconcile()] : []),
      ordersController.reconcile(work),
    ]);
    return true;
  },
});

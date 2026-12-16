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
    ...navigation.querySelectorAll("a[href]"),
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
  sessionExpiresAt = 0;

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
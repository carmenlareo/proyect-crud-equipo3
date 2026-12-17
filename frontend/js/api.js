"use strict";

async function requestApi(path, { token, responseType = "json", ...options } = {}) {
  const url = new URL(path, window.location.origin);

  if (url.origin !== window.location.origin) {
    throw new Error("La petición debe dirigirse a esta aplicación.");
  }

  const headers = new Headers(options.headers);

  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 15000);

  try {
    const response = await fetch(url, {
      ...options,
      headers,
      cache: "no-store",
      signal: controller.signal,
    });

    if (!response.ok) {
      const messages = {
        401: "La sesión ha caducado o ya no es válida.",
        403: "Tu cuenta no tiene permiso para esta operación.",
        404: "No se ha encontrado el recurso solicitado.",
        409: "La operación entra en conflicto con los datos actuales.",
        422: "Revisa los datos enviados.",
      };

      const error = new Error(
        messages[response.status] ||
          "No se ha podido completar la petición."
      );

      error.status = response.status;
      throw error;
    }

    if (response.status === 204) {
      return null;
    }

    if (responseType === "blob") {
      if (!/^text\/csv(?:;|$)/i.test(response.headers.get("Content-Type") || "")) {
        throw new Error("El servidor no ha enviado un archivo CSV válido.");
      }
      return await response.blob();
    }

    return await response.json();
  } catch (error) {
    if (error.name === "AbortError") {
      throw new Error("El servidor tarda demasiado en responder.");
    }

    if (error instanceof TypeError) {
      throw new Error(
        "No se puede conectar con el servidor. Inténtalo de nuevo."
      );
    }

    if (error instanceof SyntaxError) {
      throw new Error("El servidor ha enviado una respuesta no válida.");
    }

    throw error;
  } finally {
    window.clearTimeout(timeout);
  }
}
"use strict";

// El canal avisa; REST sigue siendo la fuente de datos y permisos.
function createRealtimeController({ getSession, onRefresh }) {
  const panel = document.getElementById("realtime-panel");
  const status = document.getElementById("realtime-status");
  const reconnect = document.getElementById("realtime-reconnect");
  let generation = 0, socket = null, retry = null, batch = null, fallback = null, watchdog = null;
  let attempts = 0, ready = false, running = false, policyBlocked = false, refreshing = false;
  let pending = { stock: false, orders: false, full: false };
  const active = epoch => running && generation === epoch && Boolean(getSession().token);
  function message(text, state = "info") { status.textContent = text; status.dataset.state = state; }
  function clearTimer(name) {
    if (name === "retry") { window.clearTimeout(retry); retry = null; }
    if (name === "batch") { window.clearTimeout(batch); batch = null; }
    if (name === "watchdog") { window.clearTimeout(watchdog); watchdog = null; }
  }
  function disconnect() {
    clearTimer("watchdog");
    const old = socket; socket = null; ready = false;
    if (old) { old.onopen = old.onmessage = old.onerror = old.onclose = null; old.close(); }
  }
  function stop() {
    generation++; running = false; refreshing = false; policyBlocked = false;
    clearTimer("retry"); clearTimer("batch"); disconnect();
    window.clearInterval(fallback); fallback = null;
    pending = {stock:false,orders:false,full:false};
    panel.hidden = true; status.textContent = "";
  }
  function scheduleRefresh(kind = "full") {
    if (!running || !getSession().token) return;
    pending[kind] = true;
    if (batch !== null || refreshing || document.hidden) return;
    const epoch = generation;
    batch = window.setTimeout(() => { batch = null; void flush(epoch); }, 350);
  }
  async function flush(epoch) {
    if (!active(epoch) || document.hidden || refreshing) return;
    refreshing = true;
    const work = {...pending}; pending = {stock:false,orders:false,full:false};
    try {
      const refreshed = await onRefresh(work);
      if (!active(epoch)) return;
      if (refreshed === false) for (const kind of Object.keys(work)) pending[kind] ||= work[kind];
    } catch (_) {
      if (!active(epoch)) return;
      message("No se pudo actualizar todo. Puedes usar los botones de actualización; se volverá a consultar periódicamente.", "error");
      // Los fallos de lectura se recuperan con el siguiente ciclo, sin un bucle inmediato.
    } finally {
      if (active(epoch)) {
        refreshing = false;
        if (Object.values(pending).some(Boolean) && batch === null) {
          batch = window.setTimeout(() => { batch = null; void flush(epoch); }, 1000);
        }
      }
    }
  }
  function retryLater(epoch) {
    if (!active(epoch) || policyBlocked || retry !== null || document.hidden || window.navigator?.onLine === false) return;
    const delay = Math.min(30000, 1000 * (2 ** Math.min(attempts++, 5)));
    retry = window.setTimeout(() => { retry = null; connect(epoch); }, delay);
  }
  function armWatchdog(epoch, current, delay) {
    clearTimer("watchdog");
    watchdog = window.setTimeout(() => {
      if (!active(epoch) || socket !== current) return;
      disconnect(); message("Canal sin respuesta · actualización periódica disponible.");
      scheduleRefresh(); retryLater(epoch);
    }, delay);
  }
  function connect(epoch) {
    if (!active(epoch) || socket || policyBlocked || document.hidden) return;
    if (typeof WebSocket === "undefined") { message("Actualización periódica · este navegador no dispone del canal de avisos."); return; }
    if (window.navigator?.onLine === false) { message("Sin conexión · se actualizará al recuperar la red."); return; }
    message("Conectando los avisos de pedidos y stock…");
    try {
      const url = new URL("/ws/events", window.location.origin);
      url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
      const current = new WebSocket(url.href); socket = current;
      armWatchdog(epoch, current, 10000);
      current.onopen = () => {
        if (!active(epoch) || socket !== current) return;
        // El JWT viaja en el primer mensaje, nunca en URL ni almacenamiento.
        try { current.send(JSON.stringify({type:"authenticate",access_token:getSession().token})); }
        catch (_) { disconnect(); retryLater(epoch); }
      };
      current.onmessage = event => {
        if (!active(epoch) || socket !== current) return;
        let notice;
        try { notice = JSON.parse(event.data); } catch (_) { return; }
        if (!notice || typeof notice !== "object") return;
        if (notice.type === "ready") {
          if (notice.protocol !== 1) {
            policyBlocked = true; disconnect(); message("Canal incompatible · actualización periódica disponible."); return;
          }
          ready = true; attempts = 0;
        } else if (!ready) return;
        else if (!["heartbeat", "resync", "stock.changed", "pedido.changed", "pong"].includes(notice.type)) return;
        armWatchdog(epoch, current, 90000);
        if (["ready", "heartbeat", "resync"].includes(notice.type)) {
          message(notice.notifications_available === true
            ? "Avisos en directo conectados · stock y pedidos se actualizan automáticamente."
            : "Sin avisos inmediatos · actualización mediante consultas periódicas.");
          scheduleRefresh();
        } else if (notice.type === "stock.changed" && Number.isSafeInteger(notice.variante_id) && notice.variante_id > 0) scheduleRefresh("stock");
        else if (notice.type === "pedido.changed" && Number.isSafeInteger(notice.pedido_id) && notice.pedido_id > 0) scheduleRefresh("orders");
      };
      current.onerror = () => { if (active(epoch) && socket === current) message("Canal no disponible · actualización periódica disponible."); };
      current.onclose = event => {
        if (!active(epoch) || socket !== current) return;
        socket = null; ready = false; clearTimer("watchdog");
        if (event.code === 1008) {
          policyBlocked = true;
          message("Canal no habilitado o no autorizado · actualización periódica disponible.");
        } else message("Reconectando avisos · actualización periódica disponible.");
        scheduleRefresh(); retryLater(epoch);
      };
    } catch (_) { disconnect(); message("Canal no disponible · actualización periódica disponible."); retryLater(epoch); }
  }
  function resume() {
    if (!running || !getSession().token || document.hidden) return;
    scheduleRefresh();
    if (!socket && !policyBlocked) { clearTimer("retry"); connect(generation); }
  }
  function start() {
    stop(); if (!getSession().token) return;
    running = true; attempts = 0; panel.hidden = false;
    fallback = window.setInterval(() => scheduleRefresh(), 30000);
    connect(generation);
  }
  reconnect.addEventListener("click", () => {
    if (!running) return;
    policyBlocked = false; attempts = 0; clearTimer("retry"); disconnect(); resume();
  });
  document.addEventListener("visibilitychange", resume);
  window.addEventListener("online", resume);
  window.addEventListener("offline", () => {
    if (!running) return;
    clearTimer("retry"); disconnect(); message("Sin conexión · se actualizará al recuperar la red.");
  });
  window.addEventListener("pagehide", stop);
  window.addEventListener("pageshow", () => { if (!running && getSession().token) start(); });
  return {start, stop};
}

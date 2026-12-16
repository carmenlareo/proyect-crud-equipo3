"use strict";

// La API conserva precios históricos, permisos y transacciones de stock.
function createOrdersController({ getSession, onUnauthorized, onStockChanged }) {
  const ui = Object.fromEntries([
    "section", "refresh", "status", "action-status", "filters", "filter-fields",
    "export", "export-status",
    "filter-client-field", "filter-client", "filter-state", "filter-from", "filter-to",
    "table", "body", "previous", "next", "page", "editor", "form-status",
    "client", "model", "variant", "quantity", "add", "lines", "review",
    "detail", "detail-title", "detail-content", "dialog", "confirm-form", "confirm-title",
    "confirm-description", "confirm-status", "confirm", "cancel", "refresh-options",
  ].map(name => [name, document.getElementById(`orders-${name}`)]));
  const currency = new Intl.NumberFormat("es-ES", { style: "currency", currency: "EUR" });
  let generation = 0, listRequest = 0, detailRequest = 0, optionsRequest = 0, variantsRequest = 0;
  let exporting = false, exportRequest = 0;
  const downloads = new Map();
  let page = 0, total = 0, loadingList = false, loadingOptions = false, loadingVariants = false, writing = false;
  let clients = [], models = [], variants = [], cart = [], pending = null;
  let shownDetail = null;
  const admin = () => getSession().account?.rol === "admin";
  const alive = epoch => epoch === generation && Boolean(getSession().token);
  const call = (path, options = {}) => requestApi(path, { ...options, token: getSession().token });
  const message = (target, text, state = "info") => { target.textContent = text; target.dataset.state = state; };
  function node(tag, text = "", className = "") {
    const result = document.createElement(tag); result.textContent = text; result.className = className; return result;
  }
  function button(text, label, action) {
    const result = node("button", text, "button button-secondary"); result.type = "button";
    result.setAttribute("aria-label", label); result.disabled = writing;
    result.addEventListener("click", action); return result;
  }
  function failure(error, target, epoch) {
    if (!alive(epoch)) return;
    if (error.status === 401) onUnauthorized(); else message(target, error.message, "error");
  }
  function controls() {
    ui.refresh.disabled = writing || loadingList;
    ui["refresh-options"].disabled = writing || loadingOptions;
    ui["filter-fields"].disabled = writing || exporting;
    ui.export.disabled = writing || exporting;
    ui.export.textContent = exporting ? "Preparando CSV…" : "Descargar CSV de pedidos";
    ui.previous.disabled = writing || loadingList || page === 0;
    ui.next.disabled = writing || loadingList || (page + 1) * 20 >= total;
    ui.client.disabled = writing || loadingOptions || !admin();
    ui.model.disabled = writing || loadingOptions;
    ui.variant.disabled = writing || loadingOptions || loadingVariants || !variants.length;
    ui.quantity.disabled = writing || loadingOptions || loadingVariants;
    ui.add.disabled = writing || loadingOptions || loadingVariants || !variants.length;
    ui.review.disabled = writing || loadingOptions || !cart.length || !clients.some(c => c.activo && c.id === Number(ui.client.value));
    ui.confirm.disabled = ui.cancel.disabled = writing;
    for (const root of [ui.body, ui.lines, ui["detail-content"]]) {
      for (const control of root.querySelectorAll("button")) control.disabled = writing;
    }
  }
  function options(target, items, label, placeholder, previous = target.value) {
    const nodes = [node("option", placeholder)]; nodes[0].value = "";
    for (const item of items) { const opt = node("option", label(item)); opt.value = String(item.id); nodes.push(opt); }
    target.replaceChildren(...nodes);
    target.value = items.some(item => String(item.id) === previous) ? previous : "";
  }
  async function allPages(path, params, epoch, current) {
    const all = [], ids = new Set();
    for (let skip = 0; ; skip += 200) {
      const query = new URLSearchParams({ ...params, skip: String(skip), limit: "200" });
      const batch = await call(`${path}?${query}`);
      if (!alive(epoch) || !current()) return null;
      if (!Array.isArray(batch)) throw new Error("El listado recibido no es válido.");
      for (const item of batch) {
        if (!Number.isInteger(item.id) || ids.has(item.id)) throw new Error("No se ha podido recorrer el listado.");
        ids.add(item.id); all.push(item);
      }
      if (batch.length < 200) return all;
    }
  }
  function reset() {
    generation++; listRequest++; detailRequest++; optionsRequest++; variantsRequest++; exportRequest++;
    exporting = false;
    for (const [url, timer] of downloads) {
      window.clearTimeout(timer); URL.revokeObjectURL(url);
    }
    downloads.clear();
    page = total = 0; loadingList = loadingOptions = loadingVariants = writing = false;
    clients = []; models = []; variants = []; cart = []; pending = null; shownDetail = null;
    ui.section.hidden = ui.table.hidden = ui.detail.hidden = true;
    if (ui.dialog.open) ui.dialog.close();
    ui["confirm-form"].removeAttribute("aria-busy");
    for (const name of ["body", "lines", "detail-content"]) ui[name].replaceChildren();
    for (const name of ["client", "model", "variant", "filter-client"]) options(ui[name], [], () => "", "Selecciona una opción");
    for (const name of ["filter-state", "filter-from", "filter-to"]) ui[name].value = "";
    ui.quantity.value = "1";
    for (const name of ["status", "form-status", "action-status", "confirm-status", "confirm-description", "export-status"]) message(ui[name], "");
    ui.page.textContent = "Página 1";
    controls();
  }
  async function loadOptions() {
    const epoch = generation, request = ++optionsRequest;
    if (!alive(epoch) || writing) return;
    loadingOptions = true; controls(); message(ui["form-status"], "Cargando clientes y modelos…");
    try {
      let people;
      if (admin()) people = await allPages("/clientes/", {solo_activos:"false"}, epoch, () => request === optionsRequest);
      else {
        try { people = [await call("/clientes/me")]; }
        catch (error) {
          if (error.status !== 404) throw error;
          people = [];
        }
      }
      if (!alive(epoch) || request !== optionsRequest || !people) return;
      clients = people;
      options(ui.client, clients.filter(c => c.activo), c => `${c.nombre} · #${c.id}`, "Selecciona cliente");
      if (!admin() && clients[0]?.activo) ui.client.value = String(clients[0].id);
      options(ui["filter-client"], clients, c => `${c.nombre} · #${c.id}${c.activo ? "" : " (inactivo)"}`, "Todos los clientes");
      const products = await allPages("/productos/", {solo_activos:"true"}, epoch, () => request === optionsRequest);
      if (!products || !alive(epoch) || request !== optionsRequest) return;
      models = products;
      options(ui.model, models, m => `${m.nombre} · ${currency.format(Number(m.precio))}`, "Selecciona modelo");
      message(ui["form-status"], !clients.some(c => c.activo)
        ? admin() ? "No hay clientes activos. Crea o reactiva una ficha en Clientes y actualiza las opciones."
          : "Necesitas una ficha de cliente activa vinculada a tu cuenta. Solicita al administrador que revise tu ficha."
        : "Elige variantes y cantidades. El precio definitivo se obtiene al confirmar en el servidor.");
      await loadVariants(true);
    } catch (error) { if (request === optionsRequest) failure(error, ui["form-status"], epoch); }
    finally { if (alive(epoch) && request === optionsRequest) { loadingOptions = false; controls(); } }
  }
  async function loadVariants(preserveSelection = false) {
    const previousVariant = preserveSelection ? ui.variant.value : "";
    const epoch = generation, request = ++variantsRequest;
    loadingVariants = false;
    if (!preserveSelection || !ui.model.value) {
      variants = []; options(ui.variant, [], () => "", "Selecciona variante");
    }
    if (!alive(epoch) || !ui.model.value) { controls(); return; }
    loadingVariants = true; controls();
    try {
      const result = await allPages("/variantes/", {producto_id:ui.model.value, activo:"true", disponible:"true"}, epoch, () => request === variantsRequest);
      if (!result || !alive(epoch) || request !== variantsRequest) return;
      variants = result;
      options(ui.variant, variants, v => `${v.sku} · talla ${v.talla} · ${v.color} · ${v.stock} unidades`, "Selecciona variante", previousVariant);
      if (!variants.length) message(ui["form-status"], "Este modelo no tiene variantes disponibles. Elige otro o revisa el catálogo.");
    } catch (error) { if (request === variantsRequest) failure(error, ui["form-status"], epoch); }
    finally { if (alive(epoch) && request === variantsRequest) { loadingVariants = false; controls(); } }
  }
  function renderCart() {
    ui.lines.replaceChildren();
    for (const line of cart) {
      const row = node("li"); row.append(node("span", `${line.sku} · ${line.cantidad} unidades `));
      row.append(button("Quitar", `Quitar ${line.sku} del pedido`, () => {
        if (writing) return; cart = cart.filter(item => item.variante_id !== line.variante_id); renderCart();
      })); ui.lines.append(row);
    }
    controls();
  }
  function addLine(event) {
    event.preventDefault();
    if (writing || loadingOptions || loadingVariants) return;
    const variant = variants.find(v => v.id === Number(ui.variant.value));
    const quantity = Number(ui.quantity.value), text = ui.quantity.value.trim();
    const existing = variant && cart.find(item => item.variante_id === variant.id);
    if (!variant || !/^\d+$/.test(text) || !Number.isInteger(quantity) || quantity <= 0 || quantity + (existing?.cantidad || 0) > 2147483647) {
      message(ui["form-status"], "Elige una variante y una cantidad entera positiva dentro del límite permitido.", "error"); return;
    }
    if (existing) existing.cantidad += quantity;
    else cart.push({variante_id:variant.id, cantidad:quantity, sku:variant.sku});
    renderCart(); message(ui["form-status"], "Línea añadida. Puedes añadir otra variante o revisar el pedido.", "success");
  }
  function query() {
    const result = new URLSearchParams();
    const client = admin() ? ui["filter-client"].value : "";
    if (client) result.set("cliente_id", client);
    if (ui["filter-state"].value) result.set("estado", ui["filter-state"].value);
    const dates = [];
    for (const [name, key] of [["filter-from", "fecha_desde"], ["filter-to", "fecha_hasta"]]) {
      const text = ui[name].value;
      const date = text ? new Date(text) : null;
      if (date && Number.isNaN(date.getTime())) throw new Error("Revisa las fechas del filtro.");
      dates.push(date);
      if (date) result.set(key, date.toISOString());
    }
    if (dates[0] && dates[1] && dates[0] > dates[1]) throw new Error("La fecha inicial no puede ser posterior a la final.");
    return result;
  }
  async function exportCsv() {
    const epoch = generation;
    if (!alive(epoch) || writing || exporting) return;
    const request = ++exportRequest;
    exporting = true; controls(); message(ui["export-status"], "Preparando todos los pedidos de los filtros seleccionados…");
    let url = null;
    try {
      // Los mismos filtros que el listado, sin skip ni limit.
      const params = query();
      const file = await call(`/pedidos/exportar?${params}`, { responseType: "blob" });
      if (!alive(epoch) || request !== exportRequest) return;
      if (!(file instanceof Blob) || !file.size) throw new Error("El CSV recibido está vacío o no es válido.");
      url = URL.createObjectURL(file);
      const link = document.createElement("a");
      link.href = url; link.download = "pedidos.csv";
      document.body.append(link);
      try { link.click(); } finally { link.remove(); }
      // Mantener la URL hasta que el navegador haya iniciado la descarga.
      const savedUrl = url;
      const timer = window.setTimeout(() => { URL.revokeObjectURL(savedUrl); downloads.delete(savedUrl); }, 60000);
      downloads.set(savedUrl, timer);
      url = null;
      message(ui["export-status"], "Descarga de pedidos.csv iniciada con los filtros seleccionados. Revisa las descargas de tu navegador.", "success");
    } catch (error) {
      if (alive(epoch) && request === exportRequest) failure(error, ui["export-status"], epoch);
    } finally {
      if (url) URL.revokeObjectURL(url);
      if (alive(epoch) && request === exportRequest) { exporting = false; controls(); }
    }
  }
  async function loadList(nextPage = page) {
    const epoch = generation, request = ++listRequest;
    if (!alive(epoch)) return;
    loadingList = true; message(ui.status, "Cargando pedidos…"); controls();
    try {
      const params = query(); params.set("skip", String(nextPage * 20)); params.set("limit", "20");
      const result = await call(`/pedidos/?${params}`);
      if (!alive(epoch) || request !== listRequest) return;
      if (!Array.isArray(result?.items) || !Number.isInteger(result.total) || result.total < 0) throw new Error("La página de pedidos no es válida.");
      if (!result.items.length && nextPage > 0) { await loadList(0); return; }
      page = nextPage; total = result.total; ui.body.replaceChildren();
      for (const order of result.items) {
        const row = node("tr");
        for (const text of [`#${order.id}`, order.cliente.nombre, new Date(order.fecha_creacion).toLocaleString("es-ES"), order.estado, currency.format(Number(order.total))]) row.append(node("td", text));
        const actions = node("td"); actions.append(button("Ver detalle", `Ver detalle del pedido ${order.id}`, () => { if (!writing) void loadDetail(order.id); }));
        row.append(actions); ui.body.append(row);
      }
      ui.table.hidden = !result.items.length;
      ui.page.textContent = `Página ${page + 1} · ${total} pedidos`;
      message(ui.status, total ? `Mostrando pedidos ${page * 20 + 1}–${page * 20 + result.items.length} de ${total}.` : "No hay pedidos para estos filtros.");
    } catch (error) {
      if (alive(epoch) && request === listRequest) { ui.body.replaceChildren(); ui.table.hidden = true; total = 0; failure(error, ui.status, epoch); }
    } finally { if (alive(epoch) && request === listRequest) { loadingList = false; controls(); } }
  }
  function renderDetail(order) {
    shownDetail = order.id; ui.detail.hidden = false;
    ui["detail-title"].textContent = `Pedido #${order.id}`;
    ui["detail-content"].replaceChildren(node("p", `${order.cliente.nombre} · ${order.estado}`));
    const lines = node("ul");
    for (const line of order.detalles) lines.append(node("li", `${line.variante.producto} · ${line.variante.sku} · ${line.cantidad} × ${currency.format(Number(line.precio_unitario))} = ${currency.format(Number(line.subtotal))}`));
    ui["detail-content"].append(lines, node("p", `Total histórico: ${currency.format(Number(order.total))}`, "catalog-price"));
    if (order.estado === "pendiente") {
      const actions = node("div", "", "catalog-actions");
      for (const [state, label] of [["completado", "Completar"], ["cancelado", "Cancelar"]]) {
        actions.append(button(`${label} pedido`, `${label} pedido ${order.id}`, () => openState(order, state)));
      }
      ui["detail-content"].append(actions);
    }
    controls();
  }
  async function loadDetail(id, focus = true) {
    const epoch = generation, request = ++detailRequest;
    ui.detail.hidden = false; ui["detail-content"].replaceChildren(node("p", "Cargando detalle…"));
    try {
      const order = await call(`/pedidos/${id}`);
      if (!alive(epoch) || request !== detailRequest) return;
      if (order?.id !== id || !Array.isArray(order.detalles)) throw new Error("El detalle recibido no es válido.");
      renderDetail(order); if (focus) ui["detail-title"].focus();
    } catch (error) {
      if (!alive(epoch) || request !== detailRequest) return;
      shownDetail = null; ui["detail-content"].replaceChildren(); failure(error, ui["detail-content"], epoch);
    }
  }
  function showConfirmation(title, description) {
    ui["confirm-title"].textContent = title;
    message(ui["confirm-description"], description); message(ui["confirm-status"], "");
    ui.dialog.showModal(); ui.cancel.focus();
  }
  function reviewOrder() {
    if (writing || loadingOptions || !cart.length) return;
    const client = clients.find(c => c.activo && c.id === Number(ui.client.value));
    if (!client) { message(ui["form-status"], "Elige un cliente activo.", "error"); return; }
    pending = {kind:"create", data:{cliente_id:client.id, detalles:cart.map(({variante_id, cantidad}) => ({variante_id, cantidad}))}};
    showConfirmation("Confirmar nuevo pedido", `${client.nombre}: ${cart.map(l => `${l.sku} × ${l.cantidad}`).join("; ")}. Se tomarán los precios actuales del servidor y se descontará stock. Revisa antes de confirmar.`);
  }
  function openState(order, state) {
    if (writing || order.estado !== "pendiente") return;
    pending = {kind:"state", id:order.id, state};
    showConfirmation(state === "cancelado" ? "Cancelar pedido" : "Completar pedido",
      `Pedido #${order.id}. ${state === "cancelado" ? "Se devolverán todas sus unidades al stock. El pedido quedará cancelado." : "Se marcará como completado, conservando el stock ya descontado."} No podrá reabrirse.`);
  }
  async function confirm(event) {
    event.preventDefault();
    if (writing || !pending || !getSession().token) return;
    const epoch = generation, operation = pending;
    writing = true; controls(); ui["confirm-form"].setAttribute("aria-busy", "true"); message(ui["confirm-status"], "Guardando pedido…");
    try {
      const result = await call(operation.kind === "create" ? "/pedidos/" : `/pedidos/${operation.id}/estado`, {
        method:operation.kind === "create" ? "POST" : "PATCH", headers:{"Content-Type":"application/json"},
        body:JSON.stringify(operation.kind === "create" ? operation.data : {estado:operation.state}),
      });
      if (!alive(epoch)) return;
      if (!Number.isInteger(result?.id) || !Array.isArray(result.detalles) ||
          (operation.kind === "state" && (result.id !== operation.id || result.estado !== operation.state))) throw new Error("Pedido no confirmado.");
      ui.dialog.close(); pending = null;
      if (operation.kind === "create") { cart = []; renderCart(); }
      message(ui["action-status"], `Pedido #${result.id} ${operation.kind === "create" ? "creado" : result.estado} correctamente.`, "success");
      detailRequest++; renderDetail(result); ui["detail-title"].focus();
      await loadList(operation.kind === "create" ? 0 : page);
      if (alive(epoch)) onStockChanged();
    } catch (error) {
      if (!alive(epoch)) return;
      if (error.status === 401) onUnauthorized();
      else if (!error.status || error.status >= 500) {
        ui.dialog.close(); pending = null;
        if (operation.kind === "create") { cart = []; renderCart(); }
        message(ui["action-status"], "No se pudo confirmar el resultado. Revisa el listado y el stock antes de repetir: crear otra vez podría duplicar el pedido.", "error");
        await loadList(0);
        if (operation.kind === "state" && alive(epoch)) await loadDetail(operation.id);
        if (alive(epoch)) onStockChanged();
      } else {
        message(ui["confirm-status"], error.status === 409
          ? "No se pudo aplicar: revisa stock, registros activos y estado actual del pedido. Cancela este diálogo y actualiza los datos antes de reintentarlo."
          : error.status === 404 ? "El cliente, la variante o el pedido ya no están disponibles. Actualiza los datos."
          : error.message, "error");
      }
    } finally {
      if (alive(epoch)) { writing = false; ui["confirm-form"].removeAttribute("aria-busy"); controls(); }
    }
  }
  ui.export.addEventListener("click", () => { void exportCsv(); });
  ui.add.addEventListener("click", addLine);
  ui.review.addEventListener("click", reviewOrder);
  ui.model.addEventListener("change", () => { if (!writing) void loadVariants(); });
  ui["refresh-options"].addEventListener("click", () => { if (!writing) void loadOptions(); });
  ui.refresh.addEventListener("click", () => { if (!writing) void loadList(); });
  ui.filters.addEventListener("submit", event => {
    event.preventDefault(); if (!writing) { shownDetail = null; detailRequest++; ui.detail.hidden = true; void loadList(0); }
  });
  ui.previous.addEventListener("click", () => { if (!writing && !loadingList && page > 0) void loadList(page - 1); });
  ui.next.addEventListener("click", () => { if (!writing && !loadingList && (page + 1) * 20 < total) void loadList(page + 1); });
  ui["confirm-form"].addEventListener("submit", confirm);
  ui.cancel.addEventListener("click", () => { if (!writing) ui.dialog.close(); });
  ui.dialog.addEventListener("cancel", event => { if (writing) event.preventDefault(); });
  ui.dialog.addEventListener("close", () => { if (!writing) pending = null; });
  async function open() {
    reset(); if (!getSession().token) return;
    ui.section.hidden = false; ui["filter-client-field"].hidden = !admin();
    await Promise.all([loadOptions(), loadList(0)]);
  }
  reset();
  function canRefresh() {
    const focused = document.activeElement;
    return !writing && !exporting && !loadingList && !loadingOptions && !loadingVariants && !ui.dialog.open
      && !ui.editor.contains(focused) && !ui.filters.contains(focused)
      && !ui.body.contains(focused) && !ui["detail-content"].contains(focused);
  }
  async function reconcile(work) {
    const epoch = generation;
    const tasks = [];
    if (work.full) tasks.push(loadOptions());
    else if (work.stock) tasks.push(loadVariants(true));
    if (work.full || work.orders) {
      tasks.push(loadList(page));
      if (shownDetail !== null) tasks.push(loadDetail(shownDetail, false));
    }
    await Promise.all(tasks);
    return alive(epoch);
  }
  return {open, reset, canRefresh, reconcile};
}

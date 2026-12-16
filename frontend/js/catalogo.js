"use strict";

// La sesión pertenece a app.js; este controlador recibe solo sus callbacks.
function createCatalogController({ getSession, onUnauthorized }) {
  const el = (name) => document.getElementById(`catalog-${name}`);
  const ui = Object.fromEntries([
    "section", "refresh", "status", "models", "model-filter", "model-filter-field",
    "model-previous", "model-next", "model-page", "model-editor", "model-form",
    "model-fields", "model-title", "model-note", "model-name", "model-price",
    "model-brand", "model-description", "model-save", "model-cancel", "model-status",
    "variants", "variants-title", "variants-price", "filters", "filter-fields",
    "filter-size", "filter-color", "filter-active", "filter-active-field", "filter-available",
    "variants-status", "variants-table", "variants-body", "variant-actions-heading",
    "variant-previous", "variant-next", "variant-page", "variant-editor", "variant-form",
    "variant-fields", "variant-size", "variant-color", "variant-stock", "variant-save",
    "variant-status", "state-dialog", "state-form", "state-title", "state-description",
    "state-status", "state-confirm", "state-cancel", "action-status",
    "stock-dialog", "stock-form", "stock-title", "stock-description", "stock-quantity",
    "stock-help", "stock-preview", "stock-status", "stock-confirm", "stock-cancel",
  ].map((name) => [name, el(name)]));
  const names = ["Zapatilla Sol", "Zapato Terra", "Bota Luna"];
  const sizes = ["36", "37", "38", "39", "40"];
  const colors = ["negro", "blanco", "rojo"];
  const money = new Intl.NumberFormat("es-ES", { style: "currency", currency: "EUR" });
  let generation = 0;
  let modelsRequest = 0;
  let variantsRequest = 0;
  let models = [];
  let modelPage = 0;
  let variantPage = 0;
  let variantHasNext = false;
  let selected = null;
  let editingModel = null;
  let modelBaseline = "";
  let writing = false;
  let loadingModels = false;
  let loadingVariants = false;
  let pendingState = null;
  let pendingStock = null;
  let modelButtons = [];
  let variantButtons = [];
  const admin = () => getSession().account?.rol === "admin";
  const alive = (epoch) => epoch === generation && Boolean(getSession().token);
  const key = (name) => name.trim().toLowerCase();
  const supported = (model) => names.some((name) => key(name) === key(model.nombre));
  const message = (node, text, state = "info") => {
    node.textContent = text;
    node.dataset.state = state;
  };
  const node = (tag, text, className = "") => {
    const result = document.createElement(tag);
    result.textContent = text;
    result.className = className;
    return result;
  };
  const call = (path, options = {}) => requestApi(path, {
    ...options, token: getSession().token,
  });
  function fail(error, target, epoch) {
    if (!alive(epoch)) return;
    if (error.status === 401) onUnauthorized();
    else message(target, error.message, "error");
  }
  function filteredModels() {
    const state = admin() ? ui["model-filter"].value : "true";
    return models.filter((model) => !state || model.activo === (state === "true"));
  }
  function availableNames() {
    return names.filter((name) => !models.some((model) => key(model.nombre) === key(name)));
  }
  function modelFormValue() {
    return JSON.stringify([ui["model-name"].value, ui["model-price"].value,
      ui["model-brand"].value, ui["model-description"].value]);
  }
  function controls() {
    const filtered = filteredModels();
    for (const name of ["stock-quantity", "stock-confirm", "stock-cancel"]) ui[name].disabled = writing;
    ui.refresh.disabled = writing || loadingModels;
    ui["model-filter"].disabled = writing || loadingModels;
    ui["model-previous"].disabled = writing || loadingModels || modelPage === 0;
    ui["model-next"].disabled = writing || loadingModels || (modelPage + 1) * 6 >= filtered.length;
    ui["model-fields"].disabled = writing || loadingModels;
    ui["model-name"].disabled = writing || editingModel !== null;
    ui["model-save"].disabled = writing || loadingModels || (!editingModel && !availableNames().length);
    ui["filter-fields"].disabled = writing || !selected;
    ui["variant-fields"].disabled = writing || !selected || !supported(selected);
    ui["variant-previous"].disabled = writing || loadingVariants || variantPage === 0;
    ui["variant-next"].disabled = writing || loadingVariants || !variantHasNext;
    for (const button of modelButtons) button.disabled = writing || loadingModels;
    for (const button of variantButtons) button.disabled = writing || loadingVariants;
  }
  function resetModelEditor() {
    editingModel = null;
    ui["model-form"].reset();
    ui["model-price"].value = "";
    ui["model-brand"].value = "";
    ui["model-description"].value = "";
    const available = availableNames();
    for (const option of ui["model-name"].options) option.disabled = !available.includes(option.value);
    ui["model-name"].value = available[0] || names[0];
    ui["model-title"].textContent = "Registrar modelo";
    ui["model-save"].textContent = "Registrar modelo";
    ui["model-cancel"].hidden = true;
    ui["model-form"].hidden = !available.length;
    ui["model-note"].textContent = available.length
      ? "Modelos del catálogo: Sol, Terra y Luna. El precio es común a todas sus variantes."
      : "Los tres modelos ya están registrados. Puedes editar sus datos desde sus tarjetas.";
    modelBaseline = modelFormValue();
  }
  function resetVariantForm() {
    ui["variant-form"].reset();
    ui["variant-size"].value = "36";
    ui["variant-color"].value = "negro";
    ui["variant-stock"].value = "0";
  }
  function reset() {
    generation += 1;
    modelsRequest += 1;
    variantsRequest += 1;
    models = [];
    selected = null;
    modelPage = variantPage = 0;
    variantHasNext = writing = loadingModels = loadingVariants = false;
    pendingState = null;
    pendingStock = null;
    if (ui["stock-dialog"].open) ui["stock-dialog"].close();
    for (const name of ["stock-description", "stock-preview", "stock-status"]) message(ui[name], "");
    ui["stock-quantity"].value = "";
    ui["stock-form"].removeAttribute("aria-busy");
    ui["state-confirm"].disabled = false;
    ui["state-cancel"].disabled = false;
    modelButtons = [];
    variantButtons = [];
    ui.section.hidden = true;
    ui.variants.hidden = true;
    ui["variants-table"].hidden = true;
    ui.models.replaceChildren();
    ui["variants-body"].replaceChildren();
    for (const name of ["status", "model-status", "variant-status", "variants-status", "state-status", "action-status"]) {
      message(ui[name], "");
    }
    ui["state-description"].textContent = "";
    ui["state-title"].textContent = "Cambiar estado";
    if (ui["state-dialog"].open) ui["state-dialog"].close();
    ui["state-form"].removeAttribute("aria-busy");
    ui["model-form"].removeAttribute("aria-busy");
    ui["variant-form"].removeAttribute("aria-busy");
    ui["filters"].reset();
    for (const name of ["filter-size", "filter-color", "filter-active", "filter-available", "model-filter"]) ui[name].value = "";
    resetModelEditor();
    resetVariantForm();
    controls();
  }
  function button(text, label, action, list) {
    const result = node("button", text, "button button-secondary");
    result.type = "button";
    result.setAttribute("aria-label", label);
    result.addEventListener("click", action);
    list.push(result);
    return result;
  }
  function renderModels() {
    const filtered = filteredModels();
    modelPage = Math.min(modelPage, Math.max(0, Math.ceil(filtered.length / 6) - 1));
    modelButtons = [];
    const cards = document.createDocumentFragment();
    for (const model of filtered.slice(modelPage * 6, modelPage * 6 + 6)) {
      const card = document.createElement("article");
      card.className = "catalog-model-card";
      card.dataset.modelId = String(model.id);
      card.append(node("h3", model.nombre), node("p", money.format(Number(model.precio)), "catalog-price"));
      if (model.marca) card.append(node("p", model.marca));
      if (model.descripcion) card.append(node("p", model.descripcion));
      card.append(node("p", model.activo ? "Activo" : "Inactivo", "catalog-model-state"));
      const actions = document.createElement("div");
      actions.className = "catalog-actions";
      actions.append(button("Ver variantes", `Ver variantes de ${model.nombre}`, () => { void selectModel(model.id); }, modelButtons));
      if (admin()) {
        actions.append(button("Editar", `Editar modelo ${model.nombre}`, () => editModel(model), modelButtons));
        actions.append(button(model.activo ? "Desactivar" : "Reactivar",
          `${model.activo ? "Desactivar" : "Reactivar"} modelo ${model.nombre}`,
          () => openState("model", model), modelButtons));
      }
      card.append(actions);
      cards.append(card);
    }
    ui.models.replaceChildren(cards);
    ui["model-page"].textContent = `Página ${modelPage + 1}`;
    message(ui.status, filtered.length ? `Modelos encontrados: ${filtered.length}.` : "No hay modelos para este filtro.");
    controls();
  }
  async function loadModels(preserveEditor = false) {
    const epoch = generation;
    if (!alive(epoch)) return;
    const requestId = ++modelsRequest;
    loadingModels = true;
    message(ui.status, "Cargando modelos…");
    controls();
    try {
      const all = [];
      const seen = new Set();
      // Leer todas las páginas evita ofrecer un nombre que existe en otra página.
      for (let skip = 0; ; skip += 200) {
        const query = new URLSearchParams({ skip: String(skip), limit: "200", solo_activos: String(!admin()) });
        const page = await call(`/productos/?${query}`);
        if (!alive(epoch) || requestId !== modelsRequest) return;
        if (!Array.isArray(page)) throw new Error("El catálogo recibido no es válido.");
        for (const model of page) {
          if (!Number.isInteger(model.id) || seen.has(model.id)) throw new Error("No se ha podido recorrer el catálogo.");
          seen.add(model.id);
          all.push(model);
        }
        if (page.length < 200) break;
      }
      models = all;
      renderModels();
      if (editingModel === null && !preserveEditor) resetModelEditor();
      if (selected) {
        selected = models.find((model) => model.id === selected.id) || null;
        ui.variants.hidden = !selected;
        if (selected) await loadVariants(variantPage);
        else { variantsRequest += 1; ui["variants-body"].replaceChildren(); }
      }
    } catch (error) { fail(error, ui.status, epoch); }
    finally {
      if (alive(epoch) && requestId === modelsRequest) { loadingModels = false; controls(); }
    }
  }
  async function selectModel(id) {
    if (writing || loadingModels) return;
    const model = models.find((item) => item.id === id);
    if (!model) return;
    if (selected?.id !== id) {
      const dirty = ui["variant-stock"].value !== "0" || ui["variant-size"].value !== "36" || ui["variant-color"].value !== "negro";
      if (dirty && !window.confirm("¿Descartar los datos de la nueva variante para cambiar de modelo?")) return;
      ui.filters.reset();
      for (const name of ["filter-size", "filter-color", "filter-active", "filter-available"]) ui[name].value = "";
      resetVariantForm();
      message(ui["variant-status"], "");
    }
    selected = model;
    ui.variants.hidden = false;
    await loadVariants(0);
  }
  async function loadVariants(page = variantPage) {
    const epoch = generation;
    if (!alive(epoch) || !selected) return;
    const model = selected;
    const requestId = ++variantsRequest;
    loadingVariants = true;
    variantButtons = [];
    ui["variants-body"].replaceChildren();
    ui["variants-table"].hidden = true;
    ui["variants-title"].textContent = `Variantes de ${model.nombre}`;
    ui["variants-price"].textContent = `Precio común: ${money.format(Number(model.precio))}`;
    message(ui["variants-status"], "Cargando variantes…");
    controls();
    try {
      const active = admin() ? ui["filter-active"].value : "true";
      const available = ui["filter-available"].value;
      if (active === "false" && available === "true") throw new Error("Una variante inactiva no puede estar disponible. Revisa los filtros.");
      const query = new URLSearchParams({ producto_id: String(model.id), skip: String(page * 20), limit: "21" });
      for (const [name, value] of [["talla", ui["filter-size"].value], ["color", ui["filter-color"].value], ["activo", active], ["disponible", available]]) {
        if (value) query.set(name, value);
      }
      const variants = await call(`/variantes/?${query}`);
      if (!alive(epoch) || requestId !== variantsRequest) return;
      if (!Array.isArray(variants)) throw new Error("Las variantes recibidas no son válidas.");
      if (!variants.length && page > 0) { await loadVariants(0); return; }
      variantPage = page;
      variantHasNext = variants.length > 20;
      const rows = document.createDocumentFragment();
      for (const variant of variants.slice(0, 20)) {
        const row = document.createElement("tr");
        row.dataset.variantId = String(variant.id);
        for (const value of [variant.sku, variant.talla, variant.color, variant.stock,
          variant.activo ? "Activa" : "Inactiva", variant.activo && model.activo && variant.stock > 0 ? "Disponible" : "No disponible"]) {
          row.append(node("td", String(value)));
        }
        if (admin()) {
          const actions = document.createElement("td");
          actions.className = "catalog-variant-actions";
          actions.append(button(variant.activo ? "Desactivar" : "Reactivar",
            `${variant.activo ? "Desactivar" : "Reactivar"} variante ${variant.sku}`,
            () => openState("variant", variant), variantButtons));
          actions.append(button("Reponer", `Reponer stock de ${variant.sku}`,
            () => openStock("reposiciones", variant), variantButtons));
          actions.append(button("Ajustar", `Ajustar stock de ${variant.sku}`,
            () => openStock("ajustes", variant), variantButtons));
          row.append(actions);
        }
        rows.append(row);
      }
      ui["variants-body"].replaceChildren(rows);
      ui["variants-table"].hidden = !variants.length;
      ui["variant-page"].textContent = `Página ${variantPage + 1}`;
      message(ui["variants-status"], variants.length
        ? `Mostrando variantes ${page * 20 + 1}–${page * 20 + Math.min(20, variants.length)}.`
        : "No hay variantes para estos filtros.");
    } catch (error) { fail(error, ui["variants-status"], epoch); }
    finally {
      if (alive(epoch) && requestId === variantsRequest) { loadingVariants = false; controls(); }
    }
  }
  function editModel(model) {
    if (!admin() || writing) return;
    if (modelFormValue() !== modelBaseline && !window.confirm("¿Descartar los cambios sin guardar del modelo?")) return;
    editingModel = model.id;
    ui["model-form"].hidden = false;
    ui["model-name"].value = model.nombre;
    ui["model-price"].value = String(model.precio);
    ui["model-brand"].value = model.marca ?? "";
    ui["model-description"].value = model.descripcion ?? "";
    ui["model-title"].textContent = "Editar modelo";
    ui["model-save"].textContent = "Guardar modelo";
    ui["model-cancel"].hidden = false;
    ui["model-note"].textContent = "El nombre identifica el SKU y se conserva. El precio se aplica a todas sus variantes.";
    modelBaseline = modelFormValue();
    message(ui["model-status"], "");
    controls();
    ui["model-price"].focus();
  }
  async function mutate(task, target, kind) {
    if (!admin() || writing || !getSession().token) return;
    const epoch = generation;
    writing = true;
    controls();
    ui["state-confirm"].disabled = true;
    ui["state-cancel"].disabled = true;
    message(target, "Guardando…");
    try { await task(epoch); }
    catch (error) {
      if (!alive(epoch)) return;
      if (error.status === 401) onUnauthorized();
      else message(target, error.status === 409
        ? kind === "variant" ? "Ya existe esa variante o SKU. Revisa talla y color." : "La operación entra en conflicto con los datos actuales."
        : error.status === 422 ? "Revisa los campos del formulario."
        : !error.status || error.status >= 500 ? "No se ha podido confirmar la operación. Actualiza el catálogo antes de reintentar."
        : error.message, "error");
    } finally {
      if (alive(epoch)) {
        writing = false;
        ui["state-confirm"].disabled = false;
        ui["state-cancel"].disabled = false;
        controls();
      }
    }
  }
  async function saveModel(event) {
    event.preventDefault();
    if (!admin() || writing || !ui["model-form"].reportValidity()) return;
    const price = ui["model-price"].value.trim();
    if (!/^\d{1,8}(\.\d{1,2})?$/.test(price) || Number(price) <= 0) {
      message(ui["model-status"], "Introduce un precio positivo con hasta dos decimales.", "error"); return;
    }
    const id = editingModel;
    const name = ui["model-name"].value;
    if (id === null && !availableNames().includes(name)) {
      message(ui["model-status"], "Ese modelo ya está registrado o no pertenece al catálogo acordado.", "error"); return;
    }
    const data = { precio: price, marca: ui["model-brand"].value.trim() || null, descripcion: ui["model-description"].value.trim() || null };
    if (id === null) data.nombre = name;
    await mutate(async (epoch) => {
      const model = await call(id === null ? "/productos/" : `/productos/${id}`, {
        method: id === null ? "POST" : "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data),
      });
      if (!alive(epoch)) return;
      if (!model || !Number.isInteger(model.id)) throw new Error("Respuesta de modelo no válida.");
      resetModelEditor();
      message(ui["model-status"], "Modelo guardado correctamente.", "success");
      await loadModels();
    }, ui["model-status"], "model");
  }
  async function saveVariant(event) {
    event.preventDefault();
    if (!admin() || writing || !selected || !supported(selected) || !ui["variant-form"].reportValidity()) return;
    const stockText = ui["variant-stock"].value.trim();
    const stock = Number(stockText);
    const size = ui["variant-size"].value;
    const color = ui["variant-color"].value;
    if (!/^\d+$/.test(stockText) || !Number.isInteger(stock) || stock > 2147483647 || !sizes.includes(size) || !colors.includes(color)) {
      message(ui["variant-status"], "Revisa talla, color y stock entero no negativo.", "error"); return;
    }
    const id = selected.id;
    await mutate(async (epoch) => {
      const variant = await call("/variantes/", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ producto_id: id, talla: size, color, stock, activo: true }) });
      if (!alive(epoch)) return;
      if (!variant || typeof variant.sku !== "string") throw new Error("Respuesta de variante no válida.");
      resetVariantForm();
      message(ui["variant-status"], `Variante creada: ${variant.sku}.`, "success");
      await loadVariants(0);
    }, ui["variant-status"], "variant");
  }
  function stockQuantity() {
    const text = ui["stock-quantity"].value.trim();
    const quantity = Number(text);
    if (!/^-?\d+$/.test(text) || !Number.isSafeInteger(quantity) || quantity === 0 ||
        Math.abs(quantity) > 2147483647 || (pendingStock?.kind === "reposiciones" && quantity < 1)) return null;
    return quantity;
  }
  function previewStock() {
    const quantity = stockQuantity();
    const estimate = pendingStock ? pendingStock.stock + quantity : null;
    message(ui["stock-preview"], quantity === null ? "Introduce un entero distinto de cero; para reponer debe ser positivo."
      : `Resultado previsto: ${estimate} unidades. Se comprobará el stock real al guardar.`,
      quantity !== null && (estimate < 0 || estimate > 2147483647) ? "error" : "info");
  }
  function openStock(kind, record) {
    if (!admin() || writing || loadingVariants) return;
    pendingStock = { kind, id: record.id, sku: record.sku, stock: record.stock };
    ui["stock-title"].textContent = kind === "reposiciones" ? "Reponer stock" : "Ajustar stock";
    ui["stock-description"].textContent = `${record.sku}: stock mostrado, ${record.stock} unidades.`;
    ui["stock-help"].textContent = kind === "reposiciones"
      ? "Indica cuántas unidades añadir. Ejemplo: 5 suma cinco unidades."
      : "Indica la diferencia: 3 suma tres y -2 resta dos. No es el stock final.";
    ui["stock-quantity"].min = kind === "reposiciones" ? "1" : "-2147483647";
    ui["stock-quantity"].value = "";
    message(ui["stock-status"], "");
    previewStock();
    ui["stock-dialog"].showModal();
    ui["stock-quantity"].focus();
  }
  async function confirmStock(event) {
    event.preventDefault();
    if (!pendingStock || !admin() || writing || !ui["stock-form"].reportValidity()) return;
    const quantity = stockQuantity();
    if (quantity === null) { previewStock(); return; }
    const operation = { ...pendingStock };
    const epoch = generation;
    writing = true;
    controls();
    ui["stock-form"].setAttribute("aria-busy", "true");
    message(ui["stock-status"], "Guardando stock…");
    try {
      const result = await call(`/variantes/${operation.id}/stock/${operation.kind}`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ cantidad: quantity }),
      });
      if (!alive(epoch)) return;
      if (!result || result.id !== operation.id || !Number.isInteger(result.stock) || result.stock < 0) throw new Error("Stock no confirmado");
      ui["stock-dialog"].close();
      pendingStock = null;
      message(ui["action-status"], `Stock de ${operation.sku} actualizado: ${result.stock} unidades.`, "success");
      await loadVariants(variantPage);
      ui["variants-title"].focus();
    } catch (error) {
      if (!alive(epoch)) return;
      if (error.status === 401) onUnauthorized();
      else if (!error.status || error.status >= 500) {
        // Un POST puede haberse guardado aunque su respuesta se pierda. No repetirlo.
        ui["stock-dialog"].close(); pendingStock = null;
        message(ui["action-status"], "No se pudo confirmar el cambio de stock. Consulta el stock actualizado antes de decidir otra operación; repetirla podría aplicarla dos veces.", "error");
        await loadVariants(variantPage);
      } else {
        message(ui["stock-status"], error.status === 409
          ? "El stock actual no permite esa operación: faltan unidades o se supera el máximo. Revisa la cantidad o cancela y actualiza el catálogo."
          : error.status === 422 ? "Introduce una cantidad entera válida, distinta de cero."
          : error.message, "error");
      }
    } finally {
      if (alive(epoch)) {
        writing = false;
        ui["stock-form"].removeAttribute("aria-busy");
        controls();
      }
    }
  }
  function openState(kind, record) {
    if (!admin() || writing) return;
    pendingState = { kind, id: record.id, activo: !record.activo };
    const action = record.activo ? "Desactivar" : "Reactivar";
    ui["state-title"].textContent = `${action} ${kind === "model" ? "modelo" : "variante"}`;
    ui["state-description"].textContent = `¿${action} ${record.nombre || record.sku}? Se conservan las variantes, los SKU, el stock y el historial.`;
    ui["state-confirm"].textContent = action;
    message(ui["state-status"], "");
    ui["state-dialog"].showModal();
    ui["state-cancel"].focus();
  }
  async function confirmState(event) {
    event.preventDefault();
    if (!pendingState) return;
    const operation = { ...pendingState };
    await mutate(async (epoch) => {
      const result = await call(`/${operation.kind === "model" ? "productos" : "variantes"}/${operation.id}`, {
        method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ activo: operation.activo }),
      });
      if (!alive(epoch)) return;
      if (!result || result.activo !== operation.activo) throw new Error("Estado no confirmado.");
      ui["state-dialog"].close();
      pendingState = null;
      message(ui["action-status"], `${operation.kind === "model" ? "Modelo" : "Variante"} ${operation.activo ? "reactivado" : "desactivado"} correctamente.`, "success");
      if (operation.kind === "model") await loadModels();
      else await loadVariants(variantPage);
    }, ui["state-status"], operation.kind);
  }
  ui["stock-quantity"].addEventListener("input", previewStock);
  ui["stock-form"].addEventListener("submit", confirmStock);
  ui["stock-cancel"].addEventListener("click", () => { if (!writing) ui["stock-dialog"].close(); });
  ui["stock-dialog"].addEventListener("cancel", (event) => { if (writing) event.preventDefault(); });
  ui["stock-dialog"].addEventListener("close", () => {
    if (!writing) pendingStock = null;
    ui["stock-quantity"].value = "";
  });
  ui.refresh.addEventListener("click", () => { if (!writing) void loadModels(); });
  ui["model-filter"].addEventListener("change", () => { modelPage = 0; renderModels(); });
  ui["model-previous"].addEventListener("click", () => { if (!writing && !loadingModels && modelPage > 0) { modelPage -= 1; renderModels(); } });
  ui["model-next"].addEventListener("click", () => { if (!writing && !loadingModels && (modelPage + 1) * 6 < filteredModels().length) { modelPage += 1; renderModels(); } });
  ui["model-form"].addEventListener("submit", saveModel);
  ui["model-cancel"].addEventListener("click", () => {
    if (writing) return;
    if (modelFormValue() !== modelBaseline && !window.confirm("¿Descartar los cambios del modelo?")) return;
    resetModelEditor(); controls(); message(ui["model-status"], "");
  });
  ui["variant-form"].addEventListener("submit", saveVariant);
  ui.filters.addEventListener("submit", (event) => { event.preventDefault(); if (!writing) void loadVariants(0); });
  ui["variant-previous"].addEventListener("click", () => { if (!writing && !loadingVariants && variantPage > 0) void loadVariants(variantPage - 1); });
  ui["variant-next"].addEventListener("click", () => { if (!writing && !loadingVariants && variantHasNext) void loadVariants(variantPage + 1); });
  ui["state-form"].addEventListener("submit", confirmState);
  ui["state-cancel"].addEventListener("click", () => { if (!writing) ui["state-dialog"].close(); });
  ui["state-dialog"].addEventListener("cancel", (event) => { if (writing) event.preventDefault(); });
  ui["state-dialog"].addEventListener("close", () => { if (!writing) pendingState = null; });
  async function open() {
    reset();
    if (!getSession().token) return;
    ui.section.hidden = false;
    for (const name of ["model-editor", "variant-editor", "model-filter-field", "filter-active-field", "variant-actions-heading"]) ui[name].hidden = !admin();
    await loadModels();
  }
  reset();
  function canRefresh() {
    return !writing && !loadingModels && !loadingVariants && !ui["state-dialog"].open && !ui["stock-dialog"].open
      && !ui.models.contains(document.activeElement) && !ui["variants-body"].contains(document.activeElement);
  }
  return { open, reset, refresh: loadModels, canRefresh, reconcile: () => loadModels(true) };
}

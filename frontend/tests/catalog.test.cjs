"use strict";

// Isolated controller tests. These do not replace rendering tests in a browser.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { setImmediate: nextTurn } = require("node:timers/promises");

const frontend = path.resolve(__dirname, "..");
const html = fs.readFileSync(path.join(frontend, "index.html"), "utf8");
const source = ["api.js", "catalogo.js"].map((name) =>
  fs.readFileSync(path.join(frontend, "js", name), "utf8")
);

function deferred() {
  let resolve;
  const promise = new Promise((done) => { resolve = done; });
  return { promise, resolve };
}

function json(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function harness(fetcher = async () => json([])) {
  let document;
  class Element {
    constructor(tag = "div", attrs = {}) {
      this.tag = tag;
      this.attrs = attrs;
      this.children = [];
      this.listeners = new Map();
      this.dataset = {};
      this.hidden = Object.hasOwn(attrs, "hidden");
      this.value = "";
      this.disabled = Object.hasOwn(attrs, "disabled");
      this.textContent = "";
    }
    set innerHTML(_) { throw new Error("Unsafe HTML rendering in client list"); }
    setAttribute(key, value) { this.attrs[key] = value; }
    getAttribute(key) { return this.attrs[key] ?? null; }
    removeAttribute(key) { delete this.attrs[key]; }
    addEventListener(name, fn) { this.listeners.set(name, fn); }
    focus() { document.activeElement = this; }
    showModal() { this.open = true; }
    close() { this.open = false; this.listeners.get("close")?.(); }
    reportValidity() { return this.valid !== false; }
    reset() {
      if (this.attrs.id === "clients-create-form") {
        for (const id of ["client-name", "client-email", "client-phone"]) {
          elements.get(id).value = "";
        }
      }
    }
    contains(node) { return this === node || this.children.includes(node); }
    querySelector() { return this.children[0] ?? null; }
    querySelectorAll() { return this.children; }
    append(...items) {
      for (const item of items) {
        this.children.push(...(item.tag === "fragment" ? item.children : [item]));
      }
    }
    replaceChildren(...items) { this.children = []; this.append(...items); }
  }
  const elements = new Map();
  for (const match of html.matchAll(/<([a-z][\w-]*)([^>]*\bid="([^"]+)"[^>]*)>/g)) {
    const attrs = { id: match[3] };
    if (/\shidden(?:\s|$)/.test(match[2])) attrs.hidden = "";
    if (/\sdisabled(?:\s|$)/.test(match[2])) attrs.disabled = "";
    elements.set(match[3], new Element(match[1], attrs));
  }
  for (const [id, element] of elements) {
    if (element.tag === "select") {
      const escaped = id.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      const content = html.match(new RegExp(`<select[^>]*id="${escaped}"[^>]*>([\\s\\S]*?)</select>`))?.[1] || "";
      element.options = Array.from(content.matchAll(/<option[^>]*value="([^"]*)"/g), (match) => ({ value: match[1], disabled: false }));
      element.value = element.options[0]?.value || "";
    }
  }
  const header = new Element();
  elements.get("main-navigation").append(new Element("a"), new Element("a"));
  document = {
    activeElement: null,
    hidden: false,
    listeners: new Map(),
    getElementById(id) { return elements.get(id) ?? null; },
    querySelector(selector) { return selector === ".site-header" ? header : null; },
    createElement(tag) { return new Element(tag); },
    createDocumentFragment() { return new Element("fragment"); },
    addEventListener(name, fn) { this.listeners.set(name, fn); },
  };
  let timerId = 0;
  const timers = new Map();
  const calls = [];
  const context = vm.createContext({
    document, URL, URLSearchParams, Headers, AbortController, atob,
    TypeError, SyntaxError,
    window: {
      confirm() { return true; },
      location: { origin: "http://127.0.0.1:8000", protocol: "http:" },
      matchMedia() { return { matches: false, addEventListener() {} }; },
      setTimeout(fn) { timers.set(++timerId, fn); return timerId; },
      clearTimeout(id) { timers.delete(id); },
      setInterval() { return ++timerId; },
      clearInterval() {},
    },
    fetch(url, options) { calls.push({ url: String(url), options }); return fetcher(url, options); },
  });
  for (const code of source) vm.runInContext(code, context);
  vm.runInContext(`let accessToken = null; let currentAccount = null;
    const controller = createCatalogController({
      getSession: () => ({token: accessToken, account: currentAccount}),
      onUnauthorized: () => {accessToken = null; currentAccount = null; controller.reset();},
    });`, context);
  return {
    elements, context, calls, timers,
    run(code) { return vm.runInContext(code, context); },
    session(role = "admin", token = "fixture-token") {
      vm.runInContext(`accessToken=${JSON.stringify(token)};currentAccount={rol:${JSON.stringify(role)}};`, context);
    },
  };
}

const sol = { id: 1, nombre: "Zapatilla Sol", precio: "49.90", marca: null, descripcion: null, activo: true };
const terra = { id: 2, nombre: "Zapato Terra", precio: "65.00", marca: null, descripcion: null, activo: true };
const variant = { id: 1, producto_id: 1, sku: "SOL-36-NEG", talla: "36", color: "negro", stock: 5, activo: true };
const submit = () => ({ preventDefault() {} });
async function settle() { for (let i = 0; i < 10; i++) await nextTurn(); }
function findLabel(element, label) {
  if (element.getAttribute("aria-label") === label) return element;
  for (const child of element.children) {
    const result = findLabel(child, label);
    if (result) return result;
  }
  return null;
}
async function chooseSol(h) {
  findLabel(h.elements.get("catalog-models"), "Ver variantes de Zapatilla Sol").listeners.get("click")();
  await settle();
}
function server(models = [sol, terra], variants = [variant]) {
  return (url, options) => {
    const path = new URL(url).pathname;
    if (path === "/productos/") return json(models);
    if (path === "/variantes/") return json(variants);
    throw new Error(`Unexpected request ${path}`);
  };
}

test("admin loads models and shows management controls", async () => {
  const h = harness(server()); h.session(); await h.run("controller.open()");
  assert.equal(h.elements.get("catalog-models").children.length, 2);
  assert.equal(h.elements.get("catalog-model-editor").hidden, false);
  assert.equal(h.elements.get("catalog-model-name").value, "Bota Luna");
  assert.equal(h.elements.get("catalog-model-name").options.length, 3);
  assert.ok(findLabel(h.elements.get("catalog-models"), "Editar modelo Zapatilla Sol"));
});

test("regular user requests active models and cannot see admin forms", async () => {
  const h = harness(server()); h.session("usuario"); await h.run("controller.open()");
  assert.equal(new URL(h.calls[0].url).searchParams.get("solo_activos"), "true");
  assert.equal(h.elements.get("catalog-model-editor").hidden, true);
  assert.equal(findLabel(h.elements.get("catalog-models"), "Editar modelo Zapatilla Sol"), null);
  await chooseSol(h);
  assert.equal(h.elements.get("catalog-variant-editor").hidden, true);
  assert.equal(new URL(h.calls[1].url).searchParams.get("activo"), "true");
});

test("selecting model displays its common price and variants", async () => {
  const h = harness(server()); h.session(); await h.run("controller.open()"); await chooseSol(h);
  assert.match(h.elements.get("catalog-variants-price").textContent, /49,90/);
  const row = h.elements.get("catalog-variants-body").children[0];
  assert.equal(row.children[0].textContent, "SOL-36-NEG");
  assert.equal(row.children[5].textContent, "Disponible");
  assert.equal(new URL(h.calls[1].url).searchParams.get("producto_id"), "1");
});

test("inactive parent makes even an active stocked variant unavailable", async () => {
  const h = harness(server([{ ...sol, activo: false }], [variant]));
  h.session(); await h.run("controller.open()"); await chooseSol(h);
  assert.equal(h.elements.get("catalog-variants-body").children[0].children[5].textContent, "No disponible");
});

test("variant filters go to API before pagination", async () => {
  const h = harness(server()); h.session(); await h.run("controller.open()"); await chooseSol(h);
  h.elements.get("catalog-filter-size").value = "38";
  h.elements.get("catalog-filter-color").value = "rojo";
  h.elements.get("catalog-filter-available").value = "true";
  h.elements.get("catalog-filters").listeners.get("submit")(submit()); await settle();
  const query = new URL(h.calls.at(-1).url).searchParams;
  assert.equal(query.get("talla"), "38"); assert.equal(query.get("color"), "rojo");
  assert.equal(query.get("disponible"), "true"); assert.equal(query.get("skip"), "0");
});

test("contradictory inactive/available filters fail without another request", async () => {
  const h = harness(server()); h.session(); await h.run("controller.open()"); await chooseSol(h);
  const before = h.calls.length;
  h.elements.get("catalog-filter-active").value = "false";
  h.elements.get("catalog-filter-available").value = "true";
  h.elements.get("catalog-filters").listeners.get("submit")(submit()); await settle();
  assert.equal(h.calls.length, before);
  assert.match(h.elements.get("catalog-variants-status").textContent, /inactiva/);
});

test("variant pagination probes 21 rows but displays twenty", async () => {
  const h = harness(server([sol], Array.from({ length: 21 }, (_, i) => ({ ...variant, id: i + 1 }))));
  h.session(); await h.run("controller.open()"); await chooseSol(h);
  assert.equal(h.elements.get("catalog-variants-body").children.length, 20);
  assert.equal(h.elements.get("catalog-variant-next").disabled, false);
  h.elements.get("catalog-variant-next").listeners.get("click")(); await settle();
  assert.equal(new URL(h.calls.at(-1).url).searchParams.get("skip"), "20");
});

test("model editing sends decimal string and preserves name and state", async () => {
  const h = harness((url, options) => options.method === "PATCH" ? json(sol) : server()(url, options));
  h.session(); await h.run("controller.open()");
  findLabel(h.elements.get("catalog-models"), "Editar modelo Zapatilla Sol").listeners.get("click")();
  h.elements.get("catalog-model-price").value = "59.95";
  h.elements.get("catalog-model-brand").value = " Vico ";
  await h.elements.get("catalog-model-form").listeners.get("submit")(submit());
  const call = h.calls.find((entry) => entry.options.method === "PATCH");
  assert.equal(call.url, "http://127.0.0.1:8000/productos/1");
  assert.deepEqual(JSON.parse(call.options.body), { precio: "59.95", marca: "Vico", descripcion: null });
  assert.equal(h.elements.get("catalog-model-status").dataset.state, "success");
});

test("only missing agreed models can be created", async () => {
  const h = harness((url, options) => options.method === "POST"
    ? json({ ...sol, id: 3, nombre: "Bota Luna" }, 201) : server()(url, options));
  h.session(); await h.run("controller.open()");
  h.elements.get("catalog-model-price").value = "80.00";
  await h.elements.get("catalog-model-form").listeners.get("submit")(submit());
  const call = h.calls.find((entry) => entry.options.method === "POST");
  assert.equal(JSON.parse(call.options.body).nombre, "Bota Luna");
});

test("price zero or an unsupported model cannot be posted", async () => {
  const h = harness(server()); h.session(); await h.run("controller.open()");
  const before = h.calls.length;
  h.elements.get("catalog-model-price").value = "0";
  await h.elements.get("catalog-model-form").listeners.get("submit")(submit());
  h.elements.get("catalog-model-price").value = "20.00";
  h.elements.get("catalog-model-name").value = "Modelo ajeno";
  await h.elements.get("catalog-model-form").listeners.get("submit")(submit());
  assert.equal(h.calls.length, before);
});

test("variant creation never sends SKU or a variant price", async () => {
  const h = harness((url, options) => options.method === "POST" ? json({ ...variant, sku: "SOL-38-ROJ" }, 201) : server()(url, options));
  h.session(); await h.run("controller.open()"); await chooseSol(h);
  h.elements.get("catalog-variant-size").value = "38";
  h.elements.get("catalog-variant-color").value = "rojo";
  h.elements.get("catalog-variant-stock").value = "3";
  await h.elements.get("catalog-variant-form").listeners.get("submit")(submit());
  const call = h.calls.find((entry) => entry.options.method === "POST");
  assert.deepEqual(JSON.parse(call.options.body), { producto_id: 1, talla: "38", color: "rojo", stock: 3, activo: true });
  assert.match(h.elements.get("catalog-variant-status").textContent, /SOL-38-ROJ/);
});

test("duplicate variant retains entered data", async () => {
  const h = harness((url, options) => options.method === "POST" ? json({}, 409) : server()(url, options));
  h.session(); await h.run("controller.open()"); await chooseSol(h);
  h.elements.get("catalog-variant-stock").value = "7";
  await h.elements.get("catalog-variant-form").listeners.get("submit")(submit());
  assert.match(h.elements.get("catalog-variant-status").textContent, /Ya existe/);
  assert.equal(h.elements.get("catalog-variant-stock").value, "7");
});

test("invalid stock/talla is rejected before API submission", async () => {
  const h = harness(server()); h.session(); await h.run("controller.open()"); await chooseSol(h);
  const before = h.calls.length;
  h.elements.get("catalog-variant-stock").value = "2.5";
  await h.elements.get("catalog-variant-form").listeners.get("submit")(submit());
  h.elements.get("catalog-variant-stock").value = "1";
  h.elements.get("catalog-variant-size").value = "41";
  await h.elements.get("catalog-variant-form").listeners.get("submit")(submit());
  assert.equal(h.calls.length, before);
});

test("model and variant state changes send only activo", async () => {
  for (const [label, expectedPath] of [["Desactivar modelo Zapatilla Sol", "/productos/1"], ["Desactivar variante SOL-36-NEG", "/variantes/1"]]) {
    const h = harness((url, options) => options.method === "PATCH" ? json({ activo: false }) : server()(url, options));
    h.session(); await h.run("controller.open()"); await chooseSol(h);
    const root = h.elements.get(label.includes("variante") ? "catalog-variants-body" : "catalog-models");
    findLabel(root, label).listeners.get("click")();
    assert.equal(h.elements.get("catalog-state-dialog").open, true);
    await h.elements.get("catalog-state-form").listeners.get("submit")(submit());
    const call = h.calls.find((entry) => entry.options.method === "PATCH");
    assert.equal(new URL(call.url).pathname, expectedPath);
    assert.deepEqual(JSON.parse(call.options.body), { activo: false });
    assert.equal(h.elements.get("catalog-state-dialog").open, false);
  }
});

test("cancel confirmation sends no state change", async () => {
  const h = harness(server()); h.session(); await h.run("controller.open()");
  findLabel(h.elements.get("catalog-models"), "Desactivar modelo Zapatilla Sol").listeners.get("click")();
  h.elements.get("catalog-state-cancel").listeners.get("click")();
  assert.equal(h.calls.filter((entry) => entry.options.method === "PATCH").length, 0);
});

test("a delayed catalog cannot reappear after logout", async () => {
  const response = deferred(); const h = harness(() => response.promise); h.session();
  const pending = h.run("controller.open()");
  h.run("accessToken = null; currentAccount = null; controller.reset()");
  response.resolve(json([sol])); await pending;
  assert.equal(h.elements.get("catalog-section").hidden, true);
  assert.equal(h.elements.get("catalog-models").children.length, 0);
});

test("expired session while loading removes the catalog", async () => {
  const h = harness(() => json({}, 401)); h.session(); await h.run("controller.open()");
  assert.equal(h.run("accessToken"), null);
  assert.equal(h.elements.get("catalog-section").hidden, true);
});


test("double submission sends a single variant POST", async () => {
  const response = deferred();
  const h = harness((url, options) => options.method === "POST" ? response.promise : server()(url, options));
  h.session(); await h.run("controller.open()"); await chooseSol(h);
  h.elements.get("catalog-variant-stock").value = "2";
  const pending = h.elements.get("catalog-variant-form").listeners.get("submit")(submit());
  await h.elements.get("catalog-variant-form").listeners.get("submit")(submit());
  assert.equal(h.calls.filter((call) => call.options.method === "POST").length, 1);
  assert.equal(h.elements.get("catalog-variant-fields").disabled, true);
  response.resolve(json(variant, 201)); await pending;
  assert.equal(h.elements.get("catalog-variant-fields").disabled, false);
});

test("late mutation response does not update a new user session", async () => {
  const response = deferred();
  const h = harness((url, options) => options.method === "POST" ? response.promise : server()(url, options));
  h.session(); await h.run("controller.open()"); await chooseSol(h);
  const pending = h.elements.get("catalog-variant-form").listeners.get("submit")(submit());
  h.run("controller.reset()"); h.session("usuario", "new-token");
  await h.run("controller.open()");
  const before = h.calls.length;
  response.resolve(json(variant, 201)); await pending;
  assert.equal(h.calls.length, before);
  assert.equal(h.elements.get("catalog-variant-status").textContent, "");
  assert.equal(h.elements.get("catalog-variant-editor").hidden, true);
});

test("older variant response cannot overwrite a later filter result", async () => {
  const response = deferred(); let variantsCalls = 0;
  const h = harness((url) => new URL(url).pathname === "/productos/" ? json([sol])
    : ++variantsCalls === 1 ? response.promise : json([{ ...variant, sku: "SOL-38-ROJ" }]));
  h.session(); await h.run("controller.open()"); await chooseSol(h);
  h.elements.get("catalog-filter-color").value = "rojo";
  h.elements.get("catalog-filters").listeners.get("submit")(submit()); await settle();
  response.resolve(json([variant])); await settle();
  assert.equal(h.elements.get("catalog-variants-body").children[0].children[0].textContent, "SOL-38-ROJ");
});

const stockButton = (h, action = 'Reponer') => findLabel(h.elements.get('catalog-variants-body'), `${action} stock de SOL-36-NEG`);
async function stockHarness(write = async () => json({...variant, stock: 8}), role = 'admin') {
  const h = harness((url, options) => options.method === 'POST' ? write(url, options) : server()(url, options));
  h.session(role); await h.run('controller.open()'); await chooseSol(h); return h;
}
function sendStock(h, quantity) {
  h.elements.get('catalog-stock-quantity').value = quantity;
  return h.elements.get('catalog-stock-form').listeners.get('submit')(submit());
}
test('stock actions restricted to administrator including inactive variants', async () => {
  const user = await stockHarness(undefined, 'usuario'); assert.equal(stockButton(user), null);
  const h = harness(server([sol], [{...variant, activo:false}])); h.session(); await h.run('controller.open()'); await chooseSol(h);
  assert.ok(stockButton(h)); assert.ok(stockButton(h, 'Ajustar'));
});
test('replenishment sends positive delta and displays server stock', async () => {
  const h = await stockHarness(); stockButton(h).listeners.get('click')();
  await sendStock(h, '3');
  const post = h.calls.find(c => c.options.method === 'POST');
  assert.equal(new URL(post.url).pathname, '/variantes/1/stock/reposiciones');
  assert.deepEqual(JSON.parse(post.options.body), {cantidad:3});
  assert.match(h.elements.get('catalog-action-status').textContent, /8 unidades/);
  assert.equal(h.elements.get('catalog-stock-dialog').open, false);
});
test('adjustment sends signed delta, not absolute stock', async () => {
  const h = await stockHarness(async () => json({...variant, stock:3})); stockButton(h, 'Ajustar').listeners.get('click')();
  await sendStock(h, '-2');
  const post = h.calls.find(c => c.options.method === 'POST');
  assert.equal(new URL(post.url).pathname, '/variantes/1/stock/ajustes');
  assert.deepEqual(JSON.parse(post.options.body), {cantidad:-2});
});
test('invalid quantities do not send writes', async () => {
  for (const action of ['Reponer', 'Ajustar']) {
    const h = await stockHarness(); stockButton(h, action).listeners.get('click')();
    for (const value of ['', '0', '1.5', '2e3', '2147483648', '-2147483648', ...(action==='Reponer'?['-1']:[])]) await sendStock(h,value);
    assert.equal(h.calls.filter(c=>c.options.method==='POST').length,0);
  }
});
test('cancel stock does not send anything', async () => {
  const h = await stockHarness(); stockButton(h).listeners.get('click')();
  h.elements.get('catalog-stock-cancel').listeners.get('click')(); await sendStock(h,'2');
  assert.equal(h.calls.filter(c=>c.options.method==='POST').length,0);
});
test('conflict preserves quantity and allows correction', async () => {
  const h = await stockHarness(async()=>json({detail:'Stock insuficiente'},409)); stockButton(h,'Ajustar').listeners.get('click')();
  await sendStock(h,'-9');
  assert.equal(h.elements.get('catalog-stock-dialog').open,true);
  assert.equal(h.elements.get('catalog-stock-quantity').value,'-9');
  assert.match(h.elements.get('catalog-stock-status').textContent,/faltan unidades/);
});
test('uncertain write closes dialog, refreshes and never retries automatically', async () => {
  const h = await stockHarness(async()=>{throw new TypeError('network');}); stockButton(h).listeners.get('click')(); await sendStock(h,'3');
  assert.equal(h.calls.filter(c=>c.options.method==='POST').length,1);
  assert.equal(h.elements.get('catalog-stock-dialog').open,false);
  assert.match(h.elements.get('catalog-action-status').textContent,/dos veces/);
  assert.equal(new URL(h.calls.at(-1).url).pathname,'/variantes/');
});
test('inflight stock disables cancel and duplicate writes; Escape prevented', async () => {
  const pending=deferred(); const h=await stockHarness(()=>pending.promise); stockButton(h).listeners.get('click')();
  const first=sendStock(h,'3'); await settle(); await sendStock(h,'3');
  assert.equal(h.elements.get('catalog-stock-cancel').disabled,true);
  let prevented=false; h.elements.get('catalog-stock-dialog').listeners.get('cancel')({preventDefault(){prevented=true;}});
  assert.equal(prevented,true); assert.equal(h.calls.filter(c=>c.options.method==='POST').length,1);
  pending.resolve(json({...variant,stock:8})); await first;
});
test('logout clears stock dialog and ignores late result', async () => {
  const pending=deferred(); const h=await stockHarness(()=>pending.promise); stockButton(h).listeners.get('click')(); const first=sendStock(h,'3');
  h.run('accessToken=null;currentAccount=null;controller.reset()'); pending.resolve(json({...variant,stock:8})); await first;
  assert.equal(h.elements.get('catalog-stock-dialog').open,false);
  assert.equal(h.elements.get('catalog-stock-quantity').value,'');
  assert.equal(h.elements.get('catalog-action-status').textContent,'');
});
test('stock unauthorized response ends session', async () => {
  const h=await stockHarness(async()=>json({detail:'expired'},401)); stockButton(h).listeners.get('click')(); await sendStock(h,'3');
  assert.equal(h.elements.get('catalog-section').hidden,true);
  assert.equal(h.elements.get('catalog-stock-dialog').open,false);
});


test('automatic catalog refresh preserves unsaved model and variant fields', async () => {
 const h=harness(server());h.session();await h.run('controller.open()');await chooseSol(h);
 h.elements.get('catalog-model-price').value='77.50';h.elements.get('catalog-model-description').value='Borrador';
 h.elements.get('catalog-variant-stock').value='12';await h.run('controller.reconcile()');
 assert.equal(h.elements.get('catalog-model-price').value,'77.50');assert.equal(h.elements.get('catalog-model-description').value,'Borrador');
 assert.equal(h.elements.get('catalog-variant-stock').value,'12');
});
test('automatic catalog refresh waits for confirmation dialog', async () => {
 const h=harness(server());h.session();await h.run('controller.open()');await chooseSol(h);
 findLabel(h.elements.get('catalog-variants-body'),'Desactivar variante SOL-36-NEG').listeners.get('click')();
 assert.equal(h.run('controller.canRefresh()'),false);
});

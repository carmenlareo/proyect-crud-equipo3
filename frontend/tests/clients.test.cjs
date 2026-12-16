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
const source = ["api.js", "app.js"].map((name) =>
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
    createRealtimeController: () => ({start() {}, stop() {}}),
    createOrdersController: () => ({ reset() {}, open() {} }),
    createCatalogController: () => ({ reset() {}, open() {}, refresh() {} }),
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
  return {
    elements, context, calls, timers,
    run(code) { return vm.runInContext(code, context); },
    session(role = "admin", token = "fixture-token") {
      vm.runInContext(`accessToken=${JSON.stringify(token)};currentAccount={rol:${JSON.stringify(role)}};`, context);
    },
  };
}

const client = { nombre: "Cliente ficticio", email: "cliente@example.com", telefono: null, activo: true };

test("request sends bearer to same origin and disables caching", async () => {
  const h = harness();
  await h.run('requestApi("/clientes/", {token:"fixture-token"})');
  assert.equal(h.calls[0].options.headers.get("Authorization"), "Bearer fixture-token");
  assert.equal(h.calls[0].options.cache, "no-store");
  await assert.rejects(h.run('requestApi("https://other.example.com/", {token:"fixture-token"})'), /esta aplicación/);
  assert.equal(h.calls.length, 1);
});

test("timeout returns a readable error", async () => {
  const h = harness((_, options) => new Promise((resolve, reject) => {
    options.signal.addEventListener("abort", () => {
      const error = new Error(); error.name = "AbortError"; reject(error);
    });
  }));
  const pending = h.run('requestApi("/clientes/")');
  for (const fn of h.timers.values()) fn();
  await assert.rejects(pending, /tarda demasiado/);
});

test("list remains hidden and does not request data for a regular user", async () => {
  const h = harness(); h.session("usuario");
  await h.run("loadClients()");
  assert.equal(h.calls.length, 0);
  assert.equal(h.elements.get("clients-section").hidden, true);
});

test("loading then rows with optional phone and inactive status", async () => {
  const response = deferred();
  const h = harness(() => response.promise); h.session();
  const pending = h.run("loadClients()");
  assert.equal(h.elements.get("clients-refresh").disabled, true);
  assert.match(h.elements.get("clients-status").textContent, /Cargando/);
  response.resolve(json([client, { ...client, activo: false, nombre: "<b>Texto literal</b>" }]));
  await pending;
  const rows = h.elements.get("clients-body").children;
  assert.equal(rows.length, 2);
  assert.equal(rows[0].children[2].textContent, "—");
  assert.equal(rows[1].children[0].textContent, "<b>Texto literal</b>");
  assert.equal(rows[1].children[3].textContent, "Inactivo");
  assert.equal(h.elements.get("clients-table-wrapper").hidden, false);
  assert.equal(h.elements.get("clients-refresh").disabled, false);
});

test("empty list is distinct from a network error", async () => {
  const h = harness(); h.session(); await h.run("loadClients()");
  assert.match(h.elements.get("clients-status").textContent, /No hay clientes/);
  assert.equal(h.elements.get("clients-table-wrapper").hidden, true);
  const offline = harness(() => { throw new TypeError("offline"); });
  offline.session(); await offline.run("loadClients()");
  assert.match(offline.elements.get("clients-status").textContent, /No se puede conectar/);
  assert.equal(offline.elements.get("clients-refresh").disabled, false);
});

test("403 shows permission error and allows retry", async () => {
  let denied = true;
  const h = harness(() => json(denied ? {} : [client], denied ? 403 : 200));
  h.session(); await h.run("loadClients()");
  assert.match(h.elements.get("clients-status").textContent, /no tiene permiso/);
  denied = false; await h.run("loadClients()");
  assert.equal(h.elements.get("clients-body").children.length, 1);
});

test("401 clears the session and private list", async () => {
  const h = harness(() => json({}, 401)); h.session();
  await h.run("loadClients()");
  assert.equal(h.run("accessToken"), null);
  assert.equal(h.elements.get("clients-section").hidden, true);
  assert.equal(h.elements.get("clients-body").children.length, 0);
  assert.match(h.elements.get("login-status").textContent, /Vuelve a entrar/);
});

test("late response cannot repaint clients after logout", async () => {
  const response = deferred(); const h = harness(() => response.promise); h.session();
  const pending = h.run("loadClients()");
  h.run('endSession("Sesión cerrada")');
  response.resolve(json([client])); await pending;
  assert.equal(h.elements.get("clients-section").hidden, true);
  assert.equal(h.elements.get("clients-body").children.length, 0);
});

test("older response cannot overwrite a more recent refresh", async () => {
  const old = deferred(); let count = 0;
  const h = harness(() => ++count === 1 ? old.promise : json([{ ...client, nombre: "Nuevo" }]));
  h.session(); const pending = h.run("loadClients()");
  await h.run("loadClients()");
  old.resolve(json([{ ...client, nombre: "Antiguo" }])); await pending;
  assert.equal(h.elements.get("clients-body").children[0].children[0].textContent, "Nuevo");
});

test("malformed list is shown as an error", async () => {
  const h = harness(() => json({ items: [client] })); h.session();
  await h.run("loadClients()");
  assert.match(h.elements.get("clients-status").textContent, /formato esperado/);
  assert.equal(h.elements.get("clients-table-wrapper").hidden, true);
});

test("extra row detects next page without displaying a twenty-first row", async () => {
  const h = harness(() => json(Array(21).fill(client))); h.session();
  await h.run("loadClients()");
  assert.equal(h.elements.get("clients-body").children.length, 20);
  assert.equal(h.elements.get("clients-next").disabled, false);
  assert.equal(h.elements.get("clients-previous").disabled, true);
  assert.equal(new URL(h.calls[0].url).searchParams.get("limit"), "21");
  assert.match(h.elements.get("clients-status").textContent, /1–20/);
});

for (const role of ["admin", "usuario"]) {
  test(`login for ${role} loads the general list only if admin`, async () => {
    const payload = Buffer.from(JSON.stringify({ exp: Math.floor(Date.now() / 1000) + 60 })).toString("base64url");
    const h = harness((url) => {
      const pathname = new URL(url, "http://127.0.0.1:8000").pathname;
      if (pathname === "/auth/login") return json({ access_token: `fixture.${payload}.signature`, token_type: "bearer" });
      if (pathname === "/auth/me") return json({ nombre: "Cuenta ficticia", rol: role });
      return json([client]);
    });
    h.elements.get("email").value = "cuenta@example.com";
    h.elements.get("password").value = "SoloFixture";
    await h.elements.get("login-form").listeners.get("submit")({ preventDefault() {} });
    for (let turn = 0; turn < 10; turn++) await nextTurn();
    assert.equal(h.calls.filter((call) => call.url.includes("/clientes/")).length, role === "admin" ? 1 : 0);
    assert.equal(h.elements.get("clients-section").hidden, role !== "admin");
  });
}


function prepareCreate(h) {
  h.session();
  h.elements.get("client-name").value = "  Cliente nuevo  ";
  h.elements.get("client-email").value = " NUEVO@EXAMPLE.COM ";
  h.elements.get("client-phone").value = "   ";
}

const submitEvent = () => ({ preventDefault() {} });

test("three pages use correct offsets and disable next on the last page", async () => {
  const data = Array.from({ length: 45 }, (_, i) => ({ ...client, nombre: `Cliente ${i + 1}` }));
  const h = harness((url) => {
    const query = new URL(url).searchParams;
    const skip = Number(query.get("skip"));
    return json(data.slice(skip, skip + Number(query.get("limit"))));
  });
  h.session(); await h.run("loadClients()");
  await h.run("loadClients(1)");
  assert.equal(h.elements.get("clients-body").children[0].children[0].textContent, "Cliente 21");
  assert.equal(h.elements.get("clients-page-label").textContent, "Página 2");
  await h.run("loadClients(2)");
  assert.equal(h.elements.get("clients-body").children.length, 5);
  assert.equal(h.elements.get("clients-next").disabled, true);
  assert.equal(h.elements.get("clients-previous").disabled, false);
  await h.run("loadClients(1)");
  assert.equal(h.elements.get("clients-page-label").textContent, "Página 2");
});

test("exactly twenty results do not advertise another page", async () => {
  const h = harness(() => json(Array(20).fill(client))); h.session();
  await h.run("loadClients()");
  assert.equal(h.elements.get("clients-next").disabled, true);
});

test("failed navigation keeps the previous page number", async () => {
  let fail = false;
  const h = harness(() => fail ? json({}, 503) : json(Array(21).fill(client)));
  h.session(); await h.run("loadClients()");
  fail = true; await h.run("loadClients(1)");
  assert.equal(h.run("clientsPage"), 0);
  assert.equal(h.elements.get("clients-page-label").textContent, "Página 1");
  assert.equal(h.elements.get("clients-refresh").disabled, false);
});

test("an emptied later page returns to the first without a phantom page", async () => {
  const h = harness((url) => json(new URL(url).searchParams.get("skip") === "0" ? [client] : []));
  h.session(); await h.run("loadClients(1)");
  assert.equal(h.calls.length, 2);
  assert.equal(h.run("clientsPage"), 0);
  assert.equal(h.elements.get("clients-body").children.length, 1);
});

test("creation normalizes input, keeps optional phone null and reloads page one", async () => {
  const h = harness((url, options) => options.method === "POST"
    ? json({ id: 8, ...JSON.parse(options.body) }, 201) : json([client]));
  prepareCreate(h);
  await h.run("createClient") (submitEvent());
  assert.equal(h.calls[0].options.method, "POST");
  assert.equal(h.calls[0].options.headers.get("Content-Type"), "application/json");
  assert.deepEqual(JSON.parse(h.calls[0].options.body), {
    nombre: "Cliente nuevo", email: "nuevo@example.com", telefono: null, activo: true,
  });
  assert.equal(h.calls[0].options.headers.get("Authorization"), "Bearer fixture-token");
  assert.equal(new URL(h.calls[1].url).searchParams.get("skip"), "0");
  assert.equal(h.elements.get("client-name").value, "");
  assert.equal(h.elements.get("clients-create-status").dataset.state, "success");
  assert.equal(h.elements.get("clients-create-fields").disabled, false);
});

test("confirmed creation remains successful if list refresh fails", async () => {
  const h = harness((url, options) => options.method === "POST" ? json({ id: 1 }, 201) : json({}, 503));
  prepareCreate(h); await h.run("createClient")(submitEvent());
  assert.equal(h.elements.get("clients-create-status").dataset.state, "success");
  assert.equal(h.elements.get("clients-status").dataset.state, "error");
  assert.equal(h.calls.filter(call => call.options.method === "POST").length, 1);
});

test("duplicate email preserves the form and marks the email field", async () => {
  const h = harness(() => json({}, 409)); prepareCreate(h);
  await h.run("createClient")(submitEvent());
  assert.match(h.elements.get("clients-create-status").textContent, /Ya existe/);
  assert.equal(h.elements.get("client-name").value, "  Cliente nuevo  ");
  assert.equal(h.elements.get("client-email").getAttribute("aria-invalid"), "true");
  assert.equal(h.elements.get("clients-create-fields").disabled, false);
});

test("native invalid form and whitespace name do not send a request", async () => {
  const h = harness(); prepareCreate(h);
  h.elements.get("clients-create-form").valid = false;
  await h.run("createClient")(submitEvent());
  assert.equal(h.calls.length, 0);
  h.elements.get("clients-create-form").valid = true;
  h.elements.get("client-name").value = "   ";
  await h.run("createClient")(submitEvent());
  assert.equal(h.calls.length, 0);
  assert.equal(h.elements.get("client-name").getAttribute("aria-invalid"), "true");
});

test("creating twice while saving sends only one POST", async () => {
  const response = deferred();
  const h = harness((url, options) => options.method === "POST" ? response.promise : json([client]));
  prepareCreate(h); const pending = h.run("createClient")(submitEvent());
  assert.equal(h.elements.get("clients-create-fields").disabled, true);
  await h.run("createClient")(submitEvent());
  assert.equal(h.calls.length, 1);
  response.resolve(json({ id: 3 }, 201)); await pending;
});

test("a late creation result cannot refresh a different session", async () => {
  const response = deferred(); const h = harness(() => response.promise); prepareCreate(h);
  const pending = h.run("createClient")(submitEvent());
  h.run('endSession("Salir")'); h.session("usuario", "other-session");
  response.resolve(json({ id: 4 }, 201)); await pending;
  assert.equal(h.calls.length, 1);
  assert.equal(h.elements.get("clients-section").hidden, true);
  assert.equal(h.elements.get("clients-create-status").textContent, "");
  assert.equal(h.run("accessToken"), "other-session");
});

test("uncertain POST failure retains fields and never retries automatically", async () => {
  const h = harness(() => { throw new TypeError("offline"); }); prepareCreate(h);
  await h.run("createClient")(submitEvent());
  assert.match(h.elements.get("clients-create-status").textContent, /antes de volver a enviarla/);
  assert.equal(h.elements.get("client-name").value, "  Cliente nuevo  ");
  assert.equal(h.calls.length, 1);
});

test("expired session during creation clears the form and list", async () => {
  const h = harness(() => json({}, 401)); prepareCreate(h);
  await h.run("createClient")(submitEvent());
  assert.equal(h.run("accessToken"), null);
  assert.equal(h.elements.get("clients-section").hidden, true);
  assert.equal(h.elements.get("client-name").value, "");
});

test("regular user cannot submit the administrator form", async () => {
  const h = harness(); prepareCreate(h); h.session("usuario");
  await h.run("createClient")(submitEvent());
  assert.equal(h.calls.length, 0);
});


const editable = { id: 7, ...client, usuario_id: 3 };

test("row actions have distinct labels for editing and activation", async () => {
  const h = harness(() => json([editable])); h.session(); await h.run("loadClients()");
  const actions = h.elements.get("clients-body").children[0].children[4].children[0].children;
  assert.equal(actions[0].textContent, "Editar");
  assert.equal(actions[1].textContent, "Desactivar");
  assert.match(actions[0].getAttribute("aria-label"), /Cliente ficticio/);
});

test("edit populates the form and cancellation restores creation mode", () => {
  const h = harness(); h.session();
  h.run(`startClientEdit(${JSON.stringify(editable)})`);
  assert.equal(h.elements.get("client-name").value, editable.nombre);
  assert.equal(h.elements.get("client-phone").value, "");
  assert.equal(h.elements.get("clients-create-title").textContent, "Editar cliente");
  assert.equal(h.elements.get("clients-create-submit").textContent, "Guardar cambios");
  assert.equal(h.elements.get("client-edit-cancel").hidden, false);
  h.run("cancelClientEditing()");
  assert.equal(h.run("editingClientId"), null);
  assert.equal(h.elements.get("clients-create-title").textContent, "Nuevo cliente");
  assert.equal(h.elements.get("client-name").value, "");
});

test("discard prompt can preserve unsaved edit and block switching records", () => {
  const h = harness(); h.session();
  h.run(`startClientEdit(${JSON.stringify(editable)})`);
  h.elements.get("client-name").value = "Sin guardar";
  h.run("window.confirm = () => false");
  h.run("cancelClientEditing()");
  h.run(`startClientEdit(${JSON.stringify({ ...editable, id: 8 })})`);
  assert.equal(h.run("editingClientId"), 7);
  assert.equal(h.elements.get("client-name").value, "Sin guardar");
});

test("editing uses PATCH without changing active state or ownership", async () => {
  const h = harness((url, options) => options.method === "PATCH"
    ? json({ ...editable, ...JSON.parse(options.body), activo: false }) : json([{ ...editable, activo: false }]));
  h.session(); h.run(`startClientEdit(${JSON.stringify({ ...editable, activo: false })})`);
  h.elements.get("client-name").value = "Nombre corregido";
  h.elements.get("client-phone").value = "";
  await h.run("createClient")(submitEvent());
  assert.equal(h.calls[0].url, "http://127.0.0.1:8000/clientes/7");
  assert.equal(h.calls[0].options.method, "PATCH");
  assert.deepEqual(JSON.parse(h.calls[0].options.body), {
    nombre: "Nombre corregido", email: editable.email, telefono: null,
  });
  assert.match(h.elements.get("clients-create-status").textContent, /actualizado correctamente/);
  assert.equal(h.run("editingClientId"), null);
});

test("edited record refreshes the same page", async () => {
  const h = harness((url, options) => options.method === "PATCH" ? json(editable) : json([editable]));
  h.session(); h.run("clientsPage = 2"); h.run(`startClientEdit(${JSON.stringify(editable)})`);
  await h.run("createClient")(submitEvent());
  assert.equal(new URL(h.calls[1].url).searchParams.get("skip"), "40");
});

test("edit conflict and missing record preserve the entered changes", async () => {
  for (const status of [409, 404]) {
    const h = harness(() => json({}, status)); h.session();
    h.run(`startClientEdit(${JSON.stringify(editable)})`);
    h.elements.get("client-name").value = "Corrección pendiente";
    await h.run("createClient")(submitEvent());
    assert.equal(h.run("editingClientId"), 7);
    assert.equal(h.elements.get("client-name").value, "Corrección pendiente");
    assert.equal(h.elements.get("clients-create-submit").textContent, "Guardar cambios");
    assert.equal(h.elements.get("clients-create-status").dataset.state, "error");
  }
});

test("state change needs explicit confirmation and cancel sends nothing", () => {
  const h = harness(); h.session();
  h.run(`openClientStateDialog(${JSON.stringify(editable)})`);
  assert.equal(h.elements.get("client-state-dialog").open, true);
  assert.match(h.elements.get("client-state-description").textContent, /historial se conservarán/);
  h.elements.get("client-state-cancel").listeners.get("click")();
  assert.equal(h.calls.length, 0);
  assert.equal(h.run("pendingClientState"), null);
});

test("deactivation calls logical DELETE and refreshes the current page", async () => {
  const h = harness((url, options) => options.method === "DELETE"
    ? json({ ...editable, activo: false }) : json([{ ...editable, activo: false }]));
  h.session(); h.run("clientsPage=1");
  h.run(`openClientStateDialog(${JSON.stringify(editable)})`);
  await h.run("confirmClientState")(submitEvent());
  assert.equal(h.calls[0].options.method, "DELETE");
  assert.equal(h.calls[0].options.body, undefined);
  assert.equal(new URL(h.calls[1].url).searchParams.get("skip"), "20");
  assert.equal(h.elements.get("client-state-dialog").open, false);
  assert.match(h.elements.get("clients-action-status").textContent, /historial se conservan/);
});

test("reactivation PATCH sends only activo true", async () => {
  const h = harness((url, options) => options.method === "PATCH" ? json(editable) : json([editable]));
  h.session(); h.run(`openClientStateDialog(${JSON.stringify({ ...editable, activo: false })})`);
  await h.run("confirmClientState")(submitEvent());
  assert.equal(h.calls[0].options.method, "PATCH");
  assert.deepEqual(JSON.parse(h.calls[0].options.body), { activo: true });
  assert.match(h.elements.get("clients-action-status").textContent, /reactivado correctamente/);
});

test("state submission is single and locks competing writes until it finishes", async () => {
  const response = deferred();
  const h = harness((url, options) => options.method === "DELETE" ? response.promise : json([editable]));
  prepareCreate(h); h.run(`openClientStateDialog(${JSON.stringify(editable)})`);
  const pending = h.run("confirmClientState")(submitEvent());
  await h.run("confirmClientState")(submitEvent());
  await h.run("createClient")(submitEvent());
  assert.equal(h.calls.length, 1);
  assert.equal(h.elements.get("clients-create-fields").disabled, true);
  assert.equal(h.elements.get("client-state-cancel").disabled, true);
  let prevented = false;
  h.elements.get("client-state-dialog").listeners.get("cancel")({ preventDefault() { prevented = true; } });
  assert.equal(prevented, true);
  response.resolve(json({ ...editable, activo: false })); await pending;
  assert.equal(h.elements.get("clients-create-fields").disabled, false);
});

test("state failure leaves the dialog retryable without claiming success", async () => {
  const h = harness(() => json({}, 403)); h.session();
  h.run(`openClientStateDialog(${JSON.stringify(editable)})`);
  await h.run("confirmClientState")(submitEvent());
  assert.equal(h.elements.get("client-state-dialog").open, true);
  assert.equal(h.elements.get("client-state-confirm").disabled, false);
  assert.match(h.elements.get("client-state-status").textContent, /no tiene permiso/);
  assert.equal(h.elements.get("clients-action-status").textContent, "");
});

test("state expiry closes dialog and removes private edit state", async () => {
  const h = harness(() => json({}, 401)); h.session();
  h.run(`startClientEdit(${JSON.stringify(editable)})`);
  h.run(`openClientStateDialog(${JSON.stringify(editable)})`);
  await h.run("confirmClientState")(submitEvent());
  assert.equal(h.run("accessToken"), null);
  assert.equal(h.run("editingClientId"), null);
  assert.equal(h.elements.get("client-state-dialog").open, false);
  assert.equal(h.elements.get("client-state-description").textContent, "");
  assert.equal(h.elements.get("client-name").value, "");
});

test("late state response cannot affect a different session", async () => {
  const response = deferred(); const h = harness(() => response.promise); h.session();
  h.run(`openClientStateDialog(${JSON.stringify(editable)})`);
  const pending = h.run("confirmClientState")(submitEvent());
  h.run('endSession("Salir")'); h.session("usuario", "new-session");
  response.resolve(json({ ...editable, activo: false })); await pending;
  assert.equal(h.calls.length, 1);
  assert.equal(h.run("accessToken"), "new-session");
  assert.equal(h.elements.get("clients-action-status").textContent, "");
});

test("regular user cannot open edit or state actions", () => {
  const h = harness(); h.session("usuario");
  h.run(`startClientEdit(${JSON.stringify(editable)})`);
  h.run(`openClientStateDialog(${JSON.stringify(editable)})`);
  assert.equal(h.run("editingClientId"), null);
  assert.equal(h.run("pendingClientState"), null);
  assert.equal(h.calls.length, 0);
});

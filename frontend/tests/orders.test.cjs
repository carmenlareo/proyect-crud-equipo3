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
const source = ["api.js", "pedidos.js"].map((name) =>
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
  const downloads = [], revoked = [], blobs = new Map();
  class DownloadURL extends URL {
    static createObjectURL(blob) { const url = `blob:test-${blobs.size + 1}`; blobs.set(url, blob); return url; }
    static revokeObjectURL(url) { revoked.push(url); }
  }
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
    click() { if (this.tag === "a") downloads.push({href:this.href, name:this.download, blob:blobs.get(this.href)}); }
    remove() { this.removed = true; }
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
    body: new Element("body"),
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
    document, URL: DownloadURL, Blob, URLSearchParams, Headers, AbortController, atob,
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
    const controller = createOrdersController({
      onStockChanged: () => {},
      getSession: () => ({token: accessToken, account: currentAccount}),
      onUnauthorized: () => {accessToken = null; currentAccount = null; controller.reset();},
    });`, context);
  return {
    elements, context, calls, timers, downloads, revoked,
    run(code) { return vm.runInContext(code, context); },
    session(role = "admin", token = "fixture-token") {
      vm.runInContext(`accessToken=${JSON.stringify(token)};currentAccount={rol:${JSON.stringify(role)}};`, context);
    },
  };
}

const person={id:1,nombre:'Cliente ficticio',activo:true};
const model={id:1,nombre:'Zapatilla Sol',precio:'49.90',activo:true};
const variant={id:1,producto_id:1,sku:'SOL-36-NEG',talla:'36',color:'negro',stock:4,activo:true};
const order={id:1,cliente_id:1,cliente:{id:1,nombre:person.nombre},fecha_creacion:'2026-12-16T10:00:00Z',estado:'pendiente',total:'99.80',detalles:[{variante_id:1,cantidad:2,precio_unitario:'49.90',subtotal:'99.80',variante:{...variant,producto:model.nombre}}]};
const event=()=>({preventDefault(){}});
async function settle(){for(let i=0;i<10;i++)await nextTurn();}
function findLabel(element,label){
  if(element.getAttribute('aria-label')===label)return element;
  for(const child of element.children){const found=findLabel(child,label);if(found)return found;}return null;
}
function server(url,options){
  const p=new URL(url).pathname;
  if(p==='/clientes/')return json([person]);
  if(p==='/clientes/me')return json(person);
  if(p==='/productos/')return json([model]);
  if(p==='/variantes/')return json([variant]);
  if(p==='/pedidos/' && options.method==='POST')return json({...order,id:2},201);
  if(p==='/pedidos/')return json({items:[order],total:1,skip:0,limit:20});
  if(p==='/pedidos/1')return json(order);
  if(p==='/pedidos/1/estado')return json({...order,estado:JSON.parse(options.body).estado});
  throw new Error('Unexpected '+p);
}
async function ready(fetcher=server,role='admin'){
  const h=harness(fetcher);h.session(role);await h.run('controller.open()');return h;
}
async function line(h,quantity='2'){
  h.elements.get('orders-client').value='1';h.elements.get('orders-model').value='1';
  h.elements.get('orders-model').listeners.get('change')();await settle();
  h.elements.get('orders-variant').value='1';h.elements.get('orders-quantity').value=quantity;
  h.elements.get('orders-add').listeners.get('click')(event());
}
function review(h){h.elements.get('orders-review').listeners.get('click')();}
function confirm(h){return h.elements.get('orders-confirm-form').listeners.get('submit')(event());}
async function detail(h){findLabel(h.elements.get('orders-body'),'Ver detalle del pedido 1').listeners.get('click')();await settle();}

test('loads administrator clients, list and count',async()=>{
 const h=await ready();assert.equal(h.elements.get('orders-section').hidden,false);
 assert.equal(h.elements.get('orders-filter-client-field').hidden,false);
 assert.match(h.elements.get('orders-page').textContent,/1 pedidos/);
 assert.equal(h.elements.get('orders-body').children.length,1);
});
test('user loads own linked client, never admin clients endpoint',async()=>{
 const h=await ready(server,'usuario');assert.equal(h.elements.get('orders-client').value,'1');
 assert.equal(h.elements.get('orders-client').disabled,true);
 assert.equal(h.elements.get('orders-filter-client-field').hidden,true);
 assert.equal(h.calls.some(c=>new URL(c.url).pathname==='/clientes/'),false);
});
test('missing linked client blocks creation but keeps order list',async()=>{
 const h=await ready((url,opt)=>new URL(url).pathname==='/clientes/me'?json({},404):server(url,opt),'usuario');
 assert.equal(h.elements.get('orders-review').disabled,true);
 assert.match(h.elements.get('orders-form-status').textContent,/ficha de cliente/);
 assert.equal(h.elements.get('orders-body').children.length,1);
});
test('select model requests only available active variants',async()=>{
 const h=await ready();await line(h);
 const q=new URL(h.calls.find(c=>new URL(c.url).pathname==='/variantes/').url).searchParams;
 assert.equal(q.get('producto_id'),'1');assert.equal(q.get('activo'),'true');assert.equal(q.get('disponible'),'true');
});
test('repeated variant adds quantities and removing draft sends no write',async()=>{
 const h=await ready();await line(h,'2');await line(h,'3');
 assert.equal(h.elements.get('orders-lines').children.length,1);
 assert.match(h.elements.get('orders-lines').children[0].children[0].textContent,/5 unidades/);
 findLabel(h.elements.get('orders-lines'),'Quitar SOL-36-NEG del pedido').listeners.get('click')();
 assert.equal(h.elements.get('orders-lines').children.length,0);assert.equal(h.calls.some(c=>c.options.method==='POST'),false);
});
test('invalid quantities and aggregated overflow rejected',async()=>{
 const h=await ready();for(const q of ['','0','-1','1.5','2e3','2147483648'])await line(h,q);
 assert.equal(h.elements.get('orders-lines').children.length,0);
 await line(h,'2147483647');await line(h,'1');
 assert.match(h.elements.get('orders-lines').children[0].children[0].textContent,/2147483647/);
});
test('order creation needs confirmation and sends no prices or SKU',async()=>{
 const h=await ready();await line(h);review(h);
 assert.equal(h.calls.some(c=>c.options.method==='POST'),false);
 assert.equal(h.elements.get('orders-dialog').open,true);assert.equal(h.elements.get('orders-cancel'),h.run('document.activeElement'));
 await confirm(h);const post=h.calls.find(c=>c.options.method==='POST');
 assert.deepEqual(JSON.parse(post.options.body),{cliente_id:1,detalles:[{variante_id:1,cantidad:2}]});
 assert.equal(h.elements.get('orders-lines').children.length,0);
 assert.match(h.elements.get('orders-action-status').textContent,/#2 creado/);
});
test('cancel confirmation keeps draft and sends no write',async()=>{
 const h=await ready();await line(h);review(h);h.elements.get('orders-cancel').listeners.get('click')();await confirm(h);
 assert.equal(h.calls.some(c=>c.options.method==='POST'),false);assert.equal(h.elements.get('orders-lines').children.length,1);
});
test('details display historical price subtotal total and pending actions',async()=>{
 const h=await ready();await detail(h);
 const content=h.elements.get('orders-detail-content');
 assert.match(content.children[2].textContent,/99,80/);
 assert.ok(findLabel(content,'Completar pedido 1'));assert.ok(findLabel(content,'Cancelar pedido 1'));
});
for(const [action,state] of [['Completar','completado'],['Cancelar','cancelado']])test(`${action} confirms transition with only estado`,async()=>{
 const h=await ready();await detail(h);findLabel(h.elements.get('orders-detail-content'),`${action} pedido 1`).listeners.get('click')();
 await confirm(h);const patch=h.calls.find(c=>c.options.method==='PATCH');
 assert.equal(new URL(patch.url).pathname,'/pedidos/1/estado');assert.deepEqual(JSON.parse(patch.options.body),{estado:state});
 assert.equal(findLabel(h.elements.get('orders-detail-content'),'Completar pedido 1'),null);
});
test('terminal order has no transition buttons',async()=>{
 const h=await ready((url,opt)=>new URL(url).pathname==='/pedidos/1'?json({...order,estado:'cancelado'}):server(url,opt));await detail(h);
 assert.equal(findLabel(h.elements.get('orders-detail-content'),'Cancelar pedido 1'),null);
});
test('filters reset page and send timezone aware dates',async()=>{
 const h=await ready();h.elements.get('orders-filter-client').value='1';h.elements.get('orders-filter-state').value='pendiente';
 h.elements.get('orders-filter-from').value='2026-12-01T10:00';h.elements.get('orders-filter-to').value='2026-12-16T10:00';
 h.elements.get('orders-filters').listeners.get('submit')(event());await settle();
 const q=new URL(h.calls.at(-1).url).searchParams;assert.equal(q.get('estado'),'pendiente');assert.equal(q.get('cliente_id'),'1');
 assert.equal(q.get('skip'),'0');assert.match(q.get('fecha_desde'),/Z$/);
});
test('reversed dates prevent read and remove stale list',async()=>{
 const h=await ready();const before=h.calls.length;h.elements.get('orders-filter-from').value='2026-12-17T10:00';h.elements.get('orders-filter-to').value='2026-12-16T10:00';
 h.elements.get('orders-filters').listeners.get('submit')(event());await settle();assert.equal(h.calls.length,before);
 assert.equal(h.elements.get('orders-table').hidden,true);assert.match(h.elements.get('orders-status').textContent,/posterior/);
});
test('pagination uses API total and skips twenty',async()=>{
 const h=await ready((url,opt)=>new URL(url).pathname==='/pedidos/'?json({items:[order],total:21,skip:0,limit:20}):server(url,opt));
 assert.equal(h.elements.get('orders-next').disabled,false);h.elements.get('orders-next').listeners.get('click')();await settle();
 assert.equal(new URL(h.calls.at(-1).url).searchParams.get('skip'),'20');assert.equal(h.elements.get('orders-next').disabled,true);
});
test('409 preserves draft and confirmation without claiming creation',async()=>{
 const h=await ready((url,opt)=>opt.method==='POST'?json({},409):server(url,opt));await line(h);review(h);await confirm(h);
 assert.equal(h.elements.get('orders-dialog').open,true);assert.equal(h.elements.get('orders-lines').children.length,1);
 assert.match(h.elements.get('orders-confirm-status').textContent,/stock/);
});
test('uncertain creation never retries, clears draft and refreshes list',async()=>{
 const h=await ready((url,opt)=>{if(opt.method==='POST')throw new TypeError('network');return server(url,opt);});await line(h);review(h);await confirm(h);
 assert.equal(h.calls.filter(c=>c.options.method==='POST').length,1);assert.equal(h.elements.get('orders-lines').children.length,0);
 assert.equal(h.elements.get('orders-dialog').open,false);assert.match(h.elements.get('orders-action-status').textContent,/duplicar/);
});
test('double confirmation sends single write and blocks Escape',async()=>{
 const d=deferred();const h=await ready((url,opt)=>opt.method==='POST'?d.promise:server(url,opt));await line(h);review(h);
 const first=confirm(h);await confirm(h);assert.equal(h.calls.filter(c=>c.options.method==='POST').length,1);
 assert.equal(h.elements.get('orders-cancel').disabled,true);let prevented=false;
 h.elements.get('orders-dialog').listeners.get('cancel')({preventDefault(){prevented=true;}});assert.equal(prevented,true);
 d.resolve(json({...order,id:2}));await first;
});
test('logout ignores late write and clears all private order data',async()=>{
 const d=deferred();const h=await ready((url,opt)=>opt.method==='POST'?d.promise:server(url,opt));await line(h);review(h);const first=confirm(h);
 h.run('accessToken=null;currentAccount=null;controller.reset()');d.resolve(json({...order,id:2}));await first;
 assert.equal(h.elements.get('orders-section').hidden,true);assert.equal(h.elements.get('orders-dialog').open,false);
 assert.equal(h.elements.get('orders-lines').children.length,0);assert.equal(h.elements.get('orders-action-status').textContent,'');
});
test('401 closes session and order confirmation',async()=>{
 const h=await ready((url,opt)=>opt.method==='POST'?json({},401):server(url,opt));await line(h);review(h);await confirm(h);
 assert.equal(h.elements.get('orders-section').hidden,true);assert.equal(h.elements.get('orders-dialog').open,false);
});
test('late previous detail cannot replace newer detail',async()=>{
 const d=deferred();let count=0;const h=await ready((url,opt)=>new URL(url).pathname==='/pedidos/1'?(++count===1?d.promise:json({...order,estado:'completado'})):server(url,opt));
 await detail(h);await detail(h);d.resolve(json(order));await settle();
 assert.equal(findLabel(h.elements.get('orders-detail-content'),'Completar pedido 1'),null);
});
function csv(text='\ufeffid,fecha_creacion,cliente,estado,total\r\n1,2026-12-16T10:00:00Z,Cliente ficticio,pendiente,99.80\r\n') {
  return new Response(text,{headers:{'Content-Type':'text/csv; charset=utf-8'}});
}
const isExport=url=>new URL(url).pathname==='/pedidos/exportar';
async function exportClick(h){h.elements.get('orders-export').listeners.get('click')();await settle();}

test('CSV download uses authenticated API and same filters without pagination',async()=>{
 const h=await ready((url,opt)=>isExport(url)?csv():server(url,opt));
 h.elements.get('orders-filter-client').value='1';h.elements.get('orders-filter-state').value='pendiente';
 h.elements.get('orders-filter-from').value='2026-12-01T10:00';h.elements.get('orders-filter-to').value='2026-12-31T23:59:59';
 await exportClick(h);const call=h.calls.find(c=>isExport(c.url));const q=new URL(call.url).searchParams;
 assert.equal(q.get('cliente_id'),'1');assert.equal(q.get('estado'),'pendiente');assert.match(q.get('fecha_desde'),/Z$/);
 assert.equal(q.has('skip'),false);assert.equal(q.has('limit'),false);
 assert.equal(call.options.headers.get('Authorization'),'Bearer fixture-token');assert.equal(call.options.cache,'no-store');
 assert.equal(Object.hasOwn(call.options,'responseType'),false);
 assert.equal(h.downloads.length,1);assert.equal(h.downloads[0].name,'pedidos.csv');
 assert.match(await h.downloads[0].blob.text(),/99.80/);assert.match(h.elements.get('orders-export-status').textContent,/iniciada/);
});
test('regular user export omits administrative client filter',async()=>{
 const h=await ready((url,opt)=>isExport(url)?csv():server(url,opt),'usuario');
 h.elements.get('orders-filter-client').value='999';await exportClick(h);
 assert.equal(new URL(h.calls.find(c=>isExport(c.url)).url).searchParams.has('cliente_id'),false);
 assert.equal(h.downloads.length,1);
});
test('header-only CSV is still downloadable for no matches',async()=>{
 const h=await ready((url,opt)=>isExport(url)?csv('\ufeffid,fecha_creacion,cliente,estado,total\r\n'):server(url,opt));
 await exportClick(h);assert.equal(h.downloads.length,1);
});
test('invalid date range prevents CSV request',async()=>{
 const h=await ready();h.elements.get('orders-filter-from').value='2026-12-17T10:00';h.elements.get('orders-filter-to').value='2026-12-16T10:00';
 await exportClick(h);assert.equal(h.calls.some(c=>isExport(c.url)),false);assert.equal(h.downloads.length,0);
 assert.match(h.elements.get('orders-export-status').textContent,/posterior/);
});
test('CSV refuses JSON or HTML pretending to be successful response',async()=>{
 for(const type of ['application/json','text/html']){
  const h=await ready((url,opt)=>isExport(url)?new Response('error',{headers:{'Content-Type':type}}):server(url,opt));
  await exportClick(h);assert.equal(h.downloads.length,0);assert.match(h.elements.get('orders-export-status').textContent,/CSV válido/);
 }
});
test('empty CSV response is rejected',async()=>{
 const h=await ready((url,opt)=>isExport(url)?csv(''):server(url,opt));await exportClick(h);
 assert.equal(h.downloads.length,0);assert.match(h.elements.get('orders-export-status').textContent,/vacío/);
});
for(const status of [403,422,500])test(`CSV HTTP ${status} displays error, allows retry, no download`,async()=>{
 const h=await ready((url,opt)=>isExport(url)?json({},status):server(url,opt));await exportClick(h);
 assert.equal(h.downloads.length,0);assert.equal(h.elements.get('orders-export-status').dataset.state,'error');
 assert.equal(h.elements.get('orders-export').disabled,false);
});
test('CSV 401 ends session and clears private export state',async()=>{
 const h=await ready((url,opt)=>isExport(url)?json({},401):server(url,opt));await exportClick(h);
 assert.equal(h.elements.get('orders-section').hidden,true);assert.equal(h.downloads.length,0);
 assert.equal(h.elements.get('orders-export-status').textContent,'');
});
test('network export failure never downloads or retries automatically',async()=>{
 const h=await ready((url,opt)=>{if(isExport(url))throw new TypeError('network');return server(url,opt);});await exportClick(h);
 assert.equal(h.downloads.length,0);assert.equal(h.calls.filter(c=>isExport(c.url)).length,1);
 assert.match(h.elements.get('orders-export-status').textContent,/conectar/);
});
test('double CSV click sends one request and locks filters until ready',async()=>{
 const d=deferred();const h=await ready((url,opt)=>isExport(url)?d.promise:server(url,opt));
 await exportClick(h);assert.equal(h.elements.get('orders-export').disabled,true);assert.equal(h.elements.get('orders-filter-fields').disabled,true);
 await exportClick(h);assert.equal(h.calls.filter(c=>isExport(c.url)).length,1);
 d.resolve(csv());await settle();assert.equal(h.downloads.length,1);assert.equal(h.elements.get('orders-filter-fields').disabled,false);
});
test('late CSV after logout cannot download into another session',async()=>{
 const d=deferred();const h=await ready((url,opt)=>isExport(url)?d.promise:server(url,opt));await exportClick(h);
 h.run('accessToken=null;currentAccount=null;controller.reset()');h.session('usuario','new-session');
 d.resolve(csv());await settle();assert.equal(h.downloads.length,0);assert.equal(h.elements.get('orders-export-status').textContent,'');
});
test('temporary download URL revoked after delay or session cleanup',async()=>{
 const h=await ready((url,opt)=>isExport(url)?csv():server(url,opt));await exportClick(h);
 assert.deepEqual(h.revoked,[]);const revoke=[...h.timers.values()].at(-1);revoke();
 assert.deepEqual(h.revoked,[h.downloads[0].href]);
 const second=await ready((url,opt)=>isExport(url)?csv():server(url,opt));await exportClick(second);
 second.run('controller.reset()');assert.deepEqual(second.revoked,[second.downloads[0].href]);
});


test('automatic full refresh preserves draft quantities selected client and variant',async()=>{
 const h=await ready();await line(h,'2');await h.run('controller.reconcile({full:true})');
 assert.equal(h.elements.get('orders-client').value,'1');assert.equal(h.elements.get('orders-variant').value,'1');
 assert.equal(h.elements.get('orders-quantity').value,'2');assert.equal(h.elements.get('orders-lines').children.length,1);
});
test('automatic detail refresh updates terminal status without stealing focus',async()=>{
 let done=false;const h=await ready((url,opt)=>new URL(url).pathname==='/pedidos/1'?json({...order,estado:done?'completado':'pendiente'}):server(url,opt));
 await detail(h);h.elements.get('orders-refresh').focus();done=true;await h.run('controller.reconcile({orders:true})');
 assert.equal(findLabel(h.elements.get('orders-detail-content'),'Completar pedido 1'),null);
 assert.equal(h.run('document.activeElement'),h.elements.get('orders-refresh'));
});
test('automatic order refresh waits for confirmation',async()=>{
 const h=await ready();await line(h);review(h);assert.equal(h.run('controller.canRefresh()'),false);
});

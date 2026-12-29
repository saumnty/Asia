// Arnés de prueba: corre app.js de verdad contra un servicio local, con un DOM mínimo falso (sin navegador ni ventanas).
// node app_falsa.mjs <carpeta con la app> <http://127.0.0.1:puerto> <codigo> <mensaje>...
import { pathToFileURL } from "node:url";
import { join } from "node:path";
const [carpeta, base, codigo, ...mensajes] = process.argv.slice(2);

class Nodo {
  constructor() { this.hijos = []; this.oyentes = {}; this.value = ""; this.textContent = ""; this.className = ""; this.hidden = false; this.open = false;
    this.classList = { toggle() {} }; this.width = 0; this.height = 0; }
  get children() { return this.hijos; }
  get lastChild() { return this.hijos.at(-1); }
  append(...h) { h.forEach(x => { if (x instanceof Nodo) x.padre = this; this.hijos.push(x); }); }
  prepend(x) { x.padre = this; this.hijos.unshift(x); }
  remove() { if (this.padre) this.padre.hijos = this.padre.hijos.filter(x => x !== this); }
  replaceChildren() { this.hijos = []; }
  contains() { return false; }
  setAttribute() {} removeAttribute() {} getAttribute() { return ""; }
  addEventListener(tipo, f) { this.oyentes[tipo] = f; }
  getBoundingClientRect() { return { width: 400, height: 300 }; }
  getContext() { const nada = new Proxy(function () {}, { get: (_, k) => k === Symbol.toPrimitive ? () => 0 : nada, apply: () => nada }); return nada; }
  toDataURL() { return "data:,"; }
}
const porId = new Map(), almacen = new Map();
const $ = id => porId.get(id) || porId.set(id, new Nodo()).get(id);
globalThis.document = { getElementById: $, createElement: () => new Nodo(), querySelectorAll: () => [], querySelector: () => null, head: new Nodo(), activeElement: null };
globalThis.window = { matchMedia: () => ({ matches: false, addEventListener() {} }), addEventListener() {}, devicePixelRatio: 1 };
globalThis.localStorage = { getItem: k => almacen.get(k) ?? null, setItem: (k, v) => almacen.set(k, v), removeItem: k => almacen.delete(k) };
globalThis.location = { hash: "#codigo=" + codigo, pathname: "/" };
globalThis.history = { replaceState() { location.hash = ""; } };
globalThis.requestAnimationFrame = () => 0;
globalThis.cancelAnimationFrame = () => {};
Object.defineProperty(globalThis, "navigator", { value: { platform: "prueba" }, configurable: true });
const real = globalThis.fetch;
// El navegador resuelve las rutas contra la página y manda Origin en los POST.
globalThis.fetch = (ruta, o = {}) => real(base + ruta, { ...o, headers: { ...(o.headers || {}), ...(o.method === "POST" ? { Origin: base } : {}) } });

const hasta = async (cond, que) => { for (let i = 0; i < 500; i++) { if (cond()) return; await new Promise(f => setTimeout(f, 20)); } console.error("sin " + que); process.exit(2); };
await import(pathToFileURL(join(carpeta, "app.js")).href);
await hasta(() => $("conexion").textContent === "Conectada", "conexión");
const respuestas = () => $("chat").hijos.filter(x => x.className === "msg asia" && !x.textContent.startsWith("Pensando"));
for (const [i, texto] of mensajes.entries()) {
  $("texto").value = texto;                      // seguidos, sin esperar a que termine de «hablar»
  $("formulario").oyentes.submit({ preventDefault() {} });
  await hasta(() => respuestas().length === i + 1, "respuesta " + (i + 1));
}
console.log(JSON.stringify($("chat").hijos.map(x => [x.className, x.textContent])));
process.exit(0);

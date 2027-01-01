// La app de Asia: navegación, chat, estado de la voz, avisos, la forma (orbe o bóxer) y las pantallas. Cliente del servicio local.
// Todo texto de fuera se escribe con textContent (nunca como HTML). El token del dispositivo vive en este navegador.
import { Orbe, ESTADOS } from "/static/orbe.js";
import { Boxer } from "/static/boxer.js";
import { TITULOS, pintar } from "/static/pantallas.js";

const $ = id => document.getElementById(id);
const CLAVE = "asia_token", QUIETO = "asia_quieto";
const lienzo = $("lienzo");
const formas = { orbe: new Orbe(lienzo), boxer: new Boxer(lienzo) };
let reposo = 0, sondeando = false;
let dicho = "libre", hastaVoz = 0, finVoz = 0;       // el último estado publicado y hasta cuándo suena la voz
const formaPedida = (location.hash.match(/forma=(orbe|boxer)/) || [])[1];      // lo pide la ventana de la bóxer (.exe)
let ignorados = 0, cortes = 0;      // para el diagnóstico: mensajes no enviados y envíos cortados
let forma = "orbe", ultimo = 0, enChat = false, sondeo = 0, vista = "conversacion", caida = false, ultima = null;
const vivos = [];                 // avisos que llegaron de verdad en esta sesión
const sistema = window.matchMedia("(prefers-reduced-motion: reduce)");

function token() { return localStorage.getItem(CLAVE) || ""; }
function quieto() { return sistema.matches || localStorage.getItem(QUIETO) === "si"; }
async function api(ruta, cuerpo) {
  // Sin token no se manda la cabecera: el servicio contaría cada petición como un intento fallido y bloquearía el emparejado.
  const cabeceras = { "Content-Type": "application/json" };
  if (token()) cabeceras.Authorization = "Bearer " + token();
  const r = await fetch(ruta, { method: cuerpo ? "POST" : "GET", headers: cabeceras, body: cuerpo ? JSON.stringify(cuerpo) : undefined });
  let datos = {}; try { datos = await r.json(); } catch { /* sin cuerpo */ }
  return { ok: r.ok, estado: r.status, datos };
}

// ---------------------------------------------------------------- forma y estado
function animar() {
  Object.values(formas).forEach(f => f.parar());
  if (vista !== "conversacion") return;
  formas[forma].quieto = quieto(); formas[forma].empezar();
}
function ponerForma(nueva) {
  if (!formas[nueva]) return;
  forma = nueva; animar();
  $("f-orbe").setAttribute("aria-pressed", String(nueva === "orbe")); $("f-boxer").setAttribute("aria-pressed", String(nueva === "boxer"));
  lienzo.setAttribute("aria-label", nueva === "orbe" ? "Orbe de Asia" : "Bóxer de Asia");
}
function ponerEstado(nombre) {
  const e = ESTADOS[nombre] ? nombre : "libre";
  Object.values(formas).forEach(f => f.poner(e));
  $("estado").textContent = ESTADOS[e].etiqueta;
}
function conexion(texto, bien) { $("conexion").textContent = texto; $("conexion").classList.toggle("bien", !!bien); }
function sinEmparejar() {          // tras un 401: el token no sirve; se tira y se deja de preguntar
  localStorage.removeItem(CLAVE); clearInterval(sondeo); sondeo = 0;
  $("emparejar").hidden = false; $("estado").textContent = "Sin emparejar"; conexion("Sin emparejar");
}
function mensaje(clase, texto) {
  const d = document.createElement("div"); d.className = "msg " + clase; d.textContent = texto; $("chat").append(d); $("chat").scrollTop = 1e9;
}
function aviso(texto) {
  const corto = String(texto).slice(0, 300);
  vivos.unshift(corto); vivos.length = Math.min(vivos.length, 20);
  const d = document.createElement("div"); d.className = "aviso"; d.textContent = corto; $("avisos").prepend(d);
  while ($("avisos").children.length > 4) $("avisos").lastChild.remove();
  if (vista === "agenda" && !$("contenido").contains(document.activeElement)) abrirPantalla("agenda");   // sin borrar lo que tecleas
}

async function sondear() {
  let r;
  const i = ignorados, c = cortes;                   // contadores para logs/diagnostico.jsonl; se restan al entregarlos
  try { r = await api("/eventos?desde=" + ultimo + (i ? "&ignorados=" + i : "") + (c ? "&cortes=" + c : "")); } catch { caida = true; conexion("Sin conexión con Asia"); ponerEstado("error"); return; }
  if (r.estado === 401) { sinEmparejar(); return; }
  if (!r.ok) { caida = true; conexion("Asia no contesta"); ponerEstado("error"); return; }
  conexion("Conectada", true);
  ignorados -= i; cortes -= c;
  if (caida) { caida = false; if (!enChat) ponerEstado("libre"); }
  // El primer sondeo trae el historial: solo vale el último estado; ni voces viejas, ni saltos, ni formas de antes.
  const primero = ultimo === 0;
  ultimo = r.datos.ultimo;
  for (const e of r.datos.eventos) {
    if (e.tipo === "estado") { dicho = e.datos.estado; if (!primero && !enChat && Date.now() >= hastaVoz) ponerEstado(dicho); }
    else if (e.tipo === "voz") { if (!primero) sonar(e.datos); }
    else if (e.tipo === "forma") { if (!primero) ponerForma(e.datos.forma); }
    else if (e.tipo === "aviso") { aviso(e.datos.texto); if (!primero) formas.boxer.saltar(); }
  }
  if (primero && !enChat) ponerEstado(dicho);
}

// La voz de Asia: la bóxer mueve la boca y mientras dura se ve «Hablando» (también en el orbe).
function sonar(datos) {
  formas.boxer.voz(datos);
  const dura = (datos.niveles || []).length * datos.paso || 0;
  hastaVoz = Date.now() + dura; clearTimeout(finVoz);
  if (dura && !enChat) ponerEstado("hablando");
  finVoz = setTimeout(() => { if (!enChat) ponerEstado(dicho); }, dura);
}

// ---------------------------------------------------------------- chat
async function enviar(ev) {
  ev.preventDefault();
  const texto = $("texto").value.trim(); if (!texto) return;
  if (enChat) { ignorados++; return; }              // se cuenta para el diagnóstico (nunca el texto)
  $("texto").value = ""; mensaje("yo", texto); enChat = true; ponerEstado("pensando");
  const espera = document.createElement("div"); espera.className = "msg asia"; espera.textContent = "Pensando… tu modelo local puede tardar varios minutos."; $("chat").append(espera);
  let hablar = 0;                  // cuánto se ve «Hablando»; el chat queda libre desde que llega la respuesta
  try {
    const r = await api("/preguntar", { texto });
    espera.remove();
    if (r.estado === 401) { mensaje("asia", "Esta ventana ya no está emparejada: no mandé tu mensaje."); $("texto").value = texto; sinEmparejar(); return; }
    if (r.ok) { mensaje("asia", r.datos.respuesta || "(sin texto)"); ponerEstado("hablando"); hablar = Math.min(6000, 800 + (r.datos.respuesta || "").length * 25); }
    else { mensaje("asia", r.datos.error || ("No pude contestar (código " + r.estado + ").")); ponerEstado("error"); hablar = 3000; }
  } catch (e) {
    // Sin esto, un corte de la conexión dejaba el chat mudo y bloqueado para siempre (enChat nunca volvía a false).
    cortes++;
    espera.remove(); mensaje("asia", "No pude hablar con el servicio de Asia. ¿Sigue encendido? En la terminal: /servidor estado, y /escritorio para abrirlo de nuevo."); ponerEstado("error"); hablar = 3000;
  } finally {
    enChat = false;
    clearTimeout(reposo); reposo = setTimeout(() => { if (!enChat) ponerEstado("libre"); }, hablar);
  }
}

async function canjear() {
  let r, d = {};
  try {
    r = await fetch("/emparejar", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ codigo: $("codigo").value, nombre: navigator.platform || "navegador" }) });
    d = await r.json();
  } catch { /* sin conexión o sin cuerpo */ }
  if (r && r.ok && d.token) { localStorage.setItem(CLAVE, d.token); $("emparejar").hidden = true; arrancar(); }
  else { sinEmparejar(); $("estado").textContent = d.error || "No se pudo emparejar"; }
}

// Al abrir con un código: si el token guardado todavía sirve no se canjea (cada canje ocupa un lugar de dispositivo).
async function entrar() {
  if (token()) {
    let r;
    try { r = await api("/yo"); } catch { /* lo reintenta arrancar */ }
    if (!r || r.estado !== 401) { arrancar(); return; }
    localStorage.removeItem(CLAVE);
  }
  canjear();
}

// ---------------------------------------------------------------- pantallas
function preguntarSi(pedido) {
  const d = $("confirmar");
  $("c-pregunta").textContent = pedido.pregunta; $("c-detalle").textContent = pedido.detalle;
  d.returnValue = "";                              // cerrar con Esc es «no»
  d.showModal(); $("c-no").focus();
  return new Promise(listo => d.addEventListener("close", () => listo(d.returnValue === "si"), { once: true }));
}
$("c-no").addEventListener("click", () => $("confirmar").close("no"));
$("c-si").addEventListener("click", () => $("confirmar").close("si"));

const app = {
  vivos,
  local: {
    get forma() { return forma; },
    get quieto() { return quieto(); },
    get loPideElSistema() { return sistema.matches; },
    elegirForma: f => elegir(f),
    ponerQuieto(si) { localStorage.setItem(QUIETO, si ? "si" : "no"); animar(); },
  },
  async actuar(pantalla, accion, id, valor) {
    // Con datos reales, una cosa a la vez: un doble clic pedía dos boletos y el «sí» fallaba.
    if (app.ocupado) return false;
    app.ocupado = !app.ejemplo;
    try { return await this.enviar(pantalla, accion, id, valor); } finally { app.ocupado = false; }
  },
  async enviar(pantalla, accion, id, valor) {
    let r;
    try { r = await api("/panel/" + pantalla, { accion, id, valor }); } catch {
      if (vista === pantalla && ultima) { mostrar(pantalla, ultima); $("nota").textContent = "No pude hablar con Asia: no se cambió nada."; }
      return false;
    }
    if (r.ok && r.datos.confirmar) {                 // falta tu «sí»: se muestra lo que va a pasar
      const pedido = r.datos.confirmar;
      if (vista !== pantalla || !await preguntarSi(pedido) || vista !== pantalla) return false;
      try { r = await api("/panel/" + pantalla, { accion, id, valor, confirmar: pedido.id }); } catch {
        $("nota").textContent = "No pude hablar con Asia: mira la pantalla otra vez antes de repetirlo.";
        return false;
      }
    }
    if (vista !== pantalla) return r.ok;
    if (r.ok) { mostrar(pantalla, r.datos); return true; }
    await abrirPantalla(pantalla);                 // vuelve a pintar lo que de verdad hay
    $("nota").textContent = r.datos.error || ("No se pudo (código " + r.estado + ").");
    return false;
  },
};
function mostrar(nombre, respuesta) {
  ultima = respuesta; app.ejemplo = !!respuesta.ejemplo;
  $("ejemplo").hidden = !respuesta.ejemplo;
  $("nota").textContent = "";
  pintar(nombre, respuesta.datos, $("contenido"), app);
}
async function abrirPantalla(nombre) {
  if (!token()) { $("nota").textContent = "Primero empareja esta ventana."; $("emparejar").hidden = false; return; }
  let r;
  try { r = await api("/panel/" + nombre); } catch { r = { ok: false, datos: { error: "No pude hablar con Asia. ¿Sigue encendido el servicio?" } }; }
  if (vista !== nombre) return;                    // ya cambiaste de pantalla
  if (r.ok) { mostrar(nombre, r.datos); return; }
  if (r.estado === 401) sinEmparejar();
  $("ejemplo").hidden = true; $("contenido").replaceChildren();
  $("nota").textContent = r.datos.error || "Esta pantalla no está disponible.";
}
function navegar() {
  if ($("confirmar").open) $("confirmar").close("no");
  const pedida = location.hash.slice(1);
  vista = Object.hasOwn(TITULOS, pedida) ? pedida : "conversacion";
  document.querySelectorAll(".menu a").forEach(a => {
    if (a.getAttribute("href") === "#" + vista) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  });
  const enConversacion = vista === "conversacion";
  $("v-conversacion").hidden = !enConversacion; $("v-pantalla").hidden = enConversacion;
  animar();
  if (enConversacion) { $("chat").scrollTop = 1e9; return; }
  $("titulo").textContent = TITULOS[vista]; $("ejemplo").hidden = true; $("nota").textContent = ""; $("contenido").replaceChildren();
  abrirPantalla(vista);
}

async function arrancar() {
  if (!token()) { ponerEstado("libre"); sinEmparejar(); return; }
  let r;
  try { r = await api("/yo"); } catch { r = null; }
  if (r && r.estado === 401) { ponerEstado("libre"); sinEmparejar(); return; }
  if (!r || !r.ok) {                 // apagado o bloqueado un momento: se reintenta, sin pedir código
    ponerEstado("error"); conexion((r && r.datos.error) || "Sin conexión con Asia"); setTimeout(arrancar, 3000); return;
  }
  conexion("Conectada", true);
  ponerForma(formaPedida || r.datos.forma); ponerEstado("libre");
  // Cada cuarto de segundo: la boca de la bóxer no puede esperar más. Nunca dos a la vez.
  if (!sondeo) sondeo = setInterval(async () => { if (sondeando) return; sondeando = true; try { await sondear(); } finally { sondeando = false; } }, 250);
  if (vista !== "conversacion") abrirPantalla(vista);
}

// El icono de la ventana: un orbe dibujado aquí mismo (sin archivos ni nada de fuera).
function icono() {
  const c = document.createElement("canvas"); c.width = c.height = 64; const x = c.getContext("2d");
  const g = x.createRadialGradient(24, 22, 4, 32, 32, 28); g.addColorStop(0, "#FFE89A"); g.addColorStop(0.6, "#FFD54A"); g.addColorStop(1, "#C29A24");
  x.fillStyle = g; x.beginPath(); x.arc(32, 32, 28, 0, 6.2832); x.fill();
  const l = document.createElement("link"); l.rel = "icon"; l.href = c.toDataURL(); document.head.append(l);
}

$("formulario").addEventListener("submit", enviar);
document.querySelector(".escena")?.addEventListener("click", e => { if (e.target.tagName === "CANVAS" && forma === "boxer") formas.boxer.saltar(); });
$("canjear").addEventListener("click", canjear);
async function elegir(f) { ponerForma(f); if (!token()) return; try { await api("/forma", { forma: f }); } catch { conexion("Sin conexión con Asia"); } }
$("f-orbe").addEventListener("click", () => elegir("orbe"));
$("f-boxer").addEventListener("click", () => elegir("boxer"));
window.addEventListener("resize", () => { if (vista === "conversacion") formas[forma].tamano(); });
window.addEventListener("hashchange", navegar);
sistema.addEventListener("change", animar);
icono();

// El código llega en el enlace (#codigo=…): el fragmento nunca viaja al servidor y se borra de la barra.
const m = location.hash.match(/codigo=([A-Za-z0-9]{4,12})/);
if (m) { history.replaceState(null, "", location.pathname); $("codigo").value = m[1]; }
if (formaPedida && !m) history.replaceState(null, "", location.pathname);
navegar();
if (m) entrar(); else arrancar();

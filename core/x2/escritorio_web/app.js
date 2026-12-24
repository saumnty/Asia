// La casa de Asia: chat, estado de la voz, avisos y la forma (orbe o bóxer). Primer cliente del servicio local.
// Todo texto de fuera se escribe con textContent (nunca como HTML). El token del dispositivo vive en este navegador.
import { Orbe, ESTADOS } from "/static/orbe.js";
import { Boxer } from "/static/boxer.js";

const $ = id => document.getElementById(id);
const CLAVE = "asia_token";
const lienzo = $("lienzo");
const formas = { orbe: new Orbe(lienzo), boxer: new Boxer(lienzo) };
let forma = "orbe", ultimo = 0, enChat = false, finHablar = 0;
const quieto = window.matchMedia("(prefers-reduced-motion: reduce)");

function token() { return localStorage.getItem(CLAVE) || ""; }
async function api(ruta, cuerpo) {
  const r = await fetch(ruta, { method: cuerpo ? "POST" : "GET", headers: { "Authorization": "Bearer " + token(), "Content-Type": "application/json" }, body: cuerpo ? JSON.stringify(cuerpo) : undefined });
  let datos = {}; try { datos = await r.json(); } catch { /* sin cuerpo */ }
  return { ok: r.ok, estado: r.status, datos };
}

function ponerForma(nueva) {
  if (!formas[nueva]) return;
  formas[forma].parar(); forma = nueva; formas[forma].quieto = quieto.matches; formas[forma].empezar();
  $("f-orbe").setAttribute("aria-pressed", String(nueva === "orbe")); $("f-boxer").setAttribute("aria-pressed", String(nueva === "boxer"));
  lienzo.setAttribute("aria-label", nueva === "orbe" ? "Orbe de Asia" : "Bóxer de Asia");
}
function ponerEstado(nombre) {
  const e = ESTADOS[nombre] ? nombre : "libre";
  Object.values(formas).forEach(f => f.poner(e));
  $("estado").textContent = ESTADOS[e].etiqueta;
}
function mensaje(clase, texto) {
  const d = document.createElement("div"); d.className = "msg " + clase; d.textContent = texto; $("chat").append(d); $("chat").scrollTop = 1e9;
}
function aviso(texto) {
  const d = document.createElement("div"); d.className = "aviso"; d.textContent = String(texto).slice(0, 300); $("avisos").prepend(d);
  while ($("avisos").children.length > 4) $("avisos").lastChild.remove();
}

async function sondear() {
  const r = await api("/eventos?desde=" + ultimo);
  if (r.estado === 401) { $("emparejar").hidden = false; $("estado").textContent = "Sin emparejar"; return; }
  if (!r.ok) { ponerEstado("error"); return; }
  ultimo = r.datos.ultimo;
  for (const e of r.datos.eventos) {
    if (e.tipo === "estado" && !enChat) ponerEstado(e.datos.estado);
    else if (e.tipo === "forma") ponerForma(e.datos.forma);
    else if (e.tipo === "aviso") aviso(e.datos.texto);
  }
}

async function enviar(ev) {
  ev.preventDefault();
  const texto = $("texto").value.trim(); if (!texto || enChat) return;
  $("texto").value = ""; mensaje("yo", texto); enChat = true; ponerEstado("pensando");
  const espera = document.createElement("div"); espera.className = "msg asia"; espera.textContent = "Pensando… tu modelo local puede tardar varios minutos."; $("chat").append(espera);
  try {
    const r = await api("/preguntar", { texto });
    espera.remove();
    if (r.ok) { mensaje("asia", r.datos.respuesta || "(sin texto)"); ponerEstado("hablando"); await new Promise(f => setTimeout(f, Math.min(6000, 800 + (r.datos.respuesta || "").length * 25))); }
    else { mensaje("asia", r.datos.error || ("No pude contestar (código " + r.estado + ").")); ponerEstado("error"); }
  } catch (e) {
    // Sin esto, un corte de la conexión dejaba el chat mudo y bloqueado para siempre (enChat nunca volvía a false).
    espera.remove(); mensaje("asia", "No pude hablar con el servicio de Asia. ¿Sigue encendido? En la terminal: /servidor estado, y /escritorio para abrirlo de nuevo."); ponerEstado("error");
  } finally {
    enChat = false; ponerEstado("libre");
  }
}

async function canjear() {
  const r = await fetch("/emparejar", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ codigo: $("codigo").value, nombre: navigator.platform || "navegador" }) });
  const d = await r.json().catch(() => ({}));
  if (r.ok && d.token) { localStorage.setItem(CLAVE, d.token); $("emparejar").hidden = true; arrancar(); }
  else $("estado").textContent = d.error || "No se pudo emparejar";
}

async function arrancar() {
  const r = await api("/yo");
  if (!r.ok) { $("emparejar").hidden = false; ponerEstado("libre"); $("estado").textContent = "Sin emparejar"; return; }
  ponerForma(r.datos.forma); ponerEstado("libre");
  setInterval(sondear, 1000);
}

$("formulario").addEventListener("submit", enviar);
$("canjear").addEventListener("click", canjear);
async function elegir(f) { ponerForma(f); await api("/forma", { forma: f }); }
$("f-orbe").addEventListener("click", () => elegir("orbe"));
$("f-boxer").addEventListener("click", () => elegir("boxer"));
window.addEventListener("resize", () => formas[forma].tamano());
quieto.addEventListener("change", () => { formas[forma].quieto = quieto.matches; });

// El código llega en el enlace (#codigo=…): el fragmento nunca viaja al servidor y se borra de la barra.
const m = location.hash.match(/codigo=([A-Za-z0-9]{4,12})/);
if (m) { history.replaceState(null, "", location.pathname); $("codigo").value = m[1]; canjear(); } else arrancar();

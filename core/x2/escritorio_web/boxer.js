// El avatar bóxer. Si hay three.js y un modelo glTF locales (carpeta vendor/ y modelo/, ver LEEME.txt) los usa; si no,
// dibuja un MARCADOR claro de que el modelo falta. Nada se baja de internet: solo se piden archivos de este mismo servicio.
import { ESTADOS } from "./orbe.js";
const COLORES = { fondo: "#0F0F0F", cuerpo: "#C29A24", luz: "#FFE89A", sombra: "#8C7E52", tinta: "#0F0F0F" };

async function existe(ruta) { try { const r = await fetch(ruta); if (r.body) r.body.cancel(); return r.ok; } catch { return false; } }

export class Boxer {
  constructor(lienzo) {
    this.lienzo = lienzo; this.ctx = lienzo.getContext("2d"); this.estado = "libre"; this.nivel = 0; this.quieto = false;
    this.activo = false; this.modo = "marcador"; this.desde = 0;
  }
  poner(estado) { if (ESTADOS[estado]) { this.estado = estado; this.desde = performance.now() / 1000; } }
  tamano() { const r = this.lienzo.getBoundingClientRect(), k = window.devicePixelRatio || 1;
    this.ancho = r.width; this.alto = r.height; this.lienzo.width = Math.round(r.width * k); this.lienzo.height = Math.round(r.height * k); this.ctx.setTransform(k, 0, 0, k, 0, 0); }
  async empezar() {
    this.activo = true; this.tamano();
    // Hueco para el modelo real: three.module.min.js + GLTFLoader.js en /static/vendor/ y boxer.glb en /static/modelo/.
    if (await existe("/static/vendor/three.module.min.js") && await existe("/static/modelo/boxer.glb")) this.modo = "glb-pendiente";
    if (!this.activo) return;          // cambiaste de pantalla mientras preguntaba por el modelo
    cancelAnimationFrame(this.pedido); this.pedido = requestAnimationFrame(t => this.cuadro(t));
  }
  parar() { this.activo = false; cancelAnimationFrame(this.pedido); }
  cuadro(ms) {
    if (!this.activo) return;
    const t = ms / 1000, { ctx } = this, w = this.ancho, h = this.alto, cx = w / 2, cy = h / 2 - 10, u = Math.min(w, h) * 0.2;
    const q = this.quieto ? 0 : 1, hablando = this.estado === "hablando", pensando = this.estado === "pensando";
    ctx.fillStyle = COLORES.fondo; ctx.fillRect(0, 0, w, h);
    const bob = Math.sin(t * 2) * u * 0.03 * q, boca = hablando ? (0.5 + 0.5 * Math.sin(t * 14)) * q : 0, ladea = pensando ? Math.sin(t * 2) * 0.12 * q : 0;
    ctx.save(); ctx.translate(cx, cy + bob); ctx.rotate(ladea);
    ctx.fillStyle = COLORES.cuerpo; ctx.strokeStyle = COLORES.sombra; ctx.lineWidth = 3;
    [-1, 1].forEach(l => { ctx.beginPath(); ctx.ellipse(l * u * 1.05, -u * 0.95, u * 0.34, u * 0.5, l * 0.35, 0, 6.2832); ctx.fill(); ctx.stroke(); });
    ctx.beginPath(); ctx.ellipse(0, 0, u * 1.25, u * 1.1, 0, 0, 6.2832); ctx.fill(); ctx.stroke();
    ctx.fillStyle = COLORES.luz; ctx.beginPath(); ctx.ellipse(0, u * 0.45, u * 0.75, u * (0.45 + boca * 0.18), 0, 0, 6.2832); ctx.fill(); ctx.stroke();
    ctx.fillStyle = COLORES.tinta; ctx.beginPath(); ctx.ellipse(0, u * 0.2, u * 0.2, u * 0.13, 0, 0, 6.2832); ctx.fill();
    const parpadeo = Math.sin(t * 0.7) > 0.97 ? 0.1 : 1;
    [-1, 1].forEach(l => { ctx.beginPath(); ctx.ellipse(l * u * 0.5, -u * 0.25, u * 0.12, u * 0.12 * parpadeo, 0, 0, 6.2832); ctx.fill(); });
    ctx.restore();
    ctx.fillStyle = "#A39E90"; ctx.font = "13px system-ui, sans-serif"; ctx.textAlign = "center";
    // Encima del estado (bottom 48px) y de los botones Orbe/Bóxer (bottom 10px): abajo del todo se pisaban. Dos líneas por si la ventana es estrecha.
    const [l1, l2] = this.modo === "marcador" ? ["Marcador del bóxer: falta el modelo", "(ver LEEME.txt)"] : ["Modelo y three.js presentes:", "falta enchufar el cargador"];
    ctx.fillText(l1, cx, h - 96); ctx.fillText(l2, cx, h - 78);
    this.pedido = requestAnimationFrame(x => this.cuadro(x));
  }
}

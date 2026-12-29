// El orbe de Asia (forma base). Misma paleta y mismos estados que test/manual/visual/asia_orbe.html; sin librerías.
const PALETA = { nucleo: "#FFD54A", brillo: "#FFE89A", fragmentos: "#F6CA46", sombras: "#C29A24", fondo: "#0F0F0F", apagado: "#8C7E52" };
export const ESTADOS = {
  libre:      { etiqueta: "En reposo",   respira: 5.0, prof: 0.035, giro: 0.05, abre: 1.00, tiembla: 0.02, brillo: 0.55 },
  esperando:  { etiqueta: "Esperando «Oye Asia»", respira: 2.4, prof: 0.05, giro: 0.08, abre: 1.00, tiembla: 0.03, brillo: 0.65, pulso: true },
  escuchando: { etiqueta: "Escuchando",  respira: 3.0, prof: 0.03, giro: 0.12, abre: 1.05, tiembla: 0.05, brillo: 0.75, volumen: true },
  pensando:   { etiqueta: "Pensando",    respira: 1.6, prof: 0.03, giro: 0.55, abre: 0.95, tiembla: 0.04, brillo: 0.70, junta: true },
  hablando:   { etiqueta: "Hablando",    respira: 3.0, prof: 0.02, giro: 0.10, abre: 1.02, tiembla: 0.03, brillo: 0.80, voz: true },
  error:      { etiqueta: "Algo falló: vuelvo en un momento", respira: 6.0, prof: 0.01, giro: 0.02, abre: 1.10, tiembla: 0.01, brillo: 0.20, apaga: true },
};
const hex = h => { const n = parseInt(h.slice(1), 16); return [(n >> 16) & 255, (n >> 8) & 255, n & 255]; };
const mezcla = (a, b, t) => { const x = hex(a), y = hex(b); return x.map((v, i) => Math.round(v + (y[i] - v) * t)); };
const rgba = (c, a) => `rgba(${c[0]}, ${c[1]}, ${c[2]}, ${a})`;
const acerca = (a, b, r, dt) => a + (b - a) * (1 - Math.exp(-r * dt));

export class Orbe {
  constructor(lienzo) {
    this.lienzo = lienzo; this.ctx = lienzo.getContext("2d");
    this.estado = "libre"; this.desde = 0; this.nivel = 0; this.quieto = false; this.ancho = 0; this.alto = 0; this.escala = 1;
    this.s = { giro: 0.05, abre: 1, tiembla: 0.02, brillo: 0.55, nivel: 0, voz: 0, apaga: 0, junta: 0 };
    let semilla = 7; const azar = () => (semilla = (semilla * 16807) % 2147483647) / 2147483647;
    this.azar = azar; this.silabaFin = 0; this.silaba = 0;
    this.frag = Array.from({ length: 42 }, (_, i) => ({ orbita: 1.35 + azar() * 0.9, ang: azar() * Math.PI * 2,
      vel: (0.6 + azar() * 0.8) * (i % 2 ? 1 : -1), incl: 0.35 + azar() * 0.5, tam: 0.045 + azar() * 0.05, fase: azar() * Math.PI * 2, giro: azar() * Math.PI }));
    this.activo = false; this.ultimo = 0;
  }
  poner(estado) { if (ESTADOS[estado] && estado !== this.estado) { this.estado = estado; this.desde = performance.now() / 1000; } }
  tamano() {
    const r = this.lienzo.getBoundingClientRect(), k = window.devicePixelRatio || 1;
    this.ancho = r.width; this.alto = r.height; this.lienzo.width = Math.round(r.width * k); this.lienzo.height = Math.round(r.height * k);
    this.ctx.setTransform(k, 0, 0, k, 0, 0); this.escala = Math.min(r.width, r.height) * 0.16;
  }
  empezar() { this.activo = true; this.tamano(); this.ultimo = performance.now() / 1000; this.pedido = requestAnimationFrame(t => this.cuadro(t)); }
  parar() { this.activo = false; cancelAnimationFrame(this.pedido); }
  voz(ahora) {
    if (ahora > this.silabaFin) { const pausa = this.azar() < 0.18; this.silaba = pausa ? 0 : 0.45 + this.azar() * 0.55;
      this.silabaFin = ahora + (pausa ? 0.25 + this.azar() * 0.3 : 0.12 + this.azar() * 0.14); }
    return this.silaba;
  }
  cuadro(ms) {
    if (!this.activo) return;
    const ahora = ms / 1000, dt = Math.min(0.05, ahora - this.ultimo); this.ultimo = ahora;
    const e = ESTADOS[this.estado], s = this.s, quieto = this.quieto, t = ahora - this.desde;
    s.nivel = acerca(s.nivel, e.volumen ? this.nivel : 0, 12, dt);
    s.voz = acerca(s.voz, e.voz ? this.voz(ahora) * 0.9 : 0, 18, dt);
    s.giro = acerca(s.giro, e.giro, 3, dt);
    s.abre = acerca(s.abre, e.abre + (quieto ? 0 : s.nivel * 0.35), 6, dt);
    s.tiembla = acerca(s.tiembla, quieto ? 0 : e.tiembla + s.nivel * 0.12, 6, dt);
    s.apaga = acerca(s.apaga, e.apaga ? (t < 0.25 ? 1 : Math.max(0, 1 - (t - 0.25) / 1.6) * 0.7) : 0, 10, dt);
    s.brillo = acerca(s.brillo, e.brillo + s.voz * 0.25 + s.nivel * 0.15, 6, dt);
    s.junta = acerca(s.junta, e.junta && !quieto ? 0.5 - 0.5 * Math.cos(t * Math.PI * 2 / 1.8) : 0, 5, dt);
    if (e.apaga && t > 2.2) this.poner("libre");
    this.dibujar(ahora, e, quieto);
    this.pedido = requestAnimationFrame(x => this.cuadro(x));
  }
  dibujar(ahora, e, quieto) {
    const { ctx, s } = this, cx = this.ancho / 2, cy = this.alto / 2 - 14;
    ctx.fillStyle = PALETA.fondo; ctx.fillRect(0, 0, this.ancho, this.alto);
    const tt = quieto ? 0 : ahora;
    const radio = this.escala * (1 + (quieto ? 0 : Math.sin(tt * Math.PI * 2 / e.respira) * e.prof) + (quieto ? 0 : s.voz * 0.16) + (quieto ? 0 : s.nivel * 0.06));
    const nucleo = mezcla(PALETA.nucleo, PALETA.apagado, s.apaga), luz = mezcla(PALETA.brillo, PALETA.apagado, s.apaga);
    const frag = mezcla(PALETA.fragmentos, PALETA.apagado, s.apaga), borde = mezcla(PALETA.sombras, PALETA.apagado, s.apaga);
    const brillo = s.brillo * (1 - s.apaga * 0.8);
    const halo = ctx.createRadialGradient(cx, cy, radio * 0.4, cx, cy, radio * 3.2);
    halo.addColorStop(0, rgba(luz, 0.35 * brillo)); halo.addColorStop(0.45, rgba(nucleo, 0.12 * brillo)); halo.addColorStop(1, rgba(nucleo, 0));
    ctx.fillStyle = halo; ctx.beginPath(); ctx.arc(cx, cy, radio * 3.2, 0, 6.2832); ctx.fill();
    if (e.pulso) { const c = quieto ? 0.35 : ((ahora - this.desde) % 2.4) / 2.4; ctx.strokeStyle = rgba(luz, 0.45 * (1 - c)); ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(cx, cy, radio * (1.15 + c * 1.4), 0, 6.2832); ctx.stroke(); }
    const puestos = this.frag.map(f => this.poner_f(f, tt, cx, cy, radio));
    puestos.filter(p => p.z < 0).forEach(p => this.astilla(p, frag, borde, brillo));
    const cuerpo = ctx.createRadialGradient(cx - radio * 0.35, cy - radio * 0.4, radio * 0.1, cx, cy, radio);
    cuerpo.addColorStop(0, rgba(luz, 1)); cuerpo.addColorStop(0.55, rgba(nucleo, 1)); cuerpo.addColorStop(1, rgba(borde, 1));
    ctx.fillStyle = cuerpo; ctx.beginPath(); ctx.arc(cx, cy, radio, 0, 6.2832); ctx.fill();
    puestos.filter(p => p.z >= 0).forEach(p => this.astilla(p, frag, borde, brillo));
  }
  poner_f(f, t, cx, cy, radio) {
    const s = this.s, ang = f.ang + t * f.vel * s.giro * 2, orb = (f.orbita * s.abre + Math.sin(t * 1.3 + f.fase) * s.tiembla) * (1 - s.junta * 0.42);
    const x = Math.cos(ang) * orb, z = Math.sin(ang) * orb, y = z * f.incl * 0.55 + Math.sin(t * 0.7 + f.fase) * 0.05;
    return { x: cx + x * radio, y: cy + y * radio, z, tam: f.tam * radio * (1 + z * 0.12), giro: f.giro + t * f.vel * 0.6 };
  }
  astilla(p, color, borde, brillo) {
    const a = Math.min(1, (0.55 + 0.45 * Math.max(0, p.z / 2)) * (0.6 + brillo * 0.5)), ctx = this.ctx;
    ctx.save(); ctx.translate(p.x, p.y); ctx.rotate(p.giro); ctx.fillStyle = rgba(color, a); ctx.strokeStyle = rgba(borde, a); ctx.lineWidth = 1;
    ctx.fillRect(-p.tam / 2, -p.tam / 2, p.tam, p.tam); ctx.strokeRect(-p.tam / 2, -p.tam / 2, p.tam, p.tam); ctx.restore();
  }
}

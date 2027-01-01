// La boxer en 3D: three.js (vendor/) y el modelo animado (modelo/boxer.glb), todo de este mismo servicio, nada de internet.
// Estados de Asia -> animación; la boca y la cabeza siguen el volumen de la voz (evento «voz»). Si falta algo, lo dice.
import { ESTADOS } from "./orbe.js";

const CLIP = { libre: "reposo", esperando: "reposo", escuchando: "escuchar", pensando: "correr", buscando: "correr", hablando: "hablar", error: "reposo" };
// Por clip: hacia dónde mira la cámara, desde qué distancia y cuánto se gira la perra (3/4, o de lado al correr).
const PLANO = {
  reposo:   { mira: [0, 0.36, 0.08], dist: 2.45, giro: 0.42, alto: 0.28 },
  escuchar: { mira: [0, 0.50, 0.27], dist: 1.45, giro: 0.12, alto: 0.10 },
  hablar:   { mira: [0, 0.50, 0.27], dist: 1.35, giro: 0.22, alto: 0.08 },
  correr:   { mira: [0, 0.38, 0.00], dist: 2.55, giro: 1.25, alto: 0.30 },
  saltar:   { mira: [0, 0.48, 0.00], dist: 2.80, giro: 0.85, alto: 0.25 },
};
const CAPAS_PELO = 6, LARGO_PELO = 0.0045;

export class Boxer {
  constructor(lienzo) {
    this.lienzo = lienzo; this.estado = "libre"; this.quieto = false; this.activo = false; this.modo = "marcador";
    this.habla = null; this.boca = 0; this.salto = 0; this.cargando = null; this.capas = [];
  }

  poner(estado) { if (ESTADOS[estado] || CLIP[estado]) this.estado = estado; }

  // {t: ms de cuando empezó a sonar, paso: ms por tramo, niveles: [0..100]}. Sin niveles: se calló.
  voz(datos) {
    if (!datos || !Array.isArray(datos.niveles) || !datos.niveles.length || !(datos.paso > 0)) { this.habla = null; return; }
    const ahora = Date.now(), t = Math.abs(ahora - datos.t) < 3000 ? datos.t : ahora;     // desde otro aparato el reloj no vale
    this.habla = { t, paso: datos.paso, niveles: datos.niveles };
  }

  nivelVoz() {
    if (!this.habla) return null;
    const i = Math.max(0, Math.floor((Date.now() - this.habla.t) / this.habla.paso));
    if (i >= this.habla.niveles.length) { this.habla = null; return null; }
    return this.habla.niveles[i] / 100;
  }

  saltar() { if (this.modo === "3d" && !(this.salto > 0)) this.salto = this.acciones.saltar.getClip().duration; }

  tamano() {
    const r = this.lienzo3d && this.modo === "3d" ? this.lienzo3d.getBoundingClientRect() : this.lienzo.getBoundingClientRect();
    this.ancho = r.width; this.alto = r.height;
    if (this.modo === "3d" && r.width && r.height) {
      this.pintor.setSize(r.width, r.height, false); this.camara.aspect = r.width / r.height; this.camara.updateProjectionMatrix();
    }
  }

  async empezar() {
    this.activo = true;
    if (!this.cargando) this.cargando = this.cargar().catch(e => { console.warn("boxer 3D:", e); this.modo = "marcador"; });
    await this.cargando;
    if (!this.activo) return;                     // cambiaste de pantalla mientras cargaba
    if (this.modo !== "3d") { this.marcador(); return; }
    this.lienzo.hidden = true; this.lienzo3d.hidden = false; this.tamano(); this.antes = performance.now();
    cancelAnimationFrame(this.pedido); this.pedido = requestAnimationFrame(t => this.cuadro(t));
  }

  parar() {
    this.activo = false; cancelAnimationFrame(this.pedido);
    if (this.lienzo3d) { this.lienzo3d.hidden = true; this.lienzo.hidden = false; }
  }

  async cargar() {
    const THREE = await import("./vendor/three.module.js");
    const { GLTFLoader } = await import("./vendor/GLTFLoader.js");
    const gltf = await new GLTFLoader().loadAsync("/static/modelo/boxer.glb");
    this.THREE = THREE;
    const lienzo = document.createElement("canvas");
    lienzo.setAttribute("role", "img"); lienzo.setAttribute("aria-label", "Bóxer de Asia");
    lienzo.hidden = true;      // si cambiaste al orbe mientras cargaba, no lo tapa; empezar() lo muestra
    this.lienzo.after(lienzo); this.lienzo3d = lienzo;
    this.pintor = new THREE.WebGLRenderer({ canvas: lienzo, antialias: true });
    this.pintor.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
    this.escena = new THREE.Scene(); this.escena.background = new THREE.Color("#17130f");
    this.camara = new THREE.PerspectiveCamera(30, 1, 0.05, 20);
    this.escena.add(new THREE.HemisphereLight(0xfff3e2, 0x4a3a2c, 1.5));
    const principal = new THREE.DirectionalLight(0xfff0dc, 2.2); principal.position.set(1.2, 2.2, 2.0); this.escena.add(principal);
    const contra = new THREE.DirectionalLight(0xffd54a, 1.3); contra.position.set(-2.0, 1.4, -1.6); this.escena.add(contra);
    this.sombra = this.hacerSombra(); this.escena.add(this.sombra);

    this.perra = gltf.scene; this.escena.add(this.perra); this.perra.updateMatrixWorld(true);
    const huesos = {}, mallas = [];
    this.perra.traverse(o => { if (o.isBone) huesos[o.name] = o; if (o.isSkinnedMesh) mallas.push(o); });
    // El eje «de lado a lado» en las medidas de cada hueso, sacado en reposo: sobre él se abre la boca y se cabecea.
    this.huesos = {};
    for (const nombre of ["mandibula", "cabeza"]) {
      const h = huesos[nombre], eje = new THREE.Vector3(1, 0, 0).applyQuaternion(h.getWorldQuaternion(new THREE.Quaternion()).invert());
      this.huesos[nombre] = { h, eje: eje.normalize(), reposo: h.quaternion.clone(), antes: new THREE.Quaternion() };
    }
    for (const m of mallas) {
      m.frustumCulled = false;
      if (m.material.name === "Boxer_pelo") this.ponerPelo(m);
    }
    this.mezclador = new THREE.AnimationMixer(this.perra);
    this.acciones = Object.fromEntries(gltf.animations.map(c => [c.name, this.mezclador.clipAction(c)]));
    for (const nombre of Object.values(CLIP).concat("saltar")) if (!this.acciones[nombre]) throw new Error("falta la animación " + nombre);
    this.clip = "reposo"; this.acciones.reposo.play();
    const p = PLANO.reposo;
    this.mira = new THREE.Vector3(...p.mira); this.dist = p.dist; this.giro = p.giro; this.altura = p.alto;
    this.modo = "3d";
    new ResizeObserver(() => { if (this.activo) this.tamano(); }).observe(lienzo);
  }

  // Pelo corto en «capas»: copias de la malla un pelo más afuera cada una, agujereadas al azar.
  ponerPelo(malla) {
    const { THREE } = this;
    const grano = base => {
      const m = base.clone(); const capa = m.userData.capa;
      m.onBeforeCompile = s => {
        s.uniforms.capa = { value: capa };
        s.vertexShader = s.vertexShader.replace("#include <common>", "#include <common>\nvarying vec3 vSitio;\nuniform float capa;")
          .replace("#include <begin_vertex>", `#include <begin_vertex>\nvSitio = position;\ntransformed += normal * capa * ${LARGO_PELO.toFixed(4)};`);
        s.fragmentShader = s.fragmentShader.replace("#include <common>", `#include <common>
varying vec3 vSitio;
uniform float capa;
float azar(vec3 p) { p = fract(p * 0.3183099 + vec3(0.71, 0.113, 0.419)); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }`)
          .replace("#include <color_fragment>", `#include <color_fragment>
float hebra = azar(floor(vSitio * vec3(620.0, 380.0, 380.0)));
if (capa > 0.0 && hebra < capa) discard;
diffuseColor.rgb *= 0.90 + 0.20 * hebra + 0.06 * capa;`);
      };
      m.customProgramCacheKey = () => "pelo" + capa;
      return m;
    };
    malla.material.userData.capa = 0;
    const base = malla.material;
    malla.material = grano(base);
    for (let i = 1; i <= CAPAS_PELO; i++) {
      base.userData.capa = i / (CAPAS_PELO + 1);
      const capa = new THREE.SkinnedMesh(malla.geometry, grano(base));
      capa.position.copy(malla.position); capa.quaternion.copy(malla.quaternion); capa.scale.copy(malla.scale);
      capa.bind(malla.skeleton, malla.bindMatrix); capa.frustumCulled = false;
      malla.parent.add(capa); this.capas.push(capa);
    }
  }

  hacerSombra() {
    const { THREE } = this, c = document.createElement("canvas"); c.width = c.height = 128;
    const x = c.getContext("2d"), g = x.createRadialGradient(64, 64, 8, 64, 64, 64);
    g.addColorStop(0, "rgba(0,0,0,0.6)"); g.addColorStop(1, "rgba(0,0,0,0)"); x.fillStyle = g; x.fillRect(0, 0, 128, 128);
    const suelo = new THREE.Mesh(new THREE.PlaneGeometry(1.0, 1.0),
      new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(c), transparent: true, depthWrite: false }));
    suelo.rotation.x = -Math.PI / 2; suelo.position.y = 0.002;
    return suelo;
  }

  cuadro(ms) {
    if (!this.activo) return;
    const dt = Math.min(0.05, Math.max(0, (ms - this.antes) / 1000)); this.antes = ms;
    const nivel = this.nivelVoz();
    let nombre = nivel !== null ? "hablar" : CLIP[this.estado] || "reposo";
    if (this.salto > 0) { this.salto -= dt; if (this.salto > 0) nombre = "saltar"; }
    if (nombre !== this.clip) {
      const nueva = this.acciones[nombre];
      nueva.reset().setLoop(nombre === "saltar" ? this.THREE.LoopOnce : this.THREE.LoopRepeat, Infinity).play();
      nueva.clampWhenFinished = true; this.acciones[this.clip].crossFadeTo(nueva, 0.25, false); this.clip = nombre;
    }
    // Con movimiento reducido solo queda la boca.
    this.mezclador.update(this.quieto ? 0 : dt);

    // La voz manda en la boca y da un cabeceo; se aplica encima y se quita al pintar para no acumularse.
    this.boca += ((nivel || 0) - this.boca) * Math.min(1, dt * 28);
    const { mandibula, cabeza } = this.huesos;
    mandibula.antes.copy(mandibula.h.quaternion); cabeza.antes.copy(cabeza.h.quaternion);
    if (nivel !== null) {
      mandibula.h.quaternion.copy(mandibula.reposo).multiply(new this.THREE.Quaternion().setFromAxisAngle(mandibula.eje, -0.46 * this.boca));
      cabeza.h.quaternion.multiply(new this.THREE.Quaternion().setFromAxisAngle(cabeza.eje, 0.11 * this.boca));
    }

    const p = PLANO[this.quieto ? "reposo" : this.clip], k = this.quieto ? 1 : Math.min(1, dt * 3.5);
    this.mira.lerp(new this.THREE.Vector3(...p.mira), k);
    this.dist += (p.dist - this.dist) * k; this.giro += (p.giro - this.giro) * k; this.altura += (p.alto - this.altura) * k;
    // La perra se gira sobre sí misma; la cámara sigue el punto que mira (la cabeza queda adelante al girar).
    this.perra.rotation.y = Math.PI - this.giro;      // el modelo mira a -z; media vuelta lo pone de frente
    const mira = this.mira.clone().applyAxisAngle(new this.THREE.Vector3(0, 1, 0), -this.giro);
    const lejos = this.dist * Math.max(1, 0.95 / (this.camara.aspect || 1));     // ventana estrecha: más atrás
    this.camara.position.set(mira.x, mira.y + this.altura, mira.z + lejos);
    this.camara.lookAt(mira);
    this.pintor.render(this.escena, this.camara);
    mandibula.h.quaternion.copy(mandibula.antes); cabeza.h.quaternion.copy(cabeza.antes);
    this.vigilar(dt);
    this.pedido = requestAnimationFrame(x => this.cuadro(x));
  }

  // Si el equipo no da para el pelo (menos de ~22 cuadros por segundo un rato), se quita.
  vigilar(dt) {
    this.lentos = dt > 0.045 ? (this.lentos || 0) + 1 : 0;
    if (this.lentos > 60 && this.capas.length) { this.capas.forEach(c => c.removeFromParent()); this.capas = []; }
  }

  // Sin three.js, sin el modelo o sin WebGL: un aviso claro en el lienzo de siempre.
  marcador() {
    this.lienzo.hidden = false;
    const ctx = this.lienzo.getContext("2d"), r = this.lienzo.getBoundingClientRect(), k = window.devicePixelRatio || 1;
    this.lienzo.width = Math.round(r.width * k); this.lienzo.height = Math.round(r.height * k); ctx.setTransform(k, 0, 0, k, 0, 0);
    const w = r.width, h = r.height;
    ctx.fillStyle = "#0F0F0F"; ctx.fillRect(0, 0, w, h);
    ctx.fillStyle = "#A39E90"; ctx.font = "13px system-ui, sans-serif"; ctx.textAlign = "center";
    // Encima del estado (bottom 48px) y de los botones Orbe/Bóxer (bottom 10px).
    ctx.fillText("Marcador del bóxer: falta el modelo", w / 2, h - 96);
    ctx.fillText("(ver LEEME.txt) o esta ventana no tiene WebGL", w / 2, h - 78);
  }
}

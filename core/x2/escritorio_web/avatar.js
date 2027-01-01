// La ventana de la boxer sin Asia encendida: para verla y probar las animaciones (también para grabar video).
import { Boxer } from "/static/boxer.js";

const boxer = new Boxer(document.getElementById("lienzo"));
const botones = document.querySelectorAll("button[data-estado]");

// Un habla de mentira (sílabas) para ver la boca sin audio.
function silabas(segundos) {
  const niveles = [];
  for (let i = 0; i < segundos * 25; i++) niveles.push(Math.round(100 * Math.abs(Math.sin(i * 0.55)) * (0.55 + 0.45 * Math.abs(Math.sin(i * 0.17)))));
  return { t: Date.now(), paso: 40, niveles };
}

function elegir(estado) {
  if (estado === "saltar") { boxer.voz(null); boxer.poner("libre"); boxer.saltar(); }
  else if (estado === "hablando") { boxer.poner("libre"); boxer.voz(silabas(6)); }
  else { boxer.voz(null); boxer.poner(estado); }
  botones.forEach(b => b.setAttribute("aria-pressed", String(b.dataset.estado === estado)));
}

botones.forEach(b => b.addEventListener("click", () => elegir(b.dataset.estado)));
document.getElementById("lienzo").parentElement.addEventListener("click", e => { if (e.target.tagName === "CANVAS") boxer.saltar(); });
boxer.empezar().then(() => { const pedido = location.hash.slice(1); if (pedido) elegir(pedido); });

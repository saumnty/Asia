// Las pantallas de la app. Cada una pinta lo que manda GET /panel/<nombre> y sus botones llaman a app.actuar(…), que es
// POST /panel/<nombre>. Las reglas (qué se puede y qué no) viven en core/x2/panel.py, no aquí. Todo texto va con textContent.
export const TITULOS = {
  agenda: "Agenda y avisos", permisos: "Permisos", codigo: "Modo código", memoria: "Memoria",
  modelos: "Modelos y gasto", dispositivos: "Dispositivos", ajustes: "Ajustes",
};

// e("div", {class:"x"}, "texto", hijo): crea un elemento; los textos entran como texto.
function e(etiqueta, props = {}, ...hijos) {
  const n = document.createElement(etiqueta);
  for (const [k, v] of Object.entries(props)) {
    if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else if (v === true) n.setAttribute(k, "");
    else if (v !== false && v != null) n.setAttribute(k, v);
  }
  n.append(...hijos.filter(h => h != null && h !== false));
  return n;
}
const boton = (texto, alPulsar, clase) => e("button", { type: "button", class: clase, onclick: alPulsar }, texto);
const tarjeta = (titulo, ...hijos) => e("section", { class: "tarjeta" }, e("h2", {}, titulo), ...hijos);
const vacio = texto => e("p", { class: "tenue" }, texto);
const lista = (elementos, fila, siNada) => elementos.length ? e("ul", { class: "lista" }, ...elementos.map(x => e("li", {}, ...fila(x)))) : vacio(siNada);
const doble = (principal, secundario) => e("div", { class: "doble" }, e("span", {}, principal), e("small", {}, secundario));
const formulario = (etiqueta, texto, alEnviar) => {
  const campo = e("input", { maxlength: 300, "aria-label": etiqueta, placeholder: etiqueta });
  const enviar = async ev => {
    ev.preventDefault();
    const v = campo.value; if (!v.trim()) return;
    campo.value = "";
    if (!await alEnviar(v)) { const c = document.querySelector(`#contenido input[aria-label="${etiqueta}"]`); if (c) c.value = v; }   // no se pierde lo escrito
  };
  return e("form", { autocomplete: "off", onsubmit: enviar }, campo, e("button", { type: "submit" }, texto));
};
const interruptor = (nombre, valor, alCambiar, fijo = false) => {
  const c = e("input", { type: "checkbox", checked: valor, disabled: fijo, onchange: ev => alCambiar(ev.target.checked) });
  return e("label", { class: "interruptor" }, c, e("span", {}, nombre));
};

const PANTALLAS = {
  agenda(d, app) {
    const hacer = (accion, id, valor) => app.actuar("agenda", accion, id, valor);
    return [
      app.vivos.length ? tarjeta("Avisos de esta sesión", e("p", { class: "tenue" }, "Estos sí son reales."), lista(app.vivos, t => [t], "")) : null,
      tarjeta("Próximos", lista(d.eventos, x => [doble(x.titulo, x.cuando + " · " + x.lugar)], "No tienes nada en la agenda.")),
      tarjeta("Avisos", lista(d.avisos, x => [doble(x.texto, x.cuando), boton("Descartar", () => hacer("descartar", x.id))], "No hay avisos.")),
      tarjeta("Pendientes",
        lista(d.pendientes, x => [interruptor(x.texto, x.hecho, v => hacer("marcar", x.id, v))], "No tienes pendientes."),
        formulario("Nuevo pendiente", "Agregar", v => hacer("agregar", "", v))),
    ];
  },

  permisos(d, app) {
    const selector = r => e("select", { "aria-label": "Decisión para: " + r.nombre, onchange: ev => app.actuar("permisos", "decidir", r.id, ev.target.value) },
      ...["permitir", "preguntar", "negar"].map(o => e("option", { value: o, selected: o === r.decision, disabled: o === "permitir" && r.fija }, o[0].toUpperCase() + o.slice(1))));
    return [
      tarjeta("Modo actual", e("p", {}, "Modo " + d.modo + ".")),
      tarjeta("Qué puede hacer Asia", lista(d.reglas, r => [doble(r.nombre, r.fija ? "Siempre te va a preguntar (o lo niegas)." : "Tú decides."), selector(r)], "Sin reglas.")),
      tarjeta("Actividad reciente", lista(d.recientes, x => [doble(x.que, x.cuando + " · " + x.resultado)], "Sin actividad.")),
    ];
  },

  codigo(d, app) {
    const hacer = (accion, id, valor) => app.actuar("codigo", accion, id, valor);
    const linea = l => e("span", { class: l.startsWith("+") ? "mas" : l.startsWith("-") ? "menos" : "" }, l + "\n");
    return [
      tarjeta("Sesión", doble(d.repo, "Rama " + d.rama + " · " + d.sesion)),
      tarjeta("Cambios propuestos", lista(d.cambios, c => [
        e("div", { class: "cambio" }, doble(c.archivo, c.estado), e("pre", {}, ...c.diff.split("\n").map(linea)),
          c.estado === "pendiente" ? e("div", { class: "botones" }, boton("Aprobar", () => hacer("aprobar", c.id), "principal"), boton("Rechazar", () => hacer("rechazar", c.id))) : null),
      ], "No hay cambios por revisar.")),
      tarjeta("Conversación de la sesión", lista(d.bitacora, x => [doble(x.texto, x.quien === "asia" ? "Asia" : "Tú")], "Aún no hay mensajes."),
        formulario("Dile a Asia qué cambiar", "Enviar", v => hacer("instruccion", "", v))),
    ];
  },

  memoria(d, app) {
    const zona = e("div");
    const campo = e("input", { type: "search", "aria-label": "Buscar en la memoria", placeholder: "Buscar en la memoria", oninput: () => llenar() });
    function llenar() {
      const busca = campo.value.trim().toLowerCase();
      const visibles = d.recuerdos.filter(r => (r.texto + " " + r.tipo).toLowerCase().includes(busca));
      zona.replaceChildren(lista(visibles, r => [doble(r.texto, r.tipo + " · " + r.cuando),
        boton("Olvidar", () => { if (confirm((app.ejemplo ? "(Ejemplo) " : "") + "¿Olvido esto?\n\n" + r.texto)) app.actuar("memoria", "olvidar", r.id); })],
        busca ? "Nada coincide con tu búsqueda." : "Todavía no recuerdo nada."));
    }
    llenar();
    return [tarjeta("Lo que recuerdo de ti", campo, zona)];
  },

  modelos(d, app) {
    const gastado = d.gasto.reduce((s, g) => s + g.usd, 0);
    const tope = e("input", { type: "number", min: 0, max: 1000, step: "0.5", value: d.tope, "aria-label": "Tope de gasto del mes en dólares" });
    const hayTope = typeof d.tope === "number";
    return [
      tarjeta("Modelos", lista(d.modelos, x => [doble(x.nombre, x.donde + " · " + x.nota),
        x.activo ? e("span", { class: "etiqueta" }, "En uso") : d.solo_lectura ? null : boton("Usar", () => app.actuar("modelos", "usar", x.id))], "No hay modelos.")),
      tarjeta("Gasto del mes",
        e("p", { class: "cifra" }, "US$" + gastado.toFixed(2) + (hayTope ? " de US$" + d.tope.toFixed(2) : " (sin tope configurado)")),
        hayTope ? e("progress", { max: d.tope || 1, value: d.tope ? Math.min(gastado, d.tope) : 1, "aria-label": "Parte del tope ya gastada" }) : null,
        e("table", {}, e("thead", {}, e("tr", {}, ...["Proveedor", "Llamadas", "Gasto"].map(t => e("th", {}, t)))),
          e("tbody", {}, ...d.gasto.map(g => e("tr", {}, e("td", {}, g.nombre), e("td", {}, String(g.llamadas)), e("td", {}, "US$" + g.usd.toFixed(2)))))),
        ...(d.notas || []).map(vacio),
        d.solo_lectura ? vacio("El modelo y el tope se cambian en tu settings.json: desde aquí solo se ven.")
          : e("form", { onsubmit: ev => { ev.preventDefault(); if (tope.value !== "") app.actuar("modelos", "tope", "", Number(tope.value)); } },
              tope, e("button", { type: "submit" }, "Cambiar tope"))),
    ];
  },

  dispositivos(d, app) {
    // Con datos reales pregunta Asia (el diálogo del «sí»); en el ejemplo basta la pregunta del navegador.
    const seguro = x => !app.ejemplo || confirm("(Ejemplo) ¿Quito " + x.nombre + "?");
    const quitar = x => x.accion === "olvidar"
      ? boton("Olvidar", () => { if (seguro(x)) app.actuar("dispositivos", "olvidar", x.id); })
      : boton(app.ejemplo ? "Quitar" : "Revocar", () => { if (seguro(x)) app.actuar("dispositivos", "revocar", x.id); });
    return [
      d.aviso ? e("p", { class: "tenue" }, "Aviso: " + d.aviso) : null,
      tarjeta("Tus aparatos", lista(d.dispositivos, x => [doble(x.nombre, x.tipo + " · " + x.estado + " · " + x.ultimo),
        x.propio ? null : quitar(x)], "No hay aparatos.")),
      d.pc ? tarjeta("Control de esta PC (/pc)",
        doble("Carpetas elegidas", d.pc.carpetas.join(", ") || "ninguna"), doble("Programas permitidos", d.pc.programas.join(", ") || "ninguno"),
        vacio("Se eligen en tu settings.json; desde aquí solo se ven.")) : null,
      tarjeta("Emparejar otro", vacio(app.ejemplo ? "Se hace en la terminal de Asia con /servidor codigo. Desde aquí no se empareja ni se revoca de verdad."
        : "Emparejar y autorizar se hacen en la terminal (/servidor codigo, /dispositivos autorizar). Desde aquí solo se quita acceso.")),
    ];
  },

  ajustes(d, app) {
    const forma = e("select", { "aria-label": "Forma de Asia", onchange: ev => app.local.elegirForma(ev.target.value) },
      e("option", { value: "orbe", selected: app.local.forma === "orbe" }, "Orbe"), e("option", { value: "boxer", selected: app.local.forma === "boxer" }, "Bóxer"));
    return [
      tarjeta("En esta app", e("p", { class: "tenue" }, "Estos sí funcionan."),
        e("label", { class: "campo" }, e("span", {}, "Forma de Asia"), forma),
        interruptor(app.local.loPideElSistema ? "Menos movimiento (lo pide tu sistema)" : "Menos movimiento", app.local.quieto,
          v => app.local.ponerQuieto(v), app.local.loPideElSistema)),
      tarjeta("De Asia", e("p", { class: "tenue" }, "De ejemplo: no cambian tu settings.json."),
        ...d.opciones.map(o => interruptor(o.nombre, o.valor, v => app.actuar("ajustes", "cambiar", o.id, v)))),
    ];
  },
};

// Lo que hay que saber antes de tocar nada en una pantalla de ejemplo (desaparece sola al conectarla).
const AVISOS_EJEMPLO = {
  permisos: "De ejemplo: esto no cambia tus permisos.", codigo: "De ejemplo: no se escribe ningún archivo.",
  memoria: "De ejemplo: no es tu memoria ni la cambia.", modelos: "De ejemplo: no cambia tu modelo ni tu tope de gasto.",
  agenda: "De ejemplo: no es tu agenda.",
};

export function pintar(nombre, datos, contenedor, app) {
  // Lo que estabas escribiendo (y el foco) sobrevive al volver a pintar.
  const campos = () => [...contenedor.querySelectorAll("input:not([type]), input[type=search]")];
  const antes = campos().map(c => [c.getAttribute("aria-label"), c.value, c === document.activeElement]);
  const nota = app.ejemplo && AVISOS_EJEMPLO[nombre] ? vacio(AVISOS_EJEMPLO[nombre]) : null;
  contenedor.replaceChildren(...[nota, ...PANTALLAS[nombre](datos, app)].filter(Boolean));
  for (const [etiqueta, valor, conFoco] of antes) {
    const c = campos().find(x => x.getAttribute("aria-label") === etiqueta);
    if (!c) continue;
    c.value = valor; c.dispatchEvent(new Event("input"));
    if (conFoco) c.focus();
  }
}

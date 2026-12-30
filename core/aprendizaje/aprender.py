"""Orquestador del autoaprendizaje: duda → consulta → búsqueda → descarga → verificación → almacén.

    aprendiz = Aprendiz(engine, buscador, descargador, almacen, modelo_consulta, modelo_extraccion, config)
    informe = aprendiz.investigar(duda, fragmentos)             # manual: devuelve la pregunta con la consulta exacta
    informe = aprendiz.investigar(duda, fragmentos, confirmado=True, ask=pregunta)

Todo va detrás de aprendizaje.activo (apagado por defecto). Nada sale sin pasar por la
barrera de la consulta (core/web/consulta.py) y cada petición de red pasa por el motor de
permisos y el libro de gastos (lo hacen BuscadorWeb y Descargador).

Modo autónomo (/aprender auto on, apagado por defecto): no pregunta cada vez. Lo implementa
con dos reglas de sesión en el motor de permisos (consultar y descargar de web libres), que
solo existen mientras está encendido: no se guardan, no abren nada de dinero (una regla libre
nunca paga: Brave sigue preguntando y, sin respuesta, no se usa) y el modo local sigue
negándolo todo. El presupuesto lo sigue mirando el libro de gastos.

B1.4 (decisión 10): esas reglas solo se crean tras un «sí en esta sesión» que el usuario responde
(por "texto" o "voz") a la pregunta que el motor de permisos deja pendiente (pedir_auto →
responder_auto, o auto(True, ask=…)). No basta aprendizaje.autonomo en la configuración (se ignora),
ni un «sí» a secas, ni «siempre» (no se guarda nada), ni una respuesta del modelo o de una
herramienta; sin nadie presente, sin ask o en modo local no se enciende. Las reglas valen para la
sesión del motor (engine.session): si cambia, o si otro Aprendiz toma el mismo motor, se quitan.
Las reglas PROHIBIDO del usuario siguen ganando (prohibido > libre).

Sin nadie presente y sin modo autónomo: se niega, queda en la bitácora de permisos y la duda
va a la cola (data/aprendizaje/cola.jsonl) para ofrecerla después.

Brain (B2) hace la oferta tras el "no lo encontré" de /buscar como pregunta del motor
(core/actions/comandos_2_0.py); falta en el chat sin respaldo.
"""
import hashlib
import json
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from core import diagnostico as registro
from core import paths
from core.aprendizaje.almacen import AUTONOMO, MANUAL
from core.aprendizaje.verificacion import verificar
from core.permissions.answers import SESION, parse_answer
from core.permissions.engine import ASKING, USER_VIAS
from core.permissions.rules import LIBRE, PREGUNTAR, RED, Request, Rule
from core.provenance import PUBLICA
from core.web.consulta import preparar_consulta

OFERTA = "No lo encuentro en la biblioteca. ¿Lo investigo en la web?"
REGLAS_AUTO = (
    Rule("aprender-auto-consultar", LIBRE, "web", "consultar", "*", "modo autónomo de aprendizaje (esta sesión)"),
    Rule("aprender-auto-descargar", LIBRE, "web", "descargar", "*", "modo autónomo de aprendizaje (esta sesión)"),
)
IDS_AUTO = {r.id for r in REGLAS_AUTO}
HERRAMIENTA_AUTO, ACCION_AUTO = "aprendizaje", "modo-autonomo"
NO_ENCIENDO = "No enciendo el modo autónomo."
SIN_CONTRASTAR = "una sola fuente: sin contrastar"


@dataclass
class Informe:
    ok: bool = False
    estado: str = ""                 # apagado | no-sale | pregunta | en-cola | sin-resultados | hecho
    mensaje: str = ""                # para el usuario
    consulta: str = ""               # la que salió (exacta)
    sha256: str = ""                 # su hash, para la bitácora
    aprendidos: list = field(default_factory=list)       # ids del almacén (pendientes o aprendidos)
    sin_verificar: list = field(default_factory=list)    # Hecho de confianza baja o en disputa
    hechos: list = field(default_factory=list)
    busqueda: object = None
    descargas: object = None
    diagnostico: list = field(default_factory=list)      # por página: propuestas del modelo y descartes del filtro
    homonimos: list = field(default_factory=list)        # [elegido, apartados…] si las páginas eran de varias personas
    segundos: float = 0.0


def ruta_cola() -> Path:
    return paths.DATA_DIR / "aprendizaje" / "cola.jsonl"


class Aprendiz:
    def __init__(self, engine, buscador, descargador, almacen, modelo_consulta=None, modelo_extraccion=None,
                 config=None, datos_personales=(), cola=None, reloj=datetime.now):
        self.engine, self.buscador, self.descargador, self.almacen = engine, buscador, descargador, almacen
        self.modelo_consulta, self.modelo_extraccion = modelo_consulta, modelo_extraccion
        self.config = dict(config or {})
        self.datos_personales = list(datos_personales)
        self.cola = Path(cola) if cola else ruta_cola()
        self.reloj = reloj
        self._sesion_auto = None         # engine.session en la que el usuario dijo «sí en esta sesión»
        self._pregunta_auto = None       # id de la pregunta pendiente en el motor
        # aprendizaje.autonomo en la configuración no enciende nada (B1.4), y un motor que ya traía las
        # reglas (de otro Aprendiz, de otra sesión o pasadas al crearlo con el mismo id) no las conserva.
        self._quitar_reglas()

    # ------------------------------------------------------------ interruptores

    def activo(self) -> bool:
        return bool(self.config.get("activo", False))

    def oferta(self) -> str:
        """Lo que se ofrece cuando la biblioteca no responde ("" si el aprendizaje está apagado)."""
        return OFERTA if self.activo() else ""

    @property
    def autonomo(self) -> bool:
        """Encendido solo en la sesión del motor en que se dijo que sí y con sus reglas puestas."""
        if self._sesion_auto is None:
            return False
        if self._sesion_auto != self.engine.session or not all(r in self.engine.rules for r in REGLAS_AUTO):
            self._apagar()
            return False
        return True

    def _quitar_reglas(self):
        self.engine.rules = [r for r in self.engine.rules
                             if r not in REGLAS_AUTO and not (r.id in IDS_AUTO and r.efecto == LIBRE)]

    def _apagar(self):
        self._sesion_auto = None
        self._quitar_reglas()

    def _solicitud_auto(self) -> Request:
        return Request(HERRAMIENTA_AUTO, ACCION_AUTO, "web", nivel=RED, etiquetas=frozenset({PUBLICA}),
                       detalle=self.pregunta_auto())

    def pregunta_auto(self) -> str:
        """La pregunta en claro: qué queda libre, con qué motores y topes, y que dura la sesión."""
        previstos = [m for m in self.buscador.previstos() if getattr(m, "red", True)]
        gratis = [m.titulo or m.nombre for m in previstos if not float(getattr(m, "costo_usd", 0) or 0)]
        pago = [m.titulo or m.nombre for m in previstos if float(getattr(m, "costo_usd", 0) or 0)]
        limites = getattr(getattr(self.buscador, "libro", None), "limites", None) or {}
        busquedas = limites.get("busquedas_dia") or self.config.get("busquedas_dia")
        topes = [f"hasta {busquedas} búsquedas al día" if busquedas else "sin tope de búsquedas al día",
                 f"{self.config.get('paginas_por_busqueda', 4)} páginas por búsqueda"]
        dinero = [f"{limites[k]:g} USD {t}" for k, t in (("usd_dia", "al día"), ("usd_mes", "al mes"))
                  if isinstance(limites.get(k), (int, float))]
        texto = ("¿Enciendo el modo autónomo del aprendizaje en esta sesión? Quedaría libre, sin preguntarte cada vez "
                 "y también mientras no estés, buscar en la web y descargar páginas públicas con "
                 f"{', '.join(gratis) or 'ningún motor gratuito'} ({', '.join(topes)}). ")
        texto += (f"Lo de pago ({', '.join(pago)}) no queda libre: cada consulta te sigue preguntando"
                  if pago else "Lo de pago no queda libre: te seguiría preguntando")
        texto += f", con el tope de gasto de {' y '.join(dinero)}. " if dinero else ", dentro del libro de gastos. "
        return texto + ("No sale nada de tu biblioteca ni de tu memoria y el modo local lo sigue negando. Dura hasta "
                        "cerrar la sesión y no se guarda. Para encenderlo responde «sí en esta sesión».")

    def pedir_auto(self) -> tuple:
        """Deja pendiente en el motor la pregunta del modo autónomo. (texto, True) si hay que preguntar
        (texto es la pregunta), o (motivo, False) si no se puede encender."""
        self._pregunta_auto = None

        if not self.activo():
            return "El aprendizaje está apagado (aprendizaje.activo): no enciendo el modo autónomo.", False
        if not self.engine.attended:
            return f"{NO_ENCIENDO} No hay nadie presente para decir que sí.", False

        decision = self.engine.check(self._solicitud_auto())

        if decision.efecto != PREGUNTAR:
            # Prohibido (modo local, una regla tuya) o libre por una regla o un permiso guardado: el
            # modo autónomo solo lo abre tu respuesta, nunca una regla.
            return f"{NO_ENCIENDO} ({decision.motivo or decision.regla})", False

        self._pregunta_auto = decision.id
        return self.pregunta_auto(), True

    def responder_auto(self, texto: str, via=None) -> str | None:
        """La respuesta del usuario a pedir_auto(). None si no había pregunta del modo autónomo."""
        id_, self._pregunta_auto = self._pregunta_auto, None

        if id_ is None:
            return None

        respuesta = parse_answer(texto) if via in USER_VIAS else None
        resultado = self.engine.answer(texto or "", via=str(via or ""), question_id=id_)
        # El «sí en esta sesión» no deja un permiso en el motor: cada encendido vuelve a preguntar.
        self.engine.grants = [g for g in self.engine.grants
                              if (g.herramienta, g.accion) != (HERRAMIENTA_AUTO, ACCION_AUTO)]

        if resultado is None or not resultado.permitido:
            return NO_ENCIENDO
        if respuesta is None or respuesta.alcance != SESION or respuesta.todo or respuesta.carpeta \
                or not self.engine.attended:
            return f"{NO_ENCIENDO} Solo lo enciendo si respondes «sí en esta sesión»."

        self._quitar_reglas()
        self.engine.rules.extend(REGLAS_AUTO)
        self._sesion_auto = self.engine.session
        return ("Modo autónomo encendido en esta sesión: investigo sin preguntar cada vez, dentro del presupuesto. "
                "Lo de pago sigue preguntando.")

    def auto(self, encendido: bool, ask=None) -> str:
        """Enciende o apaga el modo autónomo. Encender pregunta con ask(pregunta, detalle) → (texto, via)
        o None, como engine.authorize; sin ask no se enciende."""
        if not encendido:
            if self._pregunta_auto is not None:
                self.responder_auto("no", via=None)
            self._apagar()
            return "Modo autónomo apagado."

        texto, preguntar = self.pedir_auto()

        if not preguntar:
            return texto

        respuesta = None

        if ask is not None:
            # Como en engine.authorize: así la sesión de Brain sabe qué motor y qué pregunta esperan respuesta.
            token = ASKING.set((self.engine, self.engine.pending))
            try:
                respuesta = ask(texto, texto)
            finally:
                ASKING.reset(token)

        if not respuesta:
            self.responder_auto("", via=None)
            return f"{NO_ENCIENDO} Sin tu respuesta no lo enciendo."

        return self.responder_auto(*respuesta)

    # ------------------------------------------------------------ cola

    def encolar(self, duda: str):
        """La duda queda en la cola local para ofrecerla cuando haya alguien."""
        self.cola.parent.mkdir(parents=True, exist_ok=True)
        with open(self.cola, "a", encoding="utf-8") as f:
            f.write(json.dumps({"fecha": self.reloj().isoformat(timespec="seconds"), "duda": duda},
                               ensure_ascii=False) + "\n")

    def en_cola(self) -> list:
        if not self.cola.exists():
            return []
        return [json.loads(linea) for linea in self.cola.read_text(encoding="utf-8").splitlines() if linea.strip()]

    def vaciar_cola(self):
        if self.cola.exists():
            self.cola.unlink()

    # ------------------------------------------------------------ investigar

    def proponer(self, duda: str, fragmentos=None):
        """La Salida de la barrera: la consulta exacta que saldría y el mensaje para el usuario."""
        return preparar_consulta(duda, fragmentos, self.modelo_consulta, self.datos_personales,
                                 motores=self.buscador.nombres_previstos())

    def investigar(self, duda: str, fragmentos=None, confirmado: bool = False, ask=None) -> Informe:
        """Investiga la duda. En modo manual, sin confirmado=True devuelve la pregunta con la consulta exacta
        (estado "pregunta"); el sí del usuario es volver a llamar con confirmado=True."""
        inicio = time.monotonic()

        if not self.activo():
            return Informe(estado="apagado", mensaje="El aprendizaje desde la web está apagado.")

        salida = self.proponer(duda, fragmentos)

        if not salida.ok:
            registro.anotar("R24", "no_sale", motivo=salida.mensaje)
            return Informe(estado="no-sale", mensaje=salida.mensaje)

        consulta = salida.consulta
        base = {"consulta": consulta.texto, "sha256": consulta.sha256}

        if not self.engine.attended and not self.autonomo:
            self.encolar(duda)
            return Informe(estado="en-cola", mensaje="No hay nadie para preguntar: lo dejo en la cola.", **base)

        if not self.autonomo and not confirmado:
            return Informe(estado="pregunta", mensaje=salida.mensaje, **base)

        modo = AUTONOMO if self.autonomo else MANUAL
        busqueda = self.buscador.buscar(consulta, ask=None if self.autonomo and ask is None else ask)

        if not busqueda.resultados:
            motivos = "; ".join(f"{motor}: {motivo}" for motor, motivo in busqueda.negados + busqueda.errores)
            if not self.engine.attended:
                self.encolar(duda)
            registro.anotar("R24", "sin_resultados", consulta_sha256=consulta.sha256[:12], motivos=motivos)
            return Informe(estado="sin-resultados", mensaje=f"No encontré nada ({motivos or 'sin resultados'}).",
                           busqueda=busqueda, segundos=time.monotonic() - inicio, **base)

        descargas = self.descargador.descargar(busqueda.resultados, ask=ask)
        diagnostico, homonimos = [], []
        hechos = verificar(descargas.paginas, consulta.texto, self.modelo_extraccion, self.config,
                           diagnostico=diagnostico, homonimos=homonimos) if self.modelo_extraccion and descargas.paginas else []
        registro.anotar("R24", "verificado", consulta_sha256=consulta.sha256[:12], resultados=len(busqueda.resultados),
                        paginas=[p.url for p in descargas.paginas], hay_modelo=self.modelo_extraccion is not None,
                        apartados_por_homonimo=homonimos[1:], hechos=len(hechos))
        hechos = self.filtrar(hechos, ask)
        informe = Informe(ok=True, estado="hecho", hechos=hechos, busqueda=busqueda, descargas=descargas,
                          diagnostico=diagnostico, homonimos=homonimos, **base)

        for hecho in hechos:
            id_ = self.guardar_hecho(hecho, consulta.texto, modo, ask) if hecho.aprendible else None
            (informe.aprendidos if id_ else informe.sin_verificar).append(id_ or hecho)

        registro.anotar("R24", "resultado", tras_el_filtro=len(hechos), guardados=len(informe.aprendidos),
                        sin_guardar=[{"confianza": h.confianza, "aprendible": h.aprendible, "fuentes": h.fuentes, "url": h.url}
                                     for h in informe.sin_verificar])
        informe.mensaje = self._resumen(informe)
        informe.segundos = time.monotonic() - inicio
        return informe

    def filtrar(self, hechos: list, ask=None) -> list:
        """Gancho: lo que se propone tras verificar. Aquí, todo (2.x lo afina en core/x2/aprender_2x.py)."""
        return hechos

    def guardar_hecho(self, hecho, consulta: str, modo: str, ask=None):
        """Gancho: guarda un hecho aprendible. Devuelve su id o None."""
        return self.almacen.guardar(hecho, consulta, modo)

    def _resumen(self, informe: Informe) -> str:
        lineas = []
        solas = {h.url for h in informe.hechos if h.fuentes < 2}

        for id_ in informe.aprendidos:
            e = self.almacen.ver(id_)
            marca = "aprendido" if e["estado"] == "aprendido" else "pendiente de que lo aceptes"
            if e["url"] in solas:
                marca += ", " + SIN_CONTRASTAR
            lineas.append(f"- [{id_}] {e['afirmacion']} ({e['confianza']}, {marca}) — {e['url']}")

        if informe.sin_verificar:
            lineas.append("Esto encontré, no está verificado:")
            lineas += [f"- {h.afirmacion} ({h.confianza}{', ' + SIN_CONTRASTAR if h.fuentes < 2 else ''}) — {h.url}"
                       for h in informe.sin_verificar]

        texto = "\n".join(lineas) or "No encontré nada que pueda citar literalmente."

        if informe.homonimos:
            elegido, apartados = informe.homonimos[0], ", ".join(informe.homonimos[1:4])
            texto += (f"\nHay varias personas con ese nombre: me quedé con «{elegido}» y no mezclé {apartados}. "
                      "Si era otra, pregunta con el nombre completo.")

        return texto


def hash_consulta(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()

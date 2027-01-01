"""La casa de Asia: `/escritorio`, `/servidor` y `/forma` (solo con asia_2_x). La app es core/x2/escritorio_web y la sirve
el servicio local (core/x2/servidor.py) en 127.0.0.1; es su primer cliente y entra como cualquier dispositivo: con un
código de un solo uso que da la terminal. Nada se instala: se abre en una ventana propia (modo app de Edge o Chrome) o, si
no hay ninguno, en tu navegador.

El servicio responde con texto SIN herramientas (nunca ejecuta órdenes) y sin nadie que pueda decir «sí»: lo que el motor
preguntaría se niega. Revocar, emparejar y apagar solo se hacen aquí, en la terminal."""
import json
import threading
import time
from pathlib import Path

from core import atomic_write, diagnostico, paths
from core.model_selection import classify_domain, model_for
from core.x2 import comun
from core.x2 import equipos
from core.x2 import panel_real
from core.x2 import servidor as sv
from core.x2 import ventana_app
from core.x2.confirmar_app import Confirmador
from core.x2.panel import Panel
from core.x2.emparejar import Emparejador

WEB = Path(__file__).with_name("escritorio_web")
USO_SERVIDOR = ("Uso: /servidor · /servidor encender · /servidor apagar · /servidor codigo · /servidor dispositivos · "
                "/servidor revocar <id|todos>. La red local se activa en tu settings.json (\"servidor_2x\": {\"red_local\": true}).")
USO_FORMA = "Uso: /forma orbe · /forma boxer"
TOPE_CHAT = 1024    # tokens de respuesta en el chat de la app
_BUS = None         # el bus del servicio encendido (None: apagado); lo usan show_state y los avisos sin conocer a brain


class Activo:
    def __init__(self, servidor, hilo, emparejador, bus):
        self.servidor, self.hilo, self.emparejador, self.bus = servidor, hilo, emparejador, bus


def publicar_estado(estado, niveles=()):
    """Lo llama launcher.show_state: el orbe de la app sigue a la voz. Sin servicio, nada. Los niveles no se mandan."""
    if _BUS is not None:
        _BUS.publicar("estado", {"estado": str(estado)[:20]})


PASO_VOZ_MS = 40


def volumen_por_tramos(audio, frecuencia, paso_ms=PASO_VOZ_MS) -> list:
    """El volumen de un audio en tramos de paso_ms, de 0 a 100 (100: lo más fuerte de ese audio): mueve la boca."""
    import numpy as np

    muestras = np.asarray(audio, dtype="float32").reshape(-1)
    n = max(1, int(frecuencia * paso_ms / 1000))

    if not muestras.size or frecuencia <= 0:
        return []

    tramos = np.array([float(np.sqrt(np.mean(muestras[i:i + n] ** 2))) for i in range(0, muestras.size, n)])
    tope = float(np.percentile(tramos, 95))

    if tope <= 0:
        return [0] * len(tramos)

    return [int(min(100, round(100 * t / tope))) for t in tramos]


def publicar_voz(audio=None, frecuencia=0):
    """Lo llama el altavoz al empezar a sonar (y sin audio, al cortarlo): solo volúmenes, nunca el texto ni el sonido."""
    if _BUS is not None:
        niveles = [] if audio is None else volumen_por_tramos(audio, frecuencia)
        _BUS.publicar("voz", {"t": int(time.time() * 1000), "paso": PASO_VOZ_MS, "niveles": niveles})


def publicar_avisos(textos):
    """Los avisos de Duet a los dispositivos emparejados (solo el texto corto del aviso)."""
    if _BUS is not None:
        for texto in textos or ():
            _BUS.publicar("aviso", {"texto": " ".join(str(texto).split())[:300]})


def leer_forma(ruta=None) -> str:
    try:
        forma = json.loads(Path(ruta or paths.DESKTOP_FORM_FILE).read_text(encoding="utf-8")).get("forma")
    except (OSError, ValueError, AttributeError):
        return "orbe"

    return forma if forma in sv.FORMAS else "orbe"


def guardar_forma(forma, ruta=None):
    ruta = Path(ruta or paths.DESKTOP_FORM_FILE)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    atomic_write.write_json_atomic(ruta, {"forma": forma})


def _activo(brain):
    return getattr(brain, "servidor_activo_2x", None)


def responder_app(brain, texto) -> str:
    """La respuesta del chat de la app: solo tu modelo local, el de tu chat según el tema (no el de código para todo, que
    tarda minutos en cargar y contestar), sin herramientas, sin subir de nivel y sin nadie que pueda decir «sí»."""
    from core import confidential
    from core.x2 import niveles

    if (aviso := niveles._es_un_cifrado(texto)):
        diagnostico.anotar("L15", "sin_modelo", settings=brain.settings, motivo="cifrado")
        return aviso

    if confidential.ollama_is_external(brain.settings):
        diagnostico.anotar("L15", "sin_modelo", settings=brain.settings, motivo="ollama_host externo")
        return "Tu ollama_host no es esta máquina: el chat de la app solo usa tu modelo local."

    local = getattr(brain, "chat_local_2x", None)

    if local is None:
        from core.maraton.modelo import ChatLocal, ModeloNoLocal

        try:
            local = ChatLocal(brain.settings, modelo=model_for(brain.settings, classify_domain(texto)), max_tokens=TOPE_CHAT)
        except ModeloNoLocal as error:
            diagnostico.anotar("L15", "sin_modelo", settings=brain.settings, motivo=str(error))
            return str(error)

    diagnostico.anotar("L15", "modelo", settings=brain.settings, modelo=getattr(local, "modelo", None),
                       tema=classify_domain(texto), tope_tokens=TOPE_CHAT)

    try:
        cruda = local(texto)
        limpia = niveles._limpio(cruda)
        diagnostico.anotar("L15", "modelo_contesto", settings=brain.settings, largo_crudo=len(str(cruda or "")),
                           largo_limpio=len(limpia), uso=getattr(local, "uso", None))
        return limpia
    except Exception as error:                              # Ollama apagado, sin el modelo, sin memoria...
        diagnostico.anotar("L15", "excepcion", settings=brain.settings, error=diagnostico.excepcion(error))
        return (f"Tu modelo local no pudo contestar ({type(error).__name__}). Revisa que Ollama esté abierto y prueba lo "
                "mismo en la terminal.")


def encender(brain, engine, ask, pregunta=None) -> str:
    """"" si queda encendido (o ya lo estaba); si no, el motivo."""
    global _BUS

    if _activo(brain):
        return ""

    datos = getattr(brain, "dir_servidor_2x", None)         # las pruebas lo apuntan a una carpeta temporal
    ruta = Path(datos) if datos else None
    emparejador = Emparejador(ruta / "dispositivos.json" if ruta else None, log=ruta / "servidor.jsonl" if ruta else None)
    bus = sv.Bus()

    def preguntar(texto):
        return responder_app(brain, texto)

    def vigente():
        return comun.motor_vigente(brain, engine)

    servidor, motivo = sv.encender(
        brain.settings, engine, ask, preguntar=preguntar, ruta_token=ruta / "token.key" if ruta else None,
        fabrica=getattr(brain, "fabrica_servidor_2x", sv._Local), emparejador=emparejador, bus=bus, estatico=WEB,
        forma=leer_forma(ruta / "forma.json" if ruta else None),
        guardar_forma=lambda f: guardar_forma(f, ruta / "forma.json" if ruta else None),
        log=ruta / "servidor.jsonl" if ruta else None, pregunta=pregunta,
        panel=Panel(panel_real.fuentes(brain, emparejador),
                    Confirmador(brain.settings, vigente, log=ruta / "servidor.jsonl" if ruta else None)),
        agentes=lambda peticion: equipos.central_de(brain, engine).atender(peticion), vigente=vigente)

    if servidor is None:
        return motivo

    hilo = None

    if hasattr(servidor, "serve_forever"):
        hilo = threading.Thread(target=servidor.serve_forever, name="asia-servidor", daemon=True)
        hilo.start()

    brain.servidor_activo_2x = Activo(servidor, hilo, emparejador, bus)
    _BUS = bus
    return ""


def apagar(brain) -> str:
    global _BUS
    activo = _activo(brain)

    if not activo:
        return "El servicio ya está apagado."

    if hasattr(activo.servidor, "shutdown"):
        activo.servidor.shutdown()
        activo.servidor.server_close()

    brain.servidor_activo_2x = None
    _BUS = None
    return "Servicio apagado. Los dispositivos emparejados siguen en la lista (se revocan con /servidor revocar)."


def _direccion(activo):
    d = activo.servidor.direccion if hasattr(activo.servidor, "direccion") else activo.servidor.server_address
    return d[1], activo.servidor.servicio.red_local


def comando_servidor(brain, resto, engine, ask) -> str:
    partes = resto.split()
    accion = partes[0].lower() if partes else "estado"
    activo = _activo(brain)

    if accion == "encender" and len(partes) == 1:
        motivo = encender(brain, engine, ask)
        return motivo or "Servicio encendido (solo este equipo salvo que hayas activado la red local). /servidor codigo para emparejar."

    if accion == "apagar" and len(partes) == 1:
        return apagar(brain)

    if accion == "estado" and len(partes) <= 1:
        if not activo:
            return "El servicio está apagado. /servidor encender o /escritorio."

        puerto, red = _direccion(activo)
        n = sum(1 for d in activo.emparejador.listar() if not d["revocado"])
        return f"Servicio encendido en el puerto {puerto} ({'red local' if red else 'solo este equipo'}). Dispositivos emparejados: {n}."

    if accion in ("codigo", "dispositivos", "revocar") and not activo:
        return "El servicio está apagado: /servidor encender primero."

    if accion == "codigo" and len(partes) == 1:
        codigo = activo.emparejador.crear_codigo()
        return (f"Código de un solo uso: {codigo} (vale 5 minutos y anula el anterior). "
                "Tecléalo en el aparato que quieras emparejar.")

    if accion == "dispositivos" and len(partes) == 1:
        lista = activo.emparejador.listar()

        def cuando(t):
            return time.strftime("%d-%b %H:%M", time.localtime(t)) if t else "nunca"

        return "\n".join(["Dispositivos:", *[f"- {d['id']} · {sv_limpio(d['nombre'])} · {d['ip']} · último uso {cuando(d['ultimo_uso'])}"
                                              f"{' · REVOCADO' if d['revocado'] else ''}" for d in lista]]) if lista else "No hay dispositivos emparejados."

    if accion == "revocar" and len(partes) == 2:
        if partes[1].lower() == "todos":
            return f"Revocados: {activo.emparejador.revocar_todos()}."

        return "Revocado." if activo.emparejador.revocar(partes[1]) else "No hay un dispositivo activo con ese id."

    return USO_SERVIDOR


def sv_limpio(texto) -> str:
    return "".join(c for c in str(texto) if c.isprintable())[:40]


def comando_escritorio(brain, resto, engine, ask) -> str:
    """Enciende el servicio si hace falta, crea un código y abre la app en su ventana (o en el navegador) (el código va en el fragmento
    de la dirección: no viaja al servidor ni queda en sus registros)."""
    if resto.strip():
        return "Uso: /escritorio (abre la app de Asia en su ventana; forma: /forma orbe|boxer)."

    solo_aqui = " (solo este equipo)" if not sv.ajustes(brain.settings)["red_local"] else ""
    motivo = encender(brain, engine, ask, f"¿Abro la app de Asia{solo_aqui}?")

    if motivo:
        return f"No abro la app: {motivo}"

    activo = _activo(brain)
    puerto, _ = _direccion(activo)
    codigo = activo.emparejador.crear_codigo()
    url = f"http://127.0.0.1:{puerto}/#codigo={codigo}"
    abrir = getattr(brain, "abrir_navegador_2x", ventana_app.abrir)

    try:
        abierto = abrir(url)
    except Exception:
        abierto = False

    donde = "en su propia ventana" if abierto == "ventana" else "en tu navegador"
    return (f"Abrí la app {donde}." if abierto else f"No pude abrir el navegador: abre {url.split('#')[0]} y teclea el código.") + \
        f" Código de un solo uso: {codigo} (5 minutos). Si no está emparejado, la app te lo pide."


def comando_forma(brain, resto, engine, ask) -> str:
    forma = resto.strip().lower()

    if forma not in sv.FORMAS:
        return USO_FORMA

    activo = _activo(brain)
    datos = getattr(brain, "dir_servidor_2x", None)

    if activo:
        activo.servidor.servicio.cambiar_forma(forma)
    else:
        try:
            guardar_forma(forma, Path(datos) / "forma.json" if datos else None)
        except OSError as error:
            return f"No pude guardar la forma ({type(error).__name__})."

    return f"Forma de Asia: {forma}." + ("" if activo else " Se verá al abrir /escritorio.")

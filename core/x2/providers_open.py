"""2.x · registro de proveedores gratis (estilo OpenCode) y elección por jerarquía. Solo con asia_2_x; simulado por defecto.

- Cada proveedor: nombre, base_url, modelo, nivel y el NOMBRE de su variable de entorno. La clave sale solo del entorno
  (nunca del código, de settings ni de un archivo) y no aparece en ninguna salida: se muestra «clave: sí/no».
- Jerarquía (2x_DISENO.md, «Proveedores»): fácil = Ollama local; sencillo = nube gratis, solo para nada sensible;
  muy difícil = Claude Code (por delegación, con tu «sí»). Lo sensible o emocional nunca va a la nube gratis.
- Simulado: con el flag apagado, sin la variable de entorno o sin transporte, `completar` devuelve un texto de
  prueba y NO toca la red. El transporte lo pone quien llama (en pruebas, falso): aquí no hay sockets.
- Los nombres de modelo son ejemplos sin verificar contra el servicio: cámbialos en settings["proveedores_2x"]["modelos"].
"""
import re
from dataclasses import dataclass
from urllib.parse import urlparse

from core import flag_2x
from core.permissions import RED, Request
from core.secrets_filter import redact
from core.x2.comun import modo, puerta

LOCAL, GRATIS, CLAUDE = "local", "gratis", "claude"
FACIL, SENCILLO, MUY_DIFICIL = "facil", "sencillo", "muy_dificil"
ETIQUETAS_SENSIBLES = frozenset({"emocional", "secreto", "secretos", "salud", "reservado", "reunion", "memoria",
                                 "cifrado", "afecto", "archivo", "proyecto"})
NOMBRE_VARIABLE = re.compile(r"^[A-Z][A-Z0-9_]{2,63}$")
ESQUEMAS_LOCALES = {"localhost", "127.0.0.1", "::1"}


@dataclass(frozen=True)
class Proveedor:
    nombre: str
    base_url: str
    modelo: str
    nivel: str
    variable: str = ""          # nombre de la variable de entorno con la clave; "" = no necesita

    def __post_init__(self):
        url = urlparse(self.base_url)
        local = (url.hostname or "") in ESQUEMAS_LOCALES

        if self.nivel not in (LOCAL, GRATIS, CLAUDE):
            raise ValueError(f"nivel desconocido: {self.nivel}")

        if self.nivel == LOCAL and not local:
            raise ValueError("un proveedor local debe apuntar a esta máquina")

        if self.nivel == GRATIS and url.scheme != "https":
            raise ValueError("un proveedor en la nube va por https")

        if self.variable and not NOMBRE_VARIABLE.match(self.variable):
            raise ValueError("«variable» es el NOMBRE de la variable de entorno, no la clave")


REGISTRO = (
    Proveedor("ollama", "http://127.0.0.1:11434", "(el modelo de tu Ollama)", LOCAL),
    Proveedor("openrouter", "https://openrouter.ai/api/v1", "(un modelo :free, ejemplo)", GRATIS, "OPENROUTER_API_KEY"),
    Proveedor("groq", "https://api.groq.com/openai/v1", "(un modelo gratis, ejemplo)", GRATIS, "GROQ_API_KEY"),
    Proveedor("gemini", "https://generativelanguage.googleapis.com/v1beta", "(un modelo gratis, ejemplo)", GRATIS,
              "GEMINI_API_KEY"),
    Proveedor("claude_code", "https://claude.invalid/delegacion", "(tu plan, por /delegar)", CLAUDE),
)
NIVEL_DE = {FACIL: LOCAL, SENCILLO: GRATIS, MUY_DIFICIL: CLAUDE}


@dataclass
class Eleccion:
    proveedor: Proveedor | None
    simulado: bool
    motivo: str
    necesita_si: bool = False       # lo que sale de esta máquina pide tu «sí» antes de enviarse


def tiene_clave(proveedor: Proveedor, entorno) -> bool:
    return not proveedor.variable or bool((entorno.get(proveedor.variable) or "").strip())


def _etiquetas(etiquetas) -> frozenset:
    return frozenset(str(e).strip().lower() for e in (etiquetas or ()))


def _permitidos(settings) -> set | None:
    """Nombres que tú dejas usar en la nube gratis (settings["proveedores_2x"]["gratis"]); None = todos los del registro."""
    config = settings.get("proveedores_2x") if hasattr(settings, "get") else None
    lista = config.get("gratis") if isinstance(config, dict) else None
    return {str(n).lower() for n in lista} if isinstance(lista, list) else None


def elegir(settings, dificultad, etiquetas=(), entorno=None, registro=REGISTRO) -> Eleccion:
    """El proveedor para una tarea. Lo sensible se queda en local (o, si es muy difícil, va a Claude con tu «sí»);
    sin flag o sin clave, simulado. Una dificultad desconocida cuenta como fácil."""
    entorno = {} if entorno is None else entorno
    local = next(p for p in registro if p.nivel == LOCAL)

    if not flag_2x.activo(settings):
        return Eleccion(local, True, "asia_2_x apagado: simulado, sin red")

    nivel = NIVEL_DE.get(dificultad, LOCAL)

    if modo(settings) == "local":
        return Eleccion(local, False, "modo local: nada sale de esta máquina")

    sensible = bool(_etiquetas(etiquetas) & ETIQUETAS_SENSIBLES)

    if nivel == GRATIS and sensible:
        return Eleccion(local, False, "es delicado: nunca va a la nube gratis, se queda en local")

    if nivel == CLAUDE:
        claude = next(p for p in registro if p.nivel == CLAUDE)
        return Eleccion(claude, True, "muy difícil: Claude Code por delegación; sin cliente conectado, simulado",
                        necesita_si=True)

    if nivel == GRATIS:
        permitidos = _permitidos(settings)
        for p in registro:
            if p.nivel == GRATIS and (permitidos is None or p.nombre in permitidos) and tiene_clave(p, entorno):
                return Eleccion(p, False, f"nube gratis: {p.nombre}", necesita_si=True)

        return Eleccion(local, True, "sin clave en el entorno para ningún proveedor gratis: simulado, sin red")

    return Eleccion(local, False, "fácil: Ollama local")


@dataclass
class Respuesta:
    texto: str
    proveedor: str
    simulado: bool
    modelo: str = ""        # el modelo que de verdad respondió (lo dice el servicio), "" si no se sabe
    enviado: bool = False   # True solo si algo salió de esta máquina y volvió una respuesta; un «no enviado» NO es un simulacro


def completar(settings, engine, mensajes, dificultad, etiquetas=(), ask=None, transporte=None, entorno=None,
              registro=REGISTRO) -> Respuesta:
    """Recalcula la elección aquí (no acepta una de fuera), pide tu «sí» por el motor si sale de esta máquina, y envía solo si
    hay transporte; si no, texto simulado sin red. En modo local nada sale. Lo que sale pasa por el filtro de secretos y el
    error nunca lleva la clave."""
    entorno = {} if entorno is None else entorno
    eleccion = elegir(settings, dificultad, etiquetas, entorno, registro)
    p = eleccion.proveedor

    if p is None or eleccion.simulado or transporte is None or p.nivel == CLAUDE or not flag_2x.activo(settings):
        nombre = p.nombre if p else "-"
        return Respuesta(f"[simulado:{nombre}] sin red", nombre, True)

    if p.nivel != LOCAL:
        paso = puerta(settings, engine, Request("proveedor:" + p.nombre, "enviar", p.nombre, nivel=RED, origen="asia",
                                                 pregunta=f"¿Envío esto a {p.nombre} (nube gratis)?",
                                                 detalle=redact(" ".join(str(m.get("content", "")) for m in mensajes))[0][:1500]),
                      ask, red=True)

        if not paso:
            return Respuesta("No enviado: " + (paso.motivo or "sin tu «sí»"), p.nombre, True)

    enviados = [{**m, "content": redact(str(m.get("content", "")))[0]} for m in mensajes]
    clave = (entorno.get(p.variable) or "").strip() if p.variable else ""

    try:
        texto = transporte(p, enviados, clave)
    except Exception as error:
        mensaje = f"{type(error).__name__}: {error}"
        raise RuntimeError(mensaje.replace(clave, "***") if clave else mensaje) from None

    return Respuesta(str(texto), p.nombre, False)


def listar(settings, entorno=None, registro=REGISTRO) -> str:
    entorno = {} if entorno is None else entorno
    eleccion = elegir(settings, SENCILLO, (), entorno, registro)
    lineas = ["Proveedores (2.x):"]

    for p in registro:
        clave = "no necesita clave" if not p.variable else \
            f"clave: {'sí' if tiene_clave(p, entorno) else 'no'} ({p.variable})"
        lineas.append(f"- {p.nombre} · {p.nivel} · {p.base_url} · {p.modelo} · {clave}")

    activo = eleccion.proveedor.nombre if eleccion.proveedor else "-"
    lineas.append(f"Activo para tareas sencillas: {activo}" + (" (simulado)" if eleccion.simulado else ""))
    from core.x2 import openrouter_real

    lineas.append(openrouter_real.resumen(settings))
    from core.x2 import contador_claude

    lineas.append(contador_claude.resumen(settings))
    lineas.append("Fácil → Ollama local · sencillo → nube gratis (nada sensible) · muy difícil → Claude Code (con tu «sí»).")
    return "\n".join(lineas)


def comando_proveedores(brain, resto, engine, ask) -> str:
    import os

    return listar(brain.settings, os.environ)

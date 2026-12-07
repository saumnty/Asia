"""Lo de core/x2 conectado a Brain, solo con asia_2_x.

Proveedores: al aprender de la web, el modelo local de siempre sigue primero; Gemini entra de respaldo SOLO si lo
pides en tu settings.json ("proveedores_2x": {"externos": ["gemini"]}), con el tope de 5 USD/mes y preguntando cada
envío. Sin esa clave no cambia nada. /m no se engancha: el código no sale de esta máquina (core/maraton/modelo.py).
"""
from providers.capa import GeminiAdaptador, Proveedor, RegistroGastos

from core import flag_2x
from core.gastos.libro import LibroGastos
from core.x2 import proveedores as pv

CLAVE = "proveedores_2x"
EXTERNOS = {"gemini": GeminiAdaptador}
TOKENS_EXTRACCION = 1024
SEGUNDOS = 600          # un 7B en frío puede tardar: que la lentitud local no mande fuera


class LocalExtraccion(Proveedor):
    """El modelo de código en tu Ollama, el mismo que sin la capa."""
    nombre, local = "ollama", True

    def __init__(self, chat):
        self.chat = chat

    def completar(self, mensajes, **opciones) -> str:
        return self.chat(mensajes[-1]["content"])


def externos_pedidos(settings) -> list:
    config = settings.get(CLAVE) if flag_2x.activo(settings) else None
    pedidos = config.get("externos") if isinstance(config, dict) else None
    return [n for n in pedidos if n in EXTERNOS] if isinstance(pedidos, list) else []


def proveedores(brain, engine, ask, externos=None, chat_local=None, registro=None) -> bool:
    """Engancha (o desengancha) la capa para la extracción de afirmaciones. True si quedó puesta.
    `externos`, `chat_local` y `registro` se inyectan en las pruebas."""
    if getattr(brain, "completador_2x", None) is not None:           # lo puesto antes, con otro motor o ajustes
        brain.extraction_chat_factory = None
        brain.completador_2x = None

    nombres = externos_pedidos(brain.settings)
    if not nombres or getattr(brain, "extraction_chat_factory", None) is not None:
        return False

    if chat_local is None:
        from core.maraton.modelo import ChatLocal, ModeloNoLocal

        try:
            chat_local = ChatLocal(brain.settings, max_tokens=TOKENS_EXTRACCION)
        except ModeloNoLocal:
            return False                                    # como sin la capa: no se aprende de las páginas

    externos = externos if externos is not None else [EXTERNOS[n]() for n in nombres]
    registro = registro or RegistroGastos(libro=LibroGastos.desde_config({"gastos": brain.settings.get("gastos")}))
    config = {"cadenas": {"general": ["ollama", *nombres]}, "timeout": SEGUNDOS}
    completador = pv.crear(brain.settings, engine, [LocalExtraccion(chat_local), *externos], config, registro)

    brain.extraction_chat_factory = lambda: pv.como_chat(completador, "general", pv.ETIQUETAS_APRENDIZAJE, ask)
    brain.completador_2x = completador
    return True

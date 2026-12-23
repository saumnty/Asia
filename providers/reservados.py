"""Modelos locales reservados al Laboratorio (S+, docs/planes/2x_DISENO.md, sección 25).

Un modelo «sin censura» (abliterated) solo puede usarlo `/laboratorio explicar`. Aunque alguien lo ponga como `ollama_model`, en
`models_by_domain`, en `intent_model` o con «usa el modelo …», la charla, M, el delegado, el aprendizaje y el modo confidencial se
niegan a cargarlo: `unload_others` (por donde pasa toda carga de un modelo en Ollama) llama a `comprobar` antes de tocar nada.
La excepción es un contexto (`para_laboratorio`) que solo abre el código del Laboratorio, en el hilo que lo llama.
"""
import contextlib
import contextvars

SUBCADENAS = ("abliterat", "uncensor", "huihui")
_laboratorio = contextvars.ContextVar("asia_laboratorio_modelo_reservado", default=False)


class ModeloReservado(RuntimeError):
    pass


def _nombre(texto) -> str:
    return str(texto or "").strip().lower().removesuffix(":latest")


def _base(nombre: str) -> str:
    """Sin registro ni etiqueta: «registry.ollama.ai/library/dolphin3:8b» y «dolphin3» son el mismo."""
    nombre = nombre.rsplit("/", 1)[-1] if nombre.startswith(("registry.", "hf.co/")) or nombre.count("/") > 1 else nombre
    return nombre.split(":", 1)[0]


def es_reservado(modelo, settings=None) -> bool:
    nombre = _nombre(modelo)
    if not nombre:
        return False
    if any(parte in nombre for parte in SUBCADENAS):
        return True
    config = settings.get("laboratorio_estatico") if hasattr(settings, "get") else None
    elegido = _nombre(config.get("modelo")) if isinstance(config, dict) else ""
    return bool(elegido) and _base(nombre) == _base(elegido)


@contextlib.contextmanager
def para_laboratorio():
    """Dentro de este bloque (y solo en este hilo) el modelo reservado puede cargarse. Lo abre el código del Laboratorio."""
    marca = _laboratorio.set(True)
    try:
        yield
    finally:
        _laboratorio.reset(marca)


def comprobar(modelo, settings=None) -> None:
    if es_reservado(modelo, settings) and not _laboratorio.get():
        raise ModeloReservado(f"{modelo} está reservado al Laboratorio (/laboratorio explicar): no lo uso para nada más.")

"""Lo que dejan los check_m en logs/checks/: éxito, tokens y tiempo por tarea, y cuántas veces se preguntó
por ejecutar el código de M. Sin prompts, respuestas ni contenido de archivos."""
import json
from datetime import datetime
from pathlib import Path

from core import paths
from core.permissions.engine import AGENT_CODE_MARK


def contar_preguntas(ask):
    """(ask que cuenta las preguntas de ejecutar código de M, contador {"pytest": n}). Sin ask, (None, …)."""
    contador = {"pytest": 0}

    if ask is None:
        return None, contador

    def contado(pregunta, detalle=""):
        if AGENT_CODE_MARK in pregunta:
            contador["pytest"] += 1
        return ask(pregunta, detalle)

    return contado, contador


def guardar(nombre: str, datos: dict, destino=None) -> Path:
    """Escribe datos como JSON en destino o en logs/checks/<nombre>_<fecha>.json."""
    ahora = datetime.now()
    ruta = Path(destino) if destino else Path(paths.CHECKS_DIR) / f"{nombre}_{ahora:%Y%m%d_%H%M%S}.json"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps({"fecha": ahora.isoformat(timespec="seconds"), **datos}, ensure_ascii=False,
                               indent=2), encoding="utf-8")
    return ruta

"""Diagnóstico local de los fallos que no se han podido reproducir: logs/diagnostico.jsonl (docs/DIAGNOSTICO.md).

    anotar("L15", "responde", modelo="qwen3:4b", largo=0)

Una línea JSON por punto de decisión. Solo escribe un archivo local que git ignora: nada sale a la red, nada de
aquí entra en un prompt y nada lo lee Asia. Los textos pasan por el filtro de secretos, pierden las rutas absolutas y
se recortan. Con el modo confidencial «local» no se anota nada. Nunca lanza ni cambia el comportamiento.
"""
import json
import os
import re
import threading
import traceback
from datetime import datetime
from pathlib import Path

from core import confidential, paths, secrets_filter

VARIABLE = "ASIA_DIAGNOSTICO"          # otra ruta para el archivo (lo usan las pruebas, también en subprocesos)
TOPE_ARCHIVO = 512 * 1024              # al pasarlo, el archivo pasa a .1 (se guarda solo una copia anterior)
TOPE_TEXTO = 1500
TOPE_LINEA = 8000
TOPE_LISTA = 30
PROFUNDIDAD = 4
# Lo que se mira antes de recortar: un secreto partido por el recorte final ya habría quedado tapado.
TOPE_REVISADO = 20_000
# Claves que el filtro de envíos no reconoce por su forma.
OTRAS_CLAVES = re.compile(r"\bBSA[A-Za-z0-9_\-]{20,}|\bnvapi-[A-Za-z0-9_\-]{8,}")
_candado = threading.Lock()


def archivo() -> Path:
    return Path(os.environ.get(VARIABLE) or paths.DIAGNOSTIC_FILE)


def texto(valor, tope: int = TOPE_TEXTO) -> str:
    """Un texto apto para el log: sin secretos ni rutas absolutas y recortado (con cuánto medía)."""
    entero = str(valor)
    limpio = secrets_filter.redact(entero[:TOPE_REVISADO])[0]
    limpio = confidential.redact_paths(OTRAS_CLAVES.sub("[SECRETO REDACTADO]", limpio))
    return limpio if len(limpio) <= tope and len(entero) <= TOPE_REVISADO else f"{limpio[:tope]}…[{len(entero)} caracteres]"


def _valor(valor, nivel=0):
    if valor is None or isinstance(valor, (bool, int)):
        return valor

    if isinstance(valor, float):
        return round(valor, 3)

    if isinstance(valor, str):
        return texto(valor)

    if nivel < PROFUNDIDAD and isinstance(valor, dict):
        return {texto(k, 80): _valor(v, nivel + 1) for k, v in list(valor.items())[:TOPE_LISTA]}

    if nivel < PROFUNDIDAD and isinstance(valor, (list, tuple, set, frozenset)):
        return [_valor(v, nivel + 1) for v in list(valor)[:TOPE_LISTA]]

    return texto(valor, 200)


def excepcion(error) -> dict:
    """Tipo, mensaje (tapado) y las últimas líneas de la traza (archivo:línea función, sin el código)."""
    try:
        pasos = traceback.extract_tb(error.__traceback__)[-6:]
        return {"tipo": type(error).__name__, "mensaje": texto(error, 300),
                "donde": [f"{Path(p.filename).name}:{p.lineno} {p.name}" for p in pasos]}
    except Exception:
        return {"tipo": type(error).__name__}


def _privado(settings) -> bool:
    if settings is None:
        from config.settings_manager import SettingsManager

        settings = SettingsManager()

    return confidential.current_mode(settings) == confidential.LOCAL_MODE


def anotar(fila: str, evento: str, /, settings=None, **datos) -> None:
    """Añade una línea. Ante cualquier problema no hace nada."""
    try:
        if _privado(settings):
            return

        linea = {"fecha": datetime.now().isoformat(timespec="milliseconds"), "pid": os.getpid(), "fila": fila,
                 "evento": evento, **{k: _valor(v) for k, v in datos.items()}}
        salida = json.dumps(linea, ensure_ascii=False)

        if len(salida) > TOPE_LINEA:
            salida = json.dumps({**{k: linea[k] for k in ("fecha", "pid", "fila", "evento")},
                                 "recortado": salida[:TOPE_LINEA]}, ensure_ascii=False)

        destino = archivo()

        with _candado:
            destino.parent.mkdir(parents=True, exist_ok=True)

            try:
                if destino.stat().st_size + len(salida) > TOPE_ARCHIVO:
                    os.replace(destino, destino.with_name(destino.name + ".1"))
            except FileNotFoundError:
                pass

            with open(destino, "a", encoding="utf-8", errors="replace") as f:
                f.write(salida + "\n")
    except Exception:
        pass

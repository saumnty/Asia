"""Bitácora de decisiones de permiso: logs/permisos.jsonl, una línea por decisión.

Campos de docs/DISENO_PERMISOS.md, sección 5. Nunca guarda contenido: el objetivo
va resumido (ruta relativa a la carpeta de trabajo o solo el nombre, comandos
recortados) y todo texto que se escribe pasa por el filtro de secretos. La de
envíos externos (logs/external_audit.jsonl) sigue aparte; las dos se enlazan por
el sha256 (core.audit.prompt_hash de lo enviado).
"""
import json
from datetime import datetime

from core import paths
from core.permissions.rules import LEVELS
from core.secrets_filter import redact

DEFAULT_SHOWN = 10
MAX_TARGET = 120
# Identificadores en hexadecimal: no se filtran (un falso positivo rompería el enlace entre bitácoras).
UNFILTERED = {"sha256", "sesion", "deshacer"}
OUTCOMES = ("permitir", "preguntar→si", "preguntar→no", "negar")


def clean_target(target: str) -> str:
    text, _ = redact(target or "")
    text = " ".join(text.split())
    return text if len(text) <= MAX_TARGET else text[:MAX_TARGET - 1] + "…"


def redacted(value):
    """El valor con los secretos redactados en cada texto (también dentro de listas y objetos)."""
    if isinstance(value, str):
        return redact(value)[0]
    if isinstance(value, dict):
        return {key: redacted(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [redacted(item) for item in value]
    return value


def log_decision(entry: dict, path=None) -> dict:
    path = path or paths.PERMISSIONS_AUDIT_FILE
    entry = {key: value if key in UNFILTERED else redacted(value) for key, value in entry.items()}
    entry = {"fecha": datetime.now().isoformat(timespec="seconds"), **entry}
    path.parent.mkdir(parents=True, exist_ok=True)

    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    return entry


def recent_entries(limit=DEFAULT_SHOWN, path=None) -> list[dict]:
    path = path or paths.PERMISSIONS_AUDIT_FILE

    if not path.exists():
        return []

    entries = []

    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue

        if isinstance(entry, dict):
            entries.append(entry)

    return entries[-limit:] if limit else entries


def entry_line(e: dict) -> str:
    params = e.get("parametros")
    target = (params.get("objetivo") if isinstance(params, dict) else None) or "—"
    scope = f" · {e['alcance']}" if e.get("alcance") else ""
    return (
        f"- {str(e.get('fecha', '?')).replace('T', ' ')} · {e.get('origen', '?')} · "
        f"{e.get('herramienta', '?')}/{e.get('accion', '?')} · {target} · "
        f"{e.get('nivel', '?')} · {e.get('decision', '?')} ({e.get('decidio', '?')}){scope}"
    )


def summary(limit=DEFAULT_SHOWN, path=None) -> str:
    entries = recent_entries(limit, path)

    if not entries:
        return "No hay decisiones de permiso registradas (logs/permisos.jsonl está vacía)."

    lines = [f"Últimas {len(entries)} decisiones de permiso (logs/permisos.jsonl):"]
    lines.extend(entry_line(e) for e in entries)
    return "\n".join(lines)


# ---------------------------------------------------------------- "qué has hecho hoy"

def today_entries(path=None, now=None) -> list[dict]:
    """Las decisiones de hoy (por la fecha local de cada línea), de la más vieja a la más nueva."""
    day = (now or datetime.now()).date().isoformat()
    return [e for e in recent_entries(0, path) if str(e.get("fecha", "")).startswith(day)]


def counts(entries, field, order) -> dict:
    """Cuántas hay de cada valor de field: primero los de order, luego el resto por nombre."""
    found = {}

    for e in entries:
        value = str(e.get(field) or "?")
        found[value] = found.get(value, 0) + 1

    names = [name for name in order if name in found] + sorted(set(found) - set(order))
    return {name: found[name] for name in names}


def today(limit=DEFAULT_SHOWN, path=None, now=None) -> dict:
    """Resumen de hoy: total, conteos por decisión y por nivel, y las últimas `limit` decisiones."""
    entries = today_entries(path, now)
    return {
        "total": len(entries),
        "por_decision": counts(entries, "decision", OUTCOMES),
        "por_nivel": counts(entries, "nivel", LEVELS),
        "ultimas": entries[-limit:] if limit else entries,
    }


def today_summary(limit=DEFAULT_SHOWN, path=None, now=None) -> str:
    """"Qué has hecho hoy": conteos por decisión y nivel y las últimas decisiones, sin contenido."""
    data = today(limit, path, now)

    if not data["total"]:
        return "Hoy no he decidido nada todavía: logs/permisos.jsonl no tiene decisiones de hoy."

    def listed(values):
        return " · ".join(f"{name} {count}" for name, count in values.items())

    lines = [
        f"Hoy llevo {data['total']} decisiones de permiso (logs/permisos.jsonl):",
        f"Por decisión: {listed(data['por_decision'])}.",
        f"Por nivel: {listed(data['por_nivel'])}.",
        f"Las últimas {len(data['ultimas'])}:",
    ]
    lines.extend(entry_line(e) for e in data["ultimas"])
    return "\n".join(lines)

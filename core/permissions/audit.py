"""Bitácora de decisiones de permiso: logs/permisos.jsonl, una línea por decisión.

Campos de docs/DISENO_PERMISOS.md, sección 5. Nunca guarda contenido: el objetivo
va resumido (ruta relativa a la carpeta de trabajo o solo el nombre, comandos
recortados) y pasa por el filtro de secretos. La de envíos externos
(logs/external_audit.jsonl) sigue aparte; las dos se enlazan por el sha256.
"""
import json
from datetime import datetime

from core import paths
from core.secrets_filter import redact

DEFAULT_SHOWN = 10
MAX_TARGET = 120


def clean_target(target: str) -> str:
    text, _ = redact(target or "")
    text = " ".join(text.split())
    return text if len(text) <= MAX_TARGET else text[:MAX_TARGET - 1] + "…"


def log_decision(entry: dict, path=None) -> dict:
    path = path or paths.PERMISSIONS_AUDIT_FILE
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
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            continue

    return entries[-limit:] if limit else entries


def summary(limit=DEFAULT_SHOWN, path=None) -> str:
    entries = recent_entries(limit, path)

    if not entries:
        return "No hay decisiones de permiso registradas (logs/permisos.jsonl está vacía)."

    lines = [f"Últimas {len(entries)} decisiones de permiso (logs/permisos.jsonl):"]

    for e in entries:
        target = e.get("parametros", {}).get("objetivo") or "—"
        scope = f" · {e['alcance']}" if e.get("alcance") else ""
        lines.append(
            f"- {e['fecha'].replace('T', ' ')} · {e['origen']} · {e['herramienta']}/{e['accion']} · {target} · "
            f"{e['nivel']} · {e['decision']} ({e['decidio']}){scope}"
        )

    return "\n".join(lines)

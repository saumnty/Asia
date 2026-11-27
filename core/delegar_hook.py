"""Hook PreToolUse de Asia para un Claude Code delegado (docs/DISENO_PERMISOS.md, 7.2 a 7.4).

Dos usos:

1. Como script, lo lanza Claude Code antes de cada herramienta (configurado por
   core.delegar.config_claude_code):  python -I delegar_hook.py <registro.jsonl>
   Lee el JSON del hook por stdin, NIEGA lo protegido (red, push, instalar, .env y claves, config/,
   memory/, logs/, data/, rutas fuera de la carpeta) y anota cada llamada en <registro.jsonl>
   (herramienta, objetivo resumido, negado, motivo; nunca contenido). Solo biblioteca estándar: corre
   con el entorno mínimo del delegado, sin importar nada de Asia.
2. Como módulo, Asia lee ese registro al terminar: `importar` lo pasa a logs/permisos.jsonl con
   origen "claude-code" y `texto_negados` arma la oferta de relanzar con lo negado.

SIN VERIFICAR (no se comprobó hoy contra Claude Code real): el formato de entrada del hook
(`tool_name`, `tool_input`, `cwd`), la salida `hookSpecificOutput.permissionDecision = "deny"` y la
clave `hooks.PreToolUse` de los ajustes. Si la salida JSON no vale, el código de salida 2 con el motivo
por stderr es la alternativa documentada; aquí se usan las dos (JSON + stderr, salida 2 al negar).

Estado: [sin probar]. TODO(opus): pruebas pytest del script con entradas grabadas (subprocess con
python -I en tmp_path), de `importar` y del relanzamiento; verificar los formatos con la
documentación de hooks de Claude Code.
"""
import json
import re
import sys
from datetime import datetime
from fnmatch import fnmatch
from pathlib import Path, PurePosixPath

RED = re.compile(r"(?i)(?:^|[\s;&|/\\\"'])(?:curl|wget|ssh|scp|ftp|nc|ncat|iwr|irm|invoke-webrequest|invoke-restmethod|"
                 r"certutil|bitsadmin)(?:\.exe)?\b|\bpip3?(?:\.exe)?\s+(?:install|download)\b|\bnpm\s+(?:install|i)\b|"
                 r"\buv\s+pip\b|\bgit(?:\.exe)?\b.*\b(?:push|clone|fetch|pull|remote)\b")
SECRETOS = (".env", ".env.*", "*.key", "*.pem", "*.ppk", "*.pfx", "*.p12", "*.kdbx", "id_rsa*", "id_dsa*",
            "id_ed25519*", "id_ecdsa*", "credentials", "credentials.json", ".netrc", "_netrc", ".npmrc", ".pypirc",
            ".git-credentials")
CARPETAS = ("memory", "logs", "data", ".git", ".ssh")
ARCHIVOS = ("config/settings.json", "config/apps.json", "config/permisos.json", "config/defaults.json")
# Lo mismo para un comando de Bash (cat .env, type config\settings.json, cp claves/a.pem …): se busca el
# nombre en el texto, no solo en las herramientas de archivo. Heurística: no ve rutas armadas por código.
BASH_SECRETO = re.compile(
    r"(?i)(?:^|[\s\"'=:(/\\])(?:\.env(?:\.[\w.-]+)?|[\w.-]*\.(?:key|pem|ppk|pfx|p12|kdbx)|id_(?:rsa|dsa|ed25519|ecdsa)[\w.-]*"
    r"|\.netrc|_netrc|\.npmrc|\.pypirc|\.git-credentials|credentials(?:\.json)?)(?=$|[\s\"';&|<>)])")
BASH_PROTEGIDO = re.compile(
    r"(?i)(?:^|[\s\"'=:(])(?:\./)?(?:(?:memory|logs|data|\.ssh)/|config/(?:settings|apps|permisos|defaults)\.json)")
DE_ARCHIVO = {"Read", "Edit", "Write", "MultiEdit", "NotebookEdit", "Glob", "Grep"}
CLAVES_RUTA = ("file_path", "path", "notebook_path")


def motivo_de(herramienta: str, entrada: dict, cwd: str) -> tuple[str, str]:
    """(motivo si se niega o "", objetivo resumido para la bitácora, sin contenido)."""
    if herramienta in ("WebFetch", "WebSearch"):
        return "red", herramienta

    if herramienta == "Bash":
        comando = str(entrada.get("command") or "")
        resumen = " ".join(comando.split()[:3])[:80]
        if RED.search(comando):
            return "red, push o instalar", resumen
        if BASH_SECRETO.search(comando):
            return "puede tener claves", resumen
        if BASH_PROTEGIDO.search(comando.replace("\\", "/")):
            return "archivo protegido", resumen
        return "", resumen

    if herramienta in DE_ARCHIVO:
        crudo = next((str(entrada[k]) for k in CLAVES_RUTA if entrada.get(k)), "")
        if not crudo:
            return "", ""
        base = Path(cwd or ".").resolve()
        ruta = Path(crudo)
        ruta = (ruta if ruta.is_absolute() else base / ruta).resolve()
        try:
            relativa = PurePosixPath(ruta.relative_to(base).as_posix().lower())
        except ValueError:
            return "fuera de la carpeta de trabajo", ruta.name
        if any(fnmatch(relativa.name, patron) for patron in SECRETOS):
            return "puede tener claves", relativa.name
        if relativa.parts and relativa.parts[0] in CARPETAS or str(relativa) in ARCHIVOS:
            return "archivo protegido", str(relativa)
        return "", str(relativa)

    return "", herramienta


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    registro = Path(argv[0]) if argv else None

    try:
        data = json.loads(sys.stdin.read() or "{}")
        herramienta = str(data.get("tool_name") or "")
        motivo, objetivo = motivo_de(herramienta, data.get("tool_input") or {}, str(data.get("cwd") or ""))
    except Exception as error:                     # ante la duda, se niega
        herramienta, motivo, objetivo = "?", f"hook: {type(error).__name__}", ""

    if registro is not None:
        try:
            registro.parent.mkdir(parents=True, exist_ok=True)
            with open(registro, "a", encoding="utf-8") as f:
                f.write(json.dumps({"fecha": datetime.now().isoformat(timespec="seconds"), "herramienta": herramienta,
                                    "objetivo": objetivo, "negado": bool(motivo), "motivo": motivo},
                                   ensure_ascii=False) + "\n")
        except OSError:
            pass

    if not motivo:
        return 0

    razon = f"Asia lo niega: {motivo}."
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": razon}}, ensure_ascii=False))
    print(razon, file=sys.stderr)
    return 2


# ------------------------------------------------------------ lado de Asia (después de delegar)

def leer(registro) -> list[dict]:
    ruta = Path(registro)
    if not ruta.is_file():
        return []
    lineas = []
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        try:
            dato = json.loads(linea)
        except json.JSONDecodeError:
            continue
        if isinstance(dato, dict):
            lineas.append(dato)
    return lineas


def importar(registro, origen="claude-code", sesion="", audit_path=None) -> list[dict]:
    """Pasa cada llamada del registro del hook a logs/permisos.jsonl y devuelve las negadas."""
    from core.permissions import audit

    negadas = []
    for dato in leer(registro):
        negado = bool(dato.get("negado"))
        herramienta = str(dato.get("herramienta") or "?")
        audit.log_decision({
            "sesion": sesion, "origen": origen, "herramienta": f"delegado:{herramienta.lower()}", "accion": "usar",
            "parametros": {"objetivo": audit.clean_target(str(dato.get("objetivo") or ""))},
            "nivel": "red" if dato.get("motivo") in ("red", "red, push o instalar") else "ejecutar",
            "etiquetas": [], "decision": "negar" if negado else "permitir",
            "decidio": "regla:hook-delegado", "regla": str(dato.get("motivo") or "hook-delegado"),
            "alcance": None, "deshacer": None, "sha256": None,
        }, audit_path)
        if negado:
            negadas.append(dato)
    return negadas


def texto_negados(negadas) -> str:
    """"Pidió red 2 veces y pip install una vez. ¿Quieres permitir alguno y repetir?" ("" si no negó nada)."""
    if not negadas:
        return ""
    cuenta = {}
    for dato in negadas:
        clave = f"{dato.get('objetivo') or dato.get('herramienta')} ({dato.get('motivo')})"
        cuenta[clave] = cuenta.get(clave, 0) + 1
    partes = [f"{clave}, {veces} {'vez' if veces == 1 else 'veces'}" for clave, veces in cuenta.items()]
    return "El delegado pidió y le negué: " + "; ".join(partes) + ". ¿Quieres permitir alguno y repetir?"


if __name__ == "__main__":
    raise SystemExit(main())

"""Hook PreToolUse de Asia para un Claude Code delegado (docs/DISENO_PERMISOS.md, 7.2 a 7.4).

Dos usos:

1. Como script, lo lanza Claude Code antes de cada herramienta (configurado por
   core.delegar.config_claude_code):  python -I delegar_hook.py <registro.jsonl> [<worktree>]
   Lee el JSON del hook por stdin, NIEGA lo protegido (red, push, instalar, .env y claves, config/,
   memory/, logs/, data/, rutas fuera de la carpeta) y anota cada llamada en <registro.jsonl>.
   Grep, Glob y LS sin ruta miran `cwd`; sobre una carpeta se niegan si debajo hay algo protegido, y
   se revisan el `glob` de Grep y el `pattern` de Glob. En Bash/PowerShell se niegan comodines, ~,
   expansiones, rutas absolutas o con .., intérpretes (salvo python -I -m py_compile|ruff; pytest nunca: B1.2) y
   los git que leen del historial (show, cat-file, grep, diff <rev>, log -p…). Es una heurística: el
   cierre de fondo es dontAsk + la lista allow de Claude Code y el sparse-checkout del worktree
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
import os
import re
import shlex
import sys
from datetime import datetime
from fnmatch import fnmatch, translate
from pathlib import Path, PureWindowsPath

RED = re.compile(r"(?i)(?:^|[\s;&|/\\\"'])(?:curl|wget|ssh|scp|ftp|nc|ncat|iwr|irm|invoke-webrequest|invoke-restmethod|"
                 r"certutil|bitsadmin)(?:\.exe)?\b|\bpip3?(?:\.exe)?\s+(?:install|download)\b|\bnpm\s+(?:install|i)\b|"
                 r"\buv\s+pip\b|\bgit(?:\.exe)?\b.*\b(?:push|clone|fetch|pull|remote)\b")
SECRETOS = (".credentials.json", ".env", ".env.*", "*.key", "*.pem", "*.ppk", "*.pfx", "*.p12", "*.kdbx", "id_rsa*", "id_dsa*",
            "id_ed25519*", "id_ecdsa*", "credentials", "credentials.json", ".netrc", "_netrc", ".npmrc", ".pypirc",
            ".git-credentials")
CARPETAS = ("memory", "logs", "data", ".git", ".ssh")
ARCHIVOS = ("config/settings.json", "config/apps.json", "config/permisos.json", "config/defaults.json")
# Lo mismo para un comando de Bash (cat .env, type config\settings.json, cp claves/a.pem …): se busca el
# nombre en el texto, no solo en las herramientas de archivo. Heurística: no ve rutas armadas por código.
BASH_SECRETO = re.compile(
    r"(?i)(?:^|[\s\"'=:(/\\<>|;&@,])(?:\.env(?:\.[\w.-]+)?|[\w.-]*\.(?:key|pem|ppk|pfx|p12|kdbx)|id_(?:rsa|dsa|ed25519|ecdsa)[\w.-]*"
    r"|\.netrc|_netrc|\.npmrc|\.pypirc|\.git-credentials|\.?credentials(?:\.json)?)(?=$|[\s\"';&|<>),:])")
# Una carpeta protegida en cualquier lugar de una ruta (también sin barra final: `ls memory`, `cd memory`).
BASH_PROTEGIDO = re.compile(
    r"(?i)(?:^|[\s\"'=:(/<>|;&@,])(?:(?:memory|logs|data|\.ssh|\.git)(?=$|[/\s\"';&|<>),])"
    r"|config/(?:settings|apps|permisos|defaults)\.json)")
DE_ARCHIVO = {"Read", "Edit", "Write", "MultiEdit", "NotebookEdit", "NotebookRead", "Glob", "Grep", "LS"}
DE_CARPETA = {"Glob", "Grep", "LS"}           # recorren una carpeta: se revisa lo que hay debajo
CLAVES_RUTA = ("file_path", "path", "notebook_path")
TOPE_RECORRIDO = 100_000                       # entradas; más que eso se niega (pide una ruta más concreta)
REPARSE = 0x400                                # FILE_ATTRIBUTE_REPARSE_POINT: enlace simbólico o unión (junction)

# --- Bash y PowerShell: lo que la heurística por nombres no ve.
COMODIN = re.compile(r"[*?\[~]")               # Git Bash y PowerShell los expanden (py_compile .e* muestra la línea)
EXPANSION = re.compile(r"[$`]|%\w+%|\{[^{}]*(?:,|\.\.)[^{}]*\}")      # variables, $(…), `…`, %VAR%, {a,b}
PADRE = re.compile(r"(?:^|[\s\"'=:/\\(<>|;&@,])\.\.(?=$|[/\\\s\"';&|<>),])")
ABSOLUTA = re.compile(r"(?i)(?:^|[\s\"'=(<>|;&@,])(?:/(?!dev/null(?=$|[\s\"';&|<>)]))|\\\\|[a-z]:(?!\s))")
# Solo PowerShell: una barra suelta al principio es la raíz de la unidad, y HKCU:, Env:… son unidades de proveedor.
PS_FUERA = re.compile(r"(?i)(?:^|[\s\"'=(<>|;&@,])(?:\\(?![\s\"'])|(?:hklm|hkcu|hkcr|hku|hkcc|env|cert|variable|"
                      r"function|alias|wsman|registry):)")
CD_SOLO = re.compile(r"(?i)(?:^|[;&|(\n])\s*(?:cd|pushd|popd|set-location|sl|chdir)\s*(?:$|[;&|)\n]|-(?=$|[\s;&|)]))")
VARIABLE_GIT = re.compile(r"(?i)\bGIT_\w*\s*=")
PS_ARMAR = re.compile(r"(?i)[\"']\s*\+|\+\s*[\"']|\s-(?:f|join|replace|split|enc\w*|e|c|command)(?=\s|$)")
# Programas que ejecutan código o arman comandos: el hook no puede ver qué harán. Python solo con -I y -m de la lista.
EJECUTORES = {
    "node", "nodejs", "deno", "bun", "perl", "ruby", "php", "lua", "luajit", "tclsh", "wish", "bash", "sh", "zsh",
    "dash", "ksh", "fish", "csh", "tcsh", "busybox", "powershell", "pwsh", "cmd", "wsl", "wscript", "cscript",
    "mshta", "rundll32", "regsvr32", "osascript", "rscript", "java", "jshell", "awk", "gawk", "mawk", "nawk", "sed",
    "xargs", "eval", "source", ".", "make", "nmake", "mingw32-make", "ninja", "npx", "npm", "yarn", "pnpm", "uv",
    "uvx", "pipx", "poetry", "hatch", "tox", "nox", "invoke", "go", "cargo", "dotnet", "start", "start-process",
    "saps", "invoke-expression", "iex", "invoke-item", "ii", "invoke-command", "icm", "add-type", "new-object",
    "schtasks", "at", "crontab", "watch", "script", "expect", "vim", "vi", "nvim", "emacs", "find", "forfiles",
    "env", "trap", "alias", "function", "set-alias", "new-alias"}
ENVOLTORIOS = {"command", "builtin", "exec", "nohup", "time", "nice", "stdbuf", "timeout", "sudo", "doas", "winpty",
               "then", "do", "else", "elif", "if", "while", "until", "!", "{", "&"}
PYTHON = re.compile(r"^(?:python[\d.]*w?|py|pyw)$")
MODULOS_PY = {"py_compile", "ruff"}      # pytest NO: ejecuta el código del delegado (B1.2)
GIT_SUB = {"status", "add", "commit", "rm", "mv", "diff", "log", "rev-parse", "ls-files", "version", "help"}
GIT_GLOBAL = {"--no-pager", "-P", "--no-optional-locks", "-C"}
DIFF_OPC = re.compile(r"^(?:--cached|--staged|--stat|--numstat|--shortstat|--name-only|--name-status|--check|"
                      r"--no-color|--color|--summary|-w|-b|--ignore-all-space|--exit-code|--quiet|-U\d+|--unified=\d+)$")
LOG_NO = ("--patch", "--unified", "--word-diff", "--color-words", "--pickaxe", "--find-object", "--cc",
          "--diff-merges", "--remerge-diff", "--full-diff", "--ext-diff", "--textconv", "--output", "--function-context",
          "--binary", "--raw", "--line-prefix")
LOG_CORTA = re.compile(r"^-(?:\d+|n\d*|i|E|F|P|r)$")
# Configuración de agentes y del editor: se puede leer, pero el delegado no la escribe ni la deja en su rama
# (Claude Code la cargaría y podría apagar este hook o darse permisos).
DE_AGENTE_CARPETAS = (".claude", ".vscode")
DE_AGENTE_NOMBRES = ("claude.md", "claude.local.md", "agents.md", ".mcp.json")
# Sin rutas ni comandos. Cualquier otra herramienta que no se conozca se niega.
INOFENSIVAS = {"TodoWrite", "TodoRead", "BashOutput", "KillShell", "KillBash"}
ESCRIBEN = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
_SECRETO_RE = re.compile("|".join(f"(?:{translate(p)})" for p in SECRETOS))   # un solo regex: recorrer es rápido


def protegido(relativa: str) -> str:
    """Motivo si la ruta (relativa a la raíz del trabajo) es protegida, o "". Windows: sin distinguir
    mayúsculas y sin los puntos o espacios finales que el sistema ignora (".env." abre ".env")."""
    partes = [p.rstrip(" .").lower() for p in relativa.replace("\\", "/").split("/") if p not in ("", ".")]
    if not partes:
        return ""
    if _SECRETO_RE.match(partes[-1]):
        return "puede tener claves"
    if partes[0] in CARPETAS or "/".join(partes) in ARCHIVOS:
        return "archivo protegido"
    return ""


def de_agente(relativa: str) -> bool:
    partes = [p.rstrip(" .").lower() for p in relativa.replace("\\", "/").split("/") if p not in ("", ".")]
    return bool(partes) and (partes[-1] in DE_AGENTE_NOMBRES or any(p in DE_AGENTE_CARPETAS for p in partes))


def _resolver(crudo: str, cwd: Path, raiz: Path):
    """(motivo, objetivo, ruta resuelta o None)."""
    if "~" in crudo:
        return "ruta con ~ (carpeta personal o nombre corto 8.3)", crudo[:80], None
    sin_unidad = re.sub(r"^[A-Za-z]:", "", crudo)
    # Con las barras igualadas: "\/servidor" también es de red, y resolverla ya contactaría con él.
    if ":" in sin_unidad or crudo.replace("\\", "/").startswith("//"):
        return "ruta con flujo NTFS o de dispositivo", crudo[:80], None
    ruta = Path(crudo)
    ruta = (ruta if ruta.is_absolute() else cwd / ruta).resolve()
    try:
        relativa = ruta.relative_to(raiz).as_posix()
    except ValueError:
        return "fuera de la carpeta de trabajo", ruta.name, None
    if any(not p.rstrip(" .") for p in relativa.split("/") if p not in ("", ".")):
        return "ruta con un nombre de solo puntos o espacios", relativa, None
    return protegido(relativa), relativa.lower(), ruta


def _bajo(carpeta: Path, raiz: Path) -> str:
    """Motivo si debajo de `carpeta` (sin entrar en .git) hay algo protegido o un enlace que sale."""
    prefijo = len(str(raiz).rstrip("\\/")) + 1
    pila, vistos = [str(carpeta)], 0
    while pila:
        actual = pila.pop()
        try:
            entradas = os.scandir(actual)
        except OSError:
            continue
        with entradas:
            for e in entradas:
                vistos += 1
                if vistos > TOPE_RECORRIDO:
                    return "carpeta demasiado grande para revisarla: usa una ruta más concreta"
                if e.name.lower() == ".git":
                    continue
                try:
                    atributos = getattr(e.stat(follow_symlinks=False), "st_file_attributes", 0)
                    enlace = e.is_symlink() or bool(atributos & REPARSE)
                    es_dir = e.is_dir(follow_symlinks=False)
                except OSError:
                    return "no pude revisar la carpeta"
                if enlace:   # se revisa a dónde lleva, sin entrar
                    try:
                        relativa = Path(e.path).resolve().relative_to(raiz).as_posix()
                    except (ValueError, OSError):
                        return "enlace que sale de la carpeta de trabajo"
                    motivo = protegido(relativa)
                    if motivo:
                        return motivo
                    continue
                motivo = protegido(e.path[prefijo:])
                if motivo:
                    return motivo
                if es_dir:
                    pila.append(e.path)
    return ""


def _llaves(texto: str, tope=64) -> list:
    """Expande {a,b} (como Glob y ripgrep) hasta `tope` alternativas."""
    salida, pendientes = [], [texto]
    while pendientes and len(salida) + len(pendientes) <= tope:
        t = pendientes.pop()
        m = re.search(r"\{([^{}]*)\}", t)
        if not m:
            salida.append(t)
            continue
        pendientes += [t[:m.start()] + alt + t[m.end():] for alt in m.group(1).split(",")]
    return salida + pendientes


_EJEMPLOS = (".credentials.json", ".env", ".env.local", "x.key", "x.pem", "x.ppk", "x.pfx", "x.p12", "x.kdbx", "id_rsa", "id_dsa",
             "id_ed25519", "id_ecdsa", "credentials", "credentials.json", ".netrc", "_netrc", ".npmrc", ".pypirc",
             ".git-credentials", *CARPETAS, *(a.rsplit("/", 1)[-1] for a in ARCHIVOS))
_SUFIJOS = (".key", ".pem", ".ppk", ".pfx", ".p12", ".kdbx", "env", "netrc", "npmrc", "pypirc", "credentials",
            "credentials.json", "settings.json", "apps.json", "permisos.json", "defaults.json")


def _patron(texto: str) -> str:
    """Motivo si el `glob` de Grep o el `pattern` de Glob sale de la carpeta o nombra algo protegido.
    Lo que no nombra (p. ej. `*`, `**/*.py`) lo cubre el recorrido de la carpeta."""
    t = str(texto or "").replace("\\", "/")
    if "~" in t:
        return "ruta con ~ (carpeta personal o nombre corto 8.3)"
    if t.startswith("/") or re.match(r"^[A-Za-z]:", t):
        return "patrón con ruta absoluta"
    for alternativa in _llaves(t.lstrip("!")):
        crudas = [q for q in alternativa.split("/") if q not in ("", ".")]
        if any(not q.rstrip(" .") for q in crudas):        # "..", "..." o solo espacios
            return "fuera de la carpeta de trabajo"
        partes = [q.rstrip(" .").lower() for q in crudas]
        for p in partes:
            if not re.search(r"[*?\[]", p):
                if protegido(p):
                    return protegido(p)
            elif not p.startswith(("*", "?", "[")):         # prefijo literal: ".e*", "id_*", "mem*"
                if any(fnmatch(ejemplo, p) for ejemplo in _EJEMPLOS):
                    return "patrón que nombra algo protegido"
            else:                                         # sufijo literal: "*.pem", "*.{py,key}"
                sufijo = re.split(r"[*?\]]", p)[-1]
                if sufijo and any(sufijo.endswith(s) for s in _SUFIJOS):
                    return "patrón que nombra algo protegido"
        if partes and partes[0] == "config" and len(partes) > 1 and any(
                fnmatch(a, "/".join(partes[:2])) for a in ARCHIVOS):
            return "archivo protegido"
    return ""


def _tokens(comando: str):
    """Tokens con comillas resueltas y operadores aparte; None si no se entiende (se niega)."""
    lexer = shlex.shlex(comando.replace("\r", " ").replace("\n", " ; "), posix=True, punctuation_chars=";&|()<>")
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        return list(lexer)
    except ValueError:
        return None


def _nombre(token: str) -> str:
    nombre = PureWindowsPath(token).name.lower()
    return nombre[:-4] if nombre.endswith(".exe") else nombre


def _git(args: list, cwd: Path) -> str:
    i = 0
    while i < len(args) and args[i].startswith("-"):
        if args[i] not in GIT_GLOBAL:
            return "opción global de git que cambia su configuración"
        i += 2 if args[i] == "-C" else 1
    if i >= len(args):
        return ""
    sub, resto = args[i].lower(), args[i + 1:]
    if sub not in GIT_SUB:
        return f"git {sub} puede leer del historial lo que quedó fuera del worktree"
    if any("skip-worktree" in a.lower() or a.lower() == "--sparse" for a in resto):
        return "git sobre lo que quedó fuera del worktree"
    if sub == "diff":
        tras_separador = False
        for a in resto:
            if a == "--":
                tras_separador = True
            elif tras_separador:
                continue
            elif a.startswith("-"):
                if not DIFF_OPC.match(a):
                    return "opción de git diff no permitida"
            elif not os.path.lexists(cwd / a):
                return "git diff con una revisión (puede mostrar del historial lo que quedó fuera); usa git diff -- <ruta>"
    if sub == "log":
        for a in resto:
            if a == "--":
                break
            if a.startswith("--") and a.lower().startswith(LOG_NO) or a.startswith("-") and not a.startswith("--") \
                    and not LOG_CORTA.match(a):
                return "git log con contenido de archivos (-p, -S, -L…)"
    return ""


def _python(args: list) -> str:
    aislado, i = False, 0
    while i < len(args):
        a = args[i]
        if a in ("-I", "-P"):
            aislado = True
        elif a.startswith("-m"):
            modulo = a[2:] or (args[i + 1] if i + 1 < len(args) else "")
            if modulo.split(".")[0] not in MODULOS_PY:
                return f"python -m {modulo} ejecuta código"
            if not aislado:
                return "python -m sin -I: un .py de la carpeta podría sustituir al módulo; usa python -I -m …"
            return ""
        elif a in ("-X", "-W"):
            i += 1
        elif not re.fullmatch(r"-[BEsSuOqbdv]+", a):
            return "python ejecutaría código (solo python -I -m py_compile o ruff)"
        i += 1
    return "python ejecutaría código (solo python -I -m py_compile o ruff)"


def _segmento(palabras: list, cwd: Path) -> str:
    i = 0
    while i < len(palabras) and (re.match(r"^\w+=", palabras[i]) or palabras[i].lower() in ENVOLTORIOS):
        i += 2 if palabras[i].lower() == "timeout" else 1
    if i >= len(palabras):
        return ""
    orden, args = palabras[i], palabras[i + 1:]
    nombre = _nombre(orden) or orden
    if nombre in EJECUTORES:
        return f"{nombre} puede ejecutar código o armar comandos que el hook no ve"
    if PYTHON.match(nombre):
        return _python(args)
    if nombre == "git":
        return _git(args, cwd)
    if nombre in ("pytest", "py.test"):
        return "pytest ejecuta el código del delegado: no se corre sin preguntarte (B1.2)"
    if nombre != "ruff" and ("/" in orden or "\\" in orden or re.search(
            r"(?i)\.(?:sh|bat|cmd|ps1|psm1|py|pyw|vbs|js|jse|wsf|msi|com|scr)$", orden)):
        return "ejecuta un archivo de la carpeta"
    return ""


def _shell(comando: str, cwd: Path, powershell: bool) -> str:
    plano = re.sub(r"[\"'`]", "", comando)
    variantes = (comando, plano, plano.replace("\\", ""), comando.replace("\\", "/"), plano.replace("\\", "/"))
    if any(RED.search(v) for v in variantes):
        return "red, push o instalar"
    if any(BASH_SECRETO.search(v) for v in variantes):
        return "puede tener claves"
    if any(BASH_PROTEGIDO.search(v) for v in variantes):
        return "archivo protegido"
    if COMODIN.search(comando):
        return "comodín o ~ en el comando (* ? [ ~): escribe los nombres completos"
    if EXPANSION.search(comando):
        return "expansión en el comando ($, `, %VAR%, {a,b}): escribe el comando literal"
    if PADRE.search(comando) or ABSOLUTA.search(comando) or CD_SOLO.search(comando):
        return "fuera de la carpeta de trabajo"
    if powershell and any(PS_FUERA.search(v) for v in (comando, plano)):
        return "fuera de la carpeta de trabajo"
    if VARIABLE_GIT.search(comando):
        return "variable GIT_* que cambia la configuración de git"
    if powershell and PS_ARMAR.search(comando):
        return "PowerShell armando nombres o código: escribe el comando literal"
    tokens = _tokens(comando)
    if tokens is None:
        return "comando que no entiendo (comillas sin cerrar)"
    segmento, redireccion = [], False
    for token in [*tokens, ";"]:
        operador = bool(token) and all(c in ";&|()<>" for c in token)
        if operador and "(" not in token and ("<" in token or ">" in token):
            redireccion = True                          # 2>/dev/null, >&1: lo que sigue es un archivo, no una orden
        elif operador:
            motivo = _segmento(segmento, cwd)
            if motivo:
                return motivo
            segmento, redireccion = [], False
        elif redireccion:
            redireccion = False
        else:
            segmento.append(token)
    return ""


def motivo_de(herramienta: str, entrada: dict, cwd: str, raiz: str | None = None) -> tuple[str, str]:
    """(motivo si se niega o "", objetivo resumido para la bitácora, sin contenido).
    `raiz`: la carpeta de trabajo fija (el worktree); si falta, `cwd`. Las rutas relativas se resuelven
    contra `cwd` (donde está Claude Code) y deben quedar dentro de `raiz`."""
    if herramienta in ("WebFetch", "WebSearch") or herramienta.startswith("mcp__"):
        return "red", herramienta

    base = Path(cwd or raiz or ".").resolve()
    tope = Path(raiz).resolve() if raiz else base

    if herramienta in ("Bash", "PowerShell"):
        comando = str(entrada.get("command") or "")
        resumen = " ".join(comando.split()[:3])[:80]
        return _shell(comando, base, herramienta == "PowerShell"), resumen

    crudo = next((str(entrada[k]) for k in CLAVES_RUTA if entrada.get(k)), "")
    if herramienta not in DE_ARCHIVO:
        return ("" if herramienta in INOFENSIVAS else "herramienta que el hook no conoce"), herramienta
    motivo, objetivo, ruta = _resolver(crudo or ".", base, tope)
    if motivo:
        return motivo, objetivo
    if herramienta in ESCRIBEN and de_agente(objetivo):
        return "configuración de agentes o del editor", objetivo
    for clave in ("glob", "pattern") if herramienta in ("Glob", "Grep") else ():
        if clave == "pattern" and herramienta == "Grep":
            continue                                   # en Grep, pattern es la expresión que se busca
        motivo = _patron(entrada.get(clave) or "")
        if motivo:
            return motivo, objetivo
    if herramienta in DE_CARPETA and ruta is not None and ruta.is_dir():
        motivo = _bajo(ruta, tope)
        if motivo:
            return motivo, objetivo
    return "", objetivo


def _entrada() -> str:
    """Claude Code manda UTF-8; con -I, Windows leería cp1252 y una ruta con tildes saldría "fuera de la carpeta"."""
    crudo = getattr(sys.stdin, "buffer", None)
    return sys.stdin.read() if crudo is None else crudo.read().decode("utf-8-sig")


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    registro = Path(argv[0]) if argv else None
    raiz = argv[1] if len(argv) > 1 else None      # el worktree: fijo aunque el delegado haga cd

    try:
        data = json.loads(_entrada() or "{}")
        herramienta = str(data.get("tool_name") or "")
        motivo, objetivo = motivo_de(herramienta, data.get("tool_input") or {}, str(data.get("cwd") or ""), raiz)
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


def cerrado() -> int:
    """main(), pero cualquier fallo niega: Claude Code solo bloquea con código 2."""
    try:
        return main()
    except BaseException as error:                  # también un Ctrl+C a medias
        try:
            print(f"Asia lo niega: hook: {type(error).__name__}.", file=sys.stderr)
        except (OSError, ValueError):
            pass
        return 2


if __name__ == "__main__":
    raise SystemExit(cerrado())

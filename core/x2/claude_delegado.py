"""El cliente de Claude de 2.x (flag asia_2_x): tu plan de Claude Code por el runner de /delegar, en **modo solo respuesta**.
Decisión tuya del 17-dic: no usa la API ni claves nuevas.

Qué hace distinto de /delegar (que edita un repo):
- Sin herramientas (`--tools ""`, todas negadas en sus ajustes), sin MCP, sin skills ni comandos, sin repo: corre en una
  carpeta temporal vacía y nueva, con la sesión propia del delegado (core/delegar.py: carpeta_de_sesion, candado, limpieza).
- Tope de tiempo (se mata todo el árbol de procesos). Entorno mínimo, sin claves.
- Antes de enviar: sin secretos ni rutas absolutas ni tu nombre. Lo emocional, las reuniones, la memoria, el modo local y las
  etiquetas ajenas (web, correo) **nunca salen**, aunque quien llame se equivoque: el cliente lo vuelve a comprobar.
- La respuesta vuelve como texto; si trae un token de la sesión se descarta. Bitácora sin contenido (logs/delegaciones.jsonl
  con origen «claude-code:solo-respuesta»; el envío también queda en logs/external_audit.jsonl).
El permiso («sí» o tu decisión permanente) lo pide quien llama por el motor, como siempre (core/x2/niveles.py).
"""
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

from core import delegar, flag_2x, paths
from core.secrets_filter import redact
from core.x2 import comun, contador_claude, niveles, sensible
from tools.sandbox import minimal_env

ORIGEN = "claude-code:solo-respuesta"
TOPE_S = 180
TOPE_ENVIO = niveles.TOPE_CLAUDE
TOPE_RESPUESTA = 8000
INSTRUCCION = ("Eres Asia, el asistente personal del usuario: responde como Asia, en primera persona y en el idioma de la "
               "pregunta, solo con texto. No tienes herramientas, archivos ni red: no intentes usarlas ni pidas acceso. "
               "No comentes nada sobre confidencialidad, memoria, cuentas, sesiones, planes ni sobre cómo se te consulta; "
               "responde solo a la pregunta.")
# Avisos del propio Claude Code (sin sesión, sin cupo) que pueden llegar como «respuesta» con código 0.
AVISO_SESION = re.compile(
    r"^\W*(?:not logged in|invalid api key|please run /login|failed to authenticate|oauth (?:token|authentication)"
    r"|you(?:'|’)?ve (?:hit|reached) your|(?:claude(?: ai)? )?(?:usage|session|weekly|5-hour) limit (?:reached|hit)"
    r"|credit balance is too low|api error: (?:401|403|429))|· *(?:please run /login|resets )", re.I)
TOPE_AVISO = 300
# Todas las herramientas conocidas, negadas además de `--tools ""` (por si una versión nueva ignora la opción).
HERRAMIENTAS = ("Bash", "PowerShell", "Read", "Edit", "Write", "NotebookEdit", "Glob", "Grep", "WebFetch", "WebSearch",
                "Task", "Agent", "TodoWrite", "Skill", "KillShell", "BashOutput", "mcp__*")


class ClaudeNoDisponible(Exception):
    """No se envió nada o no hubo respuesta. El mensaje es para ti y nunca lleva el contenido."""


def ajustes() -> dict:
    """Los ajustes de la corrida: nada permitido, todo negado, sin hooks ni servidores."""
    return {"permissions": {"defaultMode": "dontAsk", "allow": [], "ask": [], "deny": list(HERRAMIENTAS)},
            "disableAllHooks": True, "enableAllProjectMcpServers": False}


def comando(ejecutable, archivo_ajustes, modelo="") -> list:
    base = [ejecutable, "-p", "--tools", "", "--permission-mode", "dontAsk", "--settings", str(archivo_ajustes),
            "--setting-sources", "user", "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence",
            "--output-format", "text", "--disallowedTools", ",".join(HERRAMIENTAS), "--append-system-prompt", INSTRUCCION]

    if modelo:
        base += ["--model", modelo]

    return base


def _con_instrucciones(carpeta: Path) -> bool:
    """Claude Code carga los CLAUDE.md de las carpetas de arriba: si hay alguno, no se envía."""
    return any((t / n).exists() for t in [carpeta, *carpeta.parents] for n in ("CLAUDE.md", "CLAUDE.local.md"))


def _dentro_de_repo(carpeta: Path) -> bool:
    return any((t / ".git").exists() or delegar._es_bare(t) for t in [carpeta, *carpeta.parents])


class ClaudeSoloRespuesta:
    """Un `nivel3(texto)->str` para core/x2/niveles.Escalador (y para /preguntar). `ejecutor`, `localizar` y `sesion` se
    inyectan en las pruebas; con los reales usa tu plan de Claude Code y su sesión propia (sin ella: `falta_sesion`)."""

    nombre, local = "claude-code", False
    acepta_etiquetas = True                         # el Escalador le pasa las etiquetas para que las vuelva a comprobar
    origen = ORIGEN

    def __init__(self, settings, nombres=None, ejecutor=None, localizar=None, sesion=None, bitacora=None, modelo="",
                 tope_s=TOPE_S, base_temporal=None, contador=None):
        self.contador = contador
        self.settings = settings
        self.nombres = nombres or (lambda: [])
        self.ejecutor, self.localizar, self.sesion = ejecutor, localizar, sesion
        self.bitacora, self.modelo, self.tope_s, self.base_temporal = bitacora, modelo, tope_s, base_temporal

    # ------------------------------------------------------------ lo que nunca sale
    def _negar(self, texto, etiquetas):
        if not flag_2x.activo(self.settings):
            raise ClaudeNoDisponible(comun.FLAG_APAGADO)

        if comun.modo(self.settings) == "local":
            raise ClaudeNoDisponible("estás en modo confidencial local: no se envió nada")

        etiquetas = frozenset(str(e).strip().lower() for e in (etiquetas or ()))

        if not etiquetas or not etiquetas <= niveles.ETIQUETAS_CLAUDE or etiquetas & niveles.NUNCA_SALEN:
            raise ClaudeNoDisponible("sus etiquetas no son de lo tuyo o no se conocen: no se envió nada")

        if sensible.motivo(texto) == "cifrado":
            raise ClaudeNoDisponible("es algo que cifraste con Asia: eso nunca sale")

        if sensible.es_emocional(texto) or sensible.motivo(texto) == "emocional":
            raise ClaudeNoDisponible("parece emocional: eso nunca sale")

    def _preparar(self, texto, etiquetas) -> str:
        self._negar(texto, etiquetas)
        from core.x2 import proveedores as pv

        envio = pv.sin_nombre(niveles.para_enviar(texto), self.nombres()).strip()

        if not envio:
            raise ClaudeNoDisponible("no hay nada que enviar")

        if len(envio) > TOPE_ENVIO:
            raise ClaudeNoDisponible(f"pasa de {TOPE_ENVIO} caracteres: no se envió nada")

        return envio

    # ------------------------------------------------------------ la llamada
    def __call__(self, texto, etiquetas=None) -> str:
        envio = self._preparar(texto, etiquetas)
        permitido, aviso = contador_claude.puede(self.settings, self.contador)

        if not permitido:
            self._anotar("tope", envio)
            raise ClaudeNoDisponible(aviso)

        if aviso:
            print(aviso)

        ejecutor = self.ejecutor or delegar.ejecutor_real
        sesion = self.sesion

        try:
            ejecutable = self.localizar("claude-code", self.settings, None) if self.localizar \
                else delegar.ejecutable_de("claude-code", self.settings)

            if sesion is None and ejecutor is delegar.ejecutor_real:
                sesion = paths.DELEGATE_SESSION_DIR

            if sesion is not None:
                sesion = delegar.carpeta_de_sesion(sesion)

                if not (sesion / delegar.CONFIG_SESION / delegar.CREDENCIALES).is_file():
                    raise delegar.DelegacionError(delegar.falta_sesion())
        except delegar.DelegacionError as error:
            self._anotar("no_listo", envio)
            raise ClaudeNoDisponible(str(error)) from None

        contador_claude.registrar(None, self.contador)          # solo el número: se llamó (ya no hay vuelta atrás)
        base = Path(self.base_temporal) if self.base_temporal else paths.DELEGATE_SESSION_DIR.parent / "respuestas"
        base.mkdir(parents=True, exist_ok=True)
        contenedor = Path(tempfile.mkdtemp(prefix="asia-respuesta-", dir=base))

        try:
            return self._correr(envio, contenedor, ejecutable, sesion, ejecutor)
        except ClaudeNoDisponible:
            raise
        except Exception:
            self._anotar("error", envio)
            raise
        finally:
            shutil.rmtree(contenedor, ignore_errors=True)

    def _correr(self, envio, contenedor, ejecutable, sesion, ejecutor) -> str:
        trabajo = contenedor / "trabajo"                      # vacía y nueva: no hay nada que leer
        config = contenedor / "config"
        temporal = contenedor / "home" / "tmp"

        for carpeta in (trabajo, config, temporal):
            carpeta.mkdir(parents=True)

        if _con_instrucciones(trabajo.resolve()):
            self._anotar("no_listo", envio)
            raise ClaudeNoDisponible("hay un CLAUDE.md en una carpeta de arriba de la temporal: no se envió nada")

        if _dentro_de_repo(trabajo.resolve()):
            self._anotar("no_listo", envio)
            raise ClaudeNoDisponible("la carpeta temporal queda dentro de un repositorio git: no se envió nada")

        archivo = config / "claude-settings.json"
        archivo.write_text(json.dumps(ajustes(), indent=2), encoding="utf-8")
        env = minimal_env(contenedor)
        env.update(delegar.entorno_de_sesion(sesion or contenedor / "home"))
        env.update({"TEMP": str(temporal), "TMP": str(temporal), "TMPDIR": str(temporal), "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1"})
        orden = [*comando(ejecutable, archivo, self.modelo), "--", envio]
        secretos, salida, codigo, resultado = [], "", None, "ok"

        try:
            with delegar.candado_de_sesion(sesion), delegar.sesion_propia(sesion) as secretos:
                try:
                    codigo, salida = ejecutor(orden, trabajo, env, self.tope_s)
                except (delegar.TiempoAgotado, subprocess.TimeoutExpired):
                    resultado = "tiempo"
        except delegar.DelegacionError as error:
            self._anotar("no_listo", envio)
            raise ClaudeNoDisponible(str(error)) from None
        except OSError as error:
            self._anotar("error", envio)
            raise ClaudeNoDisponible(f"no se pudo lanzar Claude Code ({type(error).__name__})") from None

        if resultado == "tiempo":
            self._anotar("tiempo", envio)
            raise ClaudeNoDisponible(f"Claude Code pasó del tope de {self.tope_s} s")

        if codigo != 0:
            self._anotar("error", envio)
            raise ClaudeNoDisponible(f"Claude Code terminó con código {codigo}")

        if delegar.contiene_secreto(secretos, salida):
            self._anotar("rechazado", envio)
            raise ClaudeNoDisponible("la sesión del delegado apareció en la respuesta: la descarté. Cierra esa sesión y "
                                     "vuelve a iniciarla")

        respuesta = redact(salida.strip())[0][:TOPE_RESPUESTA]

        if len(respuesta) <= TOPE_AVISO and AVISO_SESION.search(respuesta):
            self._anotar("aviso_sesion", envio)
            raise ClaudeNoDisponible(f"Claude Code no contestó, avisó: «{' '.join(respuesta.split())}». Revisa la sesión "
                                     "del delegado (test\\manual\\check_delegar.py --iniciar-sesion) o espera al cupo")

        self._anotar("ok" if respuesta else "vacia", envio)

        if not respuesta:
            raise ClaudeNoDisponible("Claude Code no devolvió nada")

        return respuesta

    def _anotar(self, resultado, envio):
        """Una línea sin contenido: origen, resultado, tamaño y hash de lo enviado."""
        ruta = Path(self.bitacora or paths.DELEGATE_LOG_FILE)

        try:
            ruta.parent.mkdir(parents=True, exist_ok=True)
            fila = {"fecha": datetime.now().isoformat(timespec="seconds"), "origen": ORIGEN, "resultado": resultado,
                    "caracteres": len(envio), "sha256": hashlib.sha256(envio.encode("utf-8")).hexdigest()}

            with open(ruta, "a", encoding="utf-8") as f:
                f.write(json.dumps(fila, ensure_ascii=False) + "\n")
        except OSError:
            pass                                            # la bitácora de esta línea no tumba la respuesta

"""El cliente de Gemini CLI de 2.x (flag asia_2_x): tu plan de Google AI Pro por el Gemini CLI, en **modo solo respuesta**.
Igual que Claude por /delegar (core/x2/claude_delegado.py): no usa la API ni claves, solo el inicio de sesión que hiciste tú.

Orden del escalón 2 (core/x2/cableado.py): OpenRouter :free → Gemini CLI → Gemini API gratis. Este es el del medio.

Qué hace, y qué NO afirma:
- Sin repo y sin archivos: corre en una carpeta temporal vacía y nueva, con una carpeta de sesión PROPIA de Asia como HOME (nunca tu
  carpeta personal: ni tu ~/.gemini, ni su GEMINI.md, ni tus extensiones ni tus servidores MCP). Ahí guarda su inicio de sesión
  la primera vez que corres scripts\\x2\\iniciar_sesion_gemini_cli.ps1.
- Sin herramientas: en cada corrida se reescribe la configuración de esa sesión con todas las herramientas conocidas EXCLUIDAS, sin
  servidores MCP, con la telemetría y las estadísticas de uso apagadas. Es un seguro doble (el CLI también corre sin pedir
  aprobaciones y la carpeta está vacía); los nombres de herramientas y de claves de configuración de cada versión del CLI NO están
  verificados aquí: por eso la carpeta vacía y el HOME aparte son la defensa que no depende de ellos.
- Tope de tiempo (se mata todo el árbol de procesos). Entorno mínimo, sin claves (si hubiera GEMINI_API_KEY en tu entorno, no pasa).
- Antes de enviar: sin secretos ni rutas absolutas ni tu nombre (va «el usuario»). Lo sensible, emocional, confidencial, las
  reuniones, la memoria, el código de tus apps, el modo local y las etiquetas ajenas (web, correo, archivos, proyectos) **nunca salen**,
  aunque quien llame se equivoque: el cliente lo vuelve a comprobar.
- La respuesta vuelve como texto; si trae un token de la sesión se descarta. Bitácora sin contenido (logs/delegaciones.jsonl con
  origen «gemini-cli:solo-respuesta»; el envío también queda en logs/external_audit.jsonl).
El permiso («sí») lo pide el motor por cada proveedor de la cadena, como siempre.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

from providers.capa import Proveedor

from core import confidential, delegar, flag_2x, paths
from core.audit import log_external_send
from core.secrets_filter import redact
from core.x2 import comun, niveles, sensible
from core.x2 import proveedores as pv
from tools.sandbox import minimal_env

NOMBRE = "gemini-cli"
# Google ya no deja entrar en Gemini CLI con una cuenta personal ni con AI Pro: el escalón queda cerrado y en su lugar va la API de
# AI Studio (core/x2/cableado.py, GEMINI_API_KEY). El cliente se conserva por si vuelve a haber una forma de entrar.
ABIERTO = False
CERRADO = ("Gemini CLI no está disponible (Google ya no admite cuentas personales ni AI Pro); el respaldo es la API de AI Studio "
           "(GEMINI_API_KEY)")
ORIGEN = "gemini-cli:solo-respuesta"
CLAVE = "gemini_cli_2x"                       # settings: {"ruta": ".exe o .js", "node": "node.exe", "modelo": "", "tope_s": 120}
TOPE_S = 120
MAX_TOPE_S = 600
TOPE_ENVIO = niveles.TOPE_CLAUDE
TOPE_RESPUESTA = 8000
CARPETA_SESION = "gemini-sesion"              # al lado de la sesión de /delegar, fuera de Asia y de tu carpeta personal
PUBLICAS = frozenset({"usuario", "publica"})  # lo único que puede ver: lo que tecleaste o es público (ni archivos ni proyectos)
SIEMPRE_FUERA = frozenset({"emocional", "reunion", "memoria", "secreto", "secretos", "afecto", "cifrado", "salud", "reservado", "sensible",
                           "confidencial", "privado", "privada", "personal", "datos_personales", "codigo_apps", "apps", "nombre", "codigo"})
INSTRUCCION = ("Eres Asia, el asistente personal del usuario: responde como Asia, en primera persona y en el idioma de la pregunta, "
               "solo con texto. No tienes herramientas, archivos ni red: no intentes usarlas ni pidas acceso. No comentes nada sobre "
               "confidencialidad, memoria, cuentas, sesiones, planes ni sobre cómo se te consulta; responde solo a la pregunta.")
# Herramientas conocidas del CLI (los nombres cambian entre versiones: lista amplia, sin verificar contra la tuya).
HERRAMIENTAS = ("run_shell_command", "read_file", "write_file", "replace", "list_directory", "glob", "search_file_content", "grep", "grep_search",
                "read_many_files", "web_fetch", "google_web_search", "save_memory", "write_todos", "activate_skill", "ask_user",
                "enter_plan_mode", "exit_plan_mode", "shell", "edit", "read_many")
MODELO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\-]{0,63}$")
CREDENCIALES = ("oauth_creds.json",)          # lo que deja el inicio de sesión con Google


class GeminiCliNoDisponible(Exception):
    """No se envió nada o no hubo respuesta. El mensaje es para ti y nunca lleva el contenido."""


def _config(settings) -> dict:
    c = settings.get(CLAVE) if hasattr(settings, "get") else None
    return c if isinstance(c, dict) else {}


def ajustes_cli(existentes=None) -> dict:
    """La configuración que se escribe en la sesión en cada corrida: sin herramientas, sin MCP, sin telemetría ni estadísticas de uso.
    Conserva lo que dejó el inicio de sesión (el tipo de autenticación); lo demás se pisa. Las dos formas de las claves (con y sin
    «privacy», con y sin «tools») van juntas porque cada versión del CLI lee una."""
    base = dict(existentes) if isinstance(existentes, dict) else {}
    base.update({
        "privacy": {"usageStatisticsEnabled": False}, "usageStatisticsEnabled": False,
        "telemetry": {"enabled": False},
        "tools": {"exclude": list(HERRAMIENTAS), "core": []}, "excludeTools": list(HERRAMIENTAS),
        "mcpServers": {}, "mcp": {"allowed": [], "excluded": ["*"]},
        "checkpointing": {"enabled": False},
        "general": {"disableAutoUpdate": True, "disableUpdateNag": True, "checkpointing": {"enabled": False}},
        "hooks": {}, "hooksConfig": {"enabled": False}, "extensions": {"disabled": ["*"]},
        "context": {"fileName": ["ASIA_SIN_CONTEXTO.md"]},
    })
    return base


def _fuera(real: Path, otra: Path) -> bool:
    try:
        real.relative_to(otra)
        return False
    except ValueError:
        return True


def carpeta_de_sesion(carpeta=None) -> Path:
    """La carpeta HOME propia del CLI, comprobada: no es tu carpeta personal ni la contiene, no está dentro de Asia, sin enlaces."""
    pedida = Path(os.path.abspath(carpeta or paths.DELEGATE_SESSION_DIR.parent / CARPETA_SESION))
    real = pedida.resolve()

    if os.path.normcase(real) != os.path.normcase(pedida) or delegar._es_enlace(pedida) or delegar._es_enlace(pedida / ".gemini"):
        raise GeminiCliNoDisponible("la carpeta de sesión de Gemini CLI no puede ser ni contener un enlace")

    casa = Path.home().resolve()

    if real == casa or not _fuera(casa, real):                  # tu carpeta personal o una que la contenga
        raise GeminiCliNoDisponible("Gemini CLI nunca usa tu carpeta personal: la sesión tiene que ser una carpeta propia")

    raiz = Path(paths.PROJECT_ROOT).resolve()

    if not _fuera(real, raiz) or not _fuera(raiz, real):
        raise GeminiCliNoDisponible("la sesión de Gemini CLI tiene que estar fuera de Asia")

    return real


def _tokens(sesion: Path) -> list:
    """Los tokens del inicio de sesión, solo para comprobar que no aparecen en la respuesta."""
    secretos = []

    for nombre in CREDENCIALES:
        try:
            datos = json.loads((sesion / ".gemini" / nombre).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue

        for clave in ("access_token", "refresh_token", "id_token"):
            valor = datos.get(clave) if isinstance(datos, dict) else None

            if isinstance(valor, str) and len(valor) >= 20:
                secretos.append(valor)

    return secretos


def orden_base(settings) -> list:
    """[programa, ...] a lanzar sin shell: un .exe de Gemini CLI, o node.exe + el .js de su paquete. Rutas absolutas que existan y fuera
    de Asia; un .cmd o .bat (el atajo de npm) no vale: lo ejecutaría cmd.exe, que interpreta lo que escribas."""
    c = _config(settings)
    ruta = str(c.get("ruta") or "").strip()

    if not ruta:
        raise GeminiCliNoDisponible(f"no sé dónde está Gemini CLI: pon su ruta absoluta en {CLAVE}.ruta de tus ajustes "
                                    "(scripts\\x2\\instalar_gemini_cli.ps1 te dice cuál)")

    p = Path(ruta)

    if not p.is_absolute() or not p.is_file():
        raise GeminiCliNoDisponible(f"{CLAVE}.ruta tiene que ser la ruta absoluta de un archivo que exista")

    p = p.resolve()

    if not _fuera(p, Path(paths.PROJECT_ROOT).resolve()) and os.name == "nt":
        raise GeminiCliNoDisponible("Gemini CLI no puede estar dentro de Asia")

    if p.suffix.lower() in (".cmd", ".bat", ".ps1", ".vbs", ".lnk"):
        raise GeminiCliNoDisponible(f"«{p.name}» lo ejecutaría cmd.exe o PowerShell: pon la ruta del .exe o la del .js con {CLAVE}.node")

    if p.suffix.lower() in (".js", ".mjs", ".cjs"):
        nodo = str(c.get("node") or "").strip()
        n = Path(nodo) if nodo else None

        if n is None or not n.is_absolute() or not n.is_file() or n.suffix.lower() != ".exe":
            raise GeminiCliNoDisponible(f"para un .js hace falta {CLAVE}.node: la ruta absoluta de node.exe")

        return [str(n.resolve()), str(p)]

    return [str(p)]


def _tope_s(settings) -> int:
    try:
        return max(10, min(int(_config(settings).get("tope_s", TOPE_S)), MAX_TOPE_S))
    except (TypeError, ValueError):
        return TOPE_S


class GeminiCli(Proveedor):
    """El proveedor del escalón 2 «gemini-cli». `ejecutor`, `localizar` y `sesion` se inyectan en las pruebas."""

    nombre, local = NOMBRE, False
    sin_codigo = True               # el nivel 2 no le manda lo que lleva código (nunca el de tus apps)
    acepta_etiquetas = True
    audita = True                   # la Capa le pasa las etiquetas y él mismo deja su línea en external_audit.jsonl
    origen = ORIGEN

    def __init__(self, settings, nombres=None, ejecutor=None, localizar=None, sesion=None, bitacora=None, base_temporal=None):
        self.settings = settings
        self.nombres = nombres or (lambda: [])
        self.ejecutor, self.localizar, self.sesion = ejecutor, localizar, sesion
        self.bitacora, self.base_temporal = bitacora, base_temporal
        self.ultimo_uso = None

    # ------------------------------------------------------------ lo que nunca sale
    def _negar(self, texto, etiquetas):
        if not flag_2x.activo(self.settings):
            raise GeminiCliNoDisponible(comun.FLAG_APAGADO)

        if comun.modo(self.settings) == "local" or confidential.ollama_is_external(self.settings):
            raise GeminiCliNoDisponible("estás en modo confidencial local: no se envió nada")

        etiquetas = frozenset(pv._plano_texto(e) for e in (etiquetas or ()))

        if not etiquetas or not etiquetas <= PUBLICAS or etiquetas & {pv._plano_texto(e) for e in SIEMPRE_FUERA}:
            raise GeminiCliNoDisponible("sus etiquetas no son de lo tuyo público (solo lo que tecleaste): no se envió nada")

        if sensible.motivo(texto) or sensible.motivo(niveles.para_enviar(texto)) or sensible.es_emocional(texto):
            raise GeminiCliNoDisponible("parece sensible, emocional o lleva un secreto: eso no sale por aquí")

    def _preparar(self, texto, etiquetas) -> str:
        self._negar(texto, etiquetas)
        envio = pv.sin_nombre(niveles.para_enviar(texto), self.nombres()).strip()

        if not envio:
            raise GeminiCliNoDisponible("no hay nada que enviar")

        if len(envio) > TOPE_ENVIO:
            raise GeminiCliNoDisponible(f"pasa de {TOPE_ENVIO} caracteres: no se envió nada")

        return envio

    # ------------------------------------------------------------ Proveedor
    def disponible(self) -> bool:
        """Solo mira que esté abierto y puesto en tus ajustes: no lanza nada."""
        return ABIERTO and bool(_config(self.settings).get("ruta")) and flag_2x.activo(self.settings)

    def motivo_no_disponible(self) -> str:
        return "" if self.disponible() else CERRADO

    def completar(self, mensajes, etiquetas=(), autorizacion="motor", **opciones) -> str:
        texto = "\n\n".join(str(m.get("content", "")) for m in mensajes if m.get("role") != "system" and isinstance(m, dict))
        sistema = "\n\n".join(str(m.get("content", "")) for m in mensajes if isinstance(m, dict) and m.get("role") == "system")
        return self(f"{sistema}\n\n{texto}".strip() if sistema else texto, etiquetas)

    def __call__(self, texto, etiquetas=None) -> str:
        envio = self._preparar(texto, etiquetas)
        ejecutor = self.ejecutor or delegar.ejecutor_real
        ok, lanzado = False, []

        try:
            base = self.localizar(self.settings) if self.localizar else orden_base(self.settings)
            sesion = carpeta_de_sesion(self.sesion)

            if not (sesion / ".gemini").is_dir() or not any((sesion / ".gemini" / n).is_file() for n in CREDENCIALES):
                raise GeminiCliNoDisponible("falta iniciar sesión de Gemini CLI: corre scripts\\x2\\iniciar_sesion_gemini_cli.ps1")
        except GeminiCliNoDisponible:
            self._anotar("no_listo", envio)
            raise

        ruta_base = Path(self.base_temporal) if self.base_temporal else paths.DELEGATE_SESSION_DIR.parent / "respuestas"
        ruta_base.mkdir(parents=True, exist_ok=True)
        contenedor = Path(tempfile.mkdtemp(prefix="asia-gemini-", dir=ruta_base))

        try:
            respuesta = self._correr(envio, contenedor, base, sesion, ejecutor, lanzado)
            ok = True
            return respuesta
        except GeminiCliNoDisponible:
            raise
        except Exception:
            self._anotar("error", envio)
            raise
        finally:
            shutil.rmtree(contenedor, ignore_errors=True)

            if lanzado:                     # solo si de verdad se llamó al CLI (un candado ocupado o un GEMINI.md arriba no cuentan)
                try:
                    log_external_send(NOMBRE, None, set(etiquetas or ()), [{"role": "user", "content": envio}], "motor de permisos", ok=ok,
                                      origen=ORIGEN)
                except OSError:
                    pass

    def _correr(self, envio, contenedor, base, sesion, ejecutor, lanzado=None) -> str:
        trabajo, temporal = contenedor / "trabajo", contenedor / "tmp"

        for carpeta in (trabajo, temporal, trabajo / ".gemini"):
            carpeta.mkdir(parents=True)

        # El CLI busca .env hacia arriba desde la carpeta de trabajo (y puede cargar GEMINI_API_KEY, un proyecto de Google Cloud o un
        # GEMINI_SYSTEM_MD de TU carpeta personal). Uno vacío aquí detiene esa búsqueda.
        (trabajo / ".gemini" / ".env").write_text("", encoding="utf-8")
        (trabajo / ".env").write_text("", encoding="utf-8")

        if _en_repo(trabajo.resolve()):
            self._anotar("no_listo", envio)
            raise GeminiCliNoDisponible("la carpeta temporal queda dentro de un repositorio git: no se envió nada")

        if any((t / n).exists() for t in [trabajo.resolve(), *trabajo.resolve().parents] for n in ("GEMINI.md", "ASIA_SIN_CONTEXTO.md")):
            self._anotar("no_listo", envio)
            raise GeminiCliNoDisponible("hay un GEMINI.md en una carpeta de arriba de la temporal: no se envió nada")

        archivo = sesion / ".gemini" / "settings.json"

        try:
            previo = json.loads(archivo.read_text(encoding="utf-8-sig")) if archivo.is_file() else {}
        except (OSError, ValueError):
            previo = {}

        archivo.write_text(json.dumps(ajustes_cli(previo), indent=2), encoding="utf-8")
        env = minimal_env(contenedor)
        env.update({"HOME": str(sesion), "USERPROFILE": str(sesion), "APPDATA": str(sesion / "AppData" / "Roaming"),
                    "LOCALAPPDATA": str(sesion / "AppData" / "Local"), "TEMP": str(temporal), "TMP": str(temporal), "TMPDIR": str(temporal),
                    "GEMINI_TELEMETRY_ENABLED": "false", "NO_COLOR": "1", "GEMINI_SANDBOX": "false", "DEBUG": "", "GEMINI_SYSTEM_MD": "false"})

        for var in ("APPDATA", "LOCALAPPDATA"):
            Path(env[var]).mkdir(parents=True, exist_ok=True)

        modelo = str(_config(self.settings).get("modelo") or "").strip()

        if modelo and not MODELO.match(modelo):         # un valor como «--yolo» se leería como una opción del CLI
            self._anotar("no_listo", envio)
            raise GeminiCliNoDisponible(f"{CLAVE}.modelo no parece el nombre de un modelo: no se envió nada")

        orden = [*base, *(["-m", modelo] if modelo else []), "-p", f"{INSTRUCCION}\n\n{envio}"]
        secretos, salida, codigo, resultado = _tokens(sesion), "", None, "ok"

        try:
            with delegar.candado_de_sesion(sesion):
                try:
                    if lanzado is not None:
                        lanzado.append(True)

                    codigo, salida = ejecutor(orden, trabajo, env, _tope_s(self.settings))
                except (delegar.TiempoAgotado, subprocess.TimeoutExpired):
                    resultado = "tiempo"
        except delegar.DelegacionError as error:
            self._anotar("no_listo", envio)
            raise GeminiCliNoDisponible(str(error)) from None
        except OSError as error:
            self._anotar("error", envio)
            raise GeminiCliNoDisponible(f"no se pudo lanzar Gemini CLI ({type(error).__name__})") from None

        if resultado == "tiempo":
            self._anotar("tiempo", envio)
            raise GeminiCliNoDisponible(f"Gemini CLI pasó del tope de {_tope_s(self.settings)} s")

        if codigo != 0:
            self._anotar("error", envio)
            raise GeminiCliNoDisponible(f"Gemini CLI terminó con código {codigo}")

        secretos += _tokens(sesion)            # por si renovó el inicio de sesión durante la corrida

        if delegar.contiene_secreto(secretos, salida):
            self._anotar("rechazado", envio)
            raise GeminiCliNoDisponible("la sesión de Gemini CLI apareció en la respuesta: la descarté. Vuelve a iniciar sesión")

        respuesta = redact(salida.strip())[0][:TOPE_RESPUESTA]
        self._anotar("ok" if respuesta else "vacia", envio)

        if not respuesta:
            raise GeminiCliNoDisponible("Gemini CLI no devolvió nada")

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
            pass


def _en_repo(carpeta: Path) -> bool:
    return any((t / ".git").exists() or delegar._es_bare(t) for t in [carpeta, *carpeta.parents])

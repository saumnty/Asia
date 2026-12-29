import json
import os
import re
import subprocess
from pathlib import Path

from core import programas
from core.atomic_write import write_json_atomic
from core.paths import APPS_FILE, APPS_LEARNED_NAME
from tools.app_resolver import clarification, close_app, find_start_app, is_alias, normalize, resolve_known_app


# "explorer.exe shell:AppsFolder\<AppID>" (o solo "shell:AppsFolder\<AppID>").
APPS_FOLDER_PATTERN = re.compile(
    r"^\s*(?:explorer(?:\.exe)?\s+)?shell:AppsFolder\\(?P<app_id>\S+)\s*$",
    re.IGNORECASE
)


def launch(entry: str):
    """Abre una entrada de apps.json sin pasar por un shell.

    Así ningún carácter del texto (&, |, ;) se interpreta como otro comando.
    """
    match = APPS_FOLDER_PATTERN.match(entry)

    if match:
        explorer = programas.explorador()

        if not explorer:
            raise FileNotFoundError("no encuentro el Explorador de Windows")

        subprocess.Popen([
            explorer,
            f"shell:AppsFolder\\{match.group('app_id')}"
        ])
        return

    program = target_of(entry)

    if not program:
        # Nunca el nombre suelto: Windows lo buscaría primero en la carpeta actual.
        raise FileNotFoundError(f"no encuentro «{entry}» en el PATH ni entre las apps registradas")

    # La app abre en tu carpeta personal, no en la de donde llamaste a Asia: lo que ella lance por nombre
    # (el atajo .cmd de un programa, una terminal) no toma nada del proyecto.
    os.startfile(program, cwd=str(Path.home()))


# "spotify:", "ms-settings:". Dos letras o más: "C:" es una unidad. "file:" admite rutas relativas.
URI_PATTERN = re.compile(r"^(?!file:)[A-Za-z][A-Za-z0-9+.\-]+:", re.IGNORECASE)
APP_PATHS_KEY = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"


def target_of(entry: str) -> str | None:
    """Qué se le da a Windows para abrir una entrada: una dirección ("spotify:"), una ruta absoluta o la ruta
    completa de un nombre ("chrome", "code"). None: una ruta relativa o un nombre que no se encontró."""
    if URI_PATTERN.match(entry):
        return entry

    if os.path.isabs(entry):
        # En Windows, "\carpeta\x.exe" depende de la unidad actual.
        return entry if os.name != "nt" or os.path.splitdrive(entry)[0] else None

    if any(separator in entry for separator in ("/", os.sep, ":")):
        return None

    return programas.buscar(entry) or registered_app(entry)


def registry_values(name: str) -> list:
    """Lo que dicen las "App Paths" del registro para name.exe: la tuya y luego la del equipo."""
    if os.name != "nt":
        return []

    import winreg

    values = []

    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            values.append(winreg.QueryValue(root, f"{APP_PATHS_KEY}\\{name}"))
        except OSError:
            continue

    return values


def registered_app(name: str) -> str | None:
    """Las apps que no están en el PATH ("chrome") se registran en "App Paths". Solo vale una ruta absoluta
    de un archivo que exista."""
    if not name.lower().endswith(".exe"):
        name += ".exe"

    for value in registry_values(name):
        path = os.path.expandvars(str(value or "").strip().strip('"'))

        if os.path.isabs(path) and os.path.splitdrive(path)[0] and Path(path).is_file():
            return path

    return None


class Comprobacion:
    """Antes y después de lanzar una app: sus ventanas (core/apps_verificadas.py)."""

    def __init__(self, av, api, quien, espera=None):
        self.av, self.api, self.quien = av, api, quien
        self.espera = av.ESPERA_S if espera is None else espera

    def antes(self):
        return self.av.ventanas(self.api, self.quien)

    def mensaje(self, shown, antes):
        resultado = self.av.esperar(self.api, self.quien, antes, self.espera)
        return self.av.mensaje(shown, resultado, self.espera)


class AppTool:
    def __init__(self, config_file=APPS_FILE, learned_file=None):
        self.config_file = Path(config_file)
        # Las apps que se encuentran en el menú Inicio se guardan aparte
        # (apps_learned.json, en .gitignore): apps.json es del repositorio y
        # aprenderlas ahí lo dejaba con cambios sin commitear.
        self.learned_file = Path(learned_file) if learned_file else self.config_file.with_name(APPS_LEARNED_NAME)
        # La app aproximada que espera un "sí" ("¿Abro Outlook? s/N"): (nombre, comando, claves que aprender).
        self.pending = None
        # Los de Brain, si los pone; sin ellos, puente usa los de Asia (settings.json y los de la sesión).
        self.settings = None
        # Solo pruebas: la capa de ventanas (o una función que la da); por defecto, la de Windows.
        self.api_ventanas = None

    def load_apps(self):
        if not self.config_file.exists():
            return {}

        with open(self.config_file, "r", encoding="utf-8-sig") as f:
            return json.load(f)

    def save_apps(self, apps):
        self.config_file.parent.mkdir(parents=True, exist_ok=True)

        # Atómico: un corte a mitad de la escritura no deja apps.json vacío.
        write_json_atomic(self.config_file, apps, ensure_ascii=False, indent=4)

    def load_learned(self):
        """Apps aprendidas del menú Inicio; {} si el archivo falta o está roto."""
        try:
            with open(self.learned_file, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError):
            return {}

        return data if isinstance(data, dict) else {}

    def learn(self, key, command):
        learned = self.load_learned()
        learned[key] = command
        self.learned_file.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(self.learned_file, learned, ensure_ascii=False, indent=4)

    def known_apps(self):
        """apps.json y las aprendidas; si una clave está en los dos, gana apps.json."""
        return {**self.load_learned(), **self.load_apps()}

    def display_name(self, key, apps):
        """El primer nombre con que apps.json (y luego lo aprendido) abre ese comando:
        "notepad" se dice "bloc de notas", que va antes en apps.json."""
        command = apps.get(key)
        names = [*self.load_apps(), *self.load_learned()]
        return next((name for name in names if apps.get(name) == command), key)

    def take_pending(self):
        """La app que esperaba confirmación; se olvida en el mensaje siguiente, diga lo que diga."""
        pending, self.pending = self.pending, None
        return pending

    def open_pending(self, pending):
        shown, command, keys = pending
        # Con el flag asia_2_0, una regla prohibido escrita después de la pregunta también lo para.
        vetoed = self.vetoed(shown, command, keys)

        if vetoed:
            return vetoed

        for key in keys:
            self.learn(key, command)

        return self.start(shown, command)

    def start(self, shown, command):
        comprueba = self.comprueba_ventanas()           # asia_2_x en Windows: se dice si apareció o no, o que no se pudo ver
        comprobacion, antes = (self.comprobacion(command) if comprueba else None), None

        if comprobacion:
            try:
                antes = comprobacion.antes()
            except Exception:
                comprobacion = None         # no poder mirar no impide abrir la app

        try:
            launch(command)
        except Exception as e:
            return f"No pude abrir {shown}. Error: {e}"

        # Con el flag asia_2_x: mira si apareció su ventana. Un fallo aquí nunca cambia que se abrió.
        if comprobacion:
            try:
                return comprobacion.mensaje(shown, antes)
            except Exception:
                pass

        if comprueba:
            return f"Abriendo {shown}, pero no puedo comprobar si apareció su ventana."

        return f"Abriendo {shown}."

    def comprueba_ventanas(self) -> bool:
        """Con el flag asia_2_x y en Windows."""
        from core import flag_2x

        settings = self.settings

        if settings is None:        # Brain no los pone: los de Asia (settings.json sobre defaults.json)
            try:
                from config.settings_manager import SettingsManager

                settings = SettingsManager()
            except Exception:
                return False

        return flag_2x.activo(settings) and (self.api_ventanas is not None or os.name == "nt")

    def comprobacion(self, command):
        """Lo que sabe mirar si la ventana de esta app aparece, o None si no se puede saber cuál es."""
        try:
            from core import apps_verificadas as av

            quien = av.identidad(command, target_of)

            if quien is None:
                return None

            api = self.api_ventanas
            api = api() if callable(api) else api

            if api is None:
                from core import hide_windows

                api = hide_windows.default_api()
        except Exception:
            return None

        return Comprobacion(av, api, quien)

    def open_app(self, app_name: str):
        """Abre una app de apps.json o del menú Inicio (Get-StartApps).

        El nombre lo extrae el LLM, así que nunca se ejecuta como comando:
        si no corresponde a una app conocida, no se abre nada.
        """
        if not isinstance(app_name, str) or not app_name.strip():
            return "No encontré qué aplicación abrir."

        apps = self.known_apps()
        app_key = app_name.lower().strip()

        # Primero el nombre exacto o una variante conocida ("notebook"), luego
        # el menú Inicio y, al final, un nombre casi igual de apps.json: así
        # "notepad++", si está instalado, no se abre como "notepad".
        self.pending = None
        known = resolve_known_app(app_name, apps)

        # Exacta o variante conocida: se abre. Se dice qué app es ("bloc de notas", no "notepad").
        if known:
            shown = self.display_name(known, apps)
            return self.vetoed(shown, apps[known], [app_name, known]) or self.start(shown, apps[known])

        found = find_start_app(app_key)

        if found:
            command = f"explorer.exe shell:AppsFolder\\{found['appid']}"
            name = found.get("name") or app_name

            if normalize(name) == normalize(app_name):
                vetoed = self.vetoed(name, command, [app_name])

                if vetoed:
                    return vetoed

                self.learn(app_key, command)
                return self.start(name, command)

            # "look" está dentro de "Outlook": se pregunta, y si se confirma se aprende
            # "outlook", no "look" (abría Outlook al decir "el look de notas").
            return self.ask(name, command, [normalize(name), *self.alias(app_key, name)], said=app_name)

        close = close_app(app_name, apps)

        if close:
            return self.ask(self.display_name(close, apps), apps[close], [*self.alias(app_key, close)],
                            said=app_name, also=[close])

        return clarification(app_name, apps)

    @staticmethod
    def names_for_rules(shown, command, names):
        """Todo lo que nombra a la app, para compararlo con una regla prohibido (flag asia_2_0): lo dicho, la
        clave de apps.json, el nombre mostrado, el comando y su programa ("notepad" de "notepad.exe")."""
        program = re.split(r"[\\/]", str(command or "").split()[0] if str(command or "").split() else "")[-1]
        stem = program[:-4] if program.lower().endswith(".exe") else program
        return [n for n in dict.fromkeys([*names, shown, command, program, stem, stem and stem + ".exe"]) if n]

    def vetoed(self, shown, command, names):
        """Abrir sin preguntar (nombre exacto): solo con el flag asia_2_0, una regla prohibido lo para."""
        from core.permissions import puente

        return puente.vetado("open_app", shown, settings=getattr(self, "settings", None),
                             alias=self.names_for_rules(shown, command, names))

    def ask(self, shown, command, keys, said=None, also=()):
        """Una coincidencia aproximada no se abre sin un "sí": "¿Abro Outlook? s/N"."""
        # El motor de permisos (core/permissions/puente.py): sin el flag asia_2_0 solo lo para una política
        # fija; con él, también una regla prohibido que nombre la app por cualquiera de sus nombres.
        from core.permissions import puente

        names = [n for n in (said, *also, *keys) if n]
        forbidden = puente.antes("open_app", shown, settings=getattr(self, "settings", None),
                                 alias=self.names_for_rules(shown, command, names))

        if forbidden:
            return forbidden

        self.pending = (shown, command, keys)
        return f"¿Abro {shown}? s/N"

    @staticmethod
    def alias(said, name):
        """[said] si, confirmado, vale como otro nombre de la app: un error de Whisper que
        se repite ("block de notas") pregunta una sola vez. Una parte del nombre, no."""
        return [said] if is_alias(said, name) else []

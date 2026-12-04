import json
import sys
from pathlib import Path

from core.atomic_write import write_json_atomic, write_text_atomic
from core.paths import DATA_DIR, DEFAULTS_FILE, SETTINGS_FILE

# La última copia buena de defaults.json y settings.json (fuera de git: data/config_buena/ está en .gitignore).
GOOD_COPY_DIR = DATA_DIR / "config_buena"


class ConfigError(Exception):
    """Un JSON de config que no se puede leer: el mensaje dice archivo, línea y columna."""


def parse_json(path: Path, text: str) -> dict:
    """El objeto JSON de text (leído de path). Si está roto, ConfigError con archivo, línea y columna."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise ConfigError(f"{path} tiene un error en la línea {error.lineno}, columna {error.colno} "
                          f"({error.msg})") from None

    if not isinstance(data, dict):
        raise ConfigError(f"{path} no es un objeto JSON ({{…}})")

    return data


def read_text(path: Path) -> str | None:
    """El texto de path, o None si no existe."""
    if not path.exists():
        return None

    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise ConfigError(f"{path} no es texto UTF-8") from None


def read_json(path: Path) -> dict:
    """El JSON de path ({} si no existe). Si está roto, ConfigError con archivo, línea y columna."""
    text = read_text(path)
    return {} if text is None else parse_json(path, text)


class SettingsManager:
    """Configuración en dos niveles.

    - config/defaults.json: valores por defecto (versionado).
    - config/settings.json: cambios locales del usuario (no versionado).
      Es el único archivo que escribe set().

    Los valores locales tienen prioridad. Los diccionarios se combinan un
    nivel, así que basta con sobrescribir la clave que se quiera cambiar
    (p. ej. un solo límite de context_limits).

    Encima de los dos van los valores de sesión (overrides): los flags de la
    CLI (--provider, --project, --no-stream) valen solo para esa ejecución y
    no se escriben en ningún archivo. Son de la clase porque cada parte de
    Asia crea su propio SettingsManager.

    Un JSON roto no tumba Asia: avisa (archivo y línea) y usa la última copia
    buena (data/config_buena/), que se guarda cada vez que el archivo se lee
    bien. El archivo roto no se toca. Sin copia: settings.json roto vale {}
    (quedan los valores por defecto); defaults.json roto sale con un mensaje.
    """

    overrides: dict = {}
    # Avisos ya mostrados en este proceso, y la última copia guardada de cada archivo (para no reescribirla).
    _warned: set = set()
    _saved: dict = {}

    def __init__(self, defaults_path=DEFAULTS_FILE, path=SETTINGS_FILE, good_copy_dir=None):
        self.defaults_path = Path(defaults_path)
        self.path = Path(path)
        self.good_copy_dir = Path(good_copy_dir) if good_copy_dir else self._default_good_copy_dir()

    def _default_good_copy_dir(self) -> Path:
        """data/config_buena para los archivos de Asia; junto a otros archivos (pruebas), su carpeta .config_buena."""
        if self.defaults_path == Path(DEFAULTS_FILE) and self.path == Path(SETTINGS_FILE):
            return GOOD_COPY_DIR
        return self.path.parent / ".config_buena"

    def _good_copy(self, path: Path) -> Path:
        return self.good_copy_dir / path.name

    def _remember_good(self, path: Path, text: str):
        """Guarda text (el de path, que se leyó bien) como última copia buena, si cambió. Si no se puede, sigue."""
        try:
            copy = self._good_copy(path)
            key = str(copy)

            if SettingsManager._saved.get(key) == text:
                return

            if not (copy.exists() and copy.read_text(encoding="utf-8-sig") == text):
                copy.parent.mkdir(parents=True, exist_ok=True)
                write_text_atomic(copy, text)

            SettingsManager._saved[key] = text
        except OSError:
            pass

    def _warn(self, message: str):
        if message in SettingsManager._warned:
            return
        SettingsManager._warned.add(message)
        print(f"[config] {message}", file=sys.stderr)

    def _read_config(self, path: Path, required: bool) -> dict:
        """El JSON de path; si está roto, la última copia buena (con aviso). Sin copia: {} si no es
        imprescindible; si lo es (defaults.json), sale con el mensaje, sin traceback."""
        try:
            text = read_text(path)
            data = {} if text is None else parse_json(path, text)
        except ConfigError as error:
            copy = self._good_copy(path)

            try:
                good = read_json(copy)
            except ConfigError:
                good = None

            if good is not None and copy.exists():
                self._warn(f"{error}. Arranco con la última copia buena ({copy}). Corrige {path.name} a mano; "
                           "no lo he tocado.")
                return good

            if required:
                raise SystemExit(f"Asia no puede arrancar: {error}. No hay copia buena guardada. "
                                 f"Corrige {path.name} a mano (o recupéralo con git checkout).")

            self._warn(f"{error}. No hay copia buena: sigo con los valores por defecto. Corrige {path.name} "
                       "a mano; no lo he tocado.")
            return {}

        if data:
            self._remember_good(path, text)

        return data

    def load(self):
        data = self._read_config(self.defaults_path, required=True)

        for key, value in self._read_config(self.path, required=False).items():
            if isinstance(value, dict) and isinstance(data.get(key), dict):
                data[key] = {**data[key], **value}
            else:
                data[key] = value

        return {**data, **SettingsManager.overrides}

    @classmethod
    def set_overrides(cls, values: dict):
        cls.overrides = dict(values)

    def get(self, key, default=None):
        data = self.load()
        return data.get(key, default)

    def ignored_dirs(self, include_tests=False) -> set[str]:
        names = set(self.get("ignored_dirs", []))

        if include_tests:
            names |= set(self.get("test_dirs", []))

        return {name.lower() for name in names}

    def test_dirs(self) -> set[str]:
        return {name.lower() for name in self.get("test_dirs", [])}

    def code_extensions(self) -> set[str]:
        return {ext.lower() for ext in self.get("code_extensions", [])}

    def text_extensions(self) -> set[str]:
        """Extensiones que Asia puede leer, buscar e indexar: código y texto."""
        return self.code_extensions() | {
            ext.lower() for ext in self.get("text_extensions", [])
        }

    def set(self, key, value):
        try:
            data = read_json(self.path)
        except ConfigError as error:
            # Reescribirlo con solo esta clave borraría el resto: vale para esta sesión y el archivo no se toca.
            self._warn(f"{error}. No guardo «{key}» para no perder lo demás: vale solo en esta sesión. "
                       f"Corrige {self.path.name} a mano.")
            SettingsManager.overrides[key] = value
            return

        data[key] = value

        self.path.parent.mkdir(parents=True, exist_ok=True)

        # Atómico: un corte a mitad de la escritura no deja settings.json vacío.
        write_json_atomic(self.path, data, indent=4, ensure_ascii=False)

        # Un cambio explícito del usuario ("usa gemini") gana al flag de la
        # CLI durante el resto de la sesión.
        SettingsManager.overrides.pop(key, None)

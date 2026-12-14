import os
from pathlib import Path

from config.settings_manager import SettingsManager
from core.atomic_write import write_bytes_atomic, write_text_atomic
from core.paths import es_de_afecto, iter_files
from tools.apply_changes_tool import ApplyChangesTool, real_path


class FileTool:
    def __init__(self, apply_changes_tool=None):
        # Carpeta desde la que se llamó a Asia: las rutas relativas que da el
        # usuario se resuelven contra ella.
        self.base_dir = Path.cwd()
        self.settings = SettingsManager()
        self.apply_changes_tool = apply_changes_tool or ApplyChangesTool()

    def is_inside_base_dir(self, path: Path) -> bool:
        return path.resolve().is_relative_to(self.base_dir.resolve())

    def vetoed(self, action, path: Path, said=""):
        """Crear o anexar dentro de la carpeta no pregunta: solo con el flag asia_2_0, una política fija o una
        regla prohibido lo para (core/permissions/puente.py)."""
        from core.permissions import puente

        return puente.vetado(action, str(path.resolve()), settings=getattr(self, "settings", None),
                             alias=(str(said),) if said else ())

    def protected(self, action, path: Path):
        """El motivo si path es un archivo protegido de Asia (config/defaults.json…), con o sin el flag asia_2_0;
        ni se escribe ni se propone. None si no lo es."""
        from core.permissions import puente

        return puente.protegido(action, path, settings=getattr(self, "settings", None))

    def read_refused(self, path: Path):
        """El motivo si path es un archivo que no se lee ni se muestra (config/settings.json), con o sin el flag."""
        from core.permissions import puente

        return puente.protegido_lectura(path, settings=getattr(self, "settings", None))

    @staticmethod
    def canonical(path: Path) -> Path:
        """La ruta que de verdad se abriría: absoluta, sin flujos de NTFS ("::$DATA"), sin "." ni espacios al final
        de cada parte (Windows los quita), sin prefijo largo ("\\\\?\\"), con ".." resuelto y siguiendo enlaces
        simbólicos y uniones. La misma que vuelve a resolver "confirmar cambio" (tools/apply_changes_tool.py)."""
        return real_path(path)

    @staticmethod
    def _always_ask_reason(path: Path) -> str | None:
        """Por qué crear o anexar en esa ruta (ya canónica) pregunta siempre, con o sin el flag asia_2_0: la
        carpeta .git (sus hooks se ejecutan solos), un archivo que se ejecuta solo (las listas del motor) o la
        memoria (memory/memory.json, o la de Asia donde esté). None si no."""
        from core import paths
        from core.permissions.engine import se_ejecuta_solo

        lowered = [part.lower() for part in path.parts]

        if ".git" in lowered:
            return "está en la carpeta .git (sus hooks se ejecutan solos)"

        if se_ejecuta_solo(path):
            return "es un archivo que se ejecuta solo"

        memoria = Path(os.path.realpath(paths.MEMORY_FILE))

        if lowered[-2:] == ["memory", "memory.json"] \
                or os.path.normcase(str(path)) == os.path.normcase(str(memoria)):
            return "es la memoria"

        try:
            if path.exists() and memoria.exists() and os.path.samefile(path, memoria):
                return "es la memoria"
        except OSError:
            return "no pude comprobar si es la memoria"

        return None

    def always_ask(self, path: Path) -> str | None:
        """El motivo si crear o anexar en path pregunta siempre, mirando también los demás nombres del archivo
        (enlaces duros). None si no."""
        from core.permissions import enlaces

        reason = self._always_ask_reason(path)

        if reason:
            return reason

        try:
            if not path.is_file():
                return None
            others = enlaces.otros_nombres(path, [self.base_dir])
        except OSError:
            others = None

        if others is None:
            return "tiene enlaces duros y no pude saber con qué"

        return next((f"es otro nombre de {other}, que {r}" for other in others
                     for r in (self._always_ask_reason(self.canonical(other)),) if r), None)

    def ask_first(self, action, path: Path, said, new_content: str, reason: str):
        """Proponer en vez de escribir. Antes, lo que ninguna confirmación abriría (una política fija del motor
        y, con el flag, las reglas prohibido): eso se niega ya, sin dejar un "confirmar cambio" que no se podría
        aplicar."""
        from core.permissions import puente

        refused = puente.antes(action, str(path), settings=getattr(self, "settings", None),
                               alias=(str(said),) if said else ())

        if refused:
            return refused

        return self.propose_write(path, new_content, f"{path} {reason}. No lo escribiré sin confirmación.")

    @staticmethod
    def appended(path: Path, content: str) -> str | None:
        """El archivo con content anexado, como lo dejaría append_file; None si no es UTF-8 (no se puede
        proponer sin perder lo que tiene)."""
        try:
            return path.read_text(encoding="utf-8") + "\n" + content
        except UnicodeDecodeError:
            return None

    def propose_write(self, path: Path, new_content: str, reason: str):
        """Deja la escritura como cambio pendiente ("confirmar cambio")."""
        diff_message = self.apply_changes_tool.propose_change(
            file_path=str(path),
            new_content=new_content
        )

        return f"{reason}\n{diff_message}"

    def create_file(self, file_path: str, content: str = ""):
        path = Path(file_path)

        if not path.is_absolute():
            path = self.base_dir / path

        protected = self.protected("create_file", path)

        if protected:
            return protected

        if path.is_dir():
            return f"{path} es una carpeta, no un archivo: no escribí nada."

        # .git, lo que se ejecuta solo y la memoria: siempre se pregunta, con o sin el flag asia_2_0.
        real = self.canonical(path)
        ask = self.always_ask(real)

        if ask:
            return self.ask_first("create_file", real, file_path, content, ask)

        # Las rutas las decide el LLM: fuera de la carpeta del usuario solo
        # se escribe después de una confirmación explícita.
        if not self.is_inside_base_dir(path):
            return self.propose_write(
                path,
                content,
                f"{path.resolve()} está fuera de la carpeta actual "
                f"({self.base_dir}). No lo escribiré sin confirmación."
            )

        if path.exists():
            return self.propose_write(
                path,
                content,
                f"{path} ya existe. No lo sobrescribiré sin confirmación."
            )

        vetoed = self.vetoed("create_file", path, file_path)

        if vetoed:
            return vetoed

        path.parent.mkdir(parents=True, exist_ok=True)
        write_text_atomic(path, content)

        return f"Archivo creado: {path}"

    def read_file(self, file_path: str):
        path = Path(file_path)

        if not path.is_absolute():
            path = self.base_dir / path

        refused = self.read_refused(path)

        if refused:
            return refused

        if not path.exists():
            return f"No encontré el archivo: {path}"

        from core.permissions.engine import escritura_protegida

        # También por un enlace o un flujo de NTFS (escritura_protegida compara el archivo real).
        if es_de_afecto(path) or str(escritura_protegida(path) or "").startswith("data/afecto"):
            return "No leo tu registro de ánimo: míralo con /animo."

        return path.read_text(encoding="utf-8", errors="ignore")

    def list_folder(self, folder_path: str = "."):
        path = Path(folder_path)

        if not path.is_absolute():
            path = self.base_dir / path

        if not path.exists():
            return f"No encontré la carpeta: {path}"

        items = []

        for item in path.iterdir():
            kind = "carpeta" if item.is_dir() else "archivo"
            items.append(f"- {item.name} ({kind})")

        return "\n".join(items)

    def append_file(self, file_path: str, content: str):
        if not str(content or "").strip():
            return f"¿Qué línea quieres añadir a {file_path}? Ej.: añade a {file_path} el texto «hola». No añadí nada."

        path = Path(file_path)

        if not path.is_absolute():
            path = self.base_dir / path

        protected = self.protected("append_file", path)

        if protected:
            return protected

        if path.is_dir():
            return f"{path} es una carpeta, no un archivo: no escribí nada."

        if not path.exists():
            return f"No encontré el archivo: {path}"

        real = self.canonical(path)
        ask = self.always_ask(real)

        if ask or not self.is_inside_base_dir(path):
            # La propuesta lleva el archivo entero: si no se puede leer tal cual, no se propone (se perdería).
            new_content = self.appended(real, content)

            if new_content is None:
                return f"No lo propongo: {path} no está en UTF-8 y se perdería parte de lo que tiene. No escribí nada."

        if ask:
            return self.ask_first("append_file", real, file_path, new_content, ask)

        if not self.is_inside_base_dir(path):
            return self.propose_write(
                path,
                new_content,
                f"{path.resolve()} está fuera de la carpeta actual "
                f"({self.base_dir}). No lo modificaré sin confirmación."
            )

        vetoed = self.vetoed("append_file", path, file_path)

        if vetoed:
            return vetoed

        # Lo que ya había, byte a byte, más "\n" + content como lo habría escrito open(..., "a"): se reemplaza el
        # archivo entero de una vez, así un corte a medias no lo deja cortado ni mezclado.
        destino = real if (real := self.canonical(path)).is_file() else path     # un enlace simbólico sigue apuntando
        write_bytes_atomic(destino, destino.read_bytes() + ("\n" + content).replace("\n", os.linesep).encode("utf-8"))

        return f"Archivo actualizado: {path}"

    def search_files(self, query: str, folder_path: str = "."):
        base_path = Path(folder_path)

        if not base_path.is_absolute():
            base_path = self.base_dir / base_path

        if not base_path.exists():
            return f"No encontré la carpeta: {base_path}"

        ignored_dirs = self.settings.ignored_dirs()

        results = []

        for path in iter_files(base_path, ignored_dirs):
            if query.lower() in path.name.lower():
                results.append(str(path))

        if not results:
            return f"No encontré archivos que coincidan con: {query}"

        return "\n".join(results[:30])
    
    def search_text(self, query: str, folder_path: str = "."):
        base_path = Path(folder_path)

        if not base_path.is_absolute():
            base_path = self.base_dir / base_path

        if not base_path.exists():
            return f"No encontré la carpeta: {base_path}"

        ignored_dirs = self.settings.ignored_dirs()
        allowed_extensions = self.settings.text_extensions()

        from core.permissions.engine import lectura_protegida

        results = []

        for path in iter_files(base_path, ignored_dirs):
            if path.suffix.lower() not in allowed_extensions or lectura_protegida(path):
                continue

            try:
                content = path.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue

            for line_number, line in enumerate(content.splitlines(), start=1):
                if query.lower() in line.lower():
                    results.append(
                        f"{path}:{line_number}: {line.strip()}"
                    )

        if not results:
            return f"No encontré texto que coincida con: {query}"

        return "\n".join(results[:50])
    
    def read_file_preview(self, file_path: str, max_chars: int = 3000):
        content = self.read_file(file_path)

        if content.startswith("No encontré"):
            return content

        if len(content) <= max_chars:
            return content

        return content[:max_chars] + "\n\n... [archivo recortado]"

    def read_folder_context(self, folder_path: str = ".", max_files: int = 10, max_chars_per_file: int = 1500):
        base_path = Path(folder_path)

        if not base_path.is_absolute():
            base_path = self.base_dir / base_path

        if not base_path.exists():
            return f"No encontré la carpeta: {base_path}"

        ignored_dirs = self.settings.ignored_dirs()
        allowed_extensions = self.settings.text_extensions()

        from core.permissions.engine import lectura_protegida

        files = []

        for path in iter_files(base_path, ignored_dirs):
            if path.suffix.lower() in allowed_extensions and not lectura_protegida(path):
                files.append(path)

                if len(files) >= max_files:
                    break

        files = files[:max_files]

        chunks = []

        for path in files:
            try:
                content = path.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue

            if len(content) > max_chars_per_file:
                content = content[:max_chars_per_file] + "\n... [archivo recortado]"

            try:
                relative_path = path.relative_to(self.base_dir)
            except ValueError:
                relative_path = path

            chunks.append(
                f"\n--- Archivo: {relative_path} ---\n{content}"
            )

        if not chunks:
            return f"No encontré archivos legibles en: {base_path}"

        return "\n".join(chunks)
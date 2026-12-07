from pathlib import Path
from difflib import unified_diff
import hashlib
import json
import os
import re
from datetime import datetime

from core.atomic_write import write_text_atomic
from core.paths import BACKUPS_DIR, PENDING_CHANGE_FILE


def file_hash(path):
    """sha256 del archivo, o None si no existe."""
    path = Path(path)
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def real_path(path) -> Path:
    """La ruta que de verdad se abriría al escribir: sin prefijo largo ("\\\\?\\"), absoluta, sin flujos de NTFS
    ("::$DATA"), sin "." ni espacios al final de cada parte (Windows los quita), con ".." resuelto y siguiendo
    enlaces simbólicos y uniones."""
    from core.permissions.engine import PermissionEngine

    parts = list(Path(PermissionEngine._raw(str(path))).parts)
    cleaned = parts[:1]

    for part in parts[1:]:
        part = part.split(":")[0] or part
        if os.name == "nt" and part not in (".", ".."):
            part = part.rstrip(" .") or part
        cleaned.append(part)

    return Path(os.path.realpath(os.path.abspath(Path(*cleaned))))


def link_count(path) -> int:
    """Cuántos nombres tiene el archivo (enlaces duros); 0 si no existe."""
    try:
        return os.stat(path).st_nlink
    except FileNotFoundError:
        return 0


def file_id(path):
    """[volumen, número de archivo]: cuál es el archivo, se llame como se llame; None si no existe."""
    try:
        info = os.stat(path)
    except OSError:
        return None

    return [info.st_dev, info.st_ino]


def other_names(path) -> list | None:
    """Los demás nombres del archivo (enlaces duros), resueltos; None si no se pudo saber."""
    from core import paths
    from core.permissions import enlaces

    try:
        if not Path(path).is_file():
            return []
        others = enlaces.otros_nombres(Path(path), [Path.cwd(), Path(paths.PROJECT_ROOT)])
        return None if others is None else [real_path(other) for other in others
                                            if not same_path(real_path(other), real_path(path))]
    except OSError:
        return None


BS = "\\"
LONG_PREFIXES = (BS * 2 + "?" + BS, BS * 2 + "." + BS, BS + "??" + BS)
DEVICE_NAMES = ({"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$", "CLOCK$"}
                | {f"{base}{n}" for base in ("COM", "LPT") for n in [*"0123456789", "¹", "²", "³"]})
REMOTE = ("No lo aplico: la ruta del cambio pendiente es de red o de un dispositivo ({path}), y solo escribo en "
          "archivos locales.")


def remote_or_device(path) -> bool:
    """True si path es de red o de dispositivo: \\\\servidor\\recurso (con cualquier barra), \\\\?\\ o \\\\.\\
    (salvo \\\\?\\C:\\..., que es una ruta local con prefijo largo), \\??\\, o con un nombre de dispositivo
    (CON, NUL, COM1, LPT1…) en alguna parte. Solo mira el texto: no toca el sistema de archivos (ni red)."""
    if not isinstance(path, str):
        return False

    text = path.strip().replace("/", BS)
    prefixed = False

    while text[:4] in LONG_PREFIXES:
        text, prefixed = text[4:], True

    if prefixed and not re.match(r"[A-Za-z]:\\", text):
        return True                     # \\?\UNC\..., \\.\pipe\..., \\?\GLOBALROOT\..., \\?\Volume{...}

    if text.startswith(BS * 2) or (prefixed and text.startswith(BS)):
        return True

    for part in text.split(BS):
        stem = part.split(":")[0].split(".")[0].rstrip(" ").upper()
        if stem in DEVICE_NAMES:
            return True

    return False


def same_path(a, b) -> bool:
    return os.path.normcase(str(a)) == os.path.normcase(str(b))


INCOMPLETE = ("No lo aplico: el cambio pendiente está incompleto o es de una versión antigua de Asia, y no puedo "
              "comprobar a qué archivo iría.")
DISCARDED = " No escribí nada y descarté el cambio; pídelo de nuevo si lo quieres."


def sin_cambio_real(antes: str, despues: str) -> str:
    """Por qué la propuesta no cambia nada que se lea, o "". Sí cuentan: la sangría, quitar líneas en blanco, ponerlas
    en medio y el salto de línea final."""
    viejas, nuevas = antes.splitlines(), despues.splitlines()

    if viejas == nuevas and antes.endswith(("\n", "\r")) == despues.endswith(("\n", "\r")):
        return "el contenido propuesto es igual al que ya tiene"

    # Solo al final: en medio, una línea en blanco separa párrafos de Markdown o cambia un texto de varias líneas.
    if len(nuevas) > len(viejas) and nuevas[:len(viejas)] == viejas and not "".join(nuevas[len(viejas):]).strip():
        return "la propuesta solo añade líneas en blanco al final"

    return ""


class ApplyChangesTool:
    name = "apply_changes"
    description = "Genera y aplica cambios en archivos solo después de confirmación."

    def __init__(self, pending_file=PENDING_CHANGE_FILE, backup_dir=BACKUPS_DIR):
        self.pending_file = pending_file
        self.backup_dir = backup_dir
        self.pending_file.parent.mkdir(parents=True, exist_ok=True)
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        # True si el último "confirmar cambio" no escribió porque el archivo había cambiado.
        self.stale = False
        # Los de Brain, si los pone; sin ellos, puente usa los de Asia (settings.json y los de la sesión).
        self.settings = None

    def vetoed(self, path, file_path=""):
        """El motivo si el archivo es protegido de Asia (config/defaults.json…: siempre, con o sin flag) o, con el
        flag asia_2_0, si el motor lo prohíbe (core/permissions/puente.py); None si no."""
        from core.permissions import puente
        protegido = puente.protegido("apply_change", path, settings=getattr(self, "settings", None))

        if protegido:
            return protegido

        # Por un enlace duro se escribiría también en .git, que no se toca (con o sin el flag). Si Windows no dice
        # los otros nombres, no se sabe que no lo sea: se niega igual.
        others = other_names(path)

        if others is None:
            return (f"No lo hago: {Path(path).name} es un enlace duro y no pude saber sus otros nombres (podría ser "
                    "un archivo de la carpeta .git, que no se toca).")

        if any(".git" in (p.lower() for p in other.parts) for other in others):
            return f"No lo hago: {Path(path).name} es otro nombre de un archivo de la carpeta .git, que no se toca."

        return puente.vetado("apply_change", str(Path(path).resolve()), settings=getattr(self, "settings", None),
                             alias=(str(file_path),) if file_path else ())

    def propose_change(self, file_path: str, new_content: str, target=None, base_dir=None):
        # target: dónde está el archivo, si no es file_path (volver a proponer desde otra carpeta); base_dir: contra
        # qué carpeta se lee file_path si es relativo (la actual, salvo al volver a proponer).
        path = Path(target or file_path)
        base_dir = str(base_dir or Path.cwd().resolve())

        # Una ruta de red o de dispositivo no se toca (ni para mirar si existe): no se propone.
        remote = next((p for p in (file_path, str(target or ""), str(base_dir)) if remote_or_device(p)), None)

        if remote:
            return f"No lo hago: {remote} es una ruta de red o de un dispositivo, y solo escribo en archivos locales."

        # Lo protegido (siempre) y, con el flag asia_2_0, lo prohibido ni se propone: no queda un "confirmar cambio".
        vetoed = self.vetoed(path, file_path)

        if vetoed:
            return vetoed

        if path.is_dir():
            return f"No lo hago: {file_path} es una carpeta, no un archivo."

        if not path.exists():
            old_content = ""
        else:
            old_content = path.read_text(encoding="utf-8")

        diff ="\n".join(
            unified_diff(
                old_content.splitlines(),
                new_content.splitlines(),
                fromfile=f"{file_path} actual",
                tofile=f"{file_path} propuesto",
                lineterm=""
            )
        )

        # Un «cambio» que no cambia ningún texto no se propone: el modelo a veces responde a «añade una línea» solo
        # con líneas en blanco, y confirmarlo parecía haber hecho algo.
        if path.exists() and (solo := sin_cambio_real(old_content, new_content)):
            return f"No propongo nada para {file_path}: {solo}. Dime la línea exacta que quieres añadir o cambiar."

        if not diff.strip() and not path.exists():
            diff = "(archivo nuevo)"       # un archivo nuevo y vacío no tiene líneas que enseñar

        # Se guarda la ruta real (resuelta): el cambio puede confirmarse desde otra carpeta (p. ej. en otra llamada
        # a asia), y al confirmar se vuelve a resolver y tiene que dar lo mismo.
        real = real_path(path)
        pending_change = {
            "file_path": file_path,
            "absolute_path": str(real),
            "base_dir": base_dir,
            # Cómo estaba el archivo al proponer: si al confirmar es otro, no se escribe encima.
            "old_hash": file_hash(path),
            "old_links": link_count(real),
            "old_id": file_id(real),
            "old_content": old_content,
            "new_content": new_content,
            "diff": diff,
            "created_at": datetime.now().isoformat(timespec="seconds")
        }

        # Atómico: un corte a mitad no deja un pending_change.json inválido.
        write_text_atomic(
            self.pending_file,
            json.dumps(pending_change, indent=2, ensure_ascii=False)
        )

        shown = Path(file_path) if Path(file_path).is_absolute() else Path(base_dir) / file_path
        destino = "" if same_path(os.path.abspath(shown), real) else f"\nDestino real: {real}\n"
        destino += self.link_warning(real)

        return f"""
Cambio propuesto para:

{file_path}
{destino}
Diff:

{diff}

Para aplicarlo escribe:
confirmar cambio

Para cancelarlo escribe:
cancelar cambio
"""

    @staticmethod
    def link_warning(path) -> str:
        """El aviso si path es un enlace duro (otros nombres del mismo archivo); "" si no. Al aplicar se reemplaza
        el nombre (no se escribe a través del enlace): los otros nombres se quedan con el contenido anterior."""
        others = other_names(path)

        if others == []:
            return ""

        if others is None:
            return "\nOjo: es un enlace duro y no pude saber sus otros nombres.\n"

        from tools.file_tool import FileTool

        lines = [f"  {other}" + (f" ({reason})" if (reason := FileTool._always_ask_reason(other)) else "")
                 for other in others]
        return ("\nOjo: es un enlace duro; al escribirlo deja de serlo y estos otros nombres se quedan con el "
                "contenido anterior:\n" + "\n".join(lines) + "\n")

    def check_pending(self, pending_change):
        """(destino real, None) si el pendiente se puede aplicar, o (None, motivo) si no. Vuelve a resolver la ruta:
        tiene que dar la misma que se guardó al proponer (si una carpeta pasó a ser un enlace o una unión, ya no
        coincide) y la misma que el nombre que se mostró (file_path). Un pendiente de forma antigua o incompleta
        (sin absolute_path, sin old_hash, con tipos raros) se niega."""
        if not isinstance(pending_change, dict):
            return None, INCOMPLETE

        file_path = pending_change.get("file_path")
        absolute_path = pending_change.get("absolute_path")
        base_dir = pending_change.get("base_dir")
        old_hash = pending_change.get("old_hash", "")

        if not (isinstance(file_path, str) and file_path.strip() and isinstance(absolute_path, str)
                and isinstance(pending_change.get("new_content"), str) and "old_hash" in pending_change
                and (old_hash is None or isinstance(old_hash, str))):
            return None, INCOMPLETE

        remote = self.remote_in(pending_change)

        if remote:
            return None, REMOTE.format(path=remote)

        from core.permissions.engine import PermissionEngine

        try:
            stored = Path(PermissionEngine._raw(absolute_path))
            shown = Path(PermissionEngine._raw(file_path))

            if not stored.is_absolute():
                return None, INCOMPLETE

            if not shown.is_absolute():
                if not (isinstance(base_dir, str) and Path(base_dir).is_absolute()):
                    return None, INCOMPLETE
                shown = Path(base_dir) / shown

            real = real_path(stored)
            real_shown = real_path(shown)
            links = link_count(real)
        except (OSError, ValueError, RuntimeError):
            return None, INCOMPLETE

        if not same_path(real, os.path.abspath(stored)):
            return None, (f"No lo aplico: el destino ya no es el que se propuso. Se propuso {stored} y ahora "
                          f"se escribiría en {real}.")

        if not same_path(real, real_shown):
            return None, (f"No lo aplico: el archivo que se mostró ({file_path}) no es el que se escribiría "
                          f"({real}).")

        # La ruta es la misma, pero ahora es otro nombre de un archivo que antes no era (un enlace duro puesto
        # después de proponer, p. ej. a .vscode/tasks.json).
        old_links = pending_change.get("old_links")
        # Con enlaces de por medio tiene que ser el mismo archivo, no solo la misma cantidad de nombres. Sin ellos
        # no se mira: un editor que guarda reemplazando el archivo cambia su número, y de eso avisa el contenido.
        swapped = (links > 1 or (old_links or 0) > 1) and file_id(real) != pending_change.get("old_id")

        if swapped or (links > 1 and links != old_links):
            return None, (f"No lo aplico: el destino ya no es el que se propuso. {real} es ahora un enlace duro a "
                          "otro archivo.")

        return real, None

    @staticmethod
    def remote_in(pending_change):
        """La primera ruta del pendiente (file_path, absolute_path, base_dir) que es de red o de dispositivo; None
        si ninguna. Se mira antes de tocar nada: un pending_change.json forjado no provoca acceso a red."""
        if not isinstance(pending_change, dict):
            return None
        return next((pending_change[k] for k in ("file_path", "absolute_path", "base_dir")
                     if remote_or_device(pending_change.get(k))), None)

    def changed_since_proposal(self, pending_change, path) -> bool:
        """True si el archivo ya no es el que se vio al proponer el cambio (o no existía y ahora sí, o al revés)."""
        return file_hash(path) != pending_change["old_hash"]

    def load_pending_change(self):
        if not self.pending_file.exists():
            return None

        try:
            return json.loads(
                self.pending_file.read_text(encoding="utf-8")
            )
        except (json.JSONDecodeError, UnicodeDecodeError):
            return {}

    def apply_pending_change(self):
        pending_change = self.load_pending_change()
        self.stale = False

        if pending_change is None:
            return "No hay ningún cambio pendiente por aplicar."

        # Una ruta de red o de dispositivo se niega antes que nada, sin tocarla (ni exists, ni stat, ni resolve).
        remote = self.remote_in(pending_change)

        if remote:
            self.pending_file.unlink(missing_ok=True)
            return REMOTE.format(path=remote) + DISCARDED

        # Lo protegido se niega antes que nada, aunque el pendiente sea antiguo o esté incompleto.
        stored = pending_change.get("absolute_path") if isinstance(pending_change, dict) else None

        if isinstance(stored, str) and stored.strip():
            vetoed = self.vetoed(real_path(stored), str(pending_change.get("file_path") or ""))

            if vetoed:
                self.pending_file.unlink(missing_ok=True)
                return vetoed

        # Después, el destino real: si no es el propuesto (o no se puede saber), se niega y se descarta.
        path, refused = self.check_pending(pending_change)

        if refused:
            self.pending_file.unlink(missing_ok=True)
            return refused + DISCARDED

        file_path = pending_change["file_path"]
        new_content = pending_change["new_content"]

        # Con el flag asia_2_0 (B1.3): lo prohibido se descarta antes de mirar nada más, y no queda pendiente
        # (ni "confirmar cambio" ni "¿Vuelvo a proponer?" lo harían después).
        vetoed = self.vetoed(path, file_path)

        if vetoed:
            self.pending_file.unlink(missing_ok=True)
            return vetoed

        # Si el archivo cambió desde la propuesta, no se escribe encima: se pierde lo que se le añadió.
        self.stale = self.changed_since_proposal(pending_change, path)

        if self.stale:
            return (
                f"El archivo cambió desde la propuesta: {path}. No escribí nada.\n\n"
                "¿Vuelvo a proponer el cambio con el archivo actual? s/N\n\n"
                "[Si no, el cambio sigue pendiente: «cancelar cambio» lo descarta.]"
            )

        # El motor de permisos (core/permissions/puente.py): solo lo para una política fija (.env, claves,
        # archivos protegidos); la confirmación sigue siendo "confirmar cambio" y queda anotada.
        from core.permissions import puente

        forbidden = puente.antes("apply_change", str(path), settings=getattr(self, "settings", None))

        if forbidden:
            return forbidden

        puente.resuelto("apply_change", str(path), True)
        path.parent.mkdir(parents=True, exist_ok=True)

        if path.exists():
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            safe_name = re.sub(r"[\\/:]+", "__", file_path).strip("_")
            backup_path = self.backup_dir / f"{safe_name}.{timestamp}.bak"

            backup_path.write_text(
                path.read_text(encoding="utf-8"),
                encoding="utf-8"
            )

        # Reemplazo atómico (temporal + os.replace) en vez de abrir y vaciar el archivo: se cambia la entrada de este
        # nombre, no el contenido del archivo al que apunta. Así un enlace duro puesto después de comprobar (p. ej.
        # a .git/hooks/pre-commit) no recibe nada: no hay ventana entre comprobar y escribir.
        write_text_atomic(path, new_content)

        self.pending_file.unlink(missing_ok=True)

        return f"Cambio aplicado correctamente en: {path}"

    def repropose_pending_change(self):
        """El mismo cambio, con el diff y el hash del archivo como está ahora."""
        pending_change = self.load_pending_change()
        self.stale = False

        if pending_change is None:
            return "No hay ningún cambio pendiente que volver a proponer."

        # Lo mismo que al confirmar: si el destino real ya no es el propuesto, se descarta.
        path, refused = self.check_pending(pending_change)

        if refused:
            self.pending_file.unlink(missing_ok=True)
            return refused + DISCARDED

        # Con el flag asia_2_0, un cambio que ahora está prohibido se descarta en vez de volver a proponerse.
        vetoed = self.vetoed(path, pending_change["file_path"])

        if vetoed:
            self.pending_file.unlink(missing_ok=True)
            return vetoed

        return self.propose_change(pending_change["file_path"], pending_change["new_content"], target=path,
                                   base_dir=pending_change.get("base_dir"))

    def cancel_pending_change(self):
        pending_change = self.load_pending_change()

        if pending_change is None:
            return "No hay ningún cambio pendiente que cancelar."

        from core.permissions import puente

        file_path = pending_change.get("file_path", "") if isinstance(pending_change, dict) else ""
        puente.resuelto("apply_change", str(file_path), False)
        self.pending_file.unlink(missing_ok=True)

        return "Cambio cancelado."

    def show_pending_change(self):
        pending_change = self.load_pending_change()

        if pending_change is None:
            return "No hay ningún cambio pendiente."

        path, refused = self.check_pending(pending_change)

        if refused:
            return f"{refused}\n«confirmar cambio» no lo escribirá: lo descartará, igual que «cancelar cambio»."

        return f"""
Cambio pendiente:

Archivo:
{pending_change["file_path"]}

Destino real:
{path}
{self.link_warning(path)}
Creado:
{pending_change.get("created_at", "desconocido")}

Diff:

{pending_change.get("diff", "")}
"""
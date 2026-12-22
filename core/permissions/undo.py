"""Deshacer (docs/DISENO_PERMISOS.md, sección 6): copia previa de cada escritura reversible y /deshacer.

Cada escritura que pasa por `write_file` (o `record_*`) guarda antes una copia del archivo en
data/deshacer/copias/<id> y una línea en data/deshacer/diario.jsonl. El id va también a la
bitácora del motor (campo `deshacer`), así cada decisión enlaza con su copia.

- "/deshacer" revierte la última acción reversible de la sesión; "/deshacer 3", las tres últimas
  en orden inverso. Revertir es escribir: pasa por el motor (pregunta como cualquier escritura).
- Si el archivo cambió después de la acción, no se revierte a ciegas: se devuelve el diff como
  propuesta y la entrada queda.
- Crear un archivo nuevo se deshace borrándolo; mover, moviéndolo de vuelta si el origen sigue libre.
- Las acciones de memoria (remember, forget, add_task, close_task) guardan el JSON entero antes de
  cambiarlo (tipo "memoria", core/permissions/puente.py); deshacerlas es volver a ponerlo. Solo se
  restauran los archivos de memoria conocidos, nunca una ruta cualquiera que diga el diario.
- Las copias de más de 30 días se borran con `purge()` (lo llama Comandos2 al crearse).

No guarda nada fuera de data/deshacer/ y el diario no lleva contenido (solo rutas, tamaños y hashes).
"""
import difflib
import hashlib
import json
import os
import re
import shutil
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path

from core import paths
from core.permissions.engine import Result
from core.permissions.rules import PROHIBIDO, Request

ESCRIBIR, CREAR, MOVER, MEMORIA = "escribir", "crear", "mover", "memoria"
# Acción de memoria → la acción con la que el motor decide su reversión (restaurar el JSON es una
# escritura de memoria reversible, libre como remember o add_task salvo que una regla diga otra cosa).
MEMORY_ACTIONS = {"remember": "remember", "forget": "remember", "add_task": "add_task", "close_task": "add_task"}
MAX_COPY_BYTES = 5_000_000
MAX_DIFF_LINES = 80
KEEP_DAYS = 30
ID = re.compile(r"[0-9a-f]{12}")


def sha256_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_sha(path: Path) -> str | None:
    try:
        return sha256_of(Path(path).read_bytes())
    except (FileNotFoundError, IsADirectoryError):
        return None


@dataclass
class UndoEntry:
    id: str
    fecha: str
    sesion: str
    tipo: str                      # escribir | crear | mover | memoria
    ruta: str                      # absoluta
    destino: str | None = None     # mover: a dónde fue
    copia: bool = False            # hay copia previa en copias/<id>
    sha_despues: str | None = None
    origen: str = "asia"
    accion: str | None = None      # memoria: remember | forget | add_task | close_task


@dataclass
class UndoOutcome:
    entry: UndoEntry
    hecho: bool
    mensaje: str
    diff: str = ""                 # si el archivo cambió después: la propuesta


class UndoJournal:
    def __init__(self, folder=None, session: str | None = None):
        self.folder = Path(folder or paths.UNDO_DIR)
        self.session = session or uuid.uuid4().hex[:8]

    @property
    def diary(self) -> Path:
        return self.folder / "diario.jsonl"

    @property
    def copies(self) -> Path:
        return self.folder / "copias"

    # ------------------------------------------------------------ registrar

    def _append(self, data: dict):
        self.folder.mkdir(parents=True, exist_ok=True)
        with open(self.diary, "a", encoding="utf-8") as f:
            f.write(json.dumps(data, ensure_ascii=False) + "\n")

    def new_id(self) -> str:
        return uuid.uuid4().hex[:12]

    def snapshot(self, entry_id: str, path: Path) -> bool:
        """Copia previa del archivo (si existe y no es enorme). False si no hay nada que copiar."""
        path = Path(path)
        if not path.is_file():
            return False
        if path.stat().st_size > MAX_COPY_BYTES:
            raise ValueError(f"{path.name} pasa de {MAX_COPY_BYTES // 1_000_000} MB: no guardo copia para deshacer")
        self.copies.mkdir(parents=True, exist_ok=True)
        # copyfile y no copy2: la copia lleva la fecha de ahora. Con la del original, purge() borraba enseguida
        # la de un archivo que llevaba más de 30 días sin cambiar (memory.json) y no se podía deshacer.
        shutil.copyfile(path, self.copies / entry_id)
        return True

    def record(self, entry: UndoEntry):
        self._append(asdict(entry))

    def record_write(self, entry_id: str, path, had_copy: bool, origen="asia"):
        path = Path(path).resolve()
        entry = UndoEntry(entry_id, datetime.now().isoformat(timespec="seconds"), self.session,
                          ESCRIBIR if had_copy else CREAR, str(path), copia=had_copy, sha_despues=file_sha(path),
                          origen=origen)
        self.record(entry)
        return entry

    def record_move(self, entry_id: str, source, target, origen="asia"):
        target = Path(target).resolve()
        entry = UndoEntry(entry_id, datetime.now().isoformat(timespec="seconds"), self.session, MOVER,
                          str(Path(source).resolve()), destino=str(target), sha_despues=file_sha(target),
                          origen=origen)
        self.record(entry)
        return entry

    def record_memory(self, entry_id: str, path, had_copy: bool, accion: str):
        """Una acción de memoria ya hecha: la copia previa (si la hay) es el JSON entero de antes."""
        path = Path(path).resolve()
        entry = UndoEntry(entry_id, datetime.now().isoformat(timespec="seconds"), self.session, MEMORIA, str(path),
                          copia=had_copy, sha_despues=file_sha(path), accion=accion)
        self.record(entry)
        return entry

    def discard(self, entry_id: str):
        """Borra una copia que al final no hizo falta (la acción no cambió nada)."""
        if ID.fullmatch(str(entry_id or "")):
            (self.copies / entry_id).unlink(missing_ok=True)

    # ------------------------------------------------------------ leer

    def _lines(self) -> list[dict]:
        if not self.diary.exists():
            return []
        out = []
        for line in self.diary.read_text(encoding="utf-8").splitlines():
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return out

    def pending(self, session: str | None = None) -> list[UndoEntry]:
        """Las acciones de la sesión que todavía se pueden deshacer, de la más vieja a la más nueva."""
        session = session or self.session
        lines = self._lines()
        done = {line["deshecho"] for line in lines if "deshecho" in line}
        fields = set(UndoEntry.__dataclass_fields__)
        return [UndoEntry(**{k: v for k, v in line.items() if k in fields}) for line in lines
                if "deshecho" not in line and line.get("sesion") == session and line.get("id") not in done]

    # ------------------------------------------------------------ deshacer

    def undo(self, engine, count: int = 1, ask=None) -> list[UndoOutcome]:
        """Revierte los últimos `count` ARCHIVOS de la sesión, del más nuevo al más viejo. Un archivo escrito varias veces (creado y
        luego cambiado) vuelve de una vez a como estaba antes de la primera: un solo paso y una sola pregunta, no «restaurar» y después
        «borrar». Se para en el primero que no se pudo (para no deshacer uno más viejo encima de uno que quedó)."""
        grupos, cadenas = [], {}
        for entry in reversed(self.pending()):
            if entry.tipo in (ESCRIBIR, CREAR):
                cadena = cadenas.get(str(entry.ruta))
                if cadena is not None:
                    cadena.append(entry)             # una escritura más vieja del mismo archivo: va en el mismo paso
                    continue
                cadenas[str(entry.ruta)] = cadena = [entry]
                grupos.append(cadena)
            else:
                cadenas.clear()                      # un movimiento o la memoria corta la cadena
                grupos.append([entry])
        outcomes = []
        for grupo in grupos[:max(count, 0)]:
            outcome = self._undo_one(engine, grupo[-1], ask, newer=grupo[:-1])
            outcomes.append(outcome)
            if not outcome.hecho:
                break
        return outcomes

    def undo_ids(self, engine, ids, ask=None, covered: bool = False) -> list[UndoOutcome]:
        """Revierte justo esas entradas (por id, no por posición), de la última a la primera, y se para en la
        primera que no se pudo. Con `covered=True` el permiso de la escritura original cubre su reversión: no
        pregunta de nuevo, pero un PROHIBIDO del motor sigue valiendo."""
        pendientes = {e.id: e for e in self.pending()}
        outcomes = []
        for entry_id in reversed(list(ids)):
            entry = pendientes.get(entry_id)
            if entry is None:
                break
            outcome = self._undo_one(engine, entry, ask, covered)
            outcomes.append(outcome)
            if not outcome.hecho:
                break
        return outcomes

    def _undo_one(self, engine, entry: UndoEntry, ask, covered: bool = False, newer=()) -> UndoOutcome:
        """`newer`: escrituras posteriores del mismo archivo (de la más nueva a la más vieja) que este paso también deja sin efecto."""
        last = newer[0] if newer else entry
        current_path = Path(entry.destino if entry.tipo == MOVER else entry.ruta)
        name = current_path.name
        # El diario es un archivo de texto: no se le cree a ciegas (id sin separadores, rutas dentro de la
        # carpeta de trabajo, un tipo conocido).
        problem = self._invalid(engine, entry)
        if problem:
            return UndoOutcome(entry, False, f"No deshago esa entrada del diario: {problem}.")
        if file_sha(current_path) != last.sha_despues:
            return UndoOutcome(entry, False, f"{name} cambió después de esa acción: no lo revierto a ciegas.",
                               self._diff(entry, current_path))

        if entry.tipo == MEMORIA:
            request = Request("asia", MEMORY_ACTIONS[entry.accion], "", origen=engine.origin, deshacer=entry.id,
                              detalle=f"deshacer: volver {name} a como estaba antes")
        elif entry.tipo == MOVER:
            source = Path(entry.ruta)
            if source.exists():
                return UndoOutcome(entry, False, f"No muevo {name} de vuelta: ya hay algo en {source.name}.")
            request = Request("archivo", "mover", str(source), origen=engine.origin, deshacer=entry.id,
                              detalle=f"deshacer: mover {current_path.name} de vuelta a {source}")
        elif entry.tipo == CREAR:
            request = Request("archivo", "borrar", str(current_path), origen=engine.origin, existe=True,
                              deshacer=entry.id, detalle=f"deshacer: borrar {name}, que se creó en esa acción")
        else:
            request = Request("archivo", "escribir", str(current_path), origen=engine.origin, existe=True,
                              deshacer=entry.id, detalle=f"deshacer: volver {name} a como estaba antes")

        # El motor juzga el sitio al que vuelve; lo que se mueve desde donde está también pasa por las prohibiciones.
        if entry.tipo == MOVER:
            veto = engine.veto(Request("archivo", "mover", str(current_path), origen=engine.origin))
            if veto is not None:
                return UndoOutcome(entry, False, veto.motivo or f"No muevo {name}.")

        if covered:
            decision = engine.check(request)
            if decision.efecto == PROHIBIDO:
                return UndoOutcome(entry, False, decision.motivo or f"No deshago el cambio en {name}.")
        else:
            result = engine.authorize(request, ask)
            if not result.permitido:
                return UndoOutcome(entry, False, result.mensaje or f"No deshago el cambio en {name}.")

            # La respuesta puede llegar un turno después: se vuelve a comprobar lo que se miró antes de preguntar.
            if file_sha(current_path) != last.sha_despues \
                    or entry.tipo == MOVER and Path(entry.ruta).exists():
                return UndoOutcome(entry, False, f"{name} cambió mientras esperaba tu respuesta: no lo revierto.")

        if entry.tipo == MOVER:
            os.replace(current_path, entry.ruta)
        elif entry.tipo == CREAR or (entry.tipo == MEMORIA and not entry.copia):
            current_path.unlink()
        else:
            copy = self.copies / entry.id
            if not copy.is_file():
                return UndoOutcome(entry, False, f"No encuentro la copia previa de {name}.")
            temporary = current_path.with_name(current_path.name + ".deshacer.tmp")
            shutil.copy2(copy, temporary)
            os.replace(temporary, current_path)

        for hecha in (*newer, entry):
            self._append({"deshecho": hecha.id, "fecha": datetime.now().isoformat(timespec="seconds"), "sesion": self.session})
        return UndoOutcome(entry, True, f"Deshecho: {name}.")

    @staticmethod
    def _invalid(engine, entry: UndoEntry) -> str:
        if not ID.fullmatch(str(entry.id or "")):
            return "id inválido"
        if entry.tipo not in (ESCRIBIR, CREAR, MOVER, MEMORIA):
            return "tipo desconocido"
        if entry.tipo == MEMORIA:
            if entry.accion not in MEMORY_ACTIONS:
                return "acción desconocida"
            known = {Path(p).resolve() for p in (paths.MEMORY_FILE, paths.TASKS_FILE)}
            if not entry.ruta or not Path(entry.ruta).is_absolute() or Path(entry.ruta).resolve() not in known:
                return "no es un archivo de memoria"
            return ""
        targets = [entry.ruta] + ([entry.destino] if entry.tipo == MOVER else [])
        for target in targets:
            if not target or not Path(target).is_absolute():
                return "ruta inválida"
            resolved = Path(target).resolve()
            if not any(resolved == f or f in resolved.parents for f in engine.folders):
                return "ruta fuera de la carpeta de trabajo"
        return ""

    def _diff(self, entry: UndoEntry, current: Path) -> str:
        copy = self.copies / entry.id
        before = copy.read_text(encoding="utf-8", errors="replace").splitlines() if entry.copia and copy.is_file() else []
        now = current.read_text(encoding="utf-8", errors="replace").splitlines() if current.is_file() else []
        lines = list(difflib.unified_diff(now, before, f"{current.name} (ahora)", f"{current.name} (antes)",
                                          lineterm=""))
        if len(lines) > MAX_DIFF_LINES:
            lines = lines[:MAX_DIFF_LINES] + [f"… ({len(lines) - MAX_DIFF_LINES} líneas más)"]
        return "\n".join(lines)

    # ------------------------------------------------------------ limpieza

    def purge(self, days: int = KEEP_DAYS, now: datetime | None = None) -> int:
        """Borra las copias de más de `days` días. Devuelve cuántas borró."""
        if not self.copies.exists():
            return 0
        limit = (now or datetime.now()) - timedelta(days=days)
        removed = 0
        for copy in self.copies.iterdir():
            if datetime.fromtimestamp(copy.stat().st_mtime) < limit:
                copy.unlink()
                removed += 1
        return removed


def write_file(engine, journal: UndoJournal, path, content: str, ask=None, origen: str | None = None):
    """Escribir un archivo de texto con el motor y copia para deshacer. Devuelve el Result del motor."""
    path = Path(path)
    absolute = path if path.is_absolute() else (engine.folders[0] if engine.folders else Path.cwd()) / path
    data = content.encode("utf-8")
    exists = absolute.exists()
    before = file_sha(absolute)
    entry_id = journal.new_id()
    request = Request("archivo", "escribir" if exists else "crear", str(absolute), origen=origen or engine.origin,
                      existe=exists, sha256=sha256_of(data), deshacer=entry_id, detalle=f"{len(data)} bytes")
    result = engine.authorize(request, ask)
    if not result.permitido:
        return result
    # La respuesta puede llegar un turno después: el sí no vale si el archivo ya es otro.
    if absolute.exists() != exists or file_sha(absolute) != before:
        return Result(False, f"{absolute.name} cambió mientras esperaba tu respuesta: no lo escribo.",
                      decision=result.decision)
    had_copy = journal.snapshot(entry_id, absolute)
    absolute.parent.mkdir(parents=True, exist_ok=True)
    temporary = absolute.with_name(absolute.name + ".asia.tmp")
    temporary.write_bytes(data)
    os.replace(temporary, absolute)
    journal.record_write(entry_id, absolute, had_copy, origen=request.origen)
    return result

"""PLAN.md y NOTAS.md del modo maratón: el punto de guardado de una tarea larga.

PLAN.md va en el mismo commit que el código de cada paso, así que el commit dice
hasta dónde se llegó y la tarea se puede retomar desde el primer paso pendiente:

    # PLAN · Inventario con altas, bajas y reporte

    Agrega un módulo inventario.py…

    ## Pasos
    - [x] 1. Crear Inventario con agregar() y existencias()
    - [ ] 2. ↳ Quitar unidades (parte de un paso dividido)
    - [!] 3. Reporte CSV (parado: escalera agotada)

"↳" marca los pasos que salieron de dividir otro: esos ya no se vuelven a dividir.
NOTAS.md es la libreta de trabajo (errores, pistas, lo que se intentó); se borra al terminar.
"""
import re
from dataclasses import dataclass, field
from pathlib import Path

PLAN_NAME, NOTES_NAME = "PLAN.md", "NOTAS.md"
PENDIENTE, HECHO, PARADO = " ", "x", "!"
STEPS_HEADER = "## Pasos"
CHILD = "↳ "
STEP = re.compile(r"^- \[(?P<mark>[ x!])\] (?P<num>\d+)\. (?P<text>.+?)(?: \(parado: (?P<why>.+)\))?$")


@dataclass
class Step:
    texto: str
    estado: str = PENDIENTE
    motivo: str = ""
    hijo: bool = False      # salió de dividir otro paso


@dataclass
class Plan:
    titulo: str
    tarea: str
    pasos: list = field(default_factory=list)

    @property
    def done(self) -> int:
        return sum(1 for s in self.pasos if s.estado == HECHO)

    def next_pending(self) -> int | None:
        for i, step in enumerate(self.pasos):
            if step.estado != HECHO:
                return i
        return None

    def render(self) -> str:
        # La tarea no puede traer su propia línea "## Pasos": se le quita el título para no confundir el parse.
        task = "\n".join(line if line.strip() != STEPS_HEADER else line.replace("##", "", 1).strip()
                         for line in self.tarea.strip().splitlines())
        lines = [f"# PLAN · {one_line(self.titulo)}", "", task, "", STEPS_HEADER]

        for i, step in enumerate(self.pasos, 1):
            why = f" (parado: {step.motivo})" if step.estado == PARADO and step.motivo else ""
            child = CHILD if step.hijo else ""
            lines.append(f"- [{step.estado}] {i}. {child}{one_line(step.texto)}{why}")

        return "\n".join(lines) + "\n"

    def save(self, folder: Path):
        (Path(folder) / PLAN_NAME).write_text(self.render(), encoding="utf-8", newline="\n")

    @classmethod
    def parse(cls, text: str) -> "Plan":
        lines = text.splitlines()
        title = lines[0].removeprefix("# PLAN · ").strip() if lines else ""
        headers = [i for i, line in enumerate(lines) if line.strip() == STEPS_HEADER]

        if not headers:
            raise ValueError("PLAN.md sin la sección «## Pasos»")

        start = headers[-1]
        task = "\n".join(lines[1:start]).strip()
        steps = []

        for line in lines[start + 1:]:
            match = STEP.match(line.strip())
            if match:
                text = match["text"]
                child = text.startswith(CHILD)
                steps.append(Step(text.removeprefix(CHILD), match["mark"], match["why"] or "", child))

        return cls(title, task, steps)

    @classmethod
    def load(cls, folder: Path) -> "Plan | None":
        path = Path(folder) / PLAN_NAME
        return cls.parse(path.read_text(encoding="utf-8")) if path.exists() else None


def one_line(text: str) -> str:
    return " ".join((text or "").split())


def add_note(folder: Path, text: str):
    path = Path(folder) / NOTES_NAME
    previous = path.read_text(encoding="utf-8") if path.exists() else "# NOTAS\n"
    path.write_text(previous.rstrip("\n") + "\n\n" + text.strip() + "\n", encoding="utf-8", newline="\n")


def read_notes(folder: Path) -> str:
    path = Path(folder) / NOTES_NAME
    return path.read_text(encoding="utf-8") if path.exists() else ""

"""Ejecución en el sandbox: preparar, confirmar y cancelar (ver tools/sandbox.py)."""
from pathlib import Path

from core.permissions import puente
from tools.sandbox import SandboxRunner, format_result, sandbox_import_problems


# Confirmar o cancelar una ejecución en el sandbox se reconoce por texto
# exacto, sin el IntentEngine: nada se ejecuta por una mala interpretación.
RUN_CONFIRM_PHRASES = {"confirmar ejecución", "confirmar ejecucion", "confirmo ejecución", "confirmo ejecucion"}
RUN_CANCEL_PHRASES = {"cancelar ejecución", "cancelar ejecucion"}


def normalized_command(text) -> str:
    return " ".join((text or "").lower().split()).strip(" .!¡")


# Líneas del código que se muestran antes de pedir "confirmar ejecución".
PREVIEW_LINES = 40


def code_preview(code: str) -> str:
    """El código que se va a ejecutar, numerado, para revisarlo antes de confirmar."""
    lines = code.splitlines()
    width = len(str(min(len(lines), PREVIEW_LINES)))
    shown = [f"{n:>{width}} | {line}" for n, line in enumerate(lines[:PREVIEW_LINES], start=1)]

    if len(lines) > PREVIEW_LINES:
        shown.append(
            f"[... {len(lines) - PREVIEW_LINES} líneas más sin mostrar; "
            "se ejecuta el código completo]"
        )

    return "Código que se ejecutará:\n" + "\n".join(shown)


PENDING_CHANGE_LABEL = "cambio pendiente para "


def sandbox_target(label) -> str:
    """La ruta del script, para compararla con las reglas: el label es la ruta o "cambio pendiente para <ruta>"."""
    label = str(label or "")
    return label[len(PENDING_CHANGE_LABEL):] if label.startswith(PENDING_CHANGE_LABEL) else label


class SandboxActions:
    HANDLERS = {
        "run_sandbox": "handle_run_sandbox",
    }

    def sandbox(self):
        return SandboxRunner(
            timeout=self.settings.get("sandbox_timeout", 20),
            max_output=self.settings.get("sandbox_max_output", 4000)
        )

    def prepare_run(self, label, script_name, code):
        """Deja lista una ejecución en el sandbox; corre con "confirmar ejecución"."""
        if not script_name.lower().endswith(".py"):
            return f"Solo ejecuto archivos .py en el sandbox ({script_name} no lo es)."

        problems = sandbox_import_problems(code)

        if problems:
            listed = "\n".join(f"- {problem}" for problem in problems)
            return (
                f"No ejecuto {label}: el sandbox solo tiene la biblioteca estándar "
                f"y este código importa:\n{listed}\n"
                "Fallaría con ModuleNotFoundError. Asia no instala paquetes en el sandbox."
            )

        # Con el flag asia_2_0, una regla prohibido lo para ya: no se ofrece "confirmar ejecución".
        vetoed = puente.vetado("run_sandbox", script_name, settings=getattr(self, "settings", None),
                               alias=(sandbox_target(label),))

        if vetoed:
            return vetoed

        self.pending_run.save(label, script_name, code)
        lines = len(code.splitlines())

        return (
            f"Ejecución preparada: {label} ({lines} líneas).\n\n"
            f"{code_preview(code)}\n\n"
            f"Correrá en un venv desechable solo con la biblioteca estándar, en una "
            f"carpeta temporal, sin stdin y con un límite de "
            f"{self.settings.get('sandbox_timeout', 20)} s.\n"
            "Ojo: el sandbox aísla paquetes, no el sistema. El código corre con tus "
            "permisos y puede leer o modificar tus archivos y usar la red.\n"
            'Escribe "confirmar ejecución" para correrlo o "cancelar ejecución".'
        )

    def confirm_run(self):
        pending = self.pending_run.load()

        if not pending:
            return "No hay ninguna ejecución pendiente."

        # El motor de permisos (core/permissions/puente.py): sin el flag asia_2_0 solo lo para una política
        # fija; con él, también una regla prohibido (y entonces no queda pendiente). El sí queda anotado.
        settings = getattr(self, "settings", None)
        forbidden = puente.antes("run_sandbox", pending.get("script_name", ""), settings=settings,
                                 alias=(sandbox_target(pending.get("label", "")),))

        if forbidden:
            if puente.activo(puente.ajustes(settings)):
                self.pending_run.clear()
            return forbidden

        puente.resuelto("run_sandbox", pending.get("script_name", ""), True)
        # Se borra antes de correr: si Asia se cae a mitad, no se repite sola.
        self.pending_run.clear()
        runner = self.sandbox()
        result = runner.run(pending["code"], pending["script_name"])

        return format_result(pending["label"], result, runner.timeout)

    def cancel_run(self):
        pending = self.pending_run.load()

        if not pending:
            return "No hay ninguna ejecución pendiente."

        puente.resuelto("run_sandbox", pending.get("script_name", ""), False)
        self.pending_run.clear()
        return "Ejecución cancelada."

    def handle_run_sandbox(self, text, params):
        file_path = params.get("file_path")

        if file_path:
            path = Path(file_path)
            refused = puente.protegido_lectura(path, settings=getattr(self, "settings", None))

            if refused:
                return refused

            if not path.is_file():
                return f"No encontré el archivo: {file_path}"

            return self.prepare_run(str(path), path.name, path.read_text(encoding="utf-8"))

        pending_change = self.tool_registry.get_apply_changes_tool().load_pending_change()

        if not pending_change:
            return (
                "No hay un cambio pendiente que probar. Indica el archivo, por "
                "ejemplo: ejecuta @script.py en el sandbox."
            )

        target = pending_change["file_path"]
        return self.prepare_run(
            f"{PENDING_CHANGE_LABEL}{target}", Path(target).name, pending_change["new_content"]
        )

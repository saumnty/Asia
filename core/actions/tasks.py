"""/pendiente, /pendientes y /hecho (core/tasks.py). Sin modelo."""
from core.permissions import puente
from core.tasks import TaskList, numbered

UNREADABLE = "No pude leer los pendientes (data/reflexion/pendientes.json): {error}. No toqué el archivo."


class TaskActions:
    HANDLERS = {
        "add_task": "handle_add_task",
        "list_tasks": "handle_list_tasks",
        "close_task": "handle_close_task",
    }

    def handle_add_task(self, text, params):
        task = params.get("text", "").strip()

        if not task:
            return "Escribe el pendiente: /pendiente <texto>."

        # Con el flag asia_2_0, una regla prohibido lo para (el texto se compara, pero no va a la bitácora).
        vetoed = puente.vetado("add_task", task, settings=getattr(self, "settings", None))

        if vetoed:
            return vetoed

        try:
            tasks = TaskList()

            with puente.reversible("add_task", tasks, getattr(self, "settings", None)):
                tasks.add(task)
        except ValueError as e:
            return UNREADABLE.format(error=e)

        return f"Anotado: {task}"

    def handle_list_tasks(self, text, params):
        try:
            tasks = TaskList().open_tasks()
        except ValueError as e:
            return UNREADABLE.format(error=e)

        return f"Pendientes:\n{numbered(tasks)}" if tasks else "No hay pendientes abiertos."

    def handle_close_task(self, text, params):
        number = params.get("number", "").strip()

        if not number.isdigit():
            return "Di qué número: /hecho <n> (los números salen en /pendientes)."

        vetoed = puente.vetado("close_task", settings=getattr(self, "settings", None))

        if vetoed:
            return vetoed

        try:
            tasks = TaskList()

            with puente.reversible("close_task", tasks, getattr(self, "settings", None)):
                task = tasks.close(int(number))
        except ValueError as e:
            return UNREADABLE.format(error=e)

        if task is None:
            return f"No hay un pendiente {number}. Los números salen en /pendientes."

        return f"Hecho: {task['texto']}"

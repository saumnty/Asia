"""Memoria personal, memoria del proyecto y ajustes (provider, proyecto activo)."""
import re
from pathlib import Path

from core import prompts
from core.actions.models import set_session
from core.clock import spoken_date, spoken_time
from core.fixed_intents import clock_question
from core.confirm import confirmation
from core.permissions import puente
from core.project_history import read_roadmap, recent_commits
from core.provenance import PROYECTO, Fragment, record
from memory.project_memory import OUTSIDE_PROJECTS, age_notice, stays_inside


MISSING_REMEMBER = "¿Qué quieres que recuerde? Ej.: recuerda que mi color favorito es el azul"
MISSING_RECALL = "¿Qué dato quieres que busque? Ej.: ¿cuál es mi color favorito?"
FILE_LIKE = re.compile(r"^(?:[A-Za-z]:[\\/]|\.{0,2}[\\/]|~[\\/])|[\\/]|^\S+\.[A-Za-z][A-Za-z0-9]{0,4}$")


def looks_like_file(key) -> bool:
    """Una ruta o un nombre de archivo (una carpeta con barra, ./x, C: con barra, a.py): no es una clave de la memoria."""
    return bool(FILE_LIKE.search(str(key).strip()))


# «borra el archivo notas»: el modelo deja como clave solo «notas», sin extensión; lo dice el texto del usuario.
BORRAR_ARCHIVO = re.compile(r"\b(?:borra|elimina|borrar|eliminar|suprime)\w*\s+(?:(?:el|la|los|las|mi|mis|este|esta)\s+)?"
                            r"(?:archivos?|ficheros?|carpetas?|directorios?)\b", re.IGNORECASE)
NO_BORRO = ("Asia no borra archivos ni carpetas, ni con permiso: «{key}» no es un dato de la memoria. Bórralo tú desde "
            "el Explorador (va a la papelera; en PowerShell, Remove-Item no pasa por ella).")


MISSING_FORGET = "¿Qué dato quieres que olvide? Ej.: olvida mi color favorito"
# Como "¿Abro X? s/N" (core/brain.py: OPEN_IT): un sí, escrito o dicho, lo borra; un no (core/confirm.py), lo deja.
FORGET_IT = {"borralo", "si borralo", "olvidalo", "si olvidalo"}
SHOWN_CHARS = 200


def possessive(key: str) -> str:
    """"color" -> "mi color"; "mi color favorito" queda igual (sin "mi mi")."""
    words = key.split()
    return key if words and words[0].lower() in {"mi", "mis", "el", "la", "los", "las"} else f"mi {key}"


class MemoryActions:
    HANDLERS = {
        "remember": "handle_remember",
        "recall": "handle_recall",
        "forget": "handle_forget",
        "summarize_and_save_project": "handle_summarize_and_save_project",
        "ask_project_memory": "handle_ask_project_memory",
        "update_project_memory": "handle_update_project_memory",
        "show_settings": "handle_show_settings",
        "set_provider": "handle_set_provider",
        "set_active_project": "handle_set_active_project",
        "show_active_project": "handle_show_active_project",
        "show_time": "handle_show_time",
    }

    # remember, recall y forget sin key (o sin value) no hacen nada: el
    # mensaje sigue como conversación normal.
    def handle_remember(self, text, params):
        key, value = params.get("key"), params.get("value")

        # Sin dato, se dice qué falta (antes caía al chat sin aviso).
        if not key:
            return MISSING_REMEMBER

        if not value:
            return f"¿Qué quieres que recuerde sobre «{key}»? Ej.: recuerda que {possessive(key)} es …"

        # Con el flag asia_2_0, una regla prohibido lo para (la clave se compara, pero no va a la bitácora)
        # y queda una copia previa de la memoria para /deshacer (core/permissions/puente.py).
        vetoed = puente.vetado("remember", key, settings=getattr(self, "settings", None))

        if vetoed:
            return vetoed

        with puente.reversible("remember", self.memory, getattr(self, "settings", None)):
            self.memory.remember(key, value)

        return f"Entendido. Recordaré que {key} es {value}."

    def handle_recall(self, text, params):
        key = params.get("key")

        if not key:
            return MISSING_RECALL

        result = self.memory.recall(key)

        if result:
            return recall_sentence(key, result)

        return f"No tengo guardado ningún dato para: {key}."

    def handle_forget(self, text, params):
        key = params.get("key")

        if not key:
            return MISSING_FORGET

        value = self.memory.recall(key)

        if value is None:
            if looks_like_file(key) or BORRAR_ARCHIVO.search(text or ""):
                return NO_BORRO.format(key=key)
            return f"No tenía guardado ningún dato para: {key}."

        # Con el flag asia_2_0, una regla prohibido lo para sin preguntar: no queda un "¿Borro…?" pendiente.
        vetoed = puente.vetado("forget", key, settings=getattr(self, "settings", None))

        if vetoed:
            return vetoed

        # Nunca se borra a la primera: "¿Borro «color»? s/N" y la respuesta, en el mensaje siguiente
        # (core/brain.py, process_labeled). Lo que se borraría va entre corchetes: se ve en pantalla
        # y la voz se lo salta (core/voice/speakable.py), que solo dice "¿Borro «color»?".
        self.pending_forget = key
        shown = str(value) if len(str(value)) <= SHOWN_CHARS else str(value)[:SHOWN_CHARS] + "…"
        return f"¿Borro «{key}»? s/N\n\n[Se borraría: {key} = {shown}]"

    def forget_confirmation(self, text, key):
        """Respuesta a "¿Borro «X»? s/N": con un sí lo borra, con un no lo deja; None si el mensaje
        es otra cosa (y entonces la pregunta se olvida y el dato se queda)."""
        answer = confirmation(text, FORGET_IT)
        # Con el flag asia_2_0, una regla prohibido escrita después de la pregunta también lo para.
        vetoed = puente.vetado("forget", key, settings=getattr(self, "settings", None)) if answer else None

        if vetoed:
            return vetoed

        # La respuesta queda en logs/permisos.jsonl (core/permissions/puente.py); sin el dato.
        puente.resuelto("forget", key, bool(answer), puente.ACTUAL if answer is not None else None)

        if answer:
            with puente.reversible("forget", self.memory, getattr(self, "settings", None)):
                forgotten = self.memory.forget(key)

            if forgotten:
                return f"Listo. Olvidé el dato: {key}."

            return f"No tenía guardado ningún dato para: {key}."

        if answer is False:
            return f"Vale, no borro «{key}»."

        return None

    def handle_summarize_and_save_project(self, text, params):
        folder_path = params.get("folder_path", ".")
        project_name = self.active_project()

        # Con el flag asia_2_0, una regla prohibido lo para antes de leer la carpeta y de llamar al modelo.
        vetoed = puente.vetado_resumen("summarize_and_save_project", getattr(self, "project_memory", None),
                                       project_name, getattr(self, "settings", None))
        vetoed = vetoed or puente.vetado_leer_carpeta(folder_path, getattr(self, "settings", None))

        if vetoed:
            return vetoed

        # Con o sin el flag, antes de leer la carpeta y de llamar al modelo.
        if not stays_inside(project_name):
            return OUTSIDE_PROJECTS

        content = self.tool_registry.execute(
            "read_folder_context",
            folder_path=folder_path,
            **self.limit("save_project_summary")
        )

        folder = Path(folder_path) if Path(folder_path).is_absolute() else Path.cwd() / folder_path
        roadmap, commits = read_roadmap(folder), recent_commits(folder)

        if roadmap or commits:
            record(Fragment(PROYECTO, roadmap + "\n" + commits))

        summary = self.provider_router.ask(
            prompts.summarize_and_save_project(project_name, content, roadmap, commits)
        )

        self.project_memory.save_project_summary(
            project_name,
            summary
        )

        return f"Resumen actualizado y guardado para el proyecto {project_name}."

    def handle_ask_project_memory(self, text, params):
        question = params.get("question", text)
        project_name = self.active_project()
        project_summary = self.project_memory.load_project_summary(project_name)

        if not project_summary:
            return f"No tengo resumen guardado para el proyecto {project_name}."

        record(Fragment(PROYECTO, project_summary))
        # La fecha va con la respuesta: el resumen puede ser de hace meses.
        dated = getattr(self.project_memory, "summary_date", None)
        notice = age_notice(dated(project_name)) if dated else ""
        answer = self.provider_router.ask(prompts.ask_project_memory(project_name, project_summary, question))
        return f"{notice}\n\n{answer}" if notice else answer

    def handle_update_project_memory(self, text, params):
        note = params.get("note")

        if not note:
            return "Necesito una nota para actualizar la memoria del proyecto."

        project_name = self.active_project()

        vetoed = puente.vetado_resumen("update_project_memory", getattr(self, "project_memory", None),
                                       project_name, getattr(self, "settings", None))

        if vetoed:
            return vetoed

        if not stays_inside(project_name):
            return OUTSIDE_PROJECTS

        self.project_memory.append_project_note(
            project_name,
            note
        )

        return f"Memoria del proyecto {project_name} actualizada."

    def handle_show_settings(self, text, params):
        provider = self.settings.get("default_provider")
        fallback = self.settings.get("fallback_provider")
        stream = self.settings.get("stream_output", False)
        model = self.settings.get(f"{provider}_model")

        return (
            f"Provider actual: {provider}\n"
            f"Modelo: {model}\n"
            f"Fallback: {fallback}\n"
            f"Streaming: {stream}\n"
            f"Proyecto activo: {self.active_project()}"
        )

    def handle_set_provider(self, text, params):
        provider = params.get("provider")

        if not provider:
            return "Necesito saber qué provider quieres usar."

        provider = provider.lower().strip()

        aliases = self.settings.get("provider_aliases", {})
        provider = aliases.get(provider, provider)

        if provider not in self.provider_router.provider_factories:
            return f"Provider no disponible todavía: {provider}"

        # Solo esta sesión: settings.json no cambia (fase G). Para que sea
        # permanente se edita default_provider a mano (ver asia --help).
        set_session(default_provider=provider)

        return (
            f"Provider cambiado a: {provider} (solo en esta sesión). Para que sea permanente, "
            f'edita "default_provider" en config/settings.json.'
        )

    def handle_set_active_project(self, text, params):
        project_name = params.get("project_name")

        if not project_name:
            return "Necesito saber a qué proyecto quieres cambiar."

        typed = project_name.lower().strip()

        aliases = self.settings.get("project_aliases", {})
        project_name = aliases.get(typed, typed)

        # Con el flag asia_2_0, una regla prohibido (también la de escribir config/settings.json) lo para.
        vetoed = puente.vetado_proyecto(getattr(self, "project_memory", None), project_name, typed, self.settings)

        if vetoed:
            return vetoed

        if not stays_inside(project_name):
            return OUTSIDE_PROJECTS

        self.settings.set("active_project", project_name)

        return f"Proyecto activo cambiado a: {project_name}"

    def handle_show_time(self, text, params):
        """La hora local del equipo, sin modelo (core/clock.py)."""
        kind = clock_question(text)

        if kind == "date":
            return spoken_date()

        return f"{spoken_date()} {spoken_time()}" if kind == "both" else spoken_time()

    def handle_show_active_project(self, text, params):
        return f"Proyecto activo: {self.active_project()}"


# Claves con su frase propia; el resto, "Tu <clave> es <valor>.".
RECALL_SENTENCES = {
    "nombre": "Te llamas {}.",
    "universidad": "Estudias en {}.",
    "proyecto": "Tu proyecto es {}.",
    "edad": "Tienes {}.",
    "ciudad": "Vives en {}.",
}


def recall_sentence(key: str, value) -> str:
    """"nombre: Santiago" → "Te llamas Santiago."; "color_favorito" → "Tu color favorito es amarillo."."""
    template = RECALL_SENTENCES.get(key.lower())

    if template:
        return template.format(value)

    return f"Tu {key.replace('_', ' ')} es {value}."


def whole_memory_text(data: dict) -> str:
    """"¿Qué sabes de mí?" desde la memoria, sin modelo: qwen3 escribía "conoces mi nombre" e inventaba intereses."""
    if not data:
        return "No tengo nada guardado sobre ti."

    lines = [f"- {recall_sentence(key, value)}" for key, value in data.items()]
    return "\n".join(["Esto es lo que tengo guardado sobre ti:", *lines])

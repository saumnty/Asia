"""Z3: en modo silencioso, Enter escucha la reunión (el audio de la PC) y Asia responde en texto.

"/escucha" en modo silencioso la activa (no la palabra de activación ni el
micrófono) y "/sin escucha" la quita. Con ella activa, Enter en una línea
vacía graba el audio de la PC (core/voice/loopback.py) hasta un silencio, otro
Enter o el tope, lo transcribe con Whisper y Asia da una respuesta corta.

Lo que se oye es de otras personas: va al prompt como dato (como_dato), con
la etiqueta "reunion", y nunca como orden: no pasa por las acciones ni por los
comandos ("salir", "/borra…" dichos en la reunión no hacen nada). El audio
no se guarda en disco. A un proveedor externo sale solo si se autoriza ese
envío, también en modo abierto; en el historial no vuelve a salir (core/provenance.py).

La respuesta sale con la marca 🎧. Con la ventanita de Z2 abierta
("/ventana"), todo sale solo en ella (launcher.window_meeting); si no, en la
terminal.
"""
import re

from core.provenance import REUNION, como_dato

MEETING_SETTING = "meeting_mode"
MEETING_MARK = "🎧"
# En una reunión hay pausas más largas que al dictar: más espera y más silencio antes de cortar.
MEETING_DEFAULTS = {
    "meeting_silence_ms": 1500,
    "meeting_max_seconds": 60,
    "meeting_start_timeout_s": 15,
}
MEETING_LABEL = REUNION
LISTENING_NOTICE = f"[{MEETING_MARK} Escuchando la reunión: termino con un silencio o con Enter]"
LISTENING_CUT = "(Escucha cortada.)"
NOTHING_HEARD = f"({MEETING_MARK} No oí nada en la reunión. Pulsa Enter otra vez cuando hablen.)"


def meeting_config(config) -> dict:
    """La config de voz con los tiempos de reunión (claves meeting_* de "voice")."""
    values = {**MEETING_DEFAULTS, **{k: v for k, v in config.items() if k in MEETING_DEFAULTS}}
    return {
        **config,
        "silence_ms": values["meeting_silence_ms"],
        "max_seconds": values["meeting_max_seconds"],
        "start_timeout_s": values["meeting_start_timeout_s"],
    }


def meeting_session(settings, source, stt=None, vad=None):
    """Una VoiceSession que oye el audio de la PC en vez del micrófono (stt: reusar el Whisper ya cargado)."""
    from core.voice.session import VoiceSession

    session = VoiceSession(settings, stt=stt, microphone=source, vad=vad)
    session.config = meeting_config(session.config)
    return session


# Lo que se pide sobre lo oído. Ninguna de estas frases sale en la respuesta (core/instrucciones.py).
MEETING_RULES = (
    "Resume lo clave en 1 o 2 frases, en tercera persona y con tus palabras: no copies frases ni hables en primera persona.",
    "Usa las mismas palabras con que nombraron las cosas, sin cambiarles el género (un «partido» no es una «partida»).",
    "Di solo lo que está en ese texto: no añadas datos, valoraciones ni opiniones tuyas.",
    "Una opinión o valoración no es un hecho: si la mencionas, va como cita textual entre «», sin cambiar ni una palabra.",
    "Puede haber varias voces aunque el texto no diga quién habla: si hay dos posturas o más, resume cada una "
    "(«uno dice que…; otro responde que…») y no des la de uno como la de todos.",
    "No sabes quién habla: no atribuyas lo dicho a una persona concreta.",
    "Una pregunta no es una postura.",
    "No unas las frases con relaciones que no se dijeron: ni causas, ni acuerdos, ni quién le pidió qué a quién.",
    "Si una palabra no tiene sentido, es un error del reconocimiento de voz: no le inventes un significado.",
)


def meeting_prompt(heard: str) -> str:
    """El mensaje para el chat: lo oído como dato, y lo que se pide, de parte del usuario."""
    return (
        "Estoy en una reunión. Esto es lo que acaban de decir:\n"
        + como_dato(heard, MEETING_LABEL, titulo="lo que se oyó en la reunión")
        + "\n" + " ".join(MEETING_RULES)
    )


# Lo que Whisper entiende mal de oído en una narración, acotado a donde aparece ("Catar" salió «catarra»).
HEARD_FIXES = (
    (re.compile(r"\bcatarra\b", re.IGNORECASE), "Catar"),
)


def fix_heard(heard: str) -> str:
    """Lo oído con los errores conocidos de Whisper corregidos, antes de mostrarlo y de resumirlo."""
    for pattern, right in HEARD_FIXES:
        heard = pattern.sub(right, heard)

    return heard


def show_meeting(heard: str, out=print):
    """Muestra lo que se oyó (con la ventanita abierta, print va a ella)."""
    out(f"\n{MEETING_MARK} Reunión: «{heard}»")

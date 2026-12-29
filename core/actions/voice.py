"""Activar o quitar la voz (fase J1) en la sesión.

"activa la voz" y "desactiva la voz" (y "/voz", "/sin voz", que
core/commands.py traduce a estas frases) se reconocen por texto, sin el
IntentEngine. Es un valor de sesión, como --voz: dura hasta salir de Asia y
no se escribe en settings.json. Whisper y la voz se cargan al primer uso.

Modo silencioso ("/silencio" o "modo silencioso"; "/sin silencio"), para
reuniones y pantalla compartida: apaga la voz y la escucha, y las respuestas
van en 1 o 2 frases. También es de sesión: recuerda cómo estaban la voz y la
escucha para dejarlas igual al quitarlo. Mientras dura, nada las enciende.

En modo silencioso, "/escucha" no enciende la palabra de activación: activa
la escucha de la reunión (Z3, core/voice/meeting.py), el audio de la PC y no
el micrófono; "/sin escucha" la quita, y quitar el silencio también.
"""
from core.actions.models import command_text, set_session
from core.voice.meeting import MEETING_SETTING

VOICE_SETTING = "voice_mode"
# La palabra de activación (core/voice/wake.py), también de sesión: "/escucha" y "/sin escucha".
WAKE_SETTING = "wake_mode"
SILENT_SETTING = "silent_mode"
# {VOICE_SETTING: ..., WAKE_SETTING: ...} de antes del modo silencioso.
SILENT_PREVIOUS_SETTING = "silent_previous"
# El mismo que answer_limits.chat.silent_tokens en config/defaults.json, por si falta la clave.
DEFAULT_SILENT_TOKENS = 120

SILENT_ON_PHRASES = {"modo silencioso", "activa el modo silencioso", "activar modo silencioso"}
SILENT_OFF_PHRASES = {"quita el modo silencioso", "desactiva el modo silencioso", "sin silencio",
                      "sin modo silencioso"}
SILENT_BLOCKS = 'Estás en modo silencioso: no uso la voz ni el micrófono. Quítalo con "/sin silencio".'
MEETING_ON = (
    "Escucha de la reunión activada: oigo el audio de la PC (no tu micrófono). Cuando hablen, pulsa "
    "Enter en una línea vacía (aquí o en la ventana de /ventana); termino con un silencio o con otro "
    "Enter y te respondo en texto, sin voz: en la ventana si está abierta; si no, en la terminal, que "
    'se ve al compartir pantalla. No guardo el audio. Lo que se oiga no sale a un proveedor externo '
    "sin que autorices ese envío, tampoco en modo abierto, y no se reenvía en mensajes posteriores. "
    '"/sin escucha" la quita.'
)
MEETING_OFF = "Escucha de la reunión desactivada."

ON_PHRASES = {"activa la voz", "modo voz", "habla conmigo", "activar voz"}
OFF_PHRASES = {"desactiva la voz", "quita la voz", "sin voz", "desactivar voz"}
WAKE_ON_PHRASES = {"activa la escucha", "escucha la palabra", "activar escucha"}
WAKE_OFF_PHRASES = {"desactiva la escucha", "quita la escucha", "sin escucha", "desactivar escucha"}


def voice_command(text: str):
    """"on", "off", "wake_on", "wake_off", "silent_on", "silent_off" o None."""
    command = command_text(text)

    for name, phrases in (("on", ON_PHRASES), ("off", OFF_PHRASES), ("wake_on", WAKE_ON_PHRASES),
                          ("wake_off", WAKE_OFF_PHRASES), ("silent_on", SILENT_ON_PHRASES),
                          ("silent_off", SILENT_OFF_PHRASES)):
        if command in phrases:
            return name

    return None


def silent_tokens(settings) -> int:
    """Tope de una respuesta en modo silencioso (answer_limits.chat.silent_tokens)."""
    chat = (settings.get("answer_limits") or {}).get("chat") or {}
    return chat.get("silent_tokens") or DEFAULT_SILENT_TOKENS


class VoiceActions:
    def handle_voice_command(self, name):
        if name == "silent_on":
            return self.silent_on()

        if name == "silent_off":
            return self.silent_off()

        if self.settings.get(SILENT_SETTING):
            return self.voice_command_while_silent(name)

        if name == "wake_on":
            return self.wake_on()

        if name == "wake_off":
            set_session(**{WAKE_SETTING: None})
            return "Escucha desactivada: Enter en una línea vacía sigue escuchando."

        if name == "on":
            set_session(**{VOICE_SETTING: True})
            from core.voice.audio import nombre_microfono

            return (
                f"Micrófono: {nombre_microfono()} (el predeterminado de Windows).\n"
                "Voz activada: pulsa Enter en una línea vacía y habla; termino de escuchar con un "
                "silencio o con otro Enter. Leo en voz alta el texto de cada respuesta (Ctrl+C la "
                'corta). "/sin voz" la quita.'
            )

        set_session(**{VOICE_SETTING: None, WAKE_SETTING: None})
        return "Voz desactivada."

    def silent_on(self):
        # Repetirlo no pisa lo guardado: ya estaría todo apagado.
        if not self.settings.get(SILENT_SETTING):
            previous = {key: self.settings.get(key) for key in (VOICE_SETTING, WAKE_SETTING)}
            set_session(**{SILENT_SETTING: True, SILENT_PREVIOUS_SETTING: previous,
                           VOICE_SETTING: None, WAKE_SETTING: None})

        text = (
            "Modo silencioso: sin voz ni micrófono, y respuestas de 1 o 2 frases "
            '("a fondo" o "con detalle" amplían esa vez). "/sin silencio" lo quita.'
        )
        # Z4 (core/actions/hide.py): con una lista de /ocultar, pregunta si la minimiza.
        question = self.ask_to_hide()
        return "\n".join(part for part in (text, question) if part)

    def silent_off(self):
        if not self.settings.get(SILENT_SETTING):
            return "No estás en modo silencioso."

        previous = self.settings.get(SILENT_PREVIOUS_SETTING) or {}
        voice, wake = previous.get(VOICE_SETTING), previous.get(WAKE_SETTING)
        set_session(**{SILENT_SETTING: None, SILENT_PREVIOUS_SETTING: None, MEETING_SETTING: None,
                       VOICE_SETTING: voice, WAKE_SETTING: wake})
        restored = "la voz y la escucha" if voice and wake else "la voz" if voice else None
        text = "Modo silencioso desactivado." + (f" Vuelvo a activar {restored}." if restored else "")
        # Z4: restaura lo que Asia minimizó.
        shown = self.leave_silence()
        return "\n".join(part for part in (text, shown) if part)

    def voice_command_while_silent(self, name):
        """Encender la voz se rechaza; "/escucha" es la de la reunión. Apagar vale también para lo que
        volvería al quitar el silencio."""
        if name == "on":
            return SILENT_BLOCKS

        if name == "wake_on":
            return self.meeting_on()

        previous = dict(self.settings.get(SILENT_PREVIOUS_SETTING) or {})
        previous[WAKE_SETTING] = None

        if name == "off":
            previous[VOICE_SETTING] = None

        set_session(**{SILENT_PREVIOUS_SETTING: previous})
        what = "La voz" if name == "off" else "La escucha"

        # "/sin escucha" con la de la reunión activa: se quita esa (y la palabra tampoco volverá).
        if name == "wake_off" and self.settings.get(MEETING_SETTING):
            set_session(**{MEETING_SETTING: None})
            return MEETING_OFF

        return f'{what} no volverá al quitar el modo silencioso.'

    def meeting_on(self):
        """Z3: solo si hay cómo oír el audio de la PC (no instala nada)."""
        from core.voice import loopback

        backend, problem = loopback.find_backend()

        if backend is None:
            return f"No puedo escuchar la reunión. {problem}"

        set_session(**{MEETING_SETTING: True})
        return MEETING_ON

    def wake_on(self):
        """La palabra de activación necesita la voz: "/escucha" la activa también."""
        from core.voice import voice_settings
        from core.voice.wake import missing, wake_config

        config = voice_settings(self.settings)
        absent = missing(config)

        if absent:
            return f"No puedo escuchar la palabra de activación. {absent}"

        set_session(**{VOICE_SETTING: True, WAKE_SETTING: True})
        label = wake_config(config)["wake_label"]
        return (
            f"Escucha activada: di «{label}» y luego lo que quieras; termino de escuchar con un silencio. "
            "No escucho mientras leo en voz alta. Enter en una línea vacía también escucha. "
            '"/sin escucha" la quita.'
        )

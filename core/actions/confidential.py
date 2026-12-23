"""Comandos del modo confidencial (fase G), por texto fijo y sin el IntentEngine.

- "envía esto a Gemini": muestra qué tipos de contenido y cuántos
  caracteres saldrían del último mensaje y pide "confirmar envío". La
  autorización vale una vez y no se guarda.
- "modo local": no sale nada de esta máquina (ni la memoria ni lo
  tecleado) hasta "modo normal" o hasta salir de Asia.
- "modo abierto": sale todo lo que entra al prompt sin pedir autorización
  (ver core/confidential.py), hasta "modo normal" o hasta salir de Asia.
- "qué has enviado afuera": resumen de logs/external_audit.jsonl.
- "qué has hecho hoy" (solo con el flag asia_2_0): resumen de hoy de logs/permisos.jsonl; se
  reconoce igual, por texto exacto, en core/permissions/puente.py.
"""
from core.actions.models import command_text, set_session
from core.audit import summary as audit_summary
from core.confidential import LOCAL_MODE, NORMAL_MODE, OPEN_MODE, exportable_en_sesion, is_local_mode, is_open_mode
from core.permissions import puente
from core.provenance import labels_of

AUTHORIZE_PHRASES = {
    "envia esto a gemini", "enviar esto a gemini", "manda esto a gemini",
    "mandar esto a gemini", "envialo a gemini",
}
CONFIRM_PHRASES = {"confirmar envio", "confirmo envio", "confirmo el envio", "confirmar el envio"}
CANCEL_PHRASES = {"cancelar envio", "cancela el envio", "cancelar el envio"}
SESSION_PHRASES = {"permitir envios esta sesion", "permite envios esta sesion", "permitir envios en esta sesion",
                   "permite los envios de esta sesion", "permitir los envios de esta sesion"}
SESSION_CONFIRM_PHRASES = {"confirmar envios de esta sesion", "confirmo envios de esta sesion", "confirmar envios de la sesion"}
SESSION_OFF_PHRASES = {"no permitir envios", "quitar envios de la sesion", "quita los envios de la sesion", "no permitas envios"}
LOCAL_PHRASES = {"modo local", "activa el modo local", "pasa a modo local"}
NORMAL_PHRASES = {
    "modo normal", "sal del modo local", "salir del modo local", "desactiva el modo local",
    "sal del modo abierto", "salir del modo abierto", "desactiva el modo abierto",
}
OPEN_PHRASES = {"modo abierto", "activa el modo abierto", "pasa a modo abierto"}

OPEN_MODE_WARNING = (
    "Modo abierto (solo en esta sesión): lo que entra al prompt sale al proveedor externo "
    "sin pedirte autorización: lo que escribes, archivos, adjuntos, RAG, resumen del "
    "proyecto, memoria e historial, con sus rutas completas. Siguen el filtro de secretos "
    "y la bitácora; lo emocional nunca sale. El costo y la latencia suben: los prompts "
    'externos son más largos. "modo normal" lo quita.'
)
AUDIT_PHRASES = {
    "que has enviado afuera", "que enviaste afuera", "que has enviado fuera",
    "que has mandado afuera", "muestra la bitacora de envios", "bitacora de envios",
}


def confidential_command(text: str):
    """Nombre del comando o None."""
    command = command_text(text)

    for name, phrases in (
        ("authorize", AUTHORIZE_PHRASES),
        ("confirm", CONFIRM_PHRASES),
        ("cancel", CANCEL_PHRASES),
        ("session", SESSION_PHRASES),
        ("session_confirm", SESSION_CONFIRM_PHRASES),
        ("session_off", SESSION_OFF_PHRASES),
        ("local", LOCAL_PHRASES),
        ("normal", NORMAL_PHRASES),
        ("open", OPEN_PHRASES),
        ("audit", AUDIT_PHRASES),
    ):
        if command in phrases:
            return name

    return None


def pending_send(router):
    """(proveedor, etiquetas) del envío que espera "confirmar envío", o None si no hay ninguno."""
    try:
        (request, _), provider = router.pending_authorization
        return provider, labels_of(request.turn)
    except Exception:
        return None


class ConfidentialActions:
    def handle_confidential_command(self, name):
        router = self.provider_router

        if name == "authorize":
            return self.prepare_send(router)

        if name == "confirm":
            return self.send_confirmed(router)

        if name == "cancel":
            pending = pending_send(router)

            if pending:
                puente.resuelto("enviar", pending[0], False, etiquetas=pending[1], settings=getattr(self, "settings", None))

            return router.cancel_authorization()

        if name == "audit":
            return audit_summary()

        if name == "session":
            return self.prepare_session(router)

        if name == "session_confirm":
            return self.confirm_session(router)

        if name == "session_off":
            router.pending_session = False
            exportable_en_sesion(False)
            return "Listo: nada de lo que tecleas sale a un proveedor externo sin tu sí en cada envío."

        if name == "local":
            set_session(confidential_mode=LOCAL_MODE)
            router.pending_authorization = None
            router.pending_session = False
            exportable_en_sesion(False)
            return (
                "Modo local: no sale nada de esta máquina, ni la memoria ni lo que "
                'escribas, hasta que escribas "modo normal" o salgas de Asia.'
            )

        if name == "open":
            # El aviso sale una vez: al activarlo, no en cada mensaje.
            if is_open_mode(self.settings):
                return 'Ya estás en modo abierto. "modo normal" lo quita.'

            set_session(confidential_mode=OPEN_MODE)
            return OPEN_MODE_WARNING

        # Explícito (no None): con open_mode_default true, "modo normal" también lo quita.
        set_session(confidential_mode=NORMAL_MODE)
        return (
            "Modo normal: lo que escribes puede ir a un proveedor externo si lo usas; "
            "archivos, adjuntos, RAG (salvo fuentes públicas), proyecto y memoria siguen sin salir sin tu autorización."
        )

    def prepare_session(self, router):
        """«permitir envíos esta sesión»: un sí que vale hasta que cierres Asia (o digas «modo local» o «no permitir envíos»)."""
        if is_local_mode(self.settings):
            return 'Estás en modo local: no sale nada de esta máquina. Escribe "modo normal" y luego "permitir envíos esta sesión".'

        if is_open_mode(self.settings) or exportable_en_sesion():
            return "Ya está permitido en esta sesión. \"no permitir envíos\" lo quita."

        provider = self.settings.get("default_provider", "gemini")
        vetoed = puente.vetado("enviar", provider if provider != "ollama" else "gemini", frozenset({"usuario"}),
                               settings=getattr(self, "settings", None))

        if vetoed:
            return vetoed

        router.pending_session = True
        return ("Dejaré salir a un proveedor externo (Gemini u otro) lo que tecleas, sin preguntarte en cada envío, hasta que cierres Asia. "
                "Siguen sin salir la memoria, los archivos, las rutas, lo que se oyó en una reunión y lo emocional; los secretos se redactan "
                'y cada envío queda en la bitácora. Escribe "confirmar envíos de esta sesión" para aceptar; "no permitir envíos" lo quita.')

    def confirm_session(self, router):
        if not getattr(router, "pending_session", False):
            return 'No hay nada por confirmar. Primero escribe "permitir envíos esta sesión".'

        router.pending_session = False

        if is_local_mode(self.settings):
            return 'Estás en modo local: no lo activo. Escribe "modo normal" y vuelve a pedirlo.'

        exportable_en_sesion(True)
        puente.resuelto("enviar", "sesion", True, etiquetas=frozenset({"usuario"}), settings=getattr(self, "settings", None))
        return 'Listo: lo que tecleas puede salir a un proveedor externo hasta que cierres Asia. "no permitir envíos" lo quita.'

    def prepare_send(self, router):
        """"envía esto a Gemini". Con el flag asia_2_0, una regla prohibido o el modo local lo paran ya al
        prepararlo: no se ofrece un "confirmar envío" que luego se negaría."""
        answer = router.prepare_authorization()
        pending = pending_send(router)

        if not pending:
            return answer

        vetoed = puente.vetado("enviar", pending[0], pending[1], settings=getattr(self, "settings", None))

        if vetoed:
            router.pending_authorization = None
            return vetoed

        return answer

    def send_confirmed(self, router):
        """"confirmar envío" pasa por el motor de permisos (core/permissions/puente.py): solo lo para una
        política fija (lo emocional nunca sale) y el sí queda en logs/permisos.jsonl con el sha256 de lo
        enviado, el mismo de logs/external_audit.jsonl."""
        pending = pending_send(router)

        if not pending:
            return router.send_authorized()

        provider, labels = pending
        settings = getattr(self, "settings", None)
        forbidden = puente.antes("enviar", provider, labels, settings)

        if forbidden:
            router.pending_authorization = None
            return forbidden

        router.last_external_send = None
        answer = router.send_authorized()
        sent = getattr(router, "last_external_send", None) or {}
        puente.resuelto("enviar", provider, True, etiquetas=sent.get("tipos") or labels, sha256=sent.get("sha256"),
                        settings=settings)
        return answer

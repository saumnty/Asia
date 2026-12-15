"""Proveedores por niveles (2.x, flag asia_2_x). Diseño en 2x_DISENO.md, sección 17.

Nivel 1: el modelo de tu Ollama. Nivel 2: Gemini gratis. Nivel 3: Claude Code por delegación (solo código).

- El nivel lo decide el **tipo de tarea** que declara quien llama (tabla TAREAS), nunca el modelo ni el contenido.
- Lo delicado (etiquetas o texto: core/x2/sensible.py), el modo confidencial «local» y un tipo no declarado: nivel 1.
- Se sube solo si el local falla dos veces o si lo pides, **siempre con tu «sí»**, viendo lo que se enviaría. Sin
  nadie presente no se sube nunca.
- Nivel 2: tope de 5 USD/mes y de llamadas al mes; bitácora en logs/external_audit.jsonl (sin el texto).
- Los clientes de nivel 2 y 3 los pone quien llama. Hoy Asia no conecta ninguno (solo las pruebas, con falsos):
  no sale nada a la red desde aquí.
"""
from dataclasses import dataclass

from providers.capa import ErrorProveedores, Proveedor, RegistroGastos, estimar_tokens, hash_prompt

from core import confidential, flag_2x
from core.audit import log_external_send, prompt_hash
from core.permissions import Request
from core.secrets_filter import redact_messages
from core.x2 import comun, sensible
from core.x2 import proveedores as pv

TAREAS = {                                  # tipo: (empieza, techo)
    "charla": (1, 1), "ordenes": (1, 1), "memoria": (1, 1), "recordatorios": (1, 1), "archivos": (1, 1),
    "resumen_propio": (1, 1), "afecto": (1, 1), "reunion": (1, 1), "correo": (1, 1),
    "conocimiento": (1, 2), "afirmaciones_publicas": (1, 2), "traduccion_publica": (1, 2), "debate": (1, 2),
    "codigo": (1, 3),
}
PUBLICAS = frozenset({"usuario", "publica"})                    # lo único que puede ver el nivel 2
DE_CODIGO = PUBLICAS | {"archivo", "proyecto"}                  # el nivel 3 trabaja sobre tu repo
TARIFAS = {"gemini": {"entrada": 0.30, "salida": 2.50}}         # USD por millón, estimadas (core/x2/cableado.py)
LLAMADAS_MES = 100                                              # tope del nivel 2 mientras no decidas otro
IMPORTE_NIVEL_3 = 0.01                                          # usa tu plan, no la API: el importe hace que pregunte
TOPE_PREVIA = 1500
SIN_CLIENTE_2 = "No hay cliente de nivel 2 conectado (está en simulado): no se envió nada."
SIN_CLIENTE_3 = "Para el nivel 3 usa /delegar <tarea> (te pregunta cada vez). No se envió nada."
SIN_PERSONA = "Sin nadie presente no subo de nivel."
NO_SE_ENVIO = "No se envió nada."
MUY_LARGO = f"{NO_SE_ENVIO} Pasa de {TOPE_PREVIA} caracteres y no podrías verlo entero antes de decir que sí."
SIN_SI = "El envío no pasó por tu «sí»: revisa config/permisos.json. No se envió nada."


@dataclass
class Resultado:
    texto: str = ""
    nivel: int = 0          # quién respondió; 0 = nadie
    motivo: str = ""        # por qué no se subió o no se pudo


def permitidos(tipo, etiquetas, texto, modo="normal") -> tuple:
    """(niveles que puede usar esta tarea, por qué no más). Siempre incluye el 1."""
    empieza, techo = TAREAS.get(str(tipo), (1, 1))
    etiquetas = frozenset(str(e).strip().lower() for e in etiquetas)

    if modo == "local":
        return (1,), "estás en modo confidencial local"

    if techo == 1:
        return (1,), "este tipo de tarea no sale nunca de tu PC" if tipo in TAREAS else "tipo de tarea no declarado"

    if delicado := sensible.motivo(texto):
        return (1,), f"parece {delicado}"

    niveles = [1]

    if etiquetas and etiquetas <= PUBLICAS:
        niveles.append(2)

    if techo == 3 and etiquetas and etiquetas <= DE_CODIGO:
        niveles.append(3)

    return tuple(niveles), "" if len(niveles) > 1 else "lleva contenido tuyo (" + ", ".join(sorted(etiquetas)) + ")"


def para_enviar(texto) -> str:
    """Lo que saldría: sin secretos ni rutas absolutas."""
    limpios, _ = redact_messages([{"role": "user", "content": str(texto)}])
    return confidential.redact_paths(limpios[0]["content"])


class _SoloConSi(Proveedor):
    """El cliente del nivel 2 detrás de tu «sí»: si el motor dejó pasar sin preguntar, no se envía."""

    def __init__(self, cliente, preguntado):
        self.cliente, self.preguntado = cliente, preguntado
        self.nombre, self.local = cliente.nombre, cliente.local

    def disponible(self) -> bool:
        return self.cliente.disponible()

    def completar(self, mensajes, **opciones) -> str:
        if not self.preguntado:
            raise PermissionError(SIN_SI)

        return self.cliente.completar(mensajes, **opciones)


def _limpio(texto) -> str:
    return "".join(c for c in str(texto or "") if c == "\n" or c.isprintable()).strip()


class Escalador:
    """Una pregunta por los niveles. local(texto)->str; nivel2: un Proveedor no local; nivel3(texto)->str."""

    def __init__(self, settings, engine, local, nivel2=None, nivel3=None, registro=None, reloj=None, config=None,
                 nombres=None):
        self.settings, self.engine, self.local = settings, engine, local
        self.nivel2, self.nivel3 = nivel2, nivel3
        self.nombres = nombres or (lambda: [])      # tu nombre no sale: va «el usuario» y se restaura al mostrar
        self.registro, self.reloj = registro, reloj
        config = dict(config or {})
        uso = {"llamadas_mes": LLAMADAS_MES, **(config.get("limites_uso") or {})}
        self.config = pv.config_segura({"cadenas": {"general": ["gemini"], "codigo": ["gemini"]}, "tarifas": TARIFAS,
                                        "timeout": 120.0, **config, "limites_uso": uso})

    def responder(self, tipo, texto, *, etiquetas=("usuario",), ask=None, comprobar=None, lo_pido=False) -> Resultado:
        """comprobar(respuesta)->bool: la prueba medible de que vale (un JSON que se lee, un pytest...)."""
        if not flag_2x.activo(self.settings):
            return Resultado(motivo=comun.FLAG_APAGADO)

        if confidential.ollama_is_external(self.settings):
            return Resultado(motivo="Tu ollama_host no es esta máquina: no uso niveles así.")

        texto = str(texto or "").strip()
        local = ""

        if not lo_pido:
            for _ in range(2):                              # un reintento en el mismo nivel
                local = self._intentar_local(texto, comprobar)

                if local:
                    return Resultado(local, 1)

        modo = "local" if "local" in (comun.modo(self.settings), getattr(self.engine, "mode", "normal")) else "normal"
        niveles, porque = permitidos(tipo, etiquetas, texto, modo)
        fallo = "" if lo_pido else "El modelo local falló dos veces. "

        if len(niveles) == 1:
            return Resultado(motivo=f"{fallo}No subo de nivel: {porque}.")

        if ask is None or not getattr(self.engine, "attended", True):
            return Resultado(motivo=fallo + SIN_PERSONA)

        if 2 in niveles:
            resultado, salio = self._nivel_2(tipo, texto, etiquetas, ask)

            # Sin tu «sí» (o sin cliente) no se propone nada más; solo tras un envío fallido se pasa al 3.
            if resultado.nivel or not salio or 3 not in niveles:
                resultado.motivo = (fallo + resultado.motivo).strip()
                return resultado

        resultado = self._nivel_3(texto, etiquetas, ask)
        resultado.motivo = (fallo + resultado.motivo).strip()
        return resultado

    def _intentar_local(self, texto, comprobar) -> str:
        try:
            respuesta = _limpio(self.local(texto))
            return respuesta if respuesta and (comprobar is None or comprobar(respuesta)) else ""
        except Exception:                                   # error o tiempo agotado: es la señal de fallo
            return ""

    def _previa(self, quien, envio) -> str:
        return (f"{quien}\nRevisa que no lleve nada delicado.\n"
                f"Se enviaría ({len(envio)} caracteres):\n{envio}")

    def _nivel_2(self, tipo, texto, etiquetas, ask) -> tuple:
        """(resultado, True si de verdad se envió algo)."""
        if self.nivel2 is None:
            return Resultado(motivo=SIN_CLIENTE_2), False

        envio = pv.sin_nombre(para_enviar(texto), self.nombres())

        if len(envio) > TOPE_PREVIA:
            return Resultado(motivo=MUY_LARGO), False

        preguntado = []
        completador = pv.crear(self.settings, self.engine, [_SoloConSi(self.nivel2, preguntado)], self.config,
                               self.registro, self.reloj)
        queda = max(0.0, completador.config["presupuesto"]["mes"] - completador.gastado_mes())
        quien = (f"Nivel 2: {self.nivel2.nombre}. La capa gratis puede usar lo enviado para mejorar sus productos. "
                 f"Quedan {queda:.2f} USD del tope de este mes.")

        def preguntar(pregunta, detalle):
            preguntado.append(True)
            respuesta = ask(pregunta, self._previa(quien, envio))
            return respuesta

        antes = completador.gastado_mes(), completador.registro.gastado(completador.reloj())["llamadas_mes"]

        try:
            dada = completador.completar([{"role": "user", "content": envio}], dominio="general",
                                         etiquetas=tuple(etiquetas), ask=preguntar, max_tokens=800)
        except ErrorProveedores as error:
            if not preguntado and any("PermissionError" in i["motivo"] for i in error.intentos):
                return Resultado(motivo=SIN_SI), False

            motivos = [i["motivo"] for i in error.intentos]
            despues = completador.registro.gastado(completador.reloj())["llamadas_mes"]
            salio = despues > antes[1]
            return Resultado(motivo=(f"El nivel 2 no respondió ({', '.join(motivos)})." if salio else
                                     f"{NO_SE_ENVIO} ({', '.join(motivos) or 'sin candidatos'})")), salio

        return Resultado(pv.con_nombre(_limpio(dada.texto), self.nombres()), 2), True

    def _nivel_3(self, texto, etiquetas, ask) -> Resultado:
        if self.nivel3 is None:
            return Resultado(motivo=SIN_CLIENTE_3)

        envio = para_enviar(texto)

        if len(envio) > TOPE_PREVIA:
            return Resultado(motivo=MUY_LARGO)

        mensajes = [{"role": "user", "content": envio}]
        permiso = self.engine.authorize(
            Request("proveedor", "enviar", "claude-code", etiquetas=frozenset(etiquetas), importe=IMPORTE_NIVEL_3,
                    sha256=prompt_hash(mensajes),
                    detalle=self._previa("Nivel 3: Claude Code por delegación (usa tu plan).", envio)), ask)

        if not permiso.permitido:
            return Resultado(motivo=NO_SE_ENVIO)

        registro = self.registro or RegistroGastos()
        ok = False

        try:
            dada = _limpio(self.nivel3(envio))
            ok = bool(dada)
        except Exception as error:
            return Resultado(motivo=f"El nivel 3 falló ({type(error).__name__}).")
        finally:
            log_external_send("claude-code", None, set(etiquetas), mensajes, "motor de permisos", ok=ok)
            registro.registrar("claude-code", estimar_tokens(envio), 0, 0.0, hash_prompt(mensajes), externo=True)

        return Resultado(dada, 3) if ok else Resultado(motivo="El nivel 3 no devolvió nada.")


USO = ("Uso: /preguntar [codigo] <pregunta> (intenta en local y, si falla, propone subir) · "
       "/subir [codigo] <pregunta> (lo pides tú). Siempre con tu «sí».")
NOMBRES = {1: "tu modelo local", 2: "Gemini", 3: "Claude Code"}


def _comando(brain, resto, engine, ask, lo_pido) -> str:
    palabras = resto.split(maxsplit=1)

    if palabras and palabras[0].lower() == "codigo":
        tipo, texto = "codigo", palabras[1] if len(palabras) > 1 else ""
    else:
        tipo, texto = "conocimiento", resto

    if not texto.strip():
        return USO

    local = getattr(brain, "chat_local_2x", None)

    if local is None:
        from core.maraton.modelo import ChatLocal, ModeloNoLocal

        try:
            local = ChatLocal(brain.settings)               # nunca sale: se niega si el host no es local
        except ModeloNoLocal as error:
            return str(error)

    escalador = Escalador(brain.settings, engine, local, getattr(brain, "cliente_nivel2", None),
                          getattr(brain, "cliente_nivel3", None), getattr(brain, "registro_2x", None),
                          nombres=lambda: pv.nombres_del_usuario(brain))
    resultado = escalador.responder(tipo, texto, ask=ask, lo_pido=lo_pido)
    partes = [resultado.motivo] if resultado.motivo else []

    if resultado.nivel:
        partes.append(f"[nivel {resultado.nivel}: {NOMBRES[resultado.nivel]}]\n{resultado.texto}")

    return "\n".join(partes)


def comando_preguntar(brain, resto, engine, ask) -> str:
    return _comando(brain, resto, engine, ask, False)


def comando_subir(brain, resto, engine, ask) -> str:
    return _comando(brain, resto, engine, ask, True)

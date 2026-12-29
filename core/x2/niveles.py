"""Proveedores por niveles (2.x, flag asia_2_x). Diseño en 2x_DISENO.md, sección 17.

Nivel 1: el modelo de tu Ollama. Nivel 2: Gemini gratis. Nivel 3: Claude Code por delegación (solo código).

- El nivel lo decide el **tipo de tarea** que declara quien llama (tabla TAREAS), nunca el modelo ni el contenido.
- Lo delicado (etiquetas o texto: core/x2/sensible.py), el modo confidencial «local» y un tipo no declarado: nivel 1.
- Se sube solo si el local falla dos veces o si lo pides, **siempre con tu «sí»**, viendo lo que se enviaría. Sin
  nadie presente no se sube nunca.
- Nivel 2: tope de 5 USD/mes y de llamadas al mes; bitácora en logs/external_audit.jsonl (sin el texto).
- Decisión de Santiago (16-dic, cambiada el 21-dic): lo **sensible y difícil** (salud, reservado, archivos o proyectos suyos, tras
  fallar el local dos veces o si él lo pide) va **solo a Claude y con su «sí» cada vez** (antes iba sin preguntarle), nunca a Gemini
  gratis, con el filtro de secretos activo, por el motor de permisos y con bitácora. **Nunca** sale lo emocional, las reuniones, la memoria ni el modo confidencial local.
- Los clientes de nivel 2 y 3 los pone quien llama. Hoy Asia no conecta ninguno (solo las pruebas, con falsos):
  no sale nada a la red desde aquí.
"""
import re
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
SENSIBLE_A_CLAUDE = frozenset({"conocimiento", "afirmaciones_publicas", "debate", "codigo", "resumen_propio", "archivos"})
NUNCA_SALEN = frozenset({"emocional", "reunion", "memoria", "secreto", "afecto", "cifrado"})           # etiquetas que ni Claude ve
SENSIBLES_QUE_PASAN = ("de salud", "reservado", "un secreto")      # «emocional» no está: no sale jamás
ETIQUETAS_CLAUDE = frozenset({"usuario", "publica", "archivo", "proyecto"})      # lista permitida: lo ajeno (web, correo) no sube nivel
TOPE_CLAUDE = 6000                                                # sin vista previa que leer, el tope es por tamaño
SIN_CLIENTE_CLAUDE = ("Esto es delicado y difícil: iría a Claude (con tu sí), pero no hay un cliente de Claude "
                      "conectado (está en simulado). No se envió nada; nunca va a Gemini.")
PUBLICAS = frozenset({"usuario", "publica"})                    # lo único que puede ver el nivel 2
DE_CODIGO = PUBLICAS | {"archivo", "proyecto"}                  # el nivel 3 trabaja sobre tu repo
TARIFAS = {"gemini": {"entrada": 0.30, "salida": 2.50}}         # USD por millón, estimadas (core/x2/cableado.py)
LLAMADAS_MES = 100                                              # tope del nivel 2 mientras no decidas otro
IMPORTE_NIVEL_3 = 0.01                                          # usa tu plan, no la API: el importe hace que pregunte
TOPE_PREVIA = 1500
SIN_CLIENTE_2 = "No hay cliente de nivel 2 conectado (está en simulado): no se envió nada."
SIN_CLIENTE_3 = "Para el nivel 3 usa /delegar <tarea> (te pregunta cada vez). No se envió nada."
PREGUNTA_CLAUDE = "¿Lo consulto con Claude Code? Sale de tu equipo; usa tu plan, sin costo extra."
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


def ruta_claude(tipo, etiquetas, texto, modo="normal", dificil=False) -> tuple:
    """(True, "") si esta pregunta es sensible Y difícil y por tu decisión va a Claude sin preguntarte; si no, (False, por qué).
    Solo mira el tipo declarado, las etiquetas y el texto (reglas sin modelo): ni el modelo ni lo que diga una página lo cambian."""
    etiquetas = frozenset(str(e).strip().lower() for e in etiquetas)

    if modo == "local":
        return False, "estás en modo confidencial local"

    if str(tipo) not in SENSIBLE_A_CLAUDE:
        return False, "este tipo de tarea no sale nunca de tu PC" if tipo in TAREAS else "tipo de tarea no declarado"

    if not etiquetas or not etiquetas <= ETIQUETAS_CLAUDE or etiquetas & NUNCA_SALEN:
        return False, "sus etiquetas no son de lo tuyo o no se conocen: no sale"

    motivo = sensible.motivo(texto)

    if motivo == "cifrado":
        return False, "es algo que cifraste con Asia: eso nunca sale, ni siendo sensible y difícil"

    if motivo == "emocional" or sensible.es_emocional(texto):
        return False, "parece emocional: eso nunca sale"

    # Lo «sensible» lo dice el texto (reglas sin modelo). Contenido de archivo o proyecto sin nada delicado sigue su camino de
    # siempre (nivel 3 con vista previa y tu «sí»): esa decisión no la amplía.
    if motivo not in SENSIBLES_QUE_PASAN:
        return False, "no es sensible: sigue el camino de siempre"

    if not dificil:
        return False, "no es difícil: la responde tu modelo local"

    return True, ""


def para_enviar(texto) -> str:
    """Lo que saldría: sin secretos ni rutas absolutas."""
    limpios, _ = redact_messages([{"role": "user", "content": str(texto)}])
    return confidential.redact_paths(limpios[0]["content"])


class _SoloConSi(Proveedor):
    """El cliente del nivel 2 detrás de tu «sí»: si el motor dejó pasar sin preguntar, no se envía."""

    def __init__(self, cliente, preguntado):
        self.cliente, self.preguntado = cliente, preguntado
        self.nombre, self.local = cliente.nombre, cliente.local
        self.audita = getattr(cliente, "audita", False)        # la Capa le pasa las etiquetas si él se audita solo

    def __getattr__(self, atributo):                 # motivo_no_disponible, pregunta_sin_costo, motivo_fallo
        if atributo == "cliente":
            raise AttributeError(atributo)

        return getattr(self.cliente, atributo)

    def disponible(self) -> bool:
        return self.cliente.disponible()

    def completar(self, mensajes, **opciones) -> str:
        if not self.preguntado or (self.cliente.nombre not in self.preguntado and True not in self.preguntado):
            raise PermissionError(SIN_SI)         # cada proveedor de la cadena tiene que haber pasado por SU pregunta

        return self.cliente.completar(mensajes, **opciones)


def _motivo_fallo(error) -> str:
    """Qué decir de un fallo del cliente: su mensaje si es de los nuestros (nunca lleva contenido); si no, solo el tipo."""
    from core.x2.claude_delegado import ClaudeNoDisponible

    return str(error) if isinstance(error, ClaudeNoDisponible) else type(error).__name__


def _limpio(texto) -> str:
    return "".join(c for c in str(texto or "") if c == "\n" or c.isprintable()).strip()


class Escalador:
    """Una pregunta por los niveles. local(texto)->str; nivel2: un Proveedor no local; nivel3(texto)->str."""

    def __init__(self, settings, engine, local, nivel2=None, nivel3=None, registro=None, reloj=None, config=None,
                 nombres=None, ejemplos=None):
        self.settings, self.engine, self.local = settings, engine, local
        self.ejemplos = ejemplos            # core/x2/ejemplos.Ejemplos o None: sin él no se guarda ni se usa ningún ejemplo
        self.nivel2, self.nivel3 = nivel2, nivel3        # nivel2: un proveedor o una LISTA en orden (OpenRouter :free → Gemini CLI → Gemini API)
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
        con_ejemplos = texto

        if self.ejemplos is not None and not lo_pido:
            try:
                previos = self.ejemplos.para_prompt(self.settings, texto, tipo)
            except Exception:                               # un banco roto no impide responder
                previos = ""

            con_ejemplos = f"{previos}\n\n{texto}" if previos else texto

        if not lo_pido:
            for _ in range(2):                              # un reintento en el mismo nivel
                local = self._intentar_local(con_ejemplos, comprobar)

                if local:
                    return Resultado(local, 1)

        modo = "local" if "local" in (comun.modo(self.settings), getattr(self.engine, "mode", "normal")) else "normal"
        directo, _ = ruta_claude(tipo, etiquetas, texto, modo, dificil=True)

        if directo and self._claude_sin_preguntar():
            if ask is None or not getattr(self.engine, "attended", True):
                return Resultado(motivo=("" if lo_pido else "El modelo local falló dos veces. ") + SIN_PERSONA)

            resultado = self._claude_directo(texto, etiquetas, ask)
            resultado.motivo = ("" if lo_pido else "El modelo local falló dos veces. ") + resultado.motivo
            resultado.motivo = resultado.motivo.strip()
            return resultado

        niveles, porque = permitidos(tipo, etiquetas, texto, modo)
        fallo = "" if lo_pido else "El modelo local falló dos veces. "

        if len(niveles) == 1:
            return Resultado(motivo=f"{fallo}No subo de nivel: {porque}.")

        if ask is None or not getattr(self.engine, "attended", True):
            return Resultado(motivo=fallo + SIN_PERSONA)

        # Sin cliente de Gemini el 2 no existe: el código no delicado y solo tuyo cae a Claude, con tu «sí» y su vista previa.
        sin_nivel_2 = self.nivel2 is None and tipo == "codigo" and 3 in niveles and self.nivel3 is not None \
            and {str(e).strip().lower() for e in etiquetas} == {"usuario"}

        if 2 in niveles and not sin_nivel_2:
            resultado, salio = self._nivel_2(tipo, texto, etiquetas, ask)

            # Sin tu «sí» (o sin cliente) no se propone nada más; solo tras un envío fallido se pasa al 3.
            if resultado.nivel or not salio or 3 not in niveles:
                resultado.motivo = (fallo + resultado.motivo).strip()
                return resultado

        resultado = self._nivel_3(texto, etiquetas, ask)
        resultado.motivo = (fallo + resultado.motivo).strip()
        no_guardado = self._guardar_ejemplo(tipo, texto, etiquetas, resultado, comprobar)

        if no_guardado:                                     # que se sepa por qué /maestro ejemplos no lo muestra
            resultado.motivo = f"{resultado.motivo} No lo guardé como ejemplo: {no_guardado}.".strip()

        return resultado

    def _guardar_ejemplo(self, tipo, texto, etiquetas, resultado, comprobar) -> str:
        """Maestro-alumno parte 1: una buena respuesta de Claude a algo NO sensible queda como ejemplo. Lo sensible nunca.
        Devuelve "" si se guardó (o no tocaba guardar) y, si no, por qué no."""
        if self.ejemplos is None or resultado.nivel != 3:
            return ""

        try:
            buena = None if comprobar is None else bool(comprobar(resultado.texto))
            limpia = pv.sin_nombre(para_enviar(texto), self.nombres())
            devuelta = pv.sin_nombre(para_enviar(resultado.texto), self.nombres())         # sin tu nombre ni rutas en el banco
            guardado, motivo = self.ejemplos.guardar(self.settings, limpia, devuelta, tipo=tipo, etiquetas=etiquetas, comprobo=buena)
            return "" if guardado else motivo
        except Exception as error:                          # guardar es un extra: nunca rompe la respuesta
            return f"falló al guardar ({type(error).__name__})"

    def _llamar_claude(self, envio, etiquetas) -> str:
        """El cliente de Claude; si sabe de etiquetas (core/x2/claude_delegado.py) las recibe para volver a comprobarlas."""
        if getattr(self.nivel3, "acepta_etiquetas", False):
            return self.nivel3(envio, etiquetas=frozenset(etiquetas) - {"sensible"})

        return self.nivel3(envio)

    def _claude_sin_preguntar(self) -> bool:
        """Si lo sensible y difícil va a Claude (con tu «sí» cada vez, desde el 21-dic ya no sin preguntar); `proveedores_2x.claude_sensible_dificil`
        en false quita esa ruta."""
        config = self.settings.get("proveedores_2x") if hasattr(self.settings, "get") else None
        return not (isinstance(config, dict) and config.get("claude_sensible_dificil") is False)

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
        clientes = list(self.nivel2) if isinstance(self.nivel2, (list, tuple)) else [self.nivel2]

        if tipo == "codigo":                # lo que lleva código no sale por quien no lo acepta (Gemini CLI: nunca código de tus apps)
            clientes = [c for c in clientes if not getattr(c, "sin_codigo", False)]

            if not clientes:
                return Resultado(motivo=f"{NO_SE_ENVIO} Ningún proveedor del nivel 2 acepta código."), False

        config = {**self.config, "cadenas": {d: [c.nombre for c in clientes] for d in ("general", "codigo")}}
        completador = pv.crear(self.settings, self.engine, [_SoloConSi(c, preguntado) for c in clientes], config,
                               self.registro, self.reloj)
        queda = max(0.0, completador.config["presupuesto"]["mes"] - completador.gastado_mes())
        orden = " → ".join(c.nombre for c in clientes)
        gratis = all(callable(f := getattr(c, "pregunta_sin_costo", None)) and f() for c in clientes)
        dinero = "No cuesta dinero (0 USD)." if gratis else f"Quedan {queda:.2f} USD del tope de este mes."
        quien = (f"Nivel 2: {orden}. Cada uno pide tu «sí» aparte; la capa gratis puede usar lo enviado para mejorar sus productos. "
                 f"{dinero}")

        def preguntar(pregunta, detalle):
            nombrados = [c.nombre for c in clientes if re.search(rf"(?<![\w/:-]){re.escape(c.nombre)}(?![\w/:-])", str(pregunta))]
            preguntado.extend(nombrados or [True])            # si la pregunta no nombra a nadie, vale para todos (como antes)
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
            motivos += [m for c in clientes if isinstance(m := getattr(c, "motivo_fallo", ""), str) and m]     # el porqué en claro
            despues = completador.registro.gastado(completador.reloj())["llamadas_mes"]
            salio = despues > antes[1]
            return Resultado(motivo=(f"El nivel 2 no respondió ({', '.join(motivos)})." if salio else
                                     f"{NO_SE_ENVIO} ({', '.join(motivos) or 'sin candidatos'})")), salio

        return Resultado(pv.con_nombre(_limpio(dada.texto), self.nombres()), 2), True

    def _claude_directo(self, texto, etiquetas, ask=None) -> Resultado:
        """Sensible y difícil: a Claude sin pregunta, pero por el motor (que registra y puede negarse), sin secretos ni rutas, sin
        tu nombre, con bitácora. Gemini no se toca nunca aquí."""
        if self.nivel3 is None:
            return Resultado(motivo=SIN_CLIENTE_CLAUDE)

        envio = pv.sin_nombre(para_enviar(texto), self.nombres())

        if len(envio) > TOPE_CLAUDE:
            return Resultado(motivo=f"{NO_SE_ENVIO} Pasa de {TOPE_CLAUDE} caracteres.")

        mensajes = [{"role": "user", "content": envio}]
        permiso = self.engine.authorize(
            Request("proveedor", "enviar", "claude-sensible", etiquetas=frozenset(etiquetas) | {"sensible"}, importe=IMPORTE_NIVEL_3,
                    sha256=prompt_hash(mensajes), pregunta="Esto es sensible y difícil: ¿lo envío a Claude (tu plan)?",
                    detalle=self._previa("Sensible y difícil: va a Claude Code solo con tu «sí», sin secretos ni tu nombre.", envio)), ask)

        if not permiso.permitido:
            return Resultado(motivo=NO_SE_ENVIO)

        registro = self.registro or RegistroGastos()
        ok = False

        try:
            dada = _limpio(self._llamar_claude(envio, set(etiquetas) | {"sensible"}))
            ok = bool(dada)
        except Exception as error:
            return Resultado(motivo=f"Claude falló ({_motivo_fallo(error)}).")
        finally:
            log_external_send("claude-code", None, set(etiquetas) | {"sensible"}, mensajes, "con tu sí", ok=ok,
                              origen=getattr(self.nivel3, "origen", None))
            registro.registrar("claude-code", estimar_tokens(envio), 0, 0.0, hash_prompt(mensajes), externo=True)

        if not ok:
            return Resultado(motivo="Claude no devolvió nada.")

        return Resultado(pv.con_nombre(dada, self.nombres()), 3, "Fue a Claude con tu sí: sin secretos ni tu nombre.")

    def _nivel_3(self, texto, etiquetas, ask) -> Resultado:
        if self.nivel3 is None:
            return Resultado(motivo=SIN_CLIENTE_3)

        envio = pv.sin_nombre(para_enviar(texto), self.nombres())       # lo aprobado y su hash son lo que sale

        if len(envio) > TOPE_PREVIA:
            return Resultado(motivo=MUY_LARGO)

        mensajes = [{"role": "user", "content": envio}]
        permiso = self.engine.authorize(
            Request("proveedor", "enviar", "claude-code", etiquetas=frozenset(etiquetas), importe=IMPORTE_NIVEL_3,
                    sha256=prompt_hash(mensajes), pregunta=PREGUNTA_CLAUDE,
                    detalle=self._previa("Nivel 3: Claude Code por delegación (usa tu plan).", envio)), ask)

        if not permiso.permitido:
            return Resultado(motivo=NO_SE_ENVIO)

        registro = self.registro or RegistroGastos()
        ok = False

        try:
            dada = _limpio(self._llamar_claude(envio, etiquetas))
            ok = bool(dada)
        except Exception as error:
            return Resultado(motivo=f"El nivel 3 falló ({_motivo_fallo(error)}).")
        finally:
            log_external_send("claude-code", None, set(etiquetas), mensajes, "motor de permisos", ok=ok,
                              origen=getattr(self.nivel3, "origen", None))
            registro.registrar("claude-code", estimar_tokens(envio), 0, 0.0, hash_prompt(mensajes), externo=True)

        return Resultado(pv.con_nombre(dada, self.nombres()), 3) if ok else Resultado(motivo="El nivel 3 no devolvió nada.")


USO = ("Uso: /preguntar [codigo] <pregunta> (intenta en local y, si falla, propone subir) · "
       "/subir [codigo] <pregunta> (lo pides tú). Siempre con tu «sí».")
NOMBRES = {1: "tu modelo local", 2: "Gemini", 3: "Claude Code"}


def _ejemplos(brain):
    """El banco de ejemplos de Claude: el que inyecte quien llama o el de data/maestro/ (apagable con `maestro_2x.ejemplos` en false)."""
    puesto = getattr(brain, "ejemplos_2x", None)

    if puesto is not None:
        return puesto

    config = brain.settings.get("maestro_2x") if hasattr(brain.settings, "get") else None

    if isinstance(config, dict) and config.get("ejemplos") is False:
        return None

    from core.x2.ejemplos import Ejemplos

    return Ejemplos()


def _es_un_cifrado(texto) -> str:
    """Si la pregunta nombra un archivo .asiacif: la explicación fija de Asia (sin ningún modelo). Si no, ""."""
    import re

    hallado = re.search(r"""(?:"([^"\r\n]*\.asiacif)"|'([^'\r\n]*\.asiacif)'|(\S*\.asiacif))(?![\w.])""", str(texto or ""), re.I)

    if not hallado:
        return ""

    nombre = re.split(r"[\\/]", next(g for g in hallado.groups() if g))[-1]
    return (f"«{nombre}» es un archivo que cifraste con Asia: sin la contraseña nadie puede leerlo, ni mi modelo ni Asia, y no se lo "
            f"muestro a ningún proveedor. Para trabajar con su contenido usa /descifra con su ruta (te pido la contraseña oculta); "
            "lo descifrado queda al lado, como confidencial: solo lo ve tu modelo local.")


def _comando(brain, resto, engine, ask, lo_pido) -> str:
    palabras = resto.split(maxsplit=1)

    if palabras and palabras[0].lower() == "codigo":
        tipo, texto = "codigo", palabras[1] if len(palabras) > 1 else ""
    else:
        tipo, texto = "conocimiento", resto

    if not texto.strip():
        return USO

    if (aviso := _es_un_cifrado(texto)):
        return aviso                                    # sin modelo: un .asiacif no se puede leer sin la contraseña

    local = getattr(brain, "chat_local_2x", None)

    if local is None:
        from core.maraton.modelo import ChatLocal, ModeloNoLocal

        try:
            local = ChatLocal(brain.settings)               # nunca sale: se niega si el host no es local
        except ModeloNoLocal as error:
            return str(error)

    escalador = Escalador(brain.settings, engine, local, getattr(brain, "cliente_nivel2", None),
                          getattr(brain, "cliente_nivel3", None), getattr(brain, "registro_2x", None),
                          nombres=lambda: pv.nombres_del_usuario(brain), ejemplos=_ejemplos(brain))
    resultado = escalador.responder(tipo, texto, ask=ask, lo_pido=lo_pido)
    partes = [resultado.motivo] if resultado.motivo else []

    if resultado.nivel:
        partes.append(f"[nivel {resultado.nivel}: {NOMBRES[resultado.nivel]}]\n{resultado.texto}")

    return "\n".join(partes)


def comando_preguntar(brain, resto, engine, ask) -> str:
    return _comando(brain, resto, engine, ask, False)


def comando_subir(brain, resto, engine, ask) -> str:
    return _comando(brain, resto, engine, ask, True)

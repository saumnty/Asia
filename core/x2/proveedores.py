"""2.x (g): la capa de proveedores conectada a aprendizaje, M y Brain, detrás de asia_2_x.

- Con el flag apagado no se crea nada (devuelve None) y todo sigue por el modelo local de siempre.
- Tope duro de 5 USD al mes: la config puede bajarlo, nunca subirlo ni quitarlo.
- Modo confidencial «local» (en settings o en el motor): solo proveedores locales; nada sale.
- Lo emocional y lo marcado como secreto nunca llega a un externo, aunque el motor dijera que sí.
- Sin red real aquí: los proveedores los pone quien llama (en pruebas, falsos). Los errores no llevan contenido.
"""
import re

from providers.capa import Capa, ErrorProveedores, Proveedor

from core.x2 import comun

TOPE_MES = 5.0
SOLO_LOCAL = frozenset({"emocional", "secreto", "secretos"})
ETIQUETAS_APRENDIZAJE = frozenset({"publica"})
ETIQUETAS_M = frozenset({"archivo"})


GENERICO = "el usuario"


def nombres_del_usuario(brain) -> list:
    """Tu nombre para taparlo ante un externo: el de la memoria y los de settings["proveedores_2x"]["nombres"]."""
    nombres = []

    try:
        propio = brain.memory.load().get("nombre")
    except (AttributeError, OSError, ValueError, TypeError):
        propio = None

    extra = (brain.settings.get("proveedores_2x") or {}).get("nombres") if isinstance(brain.settings, dict) else None
    candidatos = [propio, *(extra if isinstance(extra, list) else [])]

    for n in candidatos:
        if isinstance(n, str) and len(n.strip()) >= 2 and n.strip().lower() not in {x.lower() for x in nombres}:
            nombres.append(n.strip())

    return sorted(nombres, key=len, reverse=True)


def sin_nombre(texto, nombres) -> str:
    """Cambia tu nombre por «el usuario» (sin mayúsculas ni acentos que lo escondan)."""
    for n in nombres:
        texto = re.sub(rf"(?<!\w){re.escape(n)}(?!\w)", GENERICO, str(texto), flags=re.IGNORECASE)

    return str(texto)


def con_nombre(texto, nombres) -> str:
    """Lo contrario, al mostrar: «el usuario» vuelve a ser tu primer nombre."""
    if not nombres:
        return str(texto)

    return re.sub(r"(?<!\w)el usuario(?!\w)", nombres[0], str(texto), flags=re.IGNORECASE)


class SinNombre(Proveedor):
    """Envuelve a un proveedor externo: lo que sale lleva «el usuario» en vez de tu nombre y la respuesta lo recupera.
    `nombres` es una función (se lee en cada envío, por si cambia la memoria)."""

    def __init__(self, interior, nombres):
        self.interior, self._nombres = interior, nombres
        self.nombre, self.local = interior.nombre, interior.local

    def __getattr__(self, atributo):                 # audita, ultimo_uso, etc.
        return getattr(self.interior, atributo)

    def disponible(self) -> bool:
        return self.interior.disponible()

    def completar(self, mensajes, **opciones) -> str:
        nombres = self._nombres()
        limpios = [{**m, "content": sin_nombre(m.get("content", ""), nombres)} for m in mensajes]
        return con_nombre(self.interior.completar(limpios, **opciones), nombres)


def config_segura(config=None) -> dict:
    """La config con el tope mensual recortado a TOPE_MES (None, negativo o no numérico = TOPE_MES)."""
    config = dict(config or {})
    presupuesto = dict(config.get("presupuesto") or {})
    try:
        mes = float(presupuesto.get("mes"))
        if not (0 <= mes <= TOPE_MES):          # NaN también cae aquí
            mes = TOPE_MES
    except (TypeError, ValueError):
        mes = TOPE_MES
    presupuesto["mes"] = mes
    config["presupuesto"] = presupuesto
    return config


class Completador:
    """Envuelve la Capa: recorta el tope, sincroniza el modo confidencial y deja lo sensible en local."""

    def __init__(self, settings, engine, proveedores, config=None, registro=None, reloj=None):
        self.settings, self.engine = settings, engine
        self.proveedores = list(proveedores)
        self.config = config_segura(config)
        self.capa = Capa(self.proveedores, self.config, engine, registro, reloj)
        self.registro, self.reloj = self.capa.registro, self.capa.reloj
        self._topar_libro()

    def _topar_libro(self):
        """Un libro con límites propios (settings «gastos») manda sobre la config: el tope mensual se aplica también a él."""
        limites = self.capa.libro.limites
        try:
            mes = float(limites.get("usd_mes", TOPE_MES))
            if not (0 <= mes <= TOPE_MES):
                mes = TOPE_MES
        except (TypeError, ValueError):
            mes = TOPE_MES
        limites["usd_mes"] = mes
        self.capa.libro.limites = limites

    def _sincronizar_modo(self):
        # Mientras dura la llamada: si settings dice local, el motor pasa a local (nunca se afloja).
        if comun.modo(self.settings) == "local":
            self.engine.mode = "local"

    def _capa_para(self, etiquetas):
        if SOLO_LOCAL & {str(e).lower() for e in etiquetas}:
            locales = [p for p in self.proveedores if p.local]
            return Capa(locales, self.config, self.engine, self.registro, self.reloj)
        return self.capa

    def completar(self, mensajes, dominio="general", etiquetas=(), ask=None, calidad_alta=False, **opciones):
        """Respuesta de la Capa, o ErrorProveedores si nadie pudo (sin contenido en el mensaje)."""
        from core import flag_2x
        if not flag_2x.activo(self.settings):
            raise ErrorProveedores([{"proveedor": "-", "resultado": "descartado", "motivo": comun.FLAG_APAGADO}])
        previo = getattr(self.engine, "mode", "normal")
        self._sincronizar_modo()
        try:
            return self._capa_para(etiquetas).completar(mensajes, dominio=dominio, calidad_alta=calidad_alta,
                                                        etiquetas=tuple(etiquetas), ask=ask, **opciones)
        finally:
            self.engine.mode = previo           # el modo del resto de Asia no cambia por una llamada

    def gastado_mes(self) -> float:
        return float(self.registro.gastado(self.reloj())["mes"])


def crear(settings, engine, proveedores, config=None, registro=None, reloj=None):
    """None si asia_2_x está apagado; si no, el Completador."""
    from core import flag_2x
    if not flag_2x.activo(settings):
        return None
    return Completador(settings, engine, proveedores, config, registro, reloj)


def como_chat(completador, dominio="general", etiquetas=(), ask=None):
    """chat(prompt) -> str, el formato que esperan aprendizaje y M. Si nadie responde, devuelve ''
    (el que llama ya trata la respuesta vacía como «sin resultado»)."""
    etiquetas = tuple(etiquetas)

    def chat(prompt, **opciones):
        try:
            return completador.completar([{"role": "user", "content": str(prompt)}], dominio=dominio,
                                         etiquetas=etiquetas, ask=ask, **opciones).texto
        except ErrorProveedores:
            return ""

    return chat


def enganchar(brain, completador, ask=None, para_m=False):
    """Pone la capa en el brain para aprendizaje (afirmaciones de páginas públicas). M solo con para_m=True, que hoy
    nadie pasa: el código no sale de esta máquina (core/maraton/modelo.py). No toca el chat por defecto ni el modelo
    por defecto. Sin completador, no hace nada."""
    if completador is None:
        return False
    brain.extraction_chat_factory = lambda: como_chat(completador, "general", ETIQUETAS_APRENDIZAJE, ask)
    if para_m:
        brain.m_chat_factory = lambda: como_chat(completador, "codigo", ETIQUETAS_M, ask)
    brain.completador_2x = completador
    return True

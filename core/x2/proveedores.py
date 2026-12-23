"""2.x (g): la capa de proveedores conectada a aprendizaje, M y Brain, detrás de asia_2_x.

- Con el flag apagado no se crea nada (devuelve None) y todo sigue por el modelo local de siempre.
- Tope duro de 5 USD al mes: la config puede bajarlo, nunca subirlo ni quitarlo.
- Modo confidencial «local» (en settings o en el motor): solo proveedores locales; nada sale.
- Lo emocional y lo marcado como secreto nunca llega a un externo, aunque el motor dijera que sí.
- Sin red real aquí: los proveedores los pone quien llama (en pruebas, falsos). Los errores no llevan contenido.
"""
import re
import unicodedata

from providers.capa import Capa, ErrorProveedores, Proveedor

from core.x2 import comun

TOPE_MES = 5.0
SOLO_LOCAL = frozenset({"emocional", "secreto", "secretos"})
ETIQUETAS_APRENDIZAJE = frozenset({"publica"})
ETIQUETAS_M = frozenset({"archivo"})


GENERICO = "el usuario"


def nombres_del_usuario(brain) -> list:
    """Tu nombre para taparlo ante un externo: el de la memoria primero y luego los de settings["proveedores_2x"]["nombres"].
    Se descartan los muy cortos y los que ya son el texto genérico («usuario»)."""
    nombres = []

    try:
        propio = brain.memory.load().get("nombre")
    except (AttributeError, OSError, ValueError, TypeError):
        propio = None

    config = brain.settings.get("proveedores_2x") if hasattr(brain.settings, "get") else None
    extra = config.get("nombres") if isinstance(config, dict) else None

    for n in [propio, *(extra if isinstance(extra, list) else [])]:
        if isinstance(n, str) and len(n.strip()) >= 2 and _plano_texto(n) not in {"usuario", "el usuario"} \
                and n.strip().lower() not in {x.lower() for x in nombres}:
            nombres.append(n.strip())

    return nombres


def _plano(texto):
    """(texto, mapa): en minúsculas, sin acentos ni caracteres invisibles y en forma NFKC; mapa[i] es la posición del
    original de la letra i. Con un solo argumento devuelve solo el texto."""
    salida, mapa = [], []

    for i, c in enumerate(str(texto)):
        for d in unicodedata.normalize("NFKC", c):
            if unicodedata.category(d) == "Cf":
                continue

            for e in unicodedata.normalize("NFD", d.casefold()):
                if not unicodedata.combining(e):
                    salida.append(e)
                    mapa.append(i)

    return "".join(salida), mapa


def _plano_texto(texto) -> str:
    return _plano(texto)[0]


def _partes(nombre) -> list:
    """El nombre entero y cada una de sus palabras de 3 letras o más (con solo «Santy», un «Santy dijo» también cuenta)."""
    llano = _plano_texto(nombre).split()
    return [" ".join(llano), *[p for p in llano if len(p) >= 3 and len(llano) > 1]]


def sin_nombre(texto, nombres) -> str:
    """Cambia tu nombre por «el usuario», sin que importen mayúsculas, acentos, ancho completo, caracteres invisibles,
    espacios o saltos de línea de más; también cada palabra suelta del nombre. Una letra pegada delante o detrás
    lo hace parte de otra palabra y no se toca, pero «_», cifras y puntos sí cuentan como borde (notas_santy.txt)."""
    texto = str(texto)
    llano, mapa = _plano(texto)
    rangos = []

    for n in sorted(nombres, key=len, reverse=True):
        for parte in sorted(set(_partes(n)), key=len, reverse=True):
            if not parte:
                continue

            patron = r"\s+".join(re.escape(p) for p in parte.split())

            for m in re.finditer(rf"(?<![^\W\d_]){patron}(?![^\W\d_])", llano):
                rangos.append((mapa[m.start()], mapa[m.end() - 1] + 1))

    fusion = []

    for ini, fin in sorted(rangos):
        if fusion and ini <= fusion[-1][1]:
            fusion[-1] = (fusion[-1][0], max(fusion[-1][1], fin))
        else:
            fusion.append((ini, fin))

    for ini, fin in reversed(fusion):
        texto = texto[:ini] + GENERICO + texto[fin:]

    return texto


def con_nombre(texto, nombres) -> str:
    """Lo contrario, al mostrar: «el usuario» vuelve a ser tu nombre (el primero, el de la memoria)."""
    if not nombres:
        return str(texto)

    return re.sub(r"(?<!\w)el usuario(?!\w)", lambda _: nombres[0], str(texto), flags=re.IGNORECASE)


def _sin_nombre_en(valor, nombres, nivel: int = 0):
    """sin_nombre en cada texto de un valor (cadena, lista o diccionario); lo demás queda igual."""
    if isinstance(valor, str):
        return sin_nombre(valor, nombres)

    if isinstance(valor, (list, tuple)) and nivel < 20:
        return [_sin_nombre_en(v, nombres, nivel + 1) for v in valor]

    if isinstance(valor, dict) and nivel < 20:
        return {k: v if k in ("images", "id", "type") else _sin_nombre_en(v, nombres, nivel + 1) for k, v in valor.items()}

    return valor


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

    def enviado(self, mensajes) -> list:
        """Lo que sale de verdad: tu nombre tapado (también en `name`, `tool_calls` y partes) y, después, lo que el
        proveedor de dentro tape por su cuenta (secretos). La Capa calcula de esto el hash de la bitácora."""
        nombres = self._nombres()
        limpios = [{k: v if k == "role" else _sin_nombre_en("" if k == "content" and v is None else v, nombres)
                    for k, v in m.items()} for m in mensajes]
        interior = getattr(type(self.interior), "enviado", None)
        return interior(self.interior, limpios) if callable(interior) else limpios

    def completar(self, mensajes, **opciones) -> str:
        return con_nombre(self.interior.completar(self.enviado(mensajes), **opciones), self._nombres())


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

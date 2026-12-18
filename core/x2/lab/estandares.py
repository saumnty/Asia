"""Reglas por estándar (OWASP MASVS / ASVS / Top 10 y CWE) para `/laboratorio fuente`. Defensivo y solo lectura: nada se ejecuta,
nada se importa, no hay red. El catálogo vive en `catalogo.py`; aquí está el motor y las reglas que necesitan algo más que una regex.

Cada hallazgo trae: qué falla (dato), qué podría hacer un atacante (solo la idea), cómo arreglarlo, el ID del estándar y un enlace.
"""
import re

from core.x2.lab import catalogo, fuente
from core.x2.lab.catalogo import CATEGORIAS, CONFIG, Regla
from core.x2.lab.comun import ALTA, BAJA, MEDIA

MAX_LINEA_REGLA = 600

_POR_LENGUAJE = {}
for _regla in catalogo.REGLAS:
    for _lang in _regla.langs:
        _POR_LENGUAJE.setdefault(_lang, []).append(_regla)


def registrar(reglas):
    """Añade reglas al índice (el catálogo se amplía por tramos)."""
    for regla in reglas:
        for lang in regla.langs:
            if regla not in _POR_LENGUAJE.setdefault(lang, []):
                _POR_LENGUAJE[lang].append(regla)


def _nombre_base(relativa: str) -> str:
    return relativa.rsplit("/", 1)[-1].lower()


def _comentario(arch, linea: str) -> bool:
    s = linea.lstrip()
    if arch.lenguaje == CONFIG:
        return s.startswith(("#", "<!--", "//", "!"))
    return fuente._es_comentario(linea)


def hallazgo_de(regla: Regla, arch, i: int, nivel: str, falla: str = "", fragmento: str = None) -> fuente.Hallazgo:
    linea = arch.lineas[i]
    return fuente.Hallazgo(
        regla.id, nivel, arch.relativa, i + 1, regla.titulo,
        [f"En {arch.relativa}:{i + 1}: {falla or regla.falla or regla.titulo}"],
        ["Es una lectura de texto, no sigo el flujo de los datos: puede ser un falso positivo si el valor no viene de fuera.",
         "Si lo arreglas en otro lado (validación previa, ORM, filtro del framework), puedes ignorarlo."] if regla.dudoso else [],
        fuente._recorte(linea if fragmento is None else fragmento), dudoso=regla.dudoso,
        categoria=regla.categoria, estandar=list(regla.estandar), ataque=regla.ataque, solucion=regla.solucion,
        enlace=catalogo.enlace(regla.estandar))


def _aplica(regla: Regla, arch, i: int, texto_archivo: list, funcion: list) -> bool:
    linea = arch.lineas[i]
    if regla.nombre is not None and not regla.nombre.search(_nombre_base(arch.relativa)):
        return False
    if not regla.patron.search(linea):
        return False
    if regla.sin is not None and regla.sin.search(linea):
        return False
    if regla.y is not None and not regla.y.search(arch.ventana(i, 0, 3)):
        return False
    if regla.archivo_tiene is not None:
        if texto_archivo[0] is None:
            texto_archivo[0] = "\n".join(arch.lineas)
        if not regla.archivo_tiene.search(texto_archivo[0]):
            return False
    if regla.ambito is not None or regla.sin_ambito is not None:
        if funcion[0] is None or funcion[1] != i:
            funcion[0], funcion[1] = fuente.alcance_funcion(arch, i), i
        if regla.ambito is not None and not regla.ambito.search(funcion[0]):
            return False
        if regla.sin_ambito is not None and regla.sin_ambito.search(funcion[0]):
            return False
    return True


# ------------------------------------------------------------------ registros con datos sensibles

RE_LOG = re.compile(r"(?:\blogging\.\w{1,12}|\blogger\.\w{1,12}|\blog(?:ger)?\.\w{1,12}|\bprint(?:ln|f)?|\bpprint|\bLog\.[dviwe]|\bTimber\.\w{1,8}|"
                    r"\bSystem\.(?:out|err)\.print\w{0,7}|\bdebugPrint|\bconsole\.\w{1,8}|\blog\w{0,10}|\bNSLog|\bLogger\.\w{1,8})\s*\(")
RE_LITERAL = re.compile(r"\"(?:[^\"\\\n]|\\.){0,300}\"|'(?:[^'\\\n]|\\.){0,300}'|`(?:[^`\\\n]|\\.){0,300}`")
RE_INTERPOLADO = re.compile(r"\$\{([^}\n]{0,100})\}|\$([A-Za-z_]\w{0,40})|(?<!\$)\{([^{}\n]{0,100})\}")
RE_SENSIBLE = re.compile(r"(?i)[A-Za-z_]\w{0,40}")
RAICES_SENSIBLES = re.compile(r"(?i)password|passwd|\bpwd|passphrase|secret|token|apikey|api_key|authorization|bearer|cookie|credential|"
                              r"creditcard|credit_card|cardnumber|card_number|\bcvv|\bssn\b|private_?key|seed_?phrase|mnemonic|masterkey|master_key|\botp\b|pin_?code")
SUFIJOS_NO = re.compile(r"(?i)(?:len|length|count|size|type|hint|label|field|controller|error|valid|validator|expire\w*|expiry|exists|enabled|visible|"
                        r"strength|policy|rules|file|path|name|url|endpoint|key_name|keyname)$")
RE_MIDE = re.compile(r"(?i)\b(?:len|length|size|bool|isEmpty|isNotEmpty|isBlank|hasattr)\s*\(\s*$")
RE_MIDE_DESPUES = re.compile(r"(?i)\s*(?:\??\.(?:length|size|isEmpty|isNotEmpty|isBlank|count|hashCode)\b|(?:is|==|!=)\s*(?:not\s+)?(?:None|null)\b)")


def _sin_literales(linea: str) -> str:
    """El código de la llamada sin el texto fijo de los literales; de ellos solo se conserva lo interpolado ($x, ${x}, {x})."""
    def cambia(m):
        partes = [g for x in RE_INTERPOLADO.finditer(m.group(0)) for g in x.groups() if g]
        return " " + " ".join(partes) + " "
    return RE_LITERAL.sub(cambia, linea)


def regla_registros(arch, ctx):
    salida = []
    if arch.lenguaje == CONFIG:
        return salida
    for i, linea in enumerate(arch.lineas):
        if len(linea) > MAX_LINEA_REGLA or _comentario(arch, linea) or not RAICES_SENSIBLES.search(linea):
            continue
        m = RE_LOG.search(linea)
        if not m:
            continue
        resto = _sin_literales(linea[m.end():])
        for ident in RE_SENSIBLE.finditer(resto):
            palabra = ident.group(0)
            if not RAICES_SENSIBLES.search(palabra) or SUFIJOS_NO.search(palabra):
                continue
            if RE_MIDE.search(resto[:ident.start()][-14:]) or RE_MIDE_DESPUES.match(resto[ident.end():ident.end() + 24]):
                continue
            salida.append(fuente.Hallazgo(
                "registro-sensible", MEDIA, arch.relativa, i + 1, "Un dato sensible se escribe en los registros",
                [f"En {arch.relativa}:{i + 1} la llamada de registro incluye la variable «{fuente._recorte(palabra, 40)}», cuyo nombre sugiere un secreto o dato personal."],
                ["Es la lectura de un nombre, no del valor: si la variable no contiene un secreto real, es un falso positivo."],
                fuente._recorte(linea), dudoso=True, categoria="registros-sensibles",
                estandar=["A09:2021", "CWE-532", "ASVS-V7.1.1", "MASVS-STORAGE-2"],
                ataque="Quien pueda leer los registros (otra app con permisos, un soporte técnico, un servicio de logs en la nube, o alguien con el teléfono) obtendría el secreto sin romper nada.",
                solucion="No registres valores secretos ni datos personales; registra solo un identificador o enmascara (primeros/últimos caracteres) y quita los registros de depuración en producción.",
                enlace=catalogo.enlace(("MASVS-STORAGE-2",))))
            break
    return salida


# ------------------------------------------------------------------ motor

def revisar(arch, ctx) -> list:
    """Hallazgos de las reglas del catálogo para un archivo, más las que necesitan lógica propia."""
    salida = []
    ctx_vistos = ctx.vistos
    for categoria, (_, langs, _) in CATEGORIAS.items():
        if arch.lenguaje in langs:
            ctx_vistos[categoria] = ctx_vistos.get(categoria, 0) + 1
    reglas = _POR_LENGUAJE.get(arch.lenguaje, [])
    texto_archivo = [None]
    funcion = [None, -1]
    for i, linea in enumerate(arch.lineas):
        if len(linea) > MAX_LINEA_REGLA or _comentario(arch, linea) or not linea.strip():
            continue
        for regla in reglas:
            try:
                if not _aplica(regla, arch, i, texto_archivo, funcion):
                    continue
            except (re.error, IndexError, RecursionError):
                continue
            nivel = regla.nivel
            if regla.sube is not None and nivel != ALTA and regla.sube.search(arch.ventana(i, 3, 3)):
                nivel = ALTA
            salida.append(hallazgo_de(regla, arch, i, nivel))
    salida += regla_registros(arch, ctx)
    for extra in EXTRAS:
        salida += extra(arch, ctx)
    return salida


EXTRAS = []          # reglas con lógica propia: (arch, ctx) -> [Hallazgo]


def anotar(hallazgos: list):
    """Pone categoría, estándar, ataque, solución y enlace a los hallazgos de las reglas de antes (kdf, random, nonce…)."""
    for h in hallazgos:
        if h.estandar:
            continue
        ficha = catalogo.EXISTENTES.get(h.regla)
        if not ficha:
            continue
        h.categoria, h.estandar, h.ataque, h.solucion = ficha[0], list(ficha[1]), ficha[2], ficha[3]
        h.enlace = catalogo.enlace(ficha[1])

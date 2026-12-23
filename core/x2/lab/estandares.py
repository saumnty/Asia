"""Reglas por estándar (OWASP MASVS / ASVS / Top 10 y CWE) para `/laboratorio fuente`. Defensivo y solo lectura: nada se ejecuta,
nada se importa, no hay red. El catálogo vive en `catalogo.py`; aquí está el motor y las reglas que necesitan algo más que una regex.

Cada hallazgo trae: qué falla (dato), qué podría hacer un atacante (solo la idea), cómo arreglarlo, el ID del estándar y un enlace.
"""
import bisect
import re

from core.x2.lab import catalogo, dependencias, fuente
from core.x2.lab.catalogo import CATEGORIAS, CONFIG, Regla
from core.x2.lab.comun import ALTA, BAJA, MEDIA

MAX_LINEA_REGLA = 600

_POR_LENGUAJE = {}
for _regla in catalogo.REGLAS:
    for _lang in _regla.langs:
        _POR_LENGUAJE.setdefault(_lang, []).append(_regla)


_PATRON_M = {}


def _patron_multilinea(regla):
    """El mismo patrón en modo multilínea: si ni siquiera aparece en el texto entero, no hace falta probarlo línea por línea (prefiltro barato)."""
    if regla.id not in _PATRON_M:
        _PATRON_M[regla.id] = re.compile(regla.patron.pattern, regla.patron.flags | re.M)
    return _PATRON_M[regla.id]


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


CON_SECRETO = {"auth-secreto-fijo", "config-secreto-fijo", "auth-clave-en-codigo"}      # la línea puede traer el secreto: se enmascara y no sale a un delegado


def enmascarar(linea: str) -> str:
    """La línea sin sus textos fijos ni el valor de una asignación (clave=valor, clave: valor): el informe no repite un secreto."""
    linea = re.sub(r"\"(?:[^\"\\\n]|\\.){0,300}\"|'(?:[^'\\\n]|\\.){0,300}'", '"***"', linea)
    return re.sub(r"(==?=?|!=|:)\s*\S.*$", r"\1 ***", linea, count=1)


def hallazgo_de(regla: Regla, arch, i: int, nivel: str, falla: str = "", fragmento: str = None) -> fuente.Hallazgo:
    linea = arch.lineas[i]
    secreto = regla.id in CON_SECRETO
    if secreto:
        linea = enmascarar(linea)
    h = _hallazgo_de(regla, arch, i, nivel, falla, fragmento, linea)
    if secreto:
        h.delegable = False
    return h


def _hallazgo_de(regla, arch, i, nivel, falla, fragmento, linea) -> fuente.Hallazgo:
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
        clave = ("tiene", regla.id)
        if clave not in texto_archivo[1]:
            texto_archivo[1][clave] = bool(regla.archivo_tiene.search(texto_archivo[0]))
        if not texto_archivo[1][clave]:
            return False
    if regla.archivo_sin is not None:
        clave = ("sin", regla.id)
        if clave not in texto_archivo[1]:
            texto_archivo[1][clave] = bool(regla.archivo_sin.search(texto_archivo[0]))
        if texto_archivo[1][clave]:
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

RE_LOG = re.compile(r"(?:\blogging\.\w{1,12}|\blogger\.\w{1,12}|\blog\.\w{1,12}|\bprint(?:ln|f)?|\bpprint|\bLog\.[dviwe]|\bTimber\.\w{1,8}|"
                    r"\bSystem\.(?:out|err)\.print\w{0,7}|\bdebugPrint|\bconsole\.\w{1,8}|\blog\s*|\blog(?:d|e|i|w|v|Info|Debug|Warn|Error)\s*|\bNSLog|\bLogger\.\w{1,8})\s*\(")
RE_DEFINICION = re.compile(r"\s*(?:@\w+\s+)*(?:async\s+)?(?:def|fun|function|void|Future|override|public|private|protected|static)\b")
RE_COMENTARIO_FINAL = re.compile(r"\s#\s.*$|\s//\s.*$")
RE_ES_REGEX = re.compile(r"\bre\.(?:compile|search|match|sub)\(|\b_r\(|Pattern\.compile\(|\bRegex\(|new RegExp\(")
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
        if len(linea) > MAX_LINEA_REGLA or _comentario(arch, linea) or not RAICES_SENSIBLES.search(linea) or RE_DEFINICION.match(linea):
            continue
        linea_codigo = RE_COMENTARIO_FINAL.sub("", linea)
        if not RAICES_SENSIBLES.search(linea_codigo):
            continue
        m = RE_LOG.search(linea_codigo)
        if not m:
            continue
        resto = _sin_literales(linea_codigo[m.end():])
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


# ------------------------------------------------------------------ manifiestos de Android e Info.plist (XML en varias líneas)

EXTRAS = []          # reglas con lógica propia: (arch, ctx) -> [Hallazgo]
MAX_XML = 300_000


def _crear(id_, categoria, nivel, titulo, falla, estandar, ataque, solucion, arch, i, fragmento="", dudoso=False, inferencias=None):
    return fuente.Hallazgo(id_, nivel, arch.relativa, i + 1, titulo, [f"En {arch.relativa}:{i + 1}: {falla}"], inferencias or [],
                           fragmento or fuente._recorte(arch.lineas[i] if i < len(arch.lineas) else ""), dudoso=dudoso, categoria=categoria,
                           estandar=list(estandar), ataque=ataque, solucion=solucion, enlace=catalogo.enlace(estandar))


RE_APP = re.compile(r"<application\b([^>]{0,3000})>", re.S)
RE_COMPONENTE = re.compile(r"<(activity|activity-alias|service|receiver|provider)\b([^>]{0,1500})>", re.S)


def _sin_comentarios_xml(texto: str) -> str:
    """Los comentarios <!-- … --> pasan a espacios (respetando los saltos de línea), en una sola pasada; uno sin cerrar tapa el resto del archivo."""
    partes, pos = [], 0
    while True:
        ini = texto.find("<!--", pos)
        if ini == -1:
            partes.append(texto[pos:])
            break
        partes.append(texto[pos:ini])
        fin = texto.find("-->", ini + 4)
        fin = len(texto) if fin == -1 else fin + 3
        partes.append(re.sub(r"[^\n]", " ", texto[ini:fin]))
        pos = fin
    return "".join(partes)


def regla_manifiesto(arch, ctx):
    if arch.lenguaje != CONFIG:
        return []
    nombre = _nombre_base(arch.relativa)
    if nombre not in ("androidmanifest.xml", "network_security_config.xml", "info.plist"):
        return []
    texto = "\n".join(arch.lineas)[:MAX_XML]
    texto_sin_comentarios = _sin_comentarios_xml(texto)
    saltos = [m.start() for m in re.finditer("\n", texto_sin_comentarios)]
    salida = []

    def linea_de(pos):
        return bisect.bisect_left(saltos, pos)

    if nombre == "androidmanifest.xml":
        app = RE_APP.search(texto_sin_comentarios)
        if app:
            etiqueta = app.group(1)
            base = linea_de(app.start())
            if re.search(r"android:debuggable\s*=\s*\"true\"", etiqueta):
                salida.append(_crear("manifiesto-debuggable", "plataforma-movil", ALTA, "La app se puede depurar (debuggable)",
                                     "android:debuggable=\"true\" en <application>.", ("MASVS-RESILIENCE-4", "A05:2021", "CWE-489"),
                                     "Con un cable o un equipo conectado, podría conectar un depurador a la app y leer o cambiar su memoria y sus datos.",
                                     "Quita android:debuggable (lo pone el sistema de compilación solo en depuración).", arch, base))
            permisivo = re.search(r"android:allowBackup\s*=\s*\"true\"", etiqueta)
            if permisivo or "android:allowBackup" not in etiqueta:
                salida.append(_crear("manifiesto-backup", "almacenamiento", MEDIA if permisivo else BAJA,
                                     "La app permite copias de seguridad de sus datos" if permisivo else "La app no declara allowBackup",
                                     "allowBackup=\"true\" en <application>." if permisivo else "<application> no declara android:allowBackup (por omisión es verdadero en versiones antiguas).",
                                     ("MASVS-STORAGE-2", "A05:2021", "CWE-530"),
                                     "Quien tenga el teléfono (o una copia de seguridad en la nube o en un equipo) podría extraer los datos privados de la app sin root.",
                                     "Pon android:allowBackup=\"false\" o define reglas de copia (dataExtractionRules) que excluyan lo sensible.", arch, base, dudoso=not permisivo))
            if re.search(r"android:usesCleartextTraffic\s*=\s*\"true\"", etiqueta):
                salida.append(_crear("manifiesto-http", "transporte", MEDIA, "La app permite tráfico http sin cifrar",
                                     "android:usesCleartextTraffic=\"true\".", ("MASVS-NETWORK-1", "A02:2021", "CWE-319"),
                                     "Alguien en la misma red podría leer o cambiar lo que viaja por http.",
                                     "Quita la opción (o ponla en false) y usa https en todo.", arch, base))
        for m in RE_COMPONENTE.finditer(texto_sin_comentarios):
            etiqueta = m.group(2)
            if not re.search(r"android:exported\s*=\s*\"true\"", etiqueta) or "android:permission" in etiqueta:
                continue
            fin = texto_sin_comentarios.find("</" + m.group(1), m.end(), m.end() + 3000)
            cuerpo = texto_sin_comentarios[m.end():fin if fin != -1 else m.end() + 1500]
            if "android.intent.action.MAIN" in cuerpo:
                continue                                     # la pantalla de entrada tiene que estar exportada
            salida.append(_crear(
                "manifiesto-exportado", "plataforma-movil", ALTA if m.group(1) == "provider" else MEDIA,
                f"Componente Android exportado sin permiso ({m.group(1)})", f"<{m.group(1)}> con android:exported=\"true\" y sin android:permission.",
                ("MASVS-PLATFORM-1", "A01:2021", "CWE-926"),
                "Otra app instalada en el mismo teléfono podría llamarlo o leer sus datos sin que el usuario lo sepa.",
                "Pon exported=\"false\" si solo lo usa tu app; si debe ser público, exige un permiso propio y valida todo lo que reciba.",
                arch, linea_de(m.start()), dudoso=True,
                inferencias=["Puede ser intencionado (un enlace profundo, un servicio público); revísalo."]))
    elif nombre == "network_security_config.xml":
        for rx, id_, titulo, falla, ataque, fix in (
                (r"cleartextTrafficPermitted\s*=\s*\"true\"", "manifiesto-http-config", "La configuración de red permite http sin cifrar",
                 "cleartextTrafficPermitted=\"true\".", "Alguien en la misma red podría leer o cambiar lo que viaja por http.", "Ponlo en false salvo para dominios concretos."),
                (r"<certificates\s+src\s*=\s*\"user\"", "manifiesto-ca-usuario", "La app confía en certificados instalados por el usuario",
                 "<certificates src=\"user\"> en la configuración de red.", "Un certificado instalado en el teléfono (por un proxy de inspección o por malware) permitiría leer el tráfico cifrado de la app.",
                 "Confía solo en las CA del sistema (y fija tu certificado) en producción.")):
            for m in re.finditer(rx, texto_sin_comentarios):
                salida.append(_crear(id_, "transporte", MEDIA, titulo, falla, ("MASVS-NETWORK-1", "A02:2021", "CWE-295" if "user" in rx else "CWE-319"),
                                     ataque, fix, arch, linea_de(m.start()), dudoso=True))
    else:
        for m in re.finditer(r"<key>NSAllowsArbitraryLoads</key>\s*<true\s*/>", texto_sin_comentarios):
            salida.append(_crear("plist-ats", "transporte", MEDIA, "iOS permite conexiones sin cifrar (ATS apagado)",
                                 "NSAllowsArbitraryLoads es verdadero.", ("MASVS-NETWORK-1", "A02:2021", "CWE-319"),
                                 "Alguien en la misma red podría leer o cambiar lo que viaja por http.",
                                 "Quita la excepción global y permite http solo para dominios concretos que lo necesiten.", arch, linea_de(m.start()), dudoso=True))
    return salida


# ------------------------------------------------------------------ control de acceso: ruta que usa un id sin mirar de quién es

RE_RUTA_PY = re.compile(r"^\s*@\w+(?:\.\w+)*\.(?:route|get|post|put|delete|patch|api_route)\s*\(")
RE_RUTA_JS = re.compile(r"\b(?:app|router|\w{1,20}Router)\.(?:get|post|put|delete|patch)\s*\(\s*[\"'`][^\"'`\n]{0,120}:\w{0,20}[iI]d\w{0,20}")
RE_RUTA_JVM = re.compile(r"^\s*@(?:Get|Post|Put|Delete|Patch|Request)Mapping\b")
RE_PEDIR_PY = re.compile(r"get_or_404|first_or_404|get_object_or_404|\.get\(\s*\w{0,20}(?:_id|id|pk)\b|filter_by\(\s*\w{0,12}id\w{0,12}\s*=|"
                         r"\.filter\(\s*(?:\w+\.)?(?:id|pk)\s*==|objects\.(?:get|filter)\(\s*(?:pk|id)\s*=|\.query\.get\(|find_one\(\s*\{\s*[\"']_id")
RE_PEDIR_JS = re.compile(r"\.(?:findById|findByPk|findOne|findUnique|findFirst|findByIdAndUpdate|findByIdAndDelete|findByIdAndRemove|deleteOne|updateOne)\s*\(|\bSELECT\b")
RE_PEDIR_JVM = re.compile(r"\.(?:findById|getById|getOne|getReferenceById|findByIdOrNull|selectById|selectByPrimaryKey)\s*\(")
RE_ID_PARAM = re.compile(r"(?i)@PathVariable|@RequestParam|call\.parameters|\bpk\b|\w{0,20}(?:_id|Id|id)\b\s*[,)=:]")
RE_DUENO = re.compile(r"(?i)current_user|request\.user|\bg\.user|get_jwt_identity|session\[|session\.get|tenant|"
                      r"has_perm|permission|can_|\bcan\(|authoriz|abort\(\s*40[13]|PermissionDenied|Forbidden|HTTP_40[13]|is_admin|isAdmin|principal|authentication|"
                      r"SecurityContextHolder|getUserPrincipal|@PreAuthorize|@PostAuthorize|@Secured|@RolesAllowed|hasPermission|currentUser|req\.user|req\.session|res\.locals|"
                      r"req\.auth|ability|accessDenied")
RE_PRIVADO = re.compile(r"(?i)user|account|profile|order|invoice|payment|message|document|file|card|wallet|note|ticket|booking|address|setting|private|secret|device|patient|record|"
                        r"cuenta|perfil|pedido|factura|pago|mensaje|documento|nota|reserva|direcci")


def _bloque(arch, i, tope=60):
    """De la línea i a su cierre por sangría (para callbacks de Express y métodos de Spring)."""
    base = fuente._sangria(arch.lineas[i])
    fin = min(len(arch.lineas) - 1, i + tope)
    for k in range(i + 1, min(len(arch.lineas), i + tope + 1)):
        l = arch.lineas[k]
        if l.strip() and fuente._sangria(l) <= base and not l.lstrip().startswith((".", "@")):
            fin = k
            break
    return "\n".join(arch.lineas[i:fin + 1])


def regla_idor(arch, ctx):
    if arch.lenguaje not in ("python", "javascript", "java", "kotlin"):
        return []
    salida = []
    for i, linea in enumerate(arch.lineas):
        if len(salida) >= 500:
            break                                          # tope por archivo: un archivo hostil no puede costar de más
        if len(linea) > MAX_LINEA_REGLA or _comentario(arch, linea):
            continue
        cuerpo = firma = None
        if arch.lenguaje == "python" and RE_RUTA_PY.match(linea):
            j = i + 1
            while j < min(len(arch.lineas), i + 6) and not re.match(r"\s*(?:async\s+)?def\s", arch.lineas[j]):
                j += 1
            if j >= len(arch.lineas) or not re.match(r"\s*(?:async\s+)?def\s", arch.lineas[j]):
                continue
            firma, cuerpo, pedir = arch.lineas[j], "\n".join(arch.lineas[i:j]) + "\n" + fuente.alcance_funcion(arch, j), RE_PEDIR_PY
        elif arch.lenguaje == "javascript" and RE_RUTA_JS.search(linea):
            firma, cuerpo, pedir = linea, _bloque(arch, i), RE_PEDIR_JS
        elif arch.lenguaje in ("java", "kotlin") and RE_RUTA_JVM.match(linea):
            j = i + 1
            while j < min(len(arch.lineas), i + 6) and not re.search(r"\(", arch.lineas[j]):
                j += 1
            if j >= len(arch.lineas):
                continue
            firma, cuerpo, pedir = arch.lineas[j], linea + "\n" + _bloque(arch, j, 80), RE_PEDIR_JVM
        else:
            continue
        if arch.lenguaje == "javascript" and not re.search(r"req\.params", cuerpo):
            continue
        if not RE_ID_PARAM.search(firma + "\n" + (cuerpo if arch.lenguaje != "python" else "")) or not pedir.search(cuerpo) or RE_DUENO.search(cuerpo):
            continue
        nivel = MEDIA if RE_PRIVADO.search(linea + firma + cuerpo[:600]) else BAJA
        salida.append(_crear(
            "idor", "control-acceso", nivel, "La ruta busca un objeto por id sin comprobar de quién es",
            "Una ruta recibe un id y carga el objeto, y en su cuerpo no vi que mire al usuario autenticado, al dueño ni un permiso.",
            ("A01:2021", "CWE-639", "ASVS-V4.2.1"),
            "Cualquier usuario con cuenta podría cambiar el id y ver o modificar los datos de otros usuarios (referencia directa insegura a objetos).",
            "Comprueba en el servidor que el objeto pertenece al usuario autenticado (o que tiene permiso) antes de devolverlo o cambiarlo, y filtra la consulta por dueño.",
            arch, i, dudoso=True,
            inferencias=["La comprobación podría estar en un decorador, un filtro o un middleware que no veo; si el recurso es público, no hay problema."]))
    return salida


# ------------------------------------------------------------------ pila del proyecto y autenticación (para el modelo de amenazas y la regla de rutas sin login)

PILA = (
    ("movil", re.compile(r"package:flutter/|\bimport\s+android\.|\bimport\s+androidx\.|\bUIKit\b|AndroidManifest|<manifest\b|NSAllowsArbitraryLoads|react-native")),
    ("web", re.compile(r"\bfrom\s+flask\s+import|\bimport\s+flask\b|\bfrom\s+django|\bimport\s+django|\bfrom\s+fastapi|\bimport\s+fastapi|\bfrom\s+aiohttp\s+import\s+web|"
                       r"\bimport\s+bottle|\bimport\s+tornado|org\.springframework\.web|@RestController|@Controller\b|io\.ktor\.server|javax\.servlet|jakarta\.servlet|"
                       r"require\s*\(\s*['\"]express['\"]|from\s+['\"]express['\"]|require\s*\(\s*['\"](?:fastify|koa|@hapi/hapi)['\"]|from\s+['\"](?:fastify|koa|@nestjs/common)['\"]|\bshelf_router\b")),
    ("nube", re.compile(r"(?i)\b(?:boto3|botocore|aws-sdk|@aws-sdk|com\.amazonaws|software\.amazon\.awssdk|google\.cloud|firebase_\w+|cloud_firestore|com\.google\.firebase|"
                        r"firebase-admin|azure\.\w+|supabase|appwrite|s3client|gcloud)\b")),
    ("red", re.compile(r"package:http/|package:dio/|\bimport\s+okhttp3|\bretrofit2\b|HttpURLConnection|\bimport\s+requests\b|\bimport\s+urllib|\bimport\s+httpx|"
                       r"require\s*\(\s*['\"]axios['\"]|from\s+['\"]axios['\"]|\bfetch\s*\(|\bURLSession\b")),
    ("local", re.compile(r"shared_preferences|SharedPreferences|sqflite|\bHive\b|\bisar\b|\bandroidx\.room\b|\bSQLiteOpenHelper\b|\bimport\s+sqlite3\b|flutter_secure_storage|"
                         r"EncryptedSharedPreferences|\bdrift\b")),
)
PISTAS_PILA = {
    "movil": ("flutter", "android", "uikit", "manifest", "nsallows", "react-native"),
    "web": ("flask", "django", "fastapi", "aiohttp", "bottle", "tornado", "springframework", "restcontroller", "@controller", "ktor", "servlet",
            "express", "fastify", "koa", "hapi", "nestjs", "shelf_router"),
    "nube": ("boto3", "botocore", "aws", "google.cloud", "firebase", "cloud_firestore", "azure", "supabase", "appwrite", "s3client", "gcloud"),
    "red": ("package:http/", "package:dio/", "okhttp", "retrofit", "httpurlconnection", "requests", "urllib", "httpx", "axios", "fetch", "urlsession"),
    "local": ("shared_preferences", "sharedpreferences", "sqflite", "hive", "isar", "room", "sqliteopenhelper", "sqlite3", "flutter_secure_storage", "drift"),
}
PISTAS_AUTH = ("login", "flask_jwt", "jwt", "preauthorize", "secured", "securityfilterchain", "enablewebsecurity", "passport", "session", "authenticat", "bearer",
               "auth", "before_request", "oauth", "depends(", "permission_classes", "token", "firebase", "verify", "require", "ensure", "@login")
RE_AUTH = re.compile(r"(?i)login_required|flask_login|flask_jwt|jwt_required|@PreAuthorize|@Secured|SecurityFilterChain|EnableWebSecurity|spring-boot-starter-security|"
                     r"\bpassport\b|express-session|jsonwebtoken|express-jwt|\bauthenticate\s*\(|\bauthentication\b|isAuthenticated|before_request|HTTPBasicAuth|"
                     r"\boauth|Depends\(\s*get_current|permission_classes|IsAuthenticated|\binstall\s*\(\s*Authentication|\bauthenticate\s*\{|headers\S{0,40}Authorization|getHeader\(\s*[\"']Authorization|"
                     r"auth_required|@login|requireAuth|ensureAuth|verifyToken|checkAuth|django\.contrib\.auth|\bfirebase_auth\b|FirebaseAuth")
RE_RUTA_ESTADO = re.compile(r"^\s*@\w+(?:\.\w+)*\.(?:post|put|delete|patch)\s*\(|route\s*\([^)\n]{0,120}methods\s*=\s*\[[^\]\n]{0,60}(?:POST|PUT|DELETE|PATCH)|"
                            r"^\s*@(?:Post|Put|Delete|Patch)Mapping\b|\b(?:app|router|\w{1,20}Router)\.(?:post|put|delete|patch)\s*\(\s*['\"`]|"
                            r"^\s*(?:post|put|delete|patch)\s*\(\s*\"/")


def detectar_pila(arch, ctx):
    """Anota en `ctx` qué clase de proyecto es (móvil, web, nube…), si menciona autenticación y dónde hay rutas que cambian estado."""
    texto = "\n".join(l for l in arch.lineas if len(l) <= MAX_LINEA_REGLA and not _comentario(arch, l))
    bajo = texto.lower()
    for etiqueta, rx in PILA:
        if not any(p in bajo for p in PISTAS_PILA[etiqueta]):
            continue                                       # prefiltro barato: sin estas palabras la regex no puede coincidir
        m = rx.search(texto)
        if m and len(ctx.pila.setdefault(etiqueta, [])) < 3:
            ctx.pila[etiqueta].append(f"{arch.relativa}: {fuente._recorte(m.group(0), 50)}")
    if arch.lenguaje == CONFIG and "spring-boot-starter-security" in bajo:
        ctx.auth = True
    if arch.lenguaje != CONFIG and any(p in bajo for p in PISTAS_AUTH) and RE_AUTH.search(texto):
        ctx.auth = True
    if arch.lenguaje in ("python", "javascript", "java", "kotlin") and ctx.pila.get("web"):
        for i, l in enumerate(arch.lineas):
            if len(l) <= MAX_LINEA_REGLA and RE_RUTA_ESTADO.search(l) and not _comentario(arch, l) and len(ctx.rutas) < 50:
                ctx.rutas.append((arch.relativa, i + 1))


def cerrar(ctx, resultado) -> list:
    """Hallazgos que solo se ven mirando todo el proyecto."""
    salida = []
    sin_version = [d for d in ctx.deps if not d[5]]
    if sin_version:
        resultado.no_visto.append(f"{len(sin_version)} de {len(ctx.deps)} dependencias no traen una versión exacta, así que no las pude comparar con la tabla de fallos conocidos.")
    resultado.no_visto += ctx.deps_avisos
    if ctx.rutas and not ctx.auth:
        archivo, linea = ctx.rutas[0]
        h = fuente.Hallazgo(
            "sin-autenticacion", MEDIA, archivo, linea, "El servicio tiene rutas que cambian datos y no vi autenticación en ningún archivo",
            [f"Hay {len(ctx.rutas)} ruta(s) que aceptan POST/PUT/DELETE/PATCH (la primera en {archivo}:{linea}) y en todo el proyecto no vi login, token, sesión ni control de acceso."],
            ["La autenticación podría estar en un proxy, un API gateway o un framework que no veo; si el servicio es solo local, baja la gravedad."],
            "", dudoso=True, categoria="control-acceso", estandar=["A01:2021", "CWE-306", "ASVS-V4.1.1"],
            ataque="Cualquiera que alcance el servicio podría crear, cambiar o borrar datos sin identificarse.",
            solucion="Exige autenticación en cada ruta que cambia datos (sesión o token) y comprueba permisos en el servidor, no en la pantalla.",
            enlace=catalogo.enlace(("CWE-306",)))
        h.lugares = [f"{a}:{n}" for a, n in ctx.rutas[:10]]
        salida.append(h)
    return salida


# ------------------------------------------------------------------ motor

CONFIG_MANIFIESTO = ("androidmanifest.xml", "network_security_config.xml", "info.plist")
ARCHIVOS_DEPENDENCIAS = re.compile(r"requirements[\w.-]*\.txt|package\.json|pom\.xml|build\.gradle(?:\.kts)?|pubspec\.lock")
CATEGORIAS_APPLICATION = ("configuracion", "autenticacion-sesiones", "llaves-secretos")
CATEGORIAS_MANIFIESTO = ("plataforma-movil", "almacenamiento", "transporte", "configuracion")
BASE = ("dart", "kotlin", "java", "python")
# Lenguajes donde HAY reglas de cada categoría (las de este catálogo más las de cripto y llaves de antes).
_EXTRA_LANGS = {"cripto": BASE, "llaves-secretos": BASE, "almacenamiento": BASE, "control-acceso": ("python", "javascript", "java", "kotlin"),
                "registros-sensibles": BASE + ("javascript",)}


def langs_de(categoria: str) -> set:
    langs = {l for r in catalogo.REGLAS if r.categoria == categoria for l in r.langs}
    langs |= set(_EXTRA_LANGS.get(categoria, ()))
    if categoria == "registros-sensibles":
        langs |= set(catalogo.TODOS)
    return langs - {CONFIG}


def categorias_de(arch) -> list:
    """Categorías que ESTE archivo cuenta como revisadas. Un archivo de configuración solo cuenta si es de un tipo que alguna regla lee."""
    nombre = _nombre_base(arch.relativa)
    if arch.lenguaje == CONFIG:
        if nombre in CONFIG_MANIFIESTO:
            return list(CATEGORIAS_MANIFIESTO)
        if re.match(r"application|bootstrap", nombre):
            return list(CATEGORIAS_APPLICATION)
        if ARCHIVOS_DEPENDENCIAS.fullmatch(nombre):
            return ["dependencias"]
        return []
    return [c for c in CATEGORIAS if c != "dependencias" and arch.lenguaje in langs_de(c)]


def revisar(arch, ctx) -> list:
    """Hallazgos de las reglas del catálogo para un archivo, más las que necesitan lógica propia."""
    salida = []
    for categoria in categorias_de(arch):
        ctx.vistos[categoria] = ctx.vistos.get(categoria, 0) + 1
    texto_archivo = ["\n".join(arch.lineas), {}]            # texto entero y caché de «el archivo tiene / no tiene»
    reglas = [r for r in _POR_LENGUAJE.get(arch.lenguaje, []) if _patron_multilinea(r).search(texto_archivo[0])]
    funcion = [None, -1]
    for i, linea in enumerate(arch.lineas if reglas else ()):
        if len(linea) > MAX_LINEA_REGLA or _comentario(arch, linea) or not linea.strip() or RE_ES_REGEX.search(linea):
            continue                                       # una regex escrita en el código (p. ej. este catálogo) no es el fallo que describe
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
    if not fuente._en_pruebas(arch.relativa):
        detectar_pila(arch, ctx)
    if arch.lenguaje == CONFIG:
        for h in salida:
            h.delegable = False                            # un archivo de configuración puede traer credenciales (p. ej. user:clave@host): no sale
    return salida




# ------------------------------------------------------------------ dependencias con fallos conocidos (tabla pequeña, sin red)

def regla_dependencias(arch, ctx):
    if arch.lenguaje != CONFIG or fuente._en_pruebas(arch.relativa):
        return []
    lista, aviso = dependencias.paquetes(_nombre_base(arch.relativa), arch.lineas)
    if aviso:
        ctx.deps_avisos.append(f"{arch.relativa}: {aviso}")
    salida = []
    for eco, nombre, version, exacta, i, movil in lista:
        ctx.deps.append((eco, nombre, version, arch.relativa, i + 1, exacta))
        v = dependencias.vulnerable(eco, nombre, version) if version and exacta else None      # un rango (^, ~, >=) se resuelve a otra versión: no se compara
        if not v:
            continue
        cve, que, nivel = v
        estandar = ["A06:2021", "CWE-1395", "ASVS-V14.2.1"] + (["MASVS-CODE-3"] if movil else [])
        salida.append(_crear(
            "dependencia-vulnerable", "dependencias", nivel, f"{nombre} {version} tiene un fallo conocido ({cve})",
            f"{nombre} {version} (línea {i + 1} de {arch.relativa}): {que}.",
            estandar, "Con esta versión, un atacante podría aprovechar un fallo ya publicado (" + que + "); no necesita descubrir nada nuevo, solo saber qué versión usas.",
            f"Actualiza {nombre} a una versión corregida (mira el aviso {cve}), prueba y vuelve a revisar con pip-audit, npm audit u OWASP Dependency-Check, que cubren mucho más que esta tabla.",
            arch, i, fragmento=f"{nombre} {version}",
            inferencias=["La tabla es pequeña y escrita a mano: confirma el aviso en su fuente antes de actuar."]))
    return salida


EXTRAS += [regla_manifiesto, regla_idor, regla_dependencias]


def quitar_duplicados(hallazgos: list) -> list:
    """Una contraseña comparada con un texto fijo ya sale como «clave en el código»: no se cuenta además como «comparación con ==» en la misma línea."""
    claves = {(h.archivo, h.linea) for h in hallazgos if h.regla == "auth-clave-en-codigo"}
    return [h for h in hallazgos if not (h.regla == "comparacion" and (h.archivo, h.linea) in claves)]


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


# ------------------------------------------------------------------ cobertura por categoría y modelo de amenazas

SOLO_WEB = ("inyeccion-plantillas", "xss", "ssrf", "control-acceso", "archivos")
SOLO_MOVIL = ("plataforma-movil",)
RAZON_NO = {"dependencias": "no hay requirements.txt, package.json, pom.xml, build.gradle ni pubspec.lock",
            "plataforma-movil": "no hay AndroidManifest.xml ni Info.plist ni código Dart/Kotlin/Java",
            "transporte": "no hay código ni configuración que esta categoría sepa leer",
            "configuracion": "no hay código ni archivos application.* que esta categoría sepa leer"}
NOMBRES_LENG = {"dart": "Dart", "kotlin": "Kotlin", "java": "Java", "python": "Python", "javascript": "JavaScript/TypeScript"}


def cobertura(ctx, r) -> list:
    """Por categoría: «con hallazgos», «revisado sin hallazgos» o «no revisado», con el motivo y lo que esa categoría no ve."""
    cuenta = {}
    for h in r.hallazgos:
        if h.categoria:
            cuenta[h.categoria] = cuenta.get(h.categoria, 0) + 1
    salida = []
    for categoria, (nombre, _, ciego) in CATEGORIAS.items():
        vistos = ctx.vistos.get(categoria, 0)
        n = cuenta.get(categoria, 0)
        if categoria == "llaves-secretos" and r.reglas_vistas.get("archivo-llave"):
            vistos += r.reglas_vistas["archivo-llave"]
        nota = ""
        if n:
            estado = "con hallazgos"
        elif vistos:
            estado = "revisado sin hallazgos"
        else:
            langs = sorted(NOMBRES_LENG[l] for l in langs_de(categoria) if l in NOMBRES_LENG)
            estado = "no revisado"
            nota = RAZON_NO.get(categoria) or ("no hay archivos " + ", ".join(langs) + " en el proyecto")
        if vistos and categoria in SOLO_WEB and not ctx.pila.get("web"):
            nota = "no detecté un servicio web: puede que casi no aplique aquí"
        if vistos and categoria in SOLO_MOVIL and not ctx.pila.get("movil"):
            nota = "no detecté una app móvil: puede que casi no aplique aquí"
        if categoria == "dependencias" and vistos:
            nota = f"{len(ctx.deps)} paquetes leídos, {sum(1 for d in ctx.deps if d[5])} con versión exacta, comparados con una tabla pequeña (no es una base de vulnerabilidades)"
        salida.append({"categoria": categoria, "nombre": nombre, "estado": estado, "hallazgos": n, "nota": nota, "ciego": ciego, "archivos": vistos})
    return salida


ACTORES = (
    ("Alguien con el teléfono (acceso físico o una copia de seguridad)", ("movil", "local"),
     "no detecté una app móvil ni almacenamiento local",
     ("almacenamiento", "cripto", "llaves-secretos", "registros-sensibles", "plataforma-movil")),
    ("Alguien en la red (la misma wifi, un proxy, o internet si hay un servicio)", ("web", "red", "movil"),
     "no detecté un servicio web, llamadas de red ni una app móvil",
     ("transporte", "configuracion", "inyeccion-sql", "inyeccion-comandos", "inyeccion-plantillas", "deserializacion", "ssrf", "archivos", "control-acceso")),
    ("Alguien con tu cuenta de nube (credenciales filtradas o robadas)", ("nube",), "no detecté uso de servicios de nube (AWS, Google Cloud/Firebase, Azure…)",
     ("llaves-secretos", "configuracion", "ssrf", "registros-sensibles", "dependencias")),
    ("Otro usuario de la app (con una cuenta legítima)", ("web", "nube"), "no detecté un servicio web ni de nube donde convivan varios usuarios",
     ("control-acceso", "autenticacion-sesiones", "xss", "inyeccion-sql", "archivos", "inyeccion-plantillas", "registros-sensibles")),
    ("Quien publica o compromete una dependencia que usas", ("deps",), "no leí ningún archivo de dependencias", ("dependencias",)),
)
ETIQUETAS_PILA = {"movil": "app móvil", "local": "almacenamiento local", "web": "servicio web", "red": "llamadas de red", "nube": "servicios de nube",
                  "deps": "archivos de dependencias"}


def amenazas(ctx, r) -> list:
    """Quién podría atacar este proyecto según lo detectado y qué de lo hallado le sirve a cada uno. Es una lectura de pistas, no un análisis de riesgo."""
    pila = dict(ctx.pila)
    if ctx.deps:
        pila["deps"] = [f"{len(ctx.deps)} paquetes"]
    salida = []
    for nombre, tags, sin_pista, categorias in ACTORES:
        presentes = [t for t in tags if pila.get(t)]
        sirve = [h for h in r.ordenados() if h.categoria in categorias]
        if not presentes:
            salida.append({"actor": nombre, "aplica": False, "por_que": f"No aplica con lo que vi: {sin_pista}.", "sirve": [], "total": 0})
            continue
        evidencia = "; ".join(f"{ETIQUETAS_PILA[t]} ({pila[t][0]})" for t in presentes)
        salida.append({"actor": nombre, "aplica": True, "por_que": f"Detecté: {evidencia}.", "total": len(sirve),
                       "sirve": [(h.nivel, h.titulo, f"{h.archivo}:{h.linea}") for h in sirve[:5]]})
    return salida


def completar(ctx, r):
    r.pila = {k: list(v) for k, v in ctx.pila.items()}
    r.cobertura = cobertura(ctx, r)
    r.amenazas = amenazas(ctx, r)

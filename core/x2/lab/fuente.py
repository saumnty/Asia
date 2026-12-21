"""/laboratorio fuente <carpeta> (S+, detrás de asia_2_x): revisión de seguridad del CÓDIGO FUENTE (Dart/Flutter, Kotlin, Java,
Python). Solo lectura, nada se ejecuta ni se importa, no se instala nada.

Las reglas son código Python de este archivo; el modelo local no decide nada: como mucho (y por otro comando) redacta la
explicación del informe. Cada hallazgo lleva archivo:línea, gravedad y, por separado, lo que es DATO (visto en el texto) y lo
que es INFERENCIA (lo que se deduce y puede ser falso). El código ajeno es dato, nunca orden.

Los archivos de llaves y `.env` no se abren jamás: solo se mira si existen y si git los lleva (por el índice de `.git`).
"""
import ast
import fnmatch
import hashlib
import math
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from core.x2.lab.comun import ALTA, BAJA, INFO, MEDIA, ORDEN

LENGUAJES_BASE = {"dart", "kotlin", "java", "python"}              # los de las reglas de cripto, llaves, servidor y restaurar
LENGUAJES = {".dart": "dart", ".kt": "kotlin", ".java": "java", ".py": "python", ".js": "javascript", ".mjs": "javascript",
             ".cjs": "javascript", ".jsx": "javascript", ".ts": "javascript", ".tsx": "javascript"}
CONFIG_NOMBRES = ("androidmanifest.xml", "network_security_config.xml", "info.plist", "application*.properties", "application*.yml",
                  "application*.yaml", "bootstrap*.yml", "web.xml", "package.json", "requirements*.txt", "pubspec.yaml", "pubspec.lock",
                  "pom.xml", "build.gradle", "build.gradle.kts")


def lenguaje_de(ruta) -> str:
    """Lenguaje de un archivo por su extensión, o «config» si es un archivo de configuración o de dependencias conocido."""
    if ruta.suffix.lower() in LENGUAJES:
        return LENGUAJES[ruta.suffix.lower()]
    nombre = ruta.name.lower()
    return "config" if any(fnmatch.fnmatchcase(nombre, p) for p in CONFIG_NOMBRES) else ""
CARPETAS_FUERA = {".git", "node_modules", "build", ".dart_tool", ".gradle", ".idea", "__pycache__", ".venv", "venv", "env",
                  "data", "memory", "logs", ".pub-cache", ".mypy_cache", ".pytest_cache"}
MAX_ARCHIVO = 1024 * 1024
MAX_ARCHIVOS = 4000
MAX_LINEA = 2000
MAX_TOTAL = 64 * 1024 * 1024
MAX_INDICE_GIT = 64 * 1024 * 1024
LLAVES = ("*.key", "*.pem", "id_rsa*", "id_ed25519*", "id_ecdsa*", "id_dsa*", "*.jks", "*.keystore", "*.p12", "*.pfx",
          "key.properties", ".env", ".env.*")
CARPETAS_PRUEBA = {"test", "tests", "integration_test", "test_driver", "androidtest", "unittest", "__tests__", "spec", "specs",
                   "example", "examples", "fixtures", "sample", "samples"}

# Modelo de costo ORIENTATIVO (es una cuenta de servilleta, no una medición): segundos por intento en un núcleo y núcleos
# equivalentes de un atacante con presupuesto grande. Las memorias se leen en KiB.
S_POR_KIB_ARGON2 = 1e-6
S_POR_ITER_PBKDF2 = 1e-6
S_POR_BLOQUE_SCRYPT = 0.4e-6              # por N·r
NUCLEOS = {"argon2": 1_000, "scrypt": 1_000, "pbkdf2": 100_000}
MINIMOS_OWASP = {"argon2": "m ≥ 19 MiB, t ≥ 2, p = 1", "pbkdf2": "≥ 600 000 iteraciones (HMAC-SHA256)",
                 "scrypt": "N ≥ 2^17, r = 8, p = 1"}
DIA, ANIO = 86_400, 31_557_600


@dataclass
class Hallazgo:
    regla: str
    nivel: str
    archivo: str
    linea: int
    titulo: str
    datos: list = field(default_factory=list)          # lo visto en el texto
    inferencias: list = field(default_factory=list)    # lo deducido (puede ser falso)
    fragmento: str = ""
    dudoso: bool = False
    delegable: bool = True                             # False: nunca sale de aquí (llaves y secretos)
    lugares: list = field(default_factory=list)        # «archivo:línea» de cada repetición de la misma causa (incluida la primera)
    categoria: str = ""                                # categoría del catálogo de estándares (ver catalogo.CATEGORIAS)
    estandar: list = field(default_factory=list)       # IDs: MASVS-…, A03:2021, CWE-…, ASVS-V…
    ataque: str = ""                                   # qué podría hacer un atacante (solo la idea, nunca pasos ni código)
    solucion: str = ""                                 # cómo arreglarlo
    enlace: str = ""                                   # para investigar (no se visita)


@dataclass
class Resultado:
    carpeta: str = ""
    hallazgos: list = field(default_factory=list)
    archivos: dict = field(default_factory=dict)       # lenguaje -> cuántos
    sha256: str = ""
    no_visto: list = field(default_factory=list)
    lineas: dict = field(default_factory=dict)         # archivo -> líneas leídas (para fragmentos sin releer el disco)
    reglas_vistas: dict = field(default_factory=dict)  # regla -> cuántas veces se evaluó (para decir qué se revisó)
    pruebas: list = field(default_factory=list)        # señales en archivos de prueba: aparte, no cuentan en el riesgo
    hardware: str = ""                                 # si la llave está o no atada a Keystore/StrongBox/Secure Enclave
    senales: int = 0                                   # señales antes de juntar las repetidas
    cobertura: list = field(default_factory=list)      # por categoría: estado («con hallazgos», «revisado sin hallazgos», «no revisado»)
    amenazas: list = field(default_factory=list)       # modelo de amenazas del proyecto (quién podría atacar y qué le sirve)
    pila: dict = field(default_factory=dict)           # lo detectado del proyecto: móvil, web, nube… -> evidencia

    def ordenados(self):
        return sorted(self.hallazgos, key=lambda h: (ORDEN.get(h.nivel, 9), h.archivo, h.linea))

    def riesgo(self) -> str:
        niveles = {h.nivel for h in self.hallazgos}
        for nivel, texto in ((ALTA, "alto"), (MEDIA, "medio"), (BAJA, "bajo")):
            if nivel in niveles:
                return texto
        return "sin señales (no prueba que sea seguro)"


# ------------------------------------------------------------------ recorrido (.gitignore, topes, sin enlaces)

def _reglas_gitignore(carpeta: Path, base: tuple) -> list:
    try:
        with open(carpeta / ".gitignore", "rb") as f:
            texto = f.read(256 * 1024).decode("utf-8", "replace")
    except OSError:
        return []
    reglas = []
    for crudo in texto.splitlines():
        linea = crudo.strip()
        if not linea or linea.startswith("#"):
            continue
        neg = linea.startswith("!")
        linea = linea[1:] if neg else linea
        solo_dir = linea.endswith("/")
        linea = linea.rstrip("/")
        anclado = "/" in linea
        reglas.append((base, linea.lstrip("/"), neg, solo_dir, anclado))
    return reglas


def ignorado(partes: tuple, es_dir: bool, reglas: list) -> bool:
    """.gitignore simplificado: último patrón que coincide gana; admite `!`, `dir/`, anclados y comodines."""
    estado = False
    for base, patron, neg, solo_dir, anclado in reglas:
        if partes[:len(base)] != base or len(partes) == len(base):
            continue
        resto = partes[len(base):]
        if anclado:
            coincide = fnmatch.fnmatchcase("/".join(resto), patron) or any(
                fnmatch.fnmatchcase("/".join(resto[:i]), patron) for i in range(1, len(resto)))
        else:
            hasta = len(resto) if es_dir else len(resto) - 1
            coincide = any(fnmatch.fnmatchcase(resto[i], patron) for i in range(hasta)) or (
                (es_dir or not solo_dir) and fnmatch.fnmatchcase(resto[-1], patron))
        if coincide and (not solo_dir or es_dir or len(resto) > 1):
            estado = not neg
    return estado


def _enlace(ruta: Path) -> bool:
    """Enlace simbólico o punto de reanálisis de Windows (unión/junction): no se sigue ninguno."""
    try:
        if ruta.is_symlink():
            return True
        return bool(getattr(os.lstat(ruta), "st_file_attributes", 0) & 0x400)
    except OSError:
        return True


def _es_llave(nombre: str) -> bool:
    return any(fnmatch.fnmatchcase(nombre.lower(), p) for p in LLAVES)


def _git_raiz(carpeta: Path):
    actual = carpeta.resolve()
    for _ in range(1):
        if (actual / ".git").is_dir():
            return actual
        if actual.parent == actual:
            break
        actual = actual.parent
    return None


def _rastreados(raiz: Path):
    """Bytes del índice de git (para saber qué archivos lleva) o None. No se ejecuta git."""
    try:
        indice = raiz / ".git" / "index"
        if indice.stat().st_size > MAX_INDICE_GIT:
            return None
        datos = indice.read_bytes()
        return None if datos[4:8] >= b"\x00\x00\x00\x04" else datos     # v4 comprime las rutas: no se puede buscar
    except OSError:
        return None


def recorrer(carpeta: Path):
    """(archivos de código [(ruta, relativa)], llaves [relativa], omitidos [motivo], sin_leer [motivo])."""
    codigo, llaves, avisos = [], [], []
    raiz = carpeta.resolve()
    from core.laboratorio.adaptadores import vedadas_de

    vedadas = set(vedadas_de(raiz))                 # p. ej. data/ de ARTEX: lo que dejó el pentester no es código
    reglas_por_carpeta = {(): _reglas_gitignore(raiz, ())}
    total = 0
    for actual, dirs, archivos in os.walk(raiz, followlinks=False):
        rel_dir = Path(actual).relative_to(raiz).parts
        reglas = reglas_por_carpeta.get(rel_dir, [])
        dirs.sort()
        quedan = []
        for d in dirs:
            ruta = Path(actual) / d
            if d in CARPETAS_FUERA or "/".join((*rel_dir, d)).lower() in vedadas or _enlace(ruta) or ignorado(rel_dir + (d,), True, reglas):
                continue
            reglas_por_carpeta[rel_dir + (d,)] = reglas + _reglas_gitignore(ruta, rel_dir + (d,))
            quedan.append(d)
        dirs[:] = quedan
        for nombre in sorted(archivos):
            ruta = Path(actual) / nombre
            relativa = "/".join(rel_dir + (nombre,))
            if _enlace(ruta):
                continue
            if _es_llave(nombre):
                llaves.append((relativa, ignorado(rel_dir + (nombre,), False, reglas)))
                continue
            if not lenguaje_de(ruta) or ignorado(rel_dir + (nombre,), False, reglas):
                continue
            try:
                tam = ruta.stat().st_size
            except OSError:
                continue
            if tam > MAX_ARCHIVO:
                avisos.append(f"{relativa}: pesa más de 1 MB, no lo leí")
                continue
            if len(codigo) >= MAX_ARCHIVOS or total + tam > MAX_TOTAL:
                avisos.append("Se llegó al tope de archivos o de bytes: parte de la carpeta no se leyó.")
                return codigo, llaves, list(dict.fromkeys(avisos))
            total += tam
            codigo.append((ruta, relativa))
    return codigo, llaves, list(dict.fromkeys(avisos))


# ------------------------------------------------------------------ utilidades de las reglas

def _numero(expr):
    """Valor de `19456`, `19 * 1024`, `2**14`, `1 << 14` o None. Sin eval: solo enteros y esos operadores, con topes."""
    if len(str(expr)) > 40:
        return None
    try:
        arbol = ast.parse(str(expr).replace("_", "").strip(), mode="eval").body
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None

    def valor(n, prof=0):
        if prof > 6:
            raise ValueError
        if isinstance(n, ast.Constant) and type(n.value) is int and 0 <= n.value < 2 ** 40:
            return n.value
        if isinstance(n, ast.BinOp):
            a, b = valor(n.left, prof + 1), valor(n.right, prof + 1)
            if isinstance(n.op, ast.Mult):
                r = a * b
            elif isinstance(n.op, ast.Add):
                r = a + b
            elif isinstance(n.op, ast.Pow) and b <= 64:
                r = a ** b
            elif isinstance(n.op, ast.LShift) and b <= 64:
                r = a << b
            else:
                raise ValueError
            if r >= 2 ** 80:
                raise ValueError
            return r
        raise ValueError

    try:
        return valor(arbol)
    except (ValueError, TypeError, OverflowError):
        return None


EXPR = r"((?:\d[\d_]*)(?:\s*(?:\*\*|<<|\*|\+)\s*\d[\d_]*)*)"
EXPR_O_NOMBRE = r"((?:\d[\d_]*)(?:\s*(?:\*\*|<<|\*|\+)\s*\d[\d_]*)*|[A-Za-z_][\w.]*)"
RE_CONSTANTE_ENTERA = re.compile(
    r"^\s*(?:(?:static|const|final|late|public|private|internal|protected|readonly)\s+)*(?:(?:val|var|int|Int|Long|long|let)\s+)?"
    r"(?P<n>[A-Za-z_]\w*)\s*(?::\s*[\w<>?]+\s*)?=\s*(?P<e>" + EXPR[1:-1] + r")\s*[;,]?\s*(?://.*|#.*)?$")


def _param(texto, nombres, ctx=None, usadas=None):
    """Valor numérico de `nombre: 19456` o `nombre = EXPR`. Si es el nombre de una constante entera de CUALQUIER archivo del
    proyecto, se resuelve con ella (con varias, la mayor: el mejor caso del defensor) y se anota en `usadas`."""
    m = re.search(r"\b(?:" + "|".join(nombres) + r")\b\s*[:=(]\s*" + EXPR_O_NOMBRE, texto, re.I)
    if not m:
        return None
    g = m.group(1)
    if not (g[0].isalpha() or g[0] == "_"):
        return _numero(g)
    candidatas = (ctx.constantes.get(g.split(".")[-1]) if ctx else None) or []
    if not candidatas:
        return None
    valor, archivo, linea = max(candidatas)
    if usadas is not None:
        usadas.append(f"{g.split('.')[-1]} = {valor} ({archivo}:{linea})" + (" [hay otras constantes con ese nombre: tomé la mayor]" if len(candidatas) > 1 else ""))
    return valor


def _tiempo(segundos: float) -> str:
    if segundos < 1:
        return "menos de 1 segundo"
    for limite, unidad, d in ((120, "segundos", 1), (7200, "minutos", 60), (2 * DIA, "horas", 3600), (2 * ANIO, "días", DIA)):
        if segundos < limite:
            return f"≈ {segundos / d:,.0f} {unidad}".replace(",", " ")
    anios = segundos / ANIO
    return "más de 10^12 años" if anios > 1e12 else f"≈ {anios:,.0f} años".replace(",", " ")


def _nivel_por_tiempo(segundos):
    return ALTA if segundos < DIA else MEDIA if segundos < ANIO else BAJA if segundos < 1000 * ANIO else INFO


def _es_comentario(linea: str) -> bool:
    s = linea.lstrip()
    return s.startswith(("//", "#", "*", "/*", "'''", '"""'))


def _es_importacion(linea: str) -> bool:
    return bool(re.match(r"\s*(import|from|export|package|part)\b", linea))


def _recorte(linea: str, tope=140) -> str:
    return re.sub(r"\s+", " ", linea.strip())[:tope]


def _en_pruebas(relativa: str) -> bool:
    partes = relativa.split("/")
    nombre = partes[-1]
    return (any(p.lower() in CARPETAS_PRUEBA for p in partes[:-1]) or nombre.lower().startswith(("test_", "_test."))
            or re.search(r"(?:_tests?|\.test|\.spec|_spec|[a-z0-9]Tests?)\.\w+$", nombre) is not None or nombre == "conftest.py")


@dataclass
class Archivo:
    relativa: str
    lenguaje: str
    lineas: list

    def ventana(self, i, antes=2, despues=10):
        return "\n".join(self.lineas[max(0, i - antes):i + despues + 1])


@dataclass
class Contexto:
    """Hechos de TODO el proyecto que las reglas por archivo no ven por separado."""
    keystore: list = field(default_factory=list)       # (archivo, línea, texto)
    strongbox: list = field(default_factory=list)
    enclave: list = field(default_factory=list)
    atado_a_usuario: list = field(default_factory=list)
    secretos: list = field(default_factory=list)       # evidencia del secreto: (largo, alfabeto, descripción, archivo, línea)
    kdfs: list = field(default_factory=list)           # Hallazgo parciales de KDF, se cierran al final
    usa_cifrado: bool = False
    pin_largos: list = field(default_factory=list)    # (largo, archivo, línea)
    pin_digitos: list = field(default_factory=list)   # (archivo, línea): teclado o validación solo de dígitos
    constantes: dict = field(default_factory=dict)    # nombre -> [(valor, archivo, línea)] de constantes enteras de todo el proyecto
    vistos: dict = field(default_factory=dict)        # categoría de estándares -> archivos revisados
    pila: dict = field(default_factory=dict)          # etiqueta de la pila (movil, web, nube…) -> [evidencia «archivo:línea»]
    rutas: list = field(default_factory=list)         # (archivo, línea): rutas web que cambian estado
    auth: bool = False                                # el proyecto menciona autenticación en algún sitio (fuera de pruebas)
    deps: list = field(default_factory=list)          # (ecosistema, paquete, versión, archivo, línea, exacta)
    deps_avisos: list = field(default_factory=list)   # archivos de dependencias que no se pudieron leer del todo
    aux_azar: dict = field(default_factory=dict)      # función auxiliar de azar: nombre -> {"param": acepta generador, "seguro": usa uno seguro, "exige": exige SecureRandom}


# ------------------------------------------------------------------ evidencia: Keystore y secreto protegido

RE_KEYSTORE = re.compile(r"AndroidKeyStore|KeyGenParameterSpec|flutter_secure_storage|FlutterSecureStorage|EncryptedSharedPreferences|"
                         r"EncryptedFile|MasterKey\b")
RE_STRONGBOX = re.compile(r"setIsStrongBoxBacked\s*\(\s*true|\bisStrongBoxBacked\b|FEATURE_STRONGBOX_KEYSTORE")
RE_ENCLAVE = re.compile(r"SecureEnclave|kSecAttrTokenIDSecureEnclave|kSecAccessControl\w*")
RE_ATADO = re.compile(r"setUserAuthenticationRequired\s*\(\s*true|userAuthenticationRequired\s*[:=]\s*true|"
                      r"kSecAccessControlBiometry|kSecAccessControlUserPresence")
RE_CIFRADO = re.compile(r"\bAES\b|AesGcm|AesCbc|Chacha20|ChaCha20|Cipher\.getInstance|\bFernet\b|AES\.new|encrypt\b|SecretBox|"
                        r"Argon2|pbkdf2|PBKDF2|scrypt", re.I)
RE_PIN_PALABRA = re.compile(r"(?i)(?<![a-z])pin(?![a-z])|[a-z_]Pin(?![a-z])|\bpin[A-Z_]|pin_|passcode|c[oó]digo\s+num")
RE_SOLO_DIGITOS = re.compile(r"digitsOnly|TextInputType\.number|TYPE_NUMBER_VARIATION_PASSWORD|TYPE_CLASS_NUMBER|\.isdigit\(\)|"
                             r"\bisDigit\b|\.isnumeric\(\)|keyboardType\s*[:=]\s*TextInputType\.number|numberPassword|"
                             r"\\d\{|\[0-9\]\{|\[0-9\]\+|\\d\+|\^\\d")
RE_LARGO_PIN = re.compile(r"(?i)(?:pin\w*(?:length|len|digits)\w*|(?:length|len|digits)\w*pin\w*|pin_?(?:length|len|digits)|"
                          r"maxLength|max_length|minLength|min_length|length|PIN_?LEN\w*)\s*(?:[:=]|==|<=|>=)\s*(\d{1,2})\b")
RE_LARGO_REGEX = re.compile(r"(?:\\d|\[0-9\])\{(\d{1,2})(?:,(\d{1,2}))?\}")
RE_PASS_LARGO = re.compile(r"(?i)(?:min(?:imum)?_?length|minLength|MIN_PASS\w*|min_?chars)\s*[:=]\s*(\d{1,2})\b")


def _evidencia(arch: Archivo, ctx: Contexto):
    """Anota en `ctx` lo que el código dice del almacenamiento de llaves y del secreto que protege."""
    menciona_pin = any(RE_PIN_PALABRA.search(x) for x in arch.lineas if not _es_comentario(x))
    for i, linea in enumerate(arch.lineas):
        if _es_comentario(linea):
            continue
        for regex, lista in ((RE_KEYSTORE, ctx.keystore), (RE_STRONGBOX, ctx.strongbox), (RE_ENCLAVE, ctx.enclave),
                             (RE_ATADO, ctx.atado_a_usuario)):
            if regex.search(linea):
                lista.append((arch.relativa, i + 1, _recorte(linea)))
        if RE_CIFRADO.search(linea):
            ctx.usa_cifrado = True
        c = RE_CONSTANTE_ENTERA.match(linea)
        if c:
            valor = _numero(c.group("e"))
            if valor is not None:
                ctx.constantes.setdefault(c.group("n"), []).append((valor, arch.relativa, i + 1))
        pin_cerca = RE_PIN_PALABRA.search(arch.ventana(i, 3, 3))
        if pin_cerca:
            largos = [int(x) for m in RE_LARGO_REGEX.finditer(linea) for x in m.groups() if x]
            largos += [int(m.group(1)) for m in RE_LARGO_PIN.finditer(linea)]
            c2 = RE_CONSTANTE_ENTERA.match(linea)
            if c2 and RE_PIN_PALABRA.search(c2.group("n")) and _numero(c2.group("e")):
                largos.append(_numero(c2.group("e")))
            for n in {n for n in largos if 3 <= n <= 20}:
                ctx.pin_largos.append((n, arch.relativa, i + 1))
        if RE_SOLO_DIGITOS.search(linea) and (pin_cerca or menciona_pin):
            ctx.pin_digitos.append((arch.relativa, i + 1))
        m = RE_PASS_LARGO.search(linea)
        if m and re.search(r"(?i)pass|contrase", linea):
            ctx.secretos.append((int(m.group(1)), 62, f"contraseña de largo mínimo {m.group(1)} (alfabeto supuesto)",
                                 arch.relativa, i + 1))


# ------------------------------------------------------------------ regla 1: KDF

RE_KDF = re.compile(r"(?i)argon2|pbkdf2|scrypt")


def _kdf_de(v: str, tipo: str, ctx: Contexto, usadas: list):
    """(parámetros dict, costo por intento en s de un núcleo) leídos de la ventana de líneas alrededor."""
    p = {}
    if tipo == "argon2":
        mem = _param(v, ["memory", "memorySize", "memoryCost", "memory_cost", "m_cost", "withMemoryAsKB", "memoryKiB", "memory_kib", "memlimit"], ctx, usadas)
        pot = _param(v, ["withMemoryPowOfTwo", "memoryPowOfTwo", "memoryPowerOf2"], ctx, usadas)
        p["memoria_kib"] = mem if mem is not None else (2 ** pot if pot is not None else None)
        p["iteraciones"] = _param(v, ["iterations", "iterationCount", "time_cost", "timeCost", "t_cost", "withIterations", "passes"], ctx, usadas)
        p["paralelismo"] = _param(v, ["parallelism", "lanes", "withParallelism", "parallel"], ctx, usadas) or 1
        if p["memoria_kib"] and p["iteraciones"]:
            return p, p["iteraciones"] * p["memoria_kib"] * S_POR_KIB_ARGON2
    elif tipo == "pbkdf2":
        it = _param(v, ["iterations", "iterationCount", "iteration_count", "rounds"], ctx, usadas)
        if it is None:
            m = (re.search(r"pbkdf2_hmac\(\s*['\"]\w+['\"]\s*,[^,]+,[^,]+,\s*" + EXPR, v)
                 or re.search(r"PBEKeySpec\([^,]+,[^,]+,\s*" + EXPR, v))
            it = _numero(m.group(1)) if m else None
        p["iteraciones"] = it
        if it:
            return p, it * S_POR_ITER_PBKDF2
    else:
        n = _param(v, ["n", "N", "cost", "cpuCost", "cpu_cost"], ctx, usadas)
        r = _param(v, ["r", "blockSize", "block_size"], ctx, usadas) or 8
        pp = _param(v, ["p", "parallelization", "parallelism"], ctx, usadas) or 1
        if n is None:
            m = re.search(r"SCrypt\.generate\([^,]+,[^,]+,\s*" + EXPR + r"\s*,\s*" + EXPR + r"\s*,\s*" + EXPR, v)
            if m:
                n, r, pp = _numero(m.group(1)), _numero(m.group(2)), _numero(m.group(3))
        p.update(N=n, r=r, p=pp)
        if n and r:
            return p, n * r * S_POR_BLOQUE_SCRYPT
    return p, None


def regla_kdf(arch: Archivo, ctx: Contexto):
    ultimo = {}
    for i, linea in enumerate(arch.lineas):
        if _es_comentario(linea) or _es_importacion(linea) or not RE_KDF.search(linea):
            continue
        tipo = "argon2" if re.search("(?i)argon2", linea) else "pbkdf2" if re.search("(?i)pbkdf2", linea) else "scrypt"
        if tipo in ultimo and i - ultimo[tipo] <= 12:
            continue
        ultimo[tipo] = i
        ctx.kdfs.append((arch.relativa, i + 1, tipo, arch.ventana(i, 2, 10), _recorte(linea)))


ATACANTE = {
    "argon2": "1 000 núcleos de CPU equivalentes (un clúster pequeño de alquiler o unas decenas de GPU; contra memoria dura es generoso)",
    "scrypt": "1 000 núcleos de CPU equivalentes (un clúster pequeño de alquiler o unas decenas de GPU)",
    "pbkdf2": "100 000 núcleos de CPU equivalentes (PBKDF2 se paraleliza muy bien en GPU: una granja de varias GPU de gama alta)",
}


def secretos_del_proyecto(ctx: Contexto) -> list:
    """Secretos candidatos juntando pistas de varios archivos: largo (constante, regex o maxLength) y teclado de dígitos
    pueden estar en archivos distintos. Cada uno: (largo, alfabeto, descripción, archivo, línea)."""
    salida = []
    if ctx.pin_largos:
        largos = sorted({n for n, _, _ in ctx.pin_largos})
        n, a, l = min(ctx.pin_largos)
        otros = f"; también vi largos {', '.join(str(x) for x in largos if x != n)}" if len(largos) > 1 else ""
        if ctx.pin_digitos:
            d = ctx.pin_digitos[0]
            desc = f"PIN numérico de {n} dígitos (largo en {a}:{l}, teclado de dígitos en {d[0]}:{d[1]}{otros})"
        else:
            desc = f"PIN de {n} (se supone numérico: no vi el teclado{otros})"
        salida.append((n, 10, desc, a, l))
    elif ctx.pin_digitos:
        salida.append((None, 10, "PIN numérico (largo no visto)") + ctx.pin_digitos[0])
    return salida + list(ctx.secretos)


def estado_hardware(ctx: Contexto) -> str:
    """Siempre se dice si la llave está o no atada a Keystore/StrongBox/Secure Enclave, con lo que se vio."""
    fuerte = ctx.strongbox or ctx.enclave
    if fuerte and ctx.atado_a_usuario:
        return (f"Llave en StrongBox/Secure Enclave con atadura a la autenticación del usuario ({fuerte[0][0]}:{fuerte[0][1]}). "
                "No verifiqué que proteja la bóveda.")
    if fuerte:
        return f"StrongBox/Secure Enclave mencionado ({fuerte[0][0]}:{fuerte[0][1]}), pero sin atadura a la autenticación del usuario."
    if ctx.keystore:
        return (f"Keystore por software/TEE ({ctx.keystore[0][0]}:{ctx.keystore[0][1]}), SIN StrongBox ni Secure Enclave y sin atadura "
                "a la autenticación del usuario.")
    if ctx.usa_cifrado or ctx.kdfs:
        return ("NO atada al hardware: hay cifrado o KDF y no vi Keystore, StrongBox ni Secure Enclave; la llave depende solo de lo que "
                "sabe el usuario o de lo guardado en archivos.")
    return "No vi cifrado ni KDF en el código leído: la atadura al hardware no aplica o está en código que no leí."


def cerrar_kdf(ctx: Contexto) -> list:
    """Junta cada KDF con el secreto que protege y con la atadura al hardware, y estima el costo de probarlos todos offline."""
    salida = []
    fuerte = bool(ctx.strongbox or ctx.enclave)
    atado = bool(ctx.atado_a_usuario)
    candidatos = secretos_del_proyecto(ctx)
    secreto = None
    if candidatos:
        # el más fácil de adivinar (menor espacio de búsqueda; sin largo, el mejor caso del defensor: 8 caracteres)
        secreto = min(candidatos, key=lambda s: s[1] ** (s[0] or 8))
    for archivo, linea, tipo, ventana, texto in ctx.kdfs:
        usadas = []
        params, costo = _kdf_de(ventana, tipo, ctx, usadas)
        datos = [f"KDF {tipo} en el código, parámetros vistos: " + (", ".join(f"{k}={v}" for k, v in params.items() if v is not None) or "ninguno")]
        datos += [f"Parámetro tomado de la constante {u}" for u in dict.fromkeys(usadas)]
        inf = [f"Referencia: {MINIMOS_OWASP[tipo]} (mínimos habituales de OWASP)."]
        nivel, dudoso, titulo = BAJA, bool(usadas) and any("hay otras" in u for u in usadas), f"KDF {tipo}: no pude leer sus parámetros"
        if costo is None:
            inf.append("Sin parámetros visibles (valores por defecto o constantes que no encontré) no puedo estimar el costo.")
            dudoso = True
            if secreto and secreto[1] ** (secreto[0] or 8) <= 10 ** 8:
                nivel = ALTA
                titulo = f"{tipo}: el secreto ({secreto[2]}) es tan corto que casi cualquier KDF cae; no pude leer los parámetros"
                datos.append(f"Secreto que parece proteger: {secreto[2]} ({secreto[3]}:{secreto[4]}).")
                inf.append("Con ≤ 10^8 combinaciones, un Argon2 razonable se agota en menos de un día para un atacante grande (inferencia).")
        elif secreto:
            largo, alfabeto, desc, a_arch, a_lin = secreto
            largo_usado = largo or 8
            intentos = alfabeto ** largo_usado
            segundos = intentos * costo / NUCLEOS[tipo]
            nivel = _nivel_por_tiempo(segundos)
            datos.append(f"Secreto que parece proteger: {desc} ({a_arch}:{a_lin}).")
            inf += [f"Espacio de búsqueda: {alfabeto}^{largo_usado} = {intentos:,} intentos"
                    + (" (largo no visto: supuse 8, el mejor caso para quien defiende)" if not largo else "") + ".",
                    f"Costo por intento ≈ {costo * 1000:,.1f} ms en un núcleo. Atacante supuesto: {ATACANTE[tipo]}. "
                    f"Probaría todo el espacio offline en {_tiempo(segundos)}. Es una cuenta orientativa, no una medición.",
                    "Offline = alguien con la copia cifrada o el archivo de la bóveda; ese escenario existe si la copia sale del teléfono."]
            if len(candidatos) > 1:
                inf.append("Vi más de un tipo de secreto (PIN, contraseña…): tomé el más corto; si el KDF protege otro, el tiempo es mayor.")
            titulo = f"{tipo}: el secreto se prueba entero offline en {_tiempo(segundos)}"
            dudoso = dudoso or not largo or len(candidatos) > 1
        else:
            inf.append("No vi qué secreto protege (largo ni alfabeto): no puedo estimar el costo de probarlos todos.")
            memoria_baja = tipo == "argon2" and params.get("memoria_kib") and params["memoria_kib"] < 19 * 1024
            iter_baja = (tipo == "pbkdf2" and params.get("iteraciones", 0) < 600_000) or (
                tipo == "argon2" and params.get("iteraciones", 3) < 2) or (tipo == "scrypt" and (params.get("N") or 0) < 2 ** 17)
            if memoria_baja or iter_baja:
                nivel, titulo = MEDIA, f"{tipo}: parámetros por debajo del mínimo de referencia"
                datos.append("Parámetros por debajo de la referencia.")
            else:
                continue
            dudoso = True
        # La llave y el hardware: siempre se dice
        misma_arch = any(e[0] == archivo for e in (ctx.strongbox or ctx.enclave) + ctx.atado_a_usuario)
        if fuerte and atado and misma_arch:
            datos.append(f"Llave atada: {estado_hardware(ctx)}")
            inf.append("Si la llave de verdad envuelve esta, probar secretos offline no basta; bajo la gravedad un nivel (no verifiqué el flujo).")
            nivel = {ALTA: MEDIA, MEDIA: BAJA}.get(nivel, nivel)
        elif fuerte and atado:
            datos.append("Llave NO verificada como atada: " + estado_hardware(ctx) + " Están en otros archivos que el KDF.")
            inf.append("No bajo la gravedad: no puedo comprobar que esa llave proteja esta bóveda.")
        else:
            datos.append("Llave " + ("atada solo en parte: " if fuerte or ctx.keystore else "") + estado_hardware(ctx))
            if fuerte:
                inf.append("No vi que la llave derivada dependa de él: puede estar guardada en hardware sin proteger la bóveda.")
            elif not ctx.keystore:
                inf.append("Sin hardware de por medio, la derivación es la única barrera contra quien tenga la copia.")
        salida.append(Hallazgo("kdf", nivel, archivo, linea, titulo, datos, inf, texto, dudoso))
    return salida


# ------------------------------------------------------------------ regla 2: Random inseguro

RE_CTX_SEGURIDAD = re.compile(r"(?i:(?<![a-z])(?:key|token|nonce|salt|iv|secret|passw\w*|pin|otp|session|csrf|crypt\w*|cipher|hmac)s?(?![a-z]))"
                              r"|[a-z_](?:Key|Token|Nonce|Salt|Iv|IV|Secret|Pin|Otp|Password|Session)s?(?![a-z])")
RE_RANDOM = {
    "dart": re.compile(r"(?<![\w.])Random\s*\((\s*\w*\s*)\)"),
    "kotlin": re.compile(r"(?<![\w.])Random\s*\(\s*(\w*)\s*\)|(?<![\w.])Random\.(?:nextBytes|nextInt|nextLong|Default)|java\.util\.Random\s*\(\s*(\w*)"),
    "java": re.compile(r"new\s+(?:java\.util\.)?Random\s*\(\s*(\w*)|Math\.random\s*\(|ThreadLocalRandom"),
    "python": re.compile(r"(?<![\w.])random\.(?:random|randint|choice|choices|randrange|getrandbits|randbytes|shuffle|sample|seed|uniform)\s*\("),
}
RE_SEGURO = re.compile(r"SecureRandom|Random\.secure|secrets\.|os\.urandom|SystemRandom|nextBytes\s*\(\s*\w+\s*\).*Secure|getrandom")


def regla_random(arch: Archivo, ctx: Contexto):
    regex = RE_RANDOM[arch.lenguaje]
    salida = []
    for i, linea in enumerate(arch.lineas):
        if _es_comentario(linea) or _es_importacion(linea):
            continue
        m = regex.search(linea)
        if not m or RE_SEGURO.search(linea):
            continue
        misma = bool(RE_CTX_SEGURIDAD.search(linea))
        previa = arch.lineas[i - 1].rstrip() if i else ""
        continua = previa.endswith(("(", ",", "=", "\\", "[", "{", "+", "=>")) and not _es_comentario(previa)   # la sentencia sigue
        cerca = misma or (continua and bool(RE_CTX_SEGURIDAD.search(previa)))
        if not cerca:
            continue
        sembrado = any(g for g in m.groups() if g) or "seed" in linea
        nivel = ALTA if misma else MEDIA
        if _en_pruebas(arch.relativa):
            nivel = BAJA
        datos = [f"Generador no criptográfico en {arch.relativa}:{i + 1}" + (" con semilla fija o conocida" if sembrado else "") + "."]
        inf = ["Es predecible: quien vea unas salidas puede reconstruir las siguientes. Para llaves, sales, IV, tokens y PIN usa "
               + {"dart": "Random.secure()", "kotlin": "SecureRandom", "java": "SecureRandom", "python": "secrets / os.urandom"}[arch.lenguaje] + "."]
        inf.append("Lo uso para valores de seguridad porque " + ("la misma línea nombra un secreto." if misma else "lo nombra la línea de arriba, de la que parece seguir (puede no estar relacionado)."))
        salida.append(Hallazgo("random", nivel, arch.relativa, i + 1, "Generador aleatorio no seguro en código de seguridad", datos, inf,
                               _recorte(linea), dudoso=not misma))
    return salida


# ------------------------------------------------------------------ regla 3: secretos escritos en el código

RE_SECRETO_NOMBRE = re.compile(
    r"(?i)(?P<n>[\w.]{0,40}?(?:api[_-]?key|secret|passw(?:or)?d|passwd|token|private[_-]?key|aes[_-]?key|encryption[_-]?key|master[_-]?key)[\w]{0,40})"
    r"\s*[:=]\s*[rb]?(?P<c>[\"'])(?P<v>[^\"'\n]{8,})(?P=c)")
RE_PALABRA_SECRETA = re.compile(r"(?i)key|secret|passw|token")      # prefiltro barato antes de la regex con nombre
RE_TOKENS_CONOCIDOS = (
    ("clave de API de Google (AIza…)", re.compile(r"AIza[0-9A-Za-z_\-]{35}")),
    ("clave de acceso de AWS (AKIA…)", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("token de GitHub", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b")),
    ("clave tipo sk-", re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}")),
    ("token de Slack", re.compile(r"\bxox[abprs]-[A-Za-z0-9\-]{10,}")),
    ("llave privada PEM en el código", re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----")),
)
PLACEHOLDER = re.compile(r"(?i)changeme|change_me|your[_-]|example|placeholder|dummy|xxxx|todo|<.*>|\$\{|\{\{|%s|%\(|\.\.\.|^\*+$|"
                         r"enter|introduce|ingresa|escribe|insert")


def _entropia(texto: str) -> float:
    return -sum(texto.count(c) / len(texto) * math.log2(texto.count(c) / len(texto)) for c in set(texto)) if texto else 0.0


def regla_secretos(arch: Archivo, ctx: Contexto):
    salida = []
    pruebas = _en_pruebas(arch.relativa)
    for i, linea in enumerate(arch.lineas):
        if _es_comentario(linea) and "PRIVATE KEY" not in linea:
            continue
        hallado = None
        for rotulo, regex in RE_TOKENS_CONOCIDOS:
            m = regex.search(linea)
            if m:
                hallado = (rotulo, len(m.group()), "formato conocido")
                break
        if not hallado:
            m = RE_SECRETO_NOMBRE.search(linea) if RE_PALABRA_SECRETA.search(linea) else None
            if m:
                v = m.group("v")
                if (" " not in v and not v.lower().startswith(("http", "/", "package:", "assets/")) and not PLACEHOLDER.search(v)
                        and _entropia(v) >= 3.0 and (re.search(r"\d", v) or len(v) >= 20) and not re.fullmatch(r"[A-Za-z_]+", v)):
                    hallado = (f"valor asignado a «{m.group('n')[:40]}»", len(v), "nombre sospechoso y valor con aspecto de secreto")
        if not hallado:
            continue
        rotulo, largo, motivo = hallado
        salida.append(Hallazgo(
            "secreto", BAJA if pruebas else ALTA, arch.relativa, i + 1, f"Secreto escrito en el código: {rotulo}",
            [f"Hay un texto de {largo} caracteres con {motivo} en {arch.relativa}:{i + 1}. No se copia aquí."],
            ["Quien tenga el código (o el APK, que se desempaqueta) lo tiene." + (" Está en una carpeta de pruebas: puede ser de mentira." if pruebas else "")
             + " Cámbialo si es real y sácalo del código (variable de entorno o almacén seguro)."],
            "(valor oculto)", dudoso=pruebas, delegable=False))
    return salida


def regla_llaves(llaves, git_bytes, en_repo, raiz_rel) -> list:
    """Archivos de llaves y `.env`: solo su nombre, nunca su contenido."""
    salida = []
    for relativa, ignorado_por_gitignore in llaves:
        completo = (raiz_rel + relativa).encode("utf-8", "replace")
        if git_bytes is not None:
            rastreado = completo in git_bytes
            dato = ("git lo lleva (aparece en el índice de .git)" if rastreado else "no aparece en el índice de .git")
        else:
            rastreado = None
            dato = "no hay índice de git legible"
        if rastreado:
            nivel, inf = ALTA, ["Si la llave es real, está en el historial de git aunque la borres ahora: hay que revocarla y rotarla."]
        elif rastreado is None and not ignorado_por_gitignore:
            nivel, inf = MEDIA, ["Sin índice de git no sé si lo llevan; no está en .gitignore, así que un `git add .` lo incluiría."]
        elif not ignorado_por_gitignore:
            nivel, inf = MEDIA, ["No está versionado hoy, pero tampoco en .gitignore: un `git add .` lo incluiría."]
        else:
            nivel, inf = INFO, ["Está en el disco y el .gitignore lo ignora: bien, siempre que no se haya subido antes (no miro el historial)."]
        if nivel == INFO:
            continue
        salida.append(Hallazgo("archivo-llave", nivel, relativa, 1, "Archivo de llaves o .env dentro del proyecto",
                               [f"{relativa} existe; {dato}; {'lo ignora' if ignorado_por_gitignore else 'no lo ignora'} el .gitignore. No lo abrí."],
                               inf, "(contenido no leído)", delegable=False))
    return salida


# ------------------------------------------------------------------ regla 4: nonce / IV fijo o repetido

RE_NOMBRE_IV = re.compile(r"(?i)(?<![a-z])(?:iv|nonce)(?![a-z])|[a-z_](?:Iv|IV|Nonce)(?![a-z])|\bnonce")
RE_FIJO = re.compile(r"(?:[:=(]\s*[rb]?[\"'][^\"'\n]{4,}[\"'])|IV\.fromUtf8|IV\.fromBase64\s*\(\s*['\"]|Nonce\.fromUtf8|IV\.fromLength|"
                     r"\bUint8List\s*\(\s*\d+\s*\)|List(?:<int>)?\.filled\s*\(\s*\d+\s*,\s*\d+\s*\)|\bByteArray\s*\(\s*\d+\s*\)|"
                     r"new\s+byte\s*\[\s*\d+\s*\]|\bbytes\s*\(\s*\d+\s*\)|\bbytearray\s*\(\s*\d+\s*\)|b[\"']\\x00[\"']\s*\*|\[\s*0\s*\]\s*\*\s*\d+|"
                     r"byteArrayOf\s*\(\s*(?:0x?\w+\s*,?\s*){4,}|\bbyteArray\s*=\s*\[\s*(?:\d+\s*,\s*){4,}")
RE_IV_DE_LLAVE = re.compile(r"(?i)\b\w*(?:iv|nonce)\w*\s*[:=]\s*\w*(?:key|secret|password)\w*\s*(?:\[|\.sublist|\.copyOf|\.substring)")
RE_ALEATORIO = re.compile(r"fromSecureRandom|SecureRandom|Random\.secure|urandom|randomBytes|nextBytes|getRandomValues|\.fill\(|"
                          r"secrets\.|generateNonce|generateIv|\.generate\(|counter|increment", re.I)
RE_MODO_FUERTE = re.compile(r"GCM|CTR|ChaCha|Poly1305|AesGcm|XSalsa|SecretBox", re.I)


RE_DEF_FUNCION = re.compile(r"^\s*(?:@\w+\s+)*(?:(?:def|fun|function)\b|(?!(?:if|for|while|switch|catch|when|else|try|return|synchronized|with|new)\b)[\w<>\[\]?,. ]+\([^{};]*\)\s*"
                            r"(?:async\*?|suspend|throws[\w., ]*)?\s*(?:\{|=>)\s*$)")
RE_SEGURO_FUNCION = re.compile(r"SecureRandom|Random\.secure|\bsecrets\.|urandom|SystemRandom|getRandomValues|randomBytes|token_bytes|"
                               r"generateNonce|generateIv|RandomSource", re.I)
RE_RESERVA = re.compile(r"\bUint8List\s*\(\s*\d+\s*\)|\bByteArray\s*\(\s*\d+\s*\)|new\s+byte\s*\[\s*\d+\s*\]|\bbytearray\s*\(\s*\d+\s*\)")
RE_LITERAL = re.compile(r"[:=(]\s*[rb]?[\"'][^\"'\n]{4,}[\"']|fromUtf8|fromBase64\s*\(\s*['\"]|List(?:<int>)?\.filled|\[\s*0\s*\]\s*\*|"
                        r"b[\"']\\x00|byteArrayOf|\bbytes\s*\(\s*\d+\s*\)|\bbyteArray\s*=\s*\[")


def _sangria(linea: str) -> int:
    return len(linea.expandtabs(4)) - len(linea.expandtabs(4).lstrip())


def alcance_funcion(arch: Archivo, i: int, tope: int = 120) -> str:
    """Texto de la función que contiene la línea i (de su definición a su cierre, por sangría); si no la encuentro, una ventana corta."""
    ind = _sangria(arch.lineas[i]) if arch.lineas[i].strip() else 0
    inicio = None
    for j in range(i, max(-1, i - tope), -1):
        l = arch.lineas[j]
        if l.strip() and (_sangria(l) < ind or j == i) and RE_DEF_FUNCION.match(l):
            inicio = j
            break
    if inicio is None:
        return arch.ventana(i, 15, 15)
    base = _sangria(arch.lineas[inicio])
    fin = min(len(arch.lineas) - 1, inicio + tope)
    for k in range(inicio + 1, min(len(arch.lineas), inicio + tope + 1)):
        l = arch.lineas[k]
        if l.strip() and _sangria(l) <= base:
            fin = k if l.lstrip().startswith(("}", ")")) else k - 1
            break
    return "\n".join(arch.lineas[inicio:fin + 1])


def _azar_cerca(linea: str, ventana: str) -> bool:
    """Azar o contador junto al IV/nonce, pero tocando ESA variable: un generador seguro que llena la sal o la llave de al lado no cuenta."""
    m = re.search(r"(\w+)\s*(?::\s*[\w<>\[\]?]+\s*)?=", linea)
    if not m:
        return bool(RE_ALEATORIO.search(ventana))
    nombre = re.compile(rf"\b{re.escape(m.group(1))}\b")
    return any(RE_ALEATORIO.search(l) and nombre.search(l) for l in ventana.splitlines()) or bool(RE_ALEATORIO.search(linea))


def _llenado_con_azar(linea: str, funcion: str) -> bool:
    """¿La variable que reserva espacio en `linea` la llena un generador seguro dentro de la misma función? Hace falta que el generador
    toque ESA variable (nextBytes(iv), iv = …secure…): uno que llena la llave o la sal no cuenta."""
    m = re.search(r"(\w+)\s*(?::\s*[\w<>\[\]?]+\s*)?=", linea)
    if not m or not RE_SEGURO_FUNCION.search(funcion):
        return False
    nombre = re.escape(m.group(1))
    for l in funcion.splitlines():
        if l.strip() == linea.strip() or not re.search(rf"\b{nombre}\b", l):
            continue
        if RE_SEGURO_FUNCION.search(l) or re.search(r"\.(?:nextBytes|nextInt|getRandomValues|setAll|fill\w*)\s*\(|\bnextInt\s*\(", l):
            return True
    return False


RE_CLAVE_LEIDA = re.compile(r"(?:\.\s*(?:get\w*|opt\w*|remove|pop|containsKey|has)\s*\(|\[)\s*[\"'][^\"'\n]{0,40}[\"']")
RE_NOMBRE_CLAVE = re.compile(r"[\"'][A-Za-z_]{0,16}(?:nonce|iv|vector)[A-Za-z_]{0,16}[\"']", re.I)
RE_NOMBRE_LECTOR = re.compile(r"(?i)^(?:from[A-Z_]\w*|fromJson|fromMap|fromBytes|deseri\w*|parse\w*|decode\w*|decrypt\w*|descifr\w*|unwrap\w*|"
                              r"unpack\w*)$")
RE_CIFRA = re.compile(r"(?i)(?<![a-z])(?:encrypt|cifrar|cifra|seal)\w*")
RE_LECTURA_ENVOLTURA = re.compile(r"sublist|getRange|copyOfRange|copyOf\s*\(|setRange|copyInto|arraycopy|readFully|\.read\w*\s*\(|b64decode|"
                                  r"base64Decode|base64\.decode|Base64\.decode|fromBase64|hex\.decode|unhexlify|fromhex|jsonDecode|"
                                  r"\[\s*[\"']\w*(?:nonce|iv)\w*[\"']\s*\]", re.I)
RE_LLAMADA = re.compile(r"(\w{1,60})\s*\(")
RE_NOMBRE_RELLENO = re.compile(r"(?i)random|rand|bytes|fill|llen|nonce|iv\b|gen|secure|azar|nuevo|new")
RE_AZAR_FLOJO = re.compile(r"(?<![\w.])(?:new\s+)?(?:(?:math|random|java\.util|kotlin\.random)\.)?Random\s*\(|\bRandom\.(?:Default|Companion)\b|"
                           r"(?<![\w.])random(?![\w.(])|(?<![\w.])Random(?![\w.(])")
RE_PARAM_AZAR = re.compile(r"(?i)\b\w*(?:rng|prng|random|rand|generator)\w*\b")
PALABRAS_NO_NOMBRE = {"if", "for", "while", "switch", "catch", "when", "return", "synchronized", "with", "new", "super", "this", "assert"}


def _nombre_def(linea: str):
    m = re.search(r"\b(?:def|fun)\s+(?:<[^>]{0,40}>\s*)?(?:\w{1,40}\.)?(\w{1,60})\s*\(", linea) or re.search(r"(\w{1,60})\s*\(", linea)
    return m.group(1) if m and m.group(1) not in PALABRAS_NO_NOMBRE else None


def _argumentos(texto: str, pos: int) -> str:
    prof, j = 1, pos
    while j < len(texto) and prof:
        prof += (texto[j] == "(") - (texto[j] == ")")
        j += 1
    return texto[pos:j - 1] if not prof else texto[pos:]


def indexar_azar(archivos: list, ctx: Contexto):
    """Funciones auxiliares de azar del proyecto (fuera de las pruebas): las que usan un generador seguro y las que aceptan un generador
    como parámetro (rng, random…). Se cruzan luego con quien las llama."""
    for arch in archivos:
        if _en_pruebas(arch.relativa) or not any(re.search(r"(?i)random|urandom|secrets|\brng\b", l) for l in arch.lineas if len(l) <= 600):
            continue
        for i, l in enumerate(arch.lineas):
            if len(l) > 300 or "(" not in l or _es_comentario(l) or not RE_DEF_FUNCION.match(l):
                continue
            nombre = _nombre_def(l)
            if not nombre:
                continue
            params = l[l.find("(") + 1:l.rfind(")")] if ")" in l else l[l.find("(") + 1:]
            param, seguro = bool(RE_PARAM_AZAR.search(params)), bool(RE_SEGURO_FUNCION.search(alcance_funcion(arch, i)))
            if not (param or seguro):
                continue
            previo = ctx.aux_azar.get(nombre, {"param": False, "seguro": False, "exige": False})
            ctx.aux_azar[nombre] = {"param": previo["param"] or param, "seguro": previo["seguro"] or seguro,
                                    "exige": previo["exige"] or bool(re.search(r"\bSecureRandom\s+\w+|\w+\s*:\s*SecureRandom\b(?!\s*\()", params))}


def _generador_no_seguro(args: str, funcion, arch: Archivo) -> bool:
    """¿El generador que se pasa en `args` es PROBABLEMENTE no seguro (Random(), Random(42), una variable asignada así)? Uno seguro, uno
    que no veo de dónde sale (un parámetro) o uno ambiguo no cuentan."""
    if RE_AZAR_FLOJO.search(args):
        return not RE_SEGURO_FUNCION.search(args)
    if RE_SEGURO_FUNCION.search(args):
        return False
    texto_fn = funcion() if callable(funcion) else funcion
    for nombre in dict.fromkeys(re.findall(r"[A-Za-z_]\w{0,40}", args)).keys():
        if nombre in PALABRAS_NO_NOMBRE:
            continue
        asign = re.compile(rf"\b{re.escape(nombre)}\b\s*(?::\s*[\w<>?.]{{1,30}}\s*)?=(?!=)\s*(.{{0,120}})")
        lineas_fn = texto_fn.splitlines()
        if lineas_fn and RE_DEF_FUNCION.match(lineas_fn[0]) and re.search(rf"\b{re.escape(nombre)}\b", lineas_fn[0]):
            continue                                    # es un parámetro de quien llama: no sé qué le pasan
        for fuente_lineas in (lineas_fn, [x for x in arch.lineas if len(x) <= 400]):        # primero lo local, luego el archivo
            flojo = seguro = False
            for l in fuente_lineas:
                m = asign.search(l)
                if m:
                    seguro |= bool(RE_SEGURO_FUNCION.search(m.group(1)))
                    flojo |= bool(RE_AZAR_FLOJO.search(m.group(1))) and not RE_SEGURO_FUNCION.search(m.group(1))
            if flojo or seguro:
                if flojo and not seguro:
                    return True
                break
    return False


def _llenado_por_auxiliar(linea: str, funcion: str, ctx: Contexto, arch: Archivo) -> bool:
    """¿La variable del IV/nonce la llena una función auxiliar del proyecto que usa un generador seguro (randomBytes(n, rng), rellenar(nonce))?
    Si la auxiliar acepta un generador y aquí se le pasa uno no seguro, no cuenta."""
    m = re.search(r"(\w+)\s*(?::\s*[\w<>\[\]?]+\s*)?=", linea)
    if not m or not ctx.aux_azar:
        return False
    v = re.escape(m.group(1))
    nombre = re.compile(rf"\b{v}\b")
    asigna = re.compile(rf"\b{v}\b\s*(?::\s*[\w<>\[\]?]+\s*)?=(?!=)")
    for l in funcion.splitlines():
        if len(l) > 600 or not nombre.search(l):
            continue
        for llamada in RE_LLAMADA.finditer(l):
            aux = ctx.aux_azar.get(llamada.group(1))
            if not aux:
                continue
            # la auxiliar debe DEVOLVER o LLENAR ese valor: «iv = azar(...)» o una llamada cuyo nombre es de azar/relleno; encrypt(key, iv, d) no basta
            if not (RE_NOMBRE_RELLENO.search(llamada.group(1)) or (asigna.search(l) and asigna.search(l).end() <= llamada.start())):
                continue
            if aux["param"] and _generador_no_seguro(_argumentos(l, llamada.end()), funcion, arch):
                continue
            return True
    return False


def _es_lector(funcion: str) -> bool:
    primera = funcion.splitlines()[0] if funcion else ""
    nombre = _nombre_def(primera) if RE_DEF_FUNCION.match(primera) or re.match(r"\s*(?:def|fun)\b", primera) else None
    return bool(nombre and RE_NOMBRE_LECTOR.match(nombre) and not RE_CIFRA.search(funcion))     # un «open…» que cifra no lee nada


def _leido_de_envoltura(linea: str, funcion: str) -> bool:
    """El IV/nonce se LEE de una envoltura guardada (fromJson/decode/parse…) para descifrar: no es un valor fijo."""
    if _es_lector(funcion):
        return True
    m = re.search(r"(\w+)\s*(?::\s*[\w<>\[\]?]+\s*)?=", linea)
    if not m:
        return False
    nombre = re.compile(rf"\b{re.escape(m.group(1))}\b")
    v = re.escape(m.group(1))
    # la variable debe ser el DESTINO de la lectura (iv = decode(...), iv.setRange(0, 12, datos.sublist…), arraycopy(origen, 0, iv…), readFully(iv)), no el origen
    destino = re.compile(rf"^\s*(?:final\s+|val\s+|var\s+|[\w<>\[\]]+\s+)?{v}(?:\[[^\]]*\])?\s*=[^=]|\b{v}\.(?:setRange|setAll|addAll)\s*\(|"
                         rf"arraycopy\s*\([^,]+,[^,]+,\s*{v}\s*,|\.copyInto\s*\(\s*{v}\b|(?:readFully|\.read)\s*\(\s*{v}\b")
    return any(destino.search(l) and RE_LECTURA_ENVOLTURA.search(l) and not RE_LITERAL.search(l)
               for l in funcion.splitlines() if len(l) <= 600)


def regla_nonce(arch: Archivo, ctx: Contexto):
    salida = []
    for i, linea in enumerate(arch.lineas):
        if _es_comentario(linea) or _es_importacion(linea) or not RE_NOMBRE_IV.search(linea):
            continue
        valor = RE_NOMBRE_CLAVE.sub('""', RE_CLAVE_LEIDA.sub('("")', linea))    # el nombre de una clave que se lee ("nonce") no es el valor
        de_llave = bool(RE_IV_DE_LLAVE.search(linea))
        if not (RE_FIJO.search(valor) or de_llave):
            continue
        if not de_llave and _azar_cerca(linea, arch.ventana(i, 1, 6)):
            continue                                    # se rellena con azar o cambia en cada mensaje
        if not de_llave and RE_RESERVA.search(valor) and not RE_LITERAL.search(valor):
            funcion = alcance_funcion(arch, i)
            if (_llenado_con_azar(linea, funcion)          # un generador seguro de la misma función lo llena (aunque se guarde junto al cifrado)
                    or _llenado_por_auxiliar(linea, funcion, ctx, arch)      # o una auxiliar del proyecto con generador seguro
                    or _leido_de_envoltura(linea, funcion)):                 # o se lee de una envoltura guardada para descifrar
                continue
        elif (not de_llave and not RE_LITERAL.search(valor) and "fromLength" not in valor
              and _es_lector(alcance_funcion(arch, i))):
            continue
        modo_fuerte = bool(RE_MODO_FUERTE.search(arch.ventana(i, 15, 15)))
        nivel = ALTA if (modo_fuerte or de_llave) else MEDIA
        if _en_pruebas(arch.relativa):
            nivel = BAJA
        salida.append(Hallazgo(
            "nonce", nivel, arch.relativa, i + 1, "Nonce/IV fijo o derivado de la llave",
            [f"El IV o nonce se fija con un valor escrito{' o sacado de la propia llave' if de_llave else ''} en {arch.relativa}:{i + 1}; "
             f"no vi que se rellene con azar ni cambie por mensaje."]
            + (["Cerca hay un modo que exige nonce único (GCM/CTR/ChaCha)."] if modo_fuerte else []),
            ["Repetir nonce con la misma llave en GCM/CTR/ChaCha revela el texto y permite falsificar; en CBC un IV fijo delata prefijos iguales."
             + (" Aquí el modo parece de los graves." if modo_fuerte else " No vi el modo: puede ser CBC (grave menor)."),
             "Si el valor se reemplaza en otra parte (no lo veo) este hallazgo sería falso."],
            _recorte(linea), dudoso=not modo_fuerte and not de_llave))
    return salida


def regla_generador(arch: Archivo, ctx: Contexto):
    """Una auxiliar de azar que acepta un generador (randomBytes(n, rng)) y, fuera de las pruebas, se llama con uno no seguro (Random(), Random(42))."""
    if not ctx.aux_azar or _en_pruebas(arch.relativa):
        return []
    salida = []
    for i, linea in enumerate(arch.lineas):
        if len(linea) > 600 or "(" not in linea or _es_comentario(linea) or _es_importacion(linea):
            continue
        if re.match(r"\s*(?:async\s+)?(?:def|fun)\b", linea) or RE_DEF_FUNCION.match(linea):
            continue
        for m in RE_LLAMADA.finditer(linea):
            aux = ctx.aux_azar.get(m.group(1))
            if not aux or not aux["param"] or aux["exige"]:
                continue
            if not (re.search(r"(?i)bytes|nonce|iv|salt|token|key", m.group(1)) or RE_NOMBRE_IV.search(linea)):
                continue
            if _generador_no_seguro(_argumentos(linea, m.end()), lambda: alcance_funcion(arch, i), arch):
                modo_fuerte = bool(RE_MODO_FUERTE.search(arch.ventana(i, 15, 15)))
                salida.append(Hallazgo(
                    "generador", ALTA if modo_fuerte else MEDIA, arch.relativa, i + 1, "Nonce/IV/clave con un generador no seguro",
                    [f"{m.group(1)}(…) acepta un generador y en {arch.relativa}:{i + 1} se le pasa uno no seguro (Random normal, no Random.secure/SecureRandom)."],
                    ["Un generador no seguro es predecible: nonces, IV o llaves salidos de él se pueden adivinar o repetir.",
                     "Si ese valor no es secreto ni exige unicidad, sería un falso positivo."], _recorte(linea), dudoso=False))
                break
    return salida


# ------------------------------------------------------------------ regla 5: servidor local sin token y comparación no constante

RE_SERVIDOR = {
    "dart": re.compile(r"HttpServer\.bind|HttpServer\.bindSecure|shelf_io\.serve|\bserve\s*\(\s*\w+\s*,\s*['\"\w.]"),
    "kotlin": re.compile(r"ServerSocket\s*\(|HttpServer\.create|NanoHTTPD|embeddedServer\s*\(|\bServer\s*\(\s*\d+"),
    "java": re.compile(r"ServerSocket\s*\(|HttpServer\.create|NanoHTTPD|SpringApplication\.run|new\s+Server\s*\(\s*\d+"),
    "python": re.compile(r"(?<![\w.])(?:Threading)?HTTPServer\s*\(|socketserver\.\w*Server\s*\(|\bFlask\s*\(|\.run\s*\(\s*host\s*=|uvicorn\.run|"
                         r"FastAPI\s*\(|web\.run_app|aiohttp\.web"),
}
RE_ABIERTO = re.compile(r"0\.0\.0\.0|anyIPv4|anyIPv6|InetAddress\.anyIPv|\"::\"|'::'|InetSocketAddress\s*\(\s*\d+\s*\)|host\s*=\s*['\"]{2}")
RE_AUTENTICACION = re.compile(r"(?i)authorization|bearer|x-[\w-]*(?:token|key|auth)|api[_-]?key|hmac|auth_token|access_token|\btoken\b|"
                              r"checkToken|verify_token|session_secret|login_required|flask_login|flask_jwt|jwt_required|HTTPBasicAuth|PreAuthorize|passport|express-session")
RE_COMPARA = re.compile(r"(?i)(?:\b\w*(?:token|secret|signature|hmac|digest|apikey|api_key|authkey|password|passwd)\w*)\s*(?:==|!=|===|!==)\s*(?!null\b|None\b|nil\b|['\"]{2}|\"\"|''|0\b)"
                        r"|(?:==|!=)\s*\w*(?:token|secret|signature|hmac|digest)\w*(?!\s*(?:null|None))"
                        r"|\b\w*(?:token|secret|signature|hmac|digest|apikey|password)\w*\.equals\s*\(|\.equals\s*\(\s*\w*(?:token|secret|signature|hmac|digest)")
RE_CONSTANTE = re.compile(r"compare_digest|MessageDigest\.isEqual|constantTime\w*|timingSafe\w*|secure_compare|\bisEqual\b.*Digest|fixedTimeEquals", re.I)
RE_COMPARA_NO = re.compile(r"(?i)\b(?:len|length|size)\b|\bis\s+(?:not\s+)?None|isEmpty|isBlank|\.length|null\s*(?:==|!=)|(?:==|!=)\s*(?:null|None)|"
                           r"token(?:type|s|izer)\w*\s*(?:==|!=)|\btype\b|\.kind\b|(?:==|!=)\s*(?:TokenType|Token\.)")


def regla_servidor(arch: Archivo, ctx: Contexto):
    salida = []
    texto = "\n".join(arch.lineas)
    tiene_autenticacion = bool(RE_AUTENTICACION.search("\n".join(l for l in arch.lineas if not _es_comentario(l))))
    for i, linea in enumerate(arch.lineas):
        if _es_comentario(linea) or _es_importacion(linea):
            continue
        if RE_SERVIDOR[arch.lenguaje].search(linea) and not tiene_autenticacion:
            abierto = bool(RE_ABIERTO.search(arch.ventana(i, 1, 3)))
            nivel = ALTA if abierto else MEDIA
            if _en_pruebas(arch.relativa):
                nivel = BAJA
            salida.append(Hallazgo(
                "servidor", nivel, arch.relativa, i + 1, "Servidor local sin token ni firma",
                [f"Se abre un servidor en {arch.relativa}:{i + 1} y en ese archivo no vi Authorization, Bearer, token, clave ni HMAC."]
                + (["Escucha en todas las interfaces (0.0.0.0/any)."] if abierto else ["Parece escuchar solo en loopback (no lo verifiqué)."]),
                ["Cualquier programa del equipo (o la red, si es 0.0.0.0) puede llamarlo; una página web también, por DNS rebinding.",
                 "La autenticación podría estar en otro archivo o en un proxy que no veo."], _recorte(linea), dudoso=True))
        if RE_COMPARA.search(linea) and not RE_CONSTANTE.search(linea) and not RE_COMPARA_NO.search(linea):
            nivel = BAJA if _en_pruebas(arch.relativa) else MEDIA
            salida.append(Hallazgo(
                "comparacion", nivel, arch.relativa, i + 1, "Token o firma comparado con == (no es en tiempo constante)",
                [f"En {arch.relativa}:{i + 1} un token/secreto/firma se compara con == o equals y la línea no usa una comparación de tiempo constante."],
                ["`==` se detiene en el primer byte distinto: quien puede medir tiempos puede ir adivinando el valor byte a byte. Usa "
                 + {"dart": "una comparación que recorra todo (p. ej. package:crypto no la trae: escríbela con XOR acumulado)",
                    "kotlin": "MessageDigest.isEqual", "java": "MessageDigest.isEqual", "python": "hmac.compare_digest"}[arch.lenguaje] + ".",
                 "Si no se comparan secretos reales (p. ej. es el tipo del token), es falso positivo."], _recorte(linea), dudoso=True))
    return salida


# ------------------------------------------------------------------ regla 6: restaurar copias sin fecha ni versión

RE_RESTAURAR = re.compile(r"(?i)\b(\w{0,40}?(?:restore|restaur|importBackup|import_backup|loadBackup|load_backup|fromBackup|importVault|import_vault|"
                          r"import\w{0,12}(?:copia|backup|respaldo|snapshot|vault))\w{0,40})\s*\(")
RE_VERSION = re.compile(r"(?i)\bversion\w*|schema\w*|format\w*|\bmagic\b|migrat\w*|\bvers\b")
RE_FECHA = re.compile(r"(?i)created_?at|timestamp|\bts\b|\bfecha\b|\bdate\w*|\bepoch|\bgeneration\b|\bcounter\b|monoton|rollback|issued")
RE_ORIGEN_COPIA = re.compile(r"(?i)backup|copia|respaldo|snapshot|\.bak\b|\bdump\b|\barchive\b|\bvault\w*\.|b[oó]veda")
RE_LEE_COPIA = re.compile(r"readAs(?:Bytes|String|Lines)\w*|readBytes|readText|read_bytes|read_text|\bopen\s*\(|FileInputStream|\bFile\s*\(|"
                          r"jsonDecode|json\.load|JSON\.parse|ZipFile|ZipInputStream|ObjectInputStream|unzip|extractall|"
                          r"openInputStream|\.read\s*\(|decrypt\w*\s*\(|\bunpack\w*\s*\(|"
                          r"(?<![A-Za-z])(?:download|fetch|pull|retrieve|descargar|obtener)\w*\s*\(|getObject|bodyBytes|readAllBytes|"
                          r"\.get(?:Snapshot|Backup|Copia)\w{0,30}\s*\(")
# La escritura puede ser abrir/instalar la copia descargada: «vault.open(snapshot)», «installSnapshot(snap)», «replaceVault(copia)».
RE_ESCRIBE_COPIA = re.compile(r"writeAs\w+|\.write\w*\s*\(|write_bytes|write_text|\.copy\w*\s*\(|copyTo|copyfile|shutil\.|os\.replace|"
                              r"\.rename\w*\s*\(|Files\.(?:move|copy|write)|FileOutputStream|insert\w*\s*\(|putAll|saveAll|\.commit\s*\(|"
                              r"(?<![A-Za-z])install\w*\s*\(|overwrite|extractall|persist\w*\s*\(|\.store\w*\s*\(|"
                              r"(?<![A-Za-z])(?:save|guardar|apply|aplicar|escribir)\w*\s*\(|setItem|executeBatch|writeTo|"
                              r"(?i:(?<![a-z])(?:open|unlock|mount|attach|load|replace|swap|adopt|import|abrir|reemplazar)\w*\s*\([^)\n]{0,80}(?:snap|backup|copia|respaldo)\w*|"
                              r"(?<![a-z])\w{0,30}(?:open|replace|swap|adopt|mount)\w{0,30}(?:vault|snapshot|backup|copia|respaldo|database|boveda)\w{0,30}\s*\()")
RE_OPERADOR_CMP = re.compile(r"\s(?:<=|>=|===|!==|==|!=|<|>)\s|\.(?:isBefore|isAfter|compareTo|compare)\w*\s*\(|(?<![A-Za-z])compare\w*\s*\(")
RE_COMPARADOR = re.compile(r"(?i)(?<![a-z])is_?(?:Newer|Older|Stale|Outdated)\w*|(?<![a-z])(?:newer|older|stale|outdated|downgrade|monoton\w*|supersed\w*)(?![a-z])|"
                           r"m[aá]s_?(?:nueva|vieja|antigua)|\bantigu\w*|\bobsolet\w*")
RE_VALIDA_VERSION = re.compile(r"(?i)(?<![a-z])\w{0,30}(?:check|valid|verif|ensure|assert|require|comprob)\w{0,30}(?:version|schema|format)\w{0,30}\s*\(")
RE_VALIDA_FECHA = re.compile(r"(?i)(?<![a-z])\w{0,30}(?:check|valid|verif|ensure|assert|require|comprob)\w{0,30}(?:date|fecha|time|stamp|generation|counter|fresh|nueva)\w{0,30}\s*\(")


def _comprobaciones(cuerpo: str):
    """(versión comparada, fecha/contador/generación comparado) con lo local. Mencionar «version» o «DateTime» no es comparar: hace falta
    un operador de comparación o una función que compare/valide sobre la misma línea."""
    version = fecha = False
    for l in cuerpo.splitlines():
        if len(l) > 400 or _es_comentario(l) or re.match(r"\s*(?:for|while)\b", l) or re.match(r"(?i)\s*(?:print|log\w*|debugPrint|Log\.\w+)\b", l):
            continue
        if RE_COMPARADOR.search(re.sub(r"\"[^\"\n]*\"|'[^'\n]*'", '""', l)):    # lo que dice un texto no es una comparación
            return True, True
        l = re.sub(r"(?:!=|==)\s*(?:null|None|nil)\b|\b(?:null|None|nil)\s*(?:!=|==)|\bis\s+(?:not\s+)?None\b", "", l)       # comprobar nulos no compara con lo local
        if RE_OPERADOR_CMP.search(l) and not re.search(r"\.length\b|\.size\b|\blen\s*\(|\.count\b", l):
            version |= bool(RE_VERSION.search(l))
            fecha |= bool(RE_FECHA.search(l))
        version |= bool(RE_VALIDA_VERSION.search(l))
        fecha |= bool(RE_VALIDA_FECHA.search(l))
    return version, fecha


def regla_restaurar(arch: Archivo, ctx: Contexto):
    """Solo si la función de verdad restaura: lee una copia (copia/backup/snapshot…) y la escribe o instala. Una palabra suelta
    (un limitador de intentos, una pantalla, una API de plataforma que se llama «restore…») no basta."""
    salida = []
    for i, linea in enumerate(arch.lineas):
        if _es_comentario(linea) or _es_importacion(linea):
            continue
        if len(linea) > 400 or not re.search(r"(?i)restor|restaur|import|backup", linea):
            continue                                                   # prefiltro barato; una definición normal es corta
        m = RE_RESTAURAR.search(linea)
        if not m:
            continue
        if not re.match(r"\s*(?:@\w+\s+)*(?:def|fun|void|Future|bool|String|public|private|static|async|override|suspend|\w+(?:<[\w<>, ?]+>)?\s+\w+\s*\()", linea):
            continue                                                   # una llamada, no la definición
        cuerpo = alcance_funcion(arch, i)
        origen = m.group(1) + "\n" + cuerpo
        if not (RE_ORIGEN_COPIA.search(origen) and RE_LEE_COPIA.search(cuerpo) and RE_ESCRIBE_COPIA.search(cuerpo)):
            continue
        version, fecha = _comprobaciones(cuerpo)
        if version and fecha:
            continue
        nivel = MEDIA if not version and not fecha else BAJA
        falta = "ni versión ni fecha" if nivel == MEDIA else ("versión" if not version else "fecha")
        salida.append(Hallazgo(
            "restaurar", BAJA if _en_pruebas(arch.relativa) else nivel, arch.relativa, i + 1, f"Restaura copias sin comprobar {falta}",
            [f"La función de {arch.relativa}:{i + 1} lee o descarga una copia y la escribe, abre o instala, y en su cuerpo no vi que compare {falta} con lo local."],
            ["Sin versión o fecha se puede restaurar una copia vieja (revertir un cambio de PIN, de parámetros del KDF o de datos borrados) "
             "o una de otro formato sin notarlo.", "La comprobación podría estar en quien la llama; no la vi."], _recorte(linea), dudoso=True))
    return salida


# ------------------------------------------------------------------ orquestación

REGLAS_POR_ARCHIVO = (("random", regla_random), ("nonce", regla_nonce), ("secreto", regla_secretos),
                      ("servidor/comparación", regla_servidor), ("restaurar", regla_restaurar), ("generador", regla_generador))


def _juntar(grupo: list) -> Hallazgo:
    grupo = sorted(grupo, key=lambda h: (ORDEN.get(h.nivel, 9), h.archivo, h.linea))
    primero = grupo[0]
    lugares = list(dict.fromkeys(l for h in grupo for l in h.lugares))
    if len(grupo) == 1:
        return primero
    primero.lugares = sorted(lugares)
    primero.nivel = min((h.nivel for h in grupo), key=lambda n: ORDEN.get(n, 9))
    primero.dudoso = all(h.dudoso for h in grupo)
    primero.delegable = all(h.delegable for h in grupo)
    primero.datos = primero.datos + [f"La misma causa se repite en {len(primero.lugares)} sitios (cuento una sola vez)."]
    return primero


def agrupar(hallazgos: list) -> list:
    """Junta las repeticiones de una misma causa: (1) misma regla en el mismo archivo; (2) el mismo KDF con los mismos datos, o la
    misma línea de código copiada, en varios archivos. Las llaves y los secretos de archivos distintos nunca se juntan."""
    def por_clave(lista, clave):
        grupos = {}
        for h in lista:
            grupos.setdefault(clave(h), []).append(h)
        return [_juntar(g) for g in grupos.values()]

    paso1 = por_clave(hallazgos, lambda h: (h.regla, h.archivo, h.linea) if h.regla in ("kdf", "archivo-llave", "dependencia-vulnerable") else (h.regla, h.archivo))
    return por_clave(paso1, lambda h: (h.regla, h.titulo, h.datos[0]) if h.regla == "kdf" else (
        (h.regla, re.sub(r"\W+", "", h.fragmento)) if h.regla in ("random", "nonce", "comparacion") and h.fragmento else (
            (h.regla, h.titulo) if h.regla == "restaurar" else (id(h),))))


def leer(ruta: Path):
    try:
        with open(ruta, "rb") as f:
            crudo = f.read(MAX_ARCHIVO + 1)
    except OSError:
        return None, None
    if len(crudo) > MAX_ARCHIVO or b"\x00" in crudo[:4096]:
        return None, None
    return crudo.decode("utf-8", "replace"), crudo


def analizar(carpeta: Path) -> Resultado:
    carpeta = Path(carpeta)
    r = Resultado(carpeta=carpeta.name)
    codigo, llaves, avisos = recorrer(carpeta)
    r.no_visto += avisos
    ctx = Contexto()
    huella = hashlib.sha256()
    archivos = []
    for ruta, relativa in codigo:
        texto, crudo = leer(ruta)
        if texto is None:
            r.no_visto.append(f"{relativa}: no se pudo leer o parece binario")
            continue
        huella.update(relativa.encode() + b"\0" + hashlib.sha256(crudo).digest())
        lineas = texto.splitlines()
        if any(len(x) > MAX_LINEA for x in lineas):
            r.no_visto.append(f"{relativa}: hay líneas de más de {MAX_LINEA} caracteres; las recorté para el análisis")
            lineas = [x[:MAX_LINEA] for x in lineas]
        arch = Archivo(relativa, lenguaje_de(ruta), lineas)
        r.lineas[relativa] = lineas
        r.archivos[arch.lenguaje] = r.archivos.get(arch.lenguaje, 0) + 1
        archivos.append(arch)
        if not _en_pruebas(relativa) and arch.lenguaje in LENGUAJES_BASE:     # lo que se prueba en tests no cuenta como evidencia
            _evidencia(arch, ctx)
            regla_kdf(arch, ctx)
    indexar_azar([a for a in archivos if a.lenguaje in LENGUAJES_BASE], ctx)
    from core.x2.lab import estandares
    for arch in archivos:
        if arch.lenguaje in LENGUAJES_BASE:
            for nombre, regla in REGLAS_POR_ARCHIVO:
                r.reglas_vistas[nombre] = r.reglas_vistas.get(nombre, 0) + 1
                try:
                    r.hallazgos += regla(arch, ctx)
                except (re.error, IndexError, ValueError, RecursionError) as error:
                    r.no_visto.append(f"{arch.relativa}: la regla {nombre} falló ({type(error).__name__})")
        try:
            r.hallazgos += estandares.revisar(arch, ctx)
        except (re.error, IndexError, ValueError, RecursionError) as error:
            r.no_visto.append(f"{arch.relativa}: las reglas por estándar fallaron ({type(error).__name__})")
    r.reglas_vistas["kdf"] = len(ctx.kdfs)
    r.hardware = estado_hardware(ctx)
    r.hallazgos += cerrar_kdf(ctx)
    raiz_git = _git_raiz(carpeta)
    git_bytes = _rastreados(raiz_git) if raiz_git else None
    prefijo = ""
    if raiz_git:
        try:
            prefijo = carpeta.resolve().relative_to(raiz_git).as_posix()
            prefijo = prefijo + "/" if prefijo != "." else ""
        except ValueError:
            prefijo = ""
    r.hallazgos += regla_llaves(llaves, git_bytes, raiz_git is not None, prefijo)
    r.reglas_vistas["archivo-llave"] = len(llaves)
    r.hallazgos += estandares.cerrar(ctx, r)
    r.hallazgos = estandares.quitar_duplicados(r.hallazgos)
    estandares.anotar(r.hallazgos)
    r.senales = len(r.hallazgos)
    for h in r.hallazgos:
        h.lugares = h.lugares or [f"{h.archivo}:{h.linea}"]
    de_prueba = [h for h in r.hallazgos if _en_pruebas(h.archivo)]
    for h in de_prueba:
        h.nivel = INFO
    r.pruebas = de_prueba
    r.hallazgos = agrupar([h for h in r.hallazgos if not _en_pruebas(h.archivo)])
    estandares.completar(ctx, r)
    if not codigo:
        r.no_visto.append("No encontré archivos de código (.dart, .kt, .java, .py, .js, .ts) ni de configuración conocidos (o el .gitignore los deja fuera).")
    r.no_visto += ["No ejecuté ni importé nada. Las reglas leen texto: solo junto entre archivos constantes enteras, largo y teclado del PIN y la evidencia de Keystore; no sigo flujos de datos.",
                   "No miro el historial de git, solo el índice actual.",
                   "El .gitignore se interpreta de forma simplificada (último patrón gana; sin reglas globales del usuario)."]
    r.sha256 = huella.hexdigest()
    return r

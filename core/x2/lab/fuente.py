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

LENGUAJES = {".dart": "dart", ".kt": "kotlin", ".java": "java", ".py": "python"}
CARPETAS_FUERA = {".git", "node_modules", "build", ".dart_tool", ".gradle", ".idea", "__pycache__", ".venv", "venv", "env",
                  "data", "memory", "logs", ".pub-cache", ".mypy_cache", ".pytest_cache"}
MAX_ARCHIVO = 1024 * 1024
MAX_ARCHIVOS = 4000
MAX_LINEA = 2000
MAX_TOTAL = 64 * 1024 * 1024
MAX_INDICE_GIT = 64 * 1024 * 1024
LLAVES = ("*.key", "*.pem", "id_rsa*", "id_ed25519*", "id_ecdsa*", "id_dsa*", "*.jks", "*.keystore", "*.p12", "*.pfx",
          "key.properties", ".env", ".env.*")
CARPETAS_PRUEBA = {"test", "tests", "example", "examples", "fixtures", "androidtest", "sample", "samples"}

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


@dataclass
class Resultado:
    carpeta: str = ""
    hallazgos: list = field(default_factory=list)
    archivos: dict = field(default_factory=dict)       # lenguaje -> cuántos
    sha256: str = ""
    no_visto: list = field(default_factory=list)
    lineas: dict = field(default_factory=dict)         # archivo -> líneas leídas (para fragmentos sin releer el disco)
    reglas_vistas: dict = field(default_factory=dict)  # regla -> cuántas veces se evaluó (para decir qué se revisó)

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
    reglas_por_carpeta = {(): _reglas_gitignore(raiz, ())}
    total = 0
    for actual, dirs, archivos in os.walk(raiz, followlinks=False):
        rel_dir = Path(actual).relative_to(raiz).parts
        reglas = reglas_por_carpeta.get(rel_dir, [])
        dirs.sort()
        quedan = []
        for d in dirs:
            ruta = Path(actual) / d
            if d in CARPETAS_FUERA or _enlace(ruta) or ignorado(rel_dir + (d,), True, reglas):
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
            if ruta.suffix.lower() not in LENGUAJES or ignorado(rel_dir + (nombre,), False, reglas):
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


def _param(texto, nombres):
    m = re.search(r"\b(?:" + "|".join(nombres) + r")\b\s*[:=(]\s*" + EXPR, texto, re.I)
    return _numero(m.group(1)) if m else None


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
    return any(p.lower() in CARPETAS_PRUEBA for p in relativa.split("/")[:-1]) or relativa.lower().rsplit("/", 1)[-1].startswith(
        ("test_", "_test."))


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
    for i, linea in enumerate(arch.lineas):
        if _es_comentario(linea):
            continue
        for regex, lista in ((RE_KEYSTORE, ctx.keystore), (RE_STRONGBOX, ctx.strongbox), (RE_ENCLAVE, ctx.enclave),
                             (RE_ATADO, ctx.atado_a_usuario)):
            if regex.search(linea):
                lista.append((arch.relativa, i + 1, _recorte(linea)))
        if RE_CIFRADO.search(linea):
            ctx.usa_cifrado = True
        pin = RE_PIN_PALABRA.search(linea)
        ventana = arch.ventana(i, 3, 3)
        if pin or (RE_SOLO_DIGITOS.search(linea) and RE_PIN_PALABRA.search(ventana)):
            largos = [int(x) for m in RE_LARGO_REGEX.finditer(linea) for x in m.groups() if x]
            largos += [int(m.group(1)) for m in RE_LARGO_PIN.finditer(linea)]
            largos = [n for n in largos if 3 <= n <= 20]
            solo_digitos = bool(RE_SOLO_DIGITOS.search(ventana)) or bool(re.search(r"(?i)numeric|num[eé]ric|d[ií]gitos|digits", linea))
            if largos and solo_digitos:
                ctx.secretos.append((max(largos), 10, f"PIN numérico de {max(largos)} dígitos", arch.relativa, i + 1))
            elif largos and pin:
                ctx.secretos.append((max(largos), 10, f"PIN de {max(largos)} (se supone numérico: no vi el teclado)", arch.relativa, i + 1))
            elif solo_digitos and pin:
                ctx.secretos.append((None, 10, "PIN numérico (largo no visto)", arch.relativa, i + 1))
        m = RE_PASS_LARGO.search(linea)
        if m and re.search(r"(?i)pass|contrase", linea):
            ctx.secretos.append((int(m.group(1)), 62, f"contraseña de largo mínimo {m.group(1)} (alfabeto supuesto)",
                                 arch.relativa, i + 1))


# ------------------------------------------------------------------ regla 1: KDF

RE_KDF = re.compile(r"(?i)argon2|pbkdf2|scrypt")


def _kdf_de(arch: Archivo, i: int, tipo: str):
    """(parámetros dict, costo por intento en s de un núcleo) leídos de la ventana de líneas alrededor."""
    v = arch.ventana(i, 2, 10)
    p = {}
    if tipo == "argon2":
        mem = _param(v, ["memory", "memorySize", "memoryCost", "memory_cost", "m_cost", "withMemoryAsKB", "memoryKiB", "memory_kib", "memlimit"])
        pot = _param(v, ["withMemoryPowOfTwo", "memoryPowOfTwo", "memoryPowerOf2"])
        p["memoria_kib"] = mem if mem is not None else (2 ** pot if pot is not None else None)
        p["iteraciones"] = _param(v, ["iterations", "iterationCount", "time_cost", "timeCost", "t_cost", "withIterations", "passes"])
        p["paralelismo"] = _param(v, ["parallelism", "lanes", "withParallelism", "parallel"]) or 1
        if p["memoria_kib"] and p["iteraciones"]:
            return p, p["iteraciones"] * p["memoria_kib"] * S_POR_KIB_ARGON2
    elif tipo == "pbkdf2":
        it = _param(v, ["iterations", "iterationCount", "iteration_count", "rounds"])
        if it is None:
            m = (re.search(r"pbkdf2_hmac\(\s*['\"]\w+['\"]\s*,[^,]+,[^,]+,\s*" + EXPR, v)
                 or re.search(r"PBEKeySpec\([^,]+,[^,]+,\s*" + EXPR, v))
            it = _numero(m.group(1)) if m else None
        p["iteraciones"] = it
        if it:
            return p, it * S_POR_ITER_PBKDF2
    else:
        n = _param(v, ["n", "N", "cost", "cpuCost", "cpu_cost"])
        r = _param(v, ["r", "blockSize", "block_size"]) or 8
        pp = _param(v, ["p", "parallelization", "parallelism"]) or 1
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
        params, costo = _kdf_de(arch, i, tipo)
        ctx.kdfs.append((arch.relativa, i + 1, tipo, params, costo, _recorte(linea)))


def cerrar_kdf(ctx: Contexto) -> list:
    """Junta cada KDF con el secreto que protege y con la atadura al hardware, y estima el costo de probarlos todos offline."""
    salida = []
    fuerte = bool(ctx.strongbox or ctx.enclave)
    atado = bool(ctx.atado_a_usuario)
    secreto = None
    if ctx.secretos:
        # el más fácil de adivinar (menor espacio de búsqueda; sin largo, el mejor caso del defensor: 8 caracteres)
        secreto = min(ctx.secretos, key=lambda s: s[1] ** (s[0] or 8))
    for archivo, linea, tipo, params, costo, texto in ctx.kdfs:
        datos = [f"KDF {tipo} en el código, parámetros vistos: " + (", ".join(f"{k}={v}" for k, v in params.items() if v is not None) or "ninguno")]
        inf = [f"Referencia: {MINIMOS_OWASP[tipo]} (mínimos habituales de OWASP)."]
        nivel, dudoso, titulo = BAJA, False, f"KDF {tipo}: no pude leer sus parámetros"
        if costo is None:
            inf.append("Sin parámetros visibles (valores por defecto o constantes con nombre) no puedo estimar el costo.")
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
                    f"Costo por intento ≈ {costo * 1000:,.1f} ms en un núcleo; un atacante con ≈ {NUCLEOS[tipo]:,} núcleos equivalentes "
                    f"probaría todo el espacio offline en {_tiempo(segundos)}. Es una cuenta orientativa, no una medición.",
                    "Offline = alguien con la copia cifrada o el archivo de la bóveda; ese escenario existe si la copia sale del teléfono."]
            titulo = f"{tipo}: el secreto se prueba entero offline en {_tiempo(segundos)}"
            dudoso = not largo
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
        # La llave y el hardware
        misma_arch = any(e[0] == archivo for e in (ctx.strongbox or ctx.enclave) + ctx.atado_a_usuario)
        if fuerte and atado and misma_arch:
            datos.append(f"Hay StrongBox/Secure Enclave y atadura a la autenticación del usuario ({(ctx.strongbox or ctx.enclave)[0][0]}:{(ctx.strongbox or ctx.enclave)[0][1]}).")
            inf.append("Si la llave de verdad envuelve esta, probar secretos offline no basta; bajo la gravedad un nivel (no verifiqué el flujo).")
            nivel = {ALTA: MEDIA, MEDIA: BAJA}.get(nivel, nivel)
        elif fuerte and atado:
            datos.append("StrongBox/Enclave y atadura al usuario están en otros archivos que el KDF.")
            inf.append("No bajo la gravedad: no puedo comprobar que esa llave proteja esta bóveda.")
        elif fuerte:
            datos.append(f"StrongBox/Secure Enclave mencionado en {(ctx.strongbox or ctx.enclave)[0][0]}:{(ctx.strongbox or ctx.enclave)[0][1]}.")
            inf.append("No vi que la llave derivada dependa de él: puede estar guardada en hardware sin proteger la bóveda.")
        elif ctx.keystore:
            datos.append(f"Hay Keystore por software/TEE ({ctx.keystore[0][0]}:{ctx.keystore[0][1]}) pero sin StrongBox ni atadura a la autenticación del usuario.")
        else:
            datos.append("No hay Keystore, StrongBox ni Secure Enclave en la fuente: la llave se deriva solo de lo que sabe el usuario.")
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
    r"(?i)(?P<n>[\w.]*(?:api[_-]?key|secret|passw(?:or)?d|passwd|token|private[_-]?key|aes[_-]?key|encryption[_-]?key|master[_-]?key)[\w]*)"
    r"\s*[:=]\s*[rb]?(?P<c>[\"'])(?P<v>[^\"'\n]{8,})(?P=c)")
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
            m = RE_SECRETO_NOMBRE.search(linea)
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


def regla_nonce(arch: Archivo, ctx: Contexto):
    salida = []
    for i, linea in enumerate(arch.lineas):
        if _es_comentario(linea) or _es_importacion(linea) or not RE_NOMBRE_IV.search(linea):
            continue
        de_llave = bool(RE_IV_DE_LLAVE.search(linea))
        if not (RE_FIJO.search(linea) or de_llave):
            continue
        if not de_llave and RE_ALEATORIO.search(arch.ventana(i, 1, 6)):
            continue                                    # se rellena con azar o cambia en cada mensaje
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
                              r"checkToken|verify_token|session_secret")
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

RE_RESTAURAR = re.compile(r"(?i)\b(?:def|fun|void|Future<\w*>|Future|bool|String|public|private|static|async)?\s*"
                          r"\w*(?:restore|restaur|importBackup|import_backup|loadBackup|load_backup|fromBackup|import_vault|importVault|importar)\w*\s*\(")
RE_VERSION = re.compile(r"(?i)\bversion\w*|schema\w*|format\w*|\bmagic\b|migrat\w*|\bvers\b")
RE_FECHA = re.compile(r"(?i)created_?at|timestamp|\bts\b|\bfecha\b|\bdate\w*|\bepoch|\bgeneration\b|\bcounter\b|monoton|rollback|issued")
RE_ES_COPIA = re.compile(r"(?i)backup|copia|vault|b[oó]veda|restore|snapshot|export")


def regla_restaurar(arch: Archivo, ctx: Contexto):
    salida = []
    for i, linea in enumerate(arch.lineas):
        if _es_comentario(linea) or _es_importacion(linea) or not RE_RESTAURAR.search(linea):
            continue
        if not re.match(r"\s*(?:@\w+\s+)*(?:def|fun|void|Future|bool|String|public|private|static|async|override|suspend|\w+(?:<[\w<>, ?]+>)?\s+\w+\s*\()", linea):
            continue                                                   # una llamada, no la definición
        cuerpo = arch.ventana(i, 0, 40)
        if not re.search(RE_ES_COPIA, linea + cuerpo[:200]):
            continue
        version, fecha = bool(RE_VERSION.search(cuerpo)), bool(RE_FECHA.search(cuerpo))
        if version and fecha:
            continue
        nivel = MEDIA if not version and not fecha else BAJA
        falta = "ni versión ni fecha" if nivel == MEDIA else ("versión" if not version else "fecha")
        salida.append(Hallazgo(
            "restaurar", BAJA if _en_pruebas(arch.relativa) else nivel, arch.relativa, i + 1, f"Restaura copias sin comprobar {falta}",
            [f"La función de {arch.relativa}:{i + 1} restaura una copia y en sus siguientes 40 líneas no vi comprobación de {falta}."],
            ["Sin versión o fecha se puede restaurar una copia vieja (revertir un cambio de PIN, de parámetros del KDF o de datos borrados) "
             "o una de otro formato sin notarlo.", "La comprobación podría estar en quien la llama; no la vi."], _recorte(linea), dudoso=True))
    return salida


# ------------------------------------------------------------------ orquestación

REGLAS_POR_ARCHIVO = (("random", regla_random), ("nonce", regla_nonce), ("secreto", regla_secretos),
                      ("servidor/comparación", regla_servidor), ("restaurar", regla_restaurar))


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
        arch = Archivo(relativa, LENGUAJES[ruta.suffix.lower()], lineas)
        r.lineas[relativa] = lineas
        r.archivos[arch.lenguaje] = r.archivos.get(arch.lenguaje, 0) + 1
        archivos.append(arch)
        _evidencia(arch, ctx)
        regla_kdf(arch, ctx)
    for arch in archivos:
        for nombre, regla in REGLAS_POR_ARCHIVO:
            r.reglas_vistas[nombre] = r.reglas_vistas.get(nombre, 0) + 1
            try:
                r.hallazgos += regla(arch, ctx)
            except (re.error, IndexError, ValueError, RecursionError) as error:
                r.no_visto.append(f"{arch.relativa}: la regla {nombre} falló ({type(error).__name__})")
    r.reglas_vistas["kdf"] = len(ctx.kdfs)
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
    if not codigo:
        r.no_visto.append("No encontré archivos .dart, .kt, .java ni .py (o el .gitignore los deja fuera).")
    r.no_visto += ["No ejecuté ni importé nada. Las reglas leen texto: no entienden tipos ni flujos entre archivos.",
                   "No miro el historial de git, solo el índice actual.",
                   "El .gitignore se interpreta de forma simplificada (último patrón gana; sin reglas globales del usuario)."]
    r.sha256 = huella.hexdigest()
    return r

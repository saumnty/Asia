"""Dependencias con fallos conocidos, SIN RED y sin ejecutar nada: lee requirements*.txt, package.json, pom.xml, build.gradle(.kts) y
pubspec.lock como texto y compara con una tabla pequeña incluida aquí.

IMPORTANTE: la tabla es orientativa y mínima (unas pocas bibliotecas famosas). No es una base de vulnerabilidades. La cobertura real la dan
pip-audit, npm audit, OWASP Dependency-Check o similares, que necesitan red (o su base descargada) y que esta revisión NO ejecuta.
Las versiones de la tabla se escribieron a mano: verifícalas con esas herramientas antes de actuar.
"""
import json
import re

# (ecosistema, nombre normalizado) -> (rangos vulnerables [(desde, hasta_sin_incluir)], CVE o aviso, qué es, nivel)
ALTA, MEDIA, BAJA = "alta", "media", "baja"
TABLA = {
    ("pypi", "pyyaml"): ([("0", "5.4")], "CVE-2020-14343", "ejecución de código al cargar YAML con full_load", ALTA),
    ("pypi", "requests"): ([("0", "2.31.0")], "CVE-2023-32681", "se puede filtrar la cabecera Proxy-Authorization", MEDIA),
    ("pypi", "urllib3"): ([("0", "1.26.5")], "CVE-2021-33503", "denegación de servicio por URL con expresión regular costosa", BAJA),
    ("pypi", "pillow"): ([("0", "10.0.1")], "CVE-2023-4863", "desbordamiento de memoria al leer imágenes WebP (libwebp)", ALTA),
    ("pypi", "jinja2"): ([("0", "3.1.3")], "CVE-2024-22195", "XSS al usar xmlattr con claves manipuladas", MEDIA),
    ("pypi", "flask"): ([("0", "2.2.5"), ("2.3.0", "2.3.2")], "CVE-2023-30861", "la sesión puede quedar en caché de un proxy y filtrarse a otro usuario", MEDIA),
    ("pypi", "werkzeug"): ([("0", "2.2.3")], "CVE-2023-25577", "denegación de servicio por demasiadas partes en un formulario multipart", MEDIA),
    ("pypi", "pycrypto"): ([("0", "99")], "CVE-2013-7459 y otros", "biblioteca abandonada con fallos sin corregir; usa pycryptodome o cryptography", ALTA),
    ("pypi", "pyjwt"): ([("0", "2.4.0")], "CVE-2022-29217", "confusión de algoritmos al verificar tokens", MEDIA),
    ("pypi", "paramiko"): ([("0", "3.4.0")], "CVE-2023-48795", "ataque Terrapin contra SSH", MEDIA),
    ("maven", "org.apache.logging.log4j:log4j-core"): ([("2.0", "2.3.2"), ("2.4", "2.12.4"), ("2.13", "2.17.1")], "CVE-2021-44228 (Log4Shell) y posteriores", "ejecución remota de código por mensajes de registro", ALTA),
    ("maven", "log4j:log4j"): ([("0", "99")], "CVE-2019-17571 y otros", "Log4j 1.x terminó su soporte y tiene fallos conocidos", ALTA),
    ("maven", "org.springframework:spring-beans"): ([("0", "5.2.20"), ("5.3.0", "5.3.18")], "CVE-2022-22965 (Spring4Shell)", "ejecución remota de código por enlace de parámetros", ALTA),
    ("maven", "org.springframework:spring-webmvc"): ([("0", "5.2.20"), ("5.3.0", "5.3.18")], "CVE-2022-22965 (Spring4Shell)", "ejecución remota de código por enlace de parámetros", ALTA),
    ("maven", "org.apache.commons:commons-text"): ([("1.5", "1.10.0")], "CVE-2022-42889 (Text4Shell)", "ejecución de código por interpolación de cadenas", ALTA),
    ("maven", "org.yaml:snakeyaml"): ([("0", "2.0")], "CVE-2022-1471", "ejecución de código al cargar YAML con el constructor por defecto", ALTA),
    ("maven", "com.google.code.gson:gson"): ([("0", "2.8.9")], "CVE-2022-25647", "denegación de servicio al deserializar datos manipulados", MEDIA),
    ("maven", "org.apache.struts:struts2-core"): ([("2.0", "2.3.32"), ("2.5", "2.5.10.1")], "CVE-2017-5638", "ejecución remota de código por la cabecera Content-Type", ALTA),
    ("npm", "lodash"): ([("0", "4.17.21")], "CVE-2021-23337", "inyección de comandos a través de plantillas", MEDIA),
    ("npm", "minimist"): ([("0", "1.2.6")], "CVE-2021-44906", "contaminación de prototipos", MEDIA),
    ("npm", "express"): ([("0", "4.17.3")], "CVE-2022-24999", "contaminación de prototipos en la librería qs que trae", MEDIA),
    ("npm", "jsonwebtoken"): ([("0", "9.0.0")], "CVE-2022-23540 y otros", "verificación de tokens con claves o algoritmos inseguros", ALTA),
    ("npm", "axios"): ([("0", "1.6.0")], "CVE-2023-45857", "el token anti-CSRF puede filtrarse a otros sitios", MEDIA),
    ("npm", "node-fetch"): ([("0", "2.6.7"), ("3.0.0", "3.1.1")], "CVE-2022-0235", "se filtran cabeceras con datos sensibles en redirecciones", MEDIA),
    ("npm", "moment"): ([("0", "2.29.4")], "CVE-2022-31129", "denegación de servicio por expresión regular costosa", BAJA),
    ("npm", "serialize-javascript"): ([("0", "3.1.0")], "CVE-2020-7660", "ejecución de código al serializar datos manipulados", ALTA),
    ("npm", "handlebars"): ([("0", "4.7.7")], "CVE-2021-23369", "ejecución remota de código por plantillas", ALTA),
    ("npm", "ejs"): ([("0", "3.1.7")], "CVE-2022-29078", "inyección de plantillas con ejecución de código", ALTA),
    ("npm", "node-serialize"): ([("0", "99")], "CVE-2017-5941", "deserialización con ejecución de código; no tiene versión corregida", ALTA),
    ("npm", "jquery"): ([("0", "3.5.0")], "CVE-2020-11022", "XSS al insertar HTML", MEDIA),
}
MAX_PAQUETES = 2000


def _version(v: str):
    nums = re.findall(r"\d+", v or "")[:4]
    return tuple(int(n) for n in nums) if nums else None


def _menor(a, b) -> bool:
    n = max(len(a), len(b))
    return tuple(a) + (0,) * (n - len(a)) < tuple(b) + (0,) * (n - len(b))


def vulnerable(eco: str, nombre: str, version: str):
    """(CVE, qué es, nivel) si esa versión cae en un rango conocido de la tabla; si no, None."""
    ficha = TABLA.get((eco, nombre))
    v = _version(version)
    if not ficha or v is None:
        return None
    for desde, hasta in ficha[0]:
        if not _menor(v, _version(desde)) and _menor(v, _version(hasta)):
            return ficha[1], ficha[2], ficha[3]
    return None


def _linea(lineas, patron, desde=0):
    for i in range(desde, len(lineas)):
        if patron in lineas[i]:
            return i
    return 0


def paquetes(nombre_archivo: str, lineas: list):
    """[(ecosistema, nombre, versión, exacta, índice de línea, archivo_movil)] y un aviso si no se pudo leer del todo."""
    n = nombre_archivo.lower()
    salida, aviso = [], ""
    if re.fullmatch(r"requirements[\w.-]*\.txt", n):
        for i, l in enumerate(lineas[:MAX_PAQUETES]):
            l = l.split("#", 1)[0].split(";", 1)[0].strip()
            m = re.match(r"([A-Za-z0-9_.-]{1,80})(?:\[[^\]]{0,60}\])?\s*(==|===|~=|>=|<=|>|<|!=)?\s*([\w.*+!-]{1,40})?", l)
            if not m or l.startswith(("-", "git+", "http")):
                continue
            nom = m.group(1).lower().replace("_", "-")
            exacta = m.group(2) in ("==", "===") and m.group(3) and "*" not in m.group(3)
            salida.append(("pypi", nom, m.group(3) or "", bool(exacta), i, False))
    elif n == "package.json":
        try:
            datos = json.loads("\n".join(lineas))
        except (ValueError, RecursionError):
            return [], "no se pudo leer como JSON"
        for clave in ("dependencies", "devDependencies", "optionalDependencies"):
            bloque = datos.get(clave) if isinstance(datos, dict) else None
            if not isinstance(bloque, dict):
                continue
            for nom, spec in list(bloque.items())[:MAX_PAQUETES]:
                if not isinstance(spec, str):
                    continue
                m = re.fullmatch(r"\s*(?:[\^~=v]|>=)?\s*(\d+(?:\.\d+){0,3})(?:[-+][\w.]+)?\s*(?:<[^|]*)?", spec)
                if m:
                    exacta = bool(re.fullmatch(r"\s*=?v?\d+(?:\.\d+){0,3}(?:[-+][\w.]+)?\s*", spec))
                    salida.append(("npm", nom.lower(), m.group(1), exacta, _linea(lineas, f'"{nom}"'), False))
                else:
                    salida.append(("npm", nom.lower(), "", False, _linea(lineas, f'"{nom}"'), False))
    elif n == "pom.xml":
        texto = "\n".join(lineas)
        for m in re.finditer(r"<dependency>\s*<groupId>([^<$]{1,100})</groupId>\s*<artifactId>([^<$]{1,100})</artifactId>\s*(?:<version>([^<]{1,40})</version>)?", texto):
            ver = m.group(3) or ""
            exacta = bool(re.fullmatch(r"\d[\w.-]*", ver))
            salida.append(("maven", f"{m.group(1).strip()}:{m.group(2).strip()}", ver if exacta else "", exacta, texto.count("\n", 0, m.start()), False))
    elif n in ("build.gradle", "build.gradle.kts"):
        for i, l in enumerate(lineas[:20000]):
            for m in re.finditer(r"[\"']([\w.-]{1,100}):([\w.-]{1,100}):([\w.\-+]{1,40})[\"']", l):
                salida.append(("maven", f"{m.group(1)}:{m.group(2)}", m.group(3), bool(re.fullmatch(r"\d[\w.-]*", m.group(3))), i, True))
    elif n == "pubspec.lock":
        actual = None
        for i, l in enumerate(lineas[:50000]):
            m = re.match(r"  ([A-Za-z0-9_]{1,80}):\s*$", l)
            if m:
                actual = (m.group(1), i)
                continue
            v = re.match(r"    version:\s*\"?([\w.+-]{1,40})\"?\s*$", l)
            if v and actual:
                salida.append(("pub", actual[0].lower(), v.group(1), True, actual[1], True))
                actual = None
    return salida[:MAX_PAQUETES], aviso

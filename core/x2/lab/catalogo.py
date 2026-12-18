"""Catálogo de reglas por estándar (solo datos). Defensivo: cada regla explica el fallo, QUÉ podría hacer un atacante (solo la idea
general, nunca pasos ni código de ataque) y cómo arreglarlo, con el ID del estándar (OWASP MASVS / ASVS / Top 10 y CWE).

Las reglas leen texto con regex acotadas (nada de `.*` encadenados: el código ajeno puede ser hostil). No siguen el flujo de los
datos: ven patrones en una línea o en la función que la contiene. Por eso casi todo sale como «dudoso».
"""
import re
from dataclasses import dataclass

from core.x2.lab.comun import ALTA, BAJA, MEDIA

DART, KOTLIN, JAVA, PYTHON, JS, CONFIG = "dart", "kotlin", "java", "python", "javascript", "config"
JVM = (KOTLIN, JAVA)
TODOS = (DART, KOTLIN, JAVA, PYTHON, JS)

# Categorías: id -> (nombre, lenguajes donde se revisa, qué NO ve esta categoría).
CATEGORIAS = {
    "inyeccion-sql": ("Inyección SQL", TODOS,
                      "Solo veo texto SQL pegado con variables en la misma llamada o asignación; no sigo la variable entre funciones ni archivos, "
                      "ni ORMs que arman SQL por dentro."),
    "inyeccion-comandos": ("Inyección de comandos y de código", TODOS,
                           "Veo llamadas al sistema con texto armado en la línea; no sé de dónde viene lo que se pasa."),
    "inyeccion-plantillas": ("Inyección de plantillas", (PYTHON, JS, JAVA, KOTLIN),
                             "Solo plantillas armadas desde texto en el código; las plantillas en archivos .html/.jinja no se leen."),
    "autenticacion-sesiones": ("Autenticación y sesiones", TODOS,
                               "No veo la lógica de negocio del login (límites de intentos, recuperación de cuenta, caducidad de sesión)."),
    "control-acceso": ("Control de acceso (IDOR, falta de dueño, CSRF)", (PYTHON, JS, JAVA, KOTLIN),
                       "Detecto rutas que usan un id sin mirar al usuario; no entiendo reglas de permisos propias ni roles."),
    "xss": ("XSS (script en páginas)", (PYTHON, JS, JAVA, KOTLIN),
            "No leo plantillas HTML ni el escapado automático de cada framework; veo solo usos explícitos de «sin escapar»."),
    "deserializacion": ("Deserialización insegura", (PYTHON, JS, JAVA, KOTLIN),
                        "Veo la llamada peligrosa, no si lo que se deserializa viene de fuera."),
    "ssrf": ("SSRF (el servidor pide URLs ajenas)", (PYTHON, JS, JAVA, KOTLIN),
             "Necesito ver la URL y la entrada del usuario en la misma función; si viajan por otra, no lo veo."),
    "configuracion": ("Configuración (debug, CORS, CSRF, exposición)", TODOS + (CONFIG,),
                      "Solo leo archivos de configuración conocidos (application.properties/yml, AndroidManifest…); no leo variables de entorno "
                      "ni la configuración del despliegue (Docker, Nginx, nube)."),
    "dependencias": ("Dependencias vulnerables", (CONFIG,),
                     "Comparo con una tabla pequeña incluida (sin red): NO es una base de vulnerabilidades. Para cobertura real hace falta "
                     "pip-audit, npm audit o similar con red, y eso no lo ejecuto."),
    "registros-sensibles": ("Registros con datos sensibles", TODOS,
                            "Veo variables con nombre de secreto dentro de una llamada de registro; un dato sensible con otro nombre no."),
    "cripto": ("Criptografía", (DART, KOTLIN, JAVA, PYTHON, JS),
               "Veo primitivas y parámetros escritos en el código; no valido el diseño del protocolo completo."),
    "llaves-secretos": ("Llaves y secretos en el código", TODOS + (CONFIG,),
                        "No abro archivos de llaves ni .env (por diseño); no miro el historial de git."),
    "almacenamiento": ("Almacenamiento local y copias", (DART, KOTLIN, JAVA, PYTHON, CONFIG),
                       "No sé qué guarda la app en tiempo de ejecución; solo veo las llamadas en el código."),
    "transporte": ("Transporte (TLS y HTTP en claro)", TODOS + (CONFIG,),
                   "No veo certificados fijados en configuraciones nativas ni el comportamiento real de la red."),
    "plataforma-movil": ("Plataforma móvil (WebView, componentes exportados)", (DART, KOTLIN, JAVA, CONFIG),
                         "Solo AndroidManifest.xml e Info.plist declarados; no veo permisos concedidos en tiempo de ejecución ni Intents entre apps."),
    "archivos": ("Acceso a archivos (path traversal)", (PYTHON, JS, JAVA, KOTLIN),
                 "Necesito ver la entrada del usuario y la ruta en la misma línea; si pasan por una variable intermedia, no lo veo."),
}

# Enlaces: estáticos, derivados del ID (no se visita ninguno desde aquí).
_TOP10 = {"A01": "A01_2021-Broken_Access_Control", "A02": "A02_2021-Cryptographic_Failures", "A03": "A03_2021-Injection",
          "A04": "A04_2021-Insecure_Design", "A05": "A05_2021-Security_Misconfiguration",
          "A06": "A06_2021-Vulnerable_and_Outdated_Components", "A07": "A07_2021-Identification_and_Authentication_Failures",
          "A08": "A08_2021-Software_and_Data_Integrity_Failures", "A09": "A09_2021-Security_Logging_and_Monitoring_Failures",
          "A10": "A10_2021-Server-Side_Request_Forgery_%28SSRF%29"}


def enlace(estandares) -> str:
    """Un enlace para investigar: el control de MASVS si hay, si no la ficha del CWE, si no el Top 10, si no ASVS."""
    for e in estandares:
        if e.startswith("MASVS-"):
            return f"https://mas.owasp.org/MASVS/controls/{e}/"
    for e in estandares:
        m = re.fullmatch(r"CWE-(\d{1,5})", e)
        if m:
            return f"https://cwe.mitre.org/data/definitions/{m.group(1)}.html"
    for e in estandares:
        if e[:3] in _TOP10 and re.match(r"A\d\d:2021", e):
            return f"https://owasp.org/Top10/{_TOP10[e[:3]]}/"
    return "https://owasp.org/www-project-application-security-verification-standard/"


@dataclass(frozen=True)
class Regla:
    id: str
    categoria: str
    langs: tuple
    patron: re.Pattern
    nivel: str
    titulo: str
    ataque: str                      # solo la idea, en general
    solucion: str
    estandar: tuple
    falla: str = ""                  # lo que se vio (por defecto, el título)
    sin: re.Pattern = None           # si esto sale en la misma línea, no se marca
    y: re.Pattern = None             # además debe salir en la línea y las 3 siguientes
    archivo_tiene: re.Pattern = None  # además el archivo debe contener esto (p. ej. child_process)
    ambito: re.Pattern = None        # además la función que contiene la línea debe contener esto (entrada del usuario)
    sin_ambito: re.Pattern = None    # …y no debe contener esto (lista de permitidos, comprobación de dueño)
    sube: re.Pattern = None          # si sale en la línea o cerca, sube a ALTA
    nombre: re.Pattern = None        # solo para archivos de configuración con este nombre
    dudoso: bool = True


LIT = r'(?:"[^"\n]{0,250}"|' + r"'[^'\n]{0,250}')"      # un literal de texto completo (con comillas dobles o simples)


def _r(texto, flags=0):
    return re.compile(texto.replace("@LIT", LIT), flags)


ENTRADA = _r(r"(?i)request\b|\breq\.|params|getParameter|@RequestParam|@PathVariable|@RequestBody|\binput\s*\(|argv|\.body\b|"
             r"\.query\b|\.args\b|\.form\b|\bcall\.|queryParameters|\$_(?:GET|POST)|\bargs\.get|\.GET\b|\.POST\b")
SQL = _r(r"(?i)\b(?:select|insert\s+into|update|delete\s+from|where|drop\s+table|union)\b")

_SQL_ASIGNA = (r"(?i)\b(?:sql|query|consulta|stmt|statement)\w*\s*(?:=|\+=)\s*(?:f?(?:@LIT|`[^`\n]{0,300}`)\s*(?:\+|%\s*[\w(]|\.format\s*\()|"
               r"f(?:\"[^\"\n]{0,300}|'[^'\n]{0,300})\{|\"[^\"\n]{0,300}(?:\$\{|\$\w)|`[^`\n]{0,300}\$\{)")

_ATAQUE_SQL = ("Podría meter texto que cambie el sentido de la consulta para leer, cambiar o borrar datos de otros, o saltarse un login. "
               "Se explota enviando como dato algo que la base entiende como parte de la orden.")
_FIX_SQL = "Usa consultas con parámetros (marcadores ? o :nombre y los valores aparte) o el constructor de consultas del ORM; nunca pegues texto del usuario."

REGLAS = [
    # ------------------------------------------------------------------ inyección SQL
    Regla("sql-concatenado", "inyeccion-sql", TODOS, _r(_SQL_ASIGNA), MEDIA,
          "Consulta SQL armada pegando texto (posible inyección SQL)", _ATAQUE_SQL, _FIX_SQL,
          ("A03:2021", "CWE-89", "ASVS-V5.3.4", "MASVS-CODE-4"),
          "Una variable de consulta SQL se arma concatenando o interpolando valores.", y=SQL, sube=ENTRADA),
    Regla("sql-llamada-py", "inyeccion-sql", (PYTHON,),
          _r(r"\.(?:execute|executemany|executescript|raw|read_sql\w{0,12})\s*\(\s*(?:f(?:\"[^\"\n]{0,300}|'[^'\n]{0,300})\{|f[\"']{3}|"
             r"@LIT\s*(?:%\s*[\w(\[]|\+|\.format\s*\())|\btext\s*\(\s*f[\"']"), MEDIA,
          "Consulta SQL armada pegando texto (posible inyección SQL)", _ATAQUE_SQL, _FIX_SQL,
          ("A03:2021", "CWE-89", "ASVS-V5.3.4"), "Se pasa a la base un texto armado con f-string, % o +, no una consulta con parámetros.",
          y=SQL, sube=ENTRADA),
    Regla("sql-llamada-jvm", "inyeccion-sql", JVM,
          _r(r"\.(?:executeQuery|executeUpdate|execute|createQuery|createNativeQuery|rawQuery|execSQL|prepareStatement|queryForObject|queryForList)\s*\(\s*"
             r"(?:\"[^\"\n]{0,300}\"\s*\+|[A-Za-z_]\w{0,40}\s*\+\s*|String\.format\s*\(|\"[^\"\n]{0,300}\$\{?\w)"), MEDIA,
          "Consulta SQL armada pegando texto (posible inyección SQL)", _ATAQUE_SQL, _FIX_SQL,
          ("A03:2021", "CWE-89", "ASVS-V5.3.4", "MASVS-CODE-4"), "Se pasa a la base un texto armado con + o plantilla, no una consulta con parámetros.",
          y=SQL, sube=ENTRADA),
    Regla("sql-llamada-js", "inyeccion-sql", (JS,),
          _r(r"\.(?:query|execute|raw|run|all|each|exec)\s*\(\s*(?:`[^`\n]{0,300}\$\{|@LIT\s*\+)"), MEDIA,
          "Consulta SQL armada pegando texto (posible inyección SQL)", _ATAQUE_SQL, _FIX_SQL,
          ("A03:2021", "CWE-89", "ASVS-V5.3.4"), "Se pasa a la base un texto armado con plantilla o +, no una consulta con parámetros.",
          y=SQL, sube=ENTRADA),
    Regla("sql-llamada-dart", "inyeccion-sql", (DART,),
          _r(r"\.(?:rawQuery|rawInsert|rawUpdate|rawDelete|execute|customSelect|customStatement)\s*\(\s*(?:\"[^\"\n]{0,300}|'[^'\n]{0,300})\$\{?\w"), MEDIA,
          "Consulta SQL armada pegando texto (posible inyección SQL)", _ATAQUE_SQL, _FIX_SQL,
          ("A03:2021", "CWE-89", "ASVS-V5.3.4", "MASVS-CODE-4"), "Se pasa a la base un texto con interpolación ($valor), no una consulta con argumentos.",
          y=SQL, sube=ENTRADA),

    # ------------------------------------------------------------------ inyección de comandos y de código
    Regla("cmd-os-py", "inyeccion-comandos", (PYTHON,),
          _r(r"\bos\.(?:system|popen)\s*\(\s*(?:f[\"']|[A-Za-z_]|@LIT\s*(?:\+|%|\.format))"), MEDIA,
          "Comando del sistema armado con datos variables",
          "Podría colar en el dato algo que el intérprete de comandos entienda como otra orden y ejecutar cosas con los permisos del programa.",
          "Evita el intérprete: usa subprocess con lista de argumentos y sin shell=True, y valida el valor contra una lista de permitidos.",
          ("A03:2021", "CWE-78", "ASVS-V5.3.8"), "Se llama a os.system/os.popen con un texto que no es un literal fijo.", sube=ENTRADA),
    Regla("cmd-shell-py", "inyeccion-comandos", (PYTHON,),
          _r(r"\bsubprocess\.\w{1,12}\s*\([^)\n]{0,250}\bshell\s*=\s*True"), MEDIA,
          "subprocess con shell=True",
          "Si algún trozo del comando viene de fuera, podría añadirle otra orden que el intérprete también ejecute.",
          "Pasa una lista de argumentos y quita shell=True; si necesitas el shell, valida cada pieza contra una lista de permitidos.",
          ("A03:2021", "CWE-78", "ASVS-V5.3.8"), "subprocess se llama con shell=True.",
          sin=_r(r"subprocess\.\w{1,12}\(\s*[\"'][^\"'\n{%$]{0,200}[\"']\s*,\s*shell\s*=\s*True"), sube=ENTRADA),
    Regla("cmd-exec-jvm", "inyeccion-comandos", JVM,
          _r(r"\bRuntime\.getRuntime\(\)\.exec\s*\(\s*(?:[A-Za-z_]\w{0,40}\s*[+)]|\"[^\"\n]{0,200}\"\s*\+|\"[^\"\n]{0,200}\$\{?\w)|"
             r"[\"'](?:sh|bash|cmd(?:\.exe)?|powershell)[\"']\s*,\s*[\"'](?:-c|/c)[\"']\s*,\s*[A-Za-z_]"), MEDIA,
          "Comando del sistema armado con datos variables",
          "Podría colar en el dato algo que el intérprete de comandos entienda como otra orden.",
          "Pasa el programa y sus argumentos como lista (ProcessBuilder con argumentos separados) sin pasar por sh -c, y valida contra una lista de permitidos.",
          ("A03:2021", "CWE-78", "ASVS-V5.3.8"), "Se ejecuta un comando armado con una variable.", sube=ENTRADA),
    Regla("cmd-exec-js", "inyeccion-comandos", (JS,),
          _r(r"\b(?:exec|execSync)\s*\(\s*(?:`[^`\n]{0,200}\$\{|[A-Za-z_]\w{0,40}\s*[,)+]|@LIT\s*\+)|"
             r"\bspawn(?:Sync)?\s*\([^)\n]{0,200}\bshell\s*:\s*true"), MEDIA,
          "Comando del sistema armado con datos variables",
          "Podría colar en el dato algo que el intérprete de comandos entienda como otra orden.",
          "Usa execFile o spawn con lista de argumentos y sin shell, y valida contra una lista de permitidos.",
          ("A03:2021", "CWE-78", "ASVS-V5.3.8"), "child_process.exec se llama con un texto armado.",
          archivo_tiene=_r(r"child_process|execa|shelljs"), sube=ENTRADA),
    Regla("cmd-proceso-dart", "inyeccion-comandos", (DART,),
          _r(r"\bProcess\.(?:run|start|runSync)\s*\([^)\n]{0,200}\brunInShell\s*:\s*true"), MEDIA,
          "Proceso lanzado dentro del shell", "Si un argumento viene de fuera, podría añadir otra orden al shell.",
          "Quita runInShell: true y pasa los argumentos como lista.", ("A03:2021", "CWE-78"), "Process.run/start con runInShell: true."),
    Regla("eval-py", "inyeccion-comandos", (PYTHON,),
          _r(r"(?<![\w.])(?:eval|exec)\s*\(\s*(?!@LIT\s*[,)])"), MEDIA,
          "eval/exec sobre texto variable (ejecución de código)",
          "Si el texto llega de fuera, podría hacer que el programa ejecute código suyo con los permisos del programa.",
          "No evalúes texto: usa ast.literal_eval para datos, json para estructuras o una tabla de funciones permitidas.",
          ("A03:2021", "CWE-95", "ASVS-V5.2.4"), "Se llama a eval/exec con algo que no es un literal fijo.", sube=ENTRADA),
    Regla("eval-js", "inyeccion-comandos", (JS,),
          _r(r"(?<![\w.])eval\s*\(\s*(?![\"'`])|\bnew\s+Function\s*\(\s*[^)\n]"), MEDIA,
          "eval o new Function sobre texto variable (ejecución de código)",
          "Si el texto llega de fuera, podría hacer que se ejecute código suyo con los permisos del programa.",
          "No evalúes texto: usa JSON.parse para datos o una tabla de funciones permitidas.",
          ("A03:2021", "CWE-95", "ASVS-V5.2.4"), "Se llama a eval/new Function con algo que no es un literal fijo.", sube=ENTRADA),
    Regla("eval-jvm", "inyeccion-comandos", JVM,
          _r(r"\b(?:ScriptEngine|engine|scriptEngine|nashorn)\.eval\s*\(\s*(?![\"'])|\bGroovyShell\s*\(\s*\)\s*\.evaluate\s*\("), MEDIA,
          "Motor de scripts evaluando texto variable",
          "Si el texto llega de fuera, podría ejecutar código suyo dentro de la aplicación.",
          "No evalúes texto externo; usa datos estructurados (JSON) y una tabla de acciones permitidas.", ("A03:2021", "CWE-95"),
          "Un motor de scripts evalúa un texto que no es un literal.", sube=ENTRADA),

    # ------------------------------------------------------------------ inyección de plantillas
    Regla("plantilla-py", "inyeccion-plantillas", (PYTHON,),
          _r(r"\brender_template_string\s*\(\s*(?:f[\"']|[a-z_]\w{0,40}\s*[,)]|@LIT\s*(?:\+|%|\.format))|"
             r"\.from_string\s*\(\s*(?:f[\"']|[a-z_]\w{0,40}\s*[,)]|@LIT\s*(?:\+|%))"), MEDIA,
          "Plantilla armada desde texto variable (inyección de plantillas)",
          "Si el texto de la plantilla incluye algo de fuera, podría hacer que el motor evalúe expresiones y llegue a leer datos o ejecutar código del servidor.",
          "Mantén la plantilla fija (en un archivo o una constante) y pasa los datos como variables de contexto, nunca dentro del texto de la plantilla.",
          ("A03:2021", "CWE-1336", "CWE-94", "ASVS-V5.2.5"), "Se compila o renderiza una plantilla cuyo texto no es una constante.",
          archivo_tiene=_r(r"jinja2|flask|mako|django|Template"), sube=ENTRADA),
    Regla("plantilla-js", "inyeccion-plantillas", (JS,),
          _r(r"\b(?:ejs|pug|jade|handlebars|Handlebars|nunjucks|mustache|Mustache)\.(?:render|compile|renderString|template)\s*\(\s*"
             r"(?:`[^`\n]{0,200}\$\{|[a-z_]\w{0,40}\s*[,)]|@LIT\s*\+)"), MEDIA,
          "Plantilla armada desde texto variable (inyección de plantillas)",
          "Si el texto de la plantilla incluye algo de fuera, podría hacer que el motor evalúe expresiones del lado del servidor.",
          "Mantén la plantilla fija y pasa los datos como variables de contexto.", ("A03:2021", "CWE-1336", "CWE-94", "ASVS-V5.2.5"),
          "Se compila o renderiza una plantilla cuyo texto no es una constante.", sube=ENTRADA),
    Regla("plantilla-jvm", "inyeccion-plantillas", JVM,
          _r(r"\bSpelExpressionParser\s*\(\s*\)\s*\.parseExpression\s*\(\s*(?![\"'])|\bVelocity\.evaluate\s*\([^;\n]{0,200}(?:getParameter|\+)|"
             r"\bnew\s+Template\s*\(\s*@LIT\s*,\s*new\s+StringReader\s*\(\s*(?![\"'])"), MEDIA,
          "Expresión o plantilla armada desde texto variable",
          "Si el texto llega de fuera, podría hacer que el motor evalúe expresiones y llegue a ejecutar código del servidor.",
          "Usa plantillas fijas y pasa los datos como variables; para SpEL usa SimpleEvaluationContext y no evalúes texto externo.",
          ("A03:2021", "CWE-917", "CWE-1336", "ASVS-V5.2.5"), "Un motor de expresiones o plantillas evalúa un texto que no es un literal.", sube=ENTRADA),

    # ------------------------------------------------------------------ XSS
    Regla("xss-html-js", "xss", (JS,),
          _r(r"\.(?:innerHTML|outerHTML)\s*\+?=\s*(?![\"'`][^\"'`$\n]{0,200}[\"'`]\s*;?\s*$)|\binsertAdjacentHTML\s*\(|"
             r"\bdocument\.write(?:ln)?\s*\(\s*(?!@LIT\s*\))|dangerouslySetInnerHTML|\bv-html\s*=|\[innerHTML\]|"
             r"\bbypassSecurityTrust(?:Html|Script|Url|ResourceUrl|Style)\s*\(|\$\([^)\n]{0,100}\)\.html\s*\(\s*(?!@LIT\s*\))"), MEDIA,
          "HTML escrito sin escapar (XSS)",
          "Si el valor trae etiquetas o scripts de otro usuario, el navegador de la víctima podría ejecutarlos y actuar con su sesión.",
          "Escribe como texto (textContent) o usa el escapado del framework; si hace falta HTML, límpialo con una librería de saneado (p. ej. DOMPurify).",
          ("A03:2021", "CWE-79", "ASVS-V5.3.3"), "Se asigna HTML a la página con un valor que no es un literal fijo.",
          sin=_r(r"sanitize|DOMPurify|escapeHtml|escape\(|xss\("), sube=ENTRADA),
    Regla("xss-html-py", "xss", (PYTHON,),
          _r(r"\b(?:mark_safe|Markup)\s*\(\s*(?![\"'][^\"'\n{%]{0,200}[\"']\s*\))|\bautoescape\s*=\s*False|"
             r"\breturn\s+(?:f(?:\"[^\"\n]{0,300}|'[^'\n]{0,300})<[a-zA-Z][^\"'\n]{0,300}\{|(?:\"[^\"\n]{0,300}|'[^'\n]{0,300})<[a-zA-Z][^\"'\n]{0,300}[\"']\s*(?:%\s*\w|\+\s*\w|\.format\s*\())|"
             r"\bHttpResponse\s*\(\s*f(?:\"[^\"\n]{0,300}|'[^'\n]{0,300})<[a-zA-Z][^\"'\n]{0,300}\{"), MEDIA,
          "HTML escrito sin escapar (XSS)",
          "Si el valor trae etiquetas o scripts de otro usuario, el navegador de la víctima podría ejecutarlos y actuar con su sesión.",
          "Devuelve plantillas con escapado automático; si necesitas HTML, límpialo con una librería (bleach/nh3) o usa escape() antes de marcarlo seguro.",
          ("A03:2021", "CWE-79", "ASVS-V5.3.3"), "Se arma HTML con valores variables o se marca como seguro sin escapar.",
          sin=_r(r"escape\(|bleach|nh3|html\.escape"), sube=ENTRADA),
    Regla("xss-html-jvm", "xss", JVM,
          _r(r"\b(?:getWriter\(\)|writer|out|response\.writer)\.(?:print|println|write|append)\s*\(\s*(?:\"[^\"\n]{0,200}<[^\"\n]{0,200}\"\s*\+|[^\")\n]{0,80}getParameter)|"
             r"\brespondText\s*\(\s*\"[^\"\n]{0,200}<\w[^\"\n]{0,200}\$\{?\w"), MEDIA,
          "HTML escrito sin escapar (XSS)",
          "Si el valor trae etiquetas o scripts de otro usuario, el navegador de la víctima podría ejecutarlos y actuar con su sesión.",
          "Usa una plantilla con escapado automático o escapa con la librería del framework (HtmlUtils.htmlEscape, StringEscapeUtils).",
          ("A03:2021", "CWE-79", "ASVS-V5.3.3"), "Se escribe HTML con un valor variable pegado.", sin=_r(r"htmlEscape|escapeHtml|encodeForHTML"), sube=ENTRADA),

    # ------------------------------------------------------------------ deserialización
    Regla("deser-py", "deserializacion", (PYTHON,),
          _r(r"\b(?:c?[pP]ickle|dill|cloudpickle|marshal|shelve|jsonpickle)\.(?:loads?|decode|open)\s*\(|"
             r"\byaml\.(?:load|load_all|unsafe_load)\s*\((?![^)\n]{0,200}(?:SafeLoader|CSafeLoader|BaseLoader))"), MEDIA,
          "Deserialización insegura (pickle/yaml sin loader seguro)",
          "Un archivo o mensaje manipulado podría llevar objetos que, al reconstruirse, ejecuten código del atacante dentro del programa.",
          "No deserialices datos de fuera con pickle/marshal; usa JSON, y yaml.safe_load. Si es imprescindible, firma y verifica los datos antes.",
          ("A08:2021", "CWE-502", "ASVS-V5.5.3"), "Se llama a una función de deserialización que puede crear objetos arbitrarios.", sube=ENTRADA),
    Regla("deser-jvm", "deserializacion", JVM,
          _r(r"\bnew\s+ObjectInputStream\s*\(|\bObjectInputStream\s*\(|\.readObject\s*\(\s*\)|\bnew\s+XMLDecoder\s*\(|\bXMLDecoder\s*\(|"
             r"\.enableDefaultTyping\s*\(|\.activateDefaultTyping\s*\(|\bnew\s+Yaml\s*\(\s*\)\s*\.load\s*\(|\bXStream\s*\(\s*\)\s*\.fromXML"), MEDIA,
          "Deserialización insegura",
          "Un objeto manipulado podría hacer que, al reconstruirse, el programa ejecute código del atacante.",
          "Evita la serialización nativa de Java; usa JSON con tipos fijos. Si no se puede, restringe las clases permitidas (ObjectInputFilter) y firma los datos.",
          ("A08:2021", "CWE-502", "ASVS-V5.5.3"), "Se usa una API de deserialización que puede crear objetos arbitrarios.", sube=ENTRADA),
    Regla("deser-js", "deserializacion", (JS,),
          _r(r"\bnode-serialize\b|\bserialize\.unserialize\s*\(|\byaml\.load\s*\((?![^)\n]{0,100}(?:SAFE|safe))|\bunserialize\s*\(\s*req"), MEDIA,
          "Deserialización insegura", "Un dato manipulado podría reconstruirse como una función o un objeto que ejecute código del atacante.",
          "Usa JSON.parse y valida el esquema; evita node-serialize.", ("A08:2021", "CWE-502", "ASVS-V5.5.3"),
          "Se usa una librería de deserialización que puede crear funciones u objetos arbitrarios.", sube=ENTRADA),

    # ------------------------------------------------------------------ SSRF
    Regla("ssrf-py", "ssrf", (PYTHON,),
          _r(r"\b(?:requests|httpx|session|client|aiohttp\.\w{1,12})\.(?:get|post|put|delete|head|request|patch)\s*\(\s*(?!f?[\"'](?:https?://)?[^\"'\n{%]{0,200}[\"'])|"
             r"\burllib\.request\.urlopen\s*\(\s*(?![\"'])|\burlopen\s*\(\s*(?![\"'])"), MEDIA,
          "El servidor pide una URL que podría venir de fuera (SSRF)",
          "Podría hacer que el servidor consulte direcciones internas (la red privada, el servicio de metadatos de la nube) y devolverle lo que halle.",
          "Valida la URL contra una lista de dominios permitidos, rechaza IPs privadas y de enlace local (también tras resolver el nombre) y no sigas redirecciones sin revisar.",
          ("A10:2021", "CWE-918", "ASVS-V12.6.1"), "Se hace una petición HTTP con una URL que no es un literal fijo, en una función que lee datos de la petición.",
          ambito=ENTRADA, sin_ambito=_r(r"(?i)allowlist|whitelist|allowed_hosts|allowed_domains|ALLOWED_|urlparse\([^)\n]{0,60}\)\.(?:hostname|netloc)\s+in|is_private|ip_address")),
    Regla("ssrf-js", "ssrf", (JS,),
          _r(r"\b(?:axios(?:\.\w{1,8})?|fetch|got(?:\.\w{1,8})?|needle(?:\.\w{1,8})?|request(?:\.\w{1,8})?|https?\.get|superagent\.\w{1,8})\s*\(\s*"
             r"(?:`[^`\n]{0,200}\$\{|[a-zA-Z_]\w{0,40}\s*[,)]|req\.\w+|@LIT\s*\+)"), MEDIA,
          "El servidor pide una URL que podría venir de fuera (SSRF)",
          "Podría hacer que el servidor consulte direcciones internas (la red privada, el servicio de metadatos de la nube) y devolverle lo que halle.",
          "Valida la URL contra una lista de dominios permitidos, rechaza IPs privadas y de enlace local y no sigas redirecciones sin revisar.",
          ("A10:2021", "CWE-918", "ASVS-V12.6.1"), "Se hace una petición HTTP con una URL variable, en una función que lee datos de la petición.",
          archivo_tiene=_r(r"express|fastify|koa|hapi|nest|req\.(?:query|body|params)"), ambito=_r(r"req\.(?:query|body|params)|ctx\.(?:query|request)"),
          sin_ambito=_r(r"(?i)allowlist|whitelist|allowedHosts|ALLOWED_|isPrivate|ipaddr")),
    Regla("ssrf-jvm", "ssrf", JVM,
          _r(r"\bnew\s+URL\s*\(\s*[A-Za-z_]|\bURI\.create\s*\(\s*[A-Za-z_]|\b(?:restTemplate|webClient|restClient|httpClient)\.\w{1,20}\s*\(\s*[A-Za-z_\"][^)\n]{0,100}"
             r"(?:\+|\$\{?\w)|\bRestTemplate\(\)\.\w{1,20}\s*\(\s*[A-Za-z_]"), MEDIA,
          "El servidor pide una URL que podría venir de fuera (SSRF)",
          "Podría hacer que el servidor consulte direcciones internas (la red privada, el servicio de metadatos de la nube) y devolverle lo que halle.",
          "Valida la URL contra una lista de dominios permitidos, rechaza IPs privadas y de enlace local y no sigas redirecciones sin revisar.",
          ("A10:2021", "CWE-918", "ASVS-V12.6.1"), "Se arma una URL de salida con un valor variable, en una función que lee datos de la petición.",
          ambito=_r(r"@RequestParam|@PathVariable|@RequestBody|getParameter|call\.(?:parameters|receive)"),
          sin_ambito=_r(r"(?i)allowlist|whitelist|allowedHosts|ALLOWED_|isPrivate|isSiteLocal")),

    # ------------------------------------------------------------------ acceso a archivos (path traversal)
    Regla("ruta-py", "archivos", (PYTHON,),
          _r(r"\bsend_file\s*\(\s*(?!f?[\"'][^\"'\n{%]{0,200}[\"'])|\bopen\s*\([^)\n]{0,100}request\.(?:args|form|values|json|GET|POST|files)|"
             r"\bos\.path\.join\s*\([^)\n]{0,120}request\.(?:args|form|values|json|GET|POST)"), MEDIA,
          "Ruta de archivo armada con datos de la petición (path traversal)",
          "Podría pedir rutas con subir-carpeta (..) para leer o escribir archivos fuera de la carpeta prevista, como configuración o claves.",
          "Usa send_from_directory o resuelve la ruta y comprueba que sigue dentro de la carpeta base (Path.resolve().is_relative_to(base)); usa secure_filename para nombres.",
          ("A01:2021", "CWE-22", "ASVS-V12.3.1"), "Una ruta de archivo se arma con un valor que viene de la petición.",
          sin=_r(r"secure_filename|send_from_directory|is_relative_to|realpath"), ambito=ENTRADA),
    Regla("ruta-js", "archivos", (JS,),
          _r(r"\bres\.(?:sendFile|download)\s*\(\s*(?:req\.\w+|[^)\n]{0,60}\+\s*req\.)|\bfs\.(?:readFile|readFileSync|createReadStream|writeFile|writeFileSync|unlink|unlinkSync)\s*\(\s*"
             r"(?:req\.\w+|[^)\n]{0,80}req\.(?:params|query|body)|`[^`\n]{0,100}\$\{[^}\n]{0,60}req\.)|\bpath\.join\s*\([^)\n]{0,120}req\.(?:params|query|body)"), MEDIA,
          "Ruta de archivo armada con datos de la petición (path traversal)",
          "Podría pedir rutas con subir-carpeta (..) para leer o escribir archivos fuera de la carpeta prevista, como configuración o claves.",
          "Resuelve la ruta con path.resolve y comprueba que empieza por la carpeta base; usa solo el nombre base del archivo recibido.",
          ("A01:2021", "CWE-22", "ASVS-V12.3.1"), "Una ruta de archivo se arma con un valor que viene de la petición.",
          sin=_r(r"path\.basename|startsWith\(|realpath")),
    Regla("ruta-jvm", "archivos", JVM,
          _r(r"\bnew\s+File\s*\([^)\n]{0,120}(?:getParameter|pathVariable|@PathVariable)|\bPaths\.get\s*\([^)\n]{0,120}getParameter|"
             r"\bFile\s*\(\s*[^)\n]{0,80}call\.parameters"), MEDIA,
          "Ruta de archivo armada con datos de la petición (path traversal)",
          "Podría pedir rutas con subir-carpeta (..) para leer o escribir archivos fuera de la carpeta prevista, como configuración o claves.",
          "Normaliza la ruta y comprueba que sigue dentro de la carpeta base (toRealPath().startsWith(base)); usa solo el nombre del archivo.",
          ("A01:2021", "CWE-22", "ASVS-V12.3.1"), "Una ruta de archivo se arma con un valor que viene de la petición.",
          sin=_r(r"normalize\(\)|toRealPath|getCanonicalPath")),
]

# Lo que ya hacían las reglas de cripto y llaves (regla -> categoría, estándar, ataque, solución). Se les añade tras ejecutarlas.
EXISTENTES = {
    "kdf": ("cripto", ("MASVS-CRYPTO-1", "A02:2021", "CWE-916", "ASVS-V2.4.1"),
            "Con la base o el archivo cifrado en su poder, podría probar contraseñas a gran velocidad (fuerza bruta offline); cuanto más barato el KDF, más rápido.",
            "Sube los parámetros del KDF (Argon2id con memoria ≥ 19 MiB y t ≥ 2, o PBKDF2 ≥ 600 000 iteraciones) y exige contraseñas largas."),
    "random": ("cripto", ("MASVS-CRYPTO-1", "A02:2021", "CWE-338", "ASVS-V6.3.1"),
               "Si un valor de seguridad sale de un generador predecible, podría adivinar el siguiente (tokens, claves, códigos).",
               "Usa el generador seguro del sistema (SecureRandom, secrets, Random.secure, crypto.randomBytes) para todo lo que protege algo."),
    "nonce": ("cripto", ("MASVS-CRYPTO-1", "A02:2021", "CWE-323", "ASVS-V6.2.5"),
              "Reutilizar un nonce/IV con la misma llave puede revelar el contenido o permitir falsificar mensajes cifrados.",
              "Genera un nonce/IV nuevo y aleatorio por cada cifrado con un generador seguro y guárdalo junto al texto cifrado."),
    "generador": ("cripto", ("MASVS-CRYPTO-1", "A02:2021", "CWE-338"),
                  "Un generador no seguro pasado a una función de nonces o llaves vuelve predecible lo que debería ser aleatorio.",
                  "Pasa siempre un generador seguro (SecureRandom / Random.secure) y haz que la función lo exija."),
    "comparacion": ("cripto", ("A02:2021", "CWE-208", "ASVS-V6.2.1"),
                    "Midiendo pequeñas diferencias de tiempo podría ir adivinando un token o firma byte a byte.",
                    "Compara secretos con una función de tiempo constante (hmac.compare_digest, MessageDigest.isEqual)."),
    "secreto": ("llaves-secretos", ("A07:2021", "CWE-798", "ASVS-V2.10.4", "MASVS-CRYPTO-2"),
                "Cualquiera con acceso al código o al paquete de la app podría extraer el secreto y usarlo como si fuera tuyo.",
                "Quita el secreto del código: guárdalo en variables de entorno o un gestor de secretos, y rota el que ya se expuso."),
    "archivo-llave": ("llaves-secretos", ("A02:2021", "CWE-312", "MASVS-CRYPTO-2", "ASVS-V6.4.1"),
                      "Quien obtenga el repositorio o la copia del proyecto se llevaría también las llaves.",
                      "Saca las llaves del repositorio (.gitignore), rota las expuestas y guárdalas en un gestor de secretos o en el almacén seguro del sistema."),
    "servidor": ("control-acceso", ("A01:2021", "CWE-306", "ASVS-V4.1.1"),
                 "Cualquier programa del equipo o de la red (según dónde escuche) podría llamar al servicio sin identificarse.",
                 "Exige un token o una firma en cada petición, escucha solo en 127.0.0.1 y comprueba el encabezado Host."),
    "restaurar": ("almacenamiento", ("A04:2021", "CWE-1328", "MASVS-STORAGE-2"),
                  "Con una copia vieja guardada, podría hacer que la app vuelva a un estado anterior (PIN o parámetros más débiles, datos borrados).",
                  "Guarda en la copia una versión y un contador que solo suba, y rechaza restaurar una copia más vieja que lo local."),
}

# Alias de reglas existentes que comparten ficha
EXISTENTES["servidor/comparación"] = EXISTENTES["servidor"]

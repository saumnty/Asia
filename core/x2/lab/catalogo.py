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
    "carga-archivos": ("Carga de archivos (subidas)", (PYTHON, JS, JAVA, KOTLIN),
                       "Veo que se guarda el archivo con el nombre que manda el cliente o sin filtro de tipo en la misma línea; no sé qué comprueba el resto "
                       "de la app (antivirus, carpeta aislada, límites del servidor)."),
    "secretos-respuesta": ("Secretos en las respuestas", (PYTHON, JS, JAVA, KOTLIN),
                           "Solo veo valores con nombre de secreto escritos dentro de la respuesta; un secreto con otro nombre, o un objeto entero que lo "
                           "lleve dentro, no lo veo."),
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
    archivo_sin: re.Pattern = None   # …y no debe contener esto (p. ej. jwt.verify)
    ambito: re.Pattern = None        # además la función que contiene la línea debe contener esto (entrada del usuario)
    sin_ambito: re.Pattern = None    # …y no debe contener esto (lista de permitidos, comprobación de dueño)
    sube: re.Pattern = None          # si sale en la línea o cerca, sube a ALTA
    nombre: re.Pattern = None        # solo para archivos de configuración con este nombre
    dudoso: bool = True


LIT = r'(?:"[^"\n]{0,500}"|' + r"'[^'\n]{0,500}')"      # un literal de texto completo (con comillas dobles o simples)


def _r(texto, flags=0):
    return re.compile(texto.replace("@LIT", LIT), flags)


ENTRADA = _r(r"(?i)request\b|\breq\.|params|getParameter|@RequestParam|@PathVariable|@RequestBody|\binput\s*\(|argv|\.body\b|"
             r"\.query\b|\.args\b|\.form\b|\bcall\.|queryParameters|\$_(?:GET|POST)|\bargs\.get|\.GET\b|\.POST\b")
ENTRADA_WEB = _r(r"(?i)request\.(?:args|form|json|values|GET|POST|data|query_params|path_params|body|headers|cookies|files)|\breq\.(?:query|body|params|headers)|getParameter|"
                 r"@RequestParam|@PathVariable|@RequestBody|\bcall\.(?:parameters|receive)|queryParameters|\$_(?:GET|POST)|\bQuery\(|\bBody\(|\bForm\(")
SQL = _r(r"(?i)\b(?:select|insert\s+into|update|delete\s+from|where|drop\s+table|union)\b")

_SQL_ASIGNA = (r"(?i)\b[\w.]{0,30}?(?:sql|query|consulta|stmt|statement)\w{0,20}\s*(?:=|\+=)\s*(?:f?(?:@LIT|`[^`\n]{0,300}`)\s*(?:\+|%\s*[\w(]|\.format\s*\()|"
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
          ambito=ENTRADA_WEB, sin_ambito=_r(r"(?i)allowlist|whitelist|allowed_hosts|allowed_domains|ALLOWED_|urlparse\([^)\n]{0,60}\)\.(?:hostname|netloc)\s+in|is_private|ip_address")),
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
          sin=_r(r"secure_filename|send_from_directory|is_relative_to|realpath"), ambito=ENTRADA_WEB),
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

# ---------------------------------------------------------------------- tramo 2: autenticación, acceso, configuración, móvil, transporte, cripto
_SECRETO_FIJO = r"(?!(?:\"\"|''))@LIT"
_NOTAS_CRIPTO = ("MASVS-CRYPTO-1", "A02:2021", "CWE-327", "ASVS-V6.2.5")
_CREDENCIALES = _r(r"(?i)supports_credentials\s*=\s*True|allow_credentials\s*=\s*True|CORS_ALLOW_CREDENTIALS\s*=\s*True|credentials\s*:\s*true|"
                   r"Allow-Credentials|allowCredentials\s*\(\s*true|setAllowCredentials\s*\(\s*true|allowCredentials\s*=\s*true")
_CORS_ATAQUE = ("Una página web de cualquier sitio, abierta por un usuario con sesión iniciada, podría hacer peticiones a tu servicio y leer las respuestas "
                "con los datos de esa persona.")
_CORS_FIX = "Permite solo los orígenes que necesitas (lista cerrada, no «*») y no reflejes el origen que llega; no combines credenciales con comodines."

REGLAS += [
    # ---- autenticación y sesiones
    Regla("auth-clave-en-codigo", "autenticacion-sesiones", TODOS,
          _r(r"(?i)\b(?:password|passwd|pwd|pass|contrase\w{0,6})\w{0,10}\s*(?:==|===|!=|!==)\s*@LIT|@LIT\s*(?:==|===)\s*\w{0,20}(?:password|passwd|pwd)\w*|"
             r"\b(?:password|passwd|pwd|pass)\w{0,10}\.equals\s*\(\s*\"[^\"\n]{3,}\""), ALTA,
          "Contraseña comparada con un texto fijo del código",
          "Quien lea el código o el paquete de la app (o lo descompile) vería la contraseña y entraría sin más.",
          "Guarda un hash lento de la contraseña (Argon2id/bcrypt) en la base y compara contra eso; no pongas credenciales de acceso en el código.",
          ("A07:2021", "CWE-798", "ASVS-V2.10.4"), "Una variable de contraseña se compara con un literal.",
          sin=_r(r"(?i)(?:type|mode|field|label|hint|kind|input|obscure)\w{0,12}\s*(?:==|===)|(?:==|===)\s*[\"'](?:password|text|\*+)[\"']|==\s*[\"']{2}")),
    Regla("auth-jwt-sin-verificar-py", "autenticacion-sesiones", (PYTHON,),
          _r(r"\bjwt\.decode\s*\([^)\n]{0,250}(?:verify\s*=\s*False|verify_signature[\"']?\s*:\s*False|algorithms\s*=\s*\[\s*[\"']none)"), ALTA,
          "JWT leído sin verificar la firma", "Podría fabricar un token con cualquier contenido (otro usuario, rol de administrador) y el servidor lo aceptaría.",
          "Verifica siempre la firma con la llave y fija la lista de algoritmos permitidos (nunca none).",
          ("A07:2021", "CWE-347", "ASVS-V3.5.3"), "jwt.decode se llama sin verificar la firma o aceptando el algoritmo none."),
    Regla("auth-jwt-sin-verificar-js", "autenticacion-sesiones", (JS,),
          _r(r"\bjwt\.decode\s*\(|\balgorithms?\s*:\s*\[?\s*[\"']none[\"']"), MEDIA,
          "JWT leído sin verificar la firma (o con algoritmo none)", "Podría fabricar un token con cualquier contenido y el servidor lo aceptaría.",
          "Usa jwt.verify con la llave y una lista fija de algoritmos permitidos; decode solo lee y no comprueba nada.",
          ("A07:2021", "CWE-347", "ASVS-V3.5.3"), "jwt.decode no comprueba la firma, y en este archivo no vi jwt.verify.",
          archivo_sin=_r(r"jwt\.verify|jsonwebtoken|passport-jwt|expressjwt|express-jwt")),
    Regla("auth-cookie-sin-banderas", "autenticacion-sesiones", (PYTHON, JS, JAVA, KOTLIN),
          _r(r"\bSESSION_COOKIE_(?:SECURE|HTTPONLY)\s*[=:]\s*False|\bCSRF_COOKIE_SECURE\s*=\s*False|\bset_cookie\s*\([^)\n]{0,200}(?:secure\s*=\s*False|httponly\s*=\s*False)|"
             r"\b(?:secure|httpOnly)\s*:\s*false\b|\bsetHttpOnly\s*\(\s*false|\bsetSecure\s*\(\s*false|\bhttpOnly\s*=\s*false\b|\bsecure\s*=\s*false\b"), MEDIA,
          "Cookie de sesión sin Secure o sin HttpOnly",
          "Sin HttpOnly, un script inyectado en la página podría leer la cookie y robar la sesión; sin Secure, alguien en la misma red podría verla si hay una carga por http.",
          "Marca la cookie de sesión con Secure, HttpOnly y SameSite=Lax o Strict.", ("A05:2021", "CWE-614", "CWE-1004", "ASVS-V3.4.1", "ASVS-V3.4.2"),
          "Una cookie se configura con secure o httpOnly en falso.", archivo_tiene=_r(r"(?i)cookie|session")),
    Regla("auth-secreto-fijo", "autenticacion-sesiones", (PYTHON, JS, JAVA, KOTLIN),
          _r(r"(?i)\b(?:SECRET_KEY|app\.secret_key|JWT_?SECRET\w{0,12}|session_?secret\w{0,8}|jwt_?key|signing_?key)[\"']?\]?\s*[=:]\s*" + _SECRETO_FIJO +
             r"|(?i:\bsecret\s*:\s*)" + _SECRETO_FIJO), ALTA,
          "Llave de firma de sesiones o tokens escrita en el código",
          "Con esa llave podría firmar sesiones o tokens propios y hacerse pasar por cualquier usuario.",
          "Lee la llave de una variable de entorno o gestor de secretos, genérala larga y aleatoria, y rota la que ya quedó en el repositorio.",
          ("A07:2021", "CWE-798", "ASVS-V2.10.4", "ASVS-V3.5.3"), "Una llave de sesiones o JWT se asigna a un texto fijo.",
          sin=_r(r"(?i)os\.environ|getenv|process\.env|config\(|System\.getenv|\$\{|<%|YOUR_|CHANGE_?ME|xxx|example"),
          archivo_tiene=_r(r"(?i)flask|django|session|jwt|jsonwebtoken|spring|cookie|token")),
    Regla("auth-hash-debil-py", "cripto", (PYTHON,),
          _r(r"\bhashlib\.(?:md5|sha1)\s*\("), MEDIA, "MD5 o SHA-1 usado con contraseñas",
          "Con la base filtrada, podría descubrir contraseñas a muy alta velocidad porque estos hashes son rápidos y están en tablas ya calculadas.",
          "Guarda las contraseñas con Argon2id, scrypt o bcrypt (con sal propia), nunca con MD5/SHA-1/SHA-256 directos.",
          ("MASVS-CRYPTO-1", "A02:2021", "CWE-328", "CWE-916", "ASVS-V2.4.1"), "Se usa MD5/SHA-1 junto a algo llamado contraseña.",
          y=_r(r"(?i)pass|pwd|contrase")),
    Regla("auth-hash-debil-jvm", "cripto", JVM,
          _r(r"\bMessageDigest\.getInstance\s*\(\s*\"(?:MD5|SHA-?1)\"\s*\)"), MEDIA, "MD5 o SHA-1 usado con contraseñas",
          "Con la base filtrada, podría descubrir contraseñas a muy alta velocidad porque estos hashes son rápidos y están en tablas ya calculadas.",
          "Guarda las contraseñas con Argon2id, scrypt o bcrypt (con sal propia), nunca con MD5/SHA-1/SHA-256 directos.",
          ("MASVS-CRYPTO-1", "A02:2021", "CWE-328", "CWE-916", "ASVS-V2.4.1"), "Se usa MD5/SHA-1 junto a algo llamado contraseña.",
          y=_r(r"(?i)pass|pwd|contrase")),
    Regla("auth-hash-debil-js", "cripto", (JS,),
          _r(r"\bcreateHash\s*\(\s*@LIT\s*\)"), MEDIA, "MD5 o SHA-1 usado con contraseñas",
          "Con la base filtrada, podría descubrir contraseñas a muy alta velocidad porque estos hashes son rápidos.",
          "Guarda las contraseñas con Argon2id, scrypt o bcrypt (con sal propia).", ("MASVS-CRYPTO-1", "A02:2021", "CWE-328", "CWE-916", "ASVS-V2.4.1"),
          "Se usa un hash rápido junto a algo llamado contraseña.", y=_r(r"(?i)pass|pwd"), sin=_r(r"sha-?(?:256|384|512)|sha3")),
    Regla("auth-hash-debil-dart", "cripto", (DART,),
          _r(r"\b(?:md5|sha1)\.convert\s*\("), MEDIA, "MD5 o SHA-1 usado con contraseñas",
          "Con la base o el archivo filtrado, podría descubrir contraseñas a muy alta velocidad porque estos hashes son rápidos.",
          "Deriva la llave o el hash con Argon2id, scrypt o PBKDF2 con muchas iteraciones.", ("MASVS-CRYPTO-1", "A02:2021", "CWE-328", "CWE-916", "ASVS-V2.4.1"),
          "Se usa MD5/SHA-1 junto a algo llamado contraseña.", y=_r(r"(?i)pass|pwd|contrase")),

    # ---- criptografía: modos y algoritmos débiles
    Regla("cripto-modo-debil-jvm", "cripto", JVM,
          _r(r"\bCipher\.getInstance\s*\(\s*\"(?:AES|DES|DESede|RC4|RC2|Blowfish)(?:/ECB/\w{1,20})?\"\s*\)|\bCipher\.getInstance\s*\(\s*\"[^\"\n]{0,30}/ECB/|"
             r"\bCipher\.getInstance\s*\(\s*\"(?:DES|DESede|RC4|RC2|Blowfish)\b"), MEDIA,
          "Cifrado con modo ECB o algoritmo antiguo",
          "En ECB, bloques iguales dan cifrado igual: podría ver patrones en lo cifrado, reordenar o repetir bloques; DES/RC4 se pueden romper con medios modestos.",
          "Usa AES-GCM o ChaCha20-Poly1305 con un nonce nuevo por cada cifrado.", _NOTAS_CRIPTO, "Cipher.getInstance elige ECB (o el modo por defecto, que es ECB) o un algoritmo antiguo."),
    Regla("cripto-modo-debil-py", "cripto", (PYTHON,),
          _r(r"\bAES\.MODE_ECB|\bDES3?\.new\s*\(|\bARC[24]\.new\s*\(|\bBlowfish\.new\s*\(|\balgorithms\.(?:TripleDES|ARC4|Blowfish|CAST5)\b|\bmodes\.ECB\s*\("), MEDIA,
          "Cifrado con modo ECB o algoritmo antiguo",
          "En ECB, bloques iguales dan cifrado igual: podría ver patrones en lo cifrado, reordenar o repetir bloques; DES/RC4 se pueden romper con medios modestos.",
          "Usa AES-GCM o ChaCha20-Poly1305 (cryptography.hazmat o Fernet) con un nonce nuevo por cada cifrado.", _NOTAS_CRIPTO,
          "Se elige ECB o un algoritmo antiguo."),
    Regla("cripto-modo-debil-js", "cripto", (JS,),
          _r(r"\bcreateCipher\s*\(|\bcreateDecipher\s*\(|\bcreateCipheriv\s*\(\s*@LIT|\bAES-\d{3}-ECB\b"), MEDIA,
          "Cifrado con modo ECB, algoritmo antiguo o createCipher (sin IV)",
          "Sin IV propio o con ECB, lo cifrado deja ver patrones y, repetido, se puede comparar entre mensajes.",
          "Usa createCipheriv con aes-256-gcm y un IV aleatorio nuevo por mensaje.", _NOTAS_CRIPTO, "Se usa createCipher, ECB o un algoritmo antiguo.",
          sin=_r(r"(?i)aes-\d+-(?:gcm|ccm|ctr|cbc)|chacha20")),
    Regla("cripto-modo-debil-dart", "cripto", (DART,),
          _r(r"\bAESMode\.ecb\b"), MEDIA, "Cifrado con modo ECB",
          "En ECB, bloques iguales dan cifrado igual: podría ver patrones en lo cifrado o reordenar bloques.",
          "Usa AES-GCM (AESMode.gcm con un IV aleatorio nuevo por mensaje) o cryptography/AesGcm.", _NOTAS_CRIPTO, "Se elige el modo ECB."),
    Regla("cripto-math-random-js", "cripto", (JS,),
          _r(r"(?i)\b\w{0,12}(?:token|secret|password|session|nonce|otp|salt|apikey|resetcode|pin)\w{0,12}\s*[=:][^\n]{0,80}\bMath\.random\s*\(\s*\)"), MEDIA,
          "Valor de seguridad generado con Math.random",
          "Math.random es predecible: viendo algunos valores podría deducir los siguientes y adivinar un token o código.",
          "Usa crypto.randomBytes / crypto.randomUUID o crypto.getRandomValues.", ("MASVS-CRYPTO-1", "A02:2021", "CWE-338", "ASVS-V6.3.1"),
          "Un valor que parece de seguridad se asigna desde Math.random."),

    # ---- control de acceso
    Regla("acceso-csrf-apagado", "control-acceso", (PYTHON, JS, JAVA, KOTLIN),
          _r(r"\bWTF_CSRF_ENABLED\s*=\s*False|\bWTF_CSRF_CHECK_DEFAULT\s*=\s*False|@csrf_exempt\b|\bcsrf\.exempt\s*\(|\bcsrf\s*\(\s*\)\s*\.\s*disable\b|\bcsrf\s*\([^)\n]{0,80}\bdisable\b|"
             r"\bcsrf\s*->[^\n]{0,60}\bdisable\b|\bcsrf\s*\{\s*disable\s*\(|\bcsrf\s*\(\s*AbstractHttpConfigurer::disable"), MEDIA,
          "Protección CSRF apagada",
          "Una página maliciosa, visitada por alguien con sesión iniciada, podría lanzar acciones en su nombre (cambiar datos, transferir) sin que se dé cuenta.",
          "Deja activo el CSRF para sesiones con cookies (token anti-CSRF o SameSite); solo es razonable apagarlo en APIs sin cookies que usan tokens en cabeceras.",
          ("A01:2021", "CWE-352", "ASVS-V4.2.2"), "La protección CSRF se desactiva o se exime."),
    Regla("acceso-permitir-todo", "control-acceso", JVM,
          _r(r"\.anyRequest\s*\(\s*\)\s*\.permitAll\s*\(|\.(?:antMatchers|requestMatchers)\s*\(\s*\"/\*\*\"\s*\)\s*\.permitAll\s*\("), MEDIA,
          "Todas las rutas se dejan sin autenticar (permitAll)",
          "Cualquiera que alcance el servidor podría llamar a toda la API sin identificarse.",
          "Exige autenticación por defecto (anyRequest().authenticated()) y deja abiertas solo las rutas públicas que nombres una por una.",
          ("A01:2021", "CWE-862", "ASVS-V4.1.1"), "La configuración de seguridad permite todas las peticiones."),

    # ---- configuración
    Regla("config-debug-py", "configuracion", (PYTHON,),
          _r(r"\.run\s*\([^)\n]{0,150}\bdebug\s*=\s*True|^\s*(?:app\.)?debug\s*=\s*True\b|^\s*DEBUG\s*=\s*True\b|app\.config\s*\[\s*[\"']DEBUG[\"']\s*\]\s*=\s*True|"
             r"\bFLASK_DEBUG[\"']?\s*[=:]\s*[\"']?1"), MEDIA,
          "Modo debug encendido",
          "El depurador interactivo o las páginas de error detalladas podrían dejar ver el código, variables, rutas internas y, en algunos servidores, ejecutar código.",
          "Apaga el debug fuera del desarrollo: léelo de una variable de entorno y déjalo en falso por defecto.",
          ("A05:2021", "CWE-489", "ASVS-V14.3.2"), "El modo debug está en True.", sube=_r(r"0\.0\.0\.0")),
    Regla("config-hosts-py", "configuracion", (PYTHON,),
          _r(r"\bALLOWED_HOSTS\s*=\s*\[\s*[\"']\*[\"']\s*\]"), MEDIA, "Django acepta cualquier Host",
          "Podría mandar peticiones con un Host falso para envenenar enlaces (restablecer contraseña, caché) con su dominio.",
          "Pon en ALLOWED_HOSTS solo los dominios reales del servicio.", ("A05:2021", "CWE-16", "ASVS-V14.5.3"), "ALLOWED_HOSTS es [*]."),
    Regla("config-cors-py", "configuracion", (PYTHON,),
          _r(r"\bCORS\s*\(\s*app\s*\)|\bCORS_ORIGIN_ALLOW_ALL\s*=\s*True|\bCORS_ALLOW_ALL_ORIGINS\s*=\s*True|\borigins\s*=\s*[\"']\*[\"']|"
             r"\ballow_origins\s*=\s*\[\s*[\"']\*[\"']|[\"']origins[\"']\s*:\s*\[?\s*[\"']\*[\"']|Access-Control-Allow-Origin[\"']\s*(?:,|:|\]\s*=)\s*[\"']\*[\"']"), MEDIA,
          "CORS abierto a cualquier origen", _CORS_ATAQUE, _CORS_FIX, ("A05:2021", "CWE-942", "ASVS-V14.5.3"),
          "CORS se abre a todos los orígenes.", sube=_CREDENCIALES),
    Regla("config-cors-js", "configuracion", (JS,),
          _r(r"\bcors\s*\(\s*\)|\borigin\s*:\s*(?:true|[\"']\*[\"'])|Access-Control-Allow-Origin[\"']\s*,\s*(?:[\"']\*[\"']|req\.headers\.origin)"), MEDIA,
          "CORS abierto a cualquier origen", _CORS_ATAQUE, _CORS_FIX, ("A05:2021", "CWE-942", "ASVS-V14.5.3"),
          "CORS se abre a todos los orígenes.", sube=_CREDENCIALES, archivo_tiene=_r(r"cors|Access-Control")),
    Regla("config-cors-jvm", "configuracion", JVM,
          _r(r"@CrossOrigin(?:\s*$|\s*\(\s*\)|\s*\(\s*(?:value\s*=|origins\s*=)?\s*\{?\s*\"\*\")|\ballowedOrigins\s*\(\s*\"\*\"|\ballowedOriginPatterns\s*\(\s*\"\*\"|"
             r"\baddAllowedOrigin\s*\(\s*\"\*\"|\banyHost\s*\(\s*\)"), MEDIA,
          "CORS abierto a cualquier origen", _CORS_ATAQUE, _CORS_FIX, ("A05:2021", "CWE-942", "ASVS-V14.5.3"),
          "CORS se abre a todos los orígenes.", sube=_CREDENCIALES),
    Regla("config-stacktrace", "configuracion", (CONFIG,),
          _r(r"^\s*server\.error\.include-(?:stacktrace|message|exception)\s*[=:]\s*(?:always|true)|^\s*spring\.h2\.console\.enabled\s*[=:]\s*true|"
             r"^\s*management\.endpoints?\.web\.exposure\.include\s*[=:]\s*[\"']?\*|^\s*management\.endpoint\.(?:env|heapdump|shutdown)\.enabled\s*[=:]\s*true|"
             r"^\s*debug\s*[=:]\s*true"), MEDIA,
          "Spring expone detalles internos (stacktrace, consola H2 o endpoints de gestión)",
          "Podría leer errores con rutas y versiones, entrar a la consola de la base o consultar endpoints que revelan configuración y memoria.",
          "Deja los detalles de error en never/on-param, apaga la consola H2 y expón solo los endpoints de gestión necesarios, protegidos.",
          ("A05:2021", "CWE-200", "CWE-489", "ASVS-V14.3.2"), "El archivo de configuración enciende un detalle de depuración o gestión.",
          nombre=_r(r"^application|^bootstrap")),
    Regla("config-cookie-spring", "autenticacion-sesiones", (CONFIG,),
          _r(r"^\s*server\.servlet\.session\.cookie\.(?:secure|http-only)\s*[=:]\s*false"), MEDIA, "Cookie de sesión sin Secure o sin HttpOnly",
          "Sin HttpOnly, un script inyectado podría leer la cookie; sin Secure, alguien en la red podría verla en una carga por http.",
          "Pon secure y http-only en true.", ("A05:2021", "CWE-614", "CWE-1004", "ASVS-V3.4.1", "ASVS-V3.4.2"),
          "La cookie de sesión se configura sin secure o http-only.", nombre=_r(r"^application|^bootstrap")),
    Regla("config-secreto-fijo", "llaves-secretos", (CONFIG,),
          _r(r"(?i)^\s*[\w.-]{0,60}(?:password|secret|api[_-]?key|token|private[_-]?key)[\w.-]{0,30}\s*[=:]\s*(?!\$\{|[\"']?\s*$|\*{3}|<|#)[^\s#]{4,}"), MEDIA,
          "Credencial escrita en un archivo de configuración",
          "Quien tenga el repositorio o el paquete (o una copia de seguridad) leería la credencial y la usaría como si fuera tuya.",
          "Quita la credencial del archivo: usa variables de entorno o un gestor de secretos y rota la que ya se expuso.",
          ("A07:2021", "CWE-798", "ASVS-V2.10.4"), "Una clave tipo password/secret/token trae un valor fijo en la configuración.",
          nombre=_r(r"^application|^bootstrap"), sin=_r(r"(?i)changeme|placeholder|example|your[_-]|dummy|\$\{")),

    # ---- transporte (TLS)
    Regla("tls-apagado-py", "transporte", (PYTHON,),
          _r(r"\bverify\s*=\s*False\b|\bssl\._create_unverified_context\b|\bCERT_NONE\b|\bcheck_hostname\s*=\s*False\b"), ALTA,
          "Verificación de certificados TLS apagada",
          "Alguien en la misma red (wifi pública, proxy) podría hacerse pasar por el servidor y leer o cambiar todo lo que viaja, incluidas contraseñas.",
          "Deja la verificación activa; si el servidor usa un certificado propio, añade su CA al almacén de confianza en vez de apagar la comprobación.",
          ("A02:2021", "CWE-295", "ASVS-V9.1.1", "MASVS-NETWORK-1"), "La verificación del certificado o del nombre del servidor está apagada.",
          archivo_tiene=_r(r"requests|httpx|urllib|ssl|aiohttp|http\.client"), sin=_r(r"(?i)jwt")),
    Regla("tls-apagado-js", "transporte", (JS,),
          _r(r"\brejectUnauthorized\s*:\s*false|NODE_TLS_REJECT_UNAUTHORIZED[\"']?\s*\]?\s*=\s*[\"']?0|\bstrictSSL\s*:\s*false"), ALTA,
          "Verificación de certificados TLS apagada",
          "Alguien en la misma red (wifi pública, proxy) podría hacerse pasar por el servidor y leer o cambiar todo lo que viaja.",
          "Deja la verificación activa; si el servidor usa un certificado propio, añade su CA en vez de apagar la comprobación.",
          ("A02:2021", "CWE-295", "ASVS-V9.1.1", "MASVS-NETWORK-1"), "La verificación del certificado está apagada."),
    Regla("tls-apagado-jvm", "transporte", JVM,
          _r(r"\bNoopHostnameVerifier\b|\bALLOW_ALL_HOSTNAME_VERIFIER\b|\bTrustAllCerts\b|\btrustAllCerts\b|\bInsecureTrustManagerFactory\b|"
             r"\bHostnameVerifier\s*\{[^}\n]{0,80}\btrue\b|\bhostnameVerifier\s*\{\s*_\s*,\s*_\s*->\s*true|\bcheckServerTrusted\s*\([^)\n]{0,100}\)\s*(?:throws[^{\n]{0,40})?\{\s*\}"), ALTA,
          "Verificación de certificados TLS apagada",
          "Alguien en la misma red (wifi pública, proxy) podría hacerse pasar por el servidor y leer o cambiar todo lo que viaja.",
          "Usa el almacén de confianza del sistema; si necesitas un certificado propio, fija su huella (pinning) en lugar de aceptar todo.",
          ("A02:2021", "CWE-295", "ASVS-V9.1.1", "MASVS-NETWORK-1"), "Se instala un verificador de certificados o de nombres que acepta todo."),
    Regla("tls-webview-proceed", "transporte", JVM,
          _r(r"\.proceed\s*\(\s*\)"), ALTA, "El WebView sigue adelante ante un error de certificado",
          "Alguien en la misma red podría presentar un certificado falso y la página lo aceptaría, leyendo lo que el usuario escriba.",
          "En onReceivedSslError llama a cancel() y muestra un aviso; no continúes.", ("A02:2021", "CWE-295", "MASVS-NETWORK-1"),
          "onReceivedSslError llama a proceed().", ambito=_r(r"onReceivedSslError")),
    Regla("tls-apagado-dart", "transporte", (DART,),
          _r(r"\bbadCertificateCallback\b[^\n]{0,100}(?:=>\s*true|return\s+true)"), ALTA, "Verificación de certificados TLS apagada",
          "Alguien en la misma red (wifi pública, proxy) podría hacerse pasar por el servidor y leer o cambiar todo lo que viaja.",
          "Quita badCertificateCallback o decide según la huella de tu propio certificado, no aceptes todos.",
          ("A02:2021", "CWE-295", "ASVS-V9.1.1", "MASVS-NETWORK-1"), "badCertificateCallback devuelve true siempre."),
    Regla("http-claro", "transporte", TODOS,
          _r(r"[\"']http://(?!localhost|127\.|10\.0\.2\.2|0\.0\.0\.0|192\.168\.|\[::1\]|www\.w3\.org|schemas\.|[\w.-]{0,40}\.(?:test|example|invalid|local)\b|example\.|"
             r"www\.apple\.com|maven\.apache|xmlns|json-schema)[\w.-]{3,}"), BAJA,
          "Dirección http:// sin cifrar", "Alguien en la misma red podría leer o cambiar lo que viaja por esa conexión.",
          "Usa https:// y, en Android, no permitas tráfico en claro (cleartextTrafficPermitted en false).",
          ("A02:2021", "CWE-319", "ASVS-V9.1.1", "MASVS-NETWORK-1"), "Hay una URL http:// que no es de la máquina local.",
          sin=_r(r"(?i)xmlns|doctype|license|licence|apache\.org|w3\.org|namespace|<!--|@see|schema")),

    # ---- almacenamiento y plataforma móvil
    Regla("almacen-prefs-secreto-jvm", "almacenamiento", JVM,
          _r(r"(?i)\.put(?:String)\s*\(\s*\"[^\"\n]{0,40}(?:password|passwd|pwd|pin|token|secret|api_?key|jwt|refresh|session|auth)[^\"\n]{0,40}\""), MEDIA,
          "Un secreto se guarda en SharedPreferences sin cifrar",
          "Con el teléfono desbloqueado, con root, o desde una copia de seguridad, podría leer el archivo de preferencias y llevarse la sesión o la contraseña.",
          "Guarda secretos con EncryptedSharedPreferences o Android Keystore, no en preferencias normales.",
          ("MASVS-STORAGE-1", "A02:2021", "CWE-312", "CWE-922"), "Una clave con nombre de secreto se escribe en las preferencias.",
          archivo_tiene=_r(r"SharedPreferences|getSharedPreferences|PreferenceManager"), sin=_r(r"Encrypted")),
    Regla("almacen-prefs-secreto-dart", "almacenamiento", (DART,),
          _r(r"(?i)\.setString\s*\(\s*@LIT"), MEDIA, "Un secreto se guarda en shared_preferences sin cifrar",
          "Con el teléfono desbloqueado, con root, o desde una copia de seguridad, podría leer el archivo de preferencias y llevarse la sesión o la contraseña.",
          "Guarda secretos con flutter_secure_storage (Keystore/Keychain), no con shared_preferences.",
          ("MASVS-STORAGE-1", "A02:2021", "CWE-312", "CWE-922"), "Una clave con nombre de secreto se escribe con shared_preferences.",
          archivo_tiene=_r(r"shared_preferences|SharedPreferences"),
          y=_r(r"(?i)\.setString\s*\(\s*[\"'][^\"'\n]{0,40}(?:password|passwd|pwd|pin|token|secret|api_?key|jwt|refresh|session|auth)")),
    Regla("almacen-publico", "almacenamiento", (DART, KOTLIN, JAVA),
          _r(r"\bMODE_WORLD_(?:READABLE|WRITEABLE)\b|\bgetExternalStoragePublicDirectory\s*\(|\bEnvironment\.getExternalStorageDirectory\s*\(|"
             r"\bgetExternalStorageDirectory\s*\(|\bgetExternalFilesDirs?\s*\("), MEDIA,
          "Datos en almacenamiento visible para otras apps",
          "Otra app con permiso de almacenamiento (o alguien que conecte el teléfono a un equipo) podría leer o cambiar esos archivos.",
          "Guarda los datos privados en el almacenamiento interno de la app (filesDir / getApplicationSupportDirectory) y cífralos si son sensibles.",
          ("MASVS-STORAGE-2", "A02:2021", "CWE-276", "CWE-922"), "Se usa un modo o carpeta de almacenamiento accesible a otras apps."),
    Regla("webview-js", "plataforma-movil", (DART, KOTLIN, JAVA),
          _r(r"\bsetJavaScriptEnabled\s*\(\s*true|\bjavaScriptEnabled\s*=\s*true|\bJavaScriptMode\.unrestricted\b|\bjavascriptMode\s*:\s*JavascriptMode\.unrestricted"), BAJA,
          "WebView con JavaScript habilitado",
          "Si el WebView carga una página que no controlas (o con contenido inyectado), su script podría actuar dentro de la app.",
          "Habilita JavaScript solo si hace falta, carga únicamente tus propias páginas por https y limita los puentes nativos.",
          ("MASVS-PLATFORM-2", "A05:2021", "CWE-79"), "Se activa JavaScript en un WebView."),
    Regla("webview-puente", "plataforma-movil", (DART, KOTLIN, JAVA),
          _r(r"\baddJavascriptInterface\s*\(|\bsetAllowUniversalAccessFromFileURLs\s*\(\s*true|\bsetAllowFileAccessFromFileURLs\s*\(\s*true|\bsetAllowFileAccess\s*\(\s*true|"
             r"\bJavascriptChannel\s*\("), MEDIA,
          "WebView con puente nativo o acceso a archivos",
          "Una página o script no confiable cargado en el WebView podría llamar a funciones de la app o leer archivos locales.",
          "Quita el puente si no es imprescindible, exponlo solo a páginas propias, y desactiva el acceso a archivos.",
          ("MASVS-PLATFORM-2", "A05:2021", "CWE-749"), "El WebView expone un objeto nativo o abre el acceso a archivos."),
    Regla("webview-depuracion", "plataforma-movil", (DART, KOTLIN, JAVA),
          _r(r"\bsetWebContentsDebuggingEnabled\s*\(\s*true"), BAJA, "Depuración remota de WebView encendida",
          "Con un cable o un equipo conectado, podría inspeccionar el contenido del WebView y sus datos.",
          "Enciéndela solo en compilaciones de depuración (BuildConfig.DEBUG).", ("MASVS-PLATFORM-2", "CWE-489"),
          "Se habilita la depuración del WebView.", sin=_r(r"DEBUG|BuildConfig|isDebuggable")),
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

# ---------------------------------------------------------------------- carga de archivos y secretos en respuestas (clases propias del cruce de /laboratorio revisar)
_ATAQUE_CARGA = ("Podría subir un archivo con extensión o nombre peligroso (un script, un HTML con código, un nombre con subir-carpeta) para que el servidor "
                 "lo guarde donde luego se ejecuta, se sirve a otros o pisa un archivo propio.")
_FIX_CARGA = ("Genera tú el nombre (un UUID), limita extensión, tipo y tamaño con una lista de permitidos, guarda fuera de la carpeta web y no ejecutes "
              "ni sirvas lo subido con su tipo original.")
_ATAQUE_SECRETO_RESP = "Quien llame a ese endpoint (o vea el error) se llevaría contraseñas, claves o tokens que nunca debieron salir del servidor."
_FIX_SECRETO_RESP = "Devuelve solo los campos necesarios (un objeto de salida aparte), nunca contraseñas, claves ni tokens ajenos, y mensajes de error genéricos."
REGLAS += [
    Regla("carga-jvm", "carga-archivos", JVM,
          _r(r"\.transferTo\s*\([^;\n]{0,160}getOriginalFilename\s*\(\s*\)|"
             r"\b(?:new\s+File|Paths\.get|Path\.of)\s*\([^)\n]{0,120}getOriginalFilename\s*\(\s*\)|\.resolve\s*\(\s*[A-Za-z_]\w{0,20}\.getOriginalFilename\s*\(\s*\)"),
          MEDIA, "Archivo subido guardado con el nombre que manda el cliente",
          _ATAQUE_CARGA, _FIX_CARGA, ("A04:2021", "CWE-434", "CWE-22", "ASVS-V12.1.1"),
          "Se guarda un archivo subido usando getOriginalFilename() como parte de la ruta.",
          sin=_r(r"UUID|randomUUID|FilenameUtils\.getName|sanitiz|normalize\(\)")),
    Regla("carga-py", "carga-archivos", (PYTHON,),
          _r(r"\brequest\.files(?:\[[^\]\n]{1,40}\]|\.get\s*\([^)\n]{0,40}\))\s*\.save\s*\(|\b(?:file|archivo|upload|f)\.save\s*\([^)\n]{0,120}\.filename|"
             r"\bos\.path\.join\s*\([^)\n]{0,100}\b(?:file|archivo|upload|f)\.filename"),
          MEDIA, "Archivo subido guardado sin comprobar nombre ni tipo",
          _ATAQUE_CARGA, _FIX_CARGA, ("A04:2021", "CWE-434", "CWE-22", "ASVS-V12.1.1"),
          "Se guarda un archivo subido con .save() usando el nombre que manda el cliente.",
          sin=_r(r"secure_filename|uuid|allowed_file|ALLOWED_EXTENSIONS")),
    Regla("carga-js", "carga-archivos", (JS,),
          _r(r"\bmulter\s*\(\s*(?:\)|\{(?![^}\n]{0,200}fileFilter)[^}\n]{0,200}\}\s*\))|\breq\.files?\.\w{1,30}\.mv\s*\(|"
             r"\bfs\.(?:writeFile|writeFileSync|rename|renameSync|copyFile)\s*\([^)\n]{0,100}(?:originalname|req\.file\.name|file\.name)"),
          MEDIA, "Archivo subido guardado sin filtro de tipo ni nombre propio",
          _ATAQUE_CARGA, _FIX_CARGA, ("A04:2021", "CWE-434", "CWE-22", "ASVS-V12.1.1"),
          "Se recibe una subida con multer sin fileFilter, o se guarda con el nombre original del cliente.",
          sin=_r(r"fileFilter|uuid|randomUUID|path\.basename")),
    Regla("secreto-resp-py", "secretos-respuesta", (PYTHON,),
          _r(r"(?i)\bjsonify\s*\([^)\n]{0,200}\b(?:password|passwd|secret|api_?key|private_?key|token)\w{0,10}\b|"
             r"\breturn\s+\{[^}\n]{0,200}[\"'](?:password|passwd|secret\w{0,10}|api_?key|private_?key)[\"']\s*:|"
             r"\breturn\s+(?:jsonify\s*\(\s*)?(?:dict\s*\(\s*)?os\.environ\b|(?:Response|HttpResponse)\s*\(\s*(?:traceback\.format_exc|str\s*\(\s*e\s*\))"),
          MEDIA, "Un valor secreto o un error interno viaja en la respuesta",
          _ATAQUE_SECRETO_RESP, _FIX_SECRETO_RESP, ("A01:2021", "CWE-200", "CWE-209", "ASVS-V8.3.4"),
          "Se escribe en la respuesta un campo con nombre de secreto, el entorno o el detalle de un error.",
          sin=_r(r"(?i)\*{3}|redact|mask|\[REDACTED\]")),
    Regla("secreto-resp-js", "secretos-respuesta", (JS,),
          _r(r"(?i)\bres\.(?:json|send|status\s*\(\s*\d{3}\s*\)\.(?:json|send))\s*\(\s*(?:\{[^}\n]{0,200}\b(?:password|passwd|secret\w{0,10}|api_?key|private_?key)\b|"
             r"process\.env\b|(?:err|error|e)\.stack\b)"),
          MEDIA, "Un valor secreto o un error interno viaja en la respuesta",
          _ATAQUE_SECRETO_RESP, _FIX_SECRETO_RESP, ("A01:2021", "CWE-200", "CWE-209", "ASVS-V8.3.4"),
          "Se escribe en la respuesta un campo con nombre de secreto, el entorno o la traza de un error.",
          sin=_r(r"(?i)redact|mask|\[REDACTED\]|\*{3}")),
    Regla("secreto-resp-jvm", "secretos-respuesta", JVM,
          _r(r"(?i)\bResponseEntity\.(?:ok|status\s*\([^)\n]{0,20}\)\.body)\s*\([^;\n]{0,160}\b(?:get)?(?:password|passwd|secret|apiKey|privateKey)\w{0,10}\b|"
             r"\.put\s*\(\s*\"(?:password|passwd|secret\w{0,10}|api_?key|private_?key)\"\s*,|"
             r"\bprintStackTrace\s*\(\s*(?:response|resp|res)\.getWriter\s*\(\s*\)"),
          MEDIA, "Un valor secreto o un error interno viaja en la respuesta",
          _ATAQUE_SECRETO_RESP, _FIX_SECRETO_RESP, ("A01:2021", "CWE-200", "CWE-209", "ASVS-V8.3.4"),
          "Se devuelve en la respuesta un campo con nombre de secreto o el detalle de un error.",
          ambito=_r(r"@RestController|@Controller|@RequestMapping|@GetMapping|@PostMapping|HttpServletResponse|ResponseEntity|call\.respond"),
          sin=_r(r"(?i)\*{3}|redact|mask|\[REDACTED\]|@JsonIgnore")),
]

# Alias de reglas existentes que comparten ficha
EXISTENTES["servidor/comparación"] = EXISTENTES["servidor"]

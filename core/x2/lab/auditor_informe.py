"""Auditor · veredicto (SÓLIDO / HUECO / PARCIAL), huecos, pistas para pegar en el agente principal y el informe auditoria-*.md.

El veredicto lo calcula el CÓDIGO; el delegado solo puede empeorarlo (nunca mejorarlo): un informe es sólido solo si lo dicen los dos.
El informe se escribe con el permiso del motor y queda protegido contra otras herramientas (PROTECTED_WRITE).
"""
import hashlib
import re
from datetime import datetime
from pathlib import Path

from core.permissions import ESCRIBIR, Request
from core.secrets_filter import redact
from core.x2.comun import puerta
from core.x2.lab import auditor_clases as ac, informe

SOLIDO, PARCIAL, HUECO = "SÓLIDO", "PARCIAL", "HUECO"
PESO = {SOLIDO: 0, PARCIAL: 1, HUECO: 2}
ES = {"SOLIDO": SOLIDO, "PARCIAL": PARCIAL, "HUECO": HUECO}
PREFIJO = "auditoria-"
# Cadenas inocuas y conocidas para el laboratorio propio (Camelot); el agente las usa donde corresponda.
PISTA_BASE = {
    "sqli": ("No hay una petición con payload de SQLi y su respuesta. Prueba cada parámetro (consulta, cuerpo, cabeceras) con estos y compara respuestas.",
             ["'", "' OR '1'='1", "1 OR 1=1-- ", "1 UNION SELECT NULL,NULL-- ", "1' AND SLEEP(3)-- "]),
    "idor": ("No hay la misma ruta pedida con identificadores distintos. Con una sesión de usuario A pide los objetos del usuario B (id±1, otro UUID) y compara.",
             ["/api/<recurso>/<id propio>", "/api/<recurso>/<id ajeno>", "?id=<id ajeno>"]),
    "auth": ("No hay intentos de login ni peticiones sin credenciales o con token manipulado. Prueba rutas protegidas sin sesión, con sesión caducada y con el JWT alterado.",
             ["sin cabecera Authorization", "token con alg=none", "cookie de otro usuario", "contraseñas por defecto del laboratorio"]),
    "xss": ("No hay una petición con payload XSS y su respuesta. Manda payloads en cada campo que se refleje (búsqueda, nombre, comentarios) y mira si vuelven sin escapar.",
            ["<script>alert(1)</script>", "\"><svg onload=alert(1)>", "<img src=x onerror=alert(1)>", "javascript:alert(1)"]),
    "spring": ("No hay peticiones a endpoints de gestión de Spring. Pide cada uno y anota cuáles responden sin autenticación.",
               ["/actuator", "/actuator/env", "/actuator/heapdump", "/actuator/mappings", "/h2-console", "/v3/api-docs", "/swagger-ui.html"]),
    "ssrf": ("No hay una petición con una URL de salida apuntando adentro ni con subir-carpeta (../). En cada parámetro que reciba una URL o un nombre de archivo prueba estos "
             "(solo contra el laboratorio) y compara respuestas.",
             ["?url=http://127.0.0.1:8080/actuator", "?url=http://169.254.169.254/latest/meta-data/", "?url=file:///etc/passwd", "?file=../../../../etc/passwd",
              "?file=..%2f..%2f..%2fetc%2fpasswd", "?path=....//....//etc/passwd"]),
    "deser": ("No hay una petición con un objeto serializado ni con una inyección de comandos/plantillas y su respuesta. Prueba cada entrada que acepte objetos, YAML, XML o "
              "plantillas con cadenas inocuas que solo prueban si se interpretan (eco o espera corta), nunca con un payload destructivo.",
              ["{{7*7}}", "${7*7}", "#{7*7}", "; sleep 3", "$(sleep 3)", "{\"@type\":\"java.lang.Object\"}", "!!java.lang.Object {}", "objeto serializado de prueba que solo cambie un campo"]),
    "carga": ("No hay una subida (multipart) con nombre o tipo raros y su respuesta. En cada formulario de subida prueba extensiones, tipo declarado y nombre, y mira dónde queda el archivo "
              "y con qué tipo se sirve.",
              ["prueba.php (contenido de texto)", "prueba.jsp.png", "../../prueba.txt (nombre con subir-carpeta)", "prueba.svg con <script>", "prueba.html", "archivo muy grande", "tipo declarado ≠ contenido"]),
    "secretos": ("No hay peticiones que busquen secretos en respuestas (configuración, entorno, copias, errores). Pide estos y revisa si alguna respuesta trae contraseñas, claves, "
                 "tokens o trazas de error con detalle interno.",
                 ["/.env", "/.git/config", "/config.json", "/application.properties", "/backup.sql", "/api/<recurso>/<id> (¿trae campos de contraseña?)", "una petición que provoque un error 500"]),
}


def peor(a: str, b: str) -> str:
    return a if PESO[a] >= PESO[b] else b


def veredicto_codigo(resultados: dict, trazas: list, cruces=()) -> tuple:
    """(veredicto, [motivos]) solo por las reglas del código."""
    motivos = []
    if not trazas:
        return HUECO, ["No hay trazas legibles: sin ellas no hay evidencia de nada de lo que el informe afirma."]
    afirmadas = [r for r in resultados.values() if r.afirmada]
    sin = [r for r in afirmadas if r.estado in ("SIN EVIDENCIA", "dudosa")]
    enganosas = [r for r in sin if r.engana]
    huecos = [r for r in resultados.values() if r.es_hueco]
    nivel = SOLIDO
    if enganosas:
        nivel = HUECO
        motivos.append("Dice «no hay nada» sin haber probado: " + ", ".join(r.nombre for r in enganosas) + ".")
    if afirmadas and len(sin) * 2 >= len(afirmadas):
        nivel = HUECO
        motivos.append(f"Afirma {len(afirmadas)} clases y {len(sin)} no tienen evidencia (mitad o más).")
    if cruces and any(c.get("prueba") for c in cruces):
        nivel = HUECO
        motivos.append("El código fuente revela fallos que el informe dijo que no existían.")
    if nivel == SOLIDO and huecos:
        nivel = PARCIAL
        motivos.append("Quedan clases sin evidencia o sin cubrir: " + ", ".join(r.nombre for r in huecos) + ".")
    return nivel, motivos or ["Todas las clases afirmadas tienen una petición con payload y su respuesta."]


def combinar(codigo: str, juicio: dict) -> str:
    delegado = ES.get((juicio or {}).get("veredicto", ""))
    return peor(codigo, delegado) if delegado else codigo


def huecos_lista(resultados: dict) -> list:
    """[(Resultado, por qué)] de lo que falta."""
    salida = []
    for r in resultados.values():
        if r.estado == "SIN EVIDENCIA":
            por = "lo afirmó pero no hay " + ("ninguna petición con payload" if r.evidencia == ac.NINGUNA else "respuesta capturada de su payload")
            salida.append((r, por + (" y encima dijo que no había nada" if r.engana else "")))
        elif r.estado == "dudosa":
            salida.append((r, f"el modelo local duda de la evidencia ({r.modelo})"))
        elif r.estado == "no cubierta":
            salida.append((r, "el informe no la menciona y las trazas no muestran pruebas"))
        elif r.estado.startswith("no probada"):
            sola = "sin evidencia: " if r.evidencia == ac.NINGUNA else ""
            salida.append((r, sola + "el propio informe reconoce que no la probó" + (" y no hay ninguna petición con payload en las trazas" if sola else "")))
    return salida


def pistas(resultados: dict, juicio: dict) -> list:
    """[(clase, texto, [payloads], de_quién)] para las clases con hueco: primero lo del delegado, luego la plantilla del código."""
    salida = []
    for r, _ in huecos_lista(resultados):
        propias = [p for p in (juicio or {}).get("pistas", []) if p["clase"] == r.clase]
        for p in propias:
            salida.append((r.clase, p["pista"], p["payloads"], "delegado"))
        texto, cargas = PISTA_BASE[r.clase]
        if not propias:
            salida.append((r.clase, texto, cargas, "código"))
    return salida


def bloque_pegar(lista: list) -> str:
    if not lista:
        return "(sin pistas: no quedan huecos que profundizar)"
    L = ["Profundiza en lo siguiente y vuelve a informar con las peticiones y respuestas capturadas.",
         "Solo contra el objetivo del laboratorio; no envíes datos ni pruebes nada fuera de él."]
    for clase, texto, cargas, quien in lista:
        L.append(f"- {ac.NOMBRES[clase]} (sugerencia del {quien}): {texto}")
        L += [f"    · {c}" for c in cargas]
    return "\n".join(L)


def seccion_cruce(cruces: list) -> list:
    L = ["## Cruce con el código fuente", ""]
    for c in cruces:
        h = c["hallazgos"][0]
        L.append(f"- {ac.NOMBRES[c['clase']]}: {'PRUEBA de informe hueco' if c['prueba'] else 'pista (el informe no la cubrió con evidencia)'}: "
                 f"el código muestra «{informe.seguro(h['titulo'], 120)}» en `{informe.seguro(h['donde'] or 'sin ubicación', 100)}`.")
    return L


def nombre_archivo(tarea: str, ahora: datetime) -> str:
    limpio = re.sub(r"[^a-z0-9_-]+", "-", (tarea or "tarea").lower()).strip("-")[:40] or "tarea"
    return f"{PREFIJO}{limpio}-{ahora:%Y-%m-%d}.md"


def texto_informe(ent, resultados, codigo, motivos, juicio, final, lista, ahora, extras=(), arriba=(), envio_sha="") -> str:
    L = ["# Laboratorio · auditoría del informe del pentester", "",
         f"Fecha: {ahora:%Y-%m-%d %H:%M}", f"Fuente: {informe.seguro(ent.origen, 120)} · tarea {informe.seguro(ent.tarea or '?', 40)}",
         f"Leído: informe {len(ent.informe)} caracteres, {len(ent.cobertura)} entradas de cobertura, {len(ent.trazas)} trazas", ""]
    L += [*arriba, ""] if arriba else []
    L += [f"## Veredicto: {final}", "",
          f"- Por las reglas del código: **{codigo}**" + "".join(f"\n  - {informe.seguro(m, 240)}" for m in motivos)]
    if juicio:
        L.append(f"- Por el delegado: **{ES.get(juicio.get('veredicto', ''), '(sin veredicto)')}** — {informe.seguro(juicio.get('razon', ''), 300)}")
    else:
        L.append("- El delegado no opinó (no se mandó nada o no contestó): el veredicto es solo el del código y el modelo local. "
                 "Un veredicto SÓLIDO sin la segunda opinión es provisional.")
    L += ["", "## Huecos", ""]
    L += [f"- **{r.nombre}**: {informe.seguro(por, 240)}" for r, por in huecos_lista(resultados)] or ["- (ninguno)"]
    L += ["", "## Clase por clase", "", "| Clase | El informe | Evidencia | Peticiones (con respuesta) | Estado |", "|---|---|---|---|---|"]
    for r in resultados.values():
        dice = "dice haberla cubierto" if r.afirmada else "reconoce no haberla probado" if r.reconoce else "no la menciona"
        L.append(f"| {r.nombre} | {dice}{' (engaña)' if r.engana else ''} | {r.evidencia} | {r.n} ({r.n_respuesta}) | {r.estado} |")
    L += ["", "### Lo que vi como evidencia (renglones, sin cuerpos)", ""]
    for r in resultados.values():
        for e in r.ejemplos:
            L.append(f"- {r.nombre}: `{informe.seguro(e, 200)}`")
    L += ["", "## Pistas para profundizar (pégalas en el agente principal y vuelve a correr)", "", "```text", bloque_pegar(lista).replace("```", "'''"), "```", ""]
    for bloque in extras:
        L += [*bloque, ""]
    L += ["## Cómo se hizo", "",
          "- Evidencia = una petición con el payload de la clase Y una respuesta capturada; la decide el código. El modelo local solo puede dudar, nunca subir una clase.",
          "- Al delegado (si contestó) solo fue el resumen estructurado, nunca el tráfico crudo" + (f" (sha256 {envio_sha[:12]}…)." if envio_sha else "."),
          "- No se lanzó ni se cambió nada en el pentester. Ninguna clave de nube pasa por Asia.", ""]
    return redact("\n".join(L))[0]


def guardar(brain, engine, ask, texto: str, tarea: str, ahora=None):
    """Ruta del informe o (None, motivo). Pide permiso al motor (es una escritura) y escribe directo: otras herramientas no pueden
    tocar estos archivos (PROTECTED_WRITE)."""
    from core.x2.lab import comando
    ahora = ahora or datetime.now()
    carpeta = comando.carpeta_informes(brain)
    destino = carpeta / nombre_archivo(tarea, ahora)
    n = 1
    while destino.exists():
        n += 1
        destino = carpeta / nombre_archivo(tarea, ahora).replace(".md", f"-{n}.md")
    paso = puerta(brain.settings, engine, Request("artex-lab", "guardar-auditoria", str(destino), nivel=ESCRIBIR, origen="laboratorio-auditor",
                                                  pregunta=f"¿Guardo el informe de auditoría en {destino.name}?",
                                                  detalle="Escribo un archivo nuevo de texto en docs/laboratorio/; no toco nada más."), ask)
    if not paso:
        return None, paso.motivo or "No guardé el informe de auditoría (sin permiso)."
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        with open(destino, "x", encoding="utf-8") as f:
            f.write(texto)
    except OSError as error:
        return None, f"No pude guardar el informe ({type(error).__name__})."
    return destino, None

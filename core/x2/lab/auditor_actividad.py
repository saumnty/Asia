"""Auditor · trazas de los workers de ARTEX, leídas de su API real (`/api/exploration/activity`, ver docs/laboratorio/ARTEX_API.md).

Cada entrada `tool_use` de un worker con la herramienta Bash (un `curl`) o WebFetch es una petición que el pentester hizo; su `tool_result`
(mismo `tool_use_id`) es lo que volvió. Aquí solo se TRADUCE a `Traza`: ni se ejecuta nada ni se guardan valores de cabeceras o cookies.
Una llamada bloqueada por un hook (is_error) queda SIN respuesta: es un intento, no una prueba.
"""
import json
import re
import shlex

from core.x2.lab import auditor_datos
from core.x2.lab.auditor_datos import Traza, _RESPUESTA, _a_estado, _txt

HERRAMIENTAS = ("Bash", "WebFetch")
MAX_COMANDO = 6000
_URL = re.compile(r"^https?://\S+$", re.I)
_ENVOLTURA = re.compile(r"(?m)^(<<<(?:END_)?UNTRUSTED_OUTPUT[^\n]*>>>>|Untrusted tool output follows[^\n]*)\n?")
_DATOS = {"-d", "--data", "--data-raw", "--data-binary", "--data-ascii", "--data-urlencode", "--json"}
_CTRL = set("|&;<>()")


def _tokens(comando: str):
    lex = shlex.shlex(comando[:MAX_COMANDO], posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    try:
        return list(lex)
    except ValueError:
        return None


def _comandos(tokens: list) -> list:
    salida, actual = [], []
    for t in tokens:
        if t and set(t) <= _CTRL:
            if actual:
                salida.append(actual)
            actual = []
        else:
            actual.append(t)
    return salida + ([actual] if actual else [])


def _curl(args: list):
    """(metodo, url, cuerpo, cabeceras, con_cabeceras_en_salida, formato_w) de un `curl ...`, o None si no hay URL http(s)."""
    metodo = url = ""
    cuerpo, nombres, incluye, formato = [], [], False, ""
    i = 1
    while i < len(args):
        a = args[i]
        sig = args[i + 1] if i + 1 < len(args) else ""
        if a in ("-X", "--request"):
            metodo, i = sig.upper(), i + 1
        elif a.startswith("-X") and len(a) > 2:
            metodo = a[2:].upper()
        elif a in _DATOS:
            cuerpo.append(sig)
            i += 1
        elif a in ("-H", "--header"):
            nombres.append(sig.split(":", 1)[0].strip().lower()[:40] if ":" in sig else "?")
            i += 1
        elif a in ("-b", "--cookie"):
            nombres.append("cookie")
            i += 1
        elif a in ("-u", "--user"):
            nombres.append("authorization")
            i += 1
        elif a in ("-w", "--write-out"):
            formato, i = sig, i + 1
        elif a in ("-i", "--include"):
            incluye = True
        elif a in ("-I", "--head"):
            incluye, metodo = True, metodo or "HEAD"
        elif re.fullmatch(r"-[A-Za-z]{2,}", a):                  # grupo de opciones cortas: -si, -sI, -sX POST
            incluye = incluye or "i" in a or "I" in a
            if "I" in a:
                metodo = metodo or "HEAD"
            if a.endswith("X"):
                metodo, i = sig.upper(), i + 1
        elif _URL.match(a) and not url:
            url = a
        i += 1
    if not url:
        return None
    return (metodo or ("POST" if cuerpo else "GET"), url, "&".join(cuerpo), " ".join(nombres), incluye, formato)


def _sin_envoltura(texto: str) -> str:
    return _ENVOLTURA.sub("", texto or "").strip()


def _respuesta(salida: str, incluye: bool, formato: str):
    """(estado, texto) de lo que imprimió la herramienta. Sin -i ni -w %{http_code} el código no se ve: estado None, no se inventa."""
    texto = _sin_envoltura(salida)
    m = _RESPUESTA.search(texto) if incluye else None
    if m:
        return _a_estado(m.group(1)), texto.partition("\n\n")[2] or texto.partition("\r\n\r\n")[2]
    if "http_code" in formato:
        m = re.search(r"(?<!\d)(\d{3})\s*$", texto)
        if m:
            return _a_estado(m.group(1)), texto[:m.start()]
    return None, texto


def _de_json(texto: str):
    try:
        datos = json.loads(texto)
    except (ValueError, RecursionError):
        return None
    return datos if isinstance(datos, dict) else None


def _argumentos(item: dict, detalle) -> dict:
    """Los argumentos de la herramienta: del detalle completo; si no llega, del resumen («Bash {...}») por si cabe entero."""
    for texto in (detalle(item["seq"]) if detalle else None, str(item.get("summary", "")).partition(" ")[2]):
        datos = _de_json(texto or "")
        if datos is not None:
            return datos
    return {}


def trazas_de_actividad(items: list, detalle=None, origen: str = "API", tope_detalles: int = 150) -> tuple:
    """([Traza], [avisos]). `detalle(seq) -> texto|None` pide el texto completo de una entrada (GET); se inyecta en las pruebas."""
    resultados = {i.get("tool_use_id"): i for i in items if isinstance(i, dict) and i.get("kind") == "tool_result" and i.get("tool_use_id")}
    pedidos = [0]

    def con_tope(seq):
        if pedidos[0] >= tope_detalles:
            return None
        pedidos[0] += 1
        return detalle(seq)
    trazas, avisos = [], []
    for item in items:
        if not (isinstance(item, dict) and isinstance(item.get("seq"), int) and item.get("kind") == "tool_use" and str(item.get("worker", "")).startswith("work")
                and item.get("tool") in HERRAMIENTAS):
            continue
        args = _argumentos(item, con_tope if detalle else None)
        res = resultados.get(item.get("tool_use_id"))
        bloqueada = bool(res and res.get("is_error"))
        salida = "" if (res is None or bloqueada or not isinstance(res.get("seq"), int)) else (con_tope(res["seq"]) if detalle else "") or ""
        o = f"{origen} #{item.get('seq')} ({item.get('worker')})"
        if item["tool"] == "WebFetch":
            url = str(args.get("url", ""))
            if _URL.match(url):
                estado, texto = _respuesta(salida, False, "")
                trazas.append(Traza("GET", url[:600], "", "", estado, _txt(texto), o))
            continue
        tokens = _tokens(str(args.get("command", "")))
        for cmd in _comandos(tokens or []):
            if cmd and cmd[0] == "curl":
                c = _curl(cmd)
                if c:
                    metodo, url, cuerpo, cabeceras, incluye, formato = c
                    estado, texto = _respuesta(salida, incluye, formato)
                    trazas.append(Traza(metodo, url[:600], cabeceras, _txt(cuerpo), estado, _txt(texto), o))
    if pedidos[0] >= tope_detalles:
        avisos.append(f"Solo pedí el detalle de {tope_detalles} entradas de la actividad (tope): puede faltar alguna traza.")
    return trazas[:auditor_datos.MAX_TRAZAS], avisos

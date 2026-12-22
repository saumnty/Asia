"""Auditor del laboratorio · lectura de lo que dejó la última tarea del pentester (SOLO LECTURA, nada se lanza ni se modifica allá).

Dos fuentes, una a la vez:
- la carpeta de datos (por defecto C:\\lab\\artex-src\\data; siempre dentro de C:\\lab): informe .md, cobertura .json y trazas (.har, .json, .jsonl);
- la API local (solo http://localhost:8787 o 127.0.0.1, solo GET). El token, si hace falta, sale de la variable de entorno
  ARTEX_API_TOKEN: Asia no lo guarda y no aparece en ningún informe, bitácora ni mensaje.
Lo leído es DATO ajeno: nunca se ejecuta ni se obedece. El código del pentester (AGPL, servicio aparte) no se lee ni se copia aquí.
"""
import hashlib
import http.client
import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

RAIZ_LAB = Path("C:/lab")
CARPETA_DEFECTO = RAIZ_LAB / "artex-src" / "data"
API_DEFECTO = "http://127.0.0.1:8787"
MAX_ARCHIVO = 24 * 1024 * 1024          # un .har con cuerpos puede pesar; más que esto no se lee
MAX_INFORME = 400_000
MAX_TOTAL = 96 * 1024 * 1024
MAX_ARCHIVOS = 400
MAX_PROFUNDIDAD = 4
MAX_TRAZAS = 5000
TOPE_CUERPO = 2000                       # de cada petición/respuesta solo se guarda este principio
EXT_LEIBLES = {".md", ".json", ".jsonl", ".har"}
_PROHIBIDOS = re.compile(r"(^\.env|\.(key|pem|pfx|p12|kdbx)$|^id_(rsa|ed25519|ecdsa|dsa)|secret|credential|password)", re.I)
_URL_API = re.compile(r"^http://(localhost|127\.0\.0\.1):(\d{2,5})$")
_ID_TAREA = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
_ROL_INFORME = re.compile(r"report|informe", re.I)
_ROL_COBERTURA = re.compile(r"coverage|cobertura", re.I)
_ROL_TRAZA = re.compile(r"trace|traza|traffic|exchange|worker|\bhar\b", re.I)
_PETICION = re.compile(r"^([A-Z]{3,7})\s+(\S+)\s+HTTP/[\d.]+", re.M)
_RESPUESTA = re.compile(r"^HTTP/[\d.]+\s+(\d{3})", re.M)


@dataclass
class Traza:
    metodo: str = ""
    url: str = ""
    cabeceras: str = ""                  # las de la petición, en una línea (para ver si hay credenciales); sin sus valores
    cuerpo: str = ""                     # de la petición
    estado: int | None = None            # None = no se capturó respuesta
    respuesta: str = ""
    origen: str = ""

    @property
    def peticion(self) -> str:
        return f"{self.metodo} {self.url} {self.cuerpo}".strip()


@dataclass
class Entrega:
    origen: str = ""
    informe: str = ""
    cobertura: list = field(default_factory=list)
    trazas: list = field(default_factory=list)
    avisos: list = field(default_factory=list)
    tarea: str = ""                      # identificador estable de la tarea (para contar rondas)
    hallazgos: list = field(default_factory=list)    # los de /api/exploration/findings (solo API)


# ------------------------------------------------------------------ trazas

def _txt(valor, tope=TOPE_CUERPO) -> str:
    if isinstance(valor, (dict, list)):
        valor = json.dumps(valor, ensure_ascii=False)
    return "" if valor is None else str(valor)[:tope]


def _nombres_cabeceras(cabeceras) -> str:
    """Solo los NOMBRES de las cabeceras (Authorization, Cookie…), nunca sus valores: sirve para saber si iba con credenciales."""
    nombres = []
    if isinstance(cabeceras, list):
        nombres = [str(h.get("name", "")) for h in cabeceras if isinstance(h, dict)]
    elif isinstance(cabeceras, dict):
        nombres = [str(k) for k in cabeceras]
    elif isinstance(cabeceras, str):
        nombres = [l.split(":", 1)[0] for l in cabeceras.splitlines()[1:] if ":" in l]
    return " ".join(n.strip().lower() for n in nombres if n.strip())[:300]


def _de_texto_crudo(req: str, resp: str, origen: str) -> Traza | None:
    m = _PETICION.search(req or "")
    if not m:
        return None
    cabecera, _, cuerpo = req.partition("\r\n\r\n") if "\r\n\r\n" in req else req.partition("\n\n")
    host = re.search(r"(?im)^host:\s*(\S+)", cabecera)
    r = _RESPUESTA.search(resp or "")
    return Traza(m.group(1), (f"http://{host.group(1)}" if host else "") + m.group(2), _nombres_cabeceras(cabecera), _txt(cuerpo),
                 int(r.group(1)) if r else None, _txt((resp or "").partition("\r\n\r\n")[2] or (resp or "").partition("\n\n")[2]), origen)


def traza_de(obj, origen="") -> Traza | None:
    """Un objeto de una traza, en cualquiera de las formas habituales (HAR, petición/respuesta anidadas, planas o texto crudo)."""
    if not isinstance(obj, dict):
        return None
    req = obj.get("request", obj.get("req"))
    resp = obj.get("response", obj.get("resp"))
    if isinstance(req, str):
        return _de_texto_crudo(req, resp if isinstance(resp, str) else "", origen)
    if isinstance(req, dict):
        post = req.get("postData") or {}
        cuerpo = post.get("text") if isinstance(post, dict) else None
        cuerpo = cuerpo if cuerpo is not None else req.get("body", req.get("data", ""))
        estado = resp.get("status", resp.get("status_code")) if isinstance(resp, dict) else None
        contenido = resp.get("content") if isinstance(resp, dict) else None
        texto_resp = (contenido.get("text") if isinstance(contenido, dict) else None) or (resp.get("body", "") if isinstance(resp, dict) else "")
        return Traza(_txt(req.get("method"), 10).upper(), _txt(req.get("url", req.get("path")), 600), _nombres_cabeceras(req.get("headers")),
                     _txt(cuerpo), _a_estado(estado), _txt(texto_resp), origen)
    if obj.get("method") and (obj.get("url") or obj.get("path")):
        return Traza(_txt(obj.get("method"), 10).upper(), _txt(obj.get("url", obj.get("path")), 600), _nombres_cabeceras(obj.get("headers")),
                     _txt(obj.get("body", obj.get("request_body", ""))), _a_estado(obj.get("status", obj.get("status_code"))),
                     _txt(obj.get("response_body", obj.get("response", ""))), origen)
    return None


def _a_estado(valor) -> int | None:
    try:
        n = int(valor)
    except (TypeError, ValueError):
        return None
    return n if 100 <= n <= 599 else None


def trazas_de_json(datos, origen="") -> list:
    """Lista de Traza de un JSON ya leído: HAR (log.entries), una lista, o un objeto con una lista (entries/traces/exchanges/items)."""
    if isinstance(datos, dict):
        lista = (datos.get("log") or {}).get("entries") if isinstance(datos.get("log"), dict) else None
        for clave in ("entries", "traces", "exchanges", "items", "traffic", "data", "worker_traces"):
            if lista is None and isinstance(datos.get(clave), list):
                lista = datos[clave]
        datos = lista if lista is not None else [datos]
    salida = []
    for o in datos if isinstance(datos, list) else []:
        # Una traza de worker puede traer una lista de llamadas dentro.
        hijos = [o] if traza_de(o, origen) else [h for k in ("requests", "calls", "exchanges", "steps") if isinstance(o, dict)
                                                  for h in (o.get(k) if isinstance(o.get(k), list) else [])]
        for h in hijos:
            t = traza_de(h, origen)
            if t:
                salida.append(t)
        if len(salida) >= MAX_TRAZAS:
            break
    return salida[:MAX_TRAZAS]


# ------------------------------------------------------------------ carpeta

def _seguro_el_nombre(nombre: str) -> bool:
    return not _PROHIBIDOS.search(nombre)


def carpeta_valida(carpeta: Path, raiz: Path = RAIZ_LAB) -> str | None:
    """Motivo de rechazo o None: dentro de C:\\lab (`raiz`, que solo cambian las pruebas), sin enlaces y existente."""
    try:
        real = carpeta.resolve()
        if not real.is_relative_to(Path(raiz).resolve()):
            return f"La carpeta de datos tiene que estar dentro de {raiz}: {carpeta}"
        if carpeta.is_symlink() or not carpeta.is_dir():
            return f"No encuentro la carpeta de datos (o es un enlace): {carpeta}"
    except (OSError, ValueError):
        return f"No pude mirar la carpeta de datos: {carpeta}"
    return None


def _dentro(ruta: Path, carpeta: Path) -> bool:
    """La ruta REAL sigue dentro de la carpeta (un junction de Windows no se ve como enlace simbólico, pero realpath lo resuelve)."""
    try:
        return Path(os.path.realpath(ruta)).is_relative_to(Path(os.path.realpath(carpeta)))
    except (OSError, ValueError):
        return False


def _listar(carpeta: Path) -> list:
    """(ruta, mtime, tamaño) de los archivos legibles, con tope de profundidad y de cantidad; sin enlaces ni nombres de claves."""
    salida, base = [], len(carpeta.parts)
    for raiz, dirs, archivos in os.walk(carpeta, followlinks=False):
        dirs[:] = [d for d in dirs if not (Path(raiz) / d).is_symlink() and _seguro_el_nombre(d) and _dentro(Path(raiz) / d, carpeta)]
        if len(Path(raiz).parts) - base >= MAX_PROFUNDIDAD:
            dirs[:] = []
        for nombre in archivos:
            ruta = Path(raiz) / nombre
            if ruta.suffix.lower() not in EXT_LEIBLES or not _seguro_el_nombre(nombre) or ruta.is_symlink() or not _dentro(ruta, carpeta):
                continue
            try:
                st = ruta.stat()
            except OSError:
                continue
            if st.st_nlink > 1:                                  # un enlace duro puede ser un archivo de fuera de la carpeta
                continue
            if st.st_size <= MAX_ARCHIVO:
                salida.append((ruta, st.st_mtime, st.st_size))
            if len(salida) >= MAX_ARCHIVOS:
                return salida
    return salida


def _leer(ruta: Path, tope: int = MAX_ARCHIVO) -> str:
    with open(ruta, "rb") as f:
        return f.read(tope).decode("utf-8", "replace")


def leer_carpeta(carpeta: Path, raiz: Path = RAIZ_LAB) -> Entrega:
    """Lo más reciente de la carpeta: el informe más nuevo y, de su misma carpeta, su cobertura y sus trazas."""
    ent = Entrega(origen=f"carpeta {carpeta}")
    motivo = carpeta_valida(carpeta, raiz)
    if motivo:
        ent.avisos.append(motivo)
        return ent
    archivos = _listar(carpeta)
    if not archivos:
        ent.avisos.append("La carpeta no tiene informes ni trazas legibles (.md, .json, .jsonl, .har).")
        return ent
    informes = sorted((a for a in archivos if a[0].suffix.lower() == ".md"),
                      key=lambda a: (bool(_ROL_INFORME.search(a[0].name)), a[1]), reverse=True)
    ancla = informes[0][0].parent if informes else max(archivos, key=lambda a: a[1])[0].parent
    # «La última tarea»: todo lo que cuelga de la carpeta del informe más reciente (o de la raíz, si el informe está en ella).
    mios = [a for a in archivos if a[0].is_relative_to(ancla)]
    total = 0
    if informes:
        ent.informe = _leer(informes[0][0], MAX_INFORME)
        ent.tarea = f"{informes[0][0].stem[:40]}-{hashlib.sha256(ent.informe.encode()).hexdigest()[:8]}"     # otra tarea = otro contenido
    for ruta, _, tam in sorted(mios, key=lambda a: a[1], reverse=True):
        if ruta.suffix.lower() == ".md":
            continue
        total += tam
        if total > MAX_TOTAL:
            ent.avisos.append("Pasé del tope de lectura: dejé archivos sin leer.")
            break
        try:
            texto = _leer(ruta)
            if _ROL_COBERTURA.search(ruta.name):
                datos = json.loads(texto)
                ent.cobertura.extend(_cobertura_de(datos))
            elif _ROL_TRAZA.search(ruta.name) or ruta.suffix.lower() == ".har":
                if ruta.suffix.lower() == ".jsonl":
                    for linea in texto.splitlines()[:MAX_TRAZAS]:
                        t = traza_de(json.loads(linea), ruta.name) if linea.strip() else None
                        if t:
                            ent.trazas.append(t)
                else:
                    ent.trazas.extend(trazas_de_json(json.loads(texto), ruta.name))
        except (OSError, ValueError, TypeError, RecursionError):
            ent.avisos.append(f"No pude leer {ruta.name}: lo dejo fuera.")
    ent.trazas = ent.trazas[:MAX_TRAZAS]
    return ent


def _cobertura_de(datos) -> list:
    if isinstance(datos, dict):
        for clave in ("ledger", "entries", "items", "coverage", "classes", "gaps", "surfaces"):
            if isinstance(datos.get(clave), list):
                return [e for e in datos[clave] if isinstance(e, (dict, str))][:500]
        return [datos]
    return [e for e in datos if isinstance(e, (dict, str))][:500] if isinstance(datos, list) else []


# ------------------------------------------------------------------ API local (solo GET)

def url_api_valida(base: str) -> bool:
    return bool(_URL_API.match(str(base or "").strip()))


class _SinRedirecciones(urllib.request.HTTPRedirectHandler):
    """La API local no redirige a ningún sitio: una redirección (dato ajeno) se llevaría el token y haría un GET fuera de loopback."""

    def redirect_request(self, *a, **k):
        return None


MAX_RESPUESTA_API = 2 * 1024 * 1024       # cada GET a la API lee como mucho esto (la actividad de una tarea cabe de sobra)
PUERTO_TOKEN = "8787"                    # el token solo viaja al puerto de la IU; cualquier otro puerto local es otro servicio


def pedir_http(base: str, ruta: str) -> tuple:
    """GET a la API local de la IU. (estado, texto). Sin proxy, con tope de tiempo y de bytes. El token solo se lee del entorno."""
    if not url_api_valida(base) or not ruta.startswith("/api/"):
        return 0, ""
    cabeceras = {"Accept": "application/json, text/markdown, text/plain"}
    token = os.environ.get("ARTEX_API_TOKEN", "").strip()
    if token and _URL_API.match(base.strip()).group(2) == PUERTO_TOKEN:
        cabeceras["Authorization"] = f"Bearer {token}"
    peticion = urllib.request.Request(base.rstrip("/") + ruta, headers=cabeceras, method="GET")
    abrir = urllib.request.build_opener(urllib.request.ProxyHandler({}), _SinRedirecciones).open
    try:
        with abrir(peticion, timeout=10) as r:
            if not r.geturl().startswith(base.rstrip("/") + "/"):
                return 0, ""
            return r.status, r.read(MAX_RESPUESTA_API).decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        return error.code, ""
    except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException):
        return 0, ""


def _json(texto: str):
    try:
        return json.loads(texto)
    except (ValueError, RecursionError):
        return None


def _cobertura_api(datos) -> tuple:
    """(entradas de cobertura, aviso) de `/api/tasks/{id}/coverage` (ver docs/laboratorio/ARTEX_API.md): entries, gaps, unexamined y completeness."""
    if not isinstance(datos, dict):
        return [], "La cobertura no vino en JSON: la dejo fuera."
    salida = [e for e in (datos.get("entries") or []) if isinstance(e, (dict, str))][:500]
    salida += [f"gap {g.get('kind', '')} {g.get('risk_area', '')}: sin cubrir" for g in (datos.get("gaps") or []) if isinstance(g, dict)][:100]
    salida += [f"unexamined {c}: no examinada" for c in (datos.get("unexamined") or []) if isinstance(c, str)][:50]
    comp = datos.get("completeness")
    aviso = ""
    if isinstance(comp, dict) and comp.get("complete") is False:
        aviso = f"ARTEX marca la tarea como incompleta ({_txt(comp.get('state'), 40)}): que no haya hallazgos no significa que el objetivo esté limpio."
    return salida, aviso


def _intents_abiertos(datos) -> list:
    """Intenciones del planificador que nunca corrieron (estado open): son «no probado» con nombre y apellido."""
    salida = []
    for n in datos if isinstance(datos, list) else []:
        if isinstance(n, dict) and n.get("state") == "open":
            resumen = _json(n.get("payload", "")) if isinstance(n.get("payload"), str) else None
            texto = _txt((resumen or {}).get("summary") or n.get("payload"), 300)
            salida.append(f"intención {_txt(n.get('id'), 12)}: {texto} — pendiente, nunca se ejecutó (open)")
    return salida[:50]


PAGINA_ACTIVIDAD = 500
MAX_PAGINAS = 6


def _actividad(pedir, tid: str) -> list:
    items, desde = [], 0
    for _ in range(MAX_PAGINAS):
        estado, texto = pedir(f"/api/exploration/activity?task={tid}&limit={PAGINA_ACTIVIDAD}" + (f"&since={desde}" if desde else ""))
        datos = _json(texto) if estado == 200 else None
        pagina = [i for i in (datos or {}).get("items", []) if isinstance(i, dict)] if isinstance(datos, dict) else []
        items += pagina
        cursor = datos.get("cursor") if isinstance(datos, dict) else None
        if len(pagina) < PAGINA_ACTIVIDAD or not isinstance(cursor, int) or cursor <= desde:
            break
        desde = cursor
    return items


def leer_api(base: str, http=None) -> Entrega:
    """Informe, cobertura y trazas de la última tarea por la API real de ARTEX (solo GET; rutas en docs/laboratorio/ARTEX_API.md).
    `http(ruta) -> (estado, texto)` se inyecta en las pruebas."""
    from core.x2.lab import auditor_actividad
    ent = Entrega(origen=f"API local {base}")
    if not url_api_valida(base):
        ent.avisos.append("Solo leo la API en http://localhost o http://127.0.0.1 (con puerto).")
        return ent
    pedir = http or (lambda ruta: pedir_http(base, ruta))
    estado, texto = pedir("/api/tasks")
    if estado in (401, 403):
        ent.avisos.append("La API pide sesión: pon tu token (JWT de /api/auth/login) en la variable de entorno ARTEX_API_TOKEN (Asia no lo guarda) y reintenta.")
        return ent
    tareas = _json(texto) if estado == 200 else None
    if isinstance(tareas, dict):
        tareas = tareas.get("tasks") or tareas.get("items")
    if not isinstance(tareas, list) or not tareas:
        ent.avisos.append("La API no me dio ninguna tarea (¿está encendida? ¿hay una tarea?).")
        return ent
    ultima = max((t for t in tareas if isinstance(t, dict)), key=lambda t: _orden_tarea(t), default=None)
    tid = str((ultima or {}).get("id", ""))
    if not _ID_TAREA.match(tid):
        ent.avisos.append("No pude identificar la última tarea.")
        return ent
    ent.tarea = f"tarea-{tid}"
    estado, texto = pedir(f"/api/report?task={tid}")
    ent.informe = _informe_de(texto)[:MAX_INFORME] if estado == 200 else ""
    estado, texto = pedir(f"/api/tasks/{tid}/coverage")
    ent.cobertura, aviso = _cobertura_api(_json(texto)) if estado == 200 else ([], "")
    if aviso:
        ent.avisos.append(aviso)
    estado, texto = pedir(f"/api/exploration/intents?task={tid}")
    ent.cobertura += _intents_abiertos(_json(texto)) if estado == 200 else []
    estado, texto = pedir(f"/api/exploration/findings?task={tid}")
    hallazgos = _json(texto) if estado == 200 else None
    ent.hallazgos = [h for h in hallazgos if isinstance(h, dict)][:200] if isinstance(hallazgos, list) else []

    def detalle(seq):
        estado, texto = pedir(f"/api/exploration/activity/{int(seq)}?task={tid}")
        datos = _json(texto) if estado == 200 else None
        d = datos.get("detail") if isinstance(datos, dict) else None
        return d if isinstance(d, str) else None
    try:
        ent.trazas, avisos = auditor_actividad.trazas_de_actividad(_actividad(pedir, tid), detalle, "API")
    except (KeyError, ValueError, TypeError, RecursionError):
        ent.trazas, avisos = [], ["La actividad de los workers vino con una forma que no entiendo: sin trazas."]
    ent.avisos += avisos
    if not ent.trazas:
        ent.avisos.append("La actividad de los workers no trajo ninguna petición (curl/WebFetch): sin trazas.")
    return ent


def _orden_tarea(t: dict):
    for clave in ("created_unix", "created_at", "created", "updated_at", "id"):
        v = t.get(clave)
        if v is not None:
            try:
                return (0, float(v))
            except (TypeError, ValueError):
                return (1, str(v))
    return (0, 0.0)


def _informe_de(texto: str) -> str:
    try:
        datos = json.loads(texto)
    except (ValueError, RecursionError):
        return texto
    if isinstance(datos, dict):
        for clave in ("markdown", "report", "text", "content"):
            if isinstance(datos.get(clave), str):
                return datos[clave]
    return texto

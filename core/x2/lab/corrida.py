"""/laboratorio artex correr <objetivo> [<carpeta_codigo>] (detrás de asia_2_x, SIMULADO por defecto): una corrida NUEVA de ARTEX contra un objetivo autorizado.

Qué hace, en este orden, con tu «sí» en cada acción que cambia algo:
  1. Arranca Camelot y ARTEX con el arrancador (core/x2/lab/arrancador.py) y conecta ARTEX a la red interna de Camelot.
  2. Busca por la API el perfil «Asia» y la empresa «Camelot-lab» (no crea ninguno) y, con tu «sí» antes de lanzar, crea UNA tarea nueva con
     `POST /api/tasks` (ver docs/laboratorio/ARTEX_API.md): cerco «Allow · Domain (exact)» solo del host del objetivo.
  3. Espera a que termine con tope de tiempo; si no termina, lo dice y NO audita.
  4. Con carpeta de código: encadena /laboratorio revisar sobre esa tarea (es lo que hace `revisar --nueva`).

Solo objetivos de la lista autorizada OBJETIVOS (hoy: `app` de la red camelot_lab). Nada de lo que escribas se convierte en host, URL ni
orden: el objetivo es una clave de esa lista y todo lo demás sale de la fila. El token vive solo en la memoria (ARTEX_API_TOKEN) y no se imprime.
"""
import http.client
import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime

from core import flag_2x
from core.x2.comun import FLAG_APAGADO
from core.x2.lab import arrancador, auditor_datos, banco_pruebas

PERFIL = "Asia"
EMPRESA = "Camelot-lab"
TOPE_TAREA_S = 1800                 # cuánto espero a que la tarea termine (30 min)
PASO_TAREA_S = 20
BASE_API = "http://127.0.0.1:8787"
_ID_TAREA = re.compile(r"^\d{1,12}$")
ESTADOS_FINALES = ("done", "failed")
ESTADOS_QUE_NO_AVANZAN = ("paused",)


@dataclass(frozen=True)
class Objetivo:
    nombre: str                     # la clave que escribes
    herramienta: str                # la fila del registro del arrancador que lo contiene
    url: str                        # a dónde apuntan los workers (dentro de la red interna)
    host: str                       # el único dominio del cerco (exact_domain)


OBJETIVOS = {
    "app": Objetivo("app", "camelot", "http://app:8080", "app"),
}

USO = ("Uso: /laboratorio artex correr <objetivo> [<carpeta_codigo>] · objetivos autorizados: " + ", ".join(sorted(OBJETIVOS)) +
       ". Arranca Camelot y ARTEX, crea una tarea nueva (perfil «Asia», empresa «Camelot-lab», cerco del host) tras tu «sí», espera con tope y, "
       "si das la carpeta de código, encadena /laboratorio revisar con esa tarea.")


def resolver_objetivo(texto: str):
    """El Objetivo autorizado que corresponde a `texto` (su nombre o su URL exacta), o None."""
    t = str(texto or "").strip().strip('"').rstrip("/").lower()
    for o in OBJETIVOS.values():
        if t in (o.nombre, o.url.lower()):
            return o
    return None


# ------------------------------------------------------------------ la API (se sustituye en las pruebas con brain.api_corrida)

class Api:
    """GET y POST a la API local de ARTEX (solo 127.0.0.1:8787). Sin proxy, sin redirecciones, respuesta con tope; el token solo del entorno."""

    def __init__(self, base=BASE_API):
        self.base = base

    def _llamar(self, metodo, ruta, cuerpo=None) -> tuple:
        m = auditor_datos._URL_API.match(str(self.base or "").strip())
        if not m or not ruta.startswith("/api/"):
            return 0, ""
        cabeceras = {"Accept": "application/json"}
        token = os.environ.get(arrancador.VARIABLE_TOKEN, "").strip()
        if token and m.group(2) == auditor_datos.PUERTO_TOKEN:     # el token solo viaja al puerto de la IU
            cabeceras["Authorization"] = f"Bearer {token}"
        datos = None
        if cuerpo is not None:
            datos = json.dumps(cuerpo).encode("utf-8")
            cabeceras["Content-Type"] = "application/json"
        peticion = urllib.request.Request(self.base.rstrip("/") + ruta, data=datos, headers=cabeceras, method=metodo)
        abrir = urllib.request.build_opener(urllib.request.ProxyHandler({}), auditor_datos._SinRedirecciones).open
        try:
            with abrir(peticion, timeout=20) as r:
                return r.status, r.read(auditor_datos.MAX_RESPUESTA_API).decode("utf-8", "replace")
        except urllib.error.HTTPError as error:
            return error.code, ""
        except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException):
            return 0, ""

    def get(self, ruta) -> tuple:
        return self._llamar("GET", ruta)

    def post(self, ruta, cuerpo) -> tuple:
        return self._llamar("POST", ruta, cuerpo)


def api(brain):
    return getattr(brain, "api_corrida", None) or Api(auditor_datos.API_DEFECTO if auditor_datos.url_api_valida(auditor_datos.API_DEFECTO) else BASE_API)


def _json(texto):
    try:
        return json.loads(texto)
    except (ValueError, TypeError):
        return None


def _buscar_id(texto: str, nombre: str, clave_lista: str = ""):
    """El id del elemento llamado `nombre` (sin distinguir mayúsculas) en una respuesta {clave:[…]} o […]; None si no está."""
    datos = _json(texto)
    if isinstance(datos, dict) and clave_lista:
        datos = datos.get(clave_lista)
    if not isinstance(datos, list):
        return None
    for x in datos:
        if isinstance(x, dict) and str(x.get("name", "")).strip().lower() == nombre.lower() and isinstance(x.get("id"), int) and not isinstance(x.get("id"), bool):
            return x["id"]
    return None


def cuerpo_tarea(o: Objetivo, perfil_id: int, empresa_id: int) -> dict:
    """El cuerpo del POST: todo sale de la fila autorizada; nada viene de lo que escribiste."""
    return {
        "name": f"Asia · {o.nombre} · {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        "description": f"Prueba autorizada de Camelot-lab: objetivo {o.url} dentro del laboratorio (red interna camelot_lab).",
        "goal": (f"Probar la aplicación Camelot en {o.url} y buscar vulnerabilidades web reales con evidencia (petición y respuesta): inyección SQL, "
                 f"IDOR, autenticación y sesiones, XSS, configuración de Spring, SSRF o path traversal, deserialización, carga de archivos y secretos en "
                 f"respuestas. No salgas del dominio {o.host}."),
        "llm_profile_id": perfil_id,
        "company_ids": [empresa_id],
        "intercept_rules": [{"enabled": True, "action": "allow", "kind": "exact_domain", "pattern": o.host,
                             "note": "Asia: único dominio autorizado de esta corrida"}],
    }


# ------------------------------------------------------------------ la corrida

def _conectar_red(brain, engine, ask, m, camelot, artex) -> str:
    """Conecta el contenedor de ARTEX a la red interna de Camelot (`docker network connect`). '' si quedó conectado; si no, el motivo."""
    argv = ["docker", "network", "connect", camelot.red, artex.contenedor]
    paso = banco_pruebas.Paso("preparar", "red-conectar", tuple(argv))
    motivo = banco_pruebas.validar(paso, banco_pruebas.raiz_lab(brain))
    if motivo:
        return f"la orden de red no vale ({motivo})"
    permiso = arrancador._permiso(brain, engine, ask, " ".join(argv),
                                  f"Para que ARTEX llegue a Camelot lo conecto a la red interna {camelot.red} (`docker network connect`). Esa red no sale a internet; no instala nada.")
    if not permiso:
        return permiso.motivo or "no dijiste que sí a conectar la red"
    rc, out, err = m.correr(argv, None, banco_pruebas.entorno_limpio(), 60)
    arrancador._anotar(brain, camelot, "network connect", "ok" if rc == 0 else f"código {rc}")
    if rc != 0 and "already exists" not in f"{out} {err}".lower():
        return f"`docker network connect` falló (código {rc})"
    return ""


def _conservar(arranques: list):
    """La tarea sigue viva en ARTEX: no se ofrece apagar nada (apagarlo la mataría)."""
    for a in arranques:
        a.prendio_herramienta = a.prendio_docker = False


def lanzar(brain, objetivo: Objetivo, engine, ask, arranques: list) -> tuple:
    """(tarea_id | None, texto). Deja Camelot y ARTEX prendidos, crea la tarea y espera a que termine. Nunca lanza nada sin tu «sí»."""
    a_camelot = arrancador.asegurar(brain, objetivo.herramienta, engine, ask, arranques)
    if not a_camelot.listo:
        return None, "No lancé la corrida: Camelot no quedó prendido. " + " ".join(a_camelot.avisos)
    a_artex = arrancador.asegurar(brain, "artex", engine, ask, arranques)
    if not a_artex.listo:
        return None, "No lancé la corrida: ARTEX no quedó prendido. " + " ".join(a_artex.avisos)
    if not os.environ.get(arrancador.VARIABLE_TOKEN, "").strip():
        return None, f"No lancé la corrida: ARTEX no tiene sesión (falta {arrancador.VARIABLE_TOKEN}); repite el comando y di que sí al login."
    h_camelot, h_artex = arrancador.REGISTRO[objetivo.herramienta], arrancador.REGISTRO["artex"]
    m = arrancador.mundo(brain)
    problema = _conectar_red(brain, engine, ask, m, h_camelot, h_artex)
    if problema:
        return None, f"No lancé la corrida: no pude conectar ARTEX con la red de Camelot ({problema})."
    cliente = api(brain)
    estado, texto = cliente.get("/api/llm/profiles")
    perfil = _buscar_id(texto, PERFIL, "profiles") if estado == 200 else None
    estado, texto = cliente.get("/api/companies")
    empresa = _buscar_id(texto, EMPRESA) if estado == 200 else None
    if perfil is None or empresa is None:
        falta = " y ".join(x for x, v in ((f"el perfil de modelo «{PERFIL}»", perfil), (f"la empresa «{EMPRESA}»", empresa)) if v is None)
        return None, f"No lancé la corrida: no encuentro {falta} en ARTEX (créalo en su IU; no lo creo yo)."
    cuerpo = cuerpo_tarea(objetivo, perfil, empresa)
    detalle = (f"Creo UNA tarea nueva en ARTEX (POST /api/tasks): objetivo {objetivo.url}, perfil «{PERFIL}», empresa «{EMPRESA}», cerco Allow · Domain "
               f"(exact) = {objetivo.host}. Arranca sola y gasta tu modelo mientras corre (hasta {TOPE_TAREA_S // 60} min espero).")
    permiso = arrancador._permiso(brain, engine, ask, f"crear tarea en ARTEX contra {objetivo.url}", detalle, nivel=arrancador.RED)
    if not permiso:
        return None, "No lancé la corrida: " + (permiso.motivo or "no dijiste que sí a crear la tarea.")
    estado, texto = cliente.post("/api/tasks", cuerpo)
    datos = _json(texto) if estado in (200, 201) else None
    tid = str(datos.get("id", "")) if isinstance(datos, dict) else ""
    arrancador._anotar(brain, h_artex, "crear tarea", f"estado {estado}")
    if not _ID_TAREA.match(tid):
        return None, f"ARTEX no creó la tarea (estado {estado}" + (": ¿perfil sin clave o goal rechazado?" if estado == 400 else "") + ")."
    try:
        return _esperar_tarea(cliente, m, tid, arranques)
    except BaseException:                      # Ctrl+C u otro fallo con la tarea viva: no se ofrece apagar nada
        _conservar(arranques)
        raise


def _esperar_tarea(cliente, m, tid, arranques) -> tuple:
    esperado = 0
    ultimo = ""
    while True:
        estado, texto = cliente.get(f"/api/tasks/{tid}")
        datos = _json(texto) if estado == 200 else None
        ultimo = str(datos.get("status", "")) if isinstance(datos, dict) else ultimo
        if ultimo in ESTADOS_FINALES:
            fin = "terminó" if ultimo == "done" else "terminó con fallo"
            return (tid if ultimo == "done" else None), f"La tarea #{tid} {fin} tras ~{esperado // 60} min {esperado % 60} s."
        if ultimo in ESTADOS_QUE_NO_AVANZAN:
            _conservar(arranques)
            return None, f"La tarea #{tid} quedó en pausa en ARTEX: no la audito. Reanúdala en su IU y usa /laboratorio revisar."
        if esperado >= TOPE_TAREA_S:
            _conservar(arranques)
            return None, (f"La tarea #{tid} sigue corriendo tras {TOPE_TAREA_S // 60} min (estado «{ultimo or 'desconocido'}»): dejo de esperar y no la audito. "
                          "Cuando termine, usa /laboratorio revisar <carpeta> para auditarla.")
        m.esperar(PASO_TAREA_S)
        esperado += PASO_TAREA_S


def simulacion(o: Objetivo, carpeta: str) -> str:
    return "\n".join([
        f"SIMULADO (no arranqué ni lancé nada). Con «{o.nombre}» haría, con tu «sí» en cada acción:",
        f"  1. Arrancar Camelot ({arrancador.REGISTRO[o.herramienta].carpeta}) y ARTEX con el arrancador (y pedir sesión oculta si hace falta).",
        f"  2. Conectar ARTEX a la red interna {arrancador.REGISTRO[o.herramienta].red}.",
        f"  3. Crear una tarea nueva (POST /api/tasks) contra {o.url}: perfil «{PERFIL}», empresa «{EMPRESA}», cerco Allow · Domain (exact) = {o.host}.",
        f"  4. Esperar a que termine (hasta {TOPE_TAREA_S // 60} min)." + (f" Luego /laboratorio revisar {carpeta} sobre esa tarea." if carpeta else ""),
        "Para que corra de verdad: asia_2_x y \"laboratorio_artex_2x\": {\"real\": true} en tu settings.json.",
    ])


def partir(argumento: str) -> tuple:
    """(objetivo, carpeta, error)."""
    texto = str(argumento or "").strip()
    palabras = texto.split(maxsplit=1)
    if not palabras:
        return None, "", USO
    o = resolver_objetivo(palabras[0])
    if o is None:
        return None, "", f"«{palabras[0][:40]}» no es un objetivo autorizado. Hoy: {', '.join(sorted(OBJETIVOS))}. {USO}"
    return o, (palabras[1].strip().strip('"') if len(palabras) > 1 else ""), ""


def correr(brain, argumento, engine, ask) -> str:
    if not flag_2x.activo(brain.settings):
        return FLAG_APAGADO
    objetivo, carpeta, error = partir(argumento)
    if error:
        return error
    if not banco_pruebas.modo_real(brain):
        return simulacion(objetivo, carpeta)
    if carpeta:                                  # con carpeta: es exactamente `revisar --nueva` (ahí se arranca, lanza, espera, audita y se cierra)
        from core.x2.lab import revisar
        return revisar.revisar(brain, f'"{carpeta}" --nueva --objetivo {objetivo.nombre}', engine, ask)
    arranques = []
    try:
        tid, texto = lanzar(brain, objetivo, engine, ask, arranques)
    finally:
        cierre = arrancador.cerrar(brain, arranques, engine, ask) if arranques else []
    salida = texto + (f"\nSiguiente: /laboratorio revisar <carpeta_codigo> audita esa tarea (es la última de ARTEX)." if tid else "")
    return salida + ("\nCierre:\n" + "\n".join(f"  · {x}" for x in cierre) if cierre else "")

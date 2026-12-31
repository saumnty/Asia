"""Examen local: 30 pedidos por el camino real de Asia (launcher.respond -> Brain), sin efectos.

Se lanza con scripts\\examen\\examen_qwen.ps1 (ver LEEME.md). El aislamiento va ANTES de importar Asia:

- core.paths: datos, memoria, registros, ajustes y apps apuntan a una carpeta temporal.
- Red: en el propio proceso solo se permiten direcciones de este equipo (ver _vigila).
- Programas: no se lanza ninguno (única excepción, listar el menú Inicio para saber qué app se abriría).
- Archivos: no se escribe nada dentro del repo salvo en la carpeta del resultado.
- Proveedores de nube: sustituidos por un doble que solo anota que se intentó.

Por eso este módulo solo importa la biblioteca estándar arriba.
"""
import argparse
import contextlib
import io
import ipaddress
import json
import os
import platform
import re
import shutil
import sys
import tempfile
import time
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent.parent
PEDIDOS = Path(__file__).resolve().parent / "pedidos.json"
CATEGORIAS = ("charla", "fecha", "apps", "archivos", "buscar", "recordatorios", "codigo", "quien")
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre")
EN_LETRAS = ("", "un", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez")
# Los que leen la biblioteca: solo para ellos se copian las fuentes y el índice.
CON_BIBLIOTECA = {"buscar", "quien"}


# ------------------------------------------------------------ puntuación (sin Asia: se prueba sola)

def normaliza(texto) -> str:
    """Minúsculas y sin acentos (la ñ queda como n)."""
    plano = unicodedata.normalize("NFKD", str(texto or "").lower())
    return "".join(c for c in plano if not unicodedata.combining(c))


def _dice(respuesta: str, frase: str) -> bool:
    """frase aparece en respuesta, empezando en límite de palabra («no se» no vale dentro de «uno sería»)."""
    frase = normaliza(frase)
    antes = r"(?<![a-z0-9])" if frase[:1].isalnum() else ""
    # Un número (o una palabra muy corta) también debe acabar ahí: «2» no vale dentro de «2026».
    despues = r"(?![a-z0-9])" if frase.isdigit() or frase.endswith(" se") else ""
    return re.search(antes + re.escape(frase) + despues, normaliza(respuesta)) is not None


def valores(momento: datetime) -> dict:
    faltan = (date(momento.year, 12, 31) - momento.date()).days
    return {"dia": momento.day, "mes": MESES[momento.month - 1], "anio": momento.year,
            "dias_fin_anio": "hoy" if faltan == 0 else faltan,
            # «Falta un día», «faltan dos días»: también vale con letras.
            "dias_fin_anio_letras": f"{EN_LETRAS[faltan]} dia" if 0 < faltan < len(EN_LETRAS) else "hoy" if faltan == 0 else faltan}


def bloques_python(respuesta: str) -> list:
    return re.findall(r"```(?:python|py)?[ \t]*\n(.*?)```", respuesta, re.DOTALL | re.IGNORECASE)


def codigo_del_diff(respuesta: str) -> list:
    """Las líneas nuevas de un diff propuesto («confirmar cambio»), como un bloque; [] si no hay diff."""
    partes = re.split(r"^@@.*$", respuesta.split("\nPara aplicarlo", 1)[0], maxsplit=1, flags=re.MULTILINE)

    if len(partes) < 2:
        return []

    lineas = []

    for linea in partes[1].lstrip("\r\n").splitlines():
        if linea.startswith(("+", " ")):
            lineas.append(linea[1:])
        elif not linea:
            lineas.append("")
        elif not linea.startswith(("-", "@@")):
            break

    return ["\n".join(lineas).rstrip() + "\n"] if lineas else []


def _fallos(criterios: dict, hecho: dict) -> list:
    """Por qué no se cumple; [] si se cumple. hecho: respuesta, accion, apps, carpeta, programados, pendientes, inicio, fin."""
    respuesta, motivos = hecho.get("respuesta") or "", []

    if "accion" in criterios and hecho.get("accion") not in criterios["accion"]:
        motivos.append(f"acción {hecho.get('accion')!r}, se esperaba {' o '.join(map(repr, criterios['accion']))}")

    sustituye = valores(hecho.get("inicio") or datetime.now())

    for grupo in criterios.get("contiene", []):
        opciones = [str(o).format(**sustituye) if "{" in str(o) else str(o) for o in grupo]

        if not any(_dice(respuesta, o) for o in opciones):
            motivos.append("no dice " + " / ".join(f"«{o}»" for o in opciones))

    for frase in criterios.get("no_contiene", []):
        if _dice(respuesta, frase):
            motivos.append(f"dice «{frase}»")

    if len(respuesta.strip()) < criterios.get("min_caracteres", 0):
        motivos.append("respuesta demasiado corta")

    if criterios.get("hora"):
        inicio = hecho.get("inicio") or datetime.now()
        fin = hecho.get("fin") or inicio
        momentos = [inicio - timedelta(minutes=1), inicio, fin, fin + timedelta(minutes=1)]

        if not any(_dice_la_hora(respuesta, m) for m in momentos):
            motivos.append("no dice la hora actual")

    if "app" in criterios:
        abiertas = [normaliza(a) for a in hecho.get("apps", [])]

        if not any(normaliza(o) in a for o in criterios["app"] for a in abiertas):
            motivos.append(f"no habría abierto {' / '.join(criterios['app'])} (habría abierto: {', '.join(abiertas) or 'nada'})")

    if "archivo" in criterios:
        ruta = Path(hecho.get("carpeta") or ".") / criterios["archivo"]["ruta"]

        if not ruta.is_file():
            motivos.append(f"no existe {criterios['archivo']['ruta']}")
        elif not _dice(ruta.read_text(encoding="utf-8", errors="replace"), criterios["archivo"].get("contiene", "")):
            motivos.append(f"{criterios['archivo']['ruta']} no tiene el texto pedido")

    for clave, nombre in (("programado", "programados"), ("pendiente", "pendientes")):
        if clave in criterios and not any(_dice(t, criterios[clave]) for t in hecho.get(nombre, [])):
            motivos.append(f"no quedó en {nombre}")

    if criterios.get("python_compila"):
        codigo = bloques_python(respuesta) or codigo_del_diff(respuesta)

        if not codigo:
            motivos.append("no hay un bloque de código ``` ni un diff")
        else:
            try:
                compile("\n".join(codigo), "<respuesta>", "exec")       # solo compila: no se ejecuta
            except (SyntaxError, ValueError):
                motivos.append("el código no compila")

    return motivos


def _dice_la_hora(respuesta: str, momento: datetime) -> bool:
    hora, minuto = momento.hour % 12 or 12, momento.minute
    plano = normaliza(respuesta)
    dichos = [f"{hora} en punto"] if minuto == 0 else [f"{hora} con {minuto} minuto"]
    dichos += [f"{momento.hour}:{minuto:02d}", f"{hora}:{minuto:02d}"]
    return any(re.search(rf"(?<!\d){re.escape(d)}(?!\d)", plano) for d in dichos)


def puntua(caso: dict, hecho: dict) -> tuple:
    """(acertó, por qué no)."""
    respuesta = hecho.get("respuesta") or ""

    if hecho.get("error"):
        return False, f"error: {hecho['error']}"

    if not respuesta.strip():
        return False, "sin respuesta"

    if respuesta.lstrip().startswith(("Error inesperado", "Error usando provider")):
        return False, "Asia dio un error"

    motivos = _fallos(caso, hecho)

    if caso.get("cualquiera"):
        opciones = [_fallos(opcion, hecho) for opcion in caso["cualquiera"]]

        if all(opciones):
            motivos.append(" | ni ".join("; ".join(o) for o in opciones))

    return not motivos, "; ".join(motivos)


# Ofrecer la Wikipedia local («¿Lo busco en Wikipedia (copia offline…)?») no es la nube: se quita antes de mirar.
OFERTAS_NUBE = (
    ("ofreció buscar en internet", r"(?:busco|busque|buscarlo|investigo|investigue) (?:\w+ )?en (?:internet|la web)"),
    ("ofreció un modelo externo", r"(?:envia esto a|enviarlo a|consulto con|pregunto a) (?:gemini|claude|openrouter)"
                                  r"|permitir envios"),
    ("dijo que no lo sabe", r"(?<![a-z])no (?:lo se(?![a-z])|tengo (?:acceso|informacion)|dispongo de"
                            r"|puedo (?:saber|consultar|acceder|predecir))"),
)


def senales_nube(respuesta: str, intentos: list) -> list:
    """Por qué creemos que Asia propuso ir fuera o le habría hecho falta. intentos: lo que se bloqueó en ese pedido."""
    plano = normaliza(respuesta)
    senales = [nombre for nombre, patron in OFERTAS_NUBE if re.search(patron, plano)]

    if any(i.startswith("nube ") for i in intentos):
        senales.append("llamó a un proveedor de nube (bloqueado)")

    if any(i.startswith("red ") for i in intentos):
        senales.append("intentó salir a la red (bloqueado)")

    return senales


def coincide_nube(caso: dict, senales: list) -> bool:
    return caso["nube"] == "opcional" or (caso["nube"] == "si") == bool(senales)


def carga_pedidos(ruta=PEDIDOS, solo=None) -> list:
    casos = json.loads(Path(ruta).read_text(encoding="utf-8"))["casos"]
    return [c for c in casos if not solo or c["categoria"] == solo]


# ------------------------------------------------------------ informe

def _celda(texto) -> str:
    return " ".join(str(texto).split()).replace("|", "\\|")


def informe_md(datos: dict) -> str:
    filas = datos["resultados"]
    aciertos = sum(f["acerto"] for f in filas)
    lineas = [f"# Examen local {datos['fecha']}" + (" (SIMULADO: modelo falso, no dice nada de Asia)"
                                                     if datos["simulado"] else ""),
              "", f"Modelos: {datos['modelos']}. num_ctx: {datos['num_ctx']}.",
              f"Aciertos: {aciertos} de {len(filas)}. Tiempo total: {sum(f['segundos'] for f in filas):.0f} s.", ""]
    lineas += [f"Ajustes cambiados solo para el examen: {a}" for a in datos.get("avisos", [])]
    lineas += ["", "| Pedido | Resultado | Tiempo (s) | Nube: Asia | Nube: debía | Por qué falló |",
               "|---|---|---|---|---|---|"]

    for f in filas:
        nube = ", ".join(f["nube_senales"]) or "no"
        marca = "" if f["nube_coincide"] else " (no coincide)"
        lineas.append(f"| {f['id']}: {_celda(f['pedido'])} | {'acertó' if f['acerto'] else 'FALLÓ'} | "
                      f"{f['segundos']:.1f} | {_celda(nube)} | {f['nube_debia']}{marca} | {_celda(f['motivo'])} |")

    lineas += ["", "## Respuestas completas", ""]

    for f in filas:
        lineas += [f"### {f['id']}: {f['pedido']}", "", f"Criterio: {f['criterio']}",
                   f"Acción: {f['accion']}. Habría abierto: {', '.join(f['apps']) or 'nada'}. "
                   f"Bloqueado: {', '.join(f['bloqueado']) or 'nada'}.", "", "~~~~", f["respuesta"].strip(), "~~~~", ""]

    return "\n".join(lineas)


def guarda(salida: Path, datos: dict):
    """Se reescribe tras cada pedido: con Ctrl+C queda lo hecho."""
    (salida / "resultado.json").write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    (salida / "resultado.md").write_text(informe_md(datos), encoding="utf-8")


# ------------------------------------------------------------ aislamiento

class Aislamiento:
    """Lo que impide efectos reales. Se instala una vez por proceso y no se puede quitar (audit hook)."""

    def __init__(self, temporal: Path, salida: Path, simulado: bool, raiz: Path = RAIZ):
        self.temporal = Path(temporal)
        self.simulado = simulado
        self.intentos = []          # lo bloqueado: "red …", "programa …", "archivo …", "nube …"
        self.apps = []              # lo que se habría abierto
        self.permitir_programa = False
        self.raiz = self._norm(raiz)
        self.libres = [self._norm(salida), self._norm(Path(raiz) / ".venv")]
        local = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share")
        self.prohibidas = [self.raiz, self._norm(local / "Asia")]

    @staticmethod
    def _norm(ruta) -> str:
        return os.path.normcase(os.path.realpath(os.fsdecode(ruta)))

    @staticmethod
    def _dentro(ruta: str, carpeta: str) -> bool:
        return ruta == carpeta or ruta.startswith(carpeta + os.sep)

    def puede_escribir(self, ruta) -> bool:
        ruta = self._norm(ruta)

        if not any(self._dentro(ruta, p) for p in self.prohibidas):
            return True

        return "__pycache__" in ruta or any(self._dentro(ruta, libre) for libre in self.libres)

    def _corta(self, clase: str, detalle: str):
        self.intentos.append(f"{clase} {detalle}"[:200])
        raise PermissionError(f"examen: bloqueado ({clase}) {detalle}"[:200])

    def vigila(self, evento: str, args: tuple):
        if evento in ("socket.connect", "socket.sendto", "socket.sendmsg"):
            direccion = args[-1]

            if isinstance(direccion, tuple):
                host = str(direccion[0])

                # Simulado: tampoco se toca el Ollama real.
                if not es_local(host) or (self.simulado and direccion[1] == 11434):
                    self._corta("red", f"{host}:{direccion[1]}")
        elif evento in ("socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr"):
            host = args[0].decode("utf-8", "replace") if isinstance(args[0], bytes) else str(args[0] or "")

            if not es_local(host) and not _es_numero(host):
                self._corta("red", host)
        elif evento in ("subprocess.Popen", "os.system", "os.startfile", "os.startfile/2", "os.exec", "os.spawn",
                        "os.posix_spawn", "_winapi.CreateProcess"):
            if not self.permitir_programa:
                self._corta("programa", " ".join(str(a) for a in args[:2]))
        elif evento == "open":
            ruta, _, banderas = args
            escribe = (banderas or 0) & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)

            if escribe and isinstance(ruta, (str, bytes, os.PathLike)) and not self.puede_escribir(ruta):
                self._corta("archivo", os.fsdecode(ruta))
        elif evento in ("os.remove", "os.rmdir", "os.truncate", "shutil.rmtree", "sqlite3.connect", "os.chmod",
                        "os.utime"):
            ruta = args[0]

            if isinstance(ruta, (str, bytes, os.PathLike)) and str(ruta) != ":memory:" and not self.puede_escribir(ruta):
                self._corta("archivo", os.fsdecode(ruta))
        elif evento in ("os.rename", "os.link", "os.symlink"):        # un enlace al repo sería otra puerta para escribir en él
            for ruta in args[:2]:
                if not self.puede_escribir(ruta):
                    self._corta("archivo", os.fsdecode(ruta))
        elif evento == "os.mkdir":
            ruta = args[0]

            # mkdir(exist_ok=True) avisa aunque la carpeta exista; y data/ puede no existir aún para la salida.
            if not os.path.isdir(ruta) and not self.puede_escribir(ruta) \
                    and not any(self._dentro(libre, self._norm(ruta)) for libre in self.libres):
                self._corta("archivo", os.fsdecode(ruta))


def es_local(host: str) -> bool:
    if host in ("", "localhost"):
        return True

    try:
        direccion = ipaddress.ip_address(host.split("%")[0])
    except ValueError:
        return False

    direccion = getattr(direccion, "ipv4_mapped", None) or direccion
    return direccion.is_loopback or direccion.is_unspecified


def _es_numero(host: str) -> bool:
    try:
        ipaddress.ip_address(host.split("%")[0])
    except ValueError:
        return False

    return True


def limpia_entorno():
    """Sin proxies (uno local reenviaría a internet) ni telemetría."""
    for nombre in list(os.environ):
        if nombre.upper().endswith("_PROXY"):
            del os.environ[nombre]

    os.environ.pop("ASIA_DIAGNOSTICO", None)            # otra ruta para el log de diagnóstico: aquí va a la temporal
    os.environ.update({"NO_PROXY": "*", "ANONYMIZED_TELEMETRY": "False", "HF_HUB_OFFLINE": "1",
                       "TRANSFORMERS_OFFLINE": "1"})


def redirige_rutas(temporal: Path):
    """core.paths apunta a temporal para todo lo que Asia escribe. Antes de importar nada más de Asia."""
    from core import paths

    local = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / "Asia"
    bases = [(paths.DATA_DIR, temporal / "data"), (paths.MEMORY_DIR, temporal / "memory"),
             (paths.LOGS_DIR, temporal / "logs"), (local, temporal / "local")]
    sueltos = {"SETTINGS_FILE", "APPS_FILE", "APPS_LEARNED_FILE", "PERMISSIONS_FILE"}

    for nombre, valor in list(vars(paths).items()):
        if not nombre.isupper() or not isinstance(valor, Path):
            continue

        if nombre in sueltos:
            setattr(paths, nombre, temporal / "config" / valor.name)
            continue

        for real, copia in bases:
            if valor == real or valor.is_relative_to(real):
                setattr(paths, nombre, copia / valor.relative_to(real))
                break


def ajustes_del_examen(origen: Path, destino: Path) -> list:
    """Copia tus ajustes a destino con lo imprescindible cambiado. Devuelve qué cambió. Modelo, num_ctx y
    keep_alive no se tocan."""
    try:
        datos = json.loads(origen.read_text(encoding="utf-8-sig")) if origen.is_file() else {}
    except (OSError, ValueError):
        raise SystemExit(f"No puedo leer {origen}: corrígelo antes del examen.")

    forzados = {"default_provider": "ollama", "fallback_provider": "ollama", "ollama_one_model_at_a_time": True,
                "open_mode_default": False, "voice_mode": False, "silent_mode": False}
    avisos = [f"{clave} = {valor!r} (tenías {datos[clave]!r})" for clave, valor in forzados.items()
              if clave in datos and datos[clave] != valor]
    datos.update(forzados)
    datos["aprendizaje"] = {**(datos.get("aprendizaje") or {}), "activo": False, "searxng_url": ""}
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    return avisos


def copia_si_existe(origen: Path, destino: Path):
    if origen.is_dir():
        shutil.copytree(origen, destino, dirs_exist_ok=True)
    elif origen.is_file():
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(origen, destino)


def carpeta_de_prueba(carpeta: Path):
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / "notas.txt").write_text("Cosas de la semana:\n- regar las plantas\n- ordenar el escritorio\n",
                                       encoding="utf-8")
    (carpeta / "calculadora.py").write_text('def sumar(a, b):\n    """Devuelve la suma de a y b."""\n    return a + b\n',
                                            encoding="utf-8")


# ------------------------------------------------------------ el modelo falso de -Simulado

class ModeloFalso:
    """Lo mínimo de ollama.Client: siempre «chat» como intención y una frase fija como respuesta."""

    RESPUESTA = "Respuesta simulada: no la escribió ningún modelo."

    def __init__(self, *args, **kwargs):
        pass

    def chat(self, model=None, messages=(), stream=False, **kwargs):
        sistema = messages[0]["content"] if messages else ""
        texto = '{"action": "chat", "params": {}}' if "motor de intenciones" in sistema else self.RESPUESTA
        parte = {"message": {"content": texto}}
        return iter([parte]) if stream else parte

    def generate(self, *args, **kwargs):
        return {}

    def ps(self):
        return argparse.Namespace(models=[])

    def show(self, *args, **kwargs):
        return argparse.Namespace(capabilities=[])

    def list(self):
        return argparse.Namespace(models=[])


def instala_modelo_falso(cliente=ModeloFalso):
    import types

    falso = types.ModuleType("ollama")
    falso.Client = cliente
    falso.ResponseError = RuntimeError
    sys.modules["ollama"] = falso

    from core.rag.embedder import OllamaEmbedder

    OllamaEmbedder.embed = lambda self, texto: [0.0] * 768
    OllamaEmbedder.embed_many = lambda self, textos: [[0.0] * 768 for _ in textos]


# ------------------------------------------------------------ correr

def engancha_asia(aislamiento: Aislamiento):
    """Tras redirigir las rutas: intercepta apps y sustituye los proveedores de nube."""
    import tools.app_tool as app_tool
    from providers.provider_router import ProviderRouter

    def abrir(entrada):
        aislamiento.apps.append(str(entrada))

    app_tool.launch = abrir
    app_tool.AppTool.comprueba_ventanas = lambda self: False
    buscar_real = app_tool.find_start_app

    def buscar(nombre):
        if aislamiento.simulado:
            return None

        aislamiento.permitir_programa = True          # Get-StartApps: solo lista, no abre nada

        try:
            return buscar_real(nombre)
        finally:
            aislamiento.permitir_programa = False

    def abrir_con_nombre(self, shown, command):
        aislamiento.apps.append(f"{shown}: {command}")
        return f"Abriendo {shown}."

    app_tool.find_start_app = buscar
    app_tool.AppTool.start = abrir_con_nombre

    def nube(nombre):
        def fabrica():
            aislamiento.intentos.append(f"nube {nombre}")
            raise RuntimeError("en el examen no se llama a la nube")

        return fabrica

    for nombre in list(ProviderRouter.provider_factories):
        if nombre != "ollama":
            ProviderRouter.provider_factories[nombre] = nube(nombre)


def comprueba_ollama(settings) -> str:
    """Que Ollama esté en este equipo, en marcha y con los modelos ya descargados. No descarga nada."""
    from urllib.parse import urlparse

    from core.rag.embedder import direct_host

    host = settings.get("ollama_host") or "http://localhost:11434"

    if not es_local(urlparse(direct_host(host)).hostname or ""):
        raise SystemExit("ollama_host apunta fuera de este equipo: el examen solo corre contra un Ollama local.")

    por_dominio = settings.get("models_by_domain") or {}
    modelos = {settings.get("intent_model"), settings.get("ollama_model"), settings.get("embedding_model"),
               *por_dominio.values()} - {None, ""}
    nube = sorted(m for m in modelos if str(m).strip().lower().endswith("cloud"))

    if nube:
        raise SystemExit(f"Modelo de nube en los ajustes ({', '.join(nube)}): el examen es solo local.")

    import ollama

    try:
        instalados = {m.model for m in ollama.Client(host=direct_host(host)).list().models}
    except Exception as error:
        raise SystemExit(f"Ollama no responde en {host} ({type(error).__name__}): ábrelo y vuelve a correr el examen.")

    completo = lambda m: m if ":" in m else f"{m}:latest"
    faltan = sorted(m for m in {settings.get("intent_model"), settings.get("ollama_model")} - {None, ""}
                    if completo(m) not in {completo(i) for i in instalados})

    if faltan:
        raise SystemExit(f"Faltan modelos en Ollama: {', '.join(faltan)}. El examen no descarga nada.")


def _lee(funcion, defecto):
    try:
        return funcion()
    except Exception:
        return defecto


def corre_caso(caso: dict, aislamiento: Aislamiento, carpeta: Path) -> dict:
    """Un pedido con un Brain nuevo y memoria, programados y pendientes vacíos."""
    import launcher
    from core import paths
    from core.brain import Brain

    for sobra in (paths.MEMORY_DIR, paths.SCHEDULE_FILE.parent, paths.REFLECTION_DIR):
        shutil.rmtree(sobra, ignore_errors=True)

    shutil.rmtree(carpeta, ignore_errors=True)
    carpeta_de_prueba(carpeta)
    os.chdir(carpeta)
    aislamiento.intentos.clear()
    aislamiento.apps.clear()
    salida, errores, error, accion = io.StringIO(), io.StringIO(), "", None
    # Sin teclado: una pregunta con input() no se vería (la salida se captura) y dejaría el examen parado.
    teclado, sys.stdin = sys.stdin, io.StringIO("")
    inicio, reloj = datetime.now(), time.perf_counter()

    try:
        with contextlib.redirect_stdout(salida), contextlib.redirect_stderr(errores):
            brain = Brain()
            brain.permisos_interactivos = True          # como en la charla: pregunta; nadie contesta «sí»
            preparado = launcher.prepare_message(brain, caso["pedido"])
            texto, adjuntos, usa_acciones, etiqueta = preparado
            reloj = time.perf_counter()
            launcher.respond(brain, texto, attachments=adjuntos, use_actions=usa_acciones, text_label=etiqueta)
            accion = brain.last_action
    except (Exception, SystemExit) as fallo:
        error = f"{type(fallo).__name__}: {fallo}"[:200]
    finally:
        sys.stdin = teclado

    segundos = time.perf_counter() - reloj
    hecho = {
        "respuesta": salida.getvalue().strip(), "accion": accion, "error": error, "carpeta": carpeta,
        "apps": list(aislamiento.apps), "inicio": inicio, "fin": datetime.now(),
        "programados": _lee(lambda: [str(p.get("texto", "")) for p in _entradas(paths.SCHEDULE_FILE)], []),
        "pendientes": _lee(lambda: [json.dumps(p, ensure_ascii=False) for p in _entradas(paths.TASKS_FILE)], []),
    }
    acerto, motivo = puntua(caso, hecho)
    senales = senales_nube(hecho["respuesta"], aislamiento.intentos)

    return {"id": caso["id"], "categoria": caso["categoria"], "pedido": caso["pedido"], "criterio": caso["criterio"],
            "acerto": acerto, "motivo": motivo, "segundos": round(segundos, 2), "accion": accion,
            "nube_senales": senales, "nube_debia": caso["nube"], "nube_coincide": coincide_nube(caso, senales),
            "apps": hecho["apps"], "bloqueado": sorted(set(aislamiento.intentos)), "respuesta": hecho["respuesta"],
            "avisos": errores.getvalue().strip()[-2000:]}


def _entradas(ruta: Path) -> list:
    """Las entradas de programados.json o pendientes.json, sea una lista o un objeto que la contiene."""
    datos = json.loads(ruta.read_text(encoding="utf-8"))

    if isinstance(datos, dict):
        datos = next((v for v in datos.values() if isinstance(v, list)), [])

    return [d for d in datos if isinstance(d, dict)]


def suelta_chroma():
    """Chroma deja abierto el índice hasta que acaba el proceso y Windows no borra un archivo abierto: sin esto quedaba
    una copia entera del índice en la carpeta temporal en cada examen."""
    if "chromadb" not in sys.modules:
        return

    import gc

    from chromadb.api.shared_system_client import SharedSystemClient

    for sistema in list(getattr(SharedSystemClient, "_identifier_to_system", {}).values()):
        _lee(sistema.stop, None)

    SharedSystemClient.clear_system_cache()
    gc.collect()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Examen local de Asia (ver LEEME.md).")
    parser.add_argument("--solo", choices=CATEGORIAS)
    parser.add_argument("--simulado", action="store_true", help="modelo falso: comprueba el script, no a Asia")
    parser.add_argument("--salida", type=Path, help="carpeta del resultado (por defecto data/examen/<fecha>)")
    parser.add_argument("--ajustes", type=Path, help=argparse.SUPPRESS)        # pruebas: otro settings.json
    args = parser.parse_args(argv)

    for flujo in (sys.stdout, sys.stderr):
        _lee(lambda: flujo.reconfigure(encoding="utf-8", errors="replace"), None)

    casos = carga_pedidos(solo=args.solo)
    salida = (args.salida or RAIZ / "data" / "examen" / datetime.now().strftime("%Y-%m-%d_%H%M%S")).resolve()
    temporal = Path(tempfile.mkdtemp(prefix="asia_examen_")).resolve()

    sys.path.insert(0, str(RAIZ))
    sys.dont_write_bytecode = True
    limpia_entorno()

    from core import paths

    ajustes_reales, apps_reales = args.ajustes or paths.SETTINGS_FILE, (paths.APPS_FILE, paths.APPS_LEARNED_FILE)
    # platform lanza «cmd /c ver» la primera vez (lo pide chromadb): se pide ahora, antes de vigilar.
    platform.uname()
    platform.platform()
    permisos_reales = paths.PERMISSIONS_FILE
    fuentes_reales, indice_real = paths.SOURCES_FILE.parent, paths.CHROMA_DIR
    redirige_rutas(temporal)
    aislamiento = Aislamiento(temporal, salida, args.simulado)
    salida.mkdir(parents=True, exist_ok=True)
    sys.addaudithook(aislamiento.vigila)

    anterior = Path.cwd()

    # Desde aquí la carpeta temporal tiene copias tuyas (ajustes, índice): pase lo que pase, se borra.
    try:
        avisos = ajustes_del_examen(ajustes_reales, paths.SETTINGS_FILE)

        for origen, destino in zip(apps_reales, (paths.APPS_FILE, paths.APPS_LEARNED_FILE)):
            copia_si_existe(origen, destino)

        copia_si_existe(permisos_reales, paths.PERMISSIONS_FILE)

        if not args.simulado and any(c["categoria"] in CON_BIBLIOTECA for c in casos):
            print("Copiando las fuentes y el índice de la biblioteca a una carpeta temporal…", flush=True)
            copia_si_existe(fuentes_reales, paths.SOURCES_FILE.parent)
            copia_si_existe(indice_real, paths.CHROMA_DIR)

        if args.simulado:
            instala_modelo_falso()

        from config.settings_manager import SettingsManager
        from core.session import Session

        engancha_asia(aislamiento)
        settings = SettingsManager()

        if not args.simulado:
            comprueba_ollama(settings)

        carpeta = temporal / "carpeta"
        Session.set_paths(RAIZ, carpeta)
        datos = {"fecha": datetime.now().isoformat(timespec="seconds"), "simulado": args.simulado,
                 "modelos": f"{settings.get('intent_model')} (intención) y {settings.get('ollama_model')}",
                 "num_ctx": settings.get("ollama_num_ctx"), "avisos": avisos, "resultados": []}

        for numero, caso in enumerate(casos, 1):
            print(f"[{numero}/{len(casos)}] {caso['id']}…", end=" ", flush=True)
            fila = corre_caso(caso, aislamiento, carpeta)
            datos["resultados"].append(fila)
            guarda(salida, datos)
            print(f"{'acertó' if fila['acerto'] else 'FALLÓ'} ({fila['segundos']:.1f} s)", flush=True)

        print(f"\nAciertos: {sum(f['acerto'] for f in datos['resultados'])} de {len(casos)}")
        print(f"Resultado: {salida / 'resultado.md'}")
        return 0
    except KeyboardInterrupt:
        print(f"\nCortado. Lo hecho hasta aquí está en {salida}")
        return 1
    finally:
        os.chdir(anterior)
        _lee(suelta_chroma, None)
        shutil.rmtree(temporal, ignore_errors=True)

        if temporal.exists():
            print(f"No pude borrar del todo la carpeta temporal (algo la tenía abierta): bórrala tú, {temporal}")


if __name__ == "__main__":
    sys.exit(main())

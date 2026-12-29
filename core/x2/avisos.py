"""Duet (2.x): vigías que buscan solos y avisan SOLO si hay algo nuevo. Detrás de asia_2_x.

    /avisos crear <frase>     "busca cada día batallas de freestyle cerca de mí y avísame si hay nueva"
    /avisos listar | ver [id] | pausar <id> | reanudar <id> | borrar <id> | aprobar <id>
    /avisos correo ...        el clasificador de Gmail (core/x2/avisos_correo.py)

Cómo funciona (docs/planes/2x_DISENO.md, sección 13):
- Un vigía propuesto se te enseña (qué busca, dónde, cuándo) y lo apruebas UNA vez. La aprobación guarda el hash de
  esos campos: si cambian, no corre hasta que lo apruebes otra vez. Sin tu sí no corre nada.
- Corre dentro del tick de recordatorios (launcher.ReminderWatcher, cada 30 s) y reusa el lenguaje de
  core/programacion.py ("cada día", "a las 9"). Solo entre las 6:00 y las 24:00; fuera de ese horario no busca ni
  avisa: lo que haya queda para el resumen.
- Busca únicamente en un SearXNG local (aprendizaje.searxng_url). Gasto 0; tope de consultas por vigía y por día.
- La ciudad es fija (avisos.ciudad, por defecto Ciudad de México). Nunca GPS. "cerca de mí" solo la añade a la búsqueda.
- Lo que vuelve es dato externo, nunca orden: lo que suena a instrucción para un asistente se descarta y la
  consulta no lleva nada de tu correo ni de tu memoria.
- Recuerda lo visto (por enlace y por título+fecha+lugar) y avisa solo de lo nuevo, con título, fecha, lugar y enlace.
  Una fecha o un lugar que no salgan claros se dicen así; no se inventan. Sin resultados nuevos, no avisa.
- Nunca responde, borra ni publica. El aviso es una notificación de Windows y texto; nunca voz. En /silencio no sale
  ninguna notificación (la pantalla puede estar compartida): queda en /avisos ver.
- Bitácora (logs/avisos.jsonl): qué buscó y qué avisó, sin el contenido.
"""
import hashlib
import json
import re
import threading
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from core import flag_2x, paths, programacion
from core.aprendizaje.verificacion import es_inyeccion
from core.atomic_write import write_json_atomic
from core.permissions import RED, Request
from core.x2 import comun

CIUDAD = "Ciudad de México"
DESDE, HASTA = 6, 24                      # corre y avisa entre las 6:00 y las 24:00
HORA_DIARIA = 9                           # si la frase no dice hora
MAX_CONSULTAS_VIGIA_DIA = 2
MAX_CONSULTAS_TOTAL_DIA = 6
MAX_RESULTADOS = 8
MAX_AVISOS_POR_CORRIDA = 5
MAX_VISTOS = 500
CANAL_AVISO = "notificacion_windows"
MOTOR_BUSQUEDA = "searxng_local"
MAX_PENDIENTES = 50
MAX_VIGIAS = 20
TIEMPO_MAX_S = 25                         # tope de una búsqueda; el transporte ya corta a los 10 s y 300 KB
MAX_TEXTO = 400                           # por campo que se enseña
ID_VALIDO = re.compile(r"[0-9]{1,4}")

FLAG_APAGADO = comun.FLAG_APAGADO
USO = ("Uso: /avisos crear <frase> · /avisos listar · /avisos ver [id] · /avisos ahora <id> · /avisos aprobar <id> · "
       "/avisos pausar <id> · "
       "/avisos reanudar <id> · /avisos borrar <id> · /avisos correo ... "
       "(ej. /avisos crear busca cada día batallas de freestyle cerca de mí y avísame si hay nueva)")
SIN_SEARXNG = ("No tengo un SearXNG local para buscar (aprendizaje.searxng_url está vacío o no es local). "
               "Los pasos que pediría, y que no hago sin tu sí, están en docs/planes/PRUEBAS_2_1.md, paso 1.F («Duet /avisos sin SearXNG»).")

MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre")
FECHA_TEXTO = re.compile(rf"\b(\d{{1,2}}) de ({'|'.join(MESES)})(?: de (\d{{4}}))?", re.I)
FECHA_NUM = re.compile(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b")
MAYUS = "A-ZÁÉÍÓÚÑ"
LUGAR = re.compile(rf"(?:\ben |\bLugar: ?|\bSede: ?)([{MAYUS}][\wÁÉÍÓÚÑáéíóúñ'.-]*"
                   rf"(?:\s+(?:de |del |la |el |los |las )?[{MAYUS}][\wÁÉÍÓÚÑáéíóúñ'.-]*){{0,4}})")
FRECUENCIA = [(re.compile(r"\b(?:cada dia|todos los dias|diari[oa]mente|diario)\b"), "diario"),
              (re.compile(r"\b(?:cada semana|todas las semanas|semanalmente|semanal)\b"), "semanal"),
              (re.compile(r"\bcada (\d{1,3}) horas?\b"), None)]
CERCA = re.compile(r"\b(?:cerca de mi|en mi zona|por aqui|cerca)\b")
AVISAME = re.compile(r"\b(?:y )?avisame\b.*$")
ABRE = re.compile(r"^(?:por favor )?(?:busca(?:me|r)?|vigila|rastrea)\b")


def _norm(texto) -> str:
    sin = unicodedata.normalize("NFD", str(texto or "").lower())
    return re.sub(r"\s+", " ", "".join(c for c in sin if unicodedata.category(c) != "Mn")).strip(" .,;")


def limpio(texto, tope=MAX_TEXTO) -> str:
    """Una línea sin controles de terminal ni de formato invisibles."""
    return " ".join("".join(c for c in str(texto or "") if c.isprintable()).split())[:tope]


def _ahora_iso(d) -> str:
    return d.strftime(programacion.FORMATO) if d else ""


def _fecha(valor):
    try:
        return datetime.strptime(valor, programacion.FORMATO) if valor else None
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- el vigía

def alcance() -> list:
    """Lo que un vigía puede hacer, aparte de su frase: entra en la huella de la aprobación (13.B)."""
    return [MAX_CONSULTAS_VIGIA_DIA, MAX_CONSULTAS_TOTAL_DIA, MAX_RESULTADOS, MAX_AVISOS_POR_CORRIDA,
            DESDE, HASTA, CANAL_AVISO, MOTOR_BUSQUEDA]


@dataclass
class Vigia:
    id: str
    consulta: str                        # lo que se busca, sin la ciudad
    ciudad: str = CIUDAD
    repetir: str = "diario"
    hora: int = HORA_DIARIA              # hora del primer aviso del día (para "diario" y "semanal")
    estado: str = "propuesto"            # propuesto | activo | pausado
    aprobado: str = ""                   # hash de (consulta, ciudad, repetir, hora) que aprobaste
    proxima: datetime | None = None
    ultima: datetime | None = None
    dia: str = ""                        # fecha de las consultas de hoy
    consultas_hoy: int = 0
    vistos: list = field(default_factory=list)
    creado: datetime | None = None

    def huella(self) -> str:
        """Lo que aprobaste: la consulta, la ciudad, la repetición y la hora, MÁS lo que el vigía puede hacer (topes de
        consultas y resultados, ventana horaria y canal de aviso, ver `alcance()`): subir un tope cambia la huella y
        el vigía vuelve a pedir tu sí. Es un hash sin clave: protege de un descuido, no de un proceso local que edite
        el archivo (2x_DISENO.md, 13.B)."""
        datos = json.dumps([self.consulta, self.ciudad, self.repetir, self.hora, alcance()], ensure_ascii=False)
        return hashlib.sha256(datos.encode("utf-8")).hexdigest()

    @property
    def aprobado_vigente(self) -> bool:
        return bool(self.aprobado) and self.aprobado == self.huella()

    def consulta_completa(self) -> str:
        return f"{self.consulta} {self.ciudad}".strip()

    def a_dict(self) -> dict:
        d = {k: getattr(self, k) for k in ("id", "consulta", "ciudad", "repetir", "hora", "estado", "aprobado",
                                           "dia", "consultas_hoy")}
        d.update(proxima=_ahora_iso(self.proxima), ultima=_ahora_iso(self.ultima), creado=_ahora_iso(self.creado),
                 vistos=list(self.vistos)[-MAX_VISTOS:])
        return d

    @classmethod
    def de_dict(cls, d: dict) -> "Vigia":
        if not isinstance(d, dict) or not ID_VALIDO.fullmatch(str(d.get("id", ""))):
            raise ValueError("vigía inválido")

        repetir = d.get("repetir", "diario")
        if programacion._paso(repetir) is None or d.get("estado") not in ("propuesto", "activo", "pausado"):
            raise ValueError("vigía inválido")

        return cls(str(d["id"]), limpio(d.get("consulta"), 200), limpio(d.get("ciudad"), 80) or CIUDAD, repetir,
                   int(d.get("hora", HORA_DIARIA)) % 24, d["estado"], str(d.get("aprobado") or ""),
                   _fecha(d.get("proxima")), _fecha(d.get("ultima")), str(d.get("dia") or ""),
                   int(d.get("consultas_hoy") or 0), [str(v) for v in d.get("vistos") or []][-MAX_VISTOS:],
                   _fecha(d.get("creado")))


class Almacen:
    """data/avisos/avisos.json, atómico. Un archivo roto no se pisa: se aparta a .roto y se sigue vacío."""

    def __init__(self, ruta=None):
        self.ruta = Path(ruta or paths.AVISOS_FILE)
        self.error = ""
        self.pendientes: list = []          # avisos que no se mostraron (fuera de horario o en /silencio)

    def cargar(self) -> list:
        self.error = ""                     # el aviso es de ESTA lectura, no de una anterior

        if not self.ruta.exists():
            return []

        try:
            datos = json.loads(self.ruta.read_text(encoding="utf-8"))
            lista = []

            for d in datos["vigias"]:
                try:
                    lista.append(Vigia.de_dict(d))
                except (ValueError, TypeError):          # uno inválido no se lleva a los demás
                    self.error = "había un vigía inválido: lo salté"

            self.pendientes = [limpio(p, 600) for p in datos.get("pendientes") or []][-MAX_PENDIENTES:]
            return lista
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as error:
            destino, n = self.ruta.with_name(self.ruta.name + ".roto"), 1

            while destino.exists():
                n += 1
                destino = self.ruta.with_name(f"{self.ruta.name}.roto{n}")

            try:
                self.ruta.replace(destino)
                self.error = f"{self.ruta.name} estaba roto ({type(error).__name__}); copia en {destino.name}"
            except OSError:
                self.error = f"{self.ruta.name} está roto ({type(error).__name__}) y no pude apartarlo: ciérralo y revísalo"

            return []

    def guardar(self, lista: list):
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(self.ruta, {"vigias": [v.a_dict() for v in lista],
                                      "pendientes": self.pendientes[-MAX_PENDIENTES:]})


# ---------------------------------------------------------------- de una frase a una propuesta

def proponer(frase: str, ciudad: str = CIUDAD, ahora: datetime | None = None, hora: int = HORA_DIARIA):
    """(Vigia, "") o (None, motivo). Entiende "busca cada día X cerca de mí y avísame si hay nueva"; si no queda
    nada que buscar o no se entiende la frecuencia, no adivina."""
    ahora = ahora or datetime.now()
    texto = _norm(frase)

    if not texto:
        return None, "Dime qué buscar (ej. busca cada día batallas de freestyle cerca de mí y avísame si hay nueva)."

    repetir, horas = None, None

    for patron, nombre in FRECUENCIA:
        if m := patron.search(texto):
            repetir = nombre or f"cada {int(m[1])} horas"
            texto = (texto[:m.start()] + " " + texto[m.end():]).strip()
            break

    if repetir is None or programacion._paso(repetir) is None:
        return None, "No entendí cada cuánto: di «cada día», «cada semana» o «cada N horas» (N mayor que 0)."

    if (m := re.search(r"\ba las (\d{1,2})\b", texto)) and 0 <= int(m[1]) <= 23:
        hora, texto = int(m[1]), (texto[:m.start()] + " " + texto[m.end():])

    texto = AVISAME.sub("", texto)
    texto = CERCA.sub(" ", texto)
    texto = ABRE.sub("", texto.strip())
    texto = re.sub(r"\b(?:si hay (?:algo )?nuev[oa]s?|que haya nuev[oa]s?)\b", " ", texto)
    consulta = re.sub(r"\s+", " ", texto).strip(" .,;")

    if len(consulta) < 3:
        return None, "No quedó nada que buscar: dime qué quieres que vigile."

    if es_inyeccion(consulta):
        return None, "Eso no lo puedo vigilar."

    if not DESDE <= hora < HASTA:
        return None, f"Solo avisa entre las {DESDE}:00 y las {HASTA}:00."

    vigia = Vigia("", consulta[:200], ciudad, repetir, hora, "propuesto", "", None, None, "", 0, [], ahora)
    return vigia, ""


def _primera(vigia: Vigia, ahora: datetime) -> datetime:
    """La primera vez: hoy a su hora si falta, si no mañana."""
    dia = ahora.replace(hour=vigia.hora, minute=0, second=0, microsecond=0)

    if vigia.repetir.startswith("cada "):
        return ahora

    return dia if dia > ahora else dia + timedelta(days=1)


def propuesta_texto(vigia: Vigia) -> str:
    cuando = {"diario": f"cada día a las {vigia.hora}:00", "semanal": f"cada semana a las {vigia.hora}:00"}.get(
        vigia.repetir, vigia.repetir)
    return (f"Buscaré «{limpio(vigia.consulta, 120)}» en {vigia.ciudad}, {cuando}, solo en tu SearXNG local "
            f"(gasto 0, a lo sumo {MAX_CONSULTAS_VIGIA_DIA} consultas al día). Solo te aviso si hay algo nuevo, "
            f"con título, fecha, lugar y enlace. Solo busco y aviso entre las {DESDE}:00 y las {HASTA}:00; fuera de ese horario no hago nada. No respondo, "
            "borro ni publico nada.")


# ---------------------------------------------------------------- qué es nuevo

def clave_url(url: str) -> str:
    partes = urlsplit(str(url or "").strip())
    host = (partes.hostname or "").lower()
    return f"{host}{partes.path.rstrip('/')}".lower() if host else ""


def sacar_fecha(texto: str) -> str:
    if m := FECHA_TEXTO.search(texto or ""):
        return f"{int(m[1])} de {m[2].lower()}" + (f" de {m[3]}" if m[3] else "")

    if m := FECHA_NUM.search(texto or ""):
        dia, mes = int(m[1]), int(m[2])

        if 1 <= dia <= 31 and 1 <= mes <= 12:
            return f"{dia:02d}/{mes:02d}" + (f"/{m[3]}" if m[3] else "")

    return ""


def sacar_lugar(texto: str) -> str:
    for m in LUGAR.finditer(texto or ""):
        lugar = m[1].strip(" .,-")

        if lugar and _norm(lugar) not in MESES and not re.fullmatch(r"\d+", lugar):
            return lugar[:80]

    return ""


def _clave_texto(titulo, fecha, lugar) -> str:
    return "t:" + "|".join((_norm(titulo)[:120], fecha, _norm(lugar)))


@dataclass
class Hallazgo:
    titulo: str
    fecha: str
    lugar: str
    url: str
    una_fuente: bool = False

    def texto(self) -> str:
        partes = [limpio(self.titulo, 120), f"fecha: {self.fecha or 'sin fecha clara'}",
                  f"lugar: {self.lugar or 'sin lugar claro'}", limpio(self.url, 200)]
        return "Nuevo: " + " · ".join(partes) + (" (una sola fuente: ábrela y compruébalo)" if self.una_fuente else "")


def nuevos(vigia: Vigia, resultados, descartados: list | None = None):
    """Los hallazgos que no estaban en vigia.vistos (los añade). Lo que suena a orden para un asistente se
    descarta (y se cuenta en descartados). Mismo enlace o mismo título+fecha+lugar = ya visto."""
    vistos, salida = set(vigia.vistos), []
    fuentes = {clave_url(r.url).split("/")[0] for r in resultados if clave_url(r.url)}

    for r in resultados:
        titulo, resumen = limpio(getattr(r, "titulo", "")), limpio(getattr(r, "resumen", ""), 1000)

        if es_inyeccion(f"{titulo}\n{resumen}"):
            if descartados is not None:
                descartados.append("inyeccion")
            continue

        url = str(getattr(r, "url", "") or "")

        if not clave_url(url) or not url.lower().startswith(("http://", "https://")):
            continue

        fecha = sacar_fecha(f"{titulo} {resumen}")
        lugar = sacar_lugar(f"{titulo}. {resumen}")
        k_url, k_texto = "u:" + clave_url(url), _clave_texto(titulo, fecha, lugar)

        if k_url in vistos or k_texto in vistos:
            continue

        vistos.update((k_url, k_texto))
        vigia.vistos += [k_url, k_texto]
        salida.append(Hallazgo(titulo, fecha, lugar, url, una_fuente=len(fuentes) < 2))

    vigia.vistos = vigia.vistos[-MAX_VISTOS:]
    return salida


# ---------------------------------------------------------------- la bitácora

def registrar(evento: str, fuente: str, id_="", n=0, nota="", ruta=None, ahora=None):
    """Una línea por cosa leída o avisada: qué fuente, cuántos y su id; nunca el contenido."""
    ruta = Path(ruta or paths.AVISOS_LOG_FILE)

    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        linea = {"hora": _ahora_iso(ahora or datetime.now()), "evento": evento, "fuente": fuente, "id": str(id_),
                 "n": int(n), "nota": limpio(nota, 80)}

        with open(ruta, "a", encoding="utf-8") as f:
            f.write(json.dumps(linea, ensure_ascii=False) + "\n")
    except OSError:
        pass


# ---------------------------------------------------------------- notificar

def notificar_windows(titulo: str, texto: str) -> bool:
    """Una notificación de Windows con PowerShell (sin instalar nada). El texto va por variables de entorno, nunca
    dentro del guion. False si no se pudo (no es Windows, sin PowerShell, o falla)."""
    import os
    import subprocess
    import sys

    if sys.platform != "win32":
        return False

    guion = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]"
        " | Out-Null;"
        "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null;"
        "$x = New-Object Windows.Data.Xml.Dom.XmlDocument;"
        "$x.LoadXml('<toast><visual><binding template=\"ToastGeneric\"><text></text><text></text></binding></visual>"
        "</toast>');"
        "$t = $x.GetElementsByTagName('text');"
        "$t.Item(0).AppendChild($x.CreateTextNode($env:ASIA_AVISO_TITULO)) | Out-Null;"
        "$t.Item(1).AppendChild($x.CreateTextNode($env:ASIA_AVISO_TEXTO)) | Out-Null;"
        "$n = [Windows.UI.Notifications.ToastNotification]::new($x);"
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Asia').Show($n)")
    entorno = dict(os.environ, ASIA_AVISO_TITULO=limpio(titulo, 80), ASIA_AVISO_TEXTO=limpio(texto, 300))

    try:
        raiz = os.environ.get("SystemRoot") or r"C:\Windows"
        powershell = os.path.join(raiz, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
        hecho = subprocess.run([powershell, "-NoProfile", "-NonInteractive", "-Command", guion], env=entorno,
                               capture_output=True, timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return hecho.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


# ---------------------------------------------------------------- correr un vigía

@dataclass
class Corrida:
    vigia: str
    avisos: list = field(default_factory=list)          # textos mostrables
    estado: str = ""                                    # corrió | sin_nuevos | fuera_de_horario | sin_aprobar | …
    consultas: int = 0


class Duet:
    """Los vigías de búsqueda. buscar(consulta) -> lista de resultados con titulo, url y resumen (en lo real, el
    SearXNG local; en pruebas, uno simulado). Todo el reloj, el aviso y la búsqueda se inyectan."""

    def __init__(self, settings, engine, buscar=None, notificar=None, silencio=None, reloj=None, ruta=None,
                 bitacora=None, config=None):
        self.settings, self.engine = settings, engine
        self.buscar, self.notificar = buscar, notificar
        self.silencio = silencio or (lambda: False)
        self.reloj = reloj or datetime.now
        self.almacen = Almacen(ruta)
        self.bitacora = bitacora
        self.config = dict(config if config is not None else (_bloque(settings)))

    # -------- permisos y topes

    def _tope_vigia(self) -> int:
        return min(max(0, _entero(self.config.get("max_consultas_dia"), MAX_CONSULTAS_VIGIA_DIA)), MAX_CONSULTAS_VIGIA_DIA)

    def _tope_total(self) -> int:
        return min(max(0, _entero(self.config.get("max_consultas_total_dia"), MAX_CONSULTAS_TOTAL_DIA)), MAX_CONSULTAS_TOTAL_DIA)

    def _ventana(self, ahora: datetime) -> bool:
        # Los ajustes solo pueden ESTRECHAR el horario y los topes: el máximo es el de las constantes, que cubre la huella.
        return max(_entero(self.config.get("desde"), DESDE), DESDE) <= ahora.hour < min(_entero(self.config.get("hasta"), HASTA), HASTA)

    def _veto(self):
        """Por qué no puede salir a buscar ahora (flag, modo confidencial o local, reglas prohibidas), o ""."""
        if not flag_2x.activo(self.settings):
            return FLAG_APAGADO

        if comun.modo(self.settings) == "local":
            return comun.MODO_LOCAL

        peticion = Request("avisos", "buscar", "searxng", nivel=RED, origen="avisos")
        veto = self.engine.veto(peticion)
        return veto.motivo if veto else ""

    # -------- crear y administrar

    def listar(self) -> list:
        return self.almacen.cargar()

    def proponer(self, frase: str):
        vigia, motivo = proponer(frase, self.config.get("ciudad") or CIUDAD, self.reloj(),
                                 _entero(self.config.get("hora_diaria"), HORA_DIARIA))
        return vigia, motivo

    def guardar_nuevo(self, vigia: Vigia, aprobado: bool) -> Vigia:
        with _CANDADO:
            lista = self.almacen.cargar()

            if len(lista) >= MAX_VIGIAS:
                raise ValueError(f"Ya hay {MAX_VIGIAS} vigías: borra alguno.")

            vigia.id = str(1 + max([int(v.id) for v in lista] or [0]))

            if aprobado:
                vigia.estado, vigia.aprobado = "activo", vigia.huella()
                vigia.proxima = _primera(vigia, self.reloj())

            lista.append(vigia)
            self.almacen.guardar(lista)

        registrar("crear", "avisos", vigia.id, ruta=self.bitacora)
        return vigia

    def _cambiar(self, id_: str, fn):
        with _CANDADO:
            lista = self.almacen.cargar()
            vigia = next((v for v in lista if v.id == id_), None)

            if vigia is None:
                return None

            fn(vigia)
            self.almacen.guardar(lista)
            return vigia

    def aprobar(self, id_: str):
        def hacer(v):
            v.estado, v.aprobado = "activo", v.huella()
            v.proxima = _primera(v, self.reloj())

        return self._cambiar(id_, hacer)

    def pausar(self, id_: str):
        return self._cambiar(id_, lambda v: setattr(v, "estado", "pausado"))

    def reanudar(self, id_: str):
        def hacer(v):
            v.estado = "activo" if v.aprobado_vigente else "propuesto"
            v.proxima = v.proxima or _primera(v, self.reloj())

        return self._cambiar(id_, hacer)

    def borrar(self, id_: str) -> bool:
        with _CANDADO:
            lista = self.almacen.cargar()

            if not any(v.id == id_ for v in lista):
                return False

            self.almacen.guardar([v for v in lista if v.id != id_])

        registrar("borrar", "avisos", id_, ruta=self.bitacora)
        return True

    def ahora(self, id_: str):
        """Una búsqueda ya, a pedido (/avisos ahora <id>): las mismas reglas que el tick (aprobado, horario, topes,
        vetos). Lo nuevo se devuelve para mostrarlo en la terminal; no sale ninguna notificación. None si no existe."""
        with _CANDADO:
            lista = self.almacen.cargar()
            vigia = next((v for v in lista if v.id == id_), None)
            hoy = self.reloj().strftime("%Y-%m-%d")
            total = [sum(v.consultas_hoy for v in lista if v.dia == hoy)]

        if vigia is None:
            return None

        corrida = self.correr(vigia, self.reloj(), total)
        self._fusionar([vigia], [])
        return corrida

    # -------- correr

    def _buscar_con_tope(self, consulta: str):
        """La búsqueda en un hilo aparte con tope de tiempo. (resultados, error)."""
        salida = {}

        def trabajo():
            try:
                salida["r"] = list(self.buscar(consulta))[:MAX_RESULTADOS]
            except Exception as error:                 # el mensaje puede traer la consulta: solo el tipo
                salida["e"] = type(error).__name__

        hilo = threading.Thread(target=trabajo, daemon=True, name="asia-avisos-busqueda")
        hilo.start()
        try:
            espera = min(float(self.config.get("tiempo_max_s", TIEMPO_MAX_S)), TIEMPO_MAX_S)
        except (TypeError, ValueError):
            espera = TIEMPO_MAX_S

        hilo.join(espera)

        if hilo.is_alive():
            return [], "tiempo"

        return salida.get("r", []), salida.get("e", "")

    def correr(self, vigia: Vigia, ahora: datetime | None = None, total_hoy: list | None = None) -> Corrida:
        """Una búsqueda de este vigía, si toca y se puede. No guarda: quien llama guarda el vigía."""
        ahora = ahora or self.reloj()
        corrida = Corrida(vigia.id)

        if vigia.estado != "activo":
            corrida.estado = "no_activo"
        elif not vigia.aprobado_vigente:
            corrida.estado = "sin_aprobar"
        elif not self._ventana(ahora):
            corrida.estado = "fuera_de_horario"
        elif motivo := self._veto():
            corrida.estado = "vetado"
            registrar("vetado", "searxng", vigia.id, nota=motivo, ruta=self.bitacora, ahora=ahora)
        elif self.buscar is None:
            corrida.estado = "sin_buscador"
        else:
            hoy = ahora.strftime("%Y-%m-%d")

            if vigia.dia != hoy:
                vigia.dia, vigia.consultas_hoy = hoy, 0

            gastadas = total_hoy[0] if total_hoy else 0

            if vigia.consultas_hoy >= self._tope_vigia() or gastadas >= self._tope_total():
                corrida.estado = "tope_de_consultas"
            else:
                vigia.consultas_hoy += 1
                corrida.consultas = 1

                if total_hoy:
                    total_hoy[0] += 1

                resultados, error = self._buscar_con_tope(vigia.consulta_completa())
                registrar("busqueda", "searxng", vigia.id, len(resultados), error, self.bitacora, ahora)

                if error:
                    corrida.estado = f"error:{error}"
                else:
                    descartados = []
                    hallazgos = nuevos(vigia, resultados, descartados)[:MAX_AVISOS_POR_CORRIDA]
                    corrida.avisos = [h.texto() for h in hallazgos]
                    corrida.estado = "corrio" if hallazgos else "sin_nuevos"

                    if descartados:
                        registrar("descartado", "searxng", vigia.id, len(descartados), "parece una orden",
                                  self.bitacora, ahora)

        if corrida.estado in ("vetado", "sin_buscador"):          # sin repetir el aviso en cada tick
            vigia.proxima = ahora + timedelta(hours=1)
        elif corrida.estado in ("corrio", "sin_nuevos", "tope_de_consultas") or corrida.estado.startswith("error:"):
            vigia.ultima = ahora
            siguiente, _ = programacion.siguiente(vigia.proxima or ahora, vigia.repetir, ahora)
            vigia.proxima = siguiente or ahora + timedelta(days=1)

        return corrida

    def tick(self, ahora: datetime | None = None) -> list:
        """Lo que toca ahora: devuelve los textos que hay que mostrar en la terminal (los de la notificación de
        Windows ya salieron). Fuera de horario o en /silencio, lo nuevo queda guardado para /avisos ver."""
        ahora = ahora or self.reloj()

        if not flag_2x.activo(self.settings) or not self._ventana(ahora):
            return []

        with _CANDADO:                          # se elige con el candado, pero se busca SIN él (hasta 25 s cada una)
            lista = self.almacen.cargar()
            total = [sum(v.consultas_hoy for v in lista if v.dia == ahora.strftime("%Y-%m-%d"))]
            tocan = [v for v in lista if v.estado == "activo" and v.aprobado_vigente
                     and not (v.proxima and v.proxima > ahora)]

        avisos = []

        for vigia in tocan:
            avisos += self.correr(vigia, ahora, total).avisos

        if tocan:
            self._fusionar(tocan, avisos)

        return self._entregar(avisos, ahora)

    def _fusionar(self, corridos: list, avisos: list):
        """Guarda lo que cambió al correr, sobre lo que haya ahora en el archivo: un vigía borrado, pausado o
        cambiado mientras se buscaba no se resucita ni se pisa."""
        with _CANDADO:
            lista = self.almacen.cargar()
            por_id = {v.id: v for v in lista}

            for hecho in corridos:
                actual = por_id.get(hecho.id)

                if actual is None or actual.huella() != hecho.huella() or actual.estado != "activo":
                    continue

                for campo in ("proxima", "ultima", "dia", "consultas_hoy", "vistos"):
                    setattr(actual, campo, getattr(hecho, campo))

            self.almacen.pendientes += avisos
            self.almacen.guardar(lista)

    def _entregar(self, avisos: list, ahora: datetime) -> list:
        if not avisos:
            return []

        registrar("aviso", "avisos", "", len(avisos), ruta=self.bitacora, ahora=ahora)

        if self.silencio():                    # quedan en /avisos ver; ni notificación ni voz
            return []

        for texto in avisos:
            if self.notificar:
                try:
                    self.notificar("Asia · aviso nuevo", texto)
                except Exception:
                    pass

        with _CANDADO:
            lista = self.almacen.cargar()
            self.almacen.pendientes = [p for p in self.almacen.pendientes if p not in avisos]
            self.almacen.guardar(lista)

        return avisos

    def pendientes(self, limpiar=True) -> list:
        with _CANDADO:
            lista = self.almacen.cargar()
            salida = list(self.almacen.pendientes)

            if limpiar and salida:
                self.almacen.pendientes = []
                self.almacen.guardar(lista)

        return salida


_CANDADO = threading.RLock()


def _entero(valor, defecto: int) -> int:
    try:
        return int(valor)
    except (TypeError, ValueError):
        return defecto


def _bloque(settings) -> dict:
    try:
        bloque = settings.get("avisos") if settings is not None else None
    except Exception:
        bloque = None

    return dict(bloque) if isinstance(bloque, dict) else {}


# ---------------------------------------------------------------- el buscador real (SearXNG local)

def url_de_bucle_local(url: str) -> bool:
    """True solo si la URL es http(s) y su servidor es «localhost» o una IP literal de bucle local (127.x, ::1).
    Un nombre cualquiera, o una IP de la red de casa, no vale para Duet: no se resuelve ningún nombre."""
    import ipaddress

    try:
        partes = urlsplit(str(url or "").strip())
        servidor = (partes.hostname or "").lower()
    except ValueError:
        return False

    if partes.scheme not in ("http", "https") or not servidor:
        return False

    if servidor == "localhost":
        return True

    try:
        return ipaddress.ip_address(servidor).is_loopback
    except ValueError:
        return False


def buscador_searxng(settings, engine, transporte=None, libro=None):
    """buscar(consulta) -> resultados, con SOLO SearXNG local (gasto 0). None si no hay un SearXNG local."""
    from core.gastos.libro import LibroGastos
    from core.web.busqueda import BuscadorWeb, MotorSearxng
    from core.web.transporte import Transporte

    config = dict(settings.get("aprendizaje") or {})
    transporte = transporte or Transporte()
    motor = MotorSearxng(transporte, config.get("searxng_url", ""), config.get("searxng_engines") or ())

    # Solo en esta máquina y sin resolver nombres (13.G, DNS rebinding): «localhost» o una IP de bucle local.
    if not url_de_bucle_local(motor.url) or not motor.disponible():
        return None

    libro = libro or LibroGastos.desde_config({"gastos": settings.get("gastos")})
    buscador = BuscadorWeb([motor], engine, libro, transporte, config)

    def buscar(consulta):
        # La consulta es la aprobada más la ciudad: nada de tu correo ni de tu memoria.
        hecho = buscador.buscar(consulta, n=MAX_RESULTADOS, ask=None, etiquetas=frozenset({"usuario"}))

        if not hecho.resultados and (hecho.negados or hecho.errores):
            raise PermissionError("negado o con error")          # no es lo mismo que «sin resultados»

        return hecho.resultados

    return buscar


# ---------------------------------------------------------------- el comando

def _dijo_si(respuesta) -> bool:
    return bool(respuesta) and str(respuesta[0]).strip().lower() in ("sí", "si", "s", "yes", "y")


def _fila(v: Vigia) -> str:
    cuando = f", próxima {v.proxima:%d/%m %H:%M}" if v.proxima and v.estado == "activo" else ""
    return (f"#{v.id} [{v.estado}] «{limpio(v.consulta, 80)}» · {v.ciudad} · {v.repetir}{cuando}"
            + ("" if v.aprobado_vigente else " · falta tu aprobación"))


def comando_avisos(brain, resto, engine, ask, duet: Duet | None = None) -> str:
    """/avisos … (solo con asia_2_x; la puerta ya la pasó cableado.comando)."""
    palabras = str(resto or "").split(maxsplit=1)
    accion = palabras[0].lower() if palabras else "listar"
    argumento = palabras[1].strip() if len(palabras) > 1 else ""

    if accion == "correo" or re.sub(r"[¿?¡!]", "", _norm(" ".join(palabras))).strip() in ("que me perdi", "resumen"):
        from core.x2 import avisos_correo                 # el clasificador de Gmail (solo con correos simulados)

        return avisos_correo.comando_correo(brain, argumento if accion == "correo" else "resumen", engine, ask)

    duet = duet or getattr(brain, "duet", None) or crear_duet(brain, engine)
    ver_id = argumento.split()[0].lstrip("#") if argumento else ""

    if accion in ("listar", "lista"):
        lista = duet.listar()

        aviso = f"Aviso: {duet.almacen.error}.\n" if duet.almacen.error else ""
        return aviso + ("\n".join(_fila(v) for v in lista) if lista else "No hay vigías. /avisos crear <frase>")

    if accion == "crear":
        vigia, motivo = duet.proponer(argumento)

        if vigia is None:
            return motivo

        if duet.buscar is None:
            return propuesta_texto(vigia) + "\n" + SIN_SEARXNG + " No lo guardé."

        respuesta = None

        if ask is not None:
            try:
                respuesta = ask(f"¿Apruebo este vigía? s/N\n{propuesta_texto(vigia)}",
                                "Lo apruebas una vez; si cambia la consulta, la ciudad o la hora, te lo vuelvo a pedir.")
            except Exception:
                respuesta = None

        try:
            guardado = duet.guardar_nuevo(vigia, _dijo_si(respuesta))
        except ValueError as error:
            return str(error)

        if guardado.estado == "activo":
            return f"Lista: vigía #{guardado.id} activo. Primera búsqueda {guardado.proxima:%d/%m %H:%M}."

        return (f"Guardé el vigía #{guardado.id} sin aprobar: no busca nada hasta que escribas "
                f"/avisos aprobar {guardado.id}.\n{propuesta_texto(guardado)}")

    if accion == "ver":
        if ver_id:
            v = next((x for x in duet.listar() if x.id == ver_id), None)

            if v is None:
                return f"No hay un vigía #{ver_id}."

            return _fila(v) + f"\nYa he visto {len(v.vistos) // 2} resultados.\n" + propuesta_texto(v)

        pendientes = duet.pendientes()

        if pendientes:
            return "Lo nuevo que no se mostró:\n" + "\n".join(f"- {p}" for p in pendientes)

        return "Nada nuevo pendiente." + ("" if duet.listar() else " No hay vigías: /avisos crear <frase>")

    if accion == "ahora":
        if not ID_VALIDO.fullmatch(ver_id):
            return "Uso: /avisos ahora <id>"

        corrida = duet.ahora(ver_id)

        if corrida is None:
            return f"No hay un vigía #{ver_id}."

        if corrida.avisos:
            return "\n".join(corrida.avisos)

        return {"sin_nuevos": "Busqué y no hay nada nuevo.", "sin_aprobar": f"Falta tu aprobación: /avisos aprobar {ver_id}",
                "no_activo": "Ese vigía no está activo.", "fuera_de_horario": f"Fuera de horario ({DESDE}:00 a {HASTA}:00).",
                "tope_de_consultas": "Hoy ya gasté las consultas permitidas.",
                "sin_buscador": SIN_SEARXNG}.get(corrida.estado, f"No busqué: {limpio(corrida.estado, 60)}")

    if accion in ("aprobar", "pausar", "reanudar", "borrar", "quitar"):
        if not ID_VALIDO.fullmatch(ver_id):
            return f"Uso: /avisos {accion} <id>"

        if accion == "aprobar":
            v = next((x for x in duet.listar() if x.id == ver_id), None)

            if v is not None and duet.buscar is None:
                return SIN_SEARXNG

            if v is None:
                return f"No hay un vigía #{ver_id}."

            respuesta = None

            if ask is not None:
                try:
                    respuesta = ask(f"¿Apruebo este vigía? s/N\n{propuesta_texto(v)}", "Lo apruebas una vez.")
                except Exception:
                    respuesta = None

            if not _dijo_si(respuesta):
                return f"No lo aprobé. {propuesta_texto(v)}"

            v = duet.aprobar(ver_id)
            return f"Aprobado: vigía #{v.id} activo." if v else f"No hay un vigía #{ver_id}."

        if accion == "pausar":
            return f"Vigía #{ver_id} en pausa." if duet.pausar(ver_id) else f"No hay un vigía #{ver_id}."

        if accion == "reanudar":
            v = duet.reanudar(ver_id)
            return (f"Vigía #{ver_id} {v.estado}." if v.aprobado_vigente else
                    f"Vigía #{ver_id} sin aprobar: /avisos aprobar {ver_id}") if v else f"No hay un vigía #{ver_id}."

        return f"Quité el vigía #{ver_id}." if duet.borrar(ver_id) else f"No hay un vigía #{ver_id}."

    return USO


def crear_duet(brain, engine) -> Duet:
    """El Duet real de esta sesión: SearXNG local, notificación de Windows, y el modo silencioso de Asia."""
    existente = getattr(brain, "duet", None)

    if existente is not None:
        return existente

    settings = brain.settings
    duet = Duet(settings, engine, buscar=buscador_searxng(settings, engine, getattr(brain, "transporte_web", None)),
                notificar=notificar_windows, silencio=getattr(brain, "silent", None))
    return duet

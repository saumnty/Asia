"""O3 y O4 · Un agente pequeño por equipo y sus permisos, SIMULADO (solo con asia_2_x). Sin sockets: nada sale a la red.

    /equipos [listar] | alta <alias> | baja <alias> | ver <alias> carpetas | ver <alias> listar|leer <carpeta> [ruta]
             | escribir <alias> <carpeta> <ruta> <texto> | correr <alias> <carpeta> <programa> [args] | despertar <alias>

**Forma** (la de la extensión de Chrome: el agente se conecta él solo; el central nunca entra en el equipo):
    agente --POST /agente/sondear--> central   (recoge órdenes)      agente --POST /agente/resultado--> central
Las dos rutas usan `Peticion` y `Respuesta` de core/x2/servidor.py, que las pasa a `Central.atender` (la misma Central
que usa /equipos). Falta el programa agente para otro equipo: los de las pruebas van en memoria.

**O4, dos puertas.** En el central: ver es libre (lo anota el motor) y controlar pregunta cada vez. En el equipo: el
agente es el servidor de core/x2/mcp_pc.py, con las carpetas y programas que se eligieron ALLÍ y su propia pregunta al
dueño; el central no puede ampliarlos. Modo confidencial `local`: se corta todo. Wake-on-LAN es el de /despertar.
"""
import hashlib
import hmac
import json
import re
import secrets
import shlex
import threading
import time
from datetime import datetime
from pathlib import Path

from core import paths
from core.atomic_write import write_json_atomic
from core.permissions import EJECUTAR, LEER, Request
from core.provenance import HERRAMIENTA, como_dato
from core.secrets_filter import redact
from core.x2 import aparatos, comun
from core.x2.servidor import Peticion, Respuesta

ALIAS = re.compile(r"^[a-z0-9][a-z0-9_-]{0,29}$")
VER = ("carpetas", "listar", "leer")
CONTROLAR = ("escribir", "ejecutar")
MAX_CUERPO = 1_200_000
MAX_PENDIENTES = 20
MAX_RESULTADO = 8_000
MAX_GUARDADOS = 100                  # resultados sin ver
ENTREGADA_S = 600                    # hasta cuándo se acepta el resultado de una orden recogida
MAX_FALLOS = 5
VENTANA_FALLOS_S = 300
CADUCA_S = 120                       # una orden aprobada no se ejecuta horas después
USO = ("Uso: /equipos [listar] | alta <alias> | baja <alias> | ver <alias> carpetas|listar|leer [carpeta] [ruta] | "
       "escribir <alias> <carpeta> <ruta> <texto> | correr <alias> <carpeta> <programa> [args] | despertar <alias> | resultados")
SIN_AGENTE = ("Anotado, pero ese equipo no está conectado (hoy no hay agentes reales): la orden queda pendiente 2 minutos. "
              "Si la recoge, mira el resultado con /equipos resultados.")


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8", "replace")).hexdigest()


class Central:
    def __init__(self, settings, engine, archivo=None, bitacora=None, reloj=time.monotonic):
        self.settings, self.engine, self.reloj = settings, engine, reloj
        self.archivo = Path(archivo or paths.AGENTS_FILE)
        self.log = Path(bitacora or paths.AGENTS_FILE.parent / "bitacora.jsonl")
        self.pendientes, self.resultados, self.fallos = {}, {}, []
        self._n = 0
        self.entregadas = {}                        # alias -> {id: hasta}: solo de esas se acepta un resultado
        self.vigente = None                         # () -> el motor de ahora (lo pone central_de)
        self._ultimo_rechazo = -1e9
        self._candado = threading.RLock()           # el hilo HTTP (agentes) y la terminal

    # ------------------------------------------------------------ registro (solo el hash de cada token)
    def equipos(self) -> dict:
        try:
            datos = json.loads(self.archivo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return {a: h for a, h in datos.items() if ALIAS.match(a) and isinstance(h, str)} if isinstance(datos, dict) else {}

    def _guardar(self, datos):
        self.archivo.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(self.archivo, datos)

    def _anotar(self, evento, alias, detalle=""):
        self.log.parent.mkdir(parents=True, exist_ok=True)
        with open(self.log, "a", encoding="utf-8") as f:
            f.write(json.dumps({"hora": datetime.now().isoformat(timespec="seconds"), "evento": evento, "equipo": alias,
                                "detalle": redact(detalle)[0][:120]}, ensure_ascii=False) + "\n")

    def _puerta(self, peticion, ask=None):
        return comun.puerta(self.settings, self.engine, peticion, ask, red=True)

    def alta(self, alias, ask=None) -> tuple:
        """(token, "") una sola vez, o (None, motivo)."""
        if not ALIAS.match(alias):
            return None, "El alias va en minúsculas, números, «-» o «_» (hasta 30)."
        datos = self.equipos()
        if alias in datos:
            return None, f"«{alias}» ya está dado de alta (/equipos baja {alias})."
        paso = self._puerta(Request("x2-equipos", "ejecutar", f"alta-{alias}-{secrets.token_hex(3)}", nivel=EJECUTAR,
                                    pregunta=f"¿Doy de alta el equipo «{alias}»?",
                                    detalle="Podrás ver lo que ese equipo elija exponer y pedirle acciones (cada una con tu sí)."),
                            ask)
        if not paso:
            return None, paso.motivo or "No di de alta nada."
        token = secrets.token_urlsafe(32)
        with self._candado:
            datos = self.equipos()
            if alias in datos:
                return None, f"«{alias}» ya está dado de alta."
            datos[alias] = _hash(token)
            self._guardar(datos)
        self._anotar("alta", alias)
        return token, ""

    def baja(self, alias) -> bool:
        with self._candado:
            datos = self.equipos()
            if datos.pop(alias, None) is None:
                return False
            self._guardar(datos)
            self.pendientes.pop(alias, None)
            self.entregadas.pop(alias, None)
            for clave in [c for c in self.resultados if c[0] == alias]:
                del self.resultados[clave]
        self._anotar("baja", alias)
        return True

    # ------------------------------------------------------------ órdenes
    def pedir(self, alias, herramienta, args, ask=None) -> tuple:
        """(id, "") si la orden queda en cola; (None, motivo) si no."""
        if alias not in self.equipos():
            return None, "Ese equipo no está dado de alta."
        visible = redact(json.dumps(args, ensure_ascii=False))[0]
        if herramienta in VER:
            paso = self._puerta(Request("asia", "leer", f"equipo {alias}: {herramienta}", nivel=LEER))
        elif herramienta in CONTROLAR:
            if len(visible) > 3000:
                return None, "La orden no cabe en la pregunta: hazla en partes."
            paso = self._puerta(Request("x2-equipos", "ejecutar", f"{alias}:{herramienta}#{secrets.token_hex(4)}",
                                        nivel=EJECUTAR, detalle=visible,
                                        pregunta=f"¿Le pido a «{alias}» que haga «{herramienta}»?"), ask)
        else:
            return None, "Orden desconocida."
        if not paso:
            return None, paso.motivo or "No se pidió nada."
        with self._candado:
            if alias not in self.equipos():                     # pudo darse de baja mientras contestabas
                return None, "Ese equipo no está dado de alta."
            cola = self._vigentes(alias)
            if len(cola) >= MAX_PENDIENTES:
                return None, "Ese equipo ya tiene demasiadas órdenes pendientes."
            self._n += 1
            cola.append({"id": self._n, "herramienta": herramienta, "args": args, "hasta": self.reloj() + CADUCA_S})
            self._anotar("orden", alias, herramienta)
            return self._n, ""

    def tomar(self, alias, ident):
        with self._candado:
            return self.resultados.pop((alias, ident), None)

    def tomar_todos(self) -> dict:
        with self._candado:
            todos, self.resultados = self.resultados, {}
            return todos

    def _vigentes(self, alias) -> list:
        cola = self.pendientes.setdefault(alias, [])
        cola[:] = [o for o in cola if o["hasta"] > self.reloj()]
        return cola

    # ------------------------------------------------------------ lo que llega de un agente
    def _quien(self, cabeceras) -> str:
        tipo, _, token = str(cabeceras.get("authorization", "")).partition(" ")
        if tipo.lower() == "bearer":
            dado = _hash(token.strip())
            for alias, guardado in self.equipos().items():
                if hmac.compare_digest(dado, guardado):
                    return alias
        return ""

    def atender(self, p: Peticion) -> Respuesta:
        with self._candado:
            return self._atender(p)

    def _atender(self, p: Peticion) -> Respuesta:
        try:
            motor = self.vigente() if self.vigente else self.engine
        except (OSError, ValueError, KeyError, TypeError):
            return Respuesta(503, {"error": "no disponible"})
        if not comun.flag_2x.activo(self.settings) or comun.modo(self.settings) == "local" or motor.mode == "local":
            self.pendientes.clear()                 # al volver, lo aprobado antes ya no vale
            return Respuesta(503, {"error": "no disponible"})
        cab = {str(k).lower(): str(v) for k, v in p.cabeceras.items()}
        if "origin" in cab:
            return Respuesta(403, {"error": "no se atiende a navegadores"})
        alias = self._quien(cab)
        if not alias:
            # El bloqueo es para quien no tiene token: el agente legítimo sigue entrando.
            self.fallos = [t for t in self.fallos if self.reloj() - t < VENTANA_FALLOS_S]
            if len(self.fallos) >= MAX_FALLOS:
                return Respuesta(429, {"error": "demasiados intentos; espera unos minutos"})
            self.fallos.append(self.reloj())
            if self.reloj() - self._ultimo_rechazo > 60:            # uno por minuto: la red no infla la bitácora
                self._ultimo_rechazo = self.reloj()
                self._anotar("rechazo", "")
            return Respuesta(401, {"error": "sin autorización"})
        if motor.veto(Request("servidor", "leer", f"agente {alias}", nivel=LEER, origen="servidor")) is not None:
            return Respuesta(403, {"error": "lo veta el motor de permisos"})
        if len(p.cuerpo) > MAX_CUERPO:
            return Respuesta(413, {"error": "demasiado grande"})
        if (p.metodo, p.ruta) == ("POST", "/agente/sondear"):
            ordenes = [{k: v for k, v in o.items() if k != "hasta"} for o in self._vigentes(alias)]
            self.pendientes.pop(alias, None)
            suyas = self.entregadas.setdefault(alias, {})
            for orden in ordenes:
                suyas[orden["id"]] = self.reloj() + ENTREGADA_S
                self._anotar("entregada", alias, str(orden["herramienta"]))
            return Respuesta(200, {"ordenes": ordenes})
        if (p.metodo, p.ruta) == ("POST", "/agente/resultado"):
            try:
                datos = json.loads(p.cuerpo.decode("utf-8"))
                ident, texto = datos["id"], datos["texto"]
            except (ValueError, KeyError, TypeError, RecursionError, UnicodeError):
                return Respuesta(400, {"error": "formato no válido"})
            suyas = self.entregadas.get(alias, {})
            if not isinstance(ident, int) or not isinstance(texto, str) or suyas.pop(ident, 0) <= self.reloj():
                return Respuesta(400, {"error": "formato no válido"})
            limpio = "".join(c for c in redact(texto)[0][:MAX_RESULTADO] if c == "\n" or c.isprintable())
            self.resultados[(alias, ident)] = como_dato(limpio, HERRAMIENTA, fuente=f"equipo:{alias}")
            self._anotar("resultado", alias, str(ident))
            while len(self.resultados) > MAX_GUARDADOS:
                del self.resultados[next(iter(self.resultados))]
            return Respuesta(200, {"ok": True})
        return Respuesta(404, {"error": "no existe"})


class Agente:
    """El lado del equipo. `servidor` es un mcp_pc.ServidorPC armado con los ajustes y la pregunta DE ESE equipo;
    `enviar(Peticion) -> Respuesta` es el transporte (hoy, en memoria)."""

    def __init__(self, token: str, servidor, enviar):
        self.token, self.servidor, self.enviar = token, servidor, enviar

    def _post(self, ruta, datos) -> Respuesta:
        return self.enviar(Peticion("POST", ruta, {"Authorization": f"Bearer {self.token}"},
                                    json.dumps(datos).encode("utf-8")))

    def ciclo(self) -> int:
        """Recoge y hace las órdenes pendientes; cuántas hizo."""
        r = self._post("/agente/sondear", {})
        ordenes = r.datos.get("ordenes", []) if r.codigo == 200 else []
        for orden in ordenes:
            texto, _ = self.servidor.llamar(orden.get("herramienta"), orden.get("args"))
            self._post("/agente/resultado", {"id": orden.get("id"), "texto": str(texto)[:MAX_RESULTADO]})
        return len(ordenes)


_CREAR = threading.Lock()


def central_de(brain, engine) -> Central:
    """La única Central de la sesión: la comparten /equipos (terminal) y el servicio (rutas /agente/…)."""
    with _CREAR:
        central = getattr(brain, "central_equipos", None)
        if central is None:
            central = brain.central_equipos = Central(brain.settings, engine)
        central.vigente = lambda: comun.motor_vigente(brain, central.engine)
    return central


def _central(brain, engine) -> Central:
    central = central_de(brain, engine)
    central.settings, central.engine = brain.settings, engine
    return central


def _entregar(brain, central, alias, herramienta, args, ask) -> str:
    ident, motivo = central.pedir(alias, herramienta, args, ask)
    if ident is None:
        return motivo
    agente = getattr(brain, "agentes_simulados", {}).get(alias)
    if agente is not None:
        agente.ciclo()
    resultado = central.tomar(alias, ident)
    return SIN_AGENTE if resultado is None else resultado


ESCRIBIR_EQUIPO = re.compile(r'\s*escribir\s+(\S+)\s+("[^"]*"|\S+)\s+("[^"]*"|\S+)\s+(\S.*)', re.I | re.S)


def comando_equipos(brain, resto, engine, ask) -> str:
    escrito = ESCRIBIR_EQUIPO.match(resto)          # sin shlex: el texto va tal cual
    if escrito:
        resto = f"escribir {escrito[1]} {escrito[2]} {escrito[3]}"
    try:
        partes = [p[1:-1] if len(p) > 1 and p[0] == p[-1] == '"' else p for p in shlex.split(resto, posix=False)]
    except ValueError:
        return USO
    accion = partes[0].lower() if partes else "listar"
    central = _central(brain, engine)
    if comun.modo(brain.settings) == "local" or engine.mode == "local":
        central.pendientes.clear()
    if accion == "resultados" and len(partes) == 1:
        listos = [f"{a} #{n}:\n{t}" for (a, n), t in central.tomar_todos().items()]
        return "\n\n".join(listos) or "No hay resultados pendientes de ver."
    if accion == "listar" and len(partes) <= 1:
        nombres = sorted(central.equipos())
        return "Equipos (agentes SIMULADOS): " + (", ".join(nombres) or "ninguno. /equipos alta <alias>")
    if len(partes) < 2:
        return USO
    alias = partes[1].lower()
    if accion == "alta" and len(partes) == 2:
        token, motivo = central.alta(alias, ask)
        return motivo if token is None else (f"Alta de «{alias}». Su token (solo se muestra ahora, ponlo en ese equipo y en "
                                             f"ningún otro sitio): {token}")
    if accion == "baja" and len(partes) == 2:
        return f"«{alias}» dado de baja: su token ya no vale." if central.baja(alias) else "No estaba dado de alta."
    if accion == "despertar" and len(partes) == 2:
        return aparatos.comando_despertar(brain, alias, engine, ask)
    if accion == "ver" and len(partes) >= 3 and partes[2].lower() in VER:
        args = dict(zip(("carpeta", "ruta"), partes[3:5]))
        return _entregar(brain, central, alias, partes[2].lower(), args, ask)
    if accion == "escribir" and escrito:
        texto = escrito[4]
        return _entregar(brain, central, alias, "escribir", {"carpeta": partes[2], "ruta": partes[3], "contenido": texto}, ask)
    if accion == "correr" and len(partes) >= 4:
        return _entregar(brain, central, alias, "ejecutar", {"carpeta": partes[2], "orden": partes[3:]}, ask)
    return USO

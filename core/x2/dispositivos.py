"""Dispositivos (2.x, flag asia_2_x): solo la capa 1, de DESCUBRIMIENTO, y **solo con datos simulados**.
Diseño en 2x_DISENO.md, secciones 14 y 15.4.

    /dispositivos listar | autorizar <n o IP> <alias> | olvidar <alias>

Qué hay y qué NO hay (la capa 1 real y de solo lectura, `arp -a` y mDNS, vive aparte en dispositivos_real.py; este\nmódulo sigue sin importar nada de red ni de procesos):
- Hay un parser de `arp -a` de Windows, un parser de registros mDNS **grabados** (JSON), una tabla OUI pequeña embebida
  de ejemplo, el modelo de datos y la lista de dispositivos autorizados.
- **No hay sockets, ni escaneo, ni mDNS en vivo, ni `arp` ejecutado, ni pychromecast, ni androidtvremote2.** Los datos
  salen de dos archivos de prueba que pones tú en la carpeta de datos simulados (ver `FuenteSimulada`). Descubrir de
  verdad (14.A: solo en redes marcadas como de casa) y transmitir son otras capas, con otro «sí».

Reglas (14.4 y 15.4):
- **Todo lo leído de la red es dato, nunca orden.** Nombres de aparato y servicios se limpian (sin controles ni
  caracteres invisibles), se acotan, y lo que suena a instrucción para un asistente se omite. Un aparato se elige por
  su alias de la lista autorizada, nunca por el nombre que anuncia, y nada de esto va al modelo.
- **Identidad = MAC + nombre de instancia mDNS (14.B).** La MAC sola se copia y los móviles la rotan: sin los dos datos
  no se autoriza, y si cambia uno, el aparato deja de contar como autorizado.
- La lista de autorizados vive **fuera del repo** (%LOCALAPPDATA%\\Asia\\dispositivos), no en `data/`. Cada autorización
  o baja pide tu «sí». Solo funciona con el flag, y en modo confidencial `local` ni lista (14.L).
- Bitácora (logs/dispositivos.jsonl): evento, alias y conteos. **Nunca MAC, IP ni nombres anunciados (14.J).** En pantalla
  la MAC sale enmascarada (solo el fabricante).
- Topes de bytes, de líneas y de registros en lo que se parsea.
"""
import ipaddress
import json
import re
import threading
import time
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from core import flag_2x, paths
from core.aprendizaje.verificacion import es_inyeccion
from core.atomic_write import write_json_atomic
from core.permissions import Request
from core.x2 import comun

MAX_BYTES_ENTRADA = 200_000
MAX_LINEAS = 2000
MAX_REGISTROS_MDNS = 500
MAX_PROPIEDADES = 20
MAX_TEXTO = 80
MAX_AUTORIZADOS = 50
ALIAS_VALIDO = re.compile(r"[a-z0-9][a-z0-9_-]{0,29}")
SERVICIOS = ("_googlecast._tcp", "_androidtvremote2._tcp", "_airplay._tcp")
OMITIDO = "(omitido: parece una orden para un asistente)"

# Tabla OUI DE EJEMPLO: unos pocos prefijos conocidos, sin verificar contra el IEEE. Puede estar incompleta o
# equivocada y no sustituye a la lista oficial (que sería otra descarga con tu «sí»).
OUI_EJEMPLO = {
    "B8:27:EB": "Raspberry Pi (ejemplo)",
    "DC:A6:32": "Raspberry Pi (ejemplo)",
    "00:0C:29": "VMware (ejemplo)",
    "08:00:27": "VirtualBox (ejemplo)",
    "52:54:00": "QEMU/KVM (ejemplo)",
    "F4:F5:D8": "Google (ejemplo)",
    "3C:5A:B4": "Google (ejemplo)",
    "00:1A:11": "Google (ejemplo)",
}

FLAG_APAGADO = comun.FLAG_APAGADO
USO = "Uso: /dispositivos listar · /dispositivos autorizar <n o IP> <alias> · /dispositivos olvidar <alias>"
SIN_DATOS = ("No hay datos simulados: pon un arp.txt (salida de «arp -a») y un mdns.json (registros grabados) en "
             "{carpeta}. Todavía no descubro nada de verdad: sin sockets ni escaneo.")


# ---------------------------------------------------------------- lo leído de la red es dato

def dato(texto, tope=MAX_TEXTO) -> str:
    """Una línea de texto ajeno: sin controles ni caracteres de formato invisibles, corta, y omitida si suena a orden."""
    limpio = "".join(c for c in str(texto or "") if c.isprintable() and unicodedata.category(c) != "Cf")
    limpio = " ".join(limpio.split())[:tope]
    return OMITIDO if limpio and es_inyeccion(limpio) else limpio


def normaliza_mac(texto) -> str | None:
    partes = re.split(r"[-:]", str(texto or "").strip())

    if len(partes) != 6 or not all(re.fullmatch(r"[0-9A-Fa-f]{2}", p) for p in partes):
        return None

    return ":".join(p.upper() for p in partes)


def fabricante(mac: str) -> str:
    return OUI_EJEMPLO.get(mac[:8], "desconocido")


def mac_privada(mac: str) -> bool:
    """Bit «administrada localmente» del primer byte: las MAC aleatorias de móviles y TV lo llevan (14.B)."""
    return bool(int(mac[:2], 16) & 0x02)


def enmascara(mac: str) -> str:
    """Solo el fabricante: en pantalla y en reportes la MAC no sale entera (14.J)."""
    return mac[:8] + ":••:••:••"


REDES_DE_CASA = tuple(ipaddress.ip_network(r) for r in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))


def ip_de_casa(texto) -> str | None:
    """La IP si es privada y unicast (una red local); None si no (pública, multicast, difusión, loopback)."""
    try:
        ip = ipaddress.ip_address(str(texto or "").strip())
    except ValueError:
        return None

    # Lista blanca de las redes privadas de casa (no 169.254, 100.64, documentación ni reservadas), sin la dirección de red
    # ni la de difusión.
    if ip.version != 4 or not any(ip in red for red in REDES_DE_CASA) or str(ip).endswith((".255", ".0")):
        return None

    return str(ip)


# ---------------------------------------------------------------- parsers

ARP = re.compile(r"^\s*(\d{1,3}(?:\.\d{1,3}){3})\s+([0-9A-Fa-f]{2}(?:-[0-9A-Fa-f]{2}){5})\s+(\S+)\s*$")
TIPOS_ARP = {"dinámico": "dinamico", "dinamico": "dinamico", "dynamic": "dinamico", "estático": "estatico",
             "estatico": "estatico", "static": "estatico"}


def parsear_arp(texto) -> list:
    """[(ip, mac)] de la salida de `arp -a` de Windows (español o inglés). Sin multicast, difusión ni IP públicas."""
    vistos, hallados = set(), []

    for linea in str(texto or "")[:MAX_BYTES_ENTRADA].splitlines()[:MAX_LINEAS]:
        m = ARP.match(linea)

        if not m or m.group(3).lower() not in TIPOS_ARP:
            continue

        ip, mac = ip_de_casa(m.group(1)), normaliza_mac(m.group(2))

        if ip is None or mac is None or mac in ("FF:FF:FF:FF:FF:FF", "00:00:00:00:00:00") or ip in vistos:
            continue

        vistos.add(ip)
        hallados.append((ip, mac))

    return hallados


@dataclass(frozen=True)
class Servicio:
    tipo: str
    instancia: str
    puerto: int
    ip: str


def parsear_mdns(texto) -> tuple:
    """([Servicio], descartados) de registros mDNS grabados (una lista JSON de objetos). Solo los tipos de SERVICIOS,
    con dirección de la red local; el resto se cuenta como descartado y no se interpreta."""
    descartados = 0

    try:
        registros = json.loads(str(texto or "")[:MAX_BYTES_ENTRADA * 2])
    except (ValueError, RecursionError):
        return [], 1

    if not isinstance(registros, list):
        return [], 1

    servicios = []

    for registro in registros[:MAX_REGISTROS_MDNS]:
        servicio = _servicio(registro)

        if servicio is None:
            descartados += 1
        else:
            servicios.append(servicio)

    return servicios, descartados + max(len(registros) - MAX_REGISTROS_MDNS, 0)


def _servicio(registro) -> Servicio | None:
    if not isinstance(registro, dict):
        return None

    nombre = str(registro.get("name") or "")
    m = re.fullmatch(r"(?P<instancia>.{1,120}?)\.(?P<tipo>_[a-z0-9-]{1,30}\._(?:tcp|udp))\.local\.?", nombre, re.IGNORECASE)

    if not m or m.group("tipo").lower() not in SERVICIOS:
        return None

    direcciones = registro.get("addresses")
    ip = next((a for a in (ip_de_casa(x) for x in direcciones[:8]) if a), None) if isinstance(direcciones, list) else None
    puerto = registro.get("port")

    if ip is None or not isinstance(puerto, int) or isinstance(puerto, bool) or not 1 <= puerto <= 65535:
        return None

    return Servicio(m.group("tipo").lower(), dato(m.group("instancia")), puerto, ip)


# ---------------------------------------------------------------- el modelo

@dataclass
class Dispositivo:
    ip: str
    mac: str
    fabricante: str
    privada: bool
    servicios: list = field(default_factory=list)
    alias: str = ""
    estado: str = "desconocido"          # desconocido | autorizado | cambió

    @property
    def instancia(self) -> str:
        """El nombre de instancia mDNS que anuncia (texto ajeno, ya limpio): el segundo dato de identidad."""
        nombres = {s.instancia for s in self.servicios if s.instancia and s.instancia != OMITIDO}
        return next(iter(nombres)) if len(nombres) == 1 else ""      # varios nombres en una IP: ambiguo, no vale


def unir(arp: list, servicios: list) -> list:
    """Dispositivos por IP: lo que dice arp (ip, mac) más los servicios mDNS de esa IP. Un servicio sin ARP no cuenta
    (no se sabe de qué MAC es). Orden por IP."""
    por_ip = {}

    for servicio in servicios:
        por_ip.setdefault(servicio.ip, []).append(servicio)

    lista = [Dispositivo(ip, mac, fabricante(mac), mac_privada(mac), por_ip.get(ip, [])) for ip, mac in arp]
    return sorted(lista, key=lambda d: tuple(int(p) for p in d.ip.split(".")))


# ---------------------------------------------------------------- la lista de autorizados (fuera del repo)

CANDADO = threading.RLock()     # la terminal y la app no se pisan al releer y guardar la lista


class Autorizados:
    """El archivo de autorizados, atómico. Un archivo roto no se pisa: se aparta a .roto y se sigue vacío."""

    def __init__(self, ruta=None):
        self.ruta = Path(ruta or paths.DISPOSITIVOS_FILE)
        self.error = ""

    def cargar(self, apartar=True) -> list:
        """apartar=False (la app, al solo mirar): un archivo roto se avisa pero no se mueve."""
        with CANDADO:
            return self._cargar(apartar)

    def _texto(self) -> str:
        for intento in range(5):                 # en Windows, leer mientras otro lo reemplaza falla un instante
            try:
                return self.ruta.read_text(encoding="utf-8-sig")
            except FileNotFoundError:
                raise
            except OSError:
                if intento == 4:
                    raise
                time.sleep(0.02)

    def _cargar(self, apartar) -> list:
        self.error = ""

        if not self.ruta.exists():
            return []

        try:
            texto = self._texto()
        except OSError as error:                # no poder leerlo no es estar roto: nunca se aparta por esto
            self.error = f"no pude leer {self.ruta.name} ({type(error).__name__}): vuelve a intentarlo"
            return []

        try:
            lista = []

            for d in json.loads(texto)["dispositivos"]:
                mac = normaliza_mac(d.get("mac"))
                alias = str(d.get("alias") or "")

                if mac and ALIAS_VALIDO.fullmatch(alias):
                    lista.append({"alias": alias, "mac": mac, "instancia": dato(d.get("instancia")),
                                  "desde": str(d.get("desde") or "")[:19]})

            return lista[:MAX_AUTORIZADOS]
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as error:
            if not apartar:
                self.error = f"{self.ruta.name} está roto ({type(error).__name__}): míralo desde la terminal"
                return []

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

    def olvidar(self, alias: str, mac: str) -> bool:
        """Quita ese aparato si sigue siendo el mismo."""
        with CANDADO:
            lista = self.cargar()
            queda = [a for a in lista if not (a["alias"] == alias and a["mac"] == mac)]

            if self.error or len(queda) == len(lista):
                return False

            self.guardar(queda)
            return True

    def agregar(self, nuevo: dict) -> bool:
        """Añade releyendo: entre tu «sí» y ahora la app pudo quitar otro. False si ya está su alias o su MAC."""
        with CANDADO:
            lista = self.cargar()

            if self.error or len(lista) >= MAX_AUTORIZADOS or any(a["alias"] == nuevo["alias"] or a["mac"] == nuevo["mac"] for a in lista):
                return False

            self.guardar(lista + [nuevo])
            return True

    def guardar(self, lista: list):
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(self.ruta, {"version": 1, "dispositivos": lista[:MAX_AUTORIZADOS]})


def marcar(dispositivos: list, autorizados: list):
    """Pone alias y estado: autorizado solo si coinciden la MAC **y** el nombre de instancia."""
    por_mac = {a["mac"]: a for a in autorizados}
    repetidas = {m for m in (d.mac for d in dispositivos) if sum(1 for d in dispositivos if d.mac == m) > 1}

    for d in dispositivos:
        a = por_mac.get(d.mac)

        if a is None:
            continue

        d.alias = a["alias"]

        if not a["instancia"]:                   # anotado a mano solo para despertarlo (core/x2/aparatos.py)
            d.estado = "despertador"
            continue

        # La misma MAC en dos IP es sospechoso (copia): ninguna cuenta como autorizada.
        d.estado = "autorizado" if a["instancia"] and a["instancia"] == d.instancia and d.mac not in repetidas else "cambió"


# ---------------------------------------------------------------- bitácora sin datos de la red

def registrar(evento: str, alias="", n=0, ruta=None):
    """Evento, alias de la lista (nunca MAC, IP ni nombres anunciados) y un conteo."""
    ruta = Path(ruta or paths.DISPOSITIVOS_LOG_FILE)

    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)

        with open(ruta, "a", encoding="utf-8") as archivo:
            archivo.write(json.dumps({"hora": datetime.now().isoformat(timespec="seconds"), "evento": evento,
                                      "alias": alias if ALIAS_VALIDO.fullmatch(alias or "") else "", "n": int(n)},
                                     ensure_ascii=False) + "\n")
    except OSError:
        pass


# ---------------------------------------------------------------- la fuente simulada

class FuenteSimulada:
    """Lee arp.txt y mdns.json de una carpeta de datos simulados. No abre sockets ni ejecuta nada."""

    def __init__(self, carpeta=None):
        self.carpeta = Path(carpeta or paths.DISPOSITIVOS_DIR / "simulado")

    def leer(self):
        """(texto de arp, texto de mdns) o None si no hay ninguno de los dos."""
        def leer(nombre):
            ruta = self.carpeta / nombre

            try:
                with open(ruta, "rb") as archivo:
                    return archivo.read(MAX_BYTES_ENTRADA * 2 + 1)[:MAX_BYTES_ENTRADA * 2].decode("utf-8", "replace")
            except OSError:
                return ""

        arp, mdns = leer("arp.txt"), leer("mdns.json")
        return (arp, mdns) if arp or mdns else None

    def problemas(self) -> list:
        """Por qué lo que pusiste puede salir incompleto: archivo pasado del tope o mdns.json que no es una lista."""
        avisos = []
        tope = MAX_BYTES_ENTRADA * 2

        for nombre in ("arp.txt", "mdns.json"):
            try:
                if (self.carpeta / nombre).stat().st_size > tope:
                    avisos.append(f"{nombre} pasa de {tope // 1000} KB: solo leí el principio")
            except OSError:
                pass

        datos = self.leer()

        if datos and datos[1].strip():
            try:
                valido = isinstance(json.loads(datos[1]), list)
            except (ValueError, RecursionError):
                valido = False

            if not valido:
                avisos.append("mdns.json no es una lista JSON válida: lo ignoré entero")

        return avisos


def descubrir(fuente) -> tuple:
    """([Dispositivo], descartados mDNS) desde la fuente, o ([], 0) sin datos."""
    datos = fuente.leer()

    if datos is None:
        return [], 0

    servicios, descartados = parsear_mdns(datos[1]) if datos[1].strip() else ([], 0)
    return unir(parsear_arp(datos[0]), servicios), descartados


# ---------------------------------------------------------------- el comando

def _fila(n: int, d: Dispositivo) -> str:
    servicios = ", ".join(sorted({s.tipo for s in d.servicios})) or "sin servicios"
    omitido = any(s.instancia == OMITIDO for s in d.servicios)
    nombre = f" «{d.instancia}»" if d.instancia else (f" {OMITIDO}" if omitido else "")
    estado = {"autorizado": f"autorizado como {d.alias}", "cambió": f"¡CAMBIÓ! era {d.alias}: no cuenta como autorizado",
              "despertador": f"anotado como {d.alias}, solo para despertarlo"}.get(d.estado, "desconocido")
    privada = " · MAC aleatoria" if d.privada else ""
    return f"{n}. {d.ip} · {d.fabricante} · {enmascara(d.mac)}{privada} · {servicios}{nombre} · {estado}"


def comando_dispositivos(brain, resto, engine, ask, fuente=None, autorizados=None, bitacora=None) -> str:
    """/dispositivos … (solo con asia_2_x; cableado.comando ya miró el flag)."""
    settings = getattr(brain, "settings", None)

    if not flag_2x.activo(settings):
        return FLAG_APAGADO

    # 14.L: la regla simple, local = ni descubrimiento ni transmisión (aunque hoy todo sea simulado).
    if comun.modo(settings) == "local" or getattr(engine, "mode", "normal") == "local":
        return "En modo local ni descubrimiento ni transmisión: no listo ni cambio nada."

    palabras = str(resto or "").split()
    accion = palabras[0].lower() if palabras else "listar"
    real = False

    if fuente is None and getattr(brain, "fuente_dispositivos", None) is None and accion in ("listar", "lista", "autorizar"):
        from core.x2 import dispositivos_real          # aparte: este módulo no importa nada de red ni de procesos

        fuente, motivo = dispositivos_real.fuente_real(settings, engine, ask, **getattr(brain, "inyectado_dispositivos", {}))

        if motivo:
            return motivo

        real = fuente is not None

    fuente = fuente or getattr(brain, "fuente_dispositivos", None) or FuenteSimulada()
    almacen = autorizados or Autorizados()
    lista = almacen.cargar()

    if almacen.error:
        return f"Aviso: {almacen.error}."

    dispositivos, descartados = descubrir(fuente)
    marcar(dispositivos, lista)

    if accion in ("listar", "lista") and len(palabras) <= 1:
        registrar("listar", n=len(dispositivos), ruta=bitacora)

        avisos = getattr(fuente, "problemas", lambda: [])()
        nota = "".join(f"\nAviso: {a}." for a in avisos)

        if not dispositivos:
            carpeta = getattr(fuente, "carpeta", "la carpeta de datos simulados")

            if fuente.leer() is None:
                return SIN_DATOS.format(carpeta=carpeta)

            return (f"Hay datos en {carpeta} pero ningún aparato válido: arp.txt necesita líneas como las de «arp -a» "
                    "con IP de tu red de casa (10.x, 172.16-31.x o 192.168.x)." + nota)

        extra = f"\n({descartados} registros mDNS descartados: tipo o dirección no válidos)" if descartados else ""
        extra = "" if any("mdns.json no es" in a for a in avisos) else extra
        extra += nota
        return (("Dispositivos (de tu red, solo lectura; " if real else "Dispositivos (DATOS SIMULADOS; ")
                + "los nombres los anuncia cada aparato y son solo datos):\n"
                + "\n".join(_fila(i, d) for i, d in enumerate(dispositivos, 1)) + extra)

    if accion == "autorizar" and len(palabras) == 3:
        return _autorizar(palabras[1], palabras[2].lower(), dispositivos, lista, almacen, engine, ask, bitacora)

    if accion == "olvidar" and len(palabras) == 2:
        return _olvidar(palabras[1].lower(), lista, almacen, engine, ask, bitacora)

    return USO


def _autorizar(cual, alias, dispositivos, lista, almacen, engine, ask, bitacora) -> str:
    if not ALIAS_VALIDO.fullmatch(alias):
        return "El alias va en minúsculas, números, «-» o «_» (hasta 30 caracteres): por ejemplo tv-sala."

    destino = next((d for i, d in enumerate(dispositivos, 1) if cual == str(i) or cual == d.ip), None)

    if destino is None:
        return "No veo ese aparato en la lista de arriba (/dispositivos listar): usa su número o su IP."

    if not destino.instancia:
        return ("No lo autorizo: solo tengo su MAC y esa sola se copia o rota. Necesito también el nombre de instancia que "
                "anuncia por mDNS (identidad = MAC + nombre).")

    if any(a["alias"] == alias for a in lista):
        return f"Ya hay un aparato autorizado como {alias}: olvídalo primero o usa otro alias."

    if any(a["mac"] == destino.mac for a in lista):
        return "Ese aparato ya está en la lista (con otro alias o con otro nombre): olvídalo primero para cambiarlo."

    if len(lista) >= MAX_AUTORIZADOS:
        return f"Ya hay {MAX_AUTORIZADOS} aparatos autorizados: olvida alguno."

    detalle = (f"alias {alias} · {destino.ip} · {destino.fabricante} · {enmascara(destino.mac)} · «{destino.instancia}»"
               + (" · MAC aleatoria: si cambia, dejará de contar" if destino.privada else ""))
    permiso = engine.authorize(Request("dispositivos", "escribir", alias, nivel="escribir", origen="dispositivos",
                                       detalle=detalle), ask)

    if not permiso.permitido:
        registrar("autorizar_no", alias, ruta=bitacora)
        return permiso.mensaje or "No lo autorizo sin tu sí."

    if not almacen.agregar({"alias": alias, "mac": destino.mac, "instancia": destino.instancia,
                            "desde": datetime.now().isoformat(timespec="seconds")}):
        return "La lista cambió mientras preguntaba: no autoricé nada."

    registrar("autorizar", alias, ruta=bitacora)
    return f"Autorizado como {alias}. La lista vive fuera del repo; solo cuenta mientras coincidan la MAC y el nombre."


def _olvidar(alias, lista, almacen, engine, ask, bitacora) -> str:
    if not any(a["alias"] == alias for a in lista):
        return f"No hay ningún aparato autorizado como {alias}."

    permiso = engine.authorize(Request("dispositivos", "escribir", alias, nivel="escribir", origen="dispositivos",
                                       detalle=f"olvidar {alias}"), ask)

    if not permiso.permitido:
        return permiso.mensaje or "No lo olvido sin tu sí."

    if not almacen.olvidar(alias, next(a["mac"] for a in lista if a["alias"] == alias)):
        return f"{alias} ya no estaba en la lista."

    registrar("olvidar", alias, ruta=bitacora)
    return f"Olvidé {alias}."

"""Dispositivos, capa 1 real y de solo lectura (2.x, flag asia_2_x): `arp -a` y, si lo pides y zeroconf está
instalado, mDNS. Aparte de core/x2/dispositivos.py para que aquel módulo siga sin importar nada de red ni de procesos.

- `arp -a` solo lee la caché ARP del sistema: no manda nada a ningún aparato. mDNS (zeroconf) pregunta por multicast
  a la red, no a un aparato concreto; está apagado salvo que pongas dispositivos_2x.mdns y tenga que estar instalado.
- Solo cuentan aparatos de las redes que marcaste como de casa (dispositivos_2x.redes_casa, privadas y no enormes).
- Cada vez pide tu «sí» (nivel ejecutar) y nunca en modo local.
"""
import ipaddress
import json
import os

from core.permissions import Request
from core.x2.dispositivos import ARP, MAX_BYTES_ENTRADA, MAX_LINEAS, MAX_REGISTROS_MDNS, SERVICIOS

CLAVE = "dispositivos_2x"
TOPE_SEGUNDOS_ARP = 10
ESPERA_MDNS_S = 3.0
TOPE_MDNS_S = 8.0               # tiempo total de la búsqueda de mDNS, aunque un aparato anuncie cientos de servicios
SIN_REDES = ('El descubrimiento real necesita tus redes de casa: pon en settings.json "dispositivos_2x": '
             '{"real": true, "redes_casa": ["192.168.1.0/24"]}. Sin eso uso solo los datos simulados.')


def redes_de_casa(settings) -> list:
    """Las redes (CIDR privadas) que marcaste como de casa; [] si no hay o alguna no vale (nada a medias)."""
    config = settings.get(CLAVE) if hasattr(settings, "get") else None
    pedidas = config.get("redes_casa") if isinstance(config, dict) else None

    if not isinstance(pedidas, list) or not 0 < len(pedidas) <= 8:
        return []

    redes = []

    for texto in pedidas:
        try:
            red = ipaddress.ip_network(str(texto).strip(), strict=False)
        except ValueError:
            return []

        if red.version != 4 or not red.is_private or red.prefixlen < 16:
            return []                                   # nada de redes públicas ni enormes

        redes.append(red)

    return redes


def descubrimiento_real_pedido(settings) -> bool:
    config = settings.get(CLAVE) if hasattr(settings, "get") else None
    return bool(isinstance(config, dict) and config.get("real") is True)


def _arp_del_sistema() -> str:
    """La salida de `arp -a`: lee la caché ARP de Windows. No manda nada a ningún aparato."""
    import subprocess

    try:
        # Con la ruta del sistema: «arp» a secas buscaría primero en la carpeta de trabajo.
        arp = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "ARP.EXE")
        hecho = subprocess.run([arp, "-a"], capture_output=True, timeout=TOPE_SEGUNDOS_ARP, check=False)
    except (OSError, subprocess.SubprocessError):
        return ""

    return hecho.stdout[:MAX_BYTES_ENTRADA * 2].decode("cp850", "replace")


def _mdns_con_zeroconf(espera=ESPERA_MDNS_S, modulo=None) -> tuple:
    """(texto JSON de registros, aviso). Sin zeroconf instalado, ('', aviso): se queda solo el ARP.
    Ojo: zeroconf pregunta por multicast (224.0.0.251); no escribe a ningún aparato en concreto."""
    try:
        if modulo is None:
            import zeroconf as modulo
    except ImportError:
        return "", "zeroconf no está instalado: solo ARP (sin nombres de instancia, así que no se puede autorizar nada)"

    import time

    registros, vistos = [], []
    limite = time.monotonic() + TOPE_MDNS_S

    class Oyente:
        def add_service(self, zc, tipo, nombre):
            if len(vistos) < MAX_REGISTROS_MDNS:
                vistos.append((tipo, nombre))

        def update_service(self, zc, tipo, nombre):
            pass

        def remove_service(self, zc, tipo, nombre):
            pass

    zc = modulo.Zeroconf()

    try:
        navegadores = [modulo.ServiceBrowser(zc, tipo + ".local.", Oyente()) for tipo in sorted(SERVICIOS)]
        time.sleep(espera)

        for tipo, nombre in vistos[:MAX_REGISTROS_MDNS]:
            if time.monotonic() > limite:
                break

            info = zc.get_service_info(tipo, nombre, 1500)

            if info is None:
                continue

            direcciones = [a for a in (info.parsed_addresses() if hasattr(info, "parsed_addresses") else [])]
            registros.append({"name": nombre, "addresses": direcciones, "port": info.port})

        del navegadores
    finally:
        zc.close()

    return json.dumps(registros), ""


class FuenteReal:
    """Capa 1 de verdad y de solo lectura: `arp -a` (caché del sistema) y, si zeroconf está instalado y lo pides
    (dispositivos_2x.mdns), mDNS. Solo cuentan aparatos de las redes que marcaste como de casa."""

    carpeta = "tu red local"

    def __init__(self, redes, arp=None, mdns=None, con_mdns=False):
        self.redes = list(redes)
        self._arp = arp or _arp_del_sistema
        self._mdns = mdns or _mdns_con_zeroconf
        self.con_mdns = con_mdns
        self.avisos = []

    def _en_casa(self, ip) -> bool:
        try:
            direccion = ipaddress.ip_address(ip)
        except ValueError:
            return False

        return any(direccion in red for red in self.redes)

    def leer(self):
        self.avisos = []
        propias = []

        for linea in str(self._arp()).splitlines()[:MAX_LINEAS]:
            m = ARP.match(linea)

            if m is None or self._en_casa(m.group(1)):
                propias.append(linea)

        arp = "\n".join(propias)
        mdns = ""

        if self.con_mdns:
            mdns, aviso = self._mdns()

            if aviso:
                self.avisos.append(aviso)
        else:
            self.avisos.append("mDNS apagado (dispositivos_2x.mdns): solo ARP")

        return (arp, mdns) if arp.strip() or mdns else None

    def problemas(self) -> list:
        return list(self.avisos)


def fuente_real(settings, engine, ask, **inyectado):
    """(fuente, mensaje): la FuenteReal si lo pediste, marcaste tus redes y dices que sí; si no, (None, por qué)."""
    if not descubrimiento_real_pedido(settings):
        return None, ""

    redes = redes_de_casa(settings)

    if not redes:
        return None, SIN_REDES

    detalle = ("Leer la caché ARP de tu PC (`arp -a`)" + (" y escuchar mDNS" if settings.get(CLAVE).get("mdns") else "")
               + f" en {', '.join(str(r) for r in redes)}. No mando nada a ningún aparato.")
    permiso = engine.authorize(Request("dispositivos", "ejecutar", "arp -a", nivel="ejecutar", origen="dispositivos",
                                       detalle=detalle), ask)

    if not permiso.permitido:
        return None, permiso.mensaje or "No miro tu red sin tu sí."

    return FuenteReal(redes, con_mdns=bool(settings.get(CLAVE).get("mdns")), **inyectado), ""

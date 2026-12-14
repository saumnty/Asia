"""Dispositivos, capas 2 a 4, **en simulado** (2.x, flag asia_2_x). Diseño en 2x_DISENO.md, secciones 14 y 15.4.

    /transmitir <alias> <url https>   /tv <alias> <acción>   /despertar <alias>   /despertar anotar <alias> <MAC>

- Aquí **no hay sockets ni librerías**: se arman los mensajes (paquete Wake-on-LAN, LOAD de Cast, tecla de la TV) y se
  entregan a un `transporte` que pone quien llama. Asia no pone ninguno: sin él no sale nada y se dice.
- Solo aparatos de **tu lista**. Cast y TV exigen además que el aparato siga siendo el mismo (MAC + nombre mDNS);
  despertar usa la MAC anotada, porque una PC apagada no se anuncia.
- **Tu «sí» en cada acción** (el motor nunca guarda permisos de «dispositivos»); sin nadie presente no se hace.
- En modo confidencial «local», nada. Nunca se transmiten archivos de tu PC (decisión 14.C abierta): solo direcciones
  https públicas que escribes tú, de imagen, video o audio.
- La TV acepta una lista cerrada de acciones: ninguna de aceptar, confirmar, comprar ni abrir apps (14.G).
- Bitácora (logs/dispositivos.jsonl): acción y alias. Nunca MAC, IP ni la dirección enviada.
"""
import ipaddress
from datetime import datetime
from urllib.parse import urlsplit

from core import flag_2x
from core.permissions import Request
from core.x2 import comun
from core.x2 import dispositivos as dv

PUERTO_WOL = 9
DIFUSION = "255.255.255.255"
TIPOS = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".mp4": "video/mp4",
         ".webm": "video/webm", ".mp3": "audio/mpeg"}
TECLAS = {"subir": "VOLUME_UP", "bajar": "VOLUME_DOWN", "silencio": "VOLUME_MUTE", "pausa": "MEDIA_PAUSE",
          "reproducir": "MEDIA_PLAY", "inicio": "HOME"}
MAX_URL = 500
SIN_TRANSPORTE = "Está en simulado: armé el mensaje pero no hay transporte conectado, así que no se envió nada."
MODO_LOCAL = "En modo local no hablo con ningún aparato."
USO_TRANSMITIR = "Uso: /transmitir <alias> <https://…> (.jpg .png .mp4 .webm .mp3)"
USO_TV = "Uso: /tv <alias> " + "|".join(TECLAS)
USO_DESPERTAR = "Uso: /despertar <alias> · /despertar anotar <alias> <MAC>"


def paquete_magico(mac) -> bytes:
    """El paquete Wake-on-LAN: 6 bytes FF y la MAC 16 veces. ValueError si la MAC no vale para una sola tarjeta."""
    normal = dv.normaliza_mac(mac)

    if normal is None or int(normal[:2], 16) & 0x01 or normal == "00:00:00:00:00:00":
        raise ValueError("MAC no válida")

    return b"\xff" * 6 + bytes.fromhex(normal.replace(":", "")) * 16


def url_para_la_tv(url) -> str | None:
    """El tipo de contenido si la dirección vale (https pública, sin usuario, extensión conocida); None si no."""
    if not isinstance(url, str) or len(url) > MAX_URL or "\\" in url or any(not " " < c < "\x7f" for c in url):
        return None

    try:
        partes = urlsplit(url)
        nombre, _ = (partes.hostname or "").lower().rstrip("."), partes.port
    except ValueError:
        return None

    if partes.scheme != "https" or partes.username or partes.password or "." not in nombre:
        return None

    try:
        ipaddress.ip_address(nombre)
        return None                                 # ninguna IP: ni privada ni pública (14.E)
    except ValueError:
        pass

    if nombre.endswith((".local", ".localhost", ".lan", ".home", ".internal")) or nombre.split(".")[-1].isdigit():
        return None

    ruta = partes.path.lower()
    return next((tipo for ext, tipo in TIPOS.items() if ruta.endswith(ext)), None)


def mensaje_cast(url, tipo, numero=1) -> dict:
    return {"type": "LOAD", "requestId": numero, "autoplay": True,
            "media": {"contentId": url, "contentType": tipo, "streamType": "BUFFERED"}}


def mensaje_tv(accion) -> dict:
    return {"type": "KEY", "key": TECLAS[accion], "direction": "SHORT"}


# ---------------------------------------------------------------- la puerta común

def _preparar(brain, engine):
    """(texto de error o "", almacén, lista)."""
    settings = getattr(brain, "settings", None)

    if not flag_2x.activo(settings):
        return dv.FLAG_APAGADO, None, []

    if comun.modo(settings) == "local" or getattr(engine, "mode", "normal") == "local":
        return MODO_LOCAL, None, []

    almacen = getattr(brain, "autorizados_dispositivos", None) or dv.Autorizados()
    lista = almacen.cargar()
    return (f"Aviso: {almacen.error}." if almacen.error else ""), almacen, lista


def _el_mismo(brain, alias, lista):
    """El aparato autorizado con ese alias, visto ahora con la misma MAC y nombre; o (None, por qué no)."""
    if not any(a["alias"] == alias for a in lista):
        return None, f"«{dv.dato(alias, 30)}» no está en tu lista: /dispositivos autorizar."

    fuente = getattr(brain, "fuente_dispositivos", None) or dv.FuenteSimulada()
    vistos, _ = dv.descubrir(fuente)
    dv.marcar(vistos, lista)
    hallado = next((d for d in vistos if d.alias == alias and d.estado == "autorizado"), None)

    if hallado is None:
        return None, f"No veo a {alias} como lo autorizaste (apagado, fuera de la red o cambió su identidad)."

    return hallado, ""


def _pedir(engine, ask, accion, alias, detalle, bitacora) -> str:
    """"" si dijiste que sí a ESTA acción; si no, el motivo."""
    permiso = engine.authorize(Request("dispositivos", accion, alias, nivel="ejecutar", origen="dispositivos",
                                       detalle=detalle), ask if getattr(engine, "attended", True) else None)

    if permiso.permitido:
        return ""

    dv.registrar(f"{accion}_no", alias, ruta=bitacora)
    return permiso.mensaje or "No lo hago sin tu sí."


def _entregar(brain, accion, alias, envio, bitacora) -> str:
    """envio(transporte) hace el envío. Sin transporte no sale nada."""
    transporte = getattr(brain, "transporte_aparatos", None)

    if transporte is None:
        dv.registrar(f"{accion}_simulado", alias, ruta=bitacora)
        return SIN_TRANSPORTE

    try:
        envio(transporte)
    except Exception as error:                      # solo el tipo: el mensaje puede traer direcciones
        dv.registrar(f"{accion}_fallo", alias, ruta=bitacora)
        return f"No se pudo ({type(error).__name__})."

    dv.registrar(accion, alias, ruta=bitacora)
    return f"Enviado a {alias}."


# ---------------------------------------------------------------- comandos

def comando_transmitir(brain, resto, engine, ask) -> str:
    bitacora = getattr(brain, "bitacora_dispositivos", None)
    error, _, lista = _preparar(brain, engine)

    if error:
        return error

    partes = str(resto or "").split()

    if len(partes) != 2:
        return USO_TRANSMITIR

    alias, url = partes[0].lower(), partes[1]
    tipo = url_para_la_tv(url)

    if tipo is None:
        return "Solo direcciones https públicas de imagen, video o audio. " + USO_TRANSMITIR

    aparato, motivo = _el_mismo(brain, alias, lista)

    if aparato is None:
        return motivo

    detalle = f"Transmitir a {alias} desde {urlsplit(url).hostname}\n{url}"

    if motivo := _pedir(engine, ask, "transmitir", alias, detalle, bitacora):
        return motivo

    return _entregar(brain, "transmitir", alias, lambda t: t.cast(aparato.ip, mensaje_cast(url, tipo)), bitacora)


def comando_tv(brain, resto, engine, ask) -> str:
    bitacora = getattr(brain, "bitacora_dispositivos", None)
    error, _, lista = _preparar(brain, engine)

    if error:
        return error

    partes = str(resto or "").lower().split()

    if len(partes) != 2 or partes[1] not in TECLAS:
        return USO_TV

    alias, accion = partes
    aparato, motivo = _el_mismo(brain, alias, lista)

    if aparato is None:
        return motivo

    if motivo := _pedir(engine, ask, "control", alias, f"TV {alias}: {accion}", bitacora):
        return motivo

    return _entregar(brain, "control", alias, lambda t: t.tv(aparato.ip, mensaje_tv(accion)), bitacora)


def comando_despertar(brain, resto, engine, ask) -> str:
    bitacora = getattr(brain, "bitacora_dispositivos", None)
    error, almacen, lista = _preparar(brain, engine)

    if error:
        return error

    partes = str(resto or "").split()

    if len(partes) == 3 and partes[0].lower() == "anotar":
        return _anotar(partes[1].lower(), partes[2], lista, almacen, engine, ask, bitacora)

    if len(partes) != 1:
        return USO_DESPERTAR

    alias = partes[0].lower()
    ficha = next((a for a in lista if a["alias"] == alias), None)

    if ficha is None:
        return f"«{dv.dato(alias, 30)}» no está en tu lista. {USO_DESPERTAR}"

    try:
        paquete = paquete_magico(ficha["mac"])
    except ValueError:
        return f"La MAC anotada de {alias} no vale."

    if motivo := _pedir(engine, ask, "despertar", alias, f"Wake-on-LAN a {alias} ({dv.enmascara(ficha['mac'])})",
                        bitacora):
        return motivo

    return _entregar(brain, "despertar", alias, lambda t: t.wol(paquete, DIFUSION, PUERTO_WOL), bitacora)


def _anotar(alias, mac, lista, almacen, engine, ask, bitacora) -> str:
    if not dv.ALIAS_VALIDO.fullmatch(alias):
        return "El alias va en minúsculas, números, «-» o «_» (hasta 30 caracteres)."

    try:
        paquete_magico(mac)
    except ValueError:
        return "Esa MAC no vale: seis pares de hexadecimales, de una tarjeta."

    mac = dv.normaliza_mac(mac)

    if any(a["alias"] == alias or a["mac"] == mac for a in lista):
        return "Ya hay un aparato con ese alias o esa MAC: /dispositivos olvidar."

    if len(lista) >= dv.MAX_AUTORIZADOS:
        return f"Ya hay {dv.MAX_AUTORIZADOS} aparatos autorizados: olvida alguno."

    if motivo := _pedir(engine, ask, "anotar", alias,
                        f"Anotar {alias} solo para despertarlo ({dv.enmascara(mac)}, termina en {mac[-2:]})", bitacora):
        return motivo

    almacen.guardar(lista + [{"alias": alias, "mac": mac, "instancia": "",
                              "desde": datetime.now().isoformat(timespec="seconds")}])
    dv.registrar("anotar", alias, ruta=bitacora)
    return f"Anotado {alias}: solo para /despertar (no sirve para transmitir ni para la TV)."

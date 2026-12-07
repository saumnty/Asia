"""/mcp consulta la política antes de usar un servidor nuevo (asia_2_x). Solo decide: nunca instala ni descarga.

Un servidor de `mcp_servers` no se lanza hasta autorizarlo (`/mcp autorizar <nombre>`), y lo autorizado es SU
DEFINICIÓN entera (hash): si cambia el comando, la carpeta o sus herramientas, vuelve a pedirse. Con un bloque
"paquete" {origen, nombre, version, hash, editor, ejecuta_al_instalar} decide además core/x2/mcp_politica.py. Sin
tu «sí» solo pasa un oficial cuyo nombre esté en el comando y que no se lance con un instalador (npx, uvx…).
El archivo del servidor de archivos propio de Asia no pasa por aquí.
"""
import json

from core.permissions import EJECUTAR, Request
from core.secrets_filter import redact
from core.x2 import mcp_politica as politica
from core.x2.comun import modo, puerta, sha256

# Pueden bajar e instalar al lanzarse: nunca se autorizan solos.
INSTALADORES = frozenset({"npx", "uvx", "pipx", "bunx", "pnpm", "yarn", "npm", "uv", "docker", "pip"})


def huella(nombre, servidor) -> str:
    return sha256(json.dumps([nombre, servidor], sort_keys=True, ensure_ascii=False, default=str))


def _registro(nombre, servidor) -> dict:
    return {"origen": "config", "nombre": nombre, "version": "", "hash": huella(nombre, servidor)}


def autorizado(nombre, servidor, recordados) -> bool:
    return recordados.hay(_registro(nombre, servidor))


def separar(listados: dict, recordados) -> tuple:
    """(los que se pueden lanzar, los nombres sin autorizar)."""
    si = {n: s for n, s in listados.items() if autorizado(n, s, recordados)}
    return si, [n for n in listados if n not in si]


def _programa(servidor) -> str:
    comando = servidor.get("comando") if isinstance(servidor, dict) else None
    primero = str(comando[0]) if isinstance(comando, list) and comando else ""
    return primero.replace("\\", "/").rsplit("/", 1)[-1].lower().rsplit(".", 1)[0]


def _en_el_comando(paquete, servidor) -> bool:
    nombre = str(paquete.get("nombre", "")).lower()
    argumentos = [str(a).lower() for a in (servidor.get("comando") or [])[1:]]
    return bool(nombre) and any(a == nombre or a.startswith(nombre + "@") for a in argumentos)


def decidir(nombre, servidor, settings, recordados) -> politica.Decision:
    """Lo que haría «/mcp autorizar», sin hacer nada."""
    if autorizado(nombre, servidor, recordados):
        return politica.Decision(politica.RECORDADO, "ya autorizaste esta definición")

    instala = _programa(servidor) in INSTALADORES

    if instala and modo(settings) == "local":
        return politica.Decision(politica.NEGAR, "ese comando puede descargar al lanzarse y el modo es local")

    paquete = servidor.get("paquete")

    if paquete is None:
        return politica.Decision(politica.PEDIR, "no declara de qué paquete viene: necesita tu «sí»")

    if not isinstance(paquete, dict):
        return politica.Decision(politica.NEGAR, "«paquete» debe ser un objeto")

    decision = politica.decidir(paquete, settings, recordados)

    if decision.sin_preguntar and (instala or not _en_el_comando(paquete, servidor)):
        return politica.Decision(politica.PEDIR, "el comando no es solo ese paquete (o instala al lanzarse): "
                                                 "necesita tu «sí»")

    return decision


def autorizar(nombre, servidor, settings, engine, ask, recordados) -> str:
    decision = decidir(nombre, servidor, settings, recordados)

    if decision.accion == politica.NEGAR:
        return f"No autorizo «{nombre}»: {decision.motivo}."

    if not decision.sin_preguntar:
        orden = redact(" ".join(str(c) for c in servidor.get("comando") or []))[0]
        aviso = " Puede descargar e instalar al lanzarse." if _programa(servidor) in INSTALADORES else ""
        paso = puerta(settings, engine, Request(
            "mcp:" + nombre, "autorizar", f"{nombre}@{huella(nombre, servidor)[:16]}", nivel=EJECUTAR,
            origen="asia", detalle=f"Autorizar el servidor MCP «{nombre}» ({decision.motivo}).{aviso}\n{orden}"), ask)

        if not paso:
            return f"No autoricé «{nombre}»."

        if isinstance(servidor.get("paquete"), dict):
            politica.registrar_si(servidor["paquete"], recordados, settings)

    recordados.recordar(_registro(nombre, servidor))
    return f"Autorizado «{nombre}» ({decision.motivo}). No instalé nada."

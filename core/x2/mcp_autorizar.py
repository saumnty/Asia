"""/mcp consulta la política antes de usar un servidor nuevo (asia_2_x). Solo decide: nunca instala ni descarga.

Un servidor de `mcp_servers` no se lanza hasta autorizarlo (`/mcp autorizar <nombre>`), y lo autorizado es SU
DEFINICIÓN entera (hash): si cambia el comando, la carpeta o sus herramientas, vuelve a pedirse. Siempre con tu «sí»:
el bloque "paquete" {origen, nombre, version, hash, editor, ejecuta_al_instalar} lo escribe quien redacta la config y
nada lo comprueba contra lo que se ejecuta, así que core/x2/mcp_politica.py solo puede negar o informar en la pregunta.
El archivo del servidor de archivos propio de Asia no pasa por aquí.
"""
import json

from core.permissions import EJECUTAR, RED, Request
from core.secrets_filter import redact
from core.x2 import mcp_politica as politica
from core.x2.comun import modo, puerta, sha256

# Pueden bajar e instalar al lanzarse: nunca se autorizan solos.
INSTALADORES = frozenset({"npx", "uvx", "pipx", "bunx", "bun", "pnpx", "pnpm", "yarn", "npm", "uv", "docker", "pip",
                          "pip3", "corepack", "deno", "npx-cli", "npm-cli", "winget", "choco", "curl", "wget"})
# Un intérprete de órdenes puede lanzar cualquiera de los anteriores: se trata igual.
SHELLS = frozenset({"cmd", "powershell", "pwsh", "sh", "bash", "wsl", "wscript", "cscript", "mshta"})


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


def _nombres(servidor) -> list:
    """Cada trozo del comando como nombre de programa (sin ruta, extensión ni versión)."""
    comando = servidor.get("comando") if isinstance(servidor, dict) else None
    trozos = " ".join(str(c) for c in comando).split() if isinstance(comando, list) else []
    return [t.strip("\"'").replace("\\", "/").rsplit("/", 1)[-1].lower().split("@")[0].split(".")[0] for t in trozos]


def puede_instalar(servidor) -> bool:
    """Un instalador en cualquier parte del comando, o un intérprete de órdenes al frente."""
    nombres = _nombres(servidor)
    return bool(nombres) and (nombres[0] in SHELLS or any(n in INSTALADORES for n in nombres))


def sale_a_la_red(servidor) -> bool:
    return bool(servidor.get("remoto")) or puede_instalar(servidor)


def decidir(nombre, servidor, settings, recordados) -> politica.Decision:
    """Lo que haría «/mcp autorizar», sin hacer nada."""
    if sale_a_la_red(servidor) and modo(settings) == "local":
        return politica.Decision(politica.NEGAR, "es remoto o puede descargar al lanzarse, y el modo es local")

    if autorizado(nombre, servidor, recordados):
        return politica.Decision(politica.RECORDADO, "ya autorizaste esta definición")

    paquete = servidor.get("paquete")

    if paquete is None:
        return politica.Decision(politica.PEDIR, "no declara de qué paquete viene: necesita tu «sí»")

    if not isinstance(paquete, dict):
        return politica.Decision(politica.NEGAR, "«paquete» debe ser un objeto")

    decision = politica.decidir(paquete, settings, recordados)

    if decision.accion == politica.NEGAR:
        return decision

    return politica.Decision(politica.PEDIR, f"necesita tu «sí»; según lo que declara: {decision.motivo}")


def autorizar(nombre, servidor, settings, engine, ask, recordados) -> str:
    decision = decidir(nombre, servidor, settings, recordados)

    if decision.accion == politica.NEGAR:
        return f"No autorizo «{nombre}»: {decision.motivo}."

    if decision.accion != politica.RECORDADO:
        orden = redact(" ".join(str(c) for c in servidor.get("comando") or []))[0]
        sale = sale_a_la_red(servidor)
        aviso = " Es remoto o puede descargar e instalar al lanzarse." if sale else ""
        paso = puerta(settings, engine, Request(
            "mcp:" + nombre, "autorizar", f"{nombre}@{huella(nombre, servidor)[:16]}", nivel=RED if sale else EJECUTAR,
            origen="asia", pregunta=f"¿Autorizo el servidor MCP «{nombre}» para que se pueda lanzar?", detalle=f"Autorizar el servidor MCP «{nombre}» ({decision.motivo}).{aviso}\n{orden}"), ask, red=sale)

        if not paso:
            return f"No autoricé «{nombre}»."

        if isinstance(servidor.get("paquete"), dict):
            politica.registrar_si(servidor["paquete"], recordados, settings)

    recordados.recordar(_registro(nombre, servidor))
    return f"Autorizado «{nombre}» ({decision.motivo}). No instalé nada."

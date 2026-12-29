"""Autoinstalación de servidores MCP (solo con asia_2_x): catálogo de oficiales y verificados; los demás, con auditoría.

    /catalogo [listar] | instalar <nombre del catálogo> | auditar <carpeta de un servidor que no está>

- **Del catálogo** (lista fija en este archivo; ni los ajustes ni un modelo la amplían): la primera vez pide tu «sí» y se
  recuerda para ESE origen, nombre, versión y hash; una versión nueva vuelve a preguntar.
- **Los demás**: siempre auditoría estática (la de /auditar) y tu «sí», cada vez; no se recuerda.
- Solo se instala **en un sandbox** (un instalador con `sandbox = True`). Hoy el único es el simulado: no descarga ni escribe
  nada. Instalar sale a la red, así que en modo confidencial local se niega.

Los hashes del catálogo son de relleno («simulado:…»): no se ha verificado ningún paquete contra la red. Un instalador real
tiene que comprobar el hash del artefacto que baja contra el de aquí antes de instalar.
"""
from pathlib import Path

from core import paths
from core.permissions import EJECUTAR, RED, Request
from core.session import Session
from core.x2 import auditoria_cli, comun, mcp_politica, skills

USO = "Uso: /catalogo [listar] | instalar <nombre> | auditar <carpeta>"
SIN_SANDBOX = "No instalé nada: solo instalo dentro de un sandbox."


def _ficha(origen, nombre, version, editor, marca):
    return {"origen": origen, "nombre": nombre, "version": version, "editor": editor, "marca": marca,
            "hash": "simulado:" + comun.sha256(f"{origen}|{nombre}|{version}")[:32], "ejecuta_al_instalar": False}


CATALOGO = {f["nombre"]: f for f in (
    _ficha("npm", "@modelcontextprotocol/server-filesystem", "simulada", "@modelcontextprotocol", "oficial"),
    _ficha("npm", "@modelcontextprotocol/server-memory", "simulada", "@modelcontextprotocol", "oficial"),
    _ficha("pypi", "mcp-server-git", "2026.11.27", "modelcontextprotocol", "verificado"),
)}


class InstaladorSimulado:
    sandbox = True

    def __init__(self):
        self.instalados = []

    def instalar(self, candidato: dict) -> str:
        self.instalados.append(candidato["nombre"])
        return "[simulado] no se descargó ni se instaló nada."


def _recordados(brain) -> mcp_politica.Recordados:
    return mcp_politica.Recordados(getattr(brain, "catalogo_si", None) or paths.CATALOG_YES_FILE)


def _previo(settings, engine) -> str:
    if not comun.flag_2x.activo(settings):
        return comun.FLAG_APAGADO
    if comun.modo(settings) == "local" or getattr(engine, "mode", "normal") == "local":
        return "Instalar sale a la red y el modo es local: no instalo nada."
    return ""


def _entregar(instalador, candidato) -> str:
    if getattr(instalador, "sandbox", False) is not True:
        return SIN_SANDBOX
    try:
        return f"«{candidato['nombre']}»: {instalador.instalar(dict(candidato))}"
    except Exception as error:
        return f"El instalador falló ({type(error).__name__})."


def instalar(settings, engine, nombre, recordados, instalador, ask=None) -> str:
    if motivo := _previo(settings, engine):
        return motivo
    ficha = CATALOGO.get(str(nombre))
    if ficha is None:
        return "Ese no está en el catálogo: descárgalo tú y usa /catalogo auditar <carpeta>."
    if getattr(instalador, "sandbox", False) is not True:
        return SIN_SANDBOX
    if not recordados.hay(ficha):
        pedido = Request(
            "mcp-catalogo", "instalar", f"{mcp_politica.clave(ficha)}", nivel=RED,
            pregunta=f"¿Instalo «{ficha['nombre']}» ({ficha['marca']}, versión {ficha['version']}) en el sandbox?",
            detalle=f"Origen {ficha['origen']}, editor {ficha['editor']}. Lo recordaré para esta versión exacta.")
        paso = comun.puerta(settings, engine, pedido, ask, red=True)
        if not paso:
            return paso.motivo or "No instalé nada."
        recordados.recordar(ficha)
    return _entregar(instalador, ficha)


def instalar_ajeno(settings, engine, carpeta, instalador, ask=None) -> str:
    """Uno que no está en el catálogo, desde una carpeta que ya bajaste: auditoría y «sí», cada vez."""
    if motivo := _previo(settings, engine):
        return motivo
    if getattr(instalador, "sandbox", False) is not True:
        return SIN_SANDBOX
    ruta = Path(carpeta).expanduser()
    ruta = ruta if ruta.is_absolute() else Session.get_user_cwd() / ruta
    nombre = "".join(c for c in ruta.name if c.isprintable())[:80]
    if not ruta.is_dir() or skills.tiene_enlaces(ruta):
        return f"No instalé «{nombre}»: no es una carpeta, o tiene enlaces."
    contenido = skills.hash_de(ruta)                # antes de auditar: se instala exactamente lo auditado
    informe = auditoria_cli.auditar(ruta, settings, engine, ask)
    if informe.motivo:
        return f"No instalé «{nombre}»: {informe.motivo}."
    texto = "".join(c for c in auditoria_cli.texto_informe(informe) if c == "\n" or c.isprintable())
    visto = texto if len(texto) <= 3000 else (
        texto[:3000] + f"\n(… el informe sigue: faltan {len(texto) - 3000} caracteres que aquí no se ven)")
    paso = comun.puerta(settings, engine, Request(
        "mcp-ajeno", "instalar", f"{nombre}@{contenido[:16]}#{id(informe)}", nivel=EJECUTAR,
        pregunta=f"«{nombre}» no es oficial ni está verificado. ¿Lo instalo en el sandbox de todos modos?",
        detalle=visto), ask)
    if not paso:
        return f"No instalé «{nombre}».\n{texto}"
    try:
        with skills.copia_aprobada(ruta, contenido) as copia:
            hecho = _entregar(instalador, {"nombre": nombre, "origen": "carpeta", "ruta": str(copia)})
    except (skills.ErrorSkill, OSError):
        return f"No instalé «{nombre}»: cambió mientras preguntaba."
    return hecho + f"\n{texto}"


def comando_catalogo(brain, resto, engine, ask) -> str:
    accion, _, dado = str(resto or "").strip().partition(" ")
    accion, dado = accion.lower() or "listar", dado.strip().strip('"')
    if accion == "listar" and not dado:
        recordados = _recordados(brain)
        return "\n".join(["Catálogo (hashes de relleno; instalación SIMULADA):",
                          *(f"- {n} [{f['marca']}, {f['version']}]" + (" · ya dijiste sí" if recordados.hay(f) else "")
                            for n, f in CATALOGO.items())])
    if accion not in ("instalar", "auditar") or not dado:
        return USO
    instalador = getattr(brain, "instalador_mcp", None) or InstaladorSimulado()
    if accion == "instalar":
        return instalar(brain.settings, engine, dado, _recordados(brain), instalador, ask)
    return instalar_ajeno(brain.settings, engine, dado, instalador, ask)

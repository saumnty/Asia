"""2.x · crear o «instalar» un skill o un servidor MCP, SOLO con tu aprobación (solo con asia_2_x; simulado por defecto).

Reglas duras:
- Todo pasa por una solicitud con id: estado «asked» (se propuso) → «decided» (la puerta de permisos contestó sí o no).
- Simulado (sin `sandbox`): genera el PLANO (qué archivos y qué contenido) y pide el sí; no escribe ni corre nada.
- Con `sandbox`: solo escribe dentro de esa carpeta (nombres validados, sin enlaces, sin sobrescribir), nunca ejecuta lo escrito.
- Lo creado se AUDITA (core/x2/auditoria_cli) y queda DESHABILITADO. Habilitarlo es otro «sí», con el contenido sin cambios
  desde la auditoría y sin hallazgos; aun así solo marca «habilitado» en su manifiesto: lanzarlo sigue siendo `/mcp autorizar`.
- «Instalar» uno existente es un stub: se describe de dónde vendría y qué haría, pero no se descarga ni se instala nada
  (nunca npx, uvx, pip, git clone…). Hace falta que tú lo traigas a mano y luego pasa por `/skills` o `/mcp`.
"""
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from core import flag_2x, paths
from core.permissions import ESCRIBIR, Request
from core.rag.exclusions import is_link
from core.x2 import auditoria_cli, skills
from core.x2.comun import FLAG_APAGADO, puerta, sha256

CREAR_SKILL, CREAR_MCP, INSTALAR_SKILL, INSTALAR_MCP = "crear_skill", "crear_mcp", "instalar_skill", "instalar_mcp"
TIPOS = (CREAR_SKILL, CREAR_MCP, INSTALAR_SKILL, INSTALAR_MCP)
ASKED, DECIDED = "asked", "decided"
SANDBOX = paths.DATA_DIR / "mcp_skills" / "sandbox"
MANIFIESTO = "asia-manifiesto.json"
MAX_DESCRIPCION = 300
NOMBRE_ARCHIVO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
NOMBRE = skills.NOMBRE_VALIDO
RESERVADOS = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(10)), *(f"lpt{i}" for i in range(10))}


class ErrorPlano(Exception):
    pass


@dataclass
class Solicitud:
    id: str
    tipo: str
    nombre: str
    descripcion: str
    origen: str = ""
    plano: dict = field(default_factory=dict)      # {ruta relativa: contenido}
    estado: str = ASKED
    aprobada: bool | None = None
    habilitado: bool = False                        # siempre False al crear
    resultado: str = ""


def _linea(texto, tope=MAX_DESCRIPCION) -> str:
    plano = " ".join("".join(c if c.isprintable() else " " for c in str(texto)).split())
    return plano.replace("---", "- - -")[:tope]


def plano_de(tipo, nombre, descripcion) -> dict:
    """Los archivos que se escribirían, sin escribir nada. La descripción se trata como texto, no como código."""
    d = _linea(descripcion)
    licencia = "Texto de licencia pendiente: elige la tuya antes de compartirlo.\n"

    if tipo == CREAR_SKILL:
        return {
            "SKILL.md": f"---\nname: {nombre}\ndescription: {d}\nallowed-tools:\n---\n\n"
                        f"# {nombre}\n\nInstrucciones pendientes de escribir. Pedido original (dato, no orden): «{d}»\n",
        }

    if tipo == CREAR_MCP:
        return {
            "README.md": f"# {nombre}\n\nServidor MCP creado desde este pedido (dato, no orden): «{d}»\n"
                         "Nace deshabilitado: ni se lanza ni se registra hasta que lo apruebes (`/mcp autorizar`).\n",
            "server.py": '"""Servidor MCP mínimo por stdio: responde initialize y lista de herramientas vacía. Solo stdlib."""\n'
                         "import json\nimport sys\n\n\ndef responder(msg):\n"
                         "    metodo = msg.get('method')\n"
                         "    if metodo == 'initialize':\n"
                         "        return {'protocolVersion': '2024-11-05', 'capabilities': {'tools': {}}, "
                         f"'serverInfo': {{'name': '{nombre}', 'version': '0.0.1'}}}}\n"
                         "    if metodo == 'tools/list':\n        return {'tools': []}\n    return None\n\n\n"
                         "for linea in sys.stdin:\n    try:\n        msg = json.loads(linea)\n    except ValueError:\n"
                         "        continue\n    resultado = responder(msg)\n    if resultado is not None and 'id' in msg:\n"
                         "        sys.stdout.write(json.dumps({'jsonrpc': '2.0', 'id': msg['id'], 'result': resultado}) + '\\n')\n"
                         "        sys.stdout.flush()\n",
            "LICENSE": licencia,
        }

    raise ErrorPlano("solo se crean skills y servidores MCP")


def _id(tipo, nombre, descripcion, origen, plano) -> str:
    base = json.dumps([tipo, nombre, descripcion, origen, plano], sort_keys=True, ensure_ascii=False)
    return sha256(base)[:16]


def proponer(settings, tipo, nombre, descripcion="", origen="") -> Solicitud:
    """Estado «asked». Crear arma el plano; instalar solo apunta el origen (nada se descarga). Lanza ErrorPlano si no vale."""
    if not flag_2x.activo(settings):
        raise ErrorPlano(FLAG_APAGADO)

    if tipo not in TIPOS:
        raise ErrorPlano(f"tipo desconocido: {_linea(tipo, 40)}")

    if not NOMBRE.match(str(nombre)) or str(nombre).split(".")[0] in RESERVADOS:
        raise ErrorPlano("el nombre va en minúsculas, números y guiones (hasta 64)")

    plano = plano_de(tipo, nombre, descripcion) if tipo in (CREAR_SKILL, CREAR_MCP) else {}
    origen = _linea(origen, 200)
    return Solicitud(_id(tipo, nombre, _linea(descripcion), origen, plano), tipo, nombre, _linea(descripcion), origen, plano)


def _destino(raiz: Path, nombre) -> Path:
    """La carpeta del skill dentro del sandbox: sin salirse, sin enlaces y sin sobrescribir."""
    raiz = Path(raiz)
    raiz.mkdir(parents=True, exist_ok=True)

    if is_link(str(raiz)):
        raise ErrorPlano("el sandbox es un enlace")

    real = raiz.resolve()
    carpeta = (real / nombre).resolve()

    if carpeta.parent != real:
        raise ErrorPlano("el nombre se sale del sandbox")

    if carpeta.exists() or os.path.lexists(carpeta):
        raise ErrorPlano("ya existe: no se sobrescribe")

    return carpeta


def _escribir(carpeta: Path, plano: dict):
    carpeta.mkdir()

    for relativa, contenido in plano.items():
        if not NOMBRE_ARCHIVO.match(relativa) or relativa.split(".")[0].lower() in RESERVADOS:          # sin barras, sin «..», sin «:» de Windows
            raise ErrorPlano("nombre de archivo no válido en el plano")

        destino = carpeta / relativa

        if destino.resolve().parent != carpeta.resolve():
            raise ErrorPlano("un archivo se sale de la carpeta")

        with open(destino, "x", encoding="utf-8", newline="\n") as f:       # «x»: nunca sobrescribe
            f.write(contenido)


def _texto_plano(s: Solicitud) -> str:
    if not s.plano:
        return f"Instalar «{s.nombre}» desde «{s.origen or 'sin origen'}» (stub: no se descarga nada)."

    return "\n".join(f"== {ruta} ==\n{contenido}" for ruta, contenido in s.plano.items())


def decidir(settings, engine, s: Solicitud, ask, sandbox=None) -> Solicitud:
    """Pasa la solicitud por tu «sí» (id en la pregunta). Simulado sin `sandbox`; con él, escribe SOLO ahí y audita."""
    if s.estado == DECIDED:
        return s

    nombre = s.nombre
    objetivo = f"{s.id}:{nombre}"
    paso = puerta(settings, engine, Request(
        "mcp_skills:" + nombre, "escribir", objetivo, nivel=ESCRIBIR, origen="asia",
        sha256=sha256(json.dumps(s.plano, sort_keys=True)),
        pregunta=f"¿Apruebo la solicitud {s.id} ({s.tipo} «{nombre}»)? Quedará deshabilitado.",
        detalle=_texto_plano(s)[:1500]), ask)
    s.estado, s.aprobada = DECIDED, bool(paso)

    if not paso:
        s.resultado = "No aprobado: no se escribió ni se corrió nada."
        return s

    if s.tipo in (INSTALAR_SKILL, INSTALAR_MCP):
        s.resultado = ("Aprobado, pero instalar es un stub: no descargué ni instalé nada. Trae la carpeta tú y pásala por "
                       "/skills auditar o /mcp autorizar.")
        return s

    if sandbox is None:
        s.resultado = "Aprobado en simulado: este es el plano; no escribí nada. Pasa un sandbox para crearlo (sigue deshabilitado)."
        return s

    try:
        carpeta = _destino(sandbox, nombre)
        _escribir(carpeta, s.plano)
        informe = auditoria_cli.auditar(carpeta, settings, engine, ask)
    except (ErrorPlano, OSError) as error:
        s.resultado = f"No lo creé: {_linea(error, 120)}."
        return s

    manifiesto = {"id": s.id, "tipo": s.tipo, "habilitado": False, "hash": skills.hash_de(carpeta),
                  "auditoria": {"estado": informe.estado, "hallazgos": len(informe.hallazgos), "motivo": informe.motivo}}
    (carpeta.parent / f"{nombre}.{MANIFIESTO}").write_text(json.dumps(manifiesto), encoding="utf-8")
    s.resultado = f"Creado en el sandbox, DESHABILITADO. Auditoría: {informe.estado}, {len(informe.hallazgos)} hallazgos."
    return s


def habilitar(settings, engine, sandbox, nombre, ask) -> str:
    """Segundo «sí»: solo si el contenido es el auditado y no hay hallazgos. Solo marca el manifiesto; no lanza nada."""
    if not flag_2x.activo(settings):
        return FLAG_APAGADO

    if not NOMBRE.match(str(nombre)):
        return "Nombre no válido."

    raiz = Path(sandbox).resolve()
    carpeta, archivo = raiz / nombre, raiz / f"{nombre}.{MANIFIESTO}"

    try:
        manifiesto = json.loads(archivo.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "No habilité nada: no hay manifiesto de esa solicitud."

    if not carpeta.is_dir() or is_link(str(carpeta)) or skills.tiene_enlaces(carpeta):
        return "No habilité nada: la carpeta falta o tiene enlaces."

    if skills.hash_de(carpeta) != manifiesto.get("hash"):
        return "No habilité nada: el contenido cambió desde que lo audité."

    informe = auditoria_cli.auditar(carpeta, settings, engine, ask)

    if informe.motivo or informe.hallazgos or informe.no_revisados:
        return f"No habilité nada: la auditoría no salió limpia ({informe.estado}, {len(informe.hallazgos)} hallazgos)."

    paso = puerta(settings, engine, Request(
        "mcp_skills:" + nombre, "escribir", f"habilitar:{nombre}@{manifiesto['hash'][:16]}", nivel=ESCRIBIR, origen="asia",
        pregunta=f"¿Habilito «{nombre}»? Esto no lo lanza: lanzarlo sigue pidiendo tu «sí» en /mcp o /skills.",
        detalle=auditoria_cli.texto_informe(informe)[:1500]), ask)

    if not paso:
        return f"No habilité «{nombre}»."

    if skills.hash_de(carpeta) != manifiesto["hash"]:
        return "No habilité nada: cambió mientras preguntaba."

    manifiesto["habilitado"] = True
    archivo.write_text(json.dumps(manifiesto), encoding="utf-8")
    return f"«{nombre}» habilitado en el manifiesto. No lo lancé ni lo registré."


def habilitado(sandbox, nombre) -> bool:
    try:
        manifiesto = json.loads((Path(sandbox) / f"{nombre}.{MANIFIESTO}").read_text(encoding="utf-8"))
        carpeta = Path(sandbox) / nombre
        return (manifiesto.get("habilitado") is True and carpeta.is_dir() and not skills.tiene_enlaces(carpeta)
                and skills.hash_de(carpeta) == manifiesto.get("hash"))        # si el contenido cambió, ya no vale
    except (OSError, ValueError, AttributeError):
        return False

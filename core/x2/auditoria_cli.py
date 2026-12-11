"""Auditoría estática de un CLI o repo (estilo CLI-Hub de CLI-Anything), antes de decidir si se instala.

SOLO LEE: no ejecuta, no instala, no importa ni compila nada de lo auditado, no sigue enlaces y no usa la red. Mira
licencia, actividad (la trae quien llama, de un git ya leído), dependencias declaradas, y busca en el código patrones de
red, borrado, ejecución de procesos, lectura de claves y ofuscación. Compara con los servidores MCP que ya tienes.

Estados, como en el laboratorio: «limpio» solo si se revisó todo y no hubo hallazgos; si algo no se pudo leer,
«desconocido». No hallar nada no prueba que sea seguro, y el informe lo dice.
"""
import json
import os
import re
import stat
import tomllib
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from core.permissions import LEER, Request
from core.secrets_filter import redact
from core.x2.comun import Puerta, puerta

MAX_ARCHIVO = 1_000_000
MAX_ARCHIVOS = 3000
MAX_LINEA = 2000
FUERA = {".git", "node_modules", "__pycache__", ".venv", "venv", ".mypy_cache", ".pytest_cache"}
BINARIOS = {".exe", ".dll", ".so", ".dylib", ".bin", ".pyc", ".pyd", ".class", ".jar", ".whl", ".zip", ".gz", ".png",
            ".jpg", ".jpeg", ".gif", ".ico", ".pdf", ".woff", ".woff2", ".ttf", ".mp3", ".mp4", ".onnx", ".pt"}
TEXTO_LICENCIA = ("license", "licence", "copying", "unlicense")

# (categoría, severidad, patrón). Se aplican línea a línea; el informe guarda archivo, línea y categoría, nunca el
# valor de un secreto.
PATRONES = (
    ("red", "media", re.compile(r"\b(?:requests|urllib\d?|httpx|aiohttp|http\.client|socket|websockets?)\b.*\b(?:get|post|put|request|urlopen|connect|send)\b|\bfetch\(|\bcurl\b|\bwget\b|Invoke-WebRequest|\bnet/http\b|\breqwest\b", re.I)),
    ("borrado", "alta", re.compile(r"\brmtree\b|\bos\.(?:remove|unlink|rmdir)\b|\brm\s+-[a-z]*r[a-z]*f?\b|\bdel\s+/[fsq]|Remove-Item\b.*-Recurse|\bos\.RemoveAll\b|\bfs\.(?:rm|unlink)(?:Sync)?\b|\bshutil\.move\b")),
    ("ejecucion", "alta", re.compile(r"\bos\.system\b|\bsubprocess\.|\bexec\s*\(|\beval\s*\(|\bchild_process\b|\bexec\.Command\b|\bProcess\.Start\b|\bpopen\b|\bcompile\s*\(.*['\"]exec['\"]")),
    ("claves", "alta", re.compile(r"\.ssh\b|id_rsa|\.aws\b|credentials(?:\.json)?\b|\.npmrc|\.netrc|keychain|os\.environ\b|process\.env\b|getenv\(|Login Data|Cookies", re.I)),
    ("ofuscacion", "alta", re.compile(r"base64\.b64decode|atob\(|\bfromCharCode\b|\\x[0-9a-f]{2}(?:\\x[0-9a-f]{2}){12,}|[A-Za-z0-9+/=]{300,}|\bmarshal\.loads\b|\bzlib\.decompress\b", re.I)),
)
# Lo que corre al instalar: más grave que lo que corre al usar.
SCRIPTS_NPM = ("preinstall", "install", "postinstall", "prepare")
SPDX = (
    ("AGPL-3.0", re.compile(r"GNU AFFERO GENERAL PUBLIC LICENSE", re.I)),
    ("LGPL", re.compile(r"GNU LESSER GENERAL PUBLIC LICENSE", re.I)),
    ("GPL", re.compile(r"GNU GENERAL PUBLIC LICENSE", re.I)),
    ("MPL-2.0", re.compile(r"Mozilla Public License", re.I)),
    ("Apache-2.0", re.compile(r"Apache License[\s,]+Version 2\.0", re.I)),
    ("MIT", re.compile(r"\bMIT License\b|Permission is hereby granted, free of charge", re.I)),
    ("BSD", re.compile(r"Redistribution and use in source and binary forms", re.I)),
    ("ISC", re.compile(r"\bISC License\b", re.I)),
    ("Unlicense", re.compile(r"This is free and unencumbered software", re.I)),
)
COPYLEFT = ("AGPL-3.0", "GPL", "LGPL", "MPL-2.0")
SIN_COPIAR = "Licencia copyleft o desconocida: solo se describe la idea; no se copia código ni se pasa su código a un modelo."


@dataclass
class Hallazgo:
    categoria: str
    severidad: str
    archivo: str
    linea: int
    detalle: str = ""


@dataclass
class Informe:
    ruta: str
    licencia: str = "desconocida"
    copyleft: bool = False
    actividad: dict = field(default_factory=dict)
    dependencias: list = field(default_factory=list)
    hallazgos: list = field(default_factory=list)
    revisados: int = 0
    no_revisados: list = field(default_factory=list)
    mcp_parecidos: list = field(default_factory=list)
    motivo: str = ""

    @property
    def estado(self) -> str:
        if self.motivo or self.no_revisados or self.licencia == "desconocida":
            return "desconocido"
        return "con_hallazgos" if self.hallazgos else "limpio"


def licencia_de(texto: str) -> str:
    for nombre, patron in SPDX:
        if patron.search(texto[:6000]):
            return nombre
    return "desconocida"


def actividad_desde_fechas(fechas, ahora=None) -> dict:
    """Actividad a partir de las fechas ISO de los commits (de un `git log` ya leído por quien llama)."""
    ahora = ahora or datetime.now()
    puestas = sorted(datetime.fromisoformat(f[:19]) for f in fechas if f)

    if not puestas:
        return {"estado": "desconocida"}

    ultimo = puestas[-1]
    recientes = sum(1 for f in puestas if ahora - f <= timedelta(days=90))
    dias = (ahora - ultimo).days
    estado = "activo" if dias <= 90 else "lento" if dias <= 365 else "abandonado"
    return {"estado": estado, "ultimo_commit": ultimo.date().isoformat(), "commits_90_dias": recientes, "dias_sin_cambios": dias}


def _requisitos(texto: str) -> list:
    return [l.split("#")[0].strip() for l in texto.splitlines() if l.split("#")[0].strip() and not l.startswith("-")]


def dependencias_de(archivo: Path, texto: str) -> tuple:
    """(dependencias, avisos) de un archivo de dependencias, solo leyéndolo."""
    nombre, deps, avisos = archivo.name.lower(), [], []

    try:
        if nombre.startswith("requirements") and nombre.endswith(".txt"):
            deps = _requisitos(texto)
        elif nombre == "package.json":
            datos = json.loads(texto)
            for clave in ("dependencies", "devDependencies"):
                deps += [f"{k}@{v}" for k, v in (datos.get(clave) or {}).items()]
            for s in SCRIPTS_NPM:
                if s in (datos.get("scripts") or {}):
                    avisos.append(f"package.json corre «{s}» al instalar")
        elif nombre in ("pyproject.toml", "cargo.toml"):
            datos = tomllib.loads(texto)
            deps = list((datos.get("project") or {}).get("dependencies") or [])
            deps += list((datos.get("dependencies") or {}))
        elif nombre == "go.mod":
            deps = [l.strip() for l in texto.splitlines() if re.match(r"\s+[\w./-]+\s+v[\d.]+", l)]
        elif nombre == "setup.py":
            avisos.append("setup.py corre código al instalar")
    except (ValueError, tomllib.TOMLDecodeError):
        avisos.append(f"{archivo.name} no se pudo leer")

    # Una dependencia puede traer un token en su URL: no va al informe.
    deps = [redact(re.sub(r"(?<=://)[^/\s]+@", "", str(d)))[0] for d in deps]

    for d in deps:
        if re.search(r"git\+|https?://|\bfile:", d):
            avisos.append(f"dependencia desde una URL o repo, sin versión fija: {d[:80]}")
        elif archivo.name.startswith("requirements") and "==" not in d:
            avisos.append(f"dependencia sin versión exacta: {d[:60]}")

    return deps, avisos


# Claves y entornos: ni se abren.
SECRETOS = re.compile(r"^\.env(\..*)?$|\.(?:key|pem|pfx|p12|kdbx)$|^id_(?:rsa|dsa|ecdsa|ed25519)$|^credentials(\.json)?$", re.I)
GENERICAS = {"mcp", "server", "servidor", "cli", "the", "para", "con", "una", "las", "los", "del", "demo", "tool", "tools"}


def _palabras(texto: str) -> set:
    return {p for p in re.findall(r"[a-z]{3,}", texto.lower())} - GENERICAS


def comparar_con_mcp(nombre: str, descripcion: str, mcp_existentes) -> list:
    """Los servidores MCP que ya tienes y se parecen al CLI (por nombre o por las palabras de su descripción)."""
    propias, parecidos = _palabras(nombre) | _palabras(descripcion), []

    for mcp in mcp_existentes or ():
        nombre_mcp = mcp if isinstance(mcp, str) else str(mcp.get("nombre", ""))
        extra = "" if isinstance(mcp, str) else " ".join(str(h) for h in mcp.get("herramientas", ()))
        comunes = propias & (_palabras(nombre_mcp) | _palabras(extra))
        if comunes:
            parecidos.append({"mcp": nombre_mcp, "palabras": sorted(comunes)[:6]})

    return parecidos


def _es_enlace(ruta) -> bool:
    """Enlace simbólico o unión de Windows (que islink no ve)."""
    try:
        datos = os.lstat(ruta)
    except OSError:
        return True
    return stat.S_ISLNK(datos.st_mode) or bool(getattr(datos, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _recorrer(raiz: Path, informe: Informe):
    contados = 0

    for carpeta, subs, archivos in os.walk(raiz, followlinks=False):
        enlaces = [s for s in subs if s not in FUERA and _es_enlace(os.path.join(carpeta, s))]
        informe.no_revisados += [f"{(Path(carpeta) / s).relative_to(raiz).as_posix()} (enlace, no se sigue)" for s in enlaces]
        subs[:] = [s for s in subs if s not in FUERA and s not in enlaces]
        for nombre in sorted(archivos):
            ruta = Path(carpeta) / nombre
            relativa = ruta.relative_to(raiz).as_posix()
            contados += 1
            if contados > MAX_ARCHIVOS:
                informe.no_revisados.append(f"más de {MAX_ARCHIVOS} archivos: el resto no se miró")
                return
            if _es_enlace(ruta):
                informe.no_revisados.append(f"{relativa} (enlace, no se sigue)")
            elif ruta.suffix.lower() in BINARIOS:
                informe.hallazgos.append(Hallazgo("binario", "media", relativa, 0, "binario: no se puede leer como texto"))
                informe.no_revisados.append(f"{relativa} (binario)")
            elif ruta.stat().st_size > MAX_ARCHIVO:
                informe.no_revisados.append(f"{relativa} (más de 1 MB)")
            else:
                yield ruta, relativa


def auditar(ruta, settings=None, engine=None, ask=None, actividad=None, mcp_existentes=(), descripcion="",
            ya_permitido=False) -> Informe:
    """Lee la carpeta `ruta` (nunca la ejecuta) y devuelve el informe. Pide el motor de permisos (leer).

    ya_permitido: quien llama acaba de pasar la puerta de lectura de esta misma carpeta; no se pregunta otra vez,
    pero una regla "prohibido" la sigue parando."""
    raiz = Path(ruta)
    informe = Informe(str(raiz), actividad=dict(actividad or {"estado": "desconocida"}))
    lectura = Request("auditoria", "leer", str(raiz), nivel=LEER, origen="auditoria")

    if ya_permitido:
        veto = engine.veto(lectura)
        paso = Puerta(not veto, veto.motivo if veto else "")
    else:
        paso = puerta(settings, engine, lectura, ask)

    if not paso:
        informe.motivo = paso.motivo or "sin permiso para leer"
        return informe

    if not raiz.is_dir() or raiz.is_symlink():
        informe.motivo = "no es una carpeta (o es un enlace)"
        return informe

    for archivo, relativa in _recorrer(raiz, informe):
        pedido = Request("auditoria", "leer", str(archivo), nivel=LEER, origen="auditoria")

        if SECRETOS.search(archivo.name) or engine.forbidden(pedido):
            informe.no_revisados.append(f"{relativa} (protegido o de claves: no se abre)")
            continue

        try:
            texto = archivo.read_text(encoding="utf-8", errors="replace")
        except OSError:
            informe.no_revisados.append(f"{relativa} (no se pudo leer)")
            continue

        informe.revisados += 1

        if archivo.name.lower().startswith(TEXTO_LICENCIA) and len(relativa.split("/")) == 1:
            informe.licencia = licencia_de(texto)
            informe.copyleft = informe.licencia in COPYLEFT or informe.licencia == "desconocida"

        deps, avisos = dependencias_de(archivo, texto)
        informe.dependencias += deps
        informe.hallazgos += [Hallazgo("instalacion" if "al instalar" in a else "dependencias", "alta" if "al instalar" in a else "baja", relativa, 0, a) for a in avisos]

        if archivo.suffix.lower() in (".md", ".rst", ".txt") and not archivo.name.lower().startswith("requirements"):
            continue                    # la documentación puede nombrar curl o rm sin ejecutarlos

        for numero, linea in enumerate(texto.splitlines(), 1):
            for categoria, severidad, patron in PATRONES:
                if patron.search(linea[:MAX_LINEA]):
                    informe.hallazgos.append(Hallazgo(categoria, severidad, relativa, numero))

    informe.mcp_parecidos = comparar_con_mcp(raiz.name, descripcion, mcp_existentes)
    return informe


def texto_informe(informe: Informe) -> str:
    """El informe en texto: cifras que pone el código; sin valores de secretos ni líneas del código auditado."""
    cuentas = {}
    for h in informe.hallazgos:
        cuentas[(h.severidad, h.categoria)] = cuentas.get((h.severidad, h.categoria), 0) + 1

    lineas = [f"# Auditoría de {Path(informe.ruta).name}", "", f"Estado: **{informe.estado}**"]
    if informe.motivo:
        lineas.append(f"No se auditó: {informe.motivo}.")
    lineas += [f"Licencia: {informe.licencia}" + (f". {SIN_COPIAR}" if informe.copyleft else ""),
               f"Actividad: {informe.actividad.get('estado', 'desconocida')}"
               + (f" (último commit {informe.actividad['ultimo_commit']}, {informe.actividad['commits_90_dias']} en 90 días)" if "ultimo_commit" in informe.actividad else ""),
               f"Archivos leídos: {informe.revisados}. Dependencias declaradas: {len(informe.dependencias)}.", "", "## Hallazgos"]
    lineas += [f"- {s} · {c}: {n}" for (s, c), n in sorted(cuentas.items())] or ["- ninguno en lo que se leyó"]
    for h in informe.hallazgos[:50]:
        lineas.append(f"  - {h.archivo}:{h.linea} [{h.categoria}] {h.detalle}".rstrip())
    if informe.mcp_parecidos:
        lineas += ["", "## Ya tienes algo parecido por MCP"] + [f"- {m['mcp']} (palabras: {', '.join(m['palabras'])})" for m in informe.mcp_parecidos]
    if informe.no_revisados:
        lineas += ["", "## No revisado"] + [f"- {n}" for n in informe.no_revisados[:50]]
    lineas += ["", "No hallar nada no prueba que sea seguro. Esta auditoría es estática: no ejecutó nada del repo. "
               "Instalar siempre pide tu «sí»."]
    return "\n".join(lineas) + "\n"

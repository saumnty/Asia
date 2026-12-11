"""Skills externas en formato SKILL.md (Claude y compatibles), desde la carpeta `skills/`.

- Una skill se AUDITA (core/x2/auditoria_cli) antes de poder usarse y se APRUEBA con tu «sí»; la aprobación guarda el
  hash de todo su contenido: si cambia un archivo, vuelve a pedirse.
- Sus instrucciones son DATO (delimitadas, con etiqueta): no cambian reglas ni permisos.
- Sus scripts solo corren en un sandbox (el `runner` que se inyecta; sin él, no corren), uno a uno con tu «sí», y solo
  con las herramientas que la skill declara en `allowed-tools`.
- Una skill larga no va al modelo local de 4B: pasa al modelo grande local o, con permiso (nivel Red, nunca en modo
  local), a Claude.
Nada de aquí instala dependencias ni ejecuta nada por sí solo.
"""
import hashlib
import tempfile
import shutil
import os
import json
import re
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from core.permissions import EJECUTAR, RED, Request
from core.rag.exclusions import is_link
from core.web.datos import HERRAMIENTA, como_dato
from core.x2 import auditoria_cli
from core.x2.comun import modo, puerta

MAX_SKILL = 200_000
LARGA = 6000                    # caracteres: más que esto no cabe en el contexto del 4B
HERRAMIENTAS_CONOCIDAS = {"python", "bash", "powershell", "read", "write", "web"}
NOMBRE_VALIDO = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
INTERPRETES = {".py": "python", ".sh": "bash", ".ps1": "powershell"}


class ErrorSkill(Exception):
    pass


@dataclass
class Skill:
    nombre: str
    descripcion: str
    carpeta: Path
    herramientas: list = field(default_factory=list)
    instrucciones: str = ""
    hash: str = ""

    @property
    def larga(self) -> bool:
        return len(self.instrucciones) > LARGA


def _lista(valor: str) -> list:
    valor = valor.strip().strip("[]")
    return [p.strip().strip("'\"").lower() for p in re.split(r"[,\s]+", valor) if p.strip()]


def leer_skill(carpeta: Path) -> Skill:
    """Lee SKILL.md: una cabecera `---` con name, description y allowed-tools, y las instrucciones."""
    archivo = Path(carpeta) / "SKILL.md"

    if archivo.is_symlink() or not archivo.is_file() or archivo.stat().st_size > MAX_SKILL:
        raise ErrorSkill("falta SKILL.md, es un enlace o es demasiado grande")

    # El hash se toma antes de leer y se compara después: lo que se enseña es lo que se aprueba.
    antes = hash_de(carpeta)
    texto = archivo.read_text(encoding="utf-8", errors="replace")
    partes = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n?(.*)$", texto, re.S)

    if not partes:
        raise ErrorSkill("SKILL.md no empieza con una cabecera ---")

    campos = {}
    for linea in partes.group(1).splitlines():
        clave, dos, valor = linea.partition(":")
        if dos:
            campos[clave.strip().lower()] = valor.strip()

    nombre = campos.get("name", "")
    if not NOMBRE_VALIDO.match(nombre) or nombre != Path(carpeta).name:
        raise ErrorSkill("el nombre debe ser minúsculas, números y guiones, y coincidir con su carpeta")

    if tiene_enlaces(carpeta):
        raise ErrorSkill("la skill tiene enlaces simbólicos o junctions: no se acepta")

    herramientas = _lista(campos.get("allowed-tools", campos.get("tools", "")))
    if hash_de(carpeta) != antes:
        raise ErrorSkill("la skill cambió mientras la leía")

    return Skill(nombre, campos.get("description", ""), Path(carpeta), herramientas, partes.group(2).strip(),
                 antes)


def tiene_enlaces(carpeta: Path) -> bool:
    """True si hay un enlace simbólico, junction o enlace duro dentro: el hash no vería lo que hay detrás, o el
    archivo es también otro de fuera."""
    for raiz, carpetas, archivos in os.walk(carpeta, followlinks=False):
        for nombre in [*carpetas, *archivos]:
            # is_link mira la marca de Windows: os.path.isjunction no existe antes de Python 3.12.
            ruta = os.path.join(raiz, nombre)
            if is_link(ruta) or (nombre in archivos and os.stat(ruta).st_nlink > 1):
                return True
    return False


def hash_de(carpeta: Path) -> str:
    """Hash de todo el contenido (rutas y bytes): cualquier cambio en la skill cambia el hash."""
    h = hashlib.sha256()
    for ruta in sorted(Path(carpeta).rglob("*")):
        if ruta.is_file() and not ruta.is_symlink():
            nombre, datos = ruta.relative_to(carpeta).as_posix().encode(), ruta.read_bytes()
            h.update(len(nombre).to_bytes(8, "big") + nombre + len(datos).to_bytes(8, "big") + datos)
    return h.hexdigest()


@contextmanager
def copia_aprobada(carpeta: Path, aprobado: str):
    """Una copia privada cuyo hash es el aprobado: lo que corre no cambia aunque cambie la carpeta original."""
    with tempfile.TemporaryDirectory(prefix="asia-aprobado-") as temporal:
        copia = Path(temporal) / Path(carpeta).name
        shutil.copytree(carpeta, copia, symlinks=True)

        if tiene_enlaces(copia) or hash_de(copia) != aprobado:
            raise ErrorSkill("cambió mientras la preparaba")

        yield copia


def listar(raiz: Path) -> tuple:
    """(skills válidas, errores {carpeta: motivo}). Una skill rota no tumba a las demás."""
    skills, errores = [], {}
    for carpeta in sorted(p for p in Path(raiz).glob("*") if p.is_dir()):
        try:
            skills.append(leer_skill(carpeta))
        except (ErrorSkill, OSError) as e:
            errores[carpeta.name] = str(e)
    return skills, errores


class Aprobadas:
    """skills aprobadas por ti: nombre → hash. Un archivo JSON (por defecto data/skills/aprobadas.json)."""

    def __init__(self, ruta: Path):
        self.ruta = Path(ruta)

    def _leer(self) -> dict:
        try:
            datos = json.loads(self.ruta.read_text(encoding="utf-8"))
            return datos if isinstance(datos, dict) else {}
        except (OSError, ValueError):
            return {}

    def nombres(self) -> set:
        """Las que aprobaste alguna vez, con cualquier contenido."""
        return set(self._leer())

    def vigente(self, skill: Skill) -> bool:
        """Aprobada con el contenido de AHORA: el hash se recalcula, no se fía del que tenía el objeto al leerse."""
        if tiene_enlaces(skill.carpeta):
            return False
        aprobado = self._leer().get(skill.nombre)
        return aprobado == skill.hash and aprobado == hash_de(skill.carpeta)

    def aprobar(self, skill: Skill):
        datos = self._leer()
        datos[skill.nombre] = skill.hash
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self.ruta.write_text(json.dumps(datos, indent=1), encoding="utf-8")


def auditar_skill(skill: Skill, settings, engine, ask=None, ya_permitido=False):
    return auditoria_cli.auditar(skill.carpeta, settings, engine, ask, descripcion=skill.descripcion,
                                 ya_permitido=ya_permitido)


def instalar(skill: Skill, aprobadas: Aprobadas, settings, engine, ask=None, auditor=auditar_skill,
             ya_permitido=False) -> str:
    """Audita y, con tu «sí» (después de ver el resultado), aprueba. Devuelve el mensaje para la pantalla."""
    extra = {"ya_permitido": True} if ya_permitido else {}
    informe = auditor(skill, settings, engine, ask, **extra)

    if informe.motivo:
        return f"No instalé «{skill.nombre}»: {informe.motivo}."

    resumen = f"Auditoría de «{skill.nombre}»: {informe.estado}, licencia {informe.licencia}, {len(informe.hallazgos)} hallazgos."
    # El hash va en el objetivo: un «sí en esta sesión» no vale para otro contenido de la misma skill.
    pregunta = Request("skill:" + skill.nombre, "aprobar", f"{skill.nombre}@{skill.hash[:16]}", nivel=EJECUTAR,
                       pregunta=f"¿Apruebo la skill «{skill.nombre}» con el contenido que tiene ahora?",
                       detalle=resumen + "\n" + auditoria_cli.texto_informe(informe)[:1500])
    paso = puerta(settings, engine, pregunta, ask)

    if not paso:
        return f"No aprobé «{skill.nombre}». {resumen}"

    # Se vuelve a leer: si cambió mientras se auditaba o preguntaba, lo que viste no es lo que hay.
    if tiene_enlaces(skill.carpeta) or hash_de(skill.carpeta) != skill.hash:
        return f"No aprobé «{skill.nombre}»: cambió mientras la revisaba. Vuelve a pedirlo."

    aprobadas.aprobar(skill)
    return f"Aprobada «{skill.nombre}». {resumen} Sus scripts seguirán pidiendo tu «sí» uno a uno, en el sandbox."


def instrucciones(skill: Skill, aprobadas: Aprobadas) -> str:
    """Las instrucciones de la skill como DATO. Solo si está aprobada con este contenido."""
    if not aprobadas.vigente(skill):
        raise ErrorSkill(f"«{skill.nombre}» no está aprobada (o cambió desde que la aprobaste)")
    return como_dato(skill.instrucciones, HERRAMIENTA, fuente=f"skill:{skill.nombre}")


def destino_del_modelo(skill: Skill, settings, engine, ask=None, claude_permitido=False) -> str:
    """Qué modelo lee la skill: 'local' si cabe; si es larga, 'grande' (local) o 'claude' solo con permiso de red."""
    if not skill.larga:
        return "local"

    if claude_permitido and modo(settings) != "local":
        paso = puerta(settings, engine, Request("proveedor", "enviar", "claude", nivel=RED, origen="skill",
                                                etiquetas=frozenset({"herramienta"}),   # texto de una skill: no es lo que escribiste
                                                detalle=f"La skill «{skill.nombre}» es larga ({len(skill.instrucciones)} caracteres)."),
                      ask, red=True)
        if paso:
            return "claude"

    return "grande"


def correr_script(skill: Skill, script: str, args, aprobadas: Aprobadas, settings, engine, ask=None, runner=None) -> dict:
    """Corre un script de la skill en el sandbox. Niega: sin aprobar, fuera de scripts/, herramienta no declarada,
    sin runner de sandbox o sin tu «sí». Devuelve {ok, salida|motivo}."""
    def no(motivo):
        return {"ok": False, "motivo": motivo}

    if not aprobadas.vigente(skill):
        return no("la skill no está aprobada con este contenido")

    if ":" in str(script):    # "run.py:otro.py" es un flujo NTFS: el hash no lo ve
        return no("el nombre del script no puede llevar «:»")

    ruta = (skill.carpeta / "scripts" / script)
    try:
        real = ruta.resolve(strict=True)
    except OSError:
        return no("el script no existe")

    if ruta.is_symlink() or (skill.carpeta / "scripts").resolve() not in real.parents:
        return no("el script debe estar dentro de scripts/ de la skill")

    interprete = INTERPRETES.get(real.suffix.lower())
    if not interprete or interprete not in skill.herramientas:
        return no(f"la skill no declara la herramienta «{interprete or real.suffix}» en allowed-tools")

    if runner is None or getattr(runner, "sandbox", False) is not True or getattr(runner, "red", True) is not False:
        return no("no hay sandbox sin red: los scripts de una skill no corren fuera de él")

    comando = f"{interprete} {real.name} " + " ".join(str(a) for a in args)
    paso = puerta(settings, engine, Request("skill:" + skill.nombre, "ejecutar", comando.strip(), nivel=EJECUTAR,
                                            origen="skill", detalle=f"Script de la skill «{skill.nombre}», en el sandbox."), ask)
    if not paso:
        return no(paso.motivo or "sin tu sí")

    # Lo mismo que al aprobar: si cambió mientras preguntaba, lo que aprobaste ya no es lo que correría.
    if not aprobadas.vigente(skill):
        return no("la skill cambió mientras preguntaba")

    try:
        with copia_aprobada(skill.carpeta, skill.hash) as copia:
            salida = runner(interprete, copia / "scripts" / real.relative_to((skill.carpeta / "scripts").resolve()),
                            list(args))
    except (ErrorSkill, OSError) as e:
        return no(str(e))
    return {"ok": True, "salida": como_dato(str(salida)[:20000], HERRAMIENTA, fuente=f"skill:{skill.nombre}/{script}")}

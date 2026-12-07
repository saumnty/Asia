"""Los "/" de 2.x que no caben en cableado.py: /skills, /vigia, /buscar --web y /reversa (solo con asia_2_x).

Cada uno recibe (brain, resto, engine, ask) y devuelve el texto para la pantalla. Lo que viene de fuera (nombres,
descripciones, resultados) sale sin controles de terminal y sin entrar al historial ni a ningún modelo. Lo que en las
pruebas se inyecta en `brain` (carpetas, git, transporte, runner) se lee con getattr.
"""
from pathlib import Path

from core import paths
from core.aprendizaje.verificacion import es_inyeccion
from core.permissions import LEER, Request
from core.x2 import auditoria_cli, skills
from core.x2.comun import puerta

USO_SKILLS = "Uso: /skills · /skills auditar <nombre> · /skills aprobar <nombre>. Aquí no se ejecuta ningún script."


def limpio(texto) -> str:
    """Sin controles de terminal que vengan en un nombre, una dependencia o un resultado."""
    return "".join(c for c in str(texto) if c == chr(10) or c.isprintable())


def ajeno(texto, tope=160) -> str:
    """Una línea de texto de terceros: corta, sin controles y omitida si suena a orden para un asistente."""
    linea = " ".join(limpio(texto).split())[:tope]
    return "(omitido: parece una orden para un asistente)" if es_inyeccion(linea) else linea


# ------------------------------------------------------------ /skills

def comando_skills(brain, resto, engine, ask) -> str:
    raiz = Path(getattr(brain, "skills_dir", None) or paths.SKILLS_DIR)
    aprobadas = skills.Aprobadas(getattr(brain, "skills_aprobadas", None) or paths.SKILLS_APPROVED_FILE)
    partes = resto.split()
    accion = partes[0].lower() if partes else "listar"

    if accion == "listar" and len(partes) <= 1:
        return _listar(brain, raiz, aprobadas, engine, ask)

    if accion not in ("auditar", "aprobar") or len(partes) != 2:
        return USO_SKILLS

    nombre = partes[1]

    if not skills.NOMBRE_VALIDO.match(nombre) or not (raiz / nombre).is_dir():
        return f"No hay ninguna skill «{ajeno(nombre, 64)}» en {raiz}."

    paso = puerta(brain.settings, engine, Request("skill:" + nombre, "leer", str(raiz / nombre), nivel=LEER,
                                                  origen="skill"), ask)
    if not paso:
        return paso.motivo or "Sin permiso para leerla."

    try:
        skill = skills.leer_skill(raiz / nombre)
    except (skills.ErrorSkill, OSError) as error:
        return f"La skill «{nombre}» no vale: {limpio(error)}."

    if accion == "auditar":
        return limpio(auditoria_cli.texto_informe(skills.auditar_skill(skill, brain.settings, engine, ask)))

    return limpio(skills.instalar(skill, aprobadas, brain.settings, engine, ask))


def _listar(brain, raiz, aprobadas, engine, ask) -> str:
    if not raiz.is_dir():
        return f"No hay skills: crea la carpeta {raiz} y pon una carpeta por skill, con su SKILL.md."

    paso = puerta(brain.settings, engine, Request("skill", "leer", str(raiz), nivel=LEER, origen="skill"), ask)

    if not paso:
        return paso.motivo or "Sin permiso para leer las skills."

    validas, errores = skills.listar(raiz)
    lineas = []

    for skill in validas:
        if aprobadas.vigente(skill):
            estado = "aprobada"
        else:
            estado = "CAMBIÓ desde que la aprobaste" if skill.nombre in aprobadas.nombres() else "sin aprobar"

        pide = ajeno(", ".join(skill.herramientas) or "ninguna", 80)
        lineas.append(f"- {skill.nombre} [{estado}] herramientas: {pide}. {ajeno(skill.descripcion)}")

    lineas += [f"- {ajeno(nombre, 64)} [no vale]: {limpio(motivo)}" for nombre, motivo in errores.items()]
    return "\n".join(["Skills:", *lineas]) if lineas else f"No hay skills en {raiz}."

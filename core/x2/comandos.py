"""Los "/" de 2.x que no caben en cableado.py: /skills, /vigia, /buscar --web y /reversa (solo con asia_2_x).

Cada uno recibe (brain, resto, engine, ask) y devuelve el texto para la pantalla. Lo que viene de fuera (nombres,
descripciones, resultados) sale sin controles de terminal y sin entrar al historial ni a ningún modelo. Lo que en las
pruebas se inyecta en `brain` (carpetas, git, transporte, runner) se lee con getattr.
"""
from pathlib import Path

from core import paths
from core.aprendizaje.verificacion import es_inyeccion
from core.permissions import LEER, Request
from core.session import Session
from core.provenance import USUARIO, Fragment
from core.x2 import auditoria_cli, busqueda_web, copia_archivo, reversa, skills, skills_uso, vigia
from core.x2.comun import puerta

USO_SKILLS = ("Uso: /skills · /skills auditar <nombre> · /skills aprobar <nombre> · /skills ver <nombre> · "
              "/skills correr <nombre> <script> [argumentos]. "
              "/skills usar <nombre> <pedido>: el modelo la usa solo con sus herramientas declaradas. Los scripts solo corren en un sandbox.")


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

    if accion in ("correr", "usar"):
        if len(partes) < 3:
            return USO_SKILLS
    elif accion not in ("auditar", "aprobar", "ver") or len(partes) != 2:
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
        informe = skills.auditar_skill(skill, brain.settings, engine, ask, ya_permitido=True)
        return limpio(auditoria_cli.texto_informe(informe))

    if accion == "ver":
        # En pantalla y como dato: no entra al historial ni a ningún modelo.
        try:
            return limpio(skills.instrucciones(skill, aprobadas))
        except skills.ErrorSkill as error:
            return f"No la enseño: {limpio(error)}. /skills aprobar {nombre}"

    if accion == "usar":
        modelo = skills_uso.modelo_de(brain)
        if modelo is None:
            return "El modelo local de skills no está disponible."
        ejecutor = skills_uso.Ejecutor(skill, aprobadas, brain.settings, engine, ask,
                                       salida=getattr(brain, "skills_salida", None), runner=getattr(brain, "runner_skills", None))
        pedido = resto.split(maxsplit=2)[2]
        try:
            return limpio(f"(modelo {getattr(modelo, 'nombre', 'propio')})\n" + skills_uso.usar(skill, pedido, ejecutor, modelo))
        except skills.ErrorSkill as error:
            return f"No la uso: {limpio(error)}. /skills aprobar {nombre}"

    if accion == "correr":
        hecho = skills.correr_script(skill, partes[2], partes[3:], aprobadas, brain.settings, engine, ask,
                                     runner=getattr(brain, "runner_skills", None))
        return limpio(hecho["salida"]) if hecho["ok"] else f"No lo corrí: {limpio(hecho['motivo'])}."

    return limpio(skills.instalar(skill, aprobadas, brain.settings, engine, ask, ya_permitido=True))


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


# ------------------------------------------------------------ /vigia

USO_VIGIA = ("Uso: /vigia · /vigia alta <carpeta de la copia> · /vigia revisar [id] · /vigia resumen [id]. "
             "Nunca aplica ni copia nada.")
SIN_GIT = ('El git real del vigía no está conectado. Para usarlo (descarga de internet, con tu «sí» cada vez): '
           '"vigia": {"git_real": true} en tu config/settings.json.')


def _git_vigia(brain):
    """El git inyectado (pruebas); si no, el real solo si lo pides en tus ajustes. None: sin conectar."""
    if (git := getattr(brain, "git_vigia", None)) is not None:
        return git

    config = brain.settings.get("vigia")

    if not (isinstance(config, dict) and config.get("git_real") is True):
        return None

    from core.x2.git_real import GitReal

    return GitReal()


def _id_de(ruta: Path) -> str:
    nombre = ruta.name[:-4] if ruta.name.lower().endswith(".git") else ruta.name
    limpio_ = "".join(c if c.isascii() and (c.isalnum() or c in "-_") else "-" for c in nombre.lower())
    return limpio_.strip("-_")[:40]


def comando_vigia(brain, resto, engine, ask) -> str:
    base = Path(getattr(brain, "vigia_dir", None) or paths.VIGIA_DIR)
    lista = base / "lista.json" if getattr(brain, "vigia_dir", None) else paths.VIGIA_LIST_FILE
    partes = resto.split(maxsplit=1)
    accion = partes[0].lower() if partes else "lista"
    argumento = partes[1].strip().strip('"') if len(partes) > 1 else ""
    git = _git_vigia(brain)

    def crear(archivos=()):
        return vigia.Vigia(brain.settings, engine, ask, git, base, lista, archivos=archivos,
                           lector_url=copia_archivo.url, lector_commit=copia_archivo.commit,
                           resolver=getattr(brain, "resolver_dns", None))

    if accion == "lista" and not argumento:
        vigilante = crear()
        repos = vigilante.repos()
        aviso = f"Aviso: {limpio(vigilante.error)}.\n" if vigilante.error else ""
        return aviso + ("\n".join(["Repos vigilados:",
                                    *(f"- {i}: {ajeno(d.get('url', ''), 200)}" for i, d in repos.items())])
                        if repos else "El vigía no tiene repos. /vigia alta <carpeta de la copia>")

    if accion == "resumen":
        return _resumen_vigia(base, crear().repos(), argumento)

    if accion not in ("alta", "revisar"):
        return USO_VIGIA

    if git is None:
        return SIN_GIT

    if accion == "alta":
        if not argumento:
            return USO_VIGIA

        ruta = Path(argumento).expanduser()
        ruta = ruta if ruta.is_absolute() else Session.get_user_cwd() / ruta
        paso = puerta(brain.settings, engine, Request("vigia", "leer", str(ruta), nivel=LEER, origen="vigia"), ask)

        if not paso:
            return paso.motivo or "Sin permiso para leer esa copia."

        if not copia_archivo.url(ruta):
            return "Esa carpeta no es una copia git con remoto «origin»."

        id_ = _id_de(ruta)
        hecho = crear([ruta]).alta(id_, ruta, rama=copia_archivo.rama(ruta))
        return (f"Dado de alta «{id_}». Revísalo con /vigia revisar {id_}" if hecho["ok"]
                else f"No lo di de alta: {limpio(hecho['motivo'])}.")

    vigilante = crear()
    ids = [argumento] if argumento else list(vigilante.repos())

    if not ids:
        return f"Aviso: {limpio(vigilante.error)}." if vigilante.error else "El vigía no tiene repos."

    salidas = []

    for id_ in ids:
        resultado = vigilante.revisar(id_)

        if isinstance(resultado, dict):
            salidas.append(f"{ajeno(id_, 41)}: {limpio(resultado['motivo'])}.")
            continue

        texto = limpio(vigia.informe(resultado))
        destino = base / "informes" / f"{id_}.md"
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")
        salidas.append(texto)

    return "\n".join(salidas)


def _resumen_vigia(base: Path, repos: dict, id_: str) -> str:
    """El último informe guardado: sin red ni git."""
    ids = [id_] if id_ else list(repos)
    textos = []

    for uno in ids:
        if uno not in repos or not vigia.ID_VALIDO.match(uno):
            textos.append(f"«{ajeno(uno, 41)}» no está en la lista.")
            continue

        archivo = base / "informes" / f"{uno}.md"
        textos.append(limpio(archivo.read_text(encoding="utf-8", errors="replace")) if archivo.is_file()
                      else f"{uno}: sin revisar todavía (/vigia revisar {uno}).")

    return "\n".join(textos) or "El vigía no tiene repos."


# ------------------------------------------------------------ /buscar --web

USO_BUSCAR_WEB = "Uso: /buscar --web <pregunta>. Busca en la web y dice si lo respaldan al menos 2 sitios distintos."
SIN_MOTORES = ("brave",)          # su clave y su coste no están verificados: fuera salvo en simulado
CLAVE_SIMULADA = "clave-simulada-sin-valor"
MAX_RESULTADOS = 8


def comando_buscar_web(brain, pregunta, engine, ask) -> str:
    from core.gastos.libro import LibroGastos
    from core.web.busqueda import MOTORES_POR_DEFECTO, BuscadorWeb
    from core.web.consulta import preparar_consulta

    if not pregunta:
        return USO_BUSCAR_WEB

    personales = getattr(brain, "personal_data", None)
    salida = preparar_consulta(pregunta, [Fragment(USUARIO, pregunta)],
                               datos_personales=personales() if personales else ())

    if not salida.ok:
        return salida.mensaje

    config = dict(brain.settings.get("aprendizaje") or {})
    transporte = getattr(brain, "transporte_web", None)
    # Brave solo se ensaya: con transporte simulado y aprendizaje.brave_simulado=true. Entonces la clave es de mentira
    # (la de tu entorno ni se lee). Con un transporte real no entra, hasta que verifiques precio y condiciones.
    simulado = config.get("brave_simulado") is True and getattr(transporte, "real", True) is False
    fuera = () if simulado else SIN_MOTORES
    motores = [m for m in config.get("motores", MOTORES_POR_DEFECTO) if str(m).strip().lower() not in fuera]

    if transporte is None:
        from core.web.transporte import Transporte

        transporte = Transporte()

    libro = getattr(brain, "libro_gastos", None) or LibroGastos.desde_config({"gastos": brain.settings.get("gastos")})
    buscador = BuscadorWeb(motores, engine, libro, transporte, config,
                           entorno={"BRAVE_API_KEY": CLAVE_SIMULADA} if simulado else None)
    informe = busqueda_web.buscar(brain.settings, engine, buscador, salida.consulta, ask,
                                  etiquetas=salida.consulta.etiquetas, n=MAX_RESULTADOS)
    return _texto_busqueda(informe)


def _texto_busqueda(informe) -> str:
    if informe.corroborada:
        cabeza = f"Lo mencionan {len(informe.fuentes)} sitios distintos: {', '.join(ajeno(f, 100) for f in informe.fuentes)}."
    else:
        cabeza = f"No corroborado: {limpio(informe.motivo or 'sin resultados').rstrip('.')}."

    lineas = [f"Búsqueda: «{limpio(informe.consulta)}»", cabeza]
    lineas += [f"- {ajeno(r.titulo, 100)} · {ajeno(r.url, 200)}\n  {ajeno(r.resumen, 240)}"
               for r in informe.resultados[:MAX_RESULTADOS]]
    lineas += [f"(sin {nombre}: {limpio(motivo)})" for nombre, motivo in [*informe.negados, *informe.errores]]
    lineas += [limpio(a) for a in informe.avisos]

    if informe.resultados:
        lineas.append("Que varios sitios lo mencionen no prueba que sea cierto: abre las fuentes.")

    return "\n".join(lineas)


# ------------------------------------------------------------ /reversa

USO_REVERSA = ("Uso: /reversa <archivo> [dinamico]. Solo objetivos tuyos o con permiso escrito, anotados en "
               "reversa.objetivos de tu config/settings.json.")


def comando_reversa(brain, resto, engine, ask) -> str:
    dinamico = resto.lower().endswith(" dinamico")
    texto = (resto[:-len(" dinamico")] if dinamico else resto).strip().strip('"')

    if not texto:
        return USO_REVERSA

    ruta = Path(texto).expanduser()
    ruta = ruta if ruta.is_absolute() else Session.get_user_cwd() / ruta
    paso = puerta(brain.settings, engine, Request("laboratorio", "leer", str(ruta), nivel=LEER, origen="laboratorio"),
                  ask)

    if not paso:
        return paso.motivo or "Sin permiso para leer ese archivo."

    if not ruta.is_file() or ruta.is_symlink():
        return "No es un archivo (o es un enlace)."

    # El permiso «documento» exige que el documento exista: una ruta inventada no vale como permiso escrito.
    permiso = reversa.objetivo_autorizado(reversa.clasificar(ruta), brain.settings)

    if permiso.startswith("documento: ") and not Path(permiso[len("documento: "):]).is_file():
        return "No lo analizo: el documento del permiso no existe en la ruta anotada."

    informe = reversa.analizar(ruta, brain.settings, engine, ask, runner=getattr(brain, "runner_reversa", None),
                               dinamico=dinamico)
    salida = limpio(reversa.texto_informe(informe))

    if informe.motivo and informe.permiso:
        salida += "Habría corrido: " + ", ".join(h.nombre for h in reversa.plan(informe.objetivo, dinamico)) + ".\n"

    return salida

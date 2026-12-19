"""/laboratorio artex auditar (detrás de asia_2_x, SIMULADO por defecto): caza los informes HUECOS o ENGAÑOSOS del pentester.

Solo LEE lo que dejó la última tarea (informe, cobertura y trazas) y nunca lanza ni cambia nada allá. El código decide qué hay de
evidencia (una petición con payload y una respuesta capturada); un modelo local solo puede dudar de ello, nunca darlo por bueno;
y un único llamado a /delegar (con el resumen estructurado, jamás el tráfico crudo) da el juicio difícil.
Doble candado, igual que el runbook: asia_2_x Y `"laboratorio_artex_2x": {"real": true}` en tu settings.json; si no, solo imprime
lo que haría. Las claves de nube no pasan por aquí: ni se guardan ni se anotan.
"""
import hashlib
from datetime import datetime
from pathlib import Path

from core import flag_2x
from core.permissions import LEER, RED, Request
from core.x2.comun import FLAG_APAGADO, puerta
from core.x2.lab import auditor_clases, auditor_datos, auditor_cruce, auditor_delegado, auditor_escala, auditor_informe, banco_pruebas, informe

USO = ("Uso: /laboratorio artex auditar [api|carpeta] · lee (solo GET) por la API real de ARTEX (por defecto http://127.0.0.1:8787, token en ARTEX_API_TOKEN) "
       "el informe, la cobertura y las trazas de los workers de la última tarea del pentester, dice si el informe es SÓLIDO, HUECO o PARCIAL y deja las pistas para profundizar en docs/laboratorio/auditoria-*.md.")


def ajustes(brain) -> dict:
    try:
        datos = brain.settings.get("laboratorio_artex_2x")
    except (AttributeError, TypeError, ValueError):
        return {}
    return datos if isinstance(datos, dict) else {}


def modo_real(brain) -> bool:
    return banco_pruebas.modo_real(brain)


def carpeta_datos(brain) -> Path:
    return Path(getattr(brain, "carpeta_datos_auditor", None) or ajustes(brain).get("datos") or auditor_datos.CARPETA_DEFECTO)


def base_api(brain) -> str:
    return str(getattr(brain, "api_auditor", None) or ajustes(brain).get("api") or auditor_datos.API_DEFECTO)


def _fuente(argumento: str) -> str:
    texto = (argumento or "").strip().lower()
    return "carpeta" if texto == "carpeta" else "api"


def simulacion(brain, fuente: str) -> str:
    donde = carpeta_datos(brain) if fuente == "carpeta" else base_api(brain)
    return "\n".join([
        "SIMULADO (no leí ni mandé nada). Haría esto, en este orden:",
        f"  1. Leer, solo lectura, la última tarea del pentester ({'carpeta ' if fuente == 'carpeta' else 'API local '}{donde}): informe, cobertura y trazas.",
        "  2. Primera pasada local: por cada clase que el informe dice haber cubierto (SQLi, IDOR, auth/sesiones, XSS, config Spring), buscar en las trazas "
        "una petición con payload y su respuesta; lo afirmado sin eso queda «sin evidencia».",
        "  3. Un solo llamado al delegado (Claude Code, tu plan) con el resumen estructurado, nunca el tráfico crudo, tras tu «sí».",
        "  4. Veredicto SÓLIDO / HUECO / PARCIAL, huecos, pistas para pegar en el agente principal y el informe en docs/laboratorio/auditoria-*.md.",
        "Para que corra de verdad: asia_2_x y \"laboratorio_artex_2x\": {\"real\": true} en tu settings.json.",
    ])


def leer(brain, engine, ask, fuente: str):
    """(Entrega, motivo de fallo). Pide permiso de lectura al motor (la API local es red: pregunta)."""
    if fuente == "api":
        base = base_api(brain)
        if not auditor_datos.url_api_valida(base):
            return None, "Solo leo la API en http://localhost o http://127.0.0.1 con puerto."
        paso = puerta(brain.settings, engine, Request("laboratorio", "leer", base, nivel=RED, origen="laboratorio-auditor",
                                                      detalle="Leo (solo GET) el informe, la cobertura y el tráfico de la última tarea del pentester, en tu máquina."), ask)
        if not paso:
            return None, paso.motivo or "Sin permiso para leer la API local."
        return auditor_datos.leer_api(base, getattr(brain, "http_auditor", None)), None
    carpeta = carpeta_datos(brain)
    raiz = Path(getattr(brain, "raiz_lab_auditor", None) or auditor_datos.RAIZ_LAB)
    motivo = auditor_datos.carpeta_valida(carpeta, raiz)
    if motivo:
        return None, motivo
    paso = puerta(brain.settings, engine, Request("laboratorio", "leer", str(carpeta), nivel=LEER, origen="laboratorio-auditor",
                                                  detalle="Leo (solo lectura) los datos de la última tarea del pentester."), ask)
    if not paso:
        return None, paso.motivo or "Sin permiso para leer la carpeta de datos."
    return auditor_datos.leer_carpeta(carpeta, raiz), None


def resumen_lectura(ent) -> str:
    return (f"Leí {ent.origen}: informe {len(ent.informe)} caracteres, {len(ent.cobertura)} entradas de cobertura, {len(ent.trazas)} trazas"
            + (f", {len(ent.hallazgos)} hallazgos registrados" if ent.origen.startswith("API") else "") + "."
            + "".join(f"\n  · {informe.seguro(a, 200)}" for a in ent.avisos))


MODELO_LOCAL = "qwen3-ctx16k"
TOKENS_LOCAL = 120


def chat_local(brain):
    """(chat, aviso). `brain.chat_auditor` se inyecta en las pruebas; si no, el modelo local de ajustes (qwen3-ctx16k) si está instalado.
    Sin él, la pasada la hace solo el código (que es la que decide)."""
    inyectado = getattr(brain, "chat_auditor", None)
    if inyectado is not None:
        return inyectado, ""
    nombre = str(ajustes(brain).get("modelo_local") or MODELO_LOCAL)
    from core.x2.lab import redactor
    if not redactor.instalado(nombre, brain):
        return None, f"El modelo local {nombre} no está instalado: la primera pasada la hace solo el código (crea el modelo con docs/laboratorio/ARTEX_RUNBOOK.md)."
    from core.maraton.modelo import ChatLocal, ModeloNoLocal
    try:
        return ChatLocal(brain.settings, modelo=nombre, max_tokens=TOKENS_LOCAL), ""
    except ModeloNoLocal as error:
        return None, str(error)


def tabla(resultados: dict) -> str:
    L = ["Clase de prueba · lo que el informe dice · evidencia en las trazas"]
    for r in resultados.values():
        dice = "dice haberla cubierto" if r.afirmada else "reconoce no haberla probado" if r.reconoce else "no la menciona"
        L.append(f"  · {r.nombre}: {dice} · evidencia {r.evidencia} ({r.n} peticiones, {r.n_respuesta} con respuesta) → {r.estado}"
                 + (" · ENGAÑOSO: dice que no hay nada sin haberla probado" if r.engana else "")
                 + (f" · modelo local: {r.modelo}" if r.modelo else ""))
    return "\n".join(L)


def primera_pasada(brain, ent):
    resultados = auditor_clases.analizar(ent.informe, ent.cobertura, ent.trazas)
    chat, aviso = chat_local(brain)
    avisos = [aviso] if aviso else []
    if chat is not None:
        avisos += auditor_clases.pasada_local(resultados, chat)
    return resultados, avisos


def analizar_artex(brain, engine, ask, fuente: str = "api"):
    """(entrega, resultados, avisos, motivo): lee lo de ARTEX (con permiso) y hace la primera pasada. `motivo` no vacío = no hay nada que auditar
    (la entrega puede venir con sus avisos). Lo usan /laboratorio artex auditar y /laboratorio revisar."""
    ent, motivo = leer(brain, engine, ask, fuente)
    if motivo:
        return None, None, [], motivo
    if not ent.informe.strip():
        return ent, None, [], resumen_lectura(ent) + "\nSin informe no hay nada que auditar: termina una tarea y reintenta."
    resultados, avisos = primera_pasada(brain, ent)
    return ent, resultados, avisos, None


def auditar(brain, argumento, engine, ask) -> str:
    if not flag_2x.activo(brain.settings):
        return FLAG_APAGADO
    fuente = _fuente(argumento)
    if not modo_real(brain):
        return simulacion(brain, fuente)
    ent, resultados, avisos, motivo = analizar_artex(brain, engine, ask, fuente)
    if motivo:
        return motivo
    resumen = auditor_delegado.resumen_estructurado(resultados, ent.cobertura)
    cruces, aviso_cruce = cruce_fuente(brain, engine, ask, resultados)
    j, aviso = auditor_delegado.pedir(brain, engine, ask, resumen)
    return cerrar(brain, engine, ask, ent, resultados, j, [*avisos, *([aviso] if aviso else []), *([aviso_cruce] if aviso_cruce else [])],
                  resumen, cruces=cruces)


def cruce_fuente(brain, engine, ask, resultados):
    """(cruces, aviso): compara con un informe `fuente-*.md` del mismo proyecto si existe en docs/laboratorio/. Solo lo lee."""
    from core.x2.lab import comando
    carpeta = comando.carpeta_informes(brain)
    ruta = auditor_cruce.buscar(brain, carpeta)
    if ruta is None:
        return [], "Sin cruce con el código: no hay un informe fuente-*.md de este proyecto en docs/laboratorio/ (se crea con /laboratorio fuente <carpeta>)."
    paso = puerta(brain.settings, engine, Request("laboratorio", "leer", str(ruta), nivel=LEER, origen="laboratorio-auditor",
                                                  detalle="Leo el informe del código fuente para cruzarlo con lo que dijo el pentester."), ask)
    if not paso:
        return [], paso.motivo or "Sin permiso para leer el informe del código: no hice el cruce."
    try:
        with open(ruta, "rb") as f:
            texto = f.read(auditor_cruce.MAX_INFORME).decode("utf-8", "replace")
    except OSError as error:
        return [], f"No pude leer el informe del código ({type(error).__name__}): no hice el cruce."
    return auditor_cruce.cruzar(resultados, texto), f"Cruce con {informe.seguro(ruta.name, 80)} (solo lectura)."


def cerrar(brain, engine, ask, ent, resultados, juicio, avisos, resumen="", ahora=None, cruces=()):
    """Veredicto, huecos, pistas y el informe guardado."""
    ahora = ahora or datetime.now()
    codigo, motivos = auditor_informe.veredicto_codigo(resultados, ent.trazas, cruces)
    final = auditor_informe.combinar(codigo, juicio)
    lista = auditor_informe.pistas(resultados, juicio)
    sha = hashlib.sha256(resumen.encode()).hexdigest() if juicio else ""
    ronda = auditor_escala.registrar_ronda(brain, final, ahora, ent.tarea)
    escalacion = auditor_escala.texto(auditor_escala.plan(brain, resultados, ronda))
    cuerpo = auditor_informe.texto_informe(ent, resultados, codigo, motivos, juicio, final, lista, ahora, envio_sha=sha,
                                         arriba=auditor_cruce.destacado(list(cruces)), extras=[*([auditor_informe.seccion_cruce(list(cruces))] if cruces else []), ["## Escalación", "", *[f"- {l.strip()}" for l in escalacion]]])
    ruta, fallo = auditor_informe.guardar(brain, engine, ask, cuerpo, ent.tarea, ahora)
    huecos = auditor_informe.huecos_lista(resultados)
    L = [resumen_lectura(ent), "", *auditor_cruce.destacado_texto(list(cruces)), f"VEREDICTO: {final}" + ("" if juicio else " (provisional: sin la segunda opinión del delegado)")]
    L += [f"  · {m}" for m in motivos]
    if juicio:
        L.append(f"  · Delegado: {juicio.get('veredicto') or '(sin veredicto)'} · {juicio.get('razon', '')}")
    L += ["", tabla(resultados), "", "Huecos:"] + ([f"  · {r.nombre}: {por}" for r, por in huecos] or ["  · (ninguno)"])
    L += ["", "Pistas para pegar en el agente principal de ARTEX y volver a correr:", auditor_informe.bloque_pegar(lista), ""]
    L += [*escalacion, "", *avisos, f"Informe: {ruta}" if ruta else fallo]
    return "\n".join(L)

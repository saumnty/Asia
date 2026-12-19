"""/laboratorio artex auditar (detrás de asia_2_x, SIMULADO por defecto): caza los informes HUECOS o ENGAÑOSOS del pentester.

Solo LEE lo que dejó la última tarea (informe, cobertura y trazas) y nunca lanza ni cambia nada allá. El código decide qué hay de
evidencia (una petición con payload y una respuesta capturada); un modelo local solo puede dudar de ello, nunca darlo por bueno;
y un único llamado a /delegar (con el resumen estructurado, jamás el tráfico crudo) da el juicio difícil.
Doble candado, igual que el runbook: asia_2_x Y `"laboratorio_artex_2x": {"real": true}` en tu settings.json; si no, solo imprime
lo que haría. Las claves de nube no pasan por aquí: ni se guardan ni se anotan.
"""
from pathlib import Path

from core import flag_2x
from core.permissions import LEER, RED, Request
from core.x2.comun import FLAG_APAGADO, puerta
from core.x2.lab import auditor_datos, banco_pruebas, informe

USO = ("Uso: /laboratorio artex auditar [carpeta|api] · lee (solo lectura) el informe, la cobertura y las trazas de la última tarea "
       "del pentester, dice si el informe es SÓLIDO, HUECO o PARCIAL y deja las pistas para profundizar en docs/laboratorio/auditoria-*.md.")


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
    return "api" if texto == "api" else "carpeta"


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
    return (f"Leí {ent.origen}: informe {len(ent.informe)} caracteres, {len(ent.cobertura)} entradas de cobertura, {len(ent.trazas)} trazas."
            + "".join(f"\n  · {informe.seguro(a, 200)}" for a in ent.avisos))


def auditar(brain, argumento, engine, ask) -> str:
    if not flag_2x.activo(brain.settings):
        return FLAG_APAGADO
    fuente = _fuente(argumento)
    if not modo_real(brain):
        return simulacion(brain, fuente)
    ent, motivo = leer(brain, engine, ask, fuente)
    if motivo:
        return motivo
    if not ent.informe.strip():
        return resumen_lectura(ent) + "\nSin informe no hay nada que auditar: termina una tarea y reintenta."
    return resumen_lectura(ent)

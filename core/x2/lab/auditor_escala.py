"""Auditor · escalación: cuándo un hueco ya no lo resuelve el cerebro local del pentester y conviene uno de nube.

Asia NO cambia el cerebro del pentester ni guarda claves de nube: solo marca en el informe «requiere cerebro de nube para X» y te dice
que cambies tú, a mano, el perfil LLM de esa herramienta. Cuenta las rondas auditoría→pistas→nueva tarea por proyecto (ajuste
`proyecto`, por defecto «camelot») en data/laboratorio/artex_auditorias.json (protegido). Un veredicto SÓLIDO reinicia la cuenta.
"""
import json
from datetime import datetime

from core.x2.lab import auditor_clases as ac, banco_pruebas

RONDAS_DEFECTO = 3                         # recomendado 2-3 (decisión tuya en FALTA_SANTIAGO.md)
CLASES_NUBE_DEFECTO = ()                   # ninguna hasta que tú decidas (FALTA_SANTIAGO.md); se fija con "escalar_clases": ["sqli", ...]
NOMBRE_ESTADO = "artex_auditorias.json"


def _cfg(brain) -> dict:
    try:
        datos = brain.settings.get("laboratorio_artex_2x")
    except (AttributeError, TypeError, ValueError):
        return {}
    return datos if isinstance(datos, dict) else {}


def proyecto(brain) -> str:
    return "".join(c for c in str(_cfg(brain).get("proyecto") or "camelot").lower() if c.isalnum() or c in "-_")[:40] or "camelot"


def tope_rondas(brain) -> int:
    try:
        return min(max(int(_cfg(brain).get("rondas_max", RONDAS_DEFECTO)), 1), 10)
    except (TypeError, ValueError):
        return RONDAS_DEFECTO


def clases_nube(brain) -> tuple:
    lista = _cfg(brain).get("escalar_clases")
    if not isinstance(lista, list):
        return CLASES_NUBE_DEFECTO
    return tuple(c for c in (str(x).strip().lower() for x in lista) if c in ac.CLASES)


def _ruta(brain):
    return banco_pruebas.carpeta_estado(brain) / NOMBRE_ESTADO


def _leer(brain) -> dict:
    try:
        datos = json.loads(_ruta(brain).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return datos if isinstance(datos, dict) else {}


def registrar_ronda(brain, final: str, ahora=None, tarea: str = "") -> int:
    """Suma la ronda de esta auditoría (o reinicia si el informe quedó SÓLIDO) y devuelve el número de ronda."""
    datos = _leer(brain)
    clave = proyecto(brain)
    if final == "SÓLIDO":
        datos.pop(clave, None)
        ronda = 1
    else:
        anterior = datos.get(clave) if isinstance(datos.get(clave), dict) else {}
        previa = anterior.get("rondas", 0)
        previa = previa if isinstance(previa, int) and 0 <= previa < 1000 else 0
        # Re-auditar la MISMA tarea no es otra ronda: solo cuenta cuando el pentester corrió una nueva.
        ronda = previa if (tarea and anterior.get("tarea") == tarea and previa) else previa + 1
        datos[clave] = {"rondas": ronda, "tarea": str(tarea)[:60], "fecha": (ahora or datetime.now()).strftime("%Y-%m-%d")}
    try:
        _ruta(brain).parent.mkdir(parents=True, exist_ok=True)
        _ruta(brain).write_text(json.dumps(datos), encoding="utf-8")
    except OSError:
        pass
    return ronda


def plan(brain, resultados: dict, ronda: int) -> dict:
    """{'ronda','tope','nube':[clases],'bloqueadas':[clases],'local':[clases]} para las clases con hueco."""
    tope = tope_rondas(brain)
    permitidas = clases_nube(brain)
    huecos = [r.clase for r in resultados.values() if r.es_hueco]
    if ronda < tope:
        return {"ronda": ronda, "tope": tope, "nube": [], "bloqueadas": [], "local": huecos}
    return {"ronda": ronda, "tope": tope, "nube": [c for c in huecos if c in permitidas],
            "bloqueadas": [c for c in huecos if c not in permitidas], "local": []}


def texto(p: dict) -> list:
    """Líneas del informe y de la respuesta."""
    N = ac.NOMBRES
    if not (p["nube"] or p["bloqueadas"] or p["local"]):
        return [f"Escalación: sin huecos que escalar (ronda {p['ronda']} de {p['tope']})."]
    L = [f"Escalación: ronda {p['ronda']} de {p['tope']} antes de pasar a la nube."]
    if p["local"]:
        L.append("  · Aún no toca nube: pega las pistas en el agente principal, vuelve a correr y audita de nuevo. Pendientes: "
                 + ", ".join(N[c] for c in p["local"]) + ".")
    for c in p["nube"]:
        L.append(f"  · requiere cerebro de nube para {N[c]}")
    for c in p["bloqueadas"]:
        L.append(f"  · {N[c]}: sigue con hueco, pero tus ajustes (escalar_clases) no permiten pasarla a la nube: se queda a mano o con el modelo local.")
    if p["nube"]:
        L += ["  · Qué hacer (a mano; Asia no cambia el cerebro del pentester ni guarda claves): en la IU del pentester, Settings → LLM, "
              "cambia el perfil activo a Claude o Gemini solo para lanzar esa clase, vuelve a correr con las pistas, audita otra vez "
              "y después regresa al perfil local. La clave se pone allí, nunca en Asia."]
    return L

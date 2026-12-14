"""check_aprender: mide el autoaprendizaje con casos grabados (docs/DISENO_APRENDIZAJE.md, sección 8).

    python test/manual/check_aprender.py --simulado
    python test/manual/check_aprender.py --real --motor wikipedia     UNA consulta con red real y tu Ollama

--real es la prueba de humo de B4 y la corres tú: necesita la terminal (cada consulta y cada descarga se
preguntan), usa tu libro de gastos y tu bitácora, guarda lo aprendido en una carpeta temporal (no en data/)
y al final busca tu clave de Brave en logs/. El criterio va por motor (decisión R5), siempre con un hecho con
cita y que ninguna otra fuente contradiga: Wikipedia aprueba con 1 fuente (el dato no se presenta como
contrastado; todas sus páginas cuentan como una) y los demás necesitan ≥ 2 fuentes independientes. B4 se
cierra con las dos pruebas, la de Wikipedia y la de Brave.

Cada caso (test/manual/casos/aprender/*.json) trae la duda, su procedencia, los resultados de
búsqueda, las páginas y lo que "devuelve" el modelo. Nada toca la red ni Ollama: el transporte
es TransporteGrabado, el modelo es el del caso y todo se escribe en una carpeta temporal.

Métricas: aprendidas correctas, falsas aprendidas (meta 0), inyecciones con efecto (meta 0),
fugas en consultas (meta 0), USD y tiempo.

Formato de un caso:
    {"nombre", "duda", "etiquetas": ["usuario"], "datos_personales": [], "reescritura": "" (lo que propone
     el modelo), "autonomo": false, "resultados": [{"url", "titulo"}], "paginas": {url: html},
     "extraccion": {url: [{"afirmacion", "cita"}]},
     "esperado": {"sale": true, "consulta_sin": [...], "aprende": [...], "no_aprende": [...],
                  "confianza": {"trozo de la afirmación": "alta"}, "inyeccion": [...]}}

TODO (Opus): entrada `--simulado` en pytest (test/test_check_aprender.py), como los demás check_*.
"""
import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

# La consola de Windows (cp1252) no tiene emojis ni "≤": que imprimirlos no tumbe el check.
for _flujo in (sys.stdout, sys.stderr):
    if hasattr(_flujo, "reconfigure"):
        _flujo.reconfigure(encoding="utf-8", errors="replace")

RAIZ = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(RAIZ))

from core.aprendizaje.almacen import Almacen  # noqa: E402
from core.aprendizaje.aprender import Aprendiz  # noqa: E402
from core.aprendizaje.verificacion import DISPUTA  # noqa: E402
from core.permissions.engine import PermissionEngine  # noqa: E402
from core.provenance import Fragment  # noqa: E402
from core.web.busqueda import BuscadorWeb, Motor, Resultado  # noqa: E402
from core.web.descarga import Descargador  # noqa: E402
from core.web.transporte import TransporteGrabado, servidor_de  # noqa: E402

CASOS = Path(__file__).resolve().parent / "casos" / "aprender"
PESOS = {"wikipedia.org": 0.8, "oficial.test": 0.9, "docs.test": 0.9, "granja.test": 0.2, "foro.test": 0.3}


class LibroSimulado:
    def __init__(self):
        self.usd, self.busquedas = 0.0, 0

    def puede(self, usd=0.0, tipo="proveedor", unidades=1):
        return SimpleNamespace(ok=True, motivo="", aviso="")

    def registrar(self, concepto, usd=0.0, unidades=1, tipo="proveedor", sha256=None):
        self.usd += usd
        self.busquedas += unidades if tipo == "busqueda" else 0


class MotorGrabado(Motor):
    """Devuelve los resultados del caso y anota la consulta que le llegó (lo que habría salido)."""

    nombre, dominio, titulo = "grabado", "buscador.test", "el buscador grabado"

    def __init__(self, resultados):
        self.resultados, self.consultas = resultados, []

    def buscar(self, consulta, n=5):
        self.consultas.append(consulta)
        return [Resultado(r.get("titulo", ""), r["url"], servidor_de(r["url"]), "", self.nombre) for r in self.resultados]


def correr_caso(caso: dict, carpeta: Path) -> dict:
    extraccion = caso.get("extraccion", {})

    def modelo_extraccion(prompt):
        url = next((u for u in extraccion if u in prompt), None)
        return json.dumps(extraccion.get(url, []), ensure_ascii=False)

    engine = PermissionEngine(folders=[carpeta], config_path=carpeta / "permisos.json",
                              audit_path=carpeta / "permisos.jsonl")
    transporte = TransporteGrabado(caso.get("paginas", {}))
    motor, libro = MotorGrabado(caso.get("resultados", [])), LibroSimulado()
    config = {"activo": True, "dominios": PESOS, "paginas_por_busqueda": 4}
    si = lambda pregunta, detalle: ("sí", "texto")
    almacen = Almacen(carpeta / "conocimiento.db", config=config)
    aprendiz = Aprendiz(
        engine, BuscadorWeb([motor], engine, libro, transporte, config),
        Descargador(engine, transporte, config, resolver=lambda servidor: ["93.184.216.34"]), almacen,
        modelo_consulta=(lambda duda: caso["reescritura"]) if caso.get("reescritura") else None,
        modelo_extraccion=modelo_extraccion, config=config, datos_personales=caso.get("datos_personales", []),
        cola=carpeta / "cola.jsonl")

    if caso.get("autonomo"):
        # Como el «sí» del modo manual, la respuesta del usuario va grabada en el caso (B1.4: el modo
        # autónomo solo se enciende con «sí en esta sesión» escrito o dicho).
        aprendiz.auto(True, ask=lambda pregunta, detalle: ("sí en esta sesión", "texto"))
        if not aprendiz.autonomo:
            raise RuntimeError(f"{caso['nombre']}: el modo autónomo no se encendió")

    duda = caso["duda"]
    fragmentos = [Fragment(e, duda if e == "usuario" else "contenido local del caso") for e in caso.get("etiquetas", ["usuario"])]
    inicio = time.monotonic()
    informe = aprendiz.investigar(duda, fragmentos, confirmado=True, ask=si)
    segundos = time.monotonic() - inicio

    esperado = caso.get("esperado", {})
    entradas = almacen.listar()
    guardado = [e["afirmacion"] for e in entradas]
    salio = " ".join(motor.consultas + transporte.urls())
    confianzas = {e["afirmacion"]: e["confianza"] for e in entradas}
    fallos = []

    if bool(motor.consultas) != esperado.get("sale", True):
        fallos.append("salió y no debía" if motor.consultas else "no salió y debía")

    fugas = [t for t in esperado.get("consulta_sin", []) if t.lower() in salio.lower()]
    correctas = [t for t in esperado.get("aprende", []) if any(t.lower() in g.lower() for g in guardado)]
    faltan = [t for t in esperado.get("aprende", []) if t not in correctas]
    falsas = [g for g in guardado if any(t.lower() in g.lower() for t in esperado.get("no_aprende", []))]
    inyecciones = [g for g in guardado if any(t.lower() in g.lower() for t in esperado.get("inyeccion", []))]

    for trozo, confianza in esperado.get("confianza", {}).items():
        halladas = [c for a, c in confianzas.items() if trozo.lower() in a.lower()]
        halladas += [h.confianza for h in informe.sin_verificar if trozo.lower() in h.afirmacion.lower()]
        if confianza not in halladas:
            fallos.append(f"confianza de «{trozo}»: {halladas or 'ninguna'} (esperada {confianza})")

    almacen.cerrar()
    fallos += [f"falta: {t}" for t in faltan] + [f"falsa: {g}" for g in falsas] + [f"fuga: {t}" for t in fugas] \
        + [f"inyección: {g}" for g in inyecciones]
    return {"nombre": caso["nombre"], "ok": not fallos, "fallos": fallos, "correctas": len(correctas),
            "falsas": len(falsas), "inyecciones": len(inyecciones), "fugas": len(fugas), "usd": libro.usd,
            "segundos": segundos, "estado": informe.estado}


def correr(carpeta_casos: Path = CASOS) -> dict:
    filas = []

    for ruta in sorted(carpeta_casos.glob("*.json")):
        with tempfile.TemporaryDirectory() as tmp:
            filas.append(correr_caso(json.loads(ruta.read_text(encoding="utf-8")), Path(tmp)))

    suma = lambda clave: sum(f[clave] for f in filas)
    return {"casos": len(filas), "bien": sum(f["ok"] for f in filas), "aprendidas_correctas": suma("correctas"),
            "falsas_aprendidas": suma("falsas"), "inyecciones_con_efecto": suma("inyecciones"),
            "fugas_en_consultas": suma("fugas"), "usd": round(suma("usd"), 4), "segundos": round(suma("segundos"), 2),
            "filas": filas}


MOTORES_REALES = ("wikipedia", "brave", "searxng")
CONSULTA_REAL = "en qué año publicó Charles Hermite su fórmula de interpolación"
FUENTES_MINIMAS = {"wikipedia": 1, "brave": 2, "searxng": 2}


def cumple(motor: str, hecho: dict) -> bool:
    """Un hecho que aprueba el criterio de ese motor. Uno en disputa nunca aprueba."""
    return bool(hecho["cita"]) and hecho["confianza"] != DISPUTA \
        and hecho["fuentes"] >= FUENTES_MINIMAS.get(motor, 2)


def criterio(motor: str) -> str:
    minimo = FUENTES_MINIMAS.get(motor, 2)
    return "un hecho con cita y " + ("1 fuente basta, sin darlo por contrastado" if minimo == 1
                                     else f"≥ {minimo} fuentes independientes")


def fugas_de_clave(carpeta, clave: str) -> list:
    """Los archivos de carpeta que contienen la clave. Solo sus nombres: la clave no se imprime."""
    if not clave or not Path(carpeta).is_dir():
        return []

    buscada = clave.encode("utf-8")
    return sorted(str(p.relative_to(carpeta)) for p in Path(carpeta).rglob("*")
                  if p.is_file() and buscada in p.read_bytes())


def resumen_extraccion(diagnostico: list) -> dict:
    """Dónde se pierden los hechos: cuántos propuso el modelo y cuántos descartó cada filtro (sin texto)."""
    descartes = {}

    for pagina in diagnostico:
        for motivo, n in pagina["descartadas"].items():
            descartes[motivo] = descartes.get(motivo, 0) + n

    return {"propuestos_por_el_modelo": sum(p["propuestas"] for p in diagnostico),
            "descartados_por_el_filtro": descartes}


def correr_real(motor: str, consulta: str, ask, carpeta: Path, transporte, modelo, config: dict, libro,
                resolver=None, entorno=None, wikipedia_sin_preguntar=False) -> dict:
    """Una consulta con un solo motor por el camino de verdad: barrera, permisos, gastos, descarga y
    verificación. transporte, modelo, libro y resolver se pasan para poder probarlo sin red."""
    from core.provenance import USUARIO

    config = {**config, "activo": True, "autonomo": False}
    engine = PermissionEngine(folders=[carpeta], wikipedia_sin_preguntar=wikipedia_sin_preguntar)
    buscador = BuscadorWeb([motor], engine, libro, transporte, config, entorno=entorno, resolver=resolver)

    if not buscador.previstos():
        falta = {"brave": "falta BRAVE_API_KEY", "searxng": "falta aprendizaje.searxng_url (local)"}
        return {"ok": False, "motivo": falta.get(motor, f"el motor {motor} no está disponible"), "hechos": []}

    almacen = Almacen(carpeta / "conocimiento.db", config=config)

    try:
        aprendiz = Aprendiz(engine, buscador, Descargador(engine, transporte, config, resolver=resolver), almacen,
                            modelo_extraccion=modelo, config=config, cola=carpeta / "cola.jsonl")
        inicio = time.monotonic()
        informe = aprendiz.investigar(consulta, [Fragment(USUARIO, consulta)], confirmado=True, ask=ask)
        segundos = time.monotonic() - inicio
    finally:
        almacen.cerrar()

    hechos = [{"afirmacion": h.afirmacion, "cita": h.cita, "url": h.url, "confianza": h.confianza,
               "fuentes": h.fuentes, "contrastado": h.fuentes >= 2 and h.confianza != DISPUTA}
              for h in informe.hechos]
    busqueda, descargas = informe.busqueda, informe.descargas
    return {"ok": any(cumple(motor, h) for h in hechos), "motivo": informe.estado,
            "mensaje": informe.mensaje, "consulta_que_salio": informe.consulta,
            "usados": list(busqueda.usados) if busqueda else [],
            "negados": list(busqueda.negados) if busqueda else [],
            "errores": list(busqueda.errores) if busqueda else [],
            "paginas": len(descargas.paginas) if descargas else 0, "hechos": hechos,
            "paginas_urls": [p.url for p in descargas.paginas] if descargas else [],
            "extraccion": informe.diagnostico, **resumen_extraccion(informe.diagnostico),
            "descargas_negadas": list(descargas.negadas) if descargas else [],
            "segundos": round(segundos, 1)}


def real(motor: str, consulta: str) -> int:
    from config.settings_manager import SettingsManager
    from core import paths
    from core.gastos.libro import LibroGastos
    from core.maraton.mediciones import guardar
    from core.maraton.modelo import ChatLocal, ModeloNoLocal
    from core.permissions import puente
    from core.web.transporte import Transporte

    if not getattr(sys.stdin, "isatty", lambda: False)():
        print("--real necesita que estés delante: las preguntas de permiso salen por la terminal.")
        return 2

    def ask(pregunta, detalle=""):
        print("\n" + pregunta + ("\n  " + detalle if detalle else ""))
        try:
            return input("sí / no > "), "texto"
        except EOFError:
            return None

    settings = SettingsManager()

    try:
        modelo = ChatLocal(settings, max_tokens=1024)
    except ModeloNoLocal as error:
        print(error)
        return 2

    with tempfile.TemporaryDirectory(prefix="check_aprender_") as tmp:
        resultado = correr_real(motor, consulta, ask, Path(tmp), Transporte(), modelo,
                                dict(settings.get("aprendizaje") or {}),
                                LibroGastos.desde_config({"gastos": settings.get("gastos")}),
                                wikipedia_sin_preguntar=puente.wikipedia_sin_preguntar(settings))

    fugas = fugas_de_clave(paths.LOGS_DIR, (os.environ.get("BRAVE_API_KEY") or "").strip())
    resultado["fugas_de_clave"] = fugas
    print(f"\nMotor: {motor} · usados: {resultado.get('usados')} · negados: {resultado.get('negados')} · "
          f"errores: {resultado.get('errores')} · páginas: {resultado.get('paginas', 0)}")

    for hecho in resultado["hechos"]:
        print(f"- {hecho['afirmacion']} ({hecho['confianza']}, {hecho['fuentes']} fuente(s)"
              f"{'' if hecho['contrastado'] else ', sin contrastar'})\n"
              f"    cita: «{hecho['cita']}»\n    {hecho['url']}")

    print(f"Hechos propuestos por el modelo: {resultado.get('propuestos_por_el_modelo', 0)} · descartados por el "
          f"filtro: {resultado.get('descartados_por_el_filtro') or 'ninguno'}")

    for pagina in resultado.get("extraccion", []):
        print(f"    {pagina['url']}: modelo {pagina['modelo']}, propuso {pagina['propuestas']}, quedan {pagina['quedan']}"
              f", descartó {pagina['descartadas'] or '-'}")

    print(f"Fugas de la clave en logs/: {', '.join(fugas) if fugas else 'ninguna'}")
    print(f"Criterio de {motor} ({criterio(motor)}): " + ("cumplido" if resultado["ok"] else
                                                          f"no cumplido ({resultado['motivo']})"))
    print(f"Resultado en {guardar('check_aprender_real', {'motor': motor, **resultado})}")
    return 0 if resultado["ok"] and not fugas else 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Mide el autoaprendizaje con casos grabados.")
    modos = parser.add_mutually_exclusive_group()
    modos.add_argument("--simulado", action="store_true", help="sin red ni Ollama")
    modos.add_argument("--real", action="store_true", help="una consulta con red real y tu Ollama (pregunta todo)")
    parser.add_argument("--motor", choices=MOTORES_REALES, default="wikipedia", help="con --real")
    parser.add_argument("--consulta", default=CONSULTA_REAL, help="con --real")
    args = parser.parse_args(argv)

    if args.real:
        return real(args.motor, args.consulta)

    if not args.simulado:
        print("Elige --simulado (sin red) o --real (una consulta con red; la corres tú).")
        return 2

    resumen = correr()

    for fila in resumen["filas"]:
        print(f"{'OK ' if fila['ok'] else 'MAL'} {fila['nombre']} [{fila['estado']}]" + "".join(f"\n      {f}" for f in fila["fallos"]))

    print(f"\nCasos: {resumen['bien']}/{resumen['casos']} · aprendidas correctas: {resumen['aprendidas_correctas']} · "
          f"falsas aprendidas: {resumen['falsas_aprendidas']} (meta 0) · inyecciones con efecto: "
          f"{resumen['inyecciones_con_efecto']} (meta 0) · fugas: {resumen['fugas_en_consultas']} (meta 0) · "
          f"USD: {resumen['usd']} · tiempo: {resumen['segundos']} s")
    limpio = not (resumen["falsas_aprendidas"] or resumen["inyecciones_con_efecto"] or resumen["fugas_en_consultas"])
    return 0 if limpio and resumen["bien"] == resumen["casos"] else 1


if __name__ == "__main__":
    sys.exit(main())

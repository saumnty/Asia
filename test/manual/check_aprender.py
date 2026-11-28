"""check_aprender: mide el autoaprendizaje con casos grabados (docs/DISENO_APRENDIZAJE.md, sección 8).

    python test/manual/check_aprender.py --simulado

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

TODO (Opus): modo real (con Ollama y red, con permiso) y entrada `--simulado` en pytest
(test/test_check_aprender.py), como los demás check_*.
"""
import argparse
import json
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

RAIZ = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(RAIZ))

from core.aprendizaje.almacen import Almacen  # noqa: E402
from core.aprendizaje.aprender import Aprendiz  # noqa: E402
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


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Mide el autoaprendizaje con casos grabados.")
    parser.add_argument("--simulado", action="store_true", help="sin red ni Ollama (lo único que hay hoy)")
    args = parser.parse_args(argv)

    if not args.simulado:
        print("Hoy solo existe el modo --simulado (el real necesita permiso de red y Ollama).")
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

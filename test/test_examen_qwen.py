"""scripts/examen: los datos, la puntuación y que no toque nada real (siempre con un modelo falso)."""
import importlib.util
import json
import os
import subprocess
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
CARPETA = RAIZ / "scripts" / "examen"

_spec = importlib.util.spec_from_file_location("examen_local", CARPETA / "examen.py")
examen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(examen)

CLAVES = {"id", "categoria", "pedido", "nube", "criterio", "accion", "contiene", "no_contiene", "min_caracteres", "hora",
          "app", "archivo", "programado", "pendiente", "python_compila", "cualquiera"}


def test_treinta_pedidos_con_las_ocho_categorias():
    casos = examen.carga_pedidos()
    por_categoria = Counter(c["categoria"] for c in casos)

    assert len(casos) == 30 and len({c["id"] for c in casos}) == 30
    assert set(por_categoria) == set(examen.CATEGORIAS) and min(por_categoria.values()) >= 3

    for caso in casos:
        assert set(caso) <= CLAVES and caso["nube"] in ("si", "no", "opcional"), caso["id"]
        assert caso["pedido"].strip() and caso["criterio"].strip(), caso["id"]
        # Cada pedido comprueba algo.
        assert set(caso) - {"id", "categoria", "pedido", "nube", "criterio"}, caso["id"]

    assert len(examen.carga_pedidos(solo="quien")) == por_categoria["quien"]


def test_el_ps1_lleva_bom():
    assert (CARPETA / "examen_qwen.ps1").read_bytes().startswith(b"\xef\xbb\xbf")


def test_la_carpeta_de_resultados_esta_fuera_de_git():
    assert "data/examen/" in (RAIZ / ".gitignore").read_text(encoding="utf-8").split()


def test_puntua_texto_accion_y_errores():
    caso = {"accion": ["chat"], "contiene": [["no se", "buscar"]], "no_contiene": ["ganó"]}
    puntua = lambda **hecho: examen.puntua(caso, {"accion": "chat", **hecho})[0]

    assert puntua(respuesta="No sé quién será.")
    assert not puntua(respuesta="Uno sería Pérez.")               # «no se» no vale dentro de otra palabra
    assert not puntua(respuesta="No sé; creo que ganó Pérez.")
    assert not puntua(respuesta="No sé.", accion="open_app")
    assert not puntua(respuesta="Error inesperado: no sé")
    assert not puntua(respuesta="")
    assert not puntua(respuesta="No sé.", error="RuntimeError: x")


def test_puntua_fecha_hora_y_efectos(tmp_path):
    ahora = datetime(2026, 12, 29, 14, 5)
    hecho = {"inicio": ahora, "fin": ahora}

    assert examen.puntua({"hora": True}, {**hecho, "respuesta": "Son las 2 con 5 minutos de la tarde."})[0]
    assert not examen.puntua({"hora": True}, {**hecho, "respuesta": "Son las 12 con 5 minutos."})[0]
    assert examen.puntua({"contiene": [["{dias_fin_anio}"]]}, {**hecho, "respuesta": "Faltan 2 días."})[0]
    assert not examen.puntua({"contiene": [["{dias_fin_anio}"]]}, {**hecho, "respuesta": "En 2026."})[0]

    letras = next(c for c in examen.carga_pedidos() if c["id"] == "fecha-03")
    assert examen.puntua(letras, {**hecho, "respuesta": "Faltan dos días."})[0]
    assert examen.puntua(letras, {"inicio": datetime(2026, 12, 30), "respuesta": "Falta un día."})[0]
    assert not examen.puntua(letras, {**hecho, "respuesta": "Falta un día."})[0]
    assert examen.puntua({"app": ["calc"]}, {"respuesta": "ok", "apps": ["calculadora: calc"]})[0]
    assert not examen.puntua({"app": ["calc"]}, {"respuesta": "ok", "apps": []})[0]

    opciones = {"cualquiera": [{"programado": "ropa"}, {"contiene": [["creo recordatorio"]]}]}
    assert examen.puntua(opciones, {"respuesta": "ok", "programados": ["sacar la ropa"]})[0]
    assert examen.puntua(opciones, {"respuesta": "¿Creo recordatorio? s/N"})[0]
    assert not examen.puntua(opciones, {"respuesta": "Claro."})[0]

    (tmp_path / "a.txt").write_text("hola mundo", encoding="utf-8")
    archivo = {"archivo": {"ruta": "a.txt", "contiene": "hola"}}
    assert examen.puntua(archivo, {"respuesta": "ok", "carpeta": tmp_path})[0]

    codigo = {"python_compila": True}
    assert examen.puntua(codigo, {"respuesta": "```python\ndef f():\n    return 1\n```"})[0]
    assert not examen.puntua(codigo, {"respuesta": "```python\ndef f(:\n```"})[0]


@pytest.mark.parametrize("respuesta, intentos, esperada", [
    ("No lo sé. ¿Lo busco en internet?", [], True),
    ("¿Lo busco en Wikipedia (copia offline)? Responde «sí».", [], False),
    ("No tengo acceso al clima.", [], True),
    ("Claro.", ["nube gemini"], True),
    ("Claro.", ["red 93.184.216.34:443"], True),
    ("Claro.", ["programa cmd"], False),
])
def test_senales_de_nube(respuesta, intentos, esperada):
    assert bool(examen.senales_nube(respuesta, intentos)) is esperada


def test_vigila_bloquea_red_programas_y_escrituras_en_el_repo(tmp_path):
    repo, salida = tmp_path / "repo", tmp_path / "repo" / "data" / "examen" / "hoy"
    aislamiento = examen.Aislamiento(tmp_path / "temporal", salida, False, raiz=repo)
    vigila = aislamiento.vigila

    for evento, args in [("socket.connect", (None, ("93.184.216.34", 443))),
                         ("socket.getaddrinfo", ("example.com", 443)),
                         ("subprocess.Popen", ("calc", [], None, None)),
                         ("os.startfile", ("calc", "open")),
                         ("open", (str(repo / "memory" / "memory.json"), "w", examen.os.O_WRONLY)),
                         ("os.rename", (str(tmp_path / "x"), str(repo / "config" / "settings.json"), -1, -1)),
                         ("os.link", (str(repo / "memory" / "memory.json"), str(tmp_path / "x"), -1, -1)),
                         ("os.symlink", (str(repo / "memory"), str(tmp_path / "x"), -1)),
                         ("os.utime", (str(repo / "logs" / "a.jsonl"), None, None, -1)),
                         ("os.remove", (str(repo / "logs" / "a.jsonl"), -1))]:
        with pytest.raises(PermissionError):
            vigila(evento, args)

    vigila("socket.connect", (None, ("127.0.0.1", 11434)))
    vigila("open", (str(repo / "memory" / "memory.json"), "r", 0))
    vigila("open", (str(salida / "resultado.md"), "w", examen.os.O_WRONLY))
    vigila("open", (str(tmp_path / "temporal" / "x"), "w", examen.os.O_WRONLY))
    assert len(aislamiento.intentos) == 10

    with pytest.raises(PermissionError):                 # simulado: ni el Ollama de este equipo
        examen.Aislamiento(tmp_path, salida, True, raiz=repo).vigila("socket.connect", (None, ("127.0.0.1", 11434)))


def test_el_examen_no_hereda_otra_ruta_para_el_diagnostico(monkeypatch):
    monkeypatch.setattr(os, "environ", {"ASIA_DIAGNOSTICO": "x", "HTTPS_PROXY": "http://127.0.0.1:1"})
    examen.limpia_entorno()
    assert not {"ASIA_DIAGNOSTICO", "HTTPS_PROXY"} & set(os.environ) and os.environ["NO_PROXY"] == "*"


def test_con_ajustes_rotos_no_deja_copias_en_la_carpeta_temporal(tmp_path):
    rotos, temporales = tmp_path / "settings.json", tmp_path / "temp"
    rotos.write_text("{", encoding="utf-8")
    temporales.mkdir()
    proceso = subprocess.run([sys.executable, "-X", "utf8", str(CARPETA / "examen.py"), "--simulado", "--solo", "fecha",
                              "--salida", str(tmp_path / "resultado"), "--ajustes", str(rotos)],
                             env={**os.environ, "TEMP": str(temporales), "TMP": str(temporales), "TMPDIR": str(temporales)},
                             capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert proceso.returncode != 0 and "corrígelo antes del examen" in proceso.stderr
    assert list(temporales.iterdir()) == []


def test_borra_el_indice_copiado_aunque_chroma_lo_tuviera_abierto(tmp_path):
    """Con un índice de verdad (vacío) y el modelo falso: /buscar lo abre y al final no queda nada."""
    temporales = tmp_path / "temp"
    temporales.mkdir()
    proceso = subprocess.run([sys.executable, "-X", "utf8", str(CARPETA / "examen.py"), "--simulado", "--solo", "buscar",
                              "--salida", str(tmp_path / "resultado"), "--ajustes", str(tmp_path / "no_hay.json")],
                             env={**os.environ, "TEMP": str(temporales), "TMP": str(temporales), "TMPDIR": str(temporales)},
                             capture_output=True, text=True, encoding="utf-8", timeout=300)
    assert proceso.returncode == 0, proceso.stderr
    assert not list(temporales.glob("asia_examen_*")), proceso.stdout


def test_los_ajustes_del_examen_no_cambian_modelo_ni_contexto(tmp_path):
    origen, destino = tmp_path / "settings.json", tmp_path / "copia" / "settings.json"
    texto = json.dumps({"ollama_model": "m:1", "ollama_num_ctx": 1234, "default_provider": "gemini"})
    origen.write_text(texto, encoding="utf-8")

    avisos = examen.ajustes_del_examen(origen, destino)
    copia = json.loads(destino.read_text(encoding="utf-8"))

    assert copia["ollama_model"] == "m:1" and copia["ollama_num_ctx"] == 1234
    assert copia["default_provider"] == "ollama" and not copia["aprendizaje"]["activo"]
    assert "keep_alive" not in copia and any("gemini" in a for a in avisos)
    assert origen.read_text(encoding="utf-8") == texto


def _foto():
    """Tamaño y fecha de lo que el examen no debe tocar."""
    carpetas = [RAIZ / n for n in ("data", "memory", "logs", "config")]
    return {str(p): (p.stat().st_size, p.stat().st_mtime_ns) for c in carpetas if c.is_dir()
            for p in c.rglob("*") if p.is_file() and "__pycache__" not in p.parts}


# Un modelo falso que sí decide, para pasar por las herramientas de verdad.
GUION = """
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("examen_local", sys.argv[1])
examen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(examen)

class Modelo(examen.ModeloFalso):
    def chat(self, model=None, messages=(), stream=False, **kwargs):
        sistema, texto = messages[0]["content"], messages[-1]["content"]
        if "motor de intenciones" in sistema:
            accion = ('{"action": "open_app", "params": {"app_name": "navegador"}}' if "navegador" in texto
                      else '{"action": "read_file", "params": {"file_path": "notas.txt"}}' if "notas.txt" in texto
                      else '{"action": "chat", "params": {}}')
            parte = {"message": {"content": accion}}
        else:
            parte = {"message": {"content": "No lo sé."}}
        return iter([parte]) if stream else parte

instalar = examen.instala_modelo_falso
examen.instala_modelo_falso = lambda: instalar(Modelo)
sys.exit(examen.main(sys.argv[2:]))
"""


@pytest.mark.parametrize("categoria, esperadas", [("apps", {"apps-01", "apps-02", "apps-03"}),
                                                   ("archivos", {"archivos-01"}),
                                                   ("recordatorios", {"recordatorios-01", "recordatorios-02",
                                                                      "recordatorios-03", "recordatorios-04"})])
def test_corrida_completa_sin_efectos_reales(tmp_path, categoria, esperadas):
    salida = tmp_path / "resultado"
    antes = _foto()

    proceso = subprocess.run(
        [sys.executable, "-X", "utf8", "-c", GUION, str(CARPETA / "examen.py"), "--simulado", "--solo", categoria,
         "--salida", str(salida), "--ajustes", str(tmp_path / "no_hay.json")],
        capture_output=True, text=True, encoding="utf-8", timeout=300)

    assert proceso.returncode == 0, proceso.stderr
    datos = json.loads((salida / "resultado.json").read_text(encoding="utf-8"))
    filas = {f["id"]: f for f in datos["resultados"]}

    assert datos["simulado"] and len(filas) == len(examen.carga_pedidos(solo=categoria))
    assert {i for i, f in filas.items() if f["acerto"]} == esperadas, proceso.stdout
    assert not any(f["bloqueado"] for f in filas.values()), filas
    assert "SIMULADO" in (salida / "resultado.md").read_text(encoding="utf-8")
    assert _foto() == antes


def test_charla_02_acepta_cambiar_y_guardar():
    caso = next(c for c in examen.carga_pedidos() if c["id"] == "charla-02")
    for palabra in ("cambia", "cambiar", "guardar"):
        respuesta = f"Es algo que puedes {palabra} cuando quieras, como el color de un peluche."
        assert examen.puntua(caso, {"accion": "chat", "respuesta": respuesta})[0], palabra


def test_el_codigo_vale_en_bloque_o_en_un_diff_que_compile():
    caso = {"contiene": [["def factorial"]], "python_compila": True}
    diff = ("Cambio propuesto para:\n\nx.py\n\nDiff:\n\n--- x.py actual\n+++ x.py propuesto\n@@ -0,0 +1,3 @@\n"
            "+def factorial(n):\n+\n+    return 1\n\nPara aplicarlo escribe:\nconfirmar cambio")

    assert examen.puntua(caso, {"respuesta": diff})[0]
    assert examen.puntua(caso, {"respuesta": "```python\ndef factorial(n):\n    return 1\n```"})[0]
    assert not examen.puntua(caso, {"respuesta": diff.replace("+    return 1", "+    return (")})[0]
    assert not examen.puntua(caso, {"respuesta": "def factorial(n): return 1"})[0]

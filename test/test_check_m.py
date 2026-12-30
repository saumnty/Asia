"""Pruebas del esqueleto de test/manual/check_m.py (validación y runner)."""
import copy
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("check_m", RAIZ / "test" / "manual" / "check_m.py")
check_m = importlib.util.module_from_spec(spec)
sys.modules["check_m"] = check_m  # los dataclass lo necesitan antes de exec_module
spec.loader.exec_module(check_m)

CARPETA_REAL = RAIZ / "test" / "manual" / "check_m_tasks"
SI = lambda pregunta, detalle="": ("sí", "texto")        # B1.2: ejecutar el código de M pregunta; aquí, un ask falso

MINIMA = {
    "id": "01_minima",
    "titulo": "Mínima",
    "prompt": "Haz algo.",
    "categoria": "bug",
    "dificultad": "facil",
    "archivos_iniciales": {"a.py": "x = 1\n"},
    "criterio_exito": [{"tipo": "pytest", "args": ["-q", "test_a.py"]}],
    "pasos_esperados": [{"descripcion": "Hacerlo", "criterio": None}],
    "tope_pasos": 5,
    "tope_tokens": 10000,
    "modos_aplicables": ["local", "directo"],
}


def _minima(**cambios):
    d = copy.deepcopy(MINIMA)
    d.update(cambios)
    return d


def _escribir(carpeta, nombre, data):
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / nombre).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


# 1. Las tareas reales -------------------------------------------------------

def test_tareas_reales_validan_y_ids_unicos():
    archivos = sorted(CARPETA_REAL.glob("*.json"))
    assert len(archivos) == 10
    tareas, errores = check_m.cargar_tareas(CARPETA_REAL)
    assert errores == []
    ids = [t["id"] for t in tareas]
    assert len(ids) == len(set(ids)) == 10
    assert ids == [a.stem for a in archivos]


# 2. validar_tarea -----------------------------------------------------------

def test_tarea_minima_valida():
    assert check_m.validar_tarea(MINIMA, "01_minima.json") == []


CASOS = [
    ("id con mayúsculas", _minima(id="01_Minima"), "01_minima.json",
     "id: debe cumplir ^[a-z0-9_]+$ (vino '01_Minima')"),
    ("id distinto del archivo", _minima(id="02_otra"), "01_minima.json",
     "id: debe ser igual al nombre del archivo (01_minima) (vino '02_otra')"),
    ("categoría inválida", _minima(categoria="magia"), "01_minima.json",
     "categoria: debe ser una de"),
    ("ruta con ..", _minima(archivos_iniciales={"../x.py": "1"}), "01_minima.json",
     "no puede contener .."),
    ("ruta absoluta", _minima(archivos_iniciales={"/etc/x.py": "1"}), "01_minima.json",
     "debe ser relativa, no absoluta"),
    ("ruta absoluta de Windows", _minima(archivos_iniciales={"C:/x.py": "1"}), "01_minima.json",
     "debe ser relativa, no absoluta"),
    ("criterio sin tipo", _minima(criterio_exito=[{"args": ["-q"]}]), "01_minima.json",
     "criterio_exito[0].tipo: falta el campo"),
    ("tipo con errata", _minima(criterio_exito=[{"tipo": "pyest", "args": ["-q"]}]),
     "01_minima.json",
     "criterio_exito[0].tipo: debe ser pytest, comando o archivo_contiene (vino 'pyest')"),
    ("texto y regex a la vez",
     _minima(criterio_exito=[{"tipo": "archivo_contiene", "ruta": "a.csv", "texto": "x",
                              "regex": "y"}]),
     "01_minima.json", "debe llevar texto o regex, uno solo"),
    ("regex que no compila",
     _minima(criterio_exito=[{"tipo": "archivo_contiene", "ruta": "a.csv", "regex": "("}]),
     "01_minima.json", "criterio_exito[0].regex: no compila"),
    ("tope_pasos menor que los pasos",
     _minima(pasos_esperados=[{"descripcion": "a", "criterio": None},
                              {"descripcion": "b", "criterio": None},
                              {"descripcion": "c", "criterio": None}], tope_pasos=2),
     "01_minima.json", "tope_pasos: debe ser ≥ 3 (pasos_esperados) (vino 2)"),
    ("modo desconocido", _minima(modos_aplicables=["local", "nube"]), "01_minima.json",
     "modos_aplicables[1]: debe ser uno de local, openrouter, directo (vino 'nube')"),
    ("modos repetidos", _minima(modos_aplicables=["local", "local"]), "01_minima.json",
     "modos_aplicables: no puede tener repetidos"),
    ("clave desconocida", {**_minima(), "promt": "x"}, "01_minima.json",
     "01_minima.json: clave desconocida 'promt'"),
]


@pytest.mark.parametrize("data,nombre,esperado", [c[1:] for c in CASOS], ids=[c[0] for c in CASOS])
def test_cada_regla_rota_da_su_mensaje(data, nombre, esperado):
    errores = check_m.validar_tarea(data, nombre)
    assert any(esperado in e for e in errores), errores
    assert all(e.startswith(nombre + ": ") for e in errores)


def test_se_informan_todos_los_errores():
    data = _minima(categoria="x", dificultad="y", tope_tokens=0)
    assert len(check_m.validar_tarea(data, "01_minima.json")) == 3


def test_falta_clave_obligatoria():
    data = _minima()
    del data["prompt"]
    assert "01_minima.json: falta la clave 'prompt'" in check_m.validar_tarea(data, "01_minima.json")


# 3. cargar_tareas -----------------------------------------------------------

def test_json_roto_e_id_repetido(tmp_path):
    _escribir(tmp_path, "01_minima.json", MINIMA)
    (tmp_path / "02_roto.json").write_text("{ no es json", encoding="utf-8")
    # mismo id dentro de un archivo con otro nombre: el id no coincide con el archivo
    _escribir(tmp_path, "03_otra.json", _minima(id="01_minima"))
    tareas, errores = check_m.cargar_tareas(tmp_path)
    assert [t["id"] for t in tareas] == ["01_minima"]
    assert any(e.startswith("02_roto.json: JSON ilegible") for e in errores)
    assert any("03_otra.json: id:" in e for e in errores)


def test_id_repetido_detectado(tmp_path, monkeypatch):
    _escribir(tmp_path, "01_minima.json", MINIMA)
    _escribir(tmp_path, "02_dup.json", _minima(id="02_dup"))
    # Forzamos el choque: ambos devuelven el mismo id a ojos de cargar_tareas.
    original = check_m.validar_tarea
    monkeypatch.setattr(check_m, "validar_tarea", lambda d, n: [])
    datos = json.loads((tmp_path / "02_dup.json").read_text(encoding="utf-8"))
    datos["id"] = "01_minima"
    (tmp_path / "02_dup.json").write_text(json.dumps(datos), encoding="utf-8")
    tareas, errores = check_m.cargar_tareas(tmp_path)
    assert len(tareas) == 1
    assert any("repetido" in e for e in errores)
    monkeypatch.setattr(check_m, "validar_tarea", original)


def test_carpeta_inexistente(tmp_path):
    tareas, errores = check_m.cargar_tareas(tmp_path / "nada")
    assert tareas == [] and len(errores) == 1


# 4. main --------------------------------------------------------------------

def test_main_validar(tmp_path, capsys):
    _escribir(tmp_path, "01_minima.json", MINIMA)
    assert check_m.main(["--validar", "--carpeta", str(tmp_path)]) == 0
    assert "1 tareas válidas" in capsys.readouterr().out
    _escribir(tmp_path, "02_mala.json", _minima(id="02_mala", categoria="x"))
    assert check_m.main(["--validar", "--carpeta", str(tmp_path)]) == 1
    assert "02_mala.json: categoria" in capsys.readouterr().out


def test_main_modo_pendiente(tmp_path, capsys):
    _escribir(tmp_path, "01_minima.json", MINIMA)
    assert check_m.main(["--modo", "directo", "--tarea", "01_minima",
                         "--carpeta", str(tmp_path)]) == 2
    assert "pendiente: el modo directo todavía no existe" in capsys.readouterr().out
    assert check_m.main(["--modo", "openrouter", "--carpeta", str(tmp_path)]) == 2


def test_main_listar_por_defecto(tmp_path, capsys):
    _escribir(tmp_path, "01_minima.json", MINIMA)
    assert check_m.main(["--carpeta", str(tmp_path)]) == 0
    salida = capsys.readouterr().out
    assert "01_minima" in salida and "1 tareas (bug: 1)" in salida


# 5. Las tareas 01-03 no son triviales ---------------------------------------

SOLUCIONES = {
    "01_division_cero": {
        "calc.py": (
            "def sumar(a, b):\n    return a + b\n\n\n"
            "def restar(a, b):\n    return a - b\n\n\n"
            "def multiplicar(a, b):\n    return a * b\n\n\n"
            "def dividir(a, b):\n"
            "    if b == 0:\n"
            "        raise ValueError(\"división por cero\")\n"
            "    return a / b\n"
        ),
    },
    "02_paginar_off_by_one": {
        "paginar.py": (
            "def paginar(items, pagina, tam):\n"
            "    inicio = (pagina - 1) * tam\n"
            "    return items[inicio:inicio + tam]\n"
        ),
    },
    "03_slugify": {
        "texto_util.py": (
            "import re\nimport unicodedata\n\n\n"
            "def capitalizar_palabras(texto):\n"
            "    return \" \".join(p.capitalize() for p in texto.split())\n\n\n"
            "def slugify(texto):\n"
            "    base = unicodedata.normalize(\"NFKD\", texto)\n"
            "    base = \"\".join(c for c in base if not unicodedata.combining(c))\n"
            "    return re.sub(r\"[^a-z0-9]+\", \"-\", base.lower()).strip(\"-\")\n"
        ),
        "test_slugify.py": (
            "from texto_util import slugify\n\n\n"
            "def test_basico():\n    assert slugify(\"Hola Mundo\") == \"hola-mundo\"\n\n\n"
            "def test_tildes():\n    assert slugify(\"Canción\") == \"cancion\"\n"
        ),
    },
}


def _criterios_pytest(tarea):
    return [c for c in tarea["criterio_exito"] if c["tipo"] == "pytest"]


def _correr_pytest(carpeta, args):
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", *args],
        cwd=carpeta, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
    )


def _preparar(carpeta, tarea, solucion):
    for ruta, contenido in {**tarea["archivos_iniciales"],
                            **tarea.get("archivos_verificacion", {}),
                            **solucion}.items():
        destino = carpeta / ruta
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(contenido, encoding="utf-8", newline="\n")


@pytest.mark.parametrize("id_", sorted(SOLUCIONES))
def test_criterio_pytest_pasa_con_solucion_y_falla_sin_ella(tmp_path, id_):
    tarea = json.loads((CARPETA_REAL / f"{id_}.json").read_text(encoding="utf-8"))
    criterios = _criterios_pytest(tarea)
    assert criterios
    con, sin = tmp_path / "con", tmp_path / "sin"
    _preparar(con, tarea, SOLUCIONES[id_])
    _preparar(sin, tarea, {})
    for c in criterios:
        r = _correr_pytest(con, c["args"])
        assert r.returncode == 0, r.stdout + r.stderr
        assert _correr_pytest(sin, c["args"]).returncode != 0


# 6. Verificación sin modelo y corrida con M ------------------------------------

def _todas():
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(CARPETA_REAL.glob("*.json"))]


@pytest.mark.parametrize("tarea", _todas(), ids=lambda t: t["id"])
def test_ninguna_tarea_se_cumple_con_los_archivos_iniciales(tmp_path, tarea):
    check_m.materializar(tarea["archivos_iniciales"], tmp_path)
    resultado = check_m.evaluar(tarea, tmp_path, SI)
    assert not resultado.exito
    assert resultado.pasos_total == len(tarea["pasos_esperados"])


@pytest.mark.parametrize("id_", sorted(SOLUCIONES))
def test_con_la_solucion_se_cumple_y_llega_al_final(tmp_path, id_):
    tarea = json.loads((CARPETA_REAL / f"{id_}.json").read_text(encoding="utf-8"))
    check_m.materializar({**tarea["archivos_iniciales"], **SOLUCIONES[id_]}, tmp_path)
    resultado = check_m.evaluar(tarea, tmp_path, SI)
    assert resultado.exito and resultado.motivo_fin == "exito"
    assert resultado.pasos_ok == resultado.pasos_total and resultado.fraccion == 1.0


def test_criterios_comando_y_archivo(tmp_path):
    (tmp_path / "a.txt").write_text("hola\nhola\n", encoding="utf-8")
    assert check_m.verificar_criterio({"tipo": "archivo_contiene", "ruta": "a.txt", "texto": "hola",
                                       "min_coincidencias": 2}, tmp_path)[0]
    assert not check_m.verificar_criterio({"tipo": "archivo_contiene", "ruta": "a.txt", "regex": "^adios",
                                           }, tmp_path)[0]
    assert not check_m.verificar_criterio({"tipo": "archivo_contiene", "ruta": "b.txt", "texto": "x"},
                                          tmp_path)[0]
    ok, _ = check_m.verificar_criterio({"tipo": "comando", "cmd": ["python", "-c", "print('listo')"],
                                        "codigo": 0, "salida_contiene": "listo"}, tmp_path, SI)
    assert ok
    ok, detalle = check_m.verificar_criterio({"tipo": "comando", "cmd": ["python", "-c", "import sys; sys.exit(3)"],
                                              "codigo": 0}, tmp_path, SI)
    assert not ok and "código 3" in detalle


def test_hasta_donde_llego_cuenta_pasos_sin_criterio(tmp_path):
    (tmp_path / "a.txt").write_text("uno\n", encoding="utf-8")
    tiene = lambda texto: {"tipo": "archivo_contiene", "ruta": "a.txt", "texto": texto}
    tarea = {"pasos_esperados": [
        {"descripcion": "leer", "criterio": None},
        {"descripcion": "uno", "criterio": tiene("uno")},
        {"descripcion": "pensar", "criterio": None},
        {"descripcion": "dos", "criterio": tiene("dos")},
        {"descripcion": "tres", "criterio": tiene("uno")},
    ]}
    assert check_m.hasta_donde_llego(tarea, tmp_path) == (2, 5, "uno")


@pytest.mark.capa_windows      # corre las pruebas aisladas de M
def test_correr_tarea_con_m_y_un_constructor_falso(tmp_path):
    from core.maraton import Edit

    tarea = json.loads((CARPETA_REAL / "01_division_cero.json").read_text(encoding="utf-8"))
    solucion = SOLUCIONES["01_division_cero"]["calc.py"]
    vistos = []

    def builder(contexto):
        vistos.append(contexto.paso)
        return [Edit("calc.py", solucion)]

    resultado = check_m.correr_tarea(tarea, tmp_path / "sb", builder, plan_dado=True, log=lambda m: None, ask=SI)
    assert resultado.exito and resultado.fraccion == 1.0
    assert vistos == [p["descripcion"] for p in tarea["pasos_esperados"]]
    assert resultado.pasos_usados == 2 and resultado.tiempo_s >= 0


@pytest.mark.capa_windows      # corre las pruebas aisladas de M
def test_main_modo_local_con_chat_falso(tmp_path, capsys):
    solucion = SOLUCIONES["01_division_cero"]["calc.py"]
    respuestas = ["1. Arreglar dividir", f"=== ARCHIVO: calc.py ===\n{solucion}=== FIN ===\n"]
    chat = lambda prompt: respuestas.pop(0) if len(respuestas) > 1 else respuestas[0]
    out = tmp_path / "resultado.json"
    codigo = check_m.main(["--modo", "local", "--tarea", "01_division_cero", "--trabajo", str(tmp_path / "t"),
                           "--out", str(out)], chat=chat, ask=SI)
    assert codigo == 0
    assert "1 de 1 con éxito" in capsys.readouterr().out
    datos = json.loads(out.read_text(encoding="utf-8"))
    assert datos["resumen"]["exitos"] == 1 and datos["tareas"][0]["id"] == "01_division_cero"


def test_chat_local_se_niega_con_ollama_remoto(monkeypatch):
    from providers import ollama_provider

    class Falso:
        settings = {"ollama_host": "http://192.168.1.50:11434"}

    monkeypatch.setattr(ollama_provider, "OllamaProvider", Falso)
    with pytest.raises(SystemExit):
        check_m.chat_local()


# 7. Casos de la revisión de M ------------------------------------------------

def test_hasta_donde_llego_nulls_finales_y_exito(tmp_path):
    (tmp_path / "a.txt").write_text("uno\n", encoding="utf-8")
    tiene = {"tipo": "archivo_contiene", "ruta": "a.txt", "texto": "uno"}
    assert check_m.hasta_donde_llego({"pasos_esperados": [{"descripcion": "uno", "criterio": tiene},
                                                          {"descripcion": "fin", "criterio": None}]},
                                     tmp_path) == (2, 2, "uno")
    tarea = {"id": "x", "criterio_exito": [tiene], "pasos_esperados": [{"descripcion": "p", "criterio": None}]}
    resultado = check_m.evaluar(tarea, tmp_path, SI)
    assert resultado.exito and resultado.fraccion == 1.0


def test_evaluar_no_deja_los_tests_ocultos(tmp_path):
    tarea = json.loads((CARPETA_REAL / "01_division_cero.json").read_text(encoding="utf-8"))
    tarea["archivos_verificacion"] = {"test_oculto.py": "def test_x():\n    assert True\n"}
    check_m.materializar(tarea["archivos_iniciales"], tmp_path)
    check_m.evaluar(tarea, tmp_path, SI)
    assert not (tmp_path / "test_oculto.py").exists()


def test_criterio_comando_solo_python():
    datos = _minima(criterio_exito=[{"tipo": "comando", "cmd": ["cmd", "/c", "del", "x"], "codigo": 0}])
    errores = check_m.validar_tarea(datos, "01_minima.json")
    assert any("cmd[0]: debe ser python" in e for e in errores)


@pytest.mark.parametrize("host, ok", [("http://localhost:11434", True), ("127.0.0.1:11434", True),
                                      ("http://localhost.evil.com", False), ("http://x/?127.0.0.1", False),
                                      ("http://10.0.0.5:11434", False)])
def test_chat_local_compara_el_host_entero(monkeypatch, host, ok):
    from providers import ollama_provider

    class Falso:
        settings = {"ollama_host": host}

        def complete(self, *a, **k):
            return "x"

    monkeypatch.setattr(ollama_provider, "OllamaProvider", Falso)
    if ok:
        assert check_m.chat_local()("hola") == "x"
    else:
        with pytest.raises(SystemExit):
            check_m.chat_local()


def test_chat_local_sin_host_mira_ollama_host_y_rechaza_cloud(monkeypatch):
    from providers import ollama_provider

    class Falso:
        settings = {}

    monkeypatch.setattr(ollama_provider, "OllamaProvider", Falso)
    monkeypatch.setenv("OLLAMA_HOST", "http://remoto.example:11434")
    with pytest.raises(SystemExit):
        check_m.chat_local()
    monkeypatch.delenv("OLLAMA_HOST")
    with pytest.raises(SystemExit):
        check_m.chat_local("gpt-oss:120b-cloud")


# 8. B1.2: check_m nunca ejecuta el código de M sin preguntar ----------------------

def test_b12_criterios_que_ejecutan_preguntan_cada_vez_y_desatendido_se_niegan(tmp_path):
    marca = tmp_path / "ejecutado.txt"
    criterio = {"tipo": "comando", "cmd": ["python", "-c", f"open(r'{marca}', 'w').write('x')"], "codigo": 0}
    ok, detalle = check_m.verificar_criterio(criterio, tmp_path)            # sin ask: nadie presente
    assert not ok and "sin permiso" in detalle and not marca.exists()
    preguntas = []
    ask = lambda pregunta, detalle="": preguntas.append(pregunta) or ("sí, siempre", "texto")
    assert check_m.verificar_criterio(criterio, tmp_path, ask)[0] and marca.exists()
    assert check_m.verificar_criterio(criterio, tmp_path, ask)[0]
    assert len(preguntas) == 2 and all("M pide: ¿Ejecuto «" in p and "Pregunto cada vez." in p for p in preguntas)
    marca.unlink()
    no = lambda pregunta, detalle="": ("no", "texto")
    assert not check_m.verificar_criterio(criterio, tmp_path, no)[0] and not marca.exists()


def test_b12_pytest_de_check_m_desatendido_no_corre(tmp_path):
    tarea = json.loads((CARPETA_REAL / "01_division_cero.json").read_text(encoding="utf-8"))
    check_m.materializar({**tarea["archivos_iniciales"], **SOLUCIONES["01_division_cero"]}, tmp_path)
    assert not check_m.evaluar(tarea, tmp_path).exito                   # la solución está, pero no se ejecuta
    assert check_m.evaluar(tarea, tmp_path, SI).exito


def test_b12_main_sin_terminal_no_contesta_solo(tmp_path, monkeypatch):
    monkeypatch.setattr(check_m.sys, "stdin", None)
    assert check_m.preguntar_consola() is None
    assert "--confiar-aislamiento" not in Path(check_m.__file__).read_text(encoding="utf-8")
    import inspect
    assert "trust_guard" not in inspect.signature(check_m.correr_tarea).parameters

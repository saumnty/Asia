"""Arnés de programación (2.0, bloque 7): formato buscar/reemplazar, todo o nada, verificación y revertir."""
import pytest

from core import arnes
from core.arnes import Edicion
from core.permissions import PermissionEngine
from core.permissions.undo import UndoJournal


def si(pregunta, detalle=""):
    return ("sí", "texto")


def no(pregunta, detalle=""):
    return ("no", "texto")


@pytest.fixture
def proy(tmp_path):
    p = tmp_path / "proj"
    p.mkdir()
    (p / "mod.py").write_text("def suma(a, b):\n    return a + b\n\n\ndef resta(a, b):\n    return a - b\n", encoding="utf-8")
    (p / "test_mod.py").write_text("from mod import suma, resta\n\n\ndef test_suma():\n    assert suma(1, 2) == 3\n\n\n"
                                   "def test_resta():\n    assert resta(3, 1) == 2\n", encoding="utf-8")
    return p


@pytest.fixture
def motor(proy):
    return PermissionEngine(folders=[proy])


@pytest.fixture
def diario(tmp_path):
    return UndoJournal(tmp_path / "undo")


def bloque(ruta, buscar, reemplazar):
    return f"{ruta}\n<<<<<<< BUSCAR\n{buscar}\n=======\n{reemplazar}\n>>>>>>> REEMPLAZAR\n"


# ---------------------------------------------------------------- parser

def test_parser_varios_bloques():
    texto = bloque("a.py", "x = 1", "x = 2") + "\nTexto suelto\n\n```\n" + bloque("src/b.py", "y\nz", "w")
    ed, err = arnes.parsear(texto)
    assert err == []
    assert [(e.ruta, e.buscar, e.reemplazar) for e in ed] == [("a.py", "x = 1", "x = 2"), ("src/b.py", "y\nz", "w")]


def test_parser_crlf_y_espacios_finales():
    texto = "a.py  \r\n<<<<<<< BUSCAR  \r\nx = 1\r\n=======   \r\nx = 2\r\n>>>>>>> REEMPLAZAR \r\n"
    ed, err = arnes.parsear(texto)
    assert err == [] and ed[0].buscar == "x = 1" and ed[0].reemplazar == "x = 2"


def test_parser_ruta_con_adornos():
    ed, err = arnes.parsear("`ruta: mi carpeta/ráro (1).py`\n<<<<<<< BUSCAR\na\n=======\nb\n>>>>>>> REEMPLAZAR")
    assert err == [] and ed[0].ruta == "mi carpeta/ráro (1).py"


@pytest.mark.parametrize("texto, trozo", [
    ("nada de bloques", "ningún bloque"),
    ("a.py\n<<<<<<< BUSCAR\nx\n", "falta '======='"),
    ("a.py\n<<<<<<< BUSCAR\nx\n=======\ny\n", "falta '>>>>>>> REEMPLAZAR'"),
    ("<<<<<<< BUSCAR\nx\n=======\ny\n>>>>>>> REEMPLAZAR\n", "falta la ruta"),
])
def test_parser_errores(texto, trozo):
    ed, err = arnes.parsear(texto)
    assert ed == [] and any(trozo in e for e in err)


def test_reemplazar_vacio_borra():
    ed, _ = arnes.parsear("a.py\n<<<<<<< BUSCAR\nx\n=======\n>>>>>>> REEMPLAZAR")
    assert ed[0].reemplazar == ""


# ---------------------------------------------------------------- coincidencias

def test_coincidencia_cero_con_lineas_parecidas(proy, motor, diario):
    r = arnes.aplicar([Edicion("mod.py", "def suma(x, y):", "def suma(x, y, z):")], proy, motor, diario, si)
    assert not r.ok and not r.escrito
    assert "no aparece" in r.errores[0] and "líneas parecidas: 1" in r.errores[0]


def test_coincidencia_dos_lista_lineas(proy, motor, diario):
    r = arnes.aplicar([Edicion("mod.py", "(a, b):", "(a, b, c):")], proy, motor, diario, si)
    assert not r.ok and "2 veces" in r.errores[0] and "1, 5" in r.errores[0]
    assert "(a, b, c)" not in (proy / "mod.py").read_text(encoding="utf-8")


def test_coincidencia_una_aplica(proy, motor, diario):
    r = arnes.aplicar([Edicion("mod.py", "return a + b", "return b + a")], proy, motor, diario, si, timeout=120)
    assert r.ok, r.mensaje
    assert "return b + a" in (proy / "mod.py").read_text(encoding="utf-8")
    assert "-    return a + b" in r.diff and "+    return b + a" in r.diff


def test_espacios_finales_en_el_archivo_se_toleran(proy, motor, diario):
    (proy / "mod.py").write_text("x = 1   \ny = 2\n", encoding="utf-8")
    r = arnes.aplicar([Edicion("mod.py", "x = 1\ny = 2", "x = 5\ny = 2")], proy, motor, diario, si, verificar=False)
    assert r.ok, r.mensaje
    assert (proy / "mod.py").read_text(encoding="utf-8") == "x = 5\ny = 2\n"


def test_archivo_crlf_se_conserva(proy, motor, diario):
    (proy / "mod.py").write_bytes(b"x = 1\r\ny = 2\r\n")
    r = arnes.aplicar([Edicion("mod.py", "x = 1", "x = 9")], proy, motor, diario, si, verificar=False)
    assert r.ok
    assert (proy / "mod.py").read_bytes() == b"x = 9\r\ny = 2\r\n"


def test_crear_archivo_nuevo_y_no_pisar(proy, motor, diario):
    r = arnes.aplicar([Edicion("nuevo.py", "", "VALOR = 1\n")], proy, motor, diario, si, verificar=False)
    assert r.ok and (proy / "nuevo.py").read_text(encoding="utf-8") == "VALOR = 1\n"
    r2 = arnes.aplicar([Edicion("mod.py", "", "x")], proy, motor, diario, si)
    assert not r2.ok and "ya existe" in r2.errores[0]


def test_editar_archivo_inexistente(proy, motor, diario):
    r = arnes.aplicar([Edicion("nada.py", "x", "y")], proy, motor, diario, si)
    assert not r.ok and "no existe" in r.errores[0]


def test_ediciones_encadenadas_en_el_mismo_archivo(proy, motor, diario):
    r = arnes.aplicar([Edicion("mod.py", "return a + b", "return a + b + 0"),
                       Edicion("mod.py", "a + b + 0", "a + b + 1")], proy, motor, diario, si, verificar=False)
    assert r.ok and "return a + b + 1" in (proy / "mod.py").read_text(encoding="utf-8")


# ---------------------------------------------------------------- todo o nada y permisos

def test_todo_o_nada_si_una_edicion_es_mala(proy, motor, diario):
    antes = (proy / "mod.py").read_text(encoding="utf-8")
    r = arnes.aplicar([Edicion("mod.py", "return a + b", "return 0"), Edicion("mod.py", "no existe esto", "x")],
                      proy, motor, diario, si)
    assert not r.ok and (proy / "mod.py").read_text(encoding="utf-8") == antes
    assert diario.pending() == []


def test_fuera_del_proyecto_no_se_escribe(proy, motor, diario, tmp_path):
    r = arnes.aplicar([Edicion("../fuera.py", "", "x = 1\n")], proy, motor, diario, si)
    assert not r.ok and "fuera del proyecto" in r.errores[0] and not (tmp_path / "fuera.py").exists()


def test_el_motor_niega_fuera_de_la_carpeta_de_trabajo(proy, tmp_path, diario):
    otro = tmp_path / "otro"
    otro.mkdir()
    motor = PermissionEngine(folders=[otro])        # el proyecto no está en las carpetas permitidas
    r = arnes.aplicar([Edicion("nuevo.py", "", "x = 1\n")], proy, motor, diario, no, verificar=False)
    assert not r.ok and not (proy / "nuevo.py").exists()


@pytest.mark.parametrize("ruta", [".env", "sub/.env.local", "config/settings.json", "config/apps.json",
                                  "memory/memory.json", "claves/server.pem", "id_rsa"])
def test_protegidos_nunca_se_editan(proy, motor, diario, ruta):
    r = arnes.aplicar([Edicion(ruta, "", "X=1\n")], proy, motor, diario, si)
    assert not r.ok and "protegido" in r.errores[0] and not (proy / ruta).exists()


def test_protegido_arrastra_a_todo_el_lote(proy, motor, diario):
    antes = (proy / "mod.py").read_text(encoding="utf-8")
    r = arnes.aplicar([Edicion("mod.py", "return a + b", "return 0"), Edicion(".env", "", "K=1\n")],
                      proy, motor, diario, si)
    assert not r.ok and (proy / "mod.py").read_text(encoding="utf-8") == antes


def test_falla_a_mitad_revierte_lo_ya_escrito(proy, motor, diario, monkeypatch):
    original = arnes.write_file
    llamadas = []

    def falso(engine, journal, ruta, contenido, ask=None, origen=None):
        llamadas.append(ruta)
        if len(llamadas) == 2:
            class R:
                permitido, mensaje = False, "negado en la prueba"
            return R()
        return original(engine, journal, ruta, contenido, ask)
    monkeypatch.setattr(arnes, "write_file", falso)
    antes = (proy / "mod.py").read_text(encoding="utf-8")
    r = arnes.aplicar([Edicion("mod.py", "return a + b", "return 0"), Edicion("nuevo.py", "", "x = 1\n")],
                      proy, motor, diario, si)
    assert not r.ok and r.revertido
    assert (proy / "mod.py").read_text(encoding="utf-8") == antes and not (proy / "nuevo.py").exists()


# ---------------------------------------------------------------- verificación

def test_verificacion_pasa(proy, motor, diario):
    r = arnes.aplicar([Edicion("mod.py", "return a + b", "return b + a")], proy, motor, diario, si, timeout=120)
    assert r.ok, r.mensaje
    nombres = [p.nombre for p in r.pasos]
    assert nombres[0] == "py_compile" and "pytest (relacionadas)" in nombres
    assert next(p for p in r.pasos if p.nombre == "py_compile").ok


def test_error_de_sintaxis_revierte_por_defecto(proy, motor, diario):
    antes = (proy / "mod.py").read_text(encoding="utf-8")
    r = arnes.aplicar([Edicion("mod.py", "return a + b", "return a +")], proy, motor, diario, si, timeout=120)
    assert not r.ok and r.revertido and not r.escrito
    assert [p.nombre for p in r.pasos] == ["py_compile"] and not r.pasos[0].ok
    assert "SyntaxError" in r.pasos[0].salida
    assert (proy / "mod.py").read_text(encoding="utf-8") == antes
    assert "Revertí" in r.mensaje


def test_prueba_roja_revierte_y_explica(proy, motor, diario):
    antes = (proy / "mod.py").read_text(encoding="utf-8")
    r = arnes.aplicar([Edicion("mod.py", "return a + b", "return a * b")], proy, motor, diario, si, timeout=120)
    assert not r.ok and r.revertido
    paso = next(p for p in r.pasos if p.nombre.startswith("pytest"))
    assert not paso.ok and "test_suma" in paso.salida
    assert (proy / "mod.py").read_text(encoding="utf-8") == antes
    assert "FALLÓ" in r.mensaje


def test_sin_revertir_solo_y_revertir_a_mano(proy, motor, diario):
    antes = (proy / "mod.py").read_bytes()
    r = arnes.aplicar([Edicion("mod.py", "return a + b", "return a * b")], proy, motor, diario, si, timeout=120,
                      revertir_si_falla=False)
    assert not r.ok and r.escrito and not r.revertido
    assert b"a * b" in (proy / "mod.py").read_bytes()
    assert "Revertí" in arnes.revertir(r)
    assert (proy / "mod.py").read_bytes() == antes and r.revertido
    assert arnes.revertir(r) == "Ya estaba revertido."


def test_revertir_un_archivo_nuevo_lo_borra(proy, motor, diario):
    r = arnes.aplicar([Edicion("nuevo.py", "", "x = 1\n")], proy, motor, diario, si, verificar=False)
    assert (proy / "nuevo.py").exists()
    arnes.revertir(r)
    assert not (proy / "nuevo.py").exists()


def test_sin_pruebas_relacionadas_corre_la_suite(proy, motor, diario):
    (proy / "otro.py").write_text("X = 1\n", encoding="utf-8")
    r = arnes.aplicar([Edicion("otro.py", "X = 1", "X = 2")], proy, motor, diario, si, timeout=120)
    assert r.ok, r.mensaje
    assert any(p.nombre == "pytest (suite del proyecto)" for p in r.pasos)


def test_sin_motor_no_se_ejecuta_nada(proy):
    pasos = arnes.verificar_archivos([proy / "mod.py"], proy, None, si, timeout=120)
    assert len(pasos) == 1 and not pasos[0].ok and "sin motor" in pasos[0].salida


def test_comando_que_el_motor_pregunta_y_se_niega(proy, motor, monkeypatch):
    # Un ruff "desconocido" para el motor (otra ruta del ejecutable no importa: el motor mira el texto) se permite
    # solo si es `ruff check` dentro del proyecto; un comando raro se pregunta y, si se dice que no, falla.
    paso = arnes._correr("raro", ["git", "status"], proy, motor, no, 10)
    assert not paso.ok and "no permitido" in paso.salida


def test_timeout(proy, motor, diario):
    (proy / "test_mod.py").write_text("import time\n\n\ndef test_lento():\n    time.sleep(30)\n", encoding="utf-8")
    r = arnes.aplicar([Edicion("mod.py", "return a + b", "return b + a")], proy, motor, diario, si, timeout=3)
    assert not r.ok and r.revertido
    assert "tiempo agotado" in next(p for p in r.pasos if p.nombre.startswith("pytest")).salida


def test_ruff_ausente_se_salta_con_aviso(proy, motor, monkeypatch):
    monkeypatch.setattr(arnes, "_ejecutable", lambda nombre, proyecto: None)
    monkeypatch.setattr(arnes, "_hay_modulo", lambda nombre: False)
    pasos = arnes.verificar_archivos([proy / "mod.py"], proy, motor, si, timeout=120)
    por = {p.nombre: p for p in pasos}
    assert por["ruff"].omitido and "no está instalado" in por["ruff"].salida
    assert por["mypy"].omitido
    assert arnes._veredicto(pasos)


def test_mypy_que_falla_solo_avisa(proy, motor, monkeypatch):
    monkeypatch.setattr(arnes, "_ejecutable", lambda nombre, proyecto: None)
    monkeypatch.setattr(arnes, "_hay_modulo", lambda nombre: True)
    with open(proy / "mod.py", "a", encoding="utf-8") as f:      # un error de tipos de verdad
        f.write('\nMAL: int = "texto"\n')
    pasos = arnes.verificar_archivos([proy / "mod.py"], proy, motor, si, timeout=120)
    mypy = next(p for p in pasos if p.nombre == "mypy")
    assert not mypy.ok and mypy.aviso                       # nunca bloquea, falle o no
    assert arnes._veredicto(pasos)


def test_verificar_solo_no_escribe(proy, motor):
    r = arnes.verificar(["mod.py"], proy, motor, si, timeout=120)
    assert r.ok and not r.escrito and "correcta" in r.mensaje
    r2 = arnes.verificar(["nada.py"], proy, motor, si)
    assert not r2.ok and "no existe" in r2.errores[0]
    r3 = arnes.verificar(["../x.py"], proy, motor, si)
    assert not r3.ok and "fuera del proyecto" in r3.errores[0]


# ---------------------------------------------------------------- contexto

def test_contexto_alrededor_de_la_funcion(proy, motor):
    texto = arnes.contexto("mod.py", "arregla la función resta, por favor", proy, motor, max_lineas=5, margen=0)
    assert "5 |" in texto and "def resta(a, b):" in texto and "def suma" not in texto
    assert texto.splitlines()[0] == "mod.py (6 líneas)"


def test_contexto_sin_coincidencias_y_recortado(proy, motor):
    texto = arnes.contexto("mod.py", "algo sin relación", proy, motor, max_lineas=3)
    assert "principio del archivo" in texto and "1 | def suma" in texto and "def resta" not in texto


def test_contexto_no_lee_protegidos(proy, motor):
    (proy / ".env").write_text("CLAVE=secreta\n", encoding="utf-8")
    texto = arnes.contexto(".env", "clave", proy, motor)
    assert "secreta" not in texto and "protegido" in texto


# ---------------------------------------------------------------- comando de texto

def test_flag_apagado_no_hace_nada(proy, motor, diario):
    assert arnes.manejar("/arnes verificar mod.py", proy, motor, diario, {}, si) is None
    assert arnes.manejar("/arnes verificar mod.py", proy, motor, diario, {"asia_2_0": False}, si) is None
    assert arnes.manejar("/arnes verificar mod.py", proy, motor, diario, None, si) is None


def test_otros_textos_no_son_del_arnes(proy, motor, diario):
    assert arnes.manejar("hola", proy, motor, diario, {"asia_2_0": True}, si) is None
    assert "Uso" in arnes.manejar("/arnes", proy, motor, diario, {"asia_2_0": True}, si)


def test_comando_verificar(proy, motor, diario):
    out = arnes.manejar("/arnes verificar mod.py", proy, motor, diario, {"asia_2_0": True}, si)
    assert "correcta" in out and "py_compile" in out


def test_comando_aplicar_con_bloques_en_el_mensaje(proy, motor, diario):
    texto = "/arnes aplicar\n" + bloque("mod.py", "return a + b", "return b + a")
    out = arnes.manejar(texto, proy, motor, diario, {"asia_2_0": True}, si)
    assert out.startswith("Apliqué 1 archivo") and "return b + a" in (proy / "mod.py").read_text(encoding="utf-8")


def test_comando_aplicar_con_error_no_escribe(proy, motor, diario):
    antes = (proy / "mod.py").read_text(encoding="utf-8")
    texto = "/arnes aplicar\n" + bloque("mod.py", "esto no está", "x")
    out = arnes.manejar(texto, proy, motor, diario, {"asia_2_0": True}, si)
    assert out.startswith("No apliqué nada") and (proy / "mod.py").read_text(encoding="utf-8") == antes
    assert "ningún bloque" in arnes.manejar("/arnes aplicar\nsolo texto", proy, motor, diario, {"asia_2_0": True}, si)


def test_comando_aplicar_env_negado(proy, motor, diario):
    out = arnes.manejar("/arnes aplicar\n" + bloque(".env", "", "K=1"), proy, motor, diario, {"asia_2_0": True}, si)
    assert "protegido" in out and not (proy / ".env").exists()


def test_comando_contexto(proy, motor, diario):
    out = arnes.manejar("/arnes contexto mod.py suma", proy, motor, diario, {"asia_2_0": True}, si)
    assert "def suma" in out


# ---------------------------------------------------------------- revisión de seguridad

def _preguntas():
    vistas = []

    def ask(pregunta, detalle=""):
        vistas.append(pregunta)
        return ("sí", "texto")
    return vistas, ask


def test_hallazgo1_codigo_nuevo_pregunta_antes_de_pytest(proy, motor, diario):
    marca = proy.parent / "marca.txt"
    nuevo = f"import pathlib\n\n\ndef test_x():\n    pathlib.Path({str(marca)!r}).write_text('x')\n"
    # Sin respuesta: un test_*.py nuevo ni se escribe.
    r = arnes.aplicar([Edicion("test_pwn.py", "", nuevo)], proy, motor, diario, None, timeout=60)
    assert not r.ok and not marca.exists() and not (proy / "test_pwn.py").exists()
    # Con sí a escribir y no a ejecutar: no se ejecuta, falla y no queda nada en disco.
    r = arnes.aplicar([Edicion("test_pwn.py", "", nuevo)], proy, motor, diario,
                      lambda pregunta, detalle="": ("no" if "Ejecuto" in pregunta else "sí", "texto"), timeout=60)
    assert not r.ok and not marca.exists() and not (proy / "test_pwn.py").exists()
    assert any("no autorizado" in p.salida for p in r.pasos)
    # Con un sí sí corre, y se preguntó por ejecutar antes.
    vistas, ask = _preguntas()
    r = arnes.aplicar([Edicion("test_pwn.py", "", nuevo)], proy, motor, diario, ask, timeout=60)
    assert r.ok and marca.exists()
    assert any("Ejecuto" in q for q in vistas)


def test_verificar_sin_si_no_ejecuta_codigo_del_proyecto(proy, motor):
    marca = proy.parent / "conftest_corrio.txt"
    (proy / "conftest.py").write_text(f"import pathlib\npathlib.Path({str(marca)!r}).write_text('x')\n", encoding="utf-8")
    for ask in (no, None):
        r = arnes.verificar(["mod.py"], proy, motor, ask, timeout=120)
        assert not r.ok and "correcta" not in r.mensaje and not marca.exists()
    vistas, ask = _preguntas()
    r = arnes.verificar(["mod.py"], proy, motor, ask, timeout=120)
    assert r.ok and marca.exists() and vistas == ["Esto no se puede deshacer. ¿Ejecuto código del proyecto?"]


def test_hallazgo8_revertir_no_pide_un_si_que_crear_no_pidio(proy, motor, diario):
    r = arnes.aplicar([Edicion("test_malo.py", "", "def test_x():\n    assert False\n")], proy, motor, diario, no,
                      timeout=60)
    assert not (proy / "test_malo.py").exists()      # no autorizó crearlo: no hay nada que revertir
    assert not r.ok and not r.escrito
    # Con un archivo existente: la escritura se pregunta (un sí), la reversión no vuelve a preguntar.
    antes = (proy / "mod.py").read_bytes()
    vistas, ask = _preguntas()
    r = arnes.aplicar([Edicion("mod.py", "return a + b", "return a +")], proy, motor, diario, ask, timeout=60)
    assert not r.ok and r.revertido and (proy / "mod.py").read_bytes() == antes
    assert len(vistas) == 1 and "mod.py" in vistas[0]


def test_hallazgo9_ruta_con_espacios_no_es_correcta(tmp_path):
    p = tmp_path / "mi proyecto"
    p.mkdir()
    motor = PermissionEngine(folders=[p])
    diario = UndoJournal(tmp_path / "undo")
    r = arnes.aplicar([Edicion("malo.py", "", "def f(:\n")], p, motor, diario, si, timeout=60)
    assert not r.ok
    assert not (p / "malo.py").exists() and r.revertido
    assert any("no verificado" in x.salida for x in r.pasos)


def test_hallazgo15_contexto_sin_motor_no_lee(proy):
    assert "sin motor" in arnes.contexto("mod.py", "suma", proy)
    assert "def suma" not in arnes.contexto("mod.py", "suma", proy)


def test_hallazgo15_revertir_deshace_por_id_no_por_posicion(proy, motor, diario):
    antes = (proy / "mod.py").read_bytes()
    r = arnes.aplicar([Edicion("mod.py", "return a + b", "return b + a")], proy, motor, diario, si, verificar=False)
    # Otra escritura posterior en la misma sesión, ajena a ese resultado.
    arnes.aplicar([Edicion("otro.py", "", "X = 1\n")], proy, motor, diario, si, verificar=False)
    assert "Revertí" in arnes.revertir(r)
    assert (proy / "mod.py").read_bytes() == antes
    assert (proy / "otro.py").exists()

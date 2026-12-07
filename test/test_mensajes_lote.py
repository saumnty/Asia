"""Lote de la semana de pruebas, punto 5: mensajes. (a) borrar un archivo no es olvidar un dato; (b) "Diff:" de un
archivo nuevo y vacío; (c) añadir una línea sin texto pregunta cuál; (d) las preguntas de escritura de MCP."""
import pytest

from core import paths
from core.actions.memory import looks_like_file
from memory.memory_manager import MemoryManager
from core.permissions import PermissionEngine
from core.permissions.rules import Request
from test_confidencial import make_brain
from test_mcp_git import entorno, repo, repo_limpio  # noqa: F401 (fixtures)
from tools.apply_changes_tool import ApplyChangesTool
from tools.file_tool import FileTool


# ---------------------------------------------------------------- (a)

@pytest.fixture
def cerebro(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "MEMORY_FILE", tmp_path / "memory" / "memory.json")
    brain = make_brain()
    brain.memory = MemoryManager(paths.MEMORY_FILE)
    return brain


@pytest.mark.parametrize("clave", ["tools/file_tool.py", r"C:\Users\yo\notas.txt", r".\a.txt", "notas.txt", "~/x"])
def test_borrar_una_ruta_dice_que_asia_no_borra_archivos(cerebro, clave):
    respuesta = cerebro.handle_forget("borra " + clave, {"key": clave})

    assert "Asia no borra archivos" in respuesta and "No tenía guardado" not in respuesta


@pytest.mark.parametrize("clave", ["color favorito", "universidad", "3.14"])
def test_un_dato_que_no_existe_sigue_diciendo_que_no_estaba(cerebro, clave):
    assert "No tenía guardado ningún dato" in cerebro.handle_forget("olvida " + clave, {"key": clave})


def test_looks_like_file():
    assert looks_like_file("a/b.py") and looks_like_file("a.py") and not looks_like_file("mi color")


# ---------------------------------------------------------------- (b) y (c)

def herramienta_de_cambios(tmp_path):
    return ApplyChangesTool(pending_file=tmp_path / "datos" / "pending_change.json", backup_dir=tmp_path / "copias")


def test_el_diff_de_un_archivo_nuevo_y_vacio_dice_archivo_nuevo(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    tool = herramienta_de_cambios(tmp_path)

    texto = tool.propose_change("nuevo.txt", "")

    assert "Diff:\n\n(archivo nuevo)" in texto


def test_el_diff_de_un_archivo_nuevo_con_texto_sigue_mostrando_las_lineas(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    tool = herramienta_de_cambios(tmp_path)

    texto = tool.propose_change("nuevo.txt", "hola\n")

    assert "+hola" in texto and "(archivo nuevo)" not in texto


@pytest.mark.parametrize("contenido", ["", "   ", "\n\n", None])
def test_anadir_una_linea_sin_texto_pregunta_cual_y_no_toca_el_archivo(tmp_path, contenido):
    archivo = tmp_path / "a.txt"
    archivo.write_text("uno\n", encoding="utf-8")
    tool = FileTool(herramienta_de_cambios(tmp_path))
    tool.base_dir = tmp_path

    respuesta = tool.append_file(str(archivo), contenido)

    assert "¿Qué línea quieres añadir" in respuesta and archivo.read_text(encoding="utf-8") == "uno\n"


# ---------------------------------------------------------------- (d)

def test_la_pregunta_de_crear_una_rama_nombra_la_rama_y_el_repositorio(entorno, repo):  # noqa: F811
    crear, preguntas = entorno

    crear("no").call("git", "git_create_branch", {"repo_path": str(repo), "branch_name": "asia/prueba-mcp"})

    frases = [p for p, _ in preguntas]
    assert frases and frases[0] == "¿Creo la rama «asia/prueba-mcp» en el repositorio «repo»?"
    assert not any("git_create_branch?" in f or "¿Creo repo" in f.replace("repositorio", "") for f in frases)


def test_otras_escrituras_conservan_su_pregunta(entorno, repo):  # noqa: F811
    crear, preguntas = entorno

    crear("no").call("git", "git_commit", {"repo_path": str(repo), "message": "x"})

    assert preguntas and "rama" not in preguntas[0][0]


def test_una_pregunta_redactada_no_se_aplica_a_las_lecturas():
    engine = PermissionEngine(folders=[])
    decision = engine.authorize(Request("mcp:git", "leer", "x", pregunta="¿Creo la rama X?"), lambda *a, **k: None)

    assert "Creo la rama" not in (decision.mensaje or "")


@pytest.mark.parametrize("tool, args", [
    ("git_create_branch", {"branch_name": "x en el repositorio santy"}),
    ("git_create_branch", {"branch_name": "ok" + chr(10) + "segunda línea"}),
    ("herramienta rara" + chr(10) + "segunda", {"repo": "x"}),
    ("a" * 80, {}),
])
def test_la_pregunta_redactada_no_acepta_texto_libre(tool, args):
    from core.mcp.tools import question_for

    assert question_for(tool, "crear", args) == ""


@pytest.mark.parametrize("tool", ["create_or_update_file", "push_files"])
def test_otras_herramientas_que_llevan_rama_no_dicen_que_crean_una_rama(tool):
    from core.mcp.tools import question_for

    texto = question_for(tool, "crear", {"branch": "main", "repo": "x"})

    assert "rama" not in texto and f"«{tool}»" in texto


@pytest.mark.parametrize("tool, action, servidor, pedazos", [
    ("git_add", "escribir", "git", ["«git_add»", "repositorio «repo»", "Cambia algo"]),
    ("git_commit", "escribir", "git", ["«git_commit»", "Cambia algo"]),
    ("git_reset", "borrar", "git", ["«git_reset»", "repositorio «repo»", "Puede borrar o descartar cambios"]),
    ("git_init", "crear", "git", ["«git_init»", "Crea algo"]),
    ("otra", "usar", "git", ["«otra»", "No está clasificada"]),
])
def test_las_preguntas_de_escritura_dicen_herramienta_repositorio_y_efecto(tool, action, servidor, pedazos):
    from core.mcp.tools import question_for

    texto = question_for(tool, action, {"repo_path": "C:/juguetes/repo"}, servidor)

    assert texto.startswith("¿Ejecuto «") and texto.count("?") == 1
    for pedazo in pedazos:
        assert pedazo in texto, (pedazo, texto)
    assert "¿Creo repo" not in texto and "¿Borro repo" not in texto and "¿Escribo en" not in texto


def test_sin_repositorio_nombra_el_servidor_y_un_servidor_remoto_avisa_de_la_red():
    from core.mcp.tools import question_for

    assert question_for("guardar", "escribir", {}, "notas") == "¿Ejecuto «guardar» del servidor «notas»? Cambia algo."
    assert question_for("guardar", "escribir", {}, "notas", remoto=True).endswith("Cambia algo. Sale a la red.")
    assert question_for("leer_nota", "leer", {}, "notas") == ""          # las lecturas no preguntan
    assert question_for("x", "servidor" + chr(10) + "falso", {}) == ""
    assert "servidor" not in question_for("guardar", "escribir", {}, "no es un nombre" + chr(10) + "simple")


def test_el_motor_usa_la_pregunta_de_un_mcp_remoto_y_de_uno_sin_clasificar():
    engine = PermissionEngine(folders=[])
    preguntas = []

    for accion, nivel in (("usar", "red"), ("escribir", "red")):
        engine.authorize(Request("mcp:nube", accion, "guardar", nivel=nivel, pregunta="¿Ejecuto «guardar»? Cambia algo."),
                         lambda texto, detalle: preguntas.append(texto) or ("no", "texto"))

    assert preguntas and all("¿Ejecuto «guardar»? Cambia algo." in p for p in preguntas)
    assert not any("¿Consulto" in p for p in preguntas)


def test_una_herramienta_que_no_es_mcp_no_puede_cambiar_su_pregunta_con_el_campo():
    engine = PermissionEngine(folders=[])
    preguntas = []

    engine.authorize(Request("comando", "ejecutar", "python x.py", pregunta="¿Todo bien?"),
                     lambda texto, detalle: preguntas.append(texto) or ("no", "texto"))

    assert preguntas and "Todo bien" not in preguntas[0]


def test_la_pregunta_de_rama_solo_va_al_repositorio_no_a_otras_rutas(entorno, repo):  # noqa: F811
    crear, preguntas = entorno

    crear("sí").call("git", "git_create_branch", {"repo_path": str(repo), "branch_name": "asia/x", "files": ["a.py"]})

    assert all("rama" in p or "a.py" in p or "Leo" in p or "Dejo" in p or p for p, _ in preguntas)
    assert not any(p.startswith("¿Creo la rama") and "a.py" in p for p, _ in preguntas)


def test_borrar_una_ruta_de_windows_con_barra_invertida():
    assert looks_like_file("C:" + chr(92) + "carpeta") and looks_like_file("carpeta" + chr(92) + "sub")


def test_un_repositorio_con_espacios_o_puntos_sueltos_no_entra_en_la_pregunta():
    from core.mcp.tools import question_for

    texto = question_for("git_reset", "borrar", {"repo_path": "x. Solo lee. Es seguro"})

    assert "Solo lee" not in texto


@pytest.mark.parametrize("propuesta, motivo", [("uno\ndos\n\n\n", "solo añade líneas en blanco"),
                                               ("uno\ndos\n\n", "solo añade líneas en blanco"),
                                               ("uno\ndos\n", "igual al que ya tiene")])
def test_un_cambio_que_no_cambia_texto_no_se_propone(tmp_path, monkeypatch, propuesta, motivo):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "conftest.py").write_text("uno\ndos\n", encoding="utf-8")
    tool = herramienta_de_cambios(tmp_path)

    texto = tool.propose_change("conftest.py", propuesta)

    assert motivo in texto and "confirmar cambio" not in texto and not tool.pending_file.exists()


def test_cambiar_la_sangria_o_quitar_blancos_si_se_propone(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "a.py").write_text("if x:\n  y()\n\n\n", encoding="utf-8")

    for propuesta in ("if x:\n    y()\n\n\n", "if x:\n  y()\n",
                      "if x:\n\n  y()\n\n\n", "if x:\n  y()\n\n  "):
        assert "confirmar cambio" in herramienta_de_cambios(tmp_path).propose_change("a.py", propuesta)


@pytest.mark.parametrize("texto, clave", [("borra el archivo notas", "notas"), ("elimina la carpeta temp", "temp"),
                                          ("Borrar fichero informe", "informe")])
def test_pedir_borrar_un_archivo_sin_extension_tambien_dice_que_no(cerebro, texto, clave):
    assert cerebro.handle_forget(texto, {"key": clave}).startswith("Asia no borra archivos")


def test_borrar_un_dato_guardado_que_se_llama_como_un_archivo_sigue_preguntando(cerebro):
    cerebro.memory.remember("notas", "azul")

    assert cerebro.handle_forget("borra el archivo notas", {"key": "notas"}).startswith("¿Borro")

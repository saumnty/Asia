import json
import os
import sys
from pathlib import Path

import pytest

from core import paths
from core.permissions import (DINERO, LIBRE, PREGUNTAR, PROHIBIDO, PermissionEngine, Request, Rule, parse_answer)
from core.permissions import audit
from core.permissions.answers import CARPETA, SESION, SIEMPRE, UNA_VEZ


@pytest.fixture
def work(tmp_path):
    folder = tmp_path / "proyecto"
    (folder / "core").mkdir(parents=True)
    (folder / "core" / "brain.py").write_text("x = 1\n", encoding="utf-8")
    return folder


@pytest.fixture
def engine(work, tmp_path):
    return PermissionEngine(folders=[work], project_root=tmp_path / "asia")


def log_entries():
    return audit.recent_entries(limit=0)


def file_req(action, target, **kw):
    return Request("archivo", action, target, **kw)


# ---------------------------------------------------------------- niveles por defecto

def test_leer_dentro_es_libre(engine):
    assert engine.check(file_req("leer", "core/brain.py")).efecto == LIBRE


def test_leer_fuera_pregunta(engine, tmp_path):
    (tmp_path / "otra.txt").write_text("hola", encoding="utf-8")
    decision = engine.check(file_req("leer", str(tmp_path / "otra.txt")))
    assert decision.efecto == PREGUNTAR
    assert decision.pregunta == "¿Leo otra.txt, fuera de la carpeta de trabajo?"


def test_crear_nuevo_dentro_es_libre_y_sobrescribir_pregunta(engine):
    assert engine.check(file_req("crear", "nuevo.py", existe=False)).efecto == LIBRE
    decision = engine.check(file_req("escribir", "core/brain.py", existe=True))
    assert decision.efecto == PREGUNTAR
    assert decision.pregunta == "¿Escribo en brain.py?"


def test_crear_fuera_pregunta(engine, tmp_path):
    assert engine.check(file_req("crear", str(tmp_path / "fuera.py"), existe=False)).efecto == PREGUNTAR


def test_borrar_avisa_que_no_se_deshace(engine):
    decision = engine.check(file_req("borrar", "core/brain.py"))
    assert decision.pregunta == "Esto no se puede deshacer. ¿Borro brain.py?"


def test_acciones_de_asia_por_nivel(engine):
    assert engine.check(Request("asia", "read_file", "core/brain.py")).efecto == LIBRE
    assert engine.check(Request("asia", "add_task")).efecto == LIBRE
    assert engine.check(Request("asia", "apply_change", "core/brain.py")).efecto == PREGUNTAR
    assert engine.check(Request("asia", "run_sandbox")).pregunta.endswith("¿Ejecuto el código en el sandbox?")


def test_accion_desconocida_se_trata_como_red(engine):
    decision = engine.check(Request("mcp:raro", "hacer_algo", "x"))
    assert decision.nivel == "red" and decision.efecto == PREGUNTAR


# ---------------------------------------------------------------- políticas fijas

@pytest.mark.parametrize("name", [".env", ".env.local", "servidor.key", "cert.pem", "id_rsa", "id_ed25519.pub"])
def test_secretos_prohibidos_para_leer_y_escribir(engine, work, name):
    (work / name).write_text("secreto", encoding="utf-8")
    assert engine.check(file_req("leer", name)).regla == "secretos"
    assert engine.check(file_req("escribir", name)).efecto == PROHIBIDO


def test_archivos_protegidos(tmp_path):
    root = tmp_path / "asia"
    (root / "config").mkdir(parents=True)
    (root / "memory").mkdir()
    engine = PermissionEngine(folders=[root], project_root=root)

    assert engine.check(file_req("escribir", "config/settings.json")).efecto == PROHIBIDO
    assert engine.check(file_req("leer", "config/settings.json")).efecto == PROHIBIDO
    assert engine.check(file_req("escribir", "config/apps.json")).efecto == PROHIBIDO
    assert engine.check(file_req("leer", "config/apps.json")).efecto == LIBRE
    assert engine.check(file_req("escribir", "memory/memory.json")).regla == "protegido"
    assert engine.check(Request("asia", "remember")).efecto == LIBRE
    assert engine.check(Request("asia", "remember", "C:/Users/x/notas.txt")).efecto != LIBRE


def test_regla_libre_no_abre_una_politica(tmp_path):
    root = tmp_path / "asia"
    (root / "config").mkdir(parents=True)
    engine = PermissionEngine(folders=[root], project_root=root, rules=[Rule("todo", LIBRE)])
    assert engine.check(file_req("escribir", "config/settings.json")).efecto == PROHIBIDO


def test_git_y_git_push(engine, work):
    (work / ".git").mkdir()
    assert engine.check(file_req("escribir", ".git/config")).regla == "git"
    assert engine.check(Request("comando", "ejecutar", "git push origin main")).regla == "git-push"


def test_archivo_grande_no_se_lee(engine, work):
    (work / "grande.log").write_bytes(b"x" * 1_000_001)
    assert engine.check(file_req("leer", "grande.log")).regla == "tamano"


@pytest.mark.parametrize("name", ["a.docx", "a.xlsx", "a.pptx", "a.pdf", "A.PDF", "a.Docx", "a.XLSX"])
def test_documento_hasta_10_mb_se_lee(engine, work, name):
    (work / name).write_bytes(b"x" * (3 * 1024 * 1024))
    decision = engine.check(file_req("leer", name))
    assert decision.efecto == LIBRE and decision.regla != "tamano"

    (work / name).write_bytes(b"x" * (10 * 1024 * 1024 + 1))
    decision = engine.check(file_req("leer", name))
    assert decision.efecto == PROHIBIDO and decision.regla == "tamano" and "10 MB" in decision.motivo


@pytest.mark.parametrize("name", ["a.txt", "a.TXT", "a.odt", "a.epub", "a.doc", "a.pdf.txt", "docx", "a.zip"])
def test_el_resto_sigue_en_1_mb(engine, work, name):
    (work / name).write_bytes(b"x" * (3 * 1024 * 1024))
    decision = engine.check(file_req("leer", name))
    assert decision.efecto == PROHIBIDO and decision.regla == "tamano" and "1 MB" in decision.motivo


def test_limite_de_documentos_coincide_con_formatos():
    from core import formatos
    from core.permissions import engine as motor
    assert motor.MAX_READ_BYTES == 1_000_000
    assert motor.MAX_READ_BYTES_DOCUMENTO == formatos.MAX_BYTES_DOCUMENTO == 10 * 1024 * 1024
    assert motor.DOCUMENT_SUFFIXES == {".docx", ".xlsx", ".pptx", ".pdf"}
    assert {s for s in formatos.EXTENSIONES if formatos.limite_bytes("a" + s) == formatos.MAX_BYTES_DOCUMENTO}         == motor.DOCUMENT_SUFFIXES


@pytest.mark.skipif(os.name == "nt", reason="crear enlaces en Windows pide permisos de administrador")
def test_enlace_que_escapa_no_se_escribe(engine, work, tmp_path):
    (tmp_path / "fuera").mkdir()
    (work / "atajo").symlink_to(tmp_path / "fuera", target_is_directory=True)
    assert engine.check(file_req("escribir", "atajo/x.py")).regla == "enlace"


def test_emocional_nunca_sale(engine):
    request = Request("proveedor", "enviar", "gemini", etiquetas=frozenset({"emocional"}))
    engine.mode = "abierto"
    assert engine.check(request).regla == "emocional"


# ---------------------------------------------------------------- comandos

@pytest.mark.parametrize("command", [
    "pytest", "pytest -q test/test_x.py", f"{sys.executable} -m pytest -q", "python -m pytest -q -p no:cacheprovider",
    f"{sys.executable} -m py_compile a.py", "ruff check core", "pytest -q -k suma test_calc.py::test_suma",
])
def test_comandos_permitidos(engine, command):
    assert engine.check(Request("comando", "ejecutar", command)).efecto == LIBRE


@pytest.mark.parametrize("command", ["pytest; del x", "pytest && curl x", "pytest > salida.txt", "rm -rf x",
                                     "python script.py", "pytest $(evil)"])
def test_comandos_que_preguntan(engine, command):
    assert engine.check(Request("comando", "ejecutar", command)).efecto == PREGUNTAR


def test_pip_install_solo_una_vez(engine):
    request = Request("comando", "ejecutar", "python -m pip install numpy")
    assert engine.check(request).efecto == PREGUNTAR
    result = engine.answer("sí a todo", via="texto")
    assert result.permitido and result.alcance == UNA_VEZ
    assert engine.check(request).efecto == PREGUNTAR


# ---------------------------------------------------------------- red y modo confidencial

def test_red_segun_etiquetas_y_modo(engine):
    user_only = Request("proveedor", "enviar", "gemini", etiquetas=frozenset({"usuario"}))
    with_file = Request("proveedor", "enviar", "gemini", etiquetas=frozenset({"usuario", "archivo"}))
    download = Request("red", "descargar", "modelo.gguf")

    assert engine.check(user_only).efecto == PREGUNTAR          # desde el 21-dic nada sale sin tu sí, aunque solo lleve lo que escribiste
    assert engine.check(with_file).efecto == PREGUNTAR

    engine.mode = "abierto"
    assert engine.check(user_only).efecto == LIBRE              # el modo abierto lo eliges tú para que no pregunte
    assert engine.check(with_file).efecto == LIBRE
    assert engine.check(download).efecto == PREGUNTAR

    engine.mode = "local"
    assert engine.check(user_only).regla == "modo-local"


def test_contenido_local_solo_una_vez(engine):
    request = Request("proveedor", "enviar", "gemini", etiquetas=frozenset({"archivo"}))
    engine.check(request)
    result = engine.answer("sí en esta sesión", via="texto")
    assert result.permitido and result.alcance == UNA_VEZ
    assert "una vez" in result.mensaje
    assert engine.check(request).efecto == PREGUNTAR


def test_modo_desconocido():
    with pytest.raises(ValueError):
        PermissionEngine(mode="raro")


# ---------------------------------------------------------------- reglas

def test_precedencia_prohibido_preguntar_libre(engine):
    engine.rules = [Rule("libre-core", LIBRE, "archivo", "escribir", "core/**"),
                    Rule("pregunta-brain", PREGUNTAR, "archivo", "escribir", "brain.py")]
    assert engine.check(file_req("escribir", "core/otro.py")).regla == "libre-core"
    assert engine.check(file_req("escribir", "core/brain.py")).regla == "pregunta-brain"

    engine.rules.append(Rule("no-core", PROHIBIDO, "archivo", "*", "core/**"))
    assert engine.check(file_req("escribir", "core/otro.py")).efecto == PROHIBIDO
    assert engine.check(file_req("leer", "core/brain.py")).efecto == PROHIBIDO


def test_regla_libre_no_vale_para_dinero(engine):
    engine.rules = [Rule("todo", LIBRE)]
    assert engine.check(Request("servicio", "pagar", "openrouter", importe=1)).efecto == PREGUNTAR


def test_regla_por_herramienta_mcp(engine):
    engine.rules = [Rule("gh-lectura", LIBRE, "mcp:github", "leer"),
                    Rule("gh-nada-mas", PROHIBIDO, "mcp:github", "borrar")]
    assert engine.check(Request("mcp:github", "leer", "issues")).efecto == LIBRE
    assert engine.check(Request("mcp:github", "borrar", "repo")).efecto == PROHIBIDO
    assert engine.check(Request("mcp:github", "escribir", "issue")).efecto == PREGUNTAR


def test_regla_con_efecto_invalido():
    with pytest.raises(ValueError):
        Rule("x", "quizas")
    with pytest.raises(ValueError):
        Rule.from_dict({"id": "x", "efecto": "libre", "otra": 1})


def test_reglas_del_archivo(work, tmp_path):
    config = tmp_path / "permisos.json"
    config.write_text(json.dumps({"reglas": [{"id": "no-docs", "efecto": "prohibido", "objetivo": "docs/**"}]}),
                      encoding="utf-8")
    engine = PermissionEngine(folders=[work], config_path=config, project_root=tmp_path)
    assert engine.check(file_req("leer", "docs/a.md")).regla == "no-docs"


def test_archivo_de_reglas_roto_es_error(work, tmp_path):
    config = tmp_path / "permisos.json"
    config.write_text(json.dumps({"reglaz": []}), encoding="utf-8")
    with pytest.raises(ValueError):
        PermissionEngine(folders=[work], config_path=config)


# ---------------------------------------------------------------- respuestas

@pytest.mark.parametrize("text, si, scope", [
    ("sí", True, UNA_VEZ), ("Sí.", True, UNA_VEZ), ("dale", True, UNA_VEZ), ("confirmar cambio", True, UNA_VEZ),
    ("confirmar ejecución", True, UNA_VEZ), ("no", False, UNA_VEZ), ("cancelar", False, UNA_VEZ),
    ("sí en esta sesión", True, SESION), ("sí a todo", True, SESION), ("sí, siempre", True, SIEMPRE),
    ("sí a todo en core/", True, CARPETA),
])
def test_parse_answer(text, si, scope):
    answer = parse_answer(text)
    assert answer.si is si and answer.alcance == scope


@pytest.mark.parametrize("text", ["explícame brain.py", "si quieres luego", ""])
def test_otra_cosa_no_es_respuesta(text):
    assert parse_answer(text) is None


def test_carpeta_de_la_respuesta():
    assert parse_answer("Sí, a todo en la carpeta core\\actions").carpeta == "core/actions"


def test_si_una_vez_no_se_recuerda(engine):
    request = file_req("escribir", "core/brain.py", existe=True)
    engine.check(request)
    assert engine.answer("sí", via="voz").permitido
    assert engine.check(request).efecto == PREGUNTAR


def test_si_en_la_sesion_vale_para_ese_objetivo(engine):
    engine.check(file_req("escribir", "core/brain.py", existe=True))
    engine.answer("sí en esta sesión", via="voz")
    assert engine.check(file_req("escribir", "core/brain.py", existe=True)).regla == "permiso:sesion"
    assert engine.check(file_req("escribir", "core/otro.py", existe=True)).efecto == PREGUNTAR


def test_si_a_todo_en_carpeta(engine):
    engine.check(file_req("escribir", "core/brain.py", existe=True))
    assert engine.answer("sí a todo en core/", via="voz").alcance == CARPETA
    assert engine.check(file_req("escribir", "core/otro.py", existe=True)).efecto == LIBRE
    assert engine.check(file_req("escribir", "README.md", existe=True)).efecto == PREGUNTAR
    assert engine.check(file_req("borrar", "core/otro.py")).efecto == PREGUNTAR


def test_permiso_no_abre_regla_prohibida(engine):
    engine.check(file_req("escribir", "core/brain.py", existe=True))
    engine.answer("sí a todo", via="texto")
    engine.rules = [Rule("cerrado", PROHIBIDO, "archivo", "escribir", "core/**")]
    assert engine.check(file_req("escribir", "core/brain.py", existe=True)).efecto == PROHIBIDO


def test_no_y_otro_mensaje_niegan(engine):
    engine.check(file_req("escribir", "core/brain.py", existe=True))
    assert engine.answer("no", via="voz").permitido is False
    assert engine.pending is None

    engine.check(file_req("escribir", "core/brain.py", existe=True))
    result = engine.answer("mejor explícame otra cosa")
    assert result.permitido is False and result.mensaje == ""
    assert log_entries()[-1]["decidio"] == "sin-respuesta"


def test_sin_pregunta_pendiente(engine):
    assert engine.answer("sí") is None


def test_siempre_solo_por_texto_y_se_guarda(engine, tmp_path):
    request = file_req("escribir", "core/brain.py", existe=True)
    engine.check(request)
    result = engine.answer("sí, siempre", via="voz")
    assert result.alcance == SESION and "por escrito" in result.mensaje
    assert not paths.PERMISSIONS_FILE.exists()

    engine.check(file_req("escribir", "core/otro.py", existe=True))
    assert engine.answer("sí, siempre", via="texto").alcance == SIEMPRE
    saved = json.loads(paths.PERMISSIONS_FILE.read_text(encoding="utf-8"))
    assert len(saved["siempre"]) == 1 and saved["siempre"][0]["objetivo"].endswith("core/otro.py")
    assert Path(saved["siempre"][0]["objetivo"]).is_absolute()

    fresh = PermissionEngine(folders=engine.folders, project_root=tmp_path / "asia")
    assert fresh.check(file_req("escribir", "core/otro.py", existe=True)).regla == "permiso:siempre"
    assert fresh.revoke_always(1).objetivo.endswith("core/otro.py")
    assert fresh.revoke_always(1) is None
    assert PermissionEngine(folders=engine.folders).check(
        file_req("escribir", "core/otro.py", existe=True)).efecto == PREGUNTAR


def test_siempre_no_vale_para_red(engine):
    engine.check(Request("red", "consultar", "es.wikipedia.org", etiquetas=frozenset({"usuario"})))
    assert engine.answer("sí, siempre", via="texto").alcance == SESION


def test_dinero_por_voz_no_basta(engine):
    request = Request("servicio", "pagar", "openrouter", importe=2.5)
    decision = engine.check(request)
    assert decision.nivel == DINERO
    assert decision.pregunta == "Esto no se puede deshacer. ¿Pago 2.5 USD en openrouter?"

    first = engine.answer("sí", via="voz")
    assert first.permitido is None and "por escrito" in first.mensaje
    assert engine.answer("sí", via="texto").permitido is True

    engine.check(request)
    engine.answer("sí", via="voz")
    assert engine.answer("sí", via="voz").permitido is False


def test_dinero_nunca_se_recuerda(engine):
    request = Request("servicio", "pagar", "openrouter", importe=1)
    engine.check(request)
    assert engine.answer("sí a todo", via="texto").alcance == UNA_VEZ
    assert engine.check(request).efecto == PREGUNTAR


def test_pregunta_de_otro_origen(engine):
    decision = engine.check(file_req("escribir", "core/brain.py", existe=True, origen="M"))
    assert decision.pregunta == "M pide: ¿Escribo en brain.py?"


# ---------------------------------------------------------------- sin nadie presente y authorize

def test_desatendido_niega_lo_que_preguntaria(engine):
    engine.attended = False
    decision = engine.check(file_req("escribir", "core/brain.py", existe=True))
    assert decision.efecto == PROHIBIDO and decision.regla == "desatendido"
    assert engine.check(file_req("leer", "core/brain.py")).efecto == LIBRE
    assert log_entries()[0]["decidio"] == "sin-respuesta"


def test_authorize_con_y_sin_pregunta(engine):
    asked = []

    def ask(question, detail):
        asked.append((question, detail))
        return "sí", "texto"

    request = file_req("escribir", "core/brain.py", existe=True, detalle="+1 -1")
    assert engine.authorize(request, ask).permitido
    assert asked == [("¿Escribo en brain.py?", "+1 -1")]
    assert engine.authorize(request).permitido is False
    assert engine.authorize(file_req("leer", "core/brain.py")).permitido


def test_authorize_dinero_reintenta_por_texto(engine):
    replies = iter([("sí", "voz"), ("sí", "texto")])
    result = engine.authorize(Request("servicio", "pagar", "x", importe=1), lambda q, d: next(replies))
    assert result.permitido


# ---------------------------------------------------------------- bitácora

def test_bitacora_sin_contenido_ni_secretos(engine, tmp_path):
    secret = "AIza" + "B" * 35
    engine.check(Request("comando", "ejecutar", f"pytest --key {secret}"))
    engine.check(file_req("escribir", "core/brain.py", existe=True, detalle="CONTENIDO SECRETO", sha256="abc"))
    engine.answer("sí", via="voz")
    (tmp_path / "fuera.txt").write_text("x", encoding="utf-8")
    engine.check(file_req("leer", str(tmp_path / "fuera.txt")))
    engine.answer("no", via="texto")

    raw = paths.PERMISSIONS_AUDIT_FILE.read_text(encoding="utf-8")
    assert secret not in raw and "CONTENIDO SECRETO" not in raw and str(tmp_path) not in raw

    entries = log_entries()
    assert [e["decision"] for e in entries] == ["preguntar→no", "preguntar→si", "preguntar→no"]
    write = entries[1]
    assert write["decidio"] == "usuario:voz" and write["alcance"] == UNA_VEZ and write["sha256"] == "abc"
    assert write["parametros"]["objetivo"] == "core/brain.py" and write["sesion"] == engine.session
    assert entries[2]["parametros"]["objetivo"] == "fuera.txt"
    assert set(write) >= {"fecha", "sesion", "origen", "herramienta", "accion", "parametros", "nivel",
                          "etiquetas", "decision", "decidio", "alcance", "deshacer", "sha256"}


def test_resumen_de_la_bitacora(engine):
    assert "vacía" in audit.summary()
    engine.check(file_req("leer", "core/brain.py"))
    text = audit.summary()
    assert "archivo/leer · core/brain.py · leer · permitir (regla:nivel:leer)" in text


def test_ninguna_decision_dice_que_decidio_el_modelo(engine):
    engine.check(file_req("leer", "core/brain.py"))
    engine.check(file_req("escribir", "core/brain.py", existe=True))
    engine.answer("sí")
    assert all(not e["decidio"].startswith(("modelo", "llm")) for e in log_entries())

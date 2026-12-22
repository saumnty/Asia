"""Bloque 2 del maratón 2: /permisos, /deshacer y /mcp sobre el motor (detrás del flag asia_2_0)."""
import json
import os
import sys
from datetime import datetime, timedelta

import pytest

from core import paths
from core.comandos2 import Comandos2, enabled
from core.mcp.client import StdioClient
from core.mcp.tools import FILES_SERVER, MCPHub, files_server
from core.permissions import PermissionEngine, Request
from core.permissions.undo import UndoJournal, write_file

ON = {"asia_2_0": True}


def yes(question, detail):
    return "sí", "texto"


def no(question, detail):
    return "no", "texto"


@pytest.fixture
def work(tmp_path):
    folder = tmp_path / "proyecto"
    folder.mkdir()
    (folder / "a.txt").write_bytes(b"uno\n")
    return folder


@pytest.fixture
def engine(work):
    return PermissionEngine(folders=[work])


def commands(engine, ask=yes, **kw):
    return Comandos2(engine, ask=ask, settings=ON, **kw)


# ------------------------------------------------------------ flag

def test_flag_apagado_por_defecto(engine):
    assert not enabled({}) and not enabled(None) and enabled(ON)
    assert Comandos2(engine).handle("/permisos") is None
    defaults = json.loads((paths.CONFIG_DIR / "defaults.json").read_text(encoding="utf-8"))
    assert defaults.get("asia_2_0") is True


def test_otros_textos_no_son_estos_comandos(engine):
    c = commands(engine)
    assert c.handle("/modelo") is None and c.handle("hola") is None and c.handle("") is None


# ------------------------------------------------------------ /permisos

def test_permisos_resumen_y_revocar(engine, work):
    c = commands(engine)
    assert "Modo: normal" in c.handle("/permisos") and "ninguno" in c.handle("/permisos")

    request = Request("archivo", "escribir", str(work / "a.txt"), existe=True)
    engine.check(request)
    engine.answer("sí, siempre", "texto")
    engine.check(Request("archivo", "escribir", str(work / "b.txt"), existe=True))
    engine.answer("sí en esta sesión", "texto")

    text = c.handle("/permisos")
    assert "1. archivo/escribir" in text and "a.txt" in text and "Permisos de esta sesión: 1" in text
    assert str(work) not in text   # rutas relativas a la carpeta de trabajo

    assert "Quitado" in c.handle("/permisos revocar 1")
    assert engine.permanent_grants() == []
    assert "No hay" in c.handle("/permisos revocar 1")
    assert "Quité 1" in c.handle("/permisos revocar sesion") and engine.grants == []
    assert "Uso" in c.handle("/permisos revocar x")


def test_permisos_log(engine, work):
    c = commands(engine)
    assert "No hay decisiones" in c.handle("/permisos log")
    engine.authorize(Request("archivo", "leer", str(work / "a.txt")))
    text = c.handle("/permisos log 5")
    assert "archivo/leer" in text and "a.txt" in text
    assert "Uso" in c.handle("/permisos log 0") and "Uso" in c.handle("/permisos log mil")


# ------------------------------------------------------------ deshacer (diario)

def test_escribir_y_deshacer_un_cambio(engine, work):
    journal = UndoJournal(session=engine.session)
    assert write_file(engine, journal, work / "a.txt", "dos\n", ask=yes).permitido
    assert (work / "a.txt").read_text(encoding="utf-8") == "dos\n"

    c = commands(engine, journal=journal)
    assert "Deshecho: a.txt" in c.handle("/deshacer")
    assert (work / "a.txt").read_text(encoding="utf-8") == "uno\n"
    assert "No hay nada" in c.handle("/deshacer")


def test_deshacer_un_archivo_nuevo_lo_borra(engine, work):
    journal = UndoJournal(session=engine.session)
    write_file(engine, journal, work / "nuevo.py", "x = 1\n", ask=yes)
    assert (work / "nuevo.py").exists()
    assert "Deshecho" in commands(engine, journal=journal).handle("/deshacer")
    assert not (work / "nuevo.py").exists()


def test_deshacer_varias_en_orden_inverso(engine, work):
    journal = UndoJournal(session=engine.session)
    for text in ("dos\n", "tres\n", "cuatro\n"):
        write_file(engine, journal, work / "a.txt", text, ask=yes)
    c = commands(engine, journal=journal)
    out = c.handle("/deshacer 2")
    # un solo paso por archivo: tres escrituras del mismo archivo vuelven de una vez a como estaba antes de la primera
    assert out.count("Deshecho") == 1
    assert (work / "a.txt").read_text(encoding="utf-8") == "uno\n"
    assert "No hay nada que deshacer" in c.handle("/deshacer")


def test_deshacer_varios_archivos_en_orden_inverso(engine, work):
    journal = UndoJournal(session=engine.session)
    write_file(engine, journal, work / "a.txt", "dos\n", ask=yes)
    write_file(engine, journal, work / "b.txt", "nuevo\n", ask=yes)
    c = commands(engine, journal=journal)
    out = c.handle("/deshacer 2")
    assert out.count("Deshecho") == 2 and not (work / "b.txt").exists()
    assert (work / "a.txt").read_text(encoding="utf-8") == "uno\n"


def test_si_cambio_despues_propone_el_diff(engine, work):
    journal = UndoJournal(session=engine.session)
    write_file(engine, journal, work / "a.txt", "dos\n", ask=yes)
    (work / "a.txt").write_text("tocado a mano\n", encoding="utf-8")
    out = commands(engine, journal=journal).handle("/deshacer")
    assert "no lo revierto a ciegas" in out and "+uno" in out and "-tocado a mano" in out
    assert (work / "a.txt").read_text(encoding="utf-8") == "tocado a mano\n"
    assert len(journal.pending()) == 1


def test_deshacer_pregunta_y_un_no_no_revierte(engine, work):
    journal = UndoJournal(session=engine.session)
    write_file(engine, journal, work / "a.txt", "dos\n", ask=yes)
    out = commands(engine, ask=no, journal=journal).handle("/deshacer")
    assert "Deshecho" not in out
    assert (work / "a.txt").read_text(encoding="utf-8") == "dos\n"
    assert len(journal.pending()) == 1


def test_sin_permiso_no_escribe_ni_copia(engine, work):
    journal = UndoJournal(session=engine.session)
    assert not write_file(engine, journal, work / "a.txt", "dos\n", ask=no).permitido
    assert (work / "a.txt").read_text(encoding="utf-8") == "uno\n"
    assert journal.pending() == [] and not journal.copies.exists()


def test_no_escribe_archivos_protegidos(engine, work):
    journal = UndoJournal(session=engine.session)
    assert not write_file(engine, journal, work / ".env", "CLAVE=x\n", ask=yes).permitido
    assert not (work / ".env").exists()


def test_otra_sesion_no_se_deshace(engine, work):
    journal = UndoJournal(session=engine.session)
    write_file(engine, journal, work / "a.txt", "dos\n", ask=yes)
    other = UndoJournal(session="otra")
    assert other.pending() == []


def test_mover_y_deshacer(engine, work):
    journal = UndoJournal(session=engine.session)
    os.replace(work / "a.txt", work / "b.txt")
    journal.record_move(journal.new_id(), work / "a.txt", work / "b.txt")
    assert "Deshecho" in commands(engine, journal=journal).handle("/deshacer")
    assert (work / "a.txt").exists() and not (work / "b.txt").exists()


def test_la_bitacora_enlaza_la_copia(engine, work):
    journal = UndoJournal(session=engine.session)
    write_file(engine, journal, work / "a.txt", "dos\n", ask=yes)
    entry = journal.pending()[0]
    lines = [json.loads(l) for l in paths.PERMISSIONS_AUDIT_FILE.read_text(encoding="utf-8").splitlines()]
    assert any(line["deshacer"] == entry.id for line in lines)
    assert "dos" not in journal.diary.read_text(encoding="utf-8")   # el diario no lleva contenido


def test_purga_copias_viejas(engine, work):
    journal = UndoJournal(session=engine.session)
    write_file(engine, journal, work / "a.txt", "dos\n", ask=yes)
    assert journal.purge(now=datetime.now()) == 0
    assert journal.purge(now=datetime.now() + timedelta(days=31)) == 1


@pytest.mark.parametrize("change", [
    {"id": "../../fuera"}, {"id": "ABC"}, {"tipo": "otro"}, {"ruta": "relativa.txt"},
])
def test_diario_manipulado_no_se_obedece(engine, work, tmp_path, change):
    journal = UndoJournal(session=engine.session)
    write_file(engine, journal, work / "nuevo.txt", "x\n", ask=yes)
    line = json.loads(journal.diary.read_text(encoding="utf-8").splitlines()[0])
    line.update(change)
    journal.diary.write_text(json.dumps(line) + "\n", encoding="utf-8")
    out = commands(engine, journal=journal).handle("/deshacer")
    assert "No deshago esa entrada" in out and (work / "nuevo.txt").exists()


def test_diario_con_ruta_fuera_no_borra(engine, work, tmp_path):
    victim = tmp_path / "victima.txt"
    victim.write_bytes(b"importante\n")
    journal = UndoJournal(session=engine.session)
    write_file(engine, journal, work / "nuevo.txt", "x\n", ask=yes)
    line = json.loads(journal.diary.read_text(encoding="utf-8").splitlines()[0])
    line.update(ruta=str(victim), sha_despues=journal_sha(victim))
    journal.diary.write_text(json.dumps(line) + "\n", encoding="utf-8")
    assert "fuera de la carpeta" in commands(engine, journal=journal).handle("/deshacer")
    assert victim.exists()


def journal_sha(path):
    from core.permissions.undo import file_sha
    return file_sha(path)


def test_uso_de_deshacer(engine):
    assert "Uso" in commands(engine).handle("/deshacer 0")
    assert "Uso" in commands(engine).handle("/deshacer muchas")


# ------------------------------------------------------------ servidor de archivos (MCP)

@pytest.fixture
def tree(work):
    (work / "sub").mkdir()
    (work / "sub" / "b.md").write_text("# hola ñ\n", encoding="utf-8")
    (work / ".env").write_text("CLAVE=secreta\n", encoding="utf-8")
    (work / "clave.pem").write_text("-----\n", encoding="utf-8")
    (work / "bin.dat").write_bytes(b"\x00\x01\x02")
    (work / "grande.txt").write_text("x" * 1_100_000, encoding="utf-8")
    (work / ".git").mkdir()
    (work / ".git" / "config").write_text("[core]\n", encoding="utf-8")
    for folder, name in (("memory", "memory.json"), ("config", "apps.json"), ("logs", "permisos.jsonl")):
        (work / folder).mkdir()
        (work / folder / name).write_text("{}", encoding="utf-8")
    outside = work.parent / "fuera.txt"
    outside.write_text("fuera\n", encoding="utf-8")
    return work


def raw_server(root):
    return StdioClient([sys.executable, "-I", str(FILES_SERVER), str(root)], cwd=root).start()


def test_servidor_directo_niega_todo_lo_de_fuera(tree):
    client = raw_server(tree)
    try:
        assert {t["name"] for t in client.list_tools()} == {"listar", "leer"}
        ok = lambda ruta: client.call_tool("leer", {"ruta": ruta})
        assert ok("a.txt")["content"][0]["text"] == "uno\n"
        assert "ñ" in ok("sub/b.md")["content"][0]["text"]
        for bad in ["../fuera.txt", str(tree.parent / "fuera.txt"), ".env", "clave.pem", "bin.dat", "grande.txt",
                    ".git/config", "sub/../../fuera.txt", "\\\\localhost\\c$\\x", "a.txt:flujo", "CLAVE.PEM.",
                    "memory/memory.json", "config/apps.json", "logs/permisos.jsonl", "CON", "sub/nul.txt",
                    "COM1.log"]:
            result = ok(bad)
            assert result.get("isError"), bad
        listing = client.call_tool("listar", {})["content"][0]["text"]
        assert "a.txt" in listing and "sub/" in listing
        assert ".env" not in listing and "clave.pem" not in listing and ".git" not in listing
        assert client.call_tool("listar", {"ruta": ".."}).get("isError")
    finally:
        client.close()


def test_servidor_no_tiene_herramientas_de_escritura():
    from core.mcp import servidor_archivos
    assert set(servidor_archivos.HANDLERS) == {"listar", "leer"}
    source = FILES_SERVER.read_text(encoding="utf-8")
    assert "write_text" not in source and "write_bytes" not in source and "unlink" not in source


def test_mcp_por_comando(engine, tree):
    c = commands(engine)
    try:
        listing = c.handle("/mcp")
        assert "archivos" in listing and "leer (leer)" in listing
        assert c.handle("/mcp leer a.txt") == "uno\n"
        assert "a.txt" in c.handle("/mcp listar")
        assert "b.md" in c.handle("/mcp listar sub")
        assert "uno" not in c.handle("/mcp leer ../fuera.txt")
        assert "CLAVE" not in c.handle("/mcp leer .env")
        assert "Uso" in c.handle("/mcp leer")
        assert "Uso" in c.handle("/mcp borrar a.txt")
    finally:
        c.close()


def test_mcp_motor_niega_antes_que_el_servidor(engine, tree):
    hub = MCPHub({"archivos": files_server(tree)}, engine)
    try:
        result = hub.call("archivos", "leer", {"ruta": ".env"})
        assert not result.permitido and result.texto == ""
        result = hub.call("archivos", "leer", {"ruta": "a.txt"})
        assert result.permitido and result.texto == "uno\n"
    finally:
        hub.close()


def test_mcp_raiz_fuera_de_la_carpeta_pregunta(tmp_path):
    other = tmp_path / "otra"
    other.mkdir()
    (other / "x.txt").write_text("x\n", encoding="utf-8")
    engine = PermissionEngine(folders=[tmp_path / "proyecto_vacio"])
    hub = MCPHub({"archivos": files_server(other)}, engine)   # sin ask: nadie presente
    try:
        result = hub.call("archivos", "leer", {"ruta": "x.txt"})
        assert not result.permitido
    finally:
        hub.close()


def test_mcp_en_modo_local_sigue_funcionando(work):
    engine = PermissionEngine(folders=[work], mode="local")
    c = commands(engine)
    try:
        assert c.handle("/mcp leer a.txt") == "uno\n"   # local: no sale nada de esta máquina
    finally:
        c.close()


def test_mcp_registra_sin_contenido(engine, tree):
    c = commands(engine)
    try:
        c.handle("/mcp leer a.txt")
    finally:
        c.close()
    log = paths.MCP_AUDIT_FILE.read_text(encoding="utf-8")
    assert '"herramienta": "leer"' in log and "uno" not in log and "a.txt" not in log

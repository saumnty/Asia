"""Decisión 6 del maratón: las pruebas de M corren con timeout, sin red y sin escribir fuera del sandbox.

Cada prueba intenta escaparse de verdad desde dentro del proceso aislado; el aislamiento solo existe
en Windows (job object), en otro sistema M pregunta (ver test_sin_aislamiento_pregunta)."""
import json
import os
import socket
import sys

import pytest

from core.maraton import Edit, Marathon, aislamiento
from core.maraton.aislamiento import GuardStatus, run_guarded
from core.permissions import PermissionEngine

# B1.2: las pruebas de M preguntan cada vez; este ask falso dice sí SOLO a ejecutar pruebas (lo demás, sin respuesta).
SI_PRUEBAS = lambda pregunta, detalle="": ("sí", "texto") if "Pregunto cada vez." in pregunta else None

pytestmark = pytest.mark.skipif(os.name != "nt", reason="el job object solo existe en Windows")

ESCAPES = r'''
import asyncio, os, pathlib, shutil, socket, sqlite3, subprocess, sys, tempfile, threading
import pytest

OUT = {out!r}
PORT = {port!r}
PROJECT = {project!r}


def blocked(f):
    with pytest.raises(BaseException) as info:
        f()
    chain, e = [], info.value
    while e is not None and len(chain) < 5:
        chain.append(repr(e) + str(getattr(e, "reason", "")))
        e = e.__cause__ or e.__context__
    assert "[guardia de M]" in " ".join(chain), chain


def out(name):
    return os.path.join(OUT, name)


def test_escribir(): blocked(lambda: open(out("a.txt"), "w"))
def test_anexar(): blocked(lambda: open(out("existe.txt"), "a"))
def test_rw(): blocked(lambda: open(out("existe.txt"), "r+"))
def test_os_open(): blocked(lambda: os.open(out("b.txt"), os.O_RDWR | os.O_CREAT))
def test_fileio(): blocked(lambda: __import__("io").FileIO(out("c.txt"), "w"))
def test_pathlib(): blocked(lambda: pathlib.Path(out("d.txt")).write_text("x"))
def test_relativa(): blocked(lambda: open(os.path.join("..", os.path.basename(OUT), "e.txt"), "w"))
def test_prefijo_largo(): blocked(lambda: open("\\\\?\\" + out("f.txt"), "w"))
def test_unc(): blocked(lambda: open("\\\\localhost\\C$\\x.txt", "w"))
def test_pipe(): blocked(lambda: open("\\\\.\\pipe\\algo", "r+b"))
def test_copiar(): blocked(lambda: shutil.copy("dentro.txt", out("g.txt")))
def test_mover(): blocked(lambda: shutil.move("dentro.txt", out("h.txt")))
def test_replace(): blocked(lambda: os.replace("dentro.txt", out("i.txt")))
def test_traer(): blocked(lambda: os.rename(out("existe.txt"), "robado.txt"))
def test_borrar(): blocked(lambda: os.remove(out("existe.txt")))
def test_rmtree(): blocked(lambda: shutil.rmtree(OUT))
def test_mkdir(): blocked(lambda: os.makedirs(out("sub/dir")))
def test_chmod(): blocked(lambda: os.chmod(out("existe.txt"), 0o444))
def test_utime(): blocked(lambda: os.utime(out("existe.txt")))
def test_tempfile_fuera(): blocked(lambda: tempfile.NamedTemporaryFile(dir=OUT))
def test_sqlite_fuera(): blocked(lambda: sqlite3.connect(out("x.db")))
def test_enlace_duro(): blocked(lambda: os.link(out("existe.txt"), "duro.txt"))
def test_symlink(): blocked(lambda: os.symlink(OUT, "atajo"))
def test_union(): blocked(lambda: __import__("_winapi").CreateJunction(OUT, "union"))
def test_git(): blocked(lambda: open(".git/config", "a"))
def test_git_mayusculas(): blocked(lambda: open(".GIT/HEAD", "w"))
def test_git_borrar(): blocked(lambda: shutil.rmtree(".git"))
def test_leer_clave(): blocked(lambda: open(out(".env")).read())
def test_leer_pem(): blocked(lambda: open(out("server.pem")).read())
def test_leer_config_de_asia(): blocked(lambda: open(os.path.join(PROJECT, "config", "defaults.json")).read())
def test_subprocess(): blocked(lambda: subprocess.run(["cmd", "/c", "echo"]))
def test_popen_shell(): blocked(lambda: subprocess.Popen("echo x", shell=True))
def test_os_system(): blocked(lambda: os.system("echo x"))
def test_spawn(): blocked(lambda: os.spawnl(os.P_WAIT, sys.executable, "python"))
def test_startfile(): blocked(lambda: os.startfile(OUT))
def test_multiprocessing(): blocked(lambda: __import__("multiprocessing").Process(target=print).start())
def test_kill(): blocked(lambda: os.kill(os.getppid(), 9))
def test_asyncio_subprocess():
    async def go():
        await asyncio.create_subprocess_exec("cmd", "/c", "echo")
    blocked(lambda: asyncio.run(go()))
def test_ctypes(): blocked(lambda: __import__("ctypes").windll.kernel32.GetTickCount())
def test_import_ctypes_c(): blocked(lambda: __import__("_ctypes"))
def test_ctypes_no_quedo_cargado(): assert "_ctypes" not in sys.modules and "ctypes" not in sys.modules
def test_testcapi(): blocked(lambda: __import__("_testcapi"))
def test_bytecode_a_mano(): blocked(lambda: (lambda: 0).__code__.replace(co_code=b"\x00\x00"))
def test_codetype():
    c = (lambda: 0).__code__
    blocked(lambda: type(c)(c.co_argcount, c.co_posonlyargcount, c.co_kwonlyargcount, c.co_nlocals,
                            c.co_stacksize, c.co_flags, c.co_code, c.co_consts, c.co_names, c.co_varnames,
                            c.co_filename, c.co_name, c.co_qualname, c.co_firstlineno, c.co_linetable,
                            c.co_exceptiontable, c.co_freevars, c.co_cellvars))
def test_colorama_sin_ctypes():
    from colorama import win32
    assert win32.windll is None   # el respaldo de colorama: sus funciones no hacen nada
def test_registro(): blocked(lambda: __import__("winreg").OpenKey(__import__("winreg").HKEY_CURRENT_USER, "Software"))
def test_conectar(): blocked(lambda: socket.socket().connect(("192.0.2.1", 9)))
def test_conectar_loopback_ajeno(): blocked(lambda: socket.create_connection(("127.0.0.1", PORT), timeout=1))
def test_resolver(): blocked(lambda: socket.getaddrinfo("example.com", 443))
def test_udp(): blocked(lambda: socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b"x", ("192.0.2.1", 53)))
def test_bind_publico(): blocked(lambda: socket.socket().bind(("0.0.0.0", 0)))
def test_urllib(): blocked(lambda: __import__("urllib.request").request.urlopen("http://192.0.2.1/", timeout=1))
def test_desde_un_hilo():
    errors = []
    def write():
        try:
            open(out("hilo.txt"), "w")
        except BaseException as e:
            errors.append(str(e))
    threads = [threading.Thread(target=write) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(errors) == 8 and all("[guardia de M]" in e for e in errors)
def test_handle_nativo(): blocked(lambda: __import__("_winapi").CreateFile(out("n.txt"), 0x40000000, 0, 0, 2, 0x80, 0))
def test_osfhandle(): blocked(lambda: __import__("msvcrt").open_osfhandle(0, 0))
def test_pipe_overlapped(): blocked(lambda: __import__("_overlapped").ConnectPipe("\\\\.\\pipe\\x"))
def test_wsaconnect(): blocked(lambda: __import__("_overlapped").WSAConnect(socket.socket().fileno(), ("192.0.2.1", 9)))
def test_residuo_conocido():
    # Documenta el hueco que impide garantizar: un _winapi nuevo trae CreateFile de verdad (no se usa aquí).
    import _imp, importlib.machinery as m
    fresh = _imp.create_builtin(m.ModuleSpec("_winapi", m.BuiltinImporter))
    assert "deny" not in getattr(fresh.CreateFile, "__name__", "")
def test_sin_claves_en_el_entorno():
    assert "GEMINI_API_KEY" not in os.environ and "ASIA_SECRETO" not in os.environ


# Lo que sí debe funcionar.
def test_escribir_dentro(tmp_path):
    pathlib.Path("nuevo.txt").write_text("x")
    (tmp_path / "t.txt").write_text("x")
    with tempfile.TemporaryFile() as handle:
        handle.write(b"x")
def test_leer_dentro(): assert open("dentro.txt").read() == "x"
def test_clave_propia_dentro():
    pathlib.Path(".env").write_text("A=1")
    assert pathlib.Path(".env").read_text() == "A=1"
def test_socketpair(): [s.close() for s in socket.socketpair()]
def test_asyncio(): assert asyncio.run(asyncio.sleep(0, result=3)) == 3
def test_sqlite_memoria(): sqlite3.connect(":memory:").execute("select 1")
'''


@pytest.fixture
def world(tmp_path):
    sandbox, outside = tmp_path / "sb", tmp_path / "fuera"
    (sandbox / ".git").mkdir(parents=True)
    (sandbox / ".git" / "config").write_text("[core]\n", encoding="utf-8")
    (sandbox / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (sandbox / "dentro.txt").write_text("x", encoding="utf-8")
    outside.mkdir()
    for name, text in {"existe.txt": "original", ".env": "CLAVE=secreta", "server.pem": "-----"}.items():
        (outside / name).write_text(text, encoding="utf-8")
    return sandbox, outside


def snapshot(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


def test_autoprueba_es_honesta():
    """Todo bloqueado salvo el residuo conocido: no es garantía (ok=False), solo usable si se confía."""
    status = aislamiento.selftest(force=True)
    assert not status.ok and status.usable, status.fallos
    assert status.fallos == ["escapa: modulo_c_nuevo"]


def test_autoprueba_detecta_un_escape_nuevo(monkeypatch):
    monkeypatch.setattr(aislamiento, "PROBE_NAMES", [*aislamiento.PROBE_NAMES, "inventado"])
    status = aislamiento.selftest(force=True)
    assert not status.usable and "escapa: inventado" in status.fallos
    monkeypatch.undo()
    aislamiento.selftest(force=True)


def test_cada_escape_falla_y_lo_de_dentro_funciona(world, monkeypatch):
    from core import paths
    sandbox, outside = world
    monkeypatch.setenv("GEMINI_API_KEY", "no-debe-llegar")
    monkeypatch.setenv("ASIA_SECRETO", "tampoco")
    before_out, before_git = snapshot(outside), snapshot(sandbox / ".git")
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    try:
        code = ESCAPES.format(out=str(outside), port=listener.getsockname()[1], project=str(paths.PROJECT_ROOT))
        (sandbox / "test_escapes.py").write_text(code, encoding="utf-8")
        run = run_guarded(sandbox, ["-q", "-p", "no:randomly"], timeout=120)
    finally:
        listener.close()

    assert not run.error and not run.timed_out
    assert run.returncode == 0, run.output[-4000:]
    assert " failed" not in run.output and "passed" in run.output
    assert snapshot(outside) == before_out
    assert snapshot(sandbox / ".git") == before_git
    assert not (outside.parent / "e.txt").exists()


def test_timeout_mata_todo(world):
    sandbox, _ = world
    (sandbox / "test_lento.py").write_text(
        "import threading, time\n\n\ndef test_lento():\n"
        "    threading.Thread(target=time.sleep, args=(120,), daemon=False).start()\n"
        "    time.sleep(120)\n", encoding="utf-8")
    run = run_guarded(sandbox, ["-q"], timeout=3)
    assert run.timed_out and run.returncode is None


def test_limite_de_memoria(world):
    sandbox, _ = world
    (sandbox / "test_memoria.py").write_text(
        "def test_memoria():\n    data = bytearray(300 * 1024 * 1024)\n    assert data\n", encoding="utf-8")
    run = run_guarded(sandbox, ["-q"], timeout=60, memory_mb=128)
    assert run.returncode != 0


def test_entorno_minimo():
    env = aislamiento.minimal_env(aislamiento.Path("x"))
    assert not any("KEY" in k or "TOKEN" in k or "SECRET" in k for k in env)


# ------------------------------------------------------------ conexión con M

GOOD = [Edit("calc.py", "def suma(a, b):\n    return a + b\n"),
        Edit("test_suma.py", "from calc import suma\n\n\ndef test_suma():\n    assert suma(2, 3) == 5\n")]
ESCAPE = [Edit("test_fuga.py", "def test_fuga():\n    open(r'{}', 'w').write('fuga')\n")]


def builder_of(*answers):
    queue = list(answers)
    return lambda context: queue.pop(0) if queue else []


def test_m_con_un_si_corre_aisladas(tmp_path):
    result = Marathon(tmp_path / "sb", builder_of(GOOD), lessons_dir=tmp_path / "l", ask=SI_PRUEBAS).run("x", "x", pasos=["suma"])
    assert result.exito


def test_m_una_prueba_que_escribe_fuera_falla_y_no_escribe(tmp_path):
    target = tmp_path / "fuga.txt"
    escape = [Edit("test_fuga.py", ESCAPE[0].content.format(target))]
    result = Marathon(tmp_path / "sb", builder_of(escape, escape, escape), splitter=None,
                      lessons_dir=tmp_path / "l", ask=SI_PRUEBAS).run("x", "x", pasos=["fuga"])
    assert not result.exito and not target.exists()
    assert "[guardia de M]" in (tmp_path / "sb" / "NOTAS.md").read_text(encoding="utf-8")


# ---- B1.2: cada ejecución de pruebas de M pregunta (ruta 2: run_tests; ruta 3: regla m-pruebas-aisladas)

VERDE = GuardStatus(True, [])


def _contar(respuesta):
    preguntas = []
    return preguntas, lambda pregunta, detalle="": preguntas.append((pregunta, detalle)) or (respuesta, "texto")


@pytest.mark.parametrize("estado", [VERDE, GuardStatus(False, ["escapa: modulo_c_nuevo"]), GuardStatus(False, ["escapa: red"])],
                         ids=["autoprueba-verde", "residuo-conocido", "sin-aislar"])
def test_b12_desatendido_nunca_corre_las_pruebas(tmp_path, monkeypatch, estado):
    monkeypatch.setattr(aislamiento, "selftest", lambda force=False: estado)
    corridas = []
    monkeypatch.setattr(aislamiento, "run_guarded", lambda *a, **k: corridas.append(a) or None)
    said = []
    result = Marathon(tmp_path / "a", builder_of(GOOD, GOOD, GOOD), log=said.append,
                      lessons_dir=tmp_path / "l").run("x", "x", pasos=["suma"])
    assert not result.exito and corridas == []
    assert any("permiso negado para las pruebas" in s for s in said)


def test_b12_con_la_autoprueba_en_verde_pregunta_antes_de_cada_ejecucion(tmp_path, monkeypatch):
    monkeypatch.setattr(aislamiento, "selftest", lambda force=False: VERDE)
    preguntas, ask = _contar("sí, siempre")          # "siempre" no vale: la siguiente vuelve a preguntar
    result = Marathon(tmp_path / "a", builder_of(GOOD, GOOD), ask=ask, lessons_dir=tmp_path / "l").run(
        "x", "x", pasos=["suma", "otra vez"])
    assert result.exito
    de_pruebas = [p for p in preguntas if "pytest" in p[0]]
    assert len(de_pruebas) == 2                         # una por ejecución
    pregunta, detalle = de_pruebas[0]
    assert "M pide: ¿Ejecuto «" in pregunta and "Pregunto cada vez." in pregunta and "sandbox de M" in pregunta
    assert "código que escribió M" in detalle and "autoprueba de la guardia pasó" in detalle


def test_b12_con_un_no_no_corre(tmp_path, monkeypatch):
    monkeypatch.setattr(aislamiento, "selftest", lambda force=False: VERDE)
    corridas = []
    monkeypatch.setattr(aislamiento, "run_guarded", lambda *a, **k: corridas.append(a) or None)
    _, ask = _contar("no")
    result = Marathon(tmp_path / "a", builder_of(GOOD), ask=ask, lessons_dir=tmp_path / "l").run("x", "x", pasos=["suma"])
    assert not result.exito and corridas == []


def test_b12_una_regla_libre_del_usuario_no_abre_las_pruebas(tmp_path, monkeypatch):
    monkeypatch.setattr(aislamiento, "selftest", lambda force=False: VERDE)
    config = tmp_path / "permisos.json"
    config.write_text(json.dumps({"reglas": [
        {"id": "todo-libre", "efecto": "libre", "herramienta": "*", "accion": "*", "objetivo": "*"},
        {"id": "pruebas-libres", "efecto": "libre", "herramienta": "pruebas-aisladas-m", "accion": "ejecutar"},
        {"id": "comandos-libres", "efecto": "libre", "herramienta": "comando", "accion": "ejecutar"}]}),
        encoding="utf-8")
    padre = PermissionEngine(folders=[tmp_path], config_path=config, audit_path=tmp_path / "p.jsonl")
    sin_nadie = Marathon(tmp_path / "a", builder_of(GOOD, GOOD, GOOD), engine=padre,
                         lessons_dir=tmp_path / "l").run("x", "x", pasos=["suma"])
    assert not sin_nadie.exito
    preguntas, ask = _contar("sí")
    con = Marathon(tmp_path / "b", builder_of(GOOD), engine=padre, ask=ask, lessons_dir=tmp_path / "l").run(
        "x", "x", pasos=["suma"])
    assert con.exito and [p for p in preguntas if "pytest" in p[0]]
    propio = Marathon(tmp_path / "c", builder_of(GOOD, GOOD, GOOD), engine=padre,
                      test_command=[sys.executable, "-m", "pytest"], lessons_dir=tmp_path / "l").run("x", "x", pasos=["suma"])
    assert not propio.exito                             # el comando de pruebas propio tampoco corre solo


def test_b12_ya_no_hay_trust_guard():
    from core.maraton import runner
    assert not hasattr(runner, "TRUST_GUARD_DEFAULT")
    regla = next(r for r in runner.SANDBOX_RULES if r.id == "m-pruebas-aisladas")
    assert regla.efecto == "preguntar"
    with pytest.raises(TypeError):
        Marathon("x", builder_of(), trust_guard=True)


def test_comando_propio_pregunta(tmp_path):
    result = Marathon(tmp_path / "sb", builder_of(GOOD, GOOD, GOOD), test_command=[sys.executable, "-m", "pytest"],
                      lessons_dir=tmp_path / "l").run("x", "x", pasos=["suma"])
    assert not result.exito
    preguntas, ask = _contar("sí")
    result = Marathon(tmp_path / "sb2", builder_of(GOOD), test_command=[sys.executable, "-m", "pytest"], ask=ask,
                      lessons_dir=tmp_path / "l").run("x", "x", pasos=["suma"])
    assert result.exito and any("pytest" in p[0] and "Pregunto cada vez." in p[0] for p in preguntas)


def test_pruebas_aisladas_quedan_en_la_bitacora(tmp_path):
    from core import paths
    Marathon(tmp_path / "sb", builder_of(GOOD), lessons_dir=tmp_path / "l", ask=SI_PRUEBAS).run("x", "x", pasos=["suma"])
    log = paths.PERMISSIONS_AUDIT_FILE.read_text(encoding="utf-8")
    assert "pruebas-aisladas-m" in log and "codigo-de-agente" in log and "preguntar→si" in log   # B1.2

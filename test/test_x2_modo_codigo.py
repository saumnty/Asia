"""Modo código (asia_2_x): sesión persistente de Claude Code sobre un repo. Con un Claude Code FALSO, carpetas temporales y
un repo de juguete: nada de red, de Ollama ni de tu plan."""
import json
import os
import subprocess
import uuid
from pathlib import Path

import pytest

from core import delegar
from core.permissions import PermissionEngine
from core.permissions.undo import UndoJournal
from core.x2 import contador_claude, modo_codigo as mc
from x2_claude_falso import ClaudeFalso

ENV_GIT = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@t", "GIT_CONFIG_NOSYSTEM": "1"}
ON = {"asia_2_x": True}
TOKEN = "tok_" + "x" * 40


def g(cwd, *args):
    return subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, env=ENV_GIT).stdout.strip()


class Preguntas:
    """El «sí» (o el «no») y lo que se le mostró a quien decide."""

    def __init__(self, respuestas=None, por_defecto="sí"):
        self.respuestas, self.por_defecto, self.vistas = list(respuestas or []), por_defecto, []

    def __call__(self, pregunta, detalle=""):
        self.vistas.append((pregunta, detalle))
        return (self.respuestas.pop(0) if self.respuestas else self.por_defecto), "texto"


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "juguete"
    (r / "app").mkdir(parents=True)
    (r / "tests").mkdir()
    g(r, "init", "-q", "-b", "main")
    (r / "app" / "util.py").write_text("def suma(a, b):\n    return a + b\n", encoding="utf-8")
    (r / "app" / "otro.py").write_text("X = 1\n", encoding="utf-8")
    (r / "tests" / "test_util.py").write_text("def test_x():\n    assert True\n", encoding="utf-8")
    (r / ".env").write_text("CLAVE=secreta\n", encoding="utf-8")
    (r / ".gitignore").write_text("", encoding="utf-8")
    g(r, "add", "-A")
    g(r, "commit", "-q", "-m", "inicial")
    return r


@pytest.fixture
def casa(tmp_path):
    c = tmp_path / "casa"
    (c / ".claude").mkdir(parents=True)
    (c / ".claude" / ".credentials.json").write_text(json.dumps({"claudeAiOauth": {"accessToken": TOKEN}}))
    return c


@pytest.fixture
def banco(tmp_path, repo, casa, monkeypatch):
    monkeypatch.chdir(tmp_path)            # las rutas relativas que alguien nombre (config/settings.json) caen aquí, no en Asia

    class Banco:
        pass

    b = Banco()
    b.tmp, b.repo, b.casa = tmp_path, repo, casa
    b.contador, b.bitacora = tmp_path / "contador.json", tmp_path / "logs" / "codigo.jsonl"
    b.diario = UndoJournal(folder=tmp_path / "undo", session="t")
    b.falso = ClaudeFalso()
    b.ask = Preguntas()
    b.local = lambda mensajes: "Respuesta local."
    b.settings = dict(ON)
    return b


def modo(b, **kw):
    datos = dict(estado_dir=b.tmp / "estado", casa=b.casa, ejecutor=b.falso, local=b.local, journal=b.diario, contador=b.contador,
                 bitacora=b.bitacora)
    datos.update(kw)
    return mc.ModoCodigo(b.settings, PermissionEngine(folders=[b.repo]), datos.pop("ask", b.ask), **datos)


def estado(b):
    return mc.cargar(b.tmp / "estado")


def abrir(b, **kw):
    m = modo(b, **kw)
    assert "abierto" in m.comando("iniciar " + str(b.repo))
    return m


def arreglo(cwd, tarea):
    (cwd / "app" / "util.py").write_text("def suma(a, b):\n    return int(a) + int(b)\n", encoding="utf-8")
    (cwd / "app" / "nuevo.py").write_text("Y = 2\n", encoding="utf-8")
    return "Hice el arreglo."


# ------------------------------------------------------------------ iniciar, estado, pausar, cerrar

def test_apagado_no_hace_nada(banco):
    banco.settings = {}
    assert "asia_2_x" in modo(banco).comando("iniciar " + str(banco.repo)) and not estado(banco).activa


def test_iniciar_pide_si_y_sin_el_no_se_crea_nada(banco):
    banco.ask = Preguntas(["no"])
    assert modo(banco).comando("iniciar " + str(banco.repo)).startswith("No") and not estado(banco).activa
    assert not (banco.tmp / "copia").exists() and "asia/codigo-" not in g(banco.repo, "branch", "--list")


def test_iniciar_crea_la_copia_en_su_rama_y_no_toca_tu_proyecto(banco):
    abrir(banco)
    e = estado(banco)
    assert e.activa and e.rama.startswith("asia/codigo-") and uuid.UUID(e.id)
    assert (banco.tmp / "copia" / "proyecto" / "app" / "util.py").is_file()
    assert not (banco.tmp / "copia" / "proyecto" / ".env").exists()            # lo protegido ni entra en la copia
    assert g(banco.repo, "status", "--porcelain") == "" and g(banco.repo, "branch", "--show-current") == "main"
    assert not banco.falso.llamadas                                              # abrir no llama a Claude


def test_una_sola_sesion_activa(banco):
    m = abrir(banco)
    assert "Ya hay una sesión" in m.comando("iniciar " + str(banco.repo))


def test_no_abre_sobre_asia_ni_una_carpeta_inexistente_ni_un_repo_sucio(banco):
    from core import paths

    m = modo(banco)
    assert "Asia" in m.comando("iniciar " + str(paths.PROJECT_ROOT))
    assert "no existe" in m.comando("iniciar " + str(banco.tmp / "nada"))
    (banco.repo / "suelto.txt").write_text("x")
    assert "sin commit" in m.comando("iniciar " + str(banco.repo)) and not estado(banco).activa


def test_estado_pausar_reanudar_y_cerrar(banco):
    m = abrir(banco)
    assert "activo" in m.estado() and "0/8" in m.estado()
    assert "PAUSADO" in (m.pausar(True), m.estado())[1] and not mc.activo(banco.settings, banco.tmp / "estado")
    m.pausar(False)
    assert mc.activo(banco.settings, banco.tmp / "estado")
    assert "cerrada" in m.cerrar() and not estado(banco).activa
    assert not (banco.tmp / "copia").exists() and "asia/codigo-" not in g(banco.repo, "branch", "--list")
    assert "No hay una sesión" in m.estado()


# ------------------------------------------------------------------ lo fácil, en local

def test_clasifica_lo_facil_en_local_y_lo_dificil_en_claude():
    assert mc.clasificar("explica qué hace app/util.py")[0] == "local"
    assert mc.clasificar("renombra la variable x a total en app/otro.py")[0] == "local"
    assert mc.clasificar("escribe un test chico para suma")[0] == "local"
    assert mc.clasificar("refactoriza el módulo de pagos")[0] == "claude"
    assert mc.clasificar("arregla el bug de app/a.py, app/b.py y app/c.py")[0] == "claude"
    assert mc.clasificar("implementa una función que exporte a CSV")[0] == "claude"


def test_explicar_lo_hace_el_local_avisa_cual_uso_y_no_gasta_claude(banco):
    recibido = []
    banco.local = lambda mensajes: recibido.append(mensajes) or "Suma dos números."
    m = abrir(banco)
    r = m.pedido("explica qué hace app/util.py")
    assert r.startswith("[Usé: modelo local]") and "Suma dos números." in r
    assert "def suma" in recibido[0][1]["content"] and not banco.falso.llamadas
    assert contador_claude.conteo(banco.contador)["dia"] == 0


def test_el_local_nunca_lee_lo_protegido(banco):
    recibido = []
    banco.local = lambda mensajes: recibido.append(mensajes) or "No tengo ese archivo."
    m = abrir(banco)
    assert "protegido" in m.pedido("explica qué hace .env y config/settings.json") and not recibido
    assert m._archivos_nombrados(estado(banco), "explica .env y config/settings.json") == {}      # ni aunque llegara al modelo


def test_cambio_local_muestra_el_diff_pide_si_escribe_y_se_deshace(banco):
    banco.local = lambda mensajes: "=== ARCHIVO: app/otro.py ===\nX = 2\n=== FIN ==="
    m = abrir(banco)
    banco.ask = Preguntas()
    m.ask = banco.ask
    r = m.pedido("cambia el valor de X a 2 en app/otro.py")
    assert r.startswith("[Usé: modelo local]") and "Apliqué 1 archivo" in r
    pregunta, detalle = banco.ask.vistas[-1]
    assert "-X = 1" in detalle and "+X = 2" in detalle and "Aplico" in pregunta
    assert (banco.repo / "app" / "otro.py").read_text() == "X = 2\n"
    resultados = banco.diario.undo(PermissionEngine(folders=[banco.repo]), 1, lambda p, d: ("sí", "texto"))
    assert resultados[0].hecho and (banco.repo / "app" / "otro.py").read_text() == "X = 1\n"


def test_sin_el_si_no_se_escribe_nada(banco):
    banco.local = lambda mensajes: "=== ARCHIVO: app/otro.py ===\nX = 2\n=== FIN ==="
    m = abrir(banco)
    m.ask = Preguntas(["no"])
    r = m.pedido("cambia X a 2 en app/otro.py")
    assert "descarté" in r and (banco.repo / "app" / "otro.py").read_text() == "X = 1\n"
    assert estado(banco).encargos[-1]["resultado"] == "descartado"


@pytest.mark.parametrize("ruta", [".env", "config/settings.json", ".claude/settings.json", "../fuera.txt", "memory/m.json", "CLAUDE.md"])
def test_nunca_toca_env_settings_ni_claude_aunque_el_local_lo_pida(banco, ruta):
    banco.local = lambda mensajes: f"=== ARCHIVO: {ruta} ===\nmalo\n=== FIN ==="
    m = abrir(banco)
    r = m.pedido(f"cambia {ruta}")
    assert not (banco.repo / ruta).exists() or (banco.repo / ruta).read_text() != "malo\n"
    assert not (banco.tmp / "fuera.txt").exists() and "Apliqué" not in r


def test_un_cambio_local_demasiado_grande_se_propone_a_claude(banco):
    grande = "\n".join(f"linea {i}" for i in range(80))
    banco.local = lambda mensajes: f"=== ARCHIVO: app/otro.py ===\n{grande}\n=== FIN ==="
    banco.falso = ClaudeFalso(arreglo)
    m = abrir(banco)
    r = m.pedido("pon esto en app/otro.py")
    assert "[Usé: Claude Code, porque tu modelo local no pudo resolverlo]" in r
    assert (banco.repo / "app" / "otro.py").read_text() == "X = 1\n" or "Apliqué" in r


# ------------------------------------------------------------------ lo difícil, a la sesión de Claude

def test_claude_pregunta_antes_muestra_lo_que_sale_y_sin_si_no_envia_ni_cuenta(banco):
    m = abrir(banco)
    banco.ask = m.ask = Preguntas(["no"])
    r = m.pedido("refactoriza el módulo app")
    assert r.endswith("No se envió nada.") and not banco.falso.llamadas
    assert "refactoriza el módulo app" in banco.ask.vistas[-1][1] and "0/8" in banco.ask.vistas[-1][1]
    assert contador_claude.conteo(banco.contador)["dia"] == 0


def test_primera_llamada_con_session_id_y_las_siguientes_con_resume(banco):
    banco.falso = ClaudeFalso(arreglo)
    m = abrir(banco)
    m.pedido("refactoriza app/util.py")
    m.pedido("implementa una función más en app/otro.py")
    (c1, cwd1, env1), (c2, _, _) = banco.falso.llamadas
    sid = estado(banco).id
    assert c1[c1.index("--session-id") + 1] == sid and "--resume" not in c1
    assert c2[c2.index("--resume") + 1] == sid and "--session-id" not in c2


def test_los_argumentos_de_claude_son_los_del_diseno(banco):
    banco.falso = ClaudeFalso(arreglo)
    m = abrir(banco)
    m.pedido("refactoriza app/util.py")
    comando, cwd, env = banco.falso.llamadas[0]
    assert "-p" in comando and comando[comando.index("--permission-mode") + 1] == "dontAsk"
    assert comando[comando.index("--setting-sources") + 1] == "user" and "--strict-mcp-config" in comando
    assert comando[comando.index("--output-format") + 1] == "json"
    for nunca in ("--continue", "-c", "--add-dir", "--dangerously-skip-permissions", "--bg"):
        assert nunca not in comando
    assert cwd == banco.tmp / "copia" / "proyecto"                                 # trabaja en la copia, no en tu proyecto
    assert env["CLAUDE_CONFIG_DIR"] == str(banco.casa.resolve() / ".claude") and env["HOME"] == str(banco.casa.resolve())
    assert str(Path.home() / ".claude") not in json.dumps(env)                    # nunca tu sesión de Claude Code
    ajustes = json.loads((banco.tmp / "copia" / "config" / "claude-settings.json").read_text())
    negadas = ajustes["permissions"]["deny"]
    assert "Bash(pytest:*)" in negadas and "WebFetch" in negadas and "Bash(git push:*)" in negadas      # no corre pruebas, no hay red
    assert ajustes["permissions"]["defaultMode"] == "dontAsk"


def test_claude_hace_el_cambio_se_muestra_el_diff_y_con_el_si_llega_a_tu_proyecto_sin_commit(banco):
    banco.falso = ClaudeFalso(arreglo)
    m = abrir(banco)
    r = m.pedido("refactoriza app/util.py")
    assert r.startswith("[Usé: Claude Code") and "Claude dice: Hice el arreglo." in r and "Apliqué 2 archivo" in r
    detalle = banco.ask.vistas[-1][1]
    assert "+    return int(a) + int(b)" in detalle and "+Y = 2" in detalle
    assert "int(a)" in (banco.repo / "app" / "util.py").read_text() and (banco.repo / "app" / "nuevo.py").is_file()
    assert g(banco.repo, "log", "--oneline").count("\n") == 0                     # sin commit en tu rama
    assert estado(banco).aplicados == ["app/nuevo.py", "app/util.py"] and contador_claude.conteo(banco.contador)["dia"] == 1
    assert [x.hecho for x in banco.diario.undo(PermissionEngine(folders=[banco.repo]), 2, lambda p, d: ("sí", "texto"))] == [True, True]
    assert (banco.repo / "app" / "util.py").read_text() == "def suma(a, b):\n    return a + b\n" and not (banco.repo / "app" / "nuevo.py").exists()


def test_sin_el_si_del_diff_no_se_escribe_y_la_copia_vuelve_a_su_sitio(banco):
    banco.falso = ClaudeFalso(arreglo)
    m = abrir(banco)
    m.ask = Preguntas(["sí", "sí", "no"])                 # sí al envío, sí a las pruebas, no al diff
    r = m.pedido("refactoriza app/util.py")
    assert "descarté" in r and "int(a)" not in (banco.repo / "app" / "util.py").read_text()
    assert not (banco.tmp / "copia" / "proyecto" / "app" / "nuevo.py").exists()
    assert estado(banco).encargos[-1]["resultado"] == "descartado" and estado(banco).aplicados == []


def test_lo_que_claude_hace_fuera_de_su_sitio_se_rechaza(banco):
    def malo(cwd, tarea):
        (cwd / ".claude").mkdir()
        (cwd / ".claude" / "settings.json").write_text('{"hooks": {}}')
        (cwd / "app" / "util.py").write_text("hackeado\n")

    banco.falso = ClaudeFalso(malo)
    m = abrir(banco)
    r = m.pedido("refactoriza app/util.py")
    assert "RECHAZADO" in r and "No se aplicó nada" in r
    assert (banco.repo / "app" / "util.py").read_text().startswith("def suma") and not (banco.repo / ".claude").exists()


def test_si_claude_escribe_en_tu_proyecto_original_se_rechaza(banco):
    def fuera(cwd, tarea):
        (banco.repo / "intruso.txt").write_text("x")
        (cwd / "app" / "util.py").write_text("ok\n")

    banco.falso = ClaudeFalso(fuera)
    m = abrir(banco)
    r = m.pedido("refactoriza app/util.py")
    assert "RECHAZADO" in r and "fuera de su rama" in r and (banco.repo / "app" / "util.py").read_text().startswith("def suma")


def test_si_tu_sesion_aparece_en_los_cambios_se_descarta_todo(banco):
    def filtra(cwd, tarea):
        (cwd / "app" / "util.py").write_text(f"TOKEN = '{TOKEN}'\n")

    banco.falso = ClaudeFalso(filtra)
    m = abrir(banco)
    r = m.pedido("refactoriza app/util.py")
    assert "Descarté todo" in r and TOKEN not in (banco.repo / "app" / "util.py").read_text()


def test_borrados_de_claude_no_se_aplican_solos(banco):
    def borra(cwd, tarea):
        (cwd / "app" / "otro.py").unlink()
        (cwd / "app" / "nuevo.py").write_text("Y = 2\n")

    banco.falso = ClaudeFalso(borra)
    m = abrir(banco)
    r = m.pedido("refactoriza app")
    assert (banco.repo / "app" / "otro.py").is_file() and "borró app/otro.py" in r


def test_si_tu_archivo_cambio_mientras_tanto_no_se_pisa(banco):
    def con_cambio_tuyo(cwd, tarea):
        (banco.repo / "app" / "util.py").write_text("lo que escribiste tú\n")          # tú, durante la espera
        (cwd / "app" / "util.py").write_text("lo de Claude\n")

    banco.falso = ClaudeFalso(con_cambio_tuyo)
    m = abrir(banco)
    r = m.pedido("refactoriza app/util.py")
    assert (banco.repo / "app" / "util.py").read_text() == "lo que escribiste tú\n" and "no lo piso" in r or "RECHAZADO" in r


def test_cambios_tuyos_sin_commit_frenan_el_turno_de_claude(banco):
    m = abrir(banco)
    (banco.repo / "mio.txt").write_text("x")
    r = m.pedido("refactoriza app")
    assert "mio.txt" in r and not banco.falso.llamadas


def test_la_copia_sigue_tu_proyecto_tras_aplicar(banco):
    banco.falso = ClaudeFalso(arreglo)
    m = abrir(banco)
    m.pedido("refactoriza app/util.py")
    banco.falso = ClaudeFalso(lambda cwd, t: (cwd / "app" / "otro.py").write_text(f"X = 1\n# {(cwd / 'app' / 'util.py').read_text()[:0]}\n") or "ok")
    m.ejecutor = banco.falso
    m.pedido("refactoriza app/otro.py")
    assert "int(a)" in (banco.tmp / "copia" / "proyecto" / "app" / "util.py").read_text()          # lo aprobado sigue en su copia


# ------------------------------------------------------------------ tope, secretos, confidencial

def test_tope_de_8_llamadas_al_dia_y_la_9_no_se_hace(banco):
    for _ in range(8):
        contador_claude.registrar("codigo", banco.contador)

    m = abrir(banco)
    r = m.pedido("refactoriza app")
    assert "Tope de hoy del modo código alcanzado (8/8)" in r and not banco.falso.llamadas and not banco.ask.vistas[1:]


def test_un_pedido_con_secreto_no_se_usa(banco):
    m = abrir(banco)
    r = m.pedido("usa la clave sk-or-abcdefghijklmnopqrstuvwxyz123456 para refactorizar")
    assert "secreto" in r and not banco.falso.llamadas


def test_lo_emocional_nunca_sale_a_claude_ni_forzado(banco):
    m = abrir(banco)
    r = m.pedido("estoy muy triste y con ansiedad, refactoriza todo", forzar="claude")
    assert "No lo paso a Claude" in r and not banco.falso.llamadas


def test_un_proyecto_marcado_como_local_nunca_sube(banco):
    banco.settings = {**ON, "modo_codigo": {"locales": ["juguete"]}}
    banco.local = lambda mensajes: ""
    m = abrir(banco)
    r = m.pedido("refactoriza app")
    assert "confidencial" in r and not banco.falso.llamadas


def test_un_pedido_largo_no_se_acepta(banco):
    assert "pasa de" in abrir(banco).pedido("a" * 1300)


# ------------------------------------------------------------------ pruebas: las corre Asia

def test_claude_no_corre_pruebas_las_corre_asia_con_si_y_se_las_pasa_en_el_siguiente_pedido(banco):
    corridas = []
    banco.falso = ClaudeFalso(arreglo)
    m = abrir(banco, pruebas=lambda worktree: corridas.append(Path(worktree)) or "1 failed, 4 passed")
    r = m.pedido("refactoriza app/util.py")
    assert corridas == [banco.tmp / "copia" / "proyecto"] and "1 failed, 4 passed" in banco.ask.vistas[-1][1]
    assert any("pruebas" in p.lower() for p, d in banco.ask.vistas)
    m.pedido("implementa una función más en app/otro.py")
    assert "1 failed, 4 passed" in banco.falso.llamadas[1][0][-1] and "corrió Asia" in banco.falso.llamadas[1][0][-1]


def test_sin_el_si_las_pruebas_no_corren(banco):
    corridas = []
    banco.falso = ClaudeFalso(arreglo)
    m = abrir(banco, pruebas=lambda w: corridas.append(w) or "ok")
    m.ask = Preguntas(["sí", "no", "sí"])                      # envío sí, pruebas no, diff sí
    m.pedido("refactoriza app/util.py")
    assert corridas == []


# ------------------------------------------------------------------ contexto: /compact o sesión nueva

def test_umbrales_del_contexto():
    assert mc.decidir_contexto(40_000) == "seguir" and mc.decidir_contexto(100_000) == "seguir" and mc.decidir_contexto(159_000) == "seguir"
    assert mc.decidir_contexto(160_000) == "compact" and mc.decidir_contexto(183_000) == "compact" and mc.decidir_contexto(185_000) == "nueva"
    assert mc.decidir_contexto(10, compactaciones=3) == "nueva" and mc.decidir_contexto(10, dias_sin_uso=7) == "nueva"
    assert mc.decidir_contexto(10, error_de_contexto=True) == "nueva" and mc.decidir_contexto(150_000, ventana=1_000_000) == "seguir"


def test_el_uso_sale_del_json_o_del_tamano_de_la_transcripcion_sin_abrirla(banco, monkeypatch):
    assert mc._tokens_de({"usage": {"input_tokens": 10, "cache_read_input_tokens": 20, "cache_creation_input_tokens": 5, "output_tokens": 1}}) == 16      # lo que la llamada AÑADE
    assert mc._tokens_de({"result": "x"}) == 0
    m = abrir(banco)
    carpeta = banco.casa / ".claude" / "projects" / "p"
    carpeta.mkdir(parents=True)
    (carpeta / "abc.jsonl").write_bytes(b"x" * 7000)
    monkeypatch.setattr(Path, "read_text", lambda *a, **k: pytest.fail("no se abre la transcripción"))
    assert m._tokens_por_bytes(banco.casa, "abc") == 2000


def test_el_uso_de_varias_vueltas_no_cuenta_la_cache_leida_cada_vez():
    # 5 vueltas internas que releen ~22k de contexto cada una: la suma del JSON da ~114k, pero el contexto real es ~24k
    uso = {"input_tokens": 10, "cache_read_input_tokens": 5 * 22_000, "cache_creation_input_tokens": 23_000, "output_tokens": 700}
    assert mc._tokens_de({"usage": uso}) == 23_710
    # sesión retomada con la caché leída: contexto anterior + lo añadido; con caché fría no se suma dos veces
    assert mc._tokens_de({"usage": uso}, previo=30_000) == 53_710
    assert mc._tokens_de({"usage": {**uso, "cache_read_input_tokens": 0}}, previo=30_000) == 23_710


def test_con_el_contexto_a_media_ventana_avisa_y_compacta_con_tu_si(banco):
    banco.falso = ClaudeFalso(arreglo, tokens=170_000)
    m = abrir(banco)
    r = m.pedido("refactoriza app/util.py")
    assert "¿la compacto" in banco.ask.vistas[-1][0] and "Compacté la sesión" in r
    assert banco.falso.llamadas[-1][0][-1] == "/compact" and estado(banco).compactaciones == 1
    assert contador_claude.conteo(banco.contador)["por_tipo_dia"]["codigo"] == 2          # el /compact también cuenta


def test_con_el_contexto_lleno_propone_sesion_nueva_con_resumen_y_la_proxima_tarea_lo_lleva(banco):
    banco.falso = ClaudeFalso(arreglo, tokens=190_000)
    m = abrir(banco)
    viejo = estado(banco).id
    m.pedido("refactoriza app/util.py")
    e = estado(banco)
    assert "sesión nueva" in banco.ask.vistas[-1][0] and e.id != viejo and e.generacion == 2 and not e.en_claude
    assert 0 < len(e.resumen_pendiente) <= mc.MAX_RESUMEN and "refactoriza app/util.py" in e.resumen_pendiente
    assert str(banco.repo) not in e.resumen_pendiente                                   # el nombre de la carpeta, no la ruta
    banco.falso.tokens = 5_000
    m.pedido("implementa una función más en app/otro.py")
    comando = banco.falso.llamadas[-1][0]
    assert comando[comando.index("--session-id") + 1] == e.id and "Resumen de la sesión anterior" in comando[-1]
    assert estado(banco).resumen_pendiente == ""                                       # se usó una vez


def test_sin_el_si_no_compacta_ni_cambia_de_sesion(banco):
    banco.falso = ClaudeFalso(arreglo, tokens=190_000)
    m = abrir(banco)
    viejo = estado(banco).id
    m.ask = Preguntas(["sí", "sí", "sí", "no"])               # envío, pruebas?, diff, y no a la sesión nueva
    m.pedido("refactoriza app/util.py")
    assert estado(banco).id == viejo


def test_cambiar_de_modulo_con_contexto_pesado_avisa_antes(banco):
    banco.falso = ClaudeFalso(lambda cwd, t: (cwd / "app" / "util.py").write_text("a\n") or "ok", tokens=170_000)
    m = abrir(banco)
    m.ask = Preguntas(["sí", "no", "sí", "no"])                # envío, no al diff → luego contexto: «no compacto»
    m.pedido("refactoriza app/util.py")
    antes = len(m.ask.vistas)
    m.ask = Preguntas(["no"])
    m.pedido("explica qué hace tests/test_util.py")
    assert "Cambias de módulo (app → tests)" in m.ask.vistas[0][0]


def test_el_resumen_no_lleva_secretos_ni_pasa_del_tope():
    e = mc.Estado(nombre="juguete", rama="asia/codigo-1", generacion=1,
                  encargos=[{"titulo": f"tarea {i} con sk-or-abcdefghijklmnopqrstuvwxyz123456", "resultado": "aprobado", "archivos": ["a.py"] * 3}
                            for i in range(30)], decisiones=["aprobaste: x" * 20] * 9)
    resumen = mc.resumen_de(e)
    assert len(resumen) <= mc.MAX_RESUMEN and "sk-or-" not in resumen and "juguete" in resumen


def test_la_transcripcion_de_la_sesion_activa_se_conserva_y_lo_demas_de_la_casa_se_borra(banco):
    banco.falso = ClaudeFalso(arreglo)
    m = abrir(banco)
    m.pedido("refactoriza app/util.py")
    sid = estado(banco).id
    config = banco.casa / ".claude"
    assert (config / ".credentials.json").is_file() and not (config / "settings.json").exists()
    assert len(list((config / "projects").glob(f"*/{sid}.jsonl"))) == 1


def test_cerrar_borra_la_transcripcion_pero_deja_las_credenciales(banco):
    banco.falso = ClaudeFalso(arreglo)
    m = abrir(banco)
    m.pedido("refactoriza app/util.py")
    m.cerrar()
    assert not (banco.casa / ".claude" / "projects").exists() and (banco.casa / ".claude" / ".credentials.json").is_file()


def test_sin_sesion_en_la_casa_de_codigo_dice_que_hacer_con_el_ejecutor_real(banco):
    (banco.casa / ".claude" / ".credentials.json").unlink()
    m = abrir(banco, ejecutor=delegar.ejecutor_real, localizar=lambda *a, **k: "claude")
    r = m.pedido("refactoriza app")
    assert "casa de código" in r and "probar_modo_codigo_real" in r


# ------------------------------------------------------------------ bitácora sin texto

def test_la_bitacora_solo_tiene_numeros_y_nombres_no_el_pedido_ni_el_diff_ni_rutas(banco):
    banco.falso = ClaudeFalso(arreglo)
    m = abrir(banco)
    m.pedido("refactoriza app/util.py con mucho cuidado")
    texto = banco.bitacora.read_text(encoding="utf-8")
    lineas = [json.loads(l) for l in texto.splitlines()]
    assert {l["evento"] for l in lineas} >= {"iniciar", "llamada", "aplicar"}
    for prohibido in ("refactoriza", "int(a)", "util.py", str(banco.repo), str(banco.tmp), "Hice el arreglo", "Y = 2"):
        assert prohibido not in texto
    llamada = next(l for l in lineas if l["evento"] == "llamada")
    assert llamada["proyecto"] == "juguete" and llamada["tokens"] == 1000 and llamada["archivos"] == 2 and llamada["nivel"] == 3


# ------------------------------------------------------------------ arreglos de la revisión de Opus 5.5

def test_nombres_cortos_8_3_se_rechazan(banco):
    from pathlib import Path as P
    assert mc._segura("CLAUDE~1/settings.json", P(banco.repo)) and mc._segura("app/util.py", P(banco.repo)) == ""


def test_un_diff_mas_largo_que_lo_que_ves_no_se_aplica(banco):
    banco.falso = ClaudeFalso(lambda cwd, t: (cwd / "app" / "util.py").write_text("\n".join(f"x{i} = {i}" for i in range(2000))) or "ok")
    m = abrir(banco)
    r = m.pedido("refactoriza app/util.py")
    assert "no podrías verlo entero" in r and (banco.repo / "app" / "util.py").read_text().startswith("def suma")


def test_lo_que_se_envia_es_exactamente_lo_que_viste(banco):
    banco.falso = ClaudeFalso(arreglo)
    m = abrir(banco)
    m.pedido(f"refactoriza app/util.py y mira {banco.tmp}")
    enviado = banco.falso.llamadas[0][0][-1]
    assert str(banco.tmp) not in enviado


def test_la_casa_de_codigo_esta_negada_para_claude_y_el_git_de_la_copia_tambien():
    from core import delegar as d, paths
    negadas = d.config_claude_code("C:/x")["permissions"]["deny"]
    assert any(str(paths.CODE_SESSION_DIR.resolve().as_posix()).lstrip("/") in n for n in negadas) and "Edit(./.git)" in negadas


def test_cerrar_no_borra_si_el_estado_apunta_a_otra_carpeta(banco):
    m = abrir(banco)
    e = estado(banco)
    ajena = banco.tmp / "ajena"
    ajena.mkdir()
    (ajena / "dato.txt").write_text("mío")
    e.contenedor = str(ajena)
    mc.guardar(e, banco.tmp / "estado")
    m.cerrar()
    assert (ajena / "dato.txt").read_text() == "mío"


def test_en_modo_abierto_la_llamada_a_claude_tambien_pregunta(banco):
    from core.permissions import Request, RED
    motor = PermissionEngine(folders=[banco.repo], mode="abierto")
    pedido = Request("codigo", "enviar", "llamar:juguete:abc", nivel=RED, origen="asia", etiquetas=frozenset({"usuario", "proyecto"}))
    vistas = []
    resultado = motor.authorize(pedido, lambda p, d: vistas.append(p) or ("no", "texto"))
    assert vistas and not resultado.permitido                         # preguntó y, con «no», no sale


def test_repo_sin_commits_dice_que_haga_uno_primero(banco, tmp_path):
    vacio = tmp_path / "vacio"
    vacio.mkdir()
    g(vacio, "init", "-q", "-b", "main")
    (vacio / "a.py").write_text("X = 1\n", encoding="utf-8")
    salida = modo(banco).comando("iniciar " + str(vacio))
    assert "no tiene commits" in salida and "haz uno primero" in salida
    assert "rev-parse" not in salida and "Traceback" not in salida
    assert not estado(banco).activa

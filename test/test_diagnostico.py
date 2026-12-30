"""El log local de diagnóstico (core/diagnostico.py): que registre la causa, sin secretos y sin cambiar nada."""
import json
from types import SimpleNamespace

import launcher
from core import diagnostico, paths
from core.aprendizaje import verificacion as V
from core.permissions import puente
from core.x2 import escritorio, voz_manos
from core.x2 import servidor as sv
from test_x2_modo_codigo import abrir, arreglo, banco, casa, repo  # noqa: F401
from x2_claude_falso import ClaudeFalso

CLAVE_GEMINI = "AIza" + "B" * 35


def lineas(fila=None, evento=None):
    ruta = diagnostico.archivo()
    todas = [json.loads(l) for l in ruta.read_text(encoding="utf-8").splitlines()] if ruta.is_file() else []
    return [l for l in todas if (fila is None or l["fila"] == fila) and (evento is None or l["evento"] == evento)]


def test_las_pruebas_no_tocan_el_log_real():
    assert diagnostico.archivo() != paths.LOGS_DIR / "diagnostico.jsonl"


def test_tapa_secretos_rutas_y_recorta(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "clave-del-entorno-123456")
    diagnostico.anotar("R24", "x", respuesta=f"{CLAVE_GEMINI} clave-del-entorno-123456 BSA{'q' * 25}",
                       anidado={"lista": [r"C:\Users\fulano\privado\a.py"]}, largo="z" * 5000)
    crudo = diagnostico.archivo().read_text(encoding="utf-8")

    assert CLAVE_GEMINI not in crudo and "clave-del-entorno" not in crudo and "BSAqqq" not in crudo
    assert "fulano" not in crudo and "a.py" in crudo
    assert "[5000 caracteres]" in crudo and len(crudo) < 2500


def test_un_secreto_en_el_borde_del_recorte_no_queda_a_medias():
    diagnostico.anotar("R24", "x", respuesta="a " * ((diagnostico.TOPE_TEXTO - 10) // 2) + CLAVE_GEMINI)
    assert "AIzaB" not in diagnostico.archivo().read_text(encoding="utf-8")


def test_en_modo_confidencial_local_no_anota():
    diagnostico.anotar("L15", "x", settings={"confidential_mode": "local"})
    assert not diagnostico.archivo().exists()


def test_nunca_lanza_aunque_no_pueda_escribir(tmp_path, monkeypatch):
    estorbo = tmp_path / "archivo"
    estorbo.write_text("", encoding="utf-8")
    monkeypatch.setenv(diagnostico.VARIABLE, str(estorbo / "d.jsonl"))       # la carpeta es un archivo
    diagnostico.anotar("L15", "x", raro=object())

    class Roto:
        def get(self, clave):
            raise RuntimeError("ajustes rotos")

    diagnostico.anotar("L15", "x", settings=Roto())


def test_rota_al_pasar_el_tope(monkeypatch):
    monkeypatch.setattr(diagnostico, "TOPE_ARCHIVO", 600)

    for n in range(20):
        diagnostico.anotar("L15", "x", n=n)

    ruta = diagnostico.archivo()
    assert ruta.stat().st_size <= 600 and ruta.with_name(ruta.name + ".1").stat().st_size <= 600
    assert lineas()[-1]["n"] == 19


def test_l15_la_app_deja_como_acabo_cada_mensaje_y_lo_que_no_envio(tmp_path):
    def falla(texto):
        raise RuntimeError("sin memoria")

    servicio = sv.Servicio("k" * 40, preguntar=falla, log=tmp_path / "s.jsonl")
    cabeceras = {"Host": "127.0.0.1:8765", "Authorization": "Bearer " + "k" * 40}
    r = servicio.atender(sv.Peticion("POST", "/preguntar", cabeceras, json.dumps({"texto": "mi secreto"}).encode(), "127.0.0.1"))
    servicio.atender(sv.Peticion("GET", "/eventos?desde=0&ignorados=2&cortes=1", cabeceras, b"", "127.0.0.1"))

    assert r.codigo == 500
    assert lineas("L15", "llego")[0]["largo"] == 10
    assert lineas("L15", "excepcion")[0]["error"]["tipo"] == "RuntimeError"
    assert lineas("L15", "resultado")[0]["codigo"] == 500
    assert lineas("L15", "app_descarto")[0]["ignorados"] == 2
    assert "mi secreto" not in diagnostico.archivo().read_text(encoding="utf-8")


def test_l15_modelo_usado_y_respuesta_vacia():
    brain = SimpleNamespace(settings={"ollama_host": "http://localhost:11434"}, chat_local_2x=lambda t: "")

    assert escritorio.responder_app(brain, "hola") == ""
    assert lineas("L15", "modelo")
    assert lineas("L15", "modelo_contesto")[0]["largo_limpio"] == 0


def test_r16_queda_el_camino_y_lo_que_se_aplico(banco):
    banco.falso = ClaudeFalso(arreglo)
    m = abrir(banco)
    m.pedido("implementa la conversión a enteros", forzar="claude")
    m.pedido("implementa otra función nueva", forzar="claude")

    assert lineas("R16", "pedido")[1]["aplicados"] == ["app/nuevo.py", "app/util.py"]
    assert sorted(lineas("R16", "copia_sincronizada")[-1]["copiados"]) == ["app/nuevo.py", "app/util.py"]
    assert sorted(lineas("R16", "aplicado")[0]["escritos"]) == ["app/nuevo.py", "app/util.py"]
    assert [l["retomaba"] for l in lineas("R16", "claude")] == [False, True]


def test_r24_queda_la_respuesta_del_modelo_y_por_que_se_descarto():
    pagina = SimpleNamespace(url="https://alta.test/a", dominio="alta.test", titulo="t", fecha_pagina="",
                             texto="El monte Everest mide 8849 metros sobre el nivel del mar.")
    respuesta = json.dumps([{"afirmacion": "El Everest mide 9999 metros", "cita": "El monte Everest mide 8849 metros"}])

    assert V.extraer(pagina, "altura del Everest", lambda p: f"{respuesta} {CLAVE_GEMINI}") == []
    assert "9999" in lineas("R24", "respuesta_del_modelo")[0]["respuesta"]
    assert lineas("R24", "descartado")[0]["motivo"] == "numero_fuera_de_la_cita"
    assert CLAVE_GEMINI not in diagnostico.archivo().read_text(encoding="utf-8")


def test_v05_la_conversacion_seguida_dice_por_que_no_siguio():
    brain = SimpleNamespace(settings={"asia_2_x": True, voz_manos.CONVERSACION: True}, pending_web="algo")

    assert launcher.follow_up(brain, None, 0, None) is None
    assert voz_manos.escuchar_seguido(SimpleNamespace(settings=brain.settings), lambda: True) is None
    assert lineas("V05", "seguida_no_armada")[0]["hay_voz"] is False
    assert lineas("V05", "seguida_no_escucha")[0]["motivo"] == "algo pendiente"
    assert launcher.pending_names(brain) == ["pending_web"]


def test_v06_con_algo_pendiente_queda_que_la_tecla_no_se_arma():
    brain = SimpleNamespace(settings={"asia_2_x": True, voz_manos.PULSAR: True, "voice_mode": True}, pending_permiso="x")
    antes = puente.via_actual()

    if not launcher.hands_free(brain.settings, voz_manos.PULSAR):
        brain.settings[launcher.VOICE_SETTING] = True

    assert launcher.start_talk_key(object(), SimpleNamespace(interrupt=None), brain) is None
    assert lineas("V06", "tecla_desarmada")[0]["pendientes"] == ["pending_permiso"]
    assert puente.via_actual() == antes


def test_l30_queda_la_rama_de_la_busqueda_sin_la_pregunta():
    from core.actions.explore import ExploreActions

    class Busca(ExploreActions):
        settings = {}

        def active_project(self):
            return "p"

    Busca().handle_search_project_rag("/buscar", {"question": "   "})
    linea = lineas("L30", "buscar")[0]

    assert linea["rama"] == "sin pregunta" and linea["precarga"] is False and linea["segundos"] >= 0


def test_un_hilo_que_sobrevive_a_su_prueba_tampoco_escribe_en_el_log_real(monkeypatch):
    monkeypatch.undo()                  # como queda el proceso entre dos pruebas
    assert not diagnostico.archivo().resolve().is_relative_to(paths.PROJECT_ROOT)


def test_los_nombres_pendientes_nunca_tumban_la_charla():
    class Raro:
        def __bool__(self):
            raise RuntimeError("no se puede comparar")

    assert launcher.pending_names(SimpleNamespace(pending_file="x", offered_search="", otra=1)) == ["pending_file"]
    assert launcher.pending_names(SimpleNamespace(pending_file=Raro())) == []
    assert launcher.pending_names(object()) == []

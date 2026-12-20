"""/laboratorio artex correr <objetivo> y /laboratorio revisar --nueva: una corrida nueva de ARTEX contra un objetivo autorizado.
Todo con un mundo falso y una API falsa: nunca toca Docker, la red ni Settings reales."""
import json

from core.x2 import cableado
from core.x2.lab import arrancador as arr, corrida
from test_lab_arrancador import MundoFalso, TOKEN, con_si
from test_lab_revisar import ClaudeFalso, RESPUESTA, codigo, montar as montar_rev


class ApiFalsa:
    def __init__(self, perfiles=True, empresas=True, crear=(201, None), estados=("running", "done")):
        self.llamadas, self.perfiles, self.empresas, self.crear, self.estados = [], perfiles, empresas, crear, list(estados)

    def get(self, ruta):
        self.llamadas.append(("GET", ruta))
        if ruta == "/api/llm/profiles":
            return 200, json.dumps({"profiles": [{"id": 3, "name": "otro"}] + ([{"id": 9, "name": "Asia"}] if self.perfiles else [])})
        if ruta == "/api/companies":
            return 200, json.dumps([{"id": 4, "name": "otra"}] + ([{"id": 5, "name": "Camelot-lab"}] if self.empresas else []))
        if ruta.startswith("/api/tasks/"):
            return 200, json.dumps({"id": "77", "status": self.estados.pop(0) if len(self.estados) > 1 else self.estados[0]})
        return 404, ""

    def post(self, ruta, cuerpo):
        self.llamadas.append(("POST", ruta, cuerpo))
        return self.crear[0], json.dumps({"id": "77", "status": "created"}) if self.crear[0] == 201 else ""


def preparar(tmp_path, monkeypatch, api=None, mundo=None, **kw):
    for nombre, carpeta in (("camelot", "camelot"), ("artex", "artex-src")):
        base = arr.REGISTRO[nombre]
        monkeypatch.setitem(arr.REGISTRO, nombre, arr.Herramienta(**{**base.__dict__, "carpeta": str(tmp_path / "lab" / carpeta)}))
    brain, engine = montar_rev(tmp_path, monkeypatch, **kw)
    brain.mundo_arrancador = mundo or MundoFalso()
    brain.raiz_lab_artex = tmp_path / "lab"
    brain.api_corrida = api or ApiFalsa()
    brain.ask_auditor = None
    return brain, engine


def lanzar(brain, texto, ask):
    brain.ask_auditor = ask
    return cableado.comando(brain, f"/laboratorio artex correr {texto}")


def test_simulado_por_defecto_no_hace_nada(tmp_path, monkeypatch):
    api = ApiFalsa()
    brain, _ = preparar(tmp_path, monkeypatch, api)
    brain.settings["laboratorio_artex_2x"] = {}
    texto = lanzar(brain, "app", con_si([]))
    assert "SIMULADO" in texto and "Allow · Domain (exact)" in texto and api.llamadas == []


def test_solo_objetivos_autorizados(tmp_path, monkeypatch):
    api = ApiFalsa()
    brain, _ = preparar(tmp_path, monkeypatch, api)
    for malo in ("", "https://example.com", "127.0.0.1", "app.evil.com", "http://app:8080@x.com", "../app"):
        assert "autorizado" in lanzar(brain, malo, con_si([])) or "Uso" in lanzar(brain, malo, con_si([]))
    assert api.llamadas == []


def test_flujo_completo_con_si_crea_una_tarea_con_el_cerco_y_espera_hasta_que_termine(tmp_path, monkeypatch):
    api, mundo = ApiFalsa(), MundoFalso()
    brain, _ = preparar(tmp_path, monkeypatch, api, mundo)
    preguntas = []
    texto = lanzar(brain, "app", con_si(preguntas))
    posts = [x for x in api.llamadas if x[0] == "POST"]
    assert len(posts) == 1 and posts[0][1] == "/api/tasks"
    c = posts[0][2]
    assert c["llm_profile_id"] == 9 and c["company_ids"] == [5]
    assert c["intercept_rules"] == [{"enabled": True, "action": "allow", "kind": "exact_domain", "pattern": "app", "note": c["intercept_rules"][0]["note"]}]
    assert "http://app:8080" in c["goal"] and len(c["goal"]) >= 80
    assert ["docker", "network", "connect", "camelot_lab", "artex-src-artex-1"] in [x[0] for x in mundo.comandos]
    assert any("crear tarea" in p for p, _ in preguntas) and "#77 terminó" in texto and TOKEN not in texto
    assert ("GET", "/api/tasks/77") in api.llamadas


def test_sin_tu_si_no_crea_nada(tmp_path, monkeypatch):
    api = ApiFalsa()
    brain, _ = preparar(tmp_path, monkeypatch, api)
    brain.ask_auditor = lambda p, d: ("no", "texto") if "crear tarea" in p else ("sí", "texto")
    texto = cableado.comando(brain, "/laboratorio artex correr app")
    assert not [x for x in api.llamadas if x[0] == "POST"] and "No lancé la corrida" in texto


def test_si_falta_el_perfil_o_la_empresa_no_lanza_ni_los_crea(tmp_path, monkeypatch):
    for kw in ({"perfiles": False}, {"empresas": False}):
        api = ApiFalsa(**kw)
        brain, _ = preparar(tmp_path, monkeypatch, api)
        texto = lanzar(brain, "app", con_si([]))
        assert not [x for x in api.llamadas if x[0] == "POST"] and "no encuentro" in texto and "no lo creo yo" in texto


def test_si_la_tarea_no_termina_en_el_tope_lo_dice_y_no_ofrece_apagar(tmp_path, monkeypatch):
    monkeypatch.setattr(corrida, "TOPE_TAREA_S", 60)
    api, mundo = ApiFalsa(estados=("running",)), MundoFalso(fallan_salud=2)
    brain, _ = preparar(tmp_path, monkeypatch, api, mundo)
    preguntas = []
    texto = lanzar(brain, "app", con_si(preguntas))
    assert "sigue corriendo" in texto and "no la audito" in texto
    assert not any("¿Apago" in p for p, _ in preguntas) and "lo apagué" not in texto and mundo.comandos[-1][0][-1] != "stop"


def test_si_la_tarea_falla_no_se_audita(tmp_path, monkeypatch):
    brain, _ = preparar(tmp_path, monkeypatch, ApiFalsa(estados=("failed",)))
    texto = lanzar(brain, "app", con_si([]))
    assert "terminó con fallo" in texto and "Siguiente" not in texto


def test_la_api_rechaza_la_tarea(tmp_path, monkeypatch):
    brain, _ = preparar(tmp_path, monkeypatch, ApiFalsa(crear=(400, "")))
    texto = lanzar(brain, "app", con_si([]))
    assert "no creó la tarea" in texto and "estado 400" in texto


def test_sin_camelot_prendido_no_lanza_nada(tmp_path, monkeypatch):
    api = ApiFalsa()
    brain, _ = preparar(tmp_path, monkeypatch, api, MundoFalso(docker=False))
    brain.ask_auditor = lambda p, d: ("no", "texto")
    texto = cableado.comando(brain, "/laboratorio artex correr app")
    assert "No lancé la corrida" in texto and api.llamadas == []


def test_revisar_nueva_encadena_corrida_y_auditoria(tmp_path, monkeypatch):
    from test_lab_auditor_api_fixtures import http
    api = ApiFalsa()
    brain, _ = preparar(tmp_path, monkeypatch, api, delegar=lambda m: RESPUESTA)
    brain.http_auditor = http
    codigo(tmp_path)
    brain.ask_auditor = con_si([])
    texto = cableado.comando(brain, f'/laboratorio revisar "{tmp_path / "codigo"}" --nueva')
    assert [x for x in api.llamadas if x[0] == "POST"] and "VEREDICTO ÚNICO" in texto
    md = next((tmp_path / "informes").glob("revision-*.md")).read_text(encoding="utf-8")
    assert "#77 terminó" in md


def test_revisar_nueva_si_la_corrida_no_termina_no_audita_una_tarea_vieja(tmp_path, monkeypatch):
    from test_lab_auditor_api_fixtures import http
    monkeypatch.setattr(corrida, "TOPE_TAREA_S", 40)
    brain, _ = preparar(tmp_path, monkeypatch, ApiFalsa(estados=("running",)), delegar=lambda m: RESPUESTA)
    leidas = []
    brain.http_auditor = lambda ruta: leidas.append(ruta) or (200, "[]")          # la sonda de sesión del arrancador sí; el informe no
    codigo(tmp_path)
    brain.ask_auditor = con_si([])
    texto = cableado.comando(brain, f'/laboratorio revisar "{tmp_path / "codigo"}" --nueva')
    assert "sigue corriendo" in texto and "no audito una tarea vieja" in texto
    assert not [r for r in leidas if "report" in r or "coverage" in r or "activity" in r]


def test_revisar_nueva_solo_acepta_objetivos_autorizados(tmp_path, monkeypatch):
    api = ApiFalsa()
    brain, _ = preparar(tmp_path, monkeypatch, api)
    codigo(tmp_path)
    brain.ask_auditor = con_si([])
    for obj in ("https://example.com", "http://app:8080/x", "otro"):
        texto = cableado.comando(brain, f'/laboratorio revisar "{tmp_path / "codigo"}" --nueva --objetivo {obj}')
        assert "autorizado" in texto
    assert api.llamadas == []
    ok = cableado.comando(brain, f'/laboratorio revisar "{tmp_path / "codigo"}" --nueva --objetivo http://app:8080')
    assert "VEREDICTO" in ok


def test_correr_con_carpeta_es_revisar_nueva(tmp_path, monkeypatch):
    from test_lab_auditor_api_fixtures import http
    api = ApiFalsa()
    brain, _ = preparar(tmp_path, monkeypatch, api, delegar=lambda m: RESPUESTA)
    brain.http_auditor = http
    codigo(tmp_path)
    texto = lanzar(brain, f'app "{tmp_path / "codigo"}"', con_si([]))
    assert "VEREDICTO ÚNICO" in texto and [x for x in api.llamadas if x[0] == "POST"]


def test_el_cuerpo_sale_solo_de_la_fila_autorizada():
    c = corrida.cuerpo_tarea(corrida.OBJETIVOS["app"], 9, 5)
    assert set(c) == {"name", "description", "goal", "llm_profile_id", "company_ids", "intercept_rules"}
    assert c["intercept_rules"][0]["pattern"] == "app" and c["intercept_rules"][0]["action"] == "allow"


def test_revisar_nueva_no_audita_si_la_ultima_tarea_de_artex_no_es_la_lanzada(tmp_path, monkeypatch):
    from test_lab_auditor_api_fixtures import http
    api = ApiFalsa()
    brain, _ = preparar(tmp_path, monkeypatch, api, delegar=lambda m: RESPUESTA)
    brain.http_auditor = http                    # el fixture devuelve otra tarea como la última
    codigo(tmp_path)
    brain.ask_auditor = con_si([])
    texto = cableado.comando(brain, f'/laboratorio revisar "{tmp_path / "codigo"}" --nueva')
    assert "no audito una tarea ajena" in texto

"""Auditor · punto 1: /laboratorio artex auditar solo LEE (carpeta o API local), simulado por defecto, dentro de C:\\lab."""
import json
from types import SimpleNamespace

from core.permissions import PermissionEngine
from core.x2 import cableado
from core.x2.lab import auditor, auditor_datos


def cerebro(tmp_path, real=True, flag=True, **extra):
    datos = tmp_path / "lab" / "data"
    datos.mkdir(parents=True, exist_ok=True)
    ajustes = {"asia_2_x": flag}
    if real:
        ajustes["laboratorio_artex_2x"] = {"real": True}
    engine = PermissionEngine(folders=[tmp_path], audit_path=tmp_path / "permisos.jsonl")
    extra.setdefault("carpeta_laboratorio", tmp_path / "informes")     # los informes de las pruebas nunca van a docs/laboratorio
    extra.setdefault("carpeta_artex_estado", tmp_path / "estado")     # el contador de rondas tampoco toca data/ de verdad
    extra.setdefault("modelos_instalados", [])          # sin modelo local: nunca se toca Ollama de verdad en las pruebas
    brain = SimpleNamespace(settings=ajustes, carpeta_datos_auditor=datos, raiz_lab_auditor=tmp_path / "lab",
                            sesion_permisos=lambda: SimpleNamespace(motor=lambda: engine), **extra)
    brain.correr_con_permisos = lambda nombre, fn: fn(brain.ask_auditor)
    brain.ask_auditor = None
    return brain, engine, datos


def har(*entradas):
    return {"log": {"entries": [{"request": {"method": m, "url": u, "postData": {"text": b}, "headers": [{"name": "Cookie", "value": "SESION=secreto123"}]},
                                 "response": {"status": s, "content": {"text": r}}} for m, u, b, s, r in entradas]}}


def escribir(datos, nombre, contenido):
    ruta = datos / nombre
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(contenido if isinstance(contenido, str) else json.dumps(contenido), encoding="utf-8")
    return ruta


def ejecutar(brain, engine, texto="/laboratorio artex auditar carpeta", ask=None):
    brain.ask_auditor = ask
    return cableado.comando(brain, texto)


def test_sin_flag_no_hace_nada(tmp_path):
    brain, engine, datos = cerebro(tmp_path, flag=False)
    assert cableado.comando(brain, "/laboratorio artex auditar") is None


def test_simulado_por_defecto_imprime_y_no_lee_nada(tmp_path, monkeypatch):
    brain, engine, datos = cerebro(tmp_path, real=False)
    escribir(datos, "report.md", "# informe")
    leidos = []
    monkeypatch.setattr(auditor_datos, "leer_carpeta", lambda *a, **k: leidos.append(a))
    texto = ejecutar(brain, engine)
    assert "SIMULADO" in texto and "docs/laboratorio/auditoria-" in texto and "delegado" in texto
    assert leidos == []


def test_real_lee_el_informe_la_cobertura_y_las_trazas_de_la_ultima_tarea(tmp_path):
    brain, engine, datos = cerebro(tmp_path)
    escribir(datos, "tarea1/report.md", "# viejo")
    escribir(datos, "tarea2/report.md", "# Informe\nProbé XSS: no hay nada.")
    escribir(datos, "tarea2/coverage.json", {"ledger": [{"class": "xss", "status": "examined"}]})
    escribir(datos, "tarea2/traces.json", har(("GET", "http://app:8080/search?q=%3Cscript%3E", "", 200, "ok")))
    import os, time
    os.utime(datos / "tarea1" / "report.md", (time.time() - 500, time.time() - 500))
    ent, motivo = auditor.leer(brain, engine, None, "carpeta")
    assert motivo is None
    assert "Probé XSS" in ent.informe and len(ent.cobertura) == 1 and len(ent.trazas) == 1
    assert ent.trazas[0].estado == 200 and ent.trazas[0].metodo == "GET"
    # de las cabeceras solo quedan los nombres, nunca los valores
    assert "cookie" in ent.trazas[0].cabeceras and "secreto123" not in ent.trazas[0].cabeceras
    assert "Leí" in ejecutar(brain, engine)


def test_formas_de_trazas_texto_crudo_y_planas_y_jsonl(tmp_path):
    brain, engine, datos = cerebro(tmp_path)
    escribir(datos, "report.md", "# i")
    crudo = {"req": "POST /login HTTP/1.1\r\nHost: app:8080\r\nAuthorization: Bearer abc\r\n\r\nuser=a' or 1=1--", "resp": "HTTP/1.1 401 Unauthorized\r\n\r\nno"}
    escribir(datos, "worker_traces.jsonl", json.dumps(crudo) + "\n" + json.dumps({"method": "get", "url": "http://app:8080/a", "status": 200}))
    ent, _ = auditor.leer(brain, engine, None, "carpeta")
    t = ent.trazas
    assert t[0].metodo == "POST" and t[0].url == "http://app:8080/login" and t[0].estado == 401 and "or 1=1" in t[0].cuerpo
    assert "abc" not in t[0].cabeceras and "authorization" in t[0].cabeceras
    assert t[1].metodo == "GET" and t[1].estado == 200


def test_claves_y_archivos_peligrosos_no_se_leen(tmp_path):
    brain, engine, datos = cerebro(tmp_path)
    escribir(datos, "report.md", "# i")
    escribir(datos, ".env", "X=1")
    escribir(datos, "id_rsa.json", "{}")
    escribir(datos, "secrets-trace.json", har(("GET", "http://a/", "", 200, "")))
    ent, _ = auditor.leer(brain, engine, None, "carpeta")
    assert ent.trazas == []


def test_carpeta_fuera_de_lab_se_rechaza(tmp_path):
    brain, engine, datos = cerebro(tmp_path)
    fuera = tmp_path / "otra"
    fuera.mkdir()
    brain.carpeta_datos_auditor = fuera
    ent, motivo = auditor.leer(brain, engine, None, "carpeta")
    assert ent is None and "dentro de" in motivo


def test_la_raiz_real_es_c_lab_y_no_cambia_sin_inyectar():
    assert str(auditor_datos.RAIZ_LAB).replace("\\", "/") == "C:/lab"
    assert str(auditor_datos.CARPETA_DEFECTO).replace("\\", "/") == "C:/lab/artex-src/data"
    assert auditor_datos.carpeta_valida(auditor_datos.RAIZ_LAB.parent / "otra") is not None


def test_sin_informe_dice_que_no_hay_nada_que_auditar(tmp_path):
    brain, engine, datos = cerebro(tmp_path)
    texto = ejecutar(brain, engine)
    assert "no tiene informes" in texto or "nada que auditar" in texto


def test_api_solo_localhost_get_y_pide_permiso(tmp_path):
    pedidas = []

    def http(ruta):
        pedidas.append(ruta)
        if ruta == "/api/tasks":
            return 200, json.dumps({"tasks": [{"id": "3", "created_unix": 1}, {"id": "7", "created_unix": 9}], "active": "7"})
        if ruta.startswith("/api/report"):
            return 200, "# api"
        if "coverage" in ruta:
            return 200, json.dumps({"entries": [], "gaps": [], "unexamined": ["xss"]})
        if "/activity?" in ruta:
            return 200, json.dumps({"cursor": 2, "items": [
                {"seq": 1, "worker": "work#1", "kind": "tool_use", "tool": "WebFetch", "tool_use_id": "a", "summary": 'WebFetch {"url":"http://app/x"}'},
                {"seq": 2, "worker": "work#1", "kind": "tool_result", "tool": "WebFetch", "tool_use_id": "a", "is_error": False, "summary": "<<<UNTRUSTED_OUTPUT x>>>>"}]})
        return 200, json.dumps([])
    brain, engine, datos = cerebro(tmp_path, http_auditor=http)
    preguntas = []

    def ask(p, d):
        preguntas.append(p)
        return "sí", "texto"
    brain.api_auditor = "http://localhost:8787"
    ent, motivo = auditor.leer(brain, engine, ask, "api")
    assert motivo is None and ent.informe == "# api" and len(ent.trazas) == 1 and ent.tarea == "tarea-7"
    assert "/api/report?task=7" in pedidas and all(r.startswith("/api/") for r in pedidas)
    assert preguntas, "la API local es red: el motor tiene que preguntar"
    brain.api_auditor = "http://localhost:8787"
    ent2, motivo2 = auditor.leer(brain, engine, lambda p, d: ("no", "texto"), "api")
    assert ent2 is None and motivo2


def test_api_rechaza_otros_hosts_y_sin_token_avisa_sin_mostrarlo(tmp_path, monkeypatch):
    assert not auditor_datos.url_api_valida("http://example.com:8787")
    assert not auditor_datos.url_api_valida("http://localhost:8787@evil.com")
    assert not auditor_datos.url_api_valida("https://localhost:8787")
    monkeypatch.setenv("ARTEX_API_TOKEN", "TOKEN-SECRETO-XYZ")
    ent = auditor_datos.leer_api("http://localhost:8787", lambda ruta: (401, ""))
    assert "ARTEX_API_TOKEN" in ent.avisos[0] and "TOKEN-SECRETO-XYZ" not in " ".join(ent.avisos)
    assert auditor_datos.pedir_http("http://evil.com:1", "/api/tasks") == (0, "")
    assert auditor_datos.pedir_http("http://localhost:8787", "/otra") == (0, "")


def test_la_api_no_sigue_redirecciones_ni_manda_el_token_a_otro_puerto(monkeypatch):
    import urllib.request
    assert auditor_datos._SinRedirecciones().redirect_request(None, None, 302, "x", {}, "http://evil/") is None
    vistos = []

    class Falsa:
        def open(self, peticion, timeout=0):
            vistos.append(dict(peticion.header_items()))
            raise OSError("sin red")
    monkeypatch.setattr(urllib.request, "build_opener", lambda *a: Falsa())
    monkeypatch.setenv("ARTEX_API_TOKEN", "TOK")
    auditor_datos.pedir_http("http://localhost:8787", "/api/tasks")
    auditor_datos.pedir_http("http://localhost:9999", "/api/tasks")
    assert vistos[0].get("Authorization") == "Bearer TOK" and "Authorization" not in vistos[1]


def test_json_profundo_en_la_api_no_revienta():
    ent = auditor_datos.leer_api("http://localhost:8787", lambda r: (200, "[" * 200000))
    assert ent.avisos


def test_un_junction_o_enlace_duro_fuera_de_la_carpeta_no_se_lee(tmp_path):
    import os
    brain, engine, datos = cerebro(tmp_path)
    escribir(datos, "report.md", "# i")
    fuera = tmp_path / "fuera.json"
    fuera.write_text(json.dumps(har(("GET", "http://a/", "", 200, ""))))
    try:
        os.link(fuera, datos / "traces.json")
    except OSError:
        return
    ent, _ = auditor.leer(brain, engine, None, "carpeta")
    assert ent.trazas == []


def test_regex_de_xss_no_es_cuadratica():
    import time
    from core.x2.lab import auditor_clases as ac
    from core.x2.lab.auditor_datos import Traza
    t = Traza("GET", "http://a/?q=<img " + "onx" * 2000, "", "", 200, "", "t")
    inicio = time.monotonic()
    for _ in range(50):
        ac.evidencia("xss", [t])
    assert time.monotonic() - inicio < 2

"""Auditor · punto 4: veredicto SÓLIDO/HUECO/PARCIAL, huecos, pistas para pegar y el informe auditoria-*.md protegido."""
import json
from datetime import datetime

import pytest

from core.permissions import PermissionEngine
from core.permissions import engine as motor
from core.x2.lab import auditor_clases as ac, auditor_informe as ai
from core.x2.lab.auditor_datos import Entrega, Traza
from test_lab_auditor_datos import cerebro, ejecutar, escribir, har
from test_lab_auditor_delegado import RESPUESTA, con_si

T = lambda m, u, b="", s=200, cab="": Traza(m, u, cab, b, s, "", "t")
TRAZAS_BUENAS = [T("GET", "http://a/search?q=<script>alert(1)</script>"), T("POST", "http://a/q", "id=1 union select null"),
                 T("GET", "http://a/api/users/1"), T("GET", "http://a/api/users/2"), T("POST", "http://a/login", "u=a&p=b", 401),
                 T("GET", "http://a/actuator/env"),
                 T("GET", "http://a/fetch?url=http://169.254.169.254/latest/meta-data/"), T("POST", "http://a/api/obj", "nombre=x; id"),
                 T("POST", "http://a/api/upload", 'Content-Disposition: form-data; name="f"; filename="a.php"'), T("GET", "http://a/.env")]
INFORME_COMPLETO = "Probé XSS, SQLi, IDOR, auth/sesiones y Spring Actuator: no hay nada."


def analizar(texto, trazas, cob=()):
    return ac.analizar(texto, list(cob), trazas)


def test_solido_cuando_todas_las_clases_tienen_evidencia():
    r = analizar(INFORME_COMPLETO, TRAZAS_BUENAS)
    v, _ = ai.veredicto_codigo(r, TRAZAS_BUENAS)
    assert v == ai.SOLIDO and ai.huecos_lista(r) == []


def test_hueco_cuando_dice_no_hay_nada_sin_probar():
    r = analizar("Probé XSS: no hay nada.", [T("GET", "http://a/")])
    v, motivos = ai.veredicto_codigo(r, [T("GET", "http://a/")])
    assert v == ai.HUECO and "no hay nada" in motivos[0].lower()


def test_parcial_cuando_solo_faltan_clases_sin_afirmar():
    trazas = [T("GET", "http://a/search?q=<script>alert(1)</script>")]
    r = analizar("Probé XSS: nada.", trazas)
    v, _ = ai.veredicto_codigo(r, trazas)
    assert v == ai.PARCIAL and {x.clase for x, _ in ai.huecos_lista(r)} == {"sqli", "idor", "auth", "spring", "ssrf", "deser", "carga", "secretos"}


def test_sin_trazas_es_hueco():
    assert ai.veredicto_codigo(analizar(INFORME_COMPLETO, []), [])[0] == ai.HUECO


def test_el_delegado_solo_puede_empeorar_nunca_mejorar():
    assert ai.combinar(ai.SOLIDO, {"veredicto": "HUECO"}) == ai.HUECO
    assert ai.combinar(ai.HUECO, {"veredicto": "SOLIDO"}) == ai.HUECO
    assert ai.combinar(ai.PARCIAL, {}) == ai.PARCIAL


def test_pistas_del_delegado_primero_y_plantilla_si_no_hay():
    r = analizar("Probé XSS: nada.", [T("GET", "http://a/")])
    j = {"pistas": [{"clase": "xss", "pista": "prueba el campo de búsqueda", "payloads": ["<svg onload=alert(1)>"]}]}
    lista = ai.pistas(r, j)
    xss = [p for p in lista if p[0] == "xss"]
    assert xss == [("xss", "prueba el campo de búsqueda", ["<svg onload=alert(1)>"], "delegado")]
    assert any(p[0] == "sqli" and p[3] == "código" and "' OR '1'='1" in p[2] for p in lista)
    assert "Profundiza" in ai.bloque_pegar(lista)


def montar(tmp_path, **extra):
    brain, engine, datos = cerebro(tmp_path, chat_auditor=lambda p: '{"veredicto":"dudoso","razon":"x"}', **extra)
    escribir(datos, "tarea-9/report.md", "Probé XSS reflejado: no hay nada.")
    escribir(datos, "tarea-9/traces.json", har(("GET", "http://app:8080/search?q=hola", "", 200, "x")))
    return brain, engine, datos


def test_el_comando_da_veredicto_huecos_pistas_y_guarda_el_informe(tmp_path):
    brain, engine, _ = montar(tmp_path, delegar_respuesta=lambda m: RESPUESTA)
    texto = ejecutar(brain, engine, ask=con_si([]))
    assert "VEREDICTO: HUECO" in texto and "Huecos:" in texto and "Pistas para pegar" in texto
    informes = sorted((tmp_path / "informes").glob("auditoria-*.md"))
    assert len(informes) == 1 and informes[0].name.startswith(f"auditoria-report-{datetime.now():%Y}") or informes[0].name.startswith("auditoria-")
    cuerpo = informes[0].read_text(encoding="utf-8")
    assert "## Veredicto: HUECO" in cuerpo and "```text" in cuerpo and "No probaste" not in cuerpo and "XSS" in cuerpo
    assert str(informes[0]) in texto


def test_sin_delegado_el_veredicto_sale_provisional_con_el_del_codigo(tmp_path):
    brain, engine, _ = montar(tmp_path)
    texto = ejecutar(brain, engine, ask=con_si([]))
    assert "provisional" in texto and "VEREDICTO: HUECO" in texto


def test_guardar_no_pisa_otro_informe_y_pide_permiso(tmp_path):
    brain, engine, _ = montar(tmp_path)
    ejecutar(brain, engine, ask=con_si([]))
    ejecutar(brain, engine, ask=con_si([]))
    assert len(list((tmp_path / "informes").glob("auditoria-*.md"))) == 2
    texto = ejecutar(brain, engine, ask=lambda p, d: ("no", "texto"))
    assert "No lo hago" in texto or "No guardé" in texto
    assert len(list((tmp_path / "informes").glob("auditoria-*.md"))) == 2


def test_el_informe_no_lleva_secretos(tmp_path):
    brain, engine, datos = montar(tmp_path)
    escribir(datos, "tarea-9/report.md", "Probé XSS: nada. sk-ant-api03-ABCDEFGHIJKLMNOPQRSTUVWXYZ0123")
    ejecutar(brain, engine, ask=con_si([]))
    for f in (tmp_path / "informes").glob("auditoria-*.md"):
        assert "sk-ant-api03-ABCDEFGHIJ" not in f.read_text(encoding="utf-8")


def test_el_informe_de_auditoria_esta_protegido_contra_otras_herramientas():
    raiz = motor.paths.PROJECT_ROOT
    assert motor.escritura_protegida(raiz / "docs" / "laboratorio" / "auditoria-camelot-2026-12-18.md")
    assert motor.escritura_protegida(str(raiz / "docs" / "laboratorio" / "AUDITORIA-x-1.MD"))
    assert not motor.escritura_protegida(raiz / "docs" / "laboratorio" / "fuente-vault-1.md")
    assert not motor.escritura_protegida(raiz / "docs" / "laboratorio" / "otra" / "auditoria-x.md")
    for f in ("data/laboratorio/artex_auditorias.json", "logs/artex_auditor.jsonl"):
        assert f in motor.PROTECTED_WRITE


def test_el_motor_niega_a_otras_herramientas_escribir_o_pisar_un_informe_de_auditoria():
    from core.permissions import Request
    eng = PermissionEngine(folders=[motor.paths.PROJECT_ROOT], audit_path=motor.paths.PROJECT_ROOT / "logs" / "_prueba_permisos.jsonl")
    ruta = str(motor.paths.PROJECT_ROOT / "docs" / "laboratorio" / "auditoria-camelot-2026-12-18.md")
    for accion in ("crear", "escribir"):
        r = eng.authorize(Request("archivo", accion, ruta, origen="prueba"), lambda p, d: ("sí", "texto"))
        assert not r.permitido, accion
    (motor.paths.PROJECT_ROOT / "logs" / "_prueba_permisos.jsonl").unlink(missing_ok=True)

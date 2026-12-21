"""O1 real: emparejar con código de un solo uso, token por dispositivo, revocar, red local, estático y bitácora. Sin sockets."""
import json

import pytest

from core.permissions import PermissionEngine
from core.x2 import servidor as sv
from core.x2.emparejar import Emparejador

CLAVE = "k" * 40


def montar(tmp_path, **extra):
    autorizar = extra.pop("autorizar", None)
    emp = Emparejador(tmp_path / "d.json", log=tmp_path / "log.jsonl")
    web = tmp_path / "web"
    web.mkdir(exist_ok=True)
    (web / "index.html").write_text("<p>hola</p>", encoding="utf-8")
    (web / "x.exe").write_text("no", encoding="utf-8")
    (tmp_path / "secreto.js").write_text("SECRETO", encoding="utf-8")
    servicio = sv.Servicio(CLAVE, preguntar=lambda t: "eco " + t, emparejador=emp, estatico=web,
                           log=tmp_path / "log.jsonl", autorizar=autorizar, **extra)
    return emp, servicio


def pedir(servicio, metodo, ruta, cuerpo=b"", token=None, cliente="127.0.0.1", host="127.0.0.1:8765", **cab):
    c = {"Host": host}
    if token:
        c["Authorization"] = f"Bearer {token}"
    c.update(cab)
    return servicio.atender(sv.Peticion(metodo, ruta, c, cuerpo, cliente))


def emparejar(emp, servicio, **kw):
    codigo = emp.crear_codigo()
    r = pedir(servicio, "POST", "/emparejar", json.dumps({"codigo": codigo, "nombre": "mi tel"}).encode(), **kw)
    return codigo, r


def test_el_codigo_es_de_un_solo_uso_y_da_un_token_que_sirve(tmp_path):
    emp, s = montar(tmp_path)
    codigo, r = emparejar(emp, s)
    assert r.codigo == 200
    token = r.datos["token"]
    assert pedir(s, "GET", "/yo", token=token).datos["dispositivo"] == "mi tel"
    again = pedir(s, "POST", "/emparejar", json.dumps({"codigo": codigo}).encode())
    assert again.codigo == 401


def test_el_codigo_vence(tmp_path):
    t = [1000.0]
    emp = Emparejador(tmp_path / "d.json", reloj=lambda: t[0], log=tmp_path / "l")
    codigo = emp.crear_codigo()
    t[0] += 301
    assert emp.canjear(codigo, "x") is None


def test_en_disco_solo_el_hash_y_la_bitacora_sin_secretos(tmp_path):
    emp, s = montar(tmp_path)
    codigo, r = emparejar(emp, s)
    token = r.datos["token"]
    assert token not in (tmp_path / "d.json").read_text() and token not in (tmp_path / "log.jsonl").read_text()
    assert codigo not in (tmp_path / "log.jsonl").read_text()


def test_revocar_corta_el_token_y_lista(tmp_path):
    emp, s = montar(tmp_path)
    _, r = emparejar(emp, s)
    assert emp.revocar(r.datos["id"]) is True
    assert pedir(s, "GET", "/yo", token=r.datos["token"]).codigo == 401
    assert emp.listar()[0]["revocado"] is True and emp.revocar("zz") is False


def test_codigos_malos_bloquean(tmp_path):
    emp, s = montar(tmp_path)
    emp.crear_codigo()
    for _ in range(sv.MAX_FALLOS):
        assert pedir(s, "POST", "/emparejar", b'{"codigo": "MALO"}').codigo == 401
    assert pedir(s, "POST", "/emparejar", b'{"codigo": "MALO"}').codigo == 429


def test_el_maestro_solo_vale_desde_este_equipo(tmp_path):
    emp, s = montar(tmp_path, red_local=True)
    assert pedir(s, "GET", "/estado", token=CLAVE).codigo == 200
    r = pedir(s, "GET", "/estado", token=CLAVE, cliente="192.168.1.9", host="192.168.1.5:8765")
    assert r.codigo == 401


def test_red_local_apagada_niega_la_lan_y_encendida_solo_privadas(tmp_path):
    emp, s = montar(tmp_path)
    assert pedir(s, "GET", "/estado", token=CLAVE, cliente="192.168.1.9", host="192.168.1.5:8765").codigo == 403
    emp, s = montar(tmp_path, red_local=True)
    _, r = emparejar(emp, s, cliente="192.168.1.9", host="192.168.1.5:8765")
    assert r.codigo == 200
    t = r.datos["token"]
    assert pedir(s, "GET", "/yo", token=t, cliente="192.168.1.9", host="192.168.1.5:8765").codigo == 200
    assert pedir(s, "GET", "/yo", token=t, cliente="8.8.8.8", host="8.8.8.8:8765").codigo == 403
    assert pedir(s, "GET", "/yo", token=t, cliente="192.168.1.9", host="mi.dominio.com:8765").codigo == 403


def test_origin_solo_el_propio(tmp_path):
    emp, s = montar(tmp_path)
    assert pedir(s, "GET", "/estado", token=CLAVE, origin="http://127.0.0.1:8765").codigo == 200
    assert pedir(s, "GET", "/estado", token=CLAVE, origin="http://evil.example").codigo == 403


def test_estatico_solo_la_carpeta_y_con_csp(tmp_path):
    emp, s = montar(tmp_path)
    r = pedir(s, "GET", "/")
    assert r.codigo == 200 and b"hola" in r.cuerpo and "script-src 'self'" in r.extra["Content-Security-Policy"]
    for ruta in ("/static/../secreto.js", "/static/x.exe", "/static/..%2fsecreto.js", "/static//etc/passwd",
                 "/static/..\\secreto.js"):
        assert pedir(s, "GET", ruta, token=CLAVE).codigo in (401, 404), ruta
    assert pedir(s, "GET", "/static/index.html?token=" + CLAVE).codigo == 401


def test_forma_y_eventos(tmp_path):
    guardado = []
    emp, s = montar(tmp_path, guardar_forma=guardado.append)
    assert pedir(s, "POST", "/forma", b'{"forma": "boxer"}', token=CLAVE).codigo == 200
    assert pedir(s, "POST", "/forma", b'{"forma": "otro"}', token=CLAVE).codigo == 400
    assert guardado == ["boxer"]
    ev = pedir(s, "GET", "/eventos?desde=0", token=CLAVE).datos
    assert ev["eventos"][0]["datos"] == {"forma": "boxer"}
    assert pedir(s, "GET", f"/eventos?desde={ev['ultimo']}", token=CLAVE).datos["eventos"] == []


def test_preguntar_pasa_por_el_veto_del_motor_y_no_guarda_el_texto(tmp_path):
    emp, s = montar(tmp_path, autorizar=lambda accion, d: "vetado")
    assert pedir(s, "POST", "/preguntar", b'{"texto": "hola"}', token=CLAVE).codigo == 403
    emp, s = montar(tmp_path)
    assert pedir(s, "POST", "/preguntar", b'{"texto": "mi frase privada"}', token=CLAVE).datos == {"respuesta": "eco mi frase privada"}
    assert "frase privada" not in (tmp_path / "log.jsonl").read_text()


def test_encender_red_local_pide_segundo_si_y_escucha_en_todas(tmp_path):
    class F:
        def __init__(self, d, m):
            self.direccion = d
    preguntas = []
    ask = lambda p, d: preguntas.append(p) or ("sí", "texto")
    ajustes = {"asia_2_x": True, "servidor_2x": {"red_local": True}}
    engine = PermissionEngine(folders=[tmp_path])
    srv, motivo = sv.encender(ajustes, engine, ask, ruta_token=tmp_path / "t.key", fabrica=F, log=tmp_path / "l")
    assert motivo == "" and srv.direccion[0] == "0.0.0.0" and len(preguntas) == 2 and "red local" in preguntas[1]
    srv, motivo = sv.encender(ajustes, engine, lambda p, d: ("no", "texto") if "red local" in p else ("sí", "texto"),
                              ruta_token=tmp_path / "t.key", fabrica=F, log=tmp_path / "l")
    assert srv is None


# ---- revisión de seguridad de Opus (21-dic)

def test_un_get_sin_cabecera_no_cuenta_como_intento_ni_bloquea(tmp_path):
    emp, s = montar(tmp_path)
    for _ in range(sv.MAX_FALLOS * 3):
        assert pedir(s, "GET", "/x").codigo == 401
    assert pedir(s, "GET", "/static/no-existe.js").codigo == 404 and pedir(s, "GET", "/favicon.ico").codigo == 404
    assert pedir(s, "GET", "/estado", token=CLAVE).codigo == 200


def test_el_veto_del_motor_no_deja_preguntas_pendientes_ni_depende_de_una_ruta(tmp_path):
    engine = PermissionEngine(folders=[tmp_path])
    engine.attended = True
    antes = engine.pending
    autorizar = sv.motor_autorizar({"asia_2_x": True}, engine)
    assert autorizar("POST /preguntar", "abc123") == "" and engine.pending is antes
    assert sv.motor_autorizar({}, engine)("POST /forma", "x")                      # sin el flag, veto
    assert sv.motor_autorizar({"asia_2_x": True}, PermissionEngine(folders=[tmp_path], mode="local"))("POST /forma", "x")


def test_el_contador_dañado_falla_cerrado(tmp_path):
    from core.x2 import contador_claude as cc
    f = tmp_path / "c.json"
    f.write_text("{no es json", encoding="utf-8")
    ok, motivo = cc.puede({"asia_2_x": True}, f)
    assert not ok and "dañado" in motivo
    cc.registrar("delegar", f)
    assert f.read_text(encoding="utf-8") == "{no es json"                      # no lo pisa
    assert "dañado" in cc.resumen({}, f)

"""Lote b1 · punto 2: si el chat de /escritorio no contesta, queda rastro en logs\\servidor.jsonl (rechazo, veto, error o sin texto) y la
app no se queda muda ni bloqueada."""
import json
from pathlib import Path

from test_x2_servidor_real import emparejar, montar, pedir

from core.x2 import escritorio as es

CUERPO = json.dumps({"texto": "hola"}).encode()


def eventos(tmp_path):
    return [json.loads(l) for l in (tmp_path / "log.jsonl").read_text(encoding="utf-8").splitlines()]


def test_un_chat_sin_token_deja_un_rechazo_en_la_bitacora(tmp_path):
    emp, s = montar(tmp_path)
    r = pedir(s, "POST", "/preguntar", CUERPO)
    assert r.codigo == 401
    assert {"evento": "rechazo", "donde": "/preguntar", "codigo": 401}.items() <= next(e for e in eventos(tmp_path) if e["evento"] == "rechazo").items()


def test_un_veto_del_motor_se_anota_con_su_motivo(tmp_path):
    emp, s = montar(tmp_path, autorizar=lambda accion, disp: "En modo local no sale nada a la red.")
    _, r = emparejar(emp, s)
    r = pedir(s, "POST", "/preguntar", CUERPO, token=r.datos["token"])
    assert r.codigo == 403 and "modo local" in r.datos["error"]
    veto = next(e for e in eventos(tmp_path) if e["evento"] == "veto")
    assert veto["codigo"] == 403 and "modo local" in veto["motivo"]


def test_un_fallo_al_contestar_se_anota_con_el_tipo_de_error_y_sin_el_texto(tmp_path):
    emp, s = montar(tmp_path)
    s.preguntar = lambda t: (_ for _ in ()).throw(KeyError("secreto-en-el-mensaje"))
    _, r = emparejar(emp, s)
    r = pedir(s, "POST", "/preguntar", CUERPO, token=r.datos["token"])
    assert r.codigo == 500
    error = next(e for e in eventos(tmp_path) if e["evento"] == "error")
    assert error["tipo"] == "KeyError" and "secreto" not in json.dumps(eventos(tmp_path))


def test_una_respuesta_vacia_dice_que_no_hubo_texto_en_vez_de_una_burbuja_en_blanco(tmp_path):
    emp, s = montar(tmp_path)
    s.preguntar = lambda t: "  "
    _, r = emparejar(emp, s)
    r = pedir(s, "POST", "/preguntar", CUERPO, token=r.datos["token"])
    assert r.codigo == 200 and r.datos["respuesta"].strip() and "terminal" in r.datos["respuesta"]
    assert any(e["evento"] == "sin_texto" for e in eventos(tmp_path))


def test_la_app_no_se_queda_muda_ni_bloqueada_si_se_corta_la_conexion():
    js = (Path(es.__file__).parent / "escritorio_web" / "app.js").read_text(encoding="utf-8")
    enviar = js[js.index("async function enviar"):js.index("async function canjear")]
    assert "try {" in enviar and "catch (e)" in enviar and "finally {" in enviar
    assert enviar.index("finally") < enviar.index("enChat = false") and "No pude hablar con el servicio" in enviar
    assert "Pensando" in enviar

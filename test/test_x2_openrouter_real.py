"""2.x · OpenRouter real con transporte falso: solo :free, tope diario, 429 sin bucle, nada sensible, sin clave en salidas."""
import json
from datetime import datetime, timedelta

import pytest

from core.permissions import PermissionEngine
from core.x2 import openrouter_real as orr, providers_open as po

ON = {"asia_2_x": True}
CLAVE = "sk-or-secreta-1234567890abcdef"
ENTORNO = {"OPENROUTER_API_KEY": CLAVE}
CON_MODELO = {**ON, "openrouter_2x": {"modelo": "meta-llama/x:free"}}


class Ajustes(dict):
    pass


class Transporte:
    def __init__(self, estado=200, modelo="meta-llama/x:free", cuerpo=None):
        self.estado, self.modelo, self.cuerpo, self.llamadas, self.enviado = estado, modelo, cuerpo, 0, None

    def __call__(self, url, cabeceras, cuerpo, timeout):
        self.llamadas += 1
        self.enviado = cuerpo.decode()
        if self.cuerpo is not None:
            return self.estado, self.cuerpo
        return self.estado, json.dumps({"model": self.modelo, "choices": [{"message": {"content": "56"}}],
                                        "usage": {"cost": 0}}).encode()


@pytest.fixture(autouse=True)
def bitacora(tmp_path, monkeypatch):
    monkeypatch.setattr("core.paths.EXTERNAL_AUDIT_FILE", tmp_path / "externos.jsonl")


def pedir(tmp_path, ajustes=None, t=None, etiquetas=(), entorno=ENTORNO, ask=lambda p, d: ("sí", "texto"), **kw):
    t = t or Transporte()
    tope = kw.pop("tope", None) or orr.Tope(tmp_path / "estado.json")
    r = orr.responder(Ajustes(ajustes or CON_MODELO), PermissionEngine(folders=[tmp_path]), [{"role": "user", "content": "¿7 por 8?"}], etiquetas,
                      ask, entorno, t, tope, **kw)
    return r, t, tope


def test_sin_clave_o_flag_apagado_no_hay_red(tmp_path):
    r, t, _ = pedir(tmp_path, entorno={})
    assert r.simulado and t.llamadas == 0
    r, t, _ = pedir(tmp_path, ajustes={"otra": 1})
    assert r.simulado and t.llamadas == 0


def test_responde_y_anota_el_modelo_que_respondio(tmp_path):
    r, t, tope = pedir(tmp_path, t=Transporte(modelo="otro/modelo:free"))
    assert not r.simulado and r.texto == "56" and r.modelo == "otro/modelo:free"
    assert "otro/modelo:free" in orr.resumen(Ajustes(ON), tope)


def test_sin_si_no_se_envia(tmp_path):
    r, t, _ = pedir(tmp_path, ask=lambda p, d: ("no", "texto"))
    assert t.llamadas == 0 and r.texto.startswith("No enviado")


@pytest.mark.parametrize("etiqueta", ["emocional", "confidencial", "codigo_apps", "nombre", "salud"])
def test_lo_delicado_nunca_sale(tmp_path, etiqueta):
    r, t, _ = pedir(tmp_path, etiquetas=(etiqueta,))
    assert r.simulado and t.llamadas == 0


def test_modelo_no_free_con_tope_cero_no_sale(tmp_path):
    r, t, _ = pedir(tmp_path, ajustes={**ON, "openrouter_2x": {"modelo": "openai/gpt-4o"}})
    assert r.simulado and t.llamadas == 0 and "0 USD" in r.texto


def test_modelo_no_free_con_tope_que_yo_subo_si_sale(tmp_path):
    ajustes = {**ON, "openrouter_2x": {"modelo": "openai/gpt-4o", "usd_mes": 1}}
    r, t, _ = pedir(tmp_path, ajustes=ajustes, t=Transporte(modelo="openai/gpt-4o"), tope=orr.Tope(tmp_path / "e.json", usd_mes=1))
    assert not r.simulado and t.llamadas == 1


def test_el_servicio_responde_con_modelo_de_pago_se_descarta(tmp_path):
    with pytest.raises(RuntimeError, match=":free"):
        pedir(tmp_path, t=Transporte(modelo="caro/modelo"))


def test_tope_diario_corta_sin_enviar(tmp_path):
    tope = orr.Tope(tmp_path / "e.json", pedidos_dia=2)
    for _ in range(2):
        pedir(tmp_path, tope=tope)
    r, t, _ = pedir(tmp_path, tope=tope)
    assert t.llamadas == 0 and "tope de 2 pedidos" in r.texto


def test_pedidos_dia_de_settings_solo_baja_el_techo(tmp_path):
    assert orr.Tope.desde({"openrouter_2x": {"pedidos_dia": 99999}}).pedidos_dia == orr.TECHO_PEDIDOS_DIA
    assert orr.Tope.desde({"openrouter_2x": {"pedidos_dia": 3}}).pedidos_dia == 3


def test_429_no_reintenta_y_bloquea(tmp_path):
    t = Transporte(estado=429, cuerpo=b"rate limited")
    tope = orr.Tope(tmp_path / "e.json")
    with pytest.raises(RuntimeError, match="429"):
        pedir(tmp_path, t=t, tope=tope)
    assert t.llamadas == 1
    r, t2, _ = pedir(tmp_path, tope=tope)
    assert t2.llamadas == 0 and "429" in r.texto


def test_429_de_limite_diario_bloquea_hasta_manana(tmp_path):
    ahora = datetime(2026, 12, 20, 10, 0)
    tope = orr.Tope(tmp_path / "e.json", reloj=lambda: ahora)
    with pytest.raises(RuntimeError, match="diario"):
        pedir(tmp_path, t=Transporte(estado=429, cuerpo=b"Rate limit exceeded: free-models-per-day"), tope=tope)
    manana = orr.Tope(tmp_path / "e.json", reloj=lambda: ahora + timedelta(hours=5))
    r, t, _ = pedir(tmp_path, tope=manana)
    assert t.llamadas == 0
    otro_dia = orr.Tope(tmp_path / "e.json", reloj=lambda: ahora + timedelta(days=1, hours=1))
    r, t, _ = pedir(tmp_path, tope=otro_dia)
    assert t.llamadas == 1


def test_secretos_y_nombre_se_tapan_antes_de_salir(tmp_path):
    t = Transporte()
    orr.responder(Ajustes(CON_MODELO), PermissionEngine(folders=[tmp_path]), [{"role": "user", "content": "soy Santiago, clave sk-abcdefghijklmnopqrstuvwx123"}],
                  (), lambda p, d: ("sí", "texto"), ENTORNO, t, orr.Tope(tmp_path / "e.json"), nombres=["Santiago"])
    assert "Santiago" not in t.enviado and "sk-abcdefghijklmnopqrstuvwx123" not in t.enviado and "el usuario" in t.enviado


def test_la_clave_no_aparece_en_errores_ni_en_la_bitacora(tmp_path):
    def malo(url, cabeceras, cuerpo, timeout):
        raise ValueError(cabeceras["Authorization"])
    with pytest.raises(RuntimeError) as e:
        pedir(tmp_path, t=malo)
    assert CLAVE not in str(e.value)
    assert CLAVE not in (tmp_path / "externos.jsonl").read_text(encoding="utf-8")


def test_archivo_de_consumo_danado_falla_cerrado(tmp_path):
    (tmp_path / "e.json").write_text("{no es json", encoding="utf-8")
    r, t, _ = pedir(tmp_path, tope=orr.Tope(tmp_path / "e.json"))
    assert t.llamadas == 0 and "dañado" in r.texto


def test_proveedores_lista_el_modelo_que_respondio(tmp_path, monkeypatch):
    monkeypatch.setattr(orr, "ARCHIVO", tmp_path / "estado.json")
    pedir(tmp_path, t=Transporte(modelo="uno/dos:free"), tope=orr.Tope(tmp_path / "estado.json"))
    assert "uno/dos:free" in po.listar(Ajustes(ON), {})


def test_script_de_prueba_real_sin_clave_no_hace_red(tmp_path):
    import os
    import subprocess
    import sys
    from pathlib import Path

    raiz = Path(__file__).resolve().parents[1]
    entorno = {k: v for k, v in os.environ.items() if k != "OPENROUTER_API_KEY"}
    r = subprocess.run([sys.executable, "-I", str(raiz / "test" / "manual" / "probar_openrouter_real.py"), "--si"],
                       capture_output=True, text=True, env=entorno, cwd=tmp_path, timeout=60)
    assert r.returncode == 3 and "OPENROUTER_API_KEY" in r.stdout


@pytest.mark.parametrize("etiqueta", ["código", "Código_Apps", "SENSIBLE", "privado", "personal"])
def test_etiquetas_con_acentos_o_sinonimos_tampoco_salen(tmp_path, etiqueta):
    r, t, _ = pedir(tmp_path, etiquetas=(etiqueta,))
    assert r.simulado and t.llamadas == 0


def test_tu_nombre_de_settings_se_tapa_aunque_quien_llama_no_lo_pase(tmp_path):
    t = Transporte()
    ajustes = Ajustes({**CON_MODELO, "proveedores_2x": {"nombres": ["Santiago"]}})
    orr.responder(ajustes, PermissionEngine(folders=[tmp_path]), [{"role": "user", "content": "soy Santiago"}], (), lambda p, d: ("sí", "texto"),
                  ENTORNO, t, orr.Tope(tmp_path / "e.json"))
    assert "Santiago" not in t.enviado


def test_una_redireccion_es_un_error_y_no_se_sigue():
    import urllib.request
    assert orr._SinRedireccion().redirect_request(None, None, 302, "x", {}, "http://otro") is None


def test_el_gasto_se_anota_aunque_se_descarte_la_respuesta(tmp_path):
    cuerpo = json.dumps({"model": "caro/modelo", "choices": [{"message": {"content": "x"}}], "usage": {"cost": 0.02}}).encode()
    tope = orr.Tope(tmp_path / "e.json")
    with pytest.raises(RuntimeError):
        pedir(tmp_path, t=Transporte(cuerpo=cuerpo), tope=tope)
    assert tope.estado()["usd"] == pytest.approx(0.02)


def test_el_candado_no_deja_pasar_dos_a_la_vez_y_se_limpia(tmp_path):
    tope = orr.Tope(tmp_path / "e.json", pedidos_dia=1)
    tope.reservar()
    assert not (tmp_path / "e.lock").exists()
    with pytest.raises(orr.ErrorOpenRouter):
        tope.reservar()


LISTA = json.dumps({"data": [
    {"id": "a/pequeno:free", "context_length": 8000, "pricing": {"prompt": "0", "completion": "0"}},
    {"id": "b/grande:free", "context_length": 128000, "pricing": {"prompt": "0", "completion": "0"}},
    {"id": "c/de-pago", "context_length": 999999, "pricing": {"prompt": "0.1", "completion": "0.1"}},
    {"id": "d/falso:free", "context_length": 1, "pricing": {"prompt": "0.5", "completion": "0"}},
]}).encode()


def test_sin_modelo_en_settings_no_sale_nada_ni_hay_uno_fijo(tmp_path):
    r, t, _ = pedir(tmp_path, ajustes=ON)
    assert r.simulado and t.llamadas == 0 and "no hay modelo elegido" in r.texto
    assert not hasattr(orr, "MODELO_POR_DEFECTO")


def test_la_lista_trae_solo_free_de_precio_cero_con_mas_contexto_primero():
    llamadas = []

    def get(url, cab, timeout):
        llamadas.append((url, dict(cab)))
        return 200, LISTA

    libres, origen = orr.modelos_gratis({}, get)
    assert libres == ["b/grande:free", "a/pequeno:free"] and "pública" in origen
    assert llamadas == [(orr.URL_MODELOS, {})]          # sin clave no manda ninguna cabecera


def test_con_clave_usa_primero_los_que_permite_tu_cuenta_y_si_falla_la_publica():
    vistas = []

    def get(url, cab, timeout):
        vistas.append(url)
        return (200, LISTA) if url == orr.URL_MODELOS_USUARIO else (404, b"")

    libres, origen = orr.modelos_gratis(ENTORNO, get)
    assert vistas == [orr.URL_MODELOS_USUARIO] and "cuenta" in origen and libres[0] == "b/grande:free"

    vistas.clear()

    def get2(url, cab, timeout):
        vistas.append(url)
        return (404, b"") if url == orr.URL_MODELOS_USUARIO else (200, LISTA)

    assert orr.modelos_gratis(ENTORNO, get2)[1].startswith("lista pública") and len(vistas) == 2


def test_el_404_muestra_el_cuerpo_sin_la_clave_y_sin_proponer_relajar_la_politica(tmp_path):
    cuerpo = json.dumps({"error": {"message": f"No endpoints found matching your data policy ({CLAVE})", "code": 404}}).encode()

    with pytest.raises(RuntimeError) as e:
        pedir(tmp_path, t=Transporte(estado=404, cuerpo=cuerpo))

    texto = str(e.value)
    assert "404" in texto and "No endpoints found matching your data policy" in texto and CLAVE not in texto
    assert "No la toco" in texto and "otro modelo :free" in texto
    assert not any(p in texto.lower() for p in ("activa", "habilita", "permite que", "relaja tu", "cambia tu política"))


def test_un_error_sin_cuerpo_util_sigue_diciendo_el_codigo(tmp_path):
    with pytest.raises(RuntimeError) as e:
        pedir(tmp_path, t=Transporte(estado=500, cuerpo=b"<html>caido</html>"))

    assert "HTTP 500" in str(e.value) and CLAVE not in str(e.value)


def test_el_script_elige_un_free_de_la_lista_y_pregunta_con_red_grabada(tmp_path, capsys):
    import importlib.util
    from pathlib import Path

    ruta = Path(__file__).resolve().parents[1] / "test" / "manual" / "probar_openrouter_real.py"
    spec = importlib.util.spec_from_file_location("probar_or_t", ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    t = Transporte(modelo="b/grande:free")
    motor = PermissionEngine(folders=[tmp_path], config_path=tmp_path / "permisos.json", audit_path=tmp_path / "audit.jsonl")
    codigo = modulo.main(["--si"], engine=motor, transporte=t, transporte_modelos=lambda u, c, to: (200, LISTA), entorno=ENTORNO,
                         tope=orr.Tope(tmp_path / "estado.json"))
    salida = capsys.readouterr().out
    assert codigo == 0 and "Elijo b/grande:free" in salida and "b/grande:free" in salida and t.llamadas == 1
    assert CLAVE not in salida and json.loads(t.enviado)["model"] == "b/grande:free"


def test_el_script_listar_pide_el_si_antes_de_pedir_la_lista(tmp_path, capsys):
    import importlib.util
    from pathlib import Path

    ruta = Path(__file__).resolve().parents[1] / "test" / "manual" / "probar_openrouter_real.py"
    spec = importlib.util.spec_from_file_location("probar_or_t2", ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    t, pedidas = Transporte(), []

    def lista(u, c, to):
        pedidas.append(u)
        return 200, LISTA

    codigo = modulo.main(["--listar"], transporte=t, transporte_modelos=lista, entorno=ENTORNO, entrada=lambda p: "no")
    assert codigo == 2 and pedidas == [] and t.llamadas == 0 and "Cancelado" in capsys.readouterr().out      # sin sí: ni la lista
    codigo = modulo.main(["--listar"], transporte=t, transporte_modelos=lista, entorno=ENTORNO, entrada=lambda p: "si")
    assert codigo == 0 and len(pedidas) >= 1 and t.llamadas == 0 and "a/pequeno:free" in capsys.readouterr().out


# ---------- lote del 20-dic: 429 por modelo, cuerpo visible, relevo con tu «sí», sin simulacro falso, preferir los que respondieron

class Por429:
    """Transporte que contesta según el modelo pedido: 429 para los de `malos`, 200 para el resto."""
    def __init__(self, malos=(), cuerpo=b'{"error": {"message": "Provider returned error: temporarily rate-limited upstream"}}'):
        self.malos, self.cuerpo, self.vistos = set(malos), cuerpo, []

    def __call__(self, url, cabeceras, cuerpo, timeout):
        modelo = json.loads(cuerpo)["model"]
        self.vistos.append(modelo)
        if modelo in self.malos:
            return 429, self.cuerpo
        return 200, json.dumps({"model": modelo, "choices": [{"message": {"content": "56"}}], "usage": {"cost": 0}}).encode()


def con_modelo(modelo):
    return Ajustes({**ON, "openrouter_2x": {"modelo": modelo}})


def test_un_429_bloquea_solo_ese_modelo_y_otro_free_sigue_libre(tmp_path):
    tope = orr.Tope(tmp_path / "e.json")
    t = Por429({"a/uno:free"})
    with pytest.raises(orr.Limite429) as e:
        pedir(tmp_path, ajustes=con_modelo("a/uno:free"), t=t, tope=tope)
    assert e.value.modelo == "a/uno:free" and not e.value.cuenta
    assert tope.bloqueado("a/uno:free") and not tope.bloqueado("b/dos:free")
    r, _, _ = pedir(tmp_path, ajustes=con_modelo("b/dos:free"), t=t, tope=tope)
    assert r.enviado and r.modelo == "b/dos:free"
    r2, _, _ = pedir(tmp_path, ajustes=con_modelo("a/uno:free"), t=t, tope=tope)       # el mismo modelo sigue esperando, sin tocar la red
    assert not r2.enviado and "para ese modelo" in r2.texto and t.vistos.count("a/uno:free") == 1


@pytest.mark.parametrize("cuerpo", [b'{"error": {"message": "Rate limit exceeded: free-models-per-day"}}',
                                    b'{"error": {"message": "Rate limit exceeded: free-models-per-min"}}'])
def test_si_el_servicio_dice_que_el_limite_es_de_la_cuenta_se_espera_para_todos(tmp_path, cuerpo):
    tope = orr.Tope(tmp_path / "e.json")
    with pytest.raises(orr.Limite429) as e:
        pedir(tmp_path, ajustes=con_modelo("a/uno:free"), t=Por429({"a/uno:free"}, cuerpo), tope=tope)
    assert e.value.cuenta and tope.bloqueado("cualquier/otro:free")


def test_el_cuerpo_del_429_se_muestra_sin_la_clave(tmp_path):
    cuerpo = json.dumps({"error": {"message": f"Provider X temporarily rate-limited, key {CLAVE}"}}).encode()
    with pytest.raises(orr.Limite429) as e:
        pedir(tmp_path, ajustes=con_modelo("a/uno:free"), t=Por429({"a/uno:free"}, cuerpo))
    assert "temporarily rate-limited" in str(e.value) and CLAVE not in str(e.value) and "429" in str(e.value)


def test_tras_un_429_se_ofrece_con_tu_si_el_siguiente_free_y_se_usa(tmp_path):
    preguntas, t = [], Por429({"a/uno:free"})

    def ask(p, d):
        preguntas.append(p)
        return "sí", "texto"

    r = orr.responder_con_relevo(con_modelo("a/uno:free"), PermissionEngine(folders=[tmp_path]), [{"role": "user", "content": "¿7 por 8?"}], (), ask,
                                 ENTORNO, t, orr.Tope(tmp_path / "e.json"), lista=lambda: ["a/uno:free", "b/dos:free", "c/tres:free"])
    assert t.vistos == ["a/uno:free", "b/dos:free"] and r.modelo == "b/dos:free" and r.enviado
    assert len(preguntas) == 2 and "a/uno:free" in preguntas[1] and "429" in preguntas[1] and "b/dos:free" in preguntas[1]


def test_si_dices_que_no_al_relevo_no_se_envia_nada_mas(tmp_path):
    t, respuestas = Por429({"a/uno:free"}), iter([("sí", "texto"), ("no", "texto")])
    r = orr.responder_con_relevo(con_modelo("a/uno:free"), PermissionEngine(folders=[tmp_path]), [{"role": "user", "content": "x"}], (),
                                 lambda p, d: next(respuestas), ENTORNO, t, orr.Tope(tmp_path / "e.json"), lista=lambda: ["a/uno:free", "b/dos:free"])
    assert t.vistos == ["a/uno:free"] and not r.enviado and r.texto.startswith("No enviado")


def test_el_relevo_es_uno_solo_nunca_un_bucle(tmp_path):
    t = Por429({"a/uno:free", "b/dos:free", "c/tres:free"})
    with pytest.raises(orr.Limite429):
        orr.responder_con_relevo(con_modelo("a/uno:free"), PermissionEngine(folders=[tmp_path]), [{"role": "user", "content": "x"}], (),
                                 lambda p, d: ("sí", "texto"), ENTORNO, t, orr.Tope(tmp_path / "e.json"),
                                 lista=lambda: ["a/uno:free", "b/dos:free", "c/tres:free"])
    assert t.vistos == ["a/uno:free", "b/dos:free"]


def test_no_hay_relevo_si_el_limite_es_de_la_cuenta_ni_si_no_hay_otro_libre(tmp_path):
    t = Por429({"a/uno:free"}, b'{"error": {"message": "free-models-per-day"}}')
    with pytest.raises(orr.Limite429):
        orr.responder_con_relevo(con_modelo("a/uno:free"), PermissionEngine(folders=[tmp_path]), [{"role": "user", "content": "x"}], (),
                                 lambda p, d: ("sí", "texto"), ENTORNO, t, orr.Tope(tmp_path / "e.json"), lista=lambda: ["a/uno:free", "b/dos:free"])
    assert t.vistos == ["a/uno:free"]
    t = Por429({"a/uno:free"})
    with pytest.raises(orr.Limite429) as e:
        orr.responder_con_relevo(con_modelo("a/uno:free"), PermissionEngine(folders=[tmp_path]), [{"role": "user", "content": "x"}], (),
                                 lambda p, d: ("sí", "texto"), ENTORNO, t, orr.Tope(tmp_path / "f.json"), lista=lambda: ["a/uno:free"])
    assert "No hay otro modelo" in str(e.value) and t.vistos == ["a/uno:free"]


def test_se_prefieren_los_que_ya_respondieron_y_se_saltan_los_que_esperan(tmp_path):
    tope = orr.Tope(tmp_path / "e.json")
    assert orr.siguiente_libre(["a/uno:free", "b/dos:free"], tope) == "a/uno:free"
    tope.respondio("b/dos:free")
    assert orr.siguiente_libre(["a/uno:free", "b/dos:free"], tope) == "b/dos:free"
    tope.bloquear(modelo="b/dos:free", cuenta=False)
    assert orr.siguiente_libre(["a/uno:free", "b/dos:free"], tope) == "a/uno:free"
    assert orr.siguiente_libre(["a/uno:free"], tope, excluir=("a/uno:free",)) == ""
    assert "b/dos:free" in orr.resumen(Ajustes(ON), tope)           # /proveedores dice quién espera


def test_un_no_enviado_no_se_confunde_con_un_simulacro(tmp_path):
    r, _, _ = pedir(tmp_path, ask=lambda p, d: ("no", "texto"))
    assert not r.enviado and r.texto.startswith("No enviado")
    r, _, _ = pedir(tmp_path)
    assert r.enviado and not r.simulado
    r, _, _ = pedir(tmp_path, entorno={})
    assert r.simulado and not r.enviado

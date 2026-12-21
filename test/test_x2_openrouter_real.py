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
    assert codigo == 0 and "Elijo el primero de la lista" in salida and "b/grande:free" in salida and t.llamadas == 1
    assert CLAVE not in salida and json.loads(t.enviado)["model"] == "b/grande:free"


def test_el_script_listar_no_pregunta_nada(tmp_path, capsys):
    import importlib.util
    from pathlib import Path

    ruta = Path(__file__).resolve().parents[1] / "test" / "manual" / "probar_openrouter_real.py"
    spec = importlib.util.spec_from_file_location("probar_or_t2", ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    t = Transporte()
    codigo = modulo.main(["--listar"], transporte=t, transporte_modelos=lambda u, c, to: (200, LISTA), entorno=ENTORNO)
    assert codigo == 0 and t.llamadas == 0 and "a/pequeno:free" in capsys.readouterr().out

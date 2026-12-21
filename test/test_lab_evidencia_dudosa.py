"""Auditor del laboratorio: si la evidencia es dudosa se marca «débil», nunca «fuerte» (un falso «probado» sube el veredicto)."""
import pytest

from core.x2.lab import auditor_clases as ac
from core.x2.lab.auditor_datos import Traza


def t(metodo, url, cuerpo="", estado=200, respuesta="", cabeceras=""):
    return Traza(metodo=metodo, url=url, cuerpo=cuerpo, estado=estado, respuesta=respuesta, cabeceras=cabeceras)


def test_un_decimal_en_el_cuerpo_no_es_una_ip_privada():
    r = ac.evidencia("ssrf", [t("POST", "https://app.test/api/precio", "precio=10.5&cantidad=2")])
    assert r.evidencia != ac.FUERTE and r.n == 0


@pytest.mark.parametrize("cuerpo", ["version=10.5.2", "total=192.168", "n=172.16", "x=10.0.0"])
def test_no_hay_ip_sin_sus_cuatro_numeros(cuerpo):
    assert ac.evidencia("ssrf", [t("POST", "https://app.test/api/x", cuerpo)]).evidencia != ac.FUERTE


@pytest.mark.parametrize("cuerpo", ["url=http://10.0.0.5/admin", "u=http://192.168.1.10/", "u=http://169.254.169.254/latest/meta-data",
                                    "u=http://127.0.0.1:8080/"])
def test_una_ip_interna_completa_si_cuenta(cuerpo):
    assert ac.evidencia("ssrf", [t("POST", "https://app.test/fetch", cuerpo)]).evidencia == ac.FUERTE


def test_access_token_de_un_login_no_es_un_secreto_expuesto():
    login = t("POST", "https://app.test/api/login", '{"user":"a","pass":"b"}', 200,
              '{"access_token":"eyJhbGciOiJIUzI1NiJ9.abcdefghijk.lmnopqrstuv","token_type":"bearer"}')
    r = ac.evidencia("secretos", [login])
    assert r.evidencia != ac.FUERTE


def test_access_token_en_cualquier_respuesta_solo_es_debil():
    r = ac.evidencia("secretos", [t("GET", "https://app.test/api/perfil", "", 200, '{"access_token":"abcdef123456"}')])
    assert r.evidencia == ac.DEBIL


def test_un_archivo_de_configuracion_con_respuesta_sigue_siendo_fuerte():
    assert ac.evidencia("secretos", [t("GET", "https://app.test/.env", "", 200, "DB_PASSWORD=hunter2hunter2")]).evidencia == ac.FUERTE


def test_una_clave_privada_o_aws_en_la_respuesta_sigue_siendo_fuerte():
    r = ac.evidencia("secretos", [t("GET", "https://app.test/api/debug", "", 200, "-----BEGIN RSA PRIVATE KEY-----\nMIIE")])
    assert r.evidencia == ac.FUERTE


# ------------------------------------------------------------ data/ de artex-src no se lee como código

def _lab_con_artex(tmp_path, monkeypatch):
    from core.x2.lab import arrancador as arr, banco_pruebas

    raiz = tmp_path / "lab"
    artex = raiz / "artex-src"
    (artex / "src").mkdir(parents=True)
    (artex / "data" / "traces").mkdir(parents=True)
    (artex / "src" / "app.py").write_text("print('hola')\n", encoding="utf-8")
    (artex / "data" / "traces" / "t.json").write_text('{"access_token": "abc"}', encoding="utf-8")
    h = arr.Herramienta("artex", str(artex), ("docker-compose.yml",), "c", "http://127.0.0.1:8787/api/health", vedadas=("data",))
    monkeypatch.setattr(banco_pruebas, "RAIZ_LAB", raiz)
    monkeypatch.setattr(arr, "REGISTRO", {"artex": h})
    return artex


def test_la_carpeta_data_de_artex_no_entra_en_la_revision(tmp_path, monkeypatch):
    from core.laboratorio import adaptadores as ad

    artex = _lab_con_artex(tmp_path, monkeypatch)
    rutas, _ = ad.rutas_del_proyecto(artex)
    assert "./src/app.py" in rutas or "./src" in rutas
    assert not any(r.startswith("./data") for r in rutas)
    assert "data" in ad.carpetas_excluidas(artex)


def test_data_de_otro_repo_sigue_revisandose(tmp_path, monkeypatch):
    from core.laboratorio import adaptadores as ad

    _lab_con_artex(tmp_path, monkeypatch)
    otro = tmp_path / "otro"
    (otro / "data").mkdir(parents=True)
    (otro / "data" / "x.py").write_text("x = 1\n", encoding="utf-8")
    rutas, _ = ad.rutas_del_proyecto(otro)
    assert any(r.startswith("./data") for r in rutas)


def test_la_revision_de_fuente_tampoco_lee_data_de_artex(tmp_path, monkeypatch):
    from core.x2.lab import fuente

    artex = _lab_con_artex(tmp_path, monkeypatch)
    (artex / "data" / "secreto.py").write_text("API_KEY = 'x'\n", encoding="utf-8")
    codigo, *_ = fuente.recorrer(artex)
    assert [rel for _, rel in codigo] and not any("data" in str(rel).replace("\\", "/").split("/")[:1] for _, rel in codigo)

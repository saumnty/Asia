"""2.x: bitácora del cifrado y lista de lo confidencial; pedir la contraseña oculta."""
import json

import pytest

from core.x2 import cifrado, cifrado_registro as reg, secreto


def test_la_bitacora_solo_lleva_lo_acordado(tmp_path):
    log = tmp_path / "cifrado.jsonl"
    reg.anotar("cifrar", nombre=r"C:\Users\yo\Documentos\secreto.pdf", tamano=1234, ok=True, archivo=log)
    reg.anotar("recordar", candidatas=3, ok=False, motivo="mala_clave", archivo=log)
    lineas = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()]
    assert lineas[0]["nombre"] == "secreto.pdf" and lineas[0]["tamano"] == 1234 and lineas[0]["ok"] is True
    assert lineas[1]["candidatas"] == 3 and lineas[1]["motivo"] == "mala_clave"
    assert set().union(*lineas) <= {"fecha", *reg.LLAVES}
    assert "Documentos" not in log.read_text(encoding="utf-8") and "Users" not in log.read_text(encoding="utf-8")


def test_la_bitacora_ignora_lo_que_no_es_suyo(tmp_path):
    log = tmp_path / "cifrado.jsonl"
    reg.anotar("cifrar", ok="MiContrasena123", tamano="MiContrasena123", candidatas="x", motivo="MiContrasena123", archivo=log)
    assert "MiContrasena123" not in log.read_text(encoding="utf-8")


def test_evento_desconocido(tmp_path):
    with pytest.raises(ValueError):
        reg.anotar("pista", archivo=tmp_path / "x.jsonl")


def test_si_no_se_puede_escribir_no_rompe(tmp_path):
    (tmp_path / "carpeta").write_text("soy un archivo")
    reg.anotar("cifrar", ok=True, archivo=tmp_path / "carpeta" / "x.jsonl")


def test_confidenciales_por_huella_sin_guardar_rutas(tmp_path):
    lista = tmp_path / "conf.json"
    reg.registrar_confidencial(tmp_path / "factura.pdf", archivo=lista)
    assert reg.es_confidencial(tmp_path / "factura.pdf", archivo=lista)
    assert reg.es_confidencial(str(tmp_path / "x" / ".." / "factura.pdf"), archivo=lista)
    assert not reg.es_confidencial(tmp_path / "otro.pdf", archivo=lista)
    assert "factura" not in lista.read_text(encoding="utf-8") and str(tmp_path) not in lista.read_text(encoding="utf-8")


def test_confidenciales_se_suman(tmp_path):
    lista = tmp_path / "conf.json"
    reg.registrar_confidencial(tmp_path / "a", archivo=lista)
    reg.registrar_confidencial(tmp_path / "b", archivo=lista)
    assert reg.es_confidencial(tmp_path / "a", archivo=lista) and reg.es_confidencial(tmp_path / "b", archivo=lista)


def test_un_archivo_cifrado_es_confidencial_donde_este(tmp_path, monkeypatch):
    monkeypatch.setattr(cifrado, "PERFIL", cifrado.RAPIDO)
    (tmp_path / "a.txt").write_bytes(b"x")
    hecho = cifrado.cifrar_ruta(tmp_path / "a.txt", "una clave larga")
    movido = tmp_path / "otro-nombre.bin"
    hecho.destino.rename(movido)
    assert reg.es_confidencial(movido, archivo=tmp_path / "nada.json")
    assert not reg.es_confidencial(tmp_path / "a.txt", archivo=tmp_path / "nada.json")


@pytest.mark.parametrize("texto", ["", None, "a\nb", "x" * 500, "\\\\servidor\\c\\a.txt"])
def test_es_confidencial_con_cosas_raras(tmp_path, texto):
    assert not reg.es_confidencial(texto, archivo=tmp_path / "nada.json")


def test_lista_rota_no_rompe(tmp_path):
    lista = tmp_path / "conf.json"
    lista.write_text("no es json")
    assert not reg.es_confidencial(tmp_path / "a", archivo=lista)


# ------------------------------------------------------------ contraseña oculta

def test_sin_terminal_no_pide(monkeypatch):
    class SinTerminal:
        def isatty(self):
            return False

    monkeypatch.setattr(secreto.sys, "stdin", SinTerminal())
    assert secreto.pedir("clave: ") is None


def test_pedir_dos_veces():
    respuestas = iter(["una clave larga", "una clave larga"])
    assert secreto.pedir_dos_veces(lambda m: next(respuestas), "x") == ("una clave larga", "")
    respuestas = iter(["una clave larga", "otra distinta"])
    clave, motivo = secreto.pedir_dos_veces(lambda m: next(respuestas), "x")
    assert clave is None and "No coinciden" in motivo and "una clave" not in motivo
    clave, motivo = secreto.pedir_dos_veces(lambda m: None, "x")
    assert clave is None and "cancelado" in motivo

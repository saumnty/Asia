"""V: modelo de visión local (simulado) y OCR para /imagen y @imagen; las imágenes nunca salen."""
from types import SimpleNamespace

import pytest
from PIL import Image

from config.settings_manager import SettingsManager
from core import attachments, provenance
from core.confidential import OutgoingRequest, check as puede_salir
from core.permissions import PermissionEngine, RED, Request
from core.x2 import imagen, vision

SI = lambda *a: ("sí", "texto")


@pytest.fixture
def mundo(tmp_path):
    foto = tmp_path / "foto.png"
    Image.new("RGB", (2400, 300), "white").save(foto)
    s = SettingsManager()
    s.set("asia_2_0", True)
    s.set("asia_2_x", True)
    return SimpleNamespace(settings=s), foto, tmp_path


def correr(mundo, op, ask=SI):
    brain, foto, tmp = mundo
    return imagen.comando_imagen(brain, f'"{foto}" {op}', PermissionEngine(folders=[tmp]), ask)


def test_sin_modelo_usa_el_ocr_del_sistema_y_no_describe(mundo):
    mundo[0].ocr_imagen = lambda ruta: "FACTURA 12"
    assert "FACTURA 12" in correr(mundo, "texto")
    assert correr(mundo, "describir") == vision.SIN_MODELO


def test_modelo_simulado_lo_dice(mundo):
    mundo[0].settings.set("vision_2x", {"modelo": "simulado"})
    assert "[simulado]" in correr(mundo, "texto") and "[simulado]" in correr(mundo, "describir")


class Cliente:
    def __init__(self):
        self.llamadas = []

    def chat(self, **kw):
        self.llamadas.append(kw)
        return {"message": {"content": "un gato"}}


def test_ollama_recibe_un_png_chico_sin_descargar(mundo):
    cliente = Cliente()
    mundo[0].modelo_vision = vision.VisionOllama("moondream", "http://127.0.0.1:11434", cliente)
    assert "un gato" in correr(mundo, "describir")
    enviado = cliente.llamadas[0]
    png = enviado["messages"][0]["images"][0]
    assert enviado["model"] == "moondream" and png.startswith(b"\x89PNG") and "keep_alive" not in enviado
    import io

    assert max(Image.open(io.BytesIO(png)).size) == vision.MAX_LADO


@pytest.mark.parametrize("modelo,host", [("gemma3:cloud", "http://127.0.0.1:11434"), ("llava", "https://ollama.com"),
                                         ("llava", "http://192.168.1.5:11434"), ("../x", "localhost")])
def test_solo_local(modelo, host):
    with pytest.raises(vision.ErrorVision):
        vision.VisionOllama(modelo, host, Cliente())


def test_lo_de_una_imagen_nunca_sale(mundo):
    mundo[0].ocr_imagen = lambda ruta: "dato privado"
    with provenance.request_sources(provenance.Fragment(provenance.USUARIO, "x")) as turno:
        correr(mundo, "texto")
        assert provenance.IMAGEN in provenance.labels_of(turno)
        s = mundo[0].settings
        s.set("confidential_mode", "abierto")
        decision = puede_salir(OutgoingRequest(messages=[], turn=turno), s, authorized=True)
        assert not decision.allowed and "imagen" in decision.reason
    motor = PermissionEngine(folders=[mundo[2]], mode="abierto")
    for pedido in (Request("proveedor", "enviar", "gemini", nivel=RED, etiquetas={"imagen"}),
                   Request("mcp:x", "leer", "y", etiquetas={"imagen"}),
                   Request("delegado", "delegar", "claude-code", etiquetas={"imagen"})):
        assert motor.authorize(pedido, SI).permitido is False


def test_adjunto_con_modelo_y_sin_el(mundo, monkeypatch):
    from core import ocr

    monkeypatch.setattr(ocr, "image_text", lambda p: "del OCR")
    assert "del OCR" in attachments.read_image(mundo[1], 1000).content
    mundo[0].settings.set("vision_2x", {"modelo": "simulado"})
    assert "[simulado]" in attachments.read_image(mundo[1], 1000).content
    mundo[0].settings.set("asia_2_x", False)
    assert "del OCR" in attachments.read_image(mundo[1], 1000).content


def test_el_launcher_marca_el_adjunto_de_imagen():
    import inspect

    import launcher

    assert 'Fragment(IMAGEN, "adjunto de imagen")' in inspect.getsource(launcher)

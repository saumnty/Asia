"""Dispositivos, capas 2 a 4, en simulado: transporte falso. Sin sockets, sin red."""
import socket
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from core import paths
from core.permissions import PermissionEngine
from core.x2 import aparatos, cableado
from core.x2 import dispositivos as dv

FIX = Path(__file__).resolve().parent / "fixtures" / "dispositivos"
ON = {"asia_2_x": True}
FOTO = "https://ejemplo.org/a/foto.jpg"
MAC_TV = "F4:F5:D8:11:22:33"


class Transporte:
    def __init__(self, falla=False):
        self.enviados, self.falla = [], falla

    def _anota(self, *dato):
        if self.falla:
            raise OSError("192.168.1.40 no responde")

        self.enviados.append(dato)

    def cast(self, ip, mensaje):
        self._anota("cast", ip, mensaje)

    def tv(self, ip, mensaje):
        self._anota("tv", ip, mensaje)

    def wol(self, paquete, destino, puerto):
        self._anota("wol", paquete, destino, puerto)


class Preguntas:
    def __init__(self, *respuestas):
        self.respuestas, self.hechas = list(respuestas), []

    def __call__(self, pregunta, detalle):
        self.hechas.append(f"{pregunta} {detalle}")
        return (self.respuestas.pop(0), "texto") if self.respuestas else None


@pytest.fixture(autouse=True)
def sin_red(monkeypatch):
    def prohibido(*a, **k):
        raise AssertionError("no debía abrir nada")

    monkeypatch.setattr(socket, "socket", prohibido)
    monkeypatch.setattr(subprocess, "Popen", prohibido)


@pytest.fixture
def mundo(tmp_path):
    carpeta = tmp_path / "simulado"
    carpeta.mkdir()

    for nombre, fuente in (("arp.txt", "arp_es.txt"), ("mdns.json", "mdns.json")):
        (carpeta / nombre).write_text((FIX / fuente).read_text(encoding="utf-8"), encoding="utf-8")

    fuente = dv.FuenteSimulada(carpeta)
    tv = next(d for d in dv.descubrir(fuente)[0] if d.mac == MAC_TV)
    almacen = dv.Autorizados(tmp_path / "fuera" / "a.json")
    almacen.guardar([{"alias": "tv-sala", "mac": MAC_TV, "instancia": tv.instancia, "desde": ""}])
    engine = PermissionEngine(folders=[tmp_path])
    brain = SimpleNamespace(settings=ON, fuente_dispositivos=fuente, autorizados_dispositivos=almacen,
                            bitacora_dispositivos=tmp_path / "bit.jsonl", transporte_aparatos=Transporte(),
                            sesion_permisos=lambda: SimpleNamespace(motor=lambda: engine))
    return brain, engine


def decir(brain, texto, ask):
    brain.correr_con_permisos = lambda nombre, fn: fn(ask)
    return cableado.comando(brain, texto)


def test_el_paquete_magico():
    paquete = aparatos.paquete_magico("aa-bb-cc-dd-ee-f0")
    assert len(paquete) == 102 and paquete[:6] == b"\xff" * 6 and paquete[6:] == bytes.fromhex("aabbccddeef0") * 16

    for mala in ("", "aa:bb", "FF:FF:FF:FF:FF:FF", "01:00:5E:00:00:01", "00:00:00:00:00:00"):
        with pytest.raises(ValueError):
            aparatos.paquete_magico(mala)


@pytest.mark.parametrize("url", [
    "http://ejemplo.org/a.jpg", "https://192.168.1.1/a.jpg", "https://8.8.8.8/a.jpg", "https://localhost/a.jpg",
    "https://nas.local/a.jpg", "https://u:p@ejemplo.org/a.jpg", "https://ejemplo.org/a.exe", "file:///c:/a.jpg",
    "https://ejemplo.org/a.jpg\n", "https://2130706433/a.jpg", "https://ejemplo.org:x/a.jpg", "C:\\fotos\\a.jpg",
    "https://127.0.0.%31/a.mp4", "https://0x7f.0.0.0x1/a.mp4", "https://x.%6c%6f%63%61%6c/a.mp4",
    "https://router.home.arpa/a.mp4", "https://printer.localdomain/a.mp4", "https://@ejemplo.org/a.jpg"])
def test_direcciones_que_no_van_a_la_tv(url):
    assert aparatos.url_para_la_tv(url) is None


def test_cada_accion_pregunta_y_envia_solo_lo_dicho(mundo, tmp_path):
    brain, _ = mundo
    ask = Preguntas("sí en esta sesión", "sí", "sí")
    assert decir(brain, f"/transmitir tv-sala {FOTO}", ask) == "Enviado a tv-sala."
    assert decir(brain, "/tv tv-sala pausa", ask) == "Enviado a tv-sala."
    assert decir(brain, "/tv tv-sala subir", ask) == "Enviado a tv-sala."
    assert len(ask.hechas) == 3 and "ejemplo.org" in ask.hechas[0]
    cast, pausa, _ = brain.transporte_aparatos.enviados
    assert cast[1] == "192.168.1.40" and cast[2]["media"]["contentType"] == "image/jpeg"
    assert pausa[2]["key"] == "MEDIA_PAUSE"
    bitacora = (tmp_path / "bit.jsonl").read_text(encoding="utf-8")
    assert "tv-sala" in bitacora and "192.168" not in bitacora and "ejemplo.org" not in bitacora and "F4:F5" not in bitacora


def test_sin_si_o_sin_nadie_no_sale_nada(mundo):
    brain, engine = mundo

    for ask in (Preguntas("no"), None):
        assert decir(brain, "/tv tv-sala pausa", ask) != "Enviado a tv-sala."

    engine.attended = False
    assert decir(brain, "/tv tv-sala pausa", Preguntas("sí")) != "Enviado a tv-sala."
    assert not brain.transporte_aparatos.enviados


def test_modo_local_y_flag_apagado(mundo):
    brain, engine = mundo
    engine.mode = "local"
    assert decir(brain, "/tv tv-sala pausa", Preguntas("sí")) == aparatos.MODO_LOCAL
    engine.mode = "normal"
    brain.settings = {**ON, "confidential_mode": "local"}
    assert decir(brain, "/despertar tv-sala", Preguntas("sí")) == aparatos.MODO_LOCAL
    brain.settings = {}
    assert decir(brain, "/tv tv-sala pausa", Preguntas("sí")) is None
    assert not brain.transporte_aparatos.enviados


def test_un_aparato_que_cambio_o_no_esta_no_recibe_nada(mundo):
    brain, _ = mundo
    ask = Preguntas("sí", "sí")
    assert "no está en tu lista" in decir(brain, "/tv otro pausa", ask)
    lista = brain.autorizados_dispositivos.cargar()
    brain.autorizados_dispositivos.guardar([{**lista[0], "instancia": "Otra tele"}])
    assert "cambió su identidad" in decir(brain, f"/transmitir tv-sala {FOTO}", ask)
    assert not ask.hechas and not brain.transporte_aparatos.enviados
    assert decir(brain, "/tv tv-sala confirmar", ask) == aparatos.USO_TV


def test_despertar_anotado_a_mano(mundo):
    brain, _ = mundo
    ask = Preguntas("sí", "sí")
    assert "Anotado pc2" in decir(brain, "/despertar anotar pc2 aa:bb:cc:dd:ee:f0", ask)
    assert decir(brain, "/despertar pc2", ask) == "Enviado a pc2."
    _, paquete, destino, puerto = brain.transporte_aparatos.enviados[0]
    assert (destino, puerto, len(paquete)) == ("255.255.255.255", 9, 102)
    assert "cambió su identidad" in decir(brain, "/tv pc2 pausa", Preguntas("sí"))
    assert "Ya hay" in decir(brain, "/despertar anotar pc2 aa:bb:cc:dd:ee:f2", ask)
    assert "no vale" in decir(brain, "/despertar anotar pc3 ff:ff:ff:ff:ff:ff", ask)


def test_sin_transporte_no_se_envia_y_un_fallo_no_ensena_la_ip(mundo):
    brain, _ = mundo
    brain.transporte_aparatos = None
    assert decir(brain, "/tv tv-sala pausa", Preguntas("sí")) == aparatos.SIN_TRANSPORTE
    brain.transporte_aparatos = Transporte(falla=True)
    assert decir(brain, "/tv tv-sala pausa", Preguntas("sí")) == "No se pudo (OSError)."


def test_la_pregunta_dice_que_se_envia_aunque_la_voz_salte_el_detalle(mundo):
    brain, _ = mundo
    preguntas = []

    def ask(pregunta, detalle):
        preguntas.append(pregunta)
        return "no", "voz"

    decir(brain, f"/transmitir tv-sala {FOTO}", ask)
    decir(brain, "/tv tv-sala pausa", ask)
    decir(brain, "/despertar tv-sala", ask)

    assert "¿Transmito a tv-sala lo de ejemplo.org?" in preguntas[0] and "«pausa»" in preguntas[1]
    assert "¿Despierto tv-sala?" in preguntas[2]


def test_la_tv_o_cast_solo_si_el_aparato_anuncia_ese_servicio(mundo):
    brain, _ = mundo
    fuente = brain.fuente_dispositivos
    servicios = fuente.carpeta / "mdns.json"
    servicios.write_text(servicios.read_text(encoding="utf-8").replace("_androidtvremote2._tcp", "_airplay._tcp"),
                         encoding="utf-8")
    ask = Preguntas("sí")

    assert "no anuncia" in decir(brain, "/tv tv-sala pausa", ask) and not ask.hechas

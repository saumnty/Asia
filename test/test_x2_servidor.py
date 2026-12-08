"""O1 (esqueleto): solo 127.0.0.1, token y rutas inocuas. Transporte simulado: no se abre ningún puerto."""
import io
import json

import pytest

from core import paths
from core.permissions import PermissionEngine
from core.x2 import servidor as sv

CLAVE = "k" * 40
ON = {"asia_2_x": True}


def si(p, d):
    return "sí", "texto"


def pedir(servicio, metodo="GET", ruta="/estado", cuerpo=b"", cliente="127.0.0.1", **cabeceras):
    base = {"Host": "127.0.0.1:8765", "Authorization": f"Bearer {CLAVE}"}
    base.update({k.replace("_", "-").title(): v for k, v in cabeceras.items()})
    return servicio.atender(sv.Peticion(metodo, ruta, {k: v for k, v in base.items() if v is not None}, cuerpo,
                                        cliente))


def test_con_token_contesta_el_estado():
    assert pedir(sv.Servicio(CLAVE)) == sv.Respuesta(200, {"ok": True, "pregunta": False})


@pytest.mark.parametrize("cabecera", [None, "", "Bearer", "Bearer otro", f"Basic {CLAVE}", "Bearer ñ"])
def test_sin_el_token_exacto_no(cabecera):
    assert pedir(sv.Servicio(CLAVE), authorization=cabecera).codigo == 401


@pytest.mark.parametrize("extra", [{"cliente": "192.168.1.20"}, {"host": "evil.example:8765"},
                                   {"host": "127.0.0.1:1"}, {"host": None}, {"origin": "https://evil.example"}])
def test_lo_que_no_es_este_equipo_se_niega_aun_con_token(extra):
    assert pedir(sv.Servicio(CLAVE), **extra).codigo == 403


def test_demasiados_tokens_malos_bloquean_un_rato():
    ahora = [0.0]
    servicio = sv.Servicio(CLAVE, reloj=lambda: ahora[0])

    for _ in range(sv.MAX_FALLOS):
        assert pedir(servicio, authorization="Bearer malo").codigo == 401

    assert pedir(servicio).codigo == 429
    ahora[0] = sv.BLOQUEO + 1
    assert pedir(servicio).codigo == 200


def test_preguntar_solo_texto_corto():
    vistos = []
    servicio = sv.Servicio(CLAVE, preguntar=lambda t: vistos.append(t) or "hola")
    ok = pedir(servicio, "POST", "/preguntar", json.dumps({"texto": "qué tal"}).encode())

    assert ok == sv.Respuesta(200, {"respuesta": "hola"}) and vistos == ["qué tal"]

    for cuerpo in (b"x", b"[]", b'{"texto": 3}', b'{"texto": "  "}', b"[" * 7000, json.dumps({"texto": "a" * 3000}).encode()):
        assert pedir(servicio, "POST", "/preguntar", cuerpo).codigo == 400

    assert pedir(servicio, "POST", "/preguntar", b"a" * (sv.MAX_CUERPO + 1)).codigo == 413
    assert pedir(sv.Servicio(CLAVE), "POST", "/preguntar", b"{}").codigo == 501


@pytest.mark.parametrize("metodo, ruta", [("POST", "/ejecutar"), ("GET", "/archivos"), ("DELETE", "/estado")])
def test_no_hay_mas_rutas(metodo, ruta):
    assert pedir(sv.Servicio(CLAVE), metodo, ruta).codigo == 404


def test_sin_token_largo_no_hay_servicio():
    with pytest.raises(ValueError):
        sv.Servicio("corto")


def test_el_token_se_crea_una_vez_y_esta_fuera_del_alcance_de_las_herramientas(tmp_path):
    ruta = tmp_path / "servidor" / "token.key"
    primero = sv.token(ruta)

    assert len(primero) >= sv.LARGO_MINIMO and sv.token(ruta) == primero
    assert paths.SERVER_TOKEN_FILE.suffix == ".key"       # SECRET_NAMES del motor

    ruta.write_text("corto", encoding="ascii")
    with pytest.raises(ValueError):
        sv.token(ruta)


class ServidorFalso:
    def __init__(self, direccion, manejador):
        self.direccion, self.manejador = direccion, manejador


def encender(tmp_path, ask=si, settings=ON, mode="normal"):
    engine = PermissionEngine(folders=[tmp_path], mode=mode)
    return sv.encender(settings, engine, ask, ruta_token=tmp_path / "token.key", fabrica=ServidorFalso)


def test_encender_pide_tu_si_y_solo_en_127(tmp_path):
    preguntas = []
    servidor, motivo = encender(tmp_path, ask=lambda p, d: preguntas.append(p) or ("sí", "texto"))

    assert motivo == "" and servidor.direccion == ("127.0.0.1", sv.PUERTO)
    assert preguntas and "127.0.0.1" in preguntas[0]


@pytest.mark.parametrize("opciones", [{"settings": {}}, {"mode": "local"}, {"ask": None},
                                      {"ask": lambda p, d: ("no", "texto")}])
def test_sin_flag_en_local_o_sin_si_no_hay_servidor_ni_token(tmp_path, opciones):
    servidor, motivo = encender(tmp_path, **opciones)

    assert servidor is None and motivo and not (tmp_path / "token.key").exists()


def test_el_manejador_http_con_un_socket_simulado(tmp_path, capsys):
    peticion = (f"GET /estado HTTP/1.1\r\nHost: 127.0.0.1:8765\r\nAuthorization: Bearer {CLAVE}\r\n"
                "Connection: close\r\n\r\n").encode()
    salida = io.BytesIO()

    class Enchufe:
        def settimeout(self, segundos):
            pass

        def makefile(self, modo, *args):
            return io.BytesIO(peticion)

        def sendall(self, datos):
            salida.write(datos)

    sv._manejador(sv.Servicio(CLAVE))(Enchufe(), ("127.0.0.1", 50000), None)

    assert salida.getvalue().startswith(b"HTTP/1.0 200") and b'"ok": true' in salida.getvalue()
    assert CLAVE not in capsys.readouterr().err

"""Cloudflare: JWT de Access con claves de juguete, servidor de entrada sin sockets y clientes con transporte falso."""
import base64
import io
import json

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from config.settings_manager import SettingsManager
from core.gastos.libro import LibroGastos
from core.permissions import PermissionEngine
from core.x2 import cloudflare, cloudflare_access, cloudflare_red

AHORA = 1_800_000_000
SECRETO = b"s" * 40
CUENTA = "0123456789abcdef0123456789abcdef"
CLAVE = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTRA = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def b64(datos: bytes) -> str:
    return base64.urlsafe_b64encode(datos).rstrip(b"=").decode()


def jwks(clave=CLAVE, kid="k1"):
    n = clave.public_key().public_numbers()
    return {"keys": [{"kty": "RSA", "kid": kid, "alg": "RS256", "n": b64(n.n.to_bytes(256, "big")),
                      "e": b64(n.e.to_bytes(3, "big"))}]}


def token(clave=CLAVE, alg="RS256", kid="k1", **cambios):
    datos = {"iss": "https://miequipo.cloudflareaccess.com", "aud": ["app1"], "exp": AHORA + 60, "iat": AHORA,
             "email": "Yo@Ejemplo.org", **cambios}
    cabeza, cuerpo = b64(json.dumps({"alg": alg, "kid": kid}).encode()), b64(json.dumps(datos).encode())
    firma = clave.sign(f"{cabeza}.{cuerpo}".encode(), padding.PKCS1v15(), hashes.SHA256())
    return f"{cabeza}.{cuerpo}.{b64(firma)}"


def correo(tok, claves=None):
    return cloudflare_access.correo_verificado(tok, claves or jwks(), "miequipo", "app1", lambda: AHORA)


def test_jwt_valido():
    assert correo(token()) == "yo@ejemplo.org"


@pytest.mark.parametrize("tok", [
    token(clave=OTRA),                                   # firmado por otro
    token(alg="none"), token(alg="HS256"), token(kid="otro"),
    token(iss="https://otro.cloudflareaccess.com"), token(aud=["app2"]), token(aud="app10"),
    token(exp=AHORA - 100), token(nbf=AHORA + 100), token(exp="mañana"), token(email=None),
    token()[:-6] + "AAAAAA", "a.b", "a.b.c", "", "x" * 9000,
])
def test_jwt_rechazado(tok):
    assert correo(tok) is None


def test_clave_corta_no_vale():
    corta = rsa.generate_private_key(public_exponent=65537, key_size=1024)
    n = corta.public_key().public_numbers()
    claves = {"keys": [{"kty": "RSA", "kid": "k1", "n": b64(n.n.to_bytes(128, "big")), "e": b64(n.e.to_bytes(3, "big"))}]}
    assert correo(token(clave=corta), claves) is None


def ajustes(**extra):
    s = SettingsManager()
    s.set("asia_2_0", True)
    s.set("asia_2_x", True)
    s.set("cloudflare_2x", {"activo": True, "dominio": "asia.ejemplo.org", "acciones": ["estado"], "access_correo": "yo@ejemplo.org",
                            "access_equipo": "miequipo", "access_aud": "app1", "cuenta": CUENTA, "pasarela": "mi-puerta", **extra})
    return s


def motor(tmp_path, mode="normal"):
    return PermissionEngine(folders=[tmp_path], mode=mode)


def entrada(tmp_path, mode="normal"):
    s = ajustes()
    return cloudflare.EntradaRemota(s, motor(tmp_path, mode), SECRETO,
                                    cloudflare_access.verificador(s, jwks(), lambda: AHORA), reloj=lambda: AHORA)


def pedir(servidor, tok=None, cuerpo=None, **cabeceras):
    cuerpo = cuerpo or json.dumps({"accion": "estado", "ts": AHORA, "nonce": "n" * 20}).encode()
    cab = {"Host": "asia.ejemplo.org", "Cf-Access-Jwt-Assertion": tok or token(),
           "X-Asia-Firma": cloudflare.firmar(SECRETO, cuerpo), "Content-Length": str(len(cuerpo)), **cabeceras}
    return servidor.manejar("POST", "/remoto", cab, io.BytesIO(cuerpo).read)


def test_entrada_http_con_jwt_de_verdad(tmp_path):
    codigo, cuerpo = pedir(cloudflare_red.ServidorEntrada(entrada(tmp_path)))
    assert (codigo, json.loads(cuerpo)) == (200, {"ok": True})


def test_entrada_http_rechaza(tmp_path):
    servidor = cloudflare_red.ServidorEntrada(entrada(tmp_path))
    assert pedir(servidor, tok=token(clave=OTRA))[0] == 401
    assert pedir(servidor, **{"Content-Length": "999999999"})[0] == 413
    assert pedir(servidor, **{"Content-Length": "-1"})[0] == 400
    assert pedir(servidor, **{"Transfer-Encoding": "chunked"})[0] == 411
    assert servidor.manejar("POST", "/remoto", {}, None, "192.168.1.9")[0] == 403


def test_confidencial_local_corta_la_entrada(tmp_path):
    assert pedir(cloudflare_red.ServidorEntrada(entrada(tmp_path, "local")))[0] == 503


def test_manejador_http_sin_sockets(tmp_path):
    clase = cloudflare_red.ServidorEntrada(entrada(tmp_path)).manejador()
    m = clase.__new__(clase)
    cuerpo = json.dumps({"accion": "estado", "ts": AHORA, "nonce": "m" * 20}).encode()
    m.command, m.path, m.client_address = "POST", "/remoto", ("127.0.0.1", 1)
    m.headers = {"Host": "asia.ejemplo.org", "Cf-Access-Jwt-Assertion": token(),
                 "X-Asia-Firma": cloudflare.firmar(SECRETO, cuerpo), "Content-Length": str(len(cuerpo))}
    m.rfile, m.wfile, m.request_version, m.requestline = io.BytesIO(cuerpo), io.BytesIO(), "HTTP/1.1", "POST /remoto"
    m.do_POST()
    assert m.wfile.getvalue().startswith(b"HTTP/1.0 200")


def test_sin_fabrica_no_se_abre_nada(tmp_path):
    s = ajustes()
    servidor = cloudflare_red.ServidorEntrada(entrada(tmp_path))
    assert servidor.encender(s, motor(tmp_path), lambda *a: ("sí", "texto")) == (False, cloudflare_red.SIMULADO)
    creados = []
    fabrica = lambda direccion, manejador: creados.append(direccion) or "srv"
    assert servidor.encender(s, motor(tmp_path), None, fabrica)[0] is False and not creados      # sin quien diga sí
    assert servidor.encender(s, motor(tmp_path), lambda *a: ("sí", "texto"), fabrica) == (True, "")
    assert creados == [("127.0.0.1", cloudflare_red.PUERTO)]


class Transporte:
    def __init__(self, respuesta, codigo=200):
        self.llamadas, self.respuesta, self.codigo = [], respuesta, codigo

    def __call__(self, url, cabeceras, cuerpo, segundos):
        self.llamadas.append((url, cabeceras, json.loads(cuerpo)))
        return self.codigo, json.dumps(self.respuesta).encode()


ENTORNO = {"CLOUDFLARE_API_TOKEN": "tok-secreto-123"}


def cliente(tmp_path, transporte, mode="normal", entorno=ENTORNO, **extra):
    return cloudflare_red.ClienteCloudflare(ajustes(**extra), motor(tmp_path, mode), transporte, entorno)


def test_cliente_ai_gateway_y_workers(tmp_path):
    t = Transporte({"choices": [{"message": {"content": "hola"}}]})
    assert cliente(tmp_path, t).completar("que tal", "debate") == {"texto": "hola", "usd": 0.0}
    url, cabeceras, cuerpo = t.llamadas[0]
    assert url.startswith(f"https://gateway.ai.cloudflare.com/v1/{CUENTA}/mi-puerta/")
    assert cabeceras["Authorization"] == "Bearer tok-secreto-123" and cuerpo["messages"][0]["content"] == "que tal"
    t = Transporte({"result": {"response": "hola"}})
    assert cliente(tmp_path, t).completar("x", "debate", respaldo=True)["texto"] == "hola"
    assert t.llamadas[0][0].startswith(f"https://api.cloudflare.com/client/v4/accounts/{CUENTA}/ai/run/@cf/")


@pytest.mark.parametrize("kw", [{"mode": "local"}, {"entorno": {}}, {"cuenta": "../x"}, {"pasarela": "a/b"},
                                {"modelo": "@cf/../x"}])
def test_cliente_no_sale(tmp_path, kw):
    t = Transporte({})
    with pytest.raises(cloudflare_red.ErrorCloudflare):
        cliente(tmp_path, t, **kw).completar("x", "debate")
    assert not t.llamadas


def test_el_error_no_lleva_el_token(tmp_path):
    def roto(url, cabeceras, *a):
        raise RuntimeError(cabeceras["Authorization"])

    with pytest.raises(cloudflare_red.ErrorCloudflare) as error:
        cliente(tmp_path, roto).completar("x", "debate")
    assert "tok-secreto" not in str(error.value) and error.value.__cause__ is None


def test_de_punta_a_punta_con_ai_gateway(tmp_path):
    tope = {"usd_dia": 1.0, "por_funcion": {"debate": 1.0}}
    s = ajustes(ai_gateway=tope)
    t = Transporte({"choices": [{"message": {"content": "una idea"}}]})
    puerta = cloudflare.AIGateway(s, LibroGastos(tmp_path / "gastos.jsonl", {"usd_mes": 5.0}))
    r = puerta.consultar("ideas para mi tesis", "debate", {"usuario"}, motor(tmp_path), lambda *a: ("sí", "texto"),
                         cliente(tmp_path, t, ai_gateway=tope))
    assert r.texto == "una idea", r.motivo
    assert r.usd > 0 and len(t.llamadas) == 1

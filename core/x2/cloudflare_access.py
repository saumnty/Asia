"""Verificación del JWT de Cloudflare Access (cabecera `cf-access-jwt-assertion`). Sin red: las claves las trae quien llama.

Solo RS256 (nada de `none` ni HS256), la clave se elige por `kid`, se exige el emisor de TU equipo, TU `aud`, fecha vigente y correo.
Cualquier duda devuelve None. En las pruebas las claves son de juguete; las reales (`https://<equipo>.cloudflareaccess.com/
cdn-cgi/access/certs`) se traen solo con tu «sí»: aquí no se descarga nada. El formato de Access no se verificó contra Cloudflare.
"""
import base64
import binascii
import json
import math
import re
import time

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

MAX_TOKEN = 8_192
HOLGURA_S = 30
BITS_MINIMOS = 2048
EQUIPO = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
PARTE = re.compile(r"^[A-Za-z0-9_-]+$")


def _b64(texto: str) -> bytes:
    if not isinstance(texto, str) or not PARTE.match(texto):
        raise ValueError("base64url no válido")
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


def _clave(claves: dict, kid: str):
    """La clave pública RSA con ese `kid` en un JWKS ({"keys": [...]}), o None."""
    for k in claves.get("keys", []) if isinstance(claves, dict) else []:
        if not isinstance(k, dict) or k.get("kid") != kid or k.get("kty") != "RSA" or k.get("alg", "RS256") != "RS256":
            continue
        n, e = int.from_bytes(_b64(k["n"]), "big"), int.from_bytes(_b64(k["e"]), "big")
        if n.bit_length() < BITS_MINIMOS:
            return None
        return rsa.RSAPublicNumbers(e, n).public_key()
    return None


def _fecha(valor) -> float | None:
    return float(valor) if isinstance(valor, (int, float)) and not isinstance(valor, bool) and math.isfinite(valor) else None


def correo_verificado(token: str, claves: dict, equipo: str, aud: str, reloj=time.time) -> str | None:
    """El correo (en minúsculas) si el token es válido para ese equipo y esa aplicación; None en cualquier otro caso."""
    try:
        if not isinstance(token, str) or len(token) > MAX_TOKEN or not EQUIPO.match(equipo or "") or not aud:
            return None
        cabeza, cuerpo, firma = token.split(".")
        h = json.loads(_b64(cabeza))
        if not isinstance(h, dict) or h.get("alg") != "RS256" or "crit" in h or not isinstance(h.get("kid"), str):
            return None
        publica = _clave(claves, h["kid"])
        if publica is None:
            return None
        publica.verify(_b64(firma), f"{cabeza}.{cuerpo}".encode("ascii"), padding.PKCS1v15(), hashes.SHA256())

        datos = json.loads(_b64(cuerpo))
        if not isinstance(datos, dict) or datos.get("iss") != f"https://{equipo}.cloudflareaccess.com":
            return None
        para = datos.get("aud")
        if aud not in (para if isinstance(para, list) else [para]):
            return None
        ahora, expira = reloj(), _fecha(datos.get("exp"))
        if expira is None or expira <= ahora - HOLGURA_S:
            return None
        for campo in ("nbf", "iat"):
            if campo in datos and (_fecha(datos[campo]) is None or datos[campo] > ahora + HOLGURA_S):
                return None
        correo = datos.get("email")
        return correo.strip().lower() if isinstance(correo, str) and "@" in correo else None
    except (ValueError, TypeError, KeyError, OverflowError, RecursionError, UnicodeError, binascii.Error, InvalidSignature):
        return None


def verificador(settings, claves, reloj=time.time):
    """La función que pide `cloudflare.EntradaRemota`: jwt -> correo | None. `claves` es el JWKS (o quien lo devuelve).
    Sin `cloudflare_2x.access_equipo` y `access_aud` no deja pasar a nadie."""
    def verificar(token):
        valor = settings.get("cloudflare_2x") if hasattr(settings, "get") else None
        c = valor if isinstance(valor, dict) else {}
        jwks = claves() if callable(claves) else claves
        return correo_verificado(token, jwks, str(c.get("access_equipo") or ""), str(c.get("access_aud") or ""), reloj)

    return verificar

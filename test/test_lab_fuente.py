"""S+ · /laboratorio fuente: reglas propias sobre código Dart/Kotlin/Java/Python. Fixtures pequeños escritos aquí, en carpetas
temporales; nada se ejecuta."""
from pathlib import Path

from core.x2.lab import fuente
from core.x2.lab.comun import ALTA, BAJA, MEDIA


def escribir(base: Path, archivos: dict) -> Path:
    for ruta, texto in archivos.items():
        destino = base / ruta
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")
    return base


def reglas(r, regla=None):
    return [h for h in r.hallazgos if regla is None or h.regla == regla]


# ---- fixtures: una bóveda como Vault (PIN de 6, Argon2 m=19 MiB t=2 p=1, sin StrongBox) y su versión sana

VAULT = {
    "lib/crypto/vault_kdf.dart": """import 'package:cryptography/cryptography.dart';

// Deriva la llave de la bóveda a partir del PIN.
final kdf = Argon2id(
  memory: 19456, // 19 MiB
  iterations: 2,
  parallelism: 1,
  hashLength: 32,
);

Future<SecretKey> derivar(String pin, List<int> salt) =>
    kdf.deriveKeyFromPassword(password: pin, nonce: salt);
""",
    "lib/ui/pin_screen.dart": """import 'package:flutter/services.dart';

class PinScreen {
  static const pinLength = 6;
  final formatters = [FilteringTextInputFormatter.digitsOnly];
}
""",
    "android/app/src/main/kotlin/App.kt": """package app
class App { fun hola() = "hola" }
""",
}

SANO = {
    "lib/crypto/kdf.dart": """import 'dart:math';
import 'package:cryptography/cryptography.dart';

final kdf = Argon2id(memory: 65536, iterations: 3, parallelism: 4, hashLength: 32);
final azar = Random.secure();
List<int> sal() => List<int>.generate(16, (_) => azar.nextInt(256));
""",
    "lib/ui/pass.dart": """const minLength = 14;
// la contraseña mínima: 14 caracteres
bool valida(String password) => password.length >= minLength;
""",
    "app/src/Llaves.kt": """import java.security.SecureRandom
import javax.crypto.Cipher
import java.security.KeyStore
import android.security.keystore.KeyGenParameterSpec

fun llave() {
    val ks = KeyStore.getInstance("AndroidKeyStore")
    val spec = KeyGenParameterSpec.Builder("k", 3).setIsStrongBoxBacked(true).setUserAuthenticationRequired(true).build()
    val iv = ByteArray(12)
    SecureRandom().nextBytes(iv)
    val c = Cipher.getInstance("AES/GCM/NoPadding")
}
""",
    "server/api.py": """import hmac
import secrets
from http.server import BaseHTTPRequestHandler, HTTPServer

TOKEN = secrets.token_hex(32)

class H(BaseHTTPRequestHandler):
    def do_GET(self):
        enviado = self.headers.get("Authorization", "")
        if not hmac.compare_digest(enviado, "Bearer " + TOKEN):
            self.send_error(401)
            return
        self.send_response(200)

HTTPServer(("127.0.0.1", 8765), H).serve_forever()
""",
    "app/Respaldo.java": """class Respaldo {
    void restaurar(String json) {
        int version = leerVersion(json);
        long createdAt = leerFecha(json);
        if (version != 3 || createdAt < ultimo) throw new IllegalStateException();
    }
}
""",
    "README.py": "token = os_environ_get('TOKEN')\nprint(len(token) == 0)\n",
}


def test_examen_vault_sale_alta(tmp_path):
    r = fuente.analizar(escribir(tmp_path / "vault", VAULT))
    k = reglas(r, "kdf")
    assert len(k) == 1 and k[0].nivel == ALTA and r.riesgo() == "alto"
    h = k[0]
    assert h.archivo == "lib/crypto/vault_kdf.dart" and h.linea == 4
    todo = " ".join(h.datos + h.inferencias)
    assert "memoria_kib=19456" in todo and "iteraciones=2" in todo and "PIN numérico de 6 dígitos" in todo
    assert "10^6 = 1,000,000" in todo or "10^6" in todo
    assert "NO atada al hardware" in todo and "Keystore" in todo
    assert "pin_screen.dart:" in todo                      # dato con su archivo:línea
    assert any(x.startswith("Espacio de búsqueda") for x in h.inferencias)   # lo deducido va aparte de lo visto


def test_strongbox_en_otro_archivo_no_baja_y_en_el_mismo_si(tmp_path):
    kt = ('import android.security.keystore.KeyGenParameterSpec\n'
          'val s = KeyGenParameterSpec.Builder("k", 3).setIsStrongBoxBacked(true).setUserAuthenticationRequired(true).build()\n')
    otro = dict(VAULT, **{"android/app/src/main/kotlin/App.kt": kt})
    h = reglas(fuente.analizar(escribir(tmp_path / "v", otro)), "kdf")[0]
    assert h.nivel == ALTA and any("No bajo la gravedad" in x for x in h.inferencias)
    junto = dict(VAULT)
    junto["lib/crypto/vault_kdf.dart"] += "// \nfinal c = KeyGenParameterSpec.Builder('k', 3).setIsStrongBoxBacked(true).setUserAuthenticationRequired(true);\n"
    h2 = reglas(fuente.analizar(escribir(tmp_path / "w", junto)), "kdf")[0]
    assert h2.nivel == MEDIA and any("bajo la gravedad" in x for x in h2.inferencias)


def test_robustez_linea_enorme_y_kdf_por_constante(tmp_path):
    import time
    t0 = time.time()
    r = fuente.analizar(escribir(tmp_path / "e", {"a.py": "x = '" + "a" * 500_000 + "'\n", "b.dart": "final pin = 6; // PIN_LENGTH = 6 digitsOnly\nfinal k = Argon2id(memory: kMem, iterations: kIt);\n"}))
    assert time.time() - t0 < 5 and any("líneas de más de" in n for n in r.no_visto)
    assert reglas(r, "kdf")[0].nivel == ALTA and reglas(r, "kdf")[0].dudoso


def test_proyecto_sano_no_da_falsos_positivos(tmp_path):
    r = fuente.analizar(escribir(tmp_path / "sano", SANO))
    assert [(h.regla, h.archivo, h.linea, h.nivel) for h in r.hallazgos] == []
    assert r.riesgo().startswith("sin señales")
    assert r.archivos == {"dart": 2, "kotlin": 1, "python": 2, "java": 1}


def test_pbkdf2_flojo_con_pin_y_scrypt_fuerte_con_frase(tmp_path):
    r = fuente.analizar(escribir(tmp_path / "p", {
        "a.py": "import hashlib\nPIN_LENGTH = 4\nSOLO = '0123456789'\nk = hashlib.pbkdf2_hmac('sha256', pin, sal, 10000)\n",
    }))
    assert reglas(r, "kdf")[0].nivel == ALTA
    r2 = fuente.analizar(escribir(tmp_path / "q", {
        "b.py": "import hashlib\nMIN_PASSWORD_LENGTH = 16\ncontrasena = 1\nk = hashlib.scrypt(pw, salt=s, n=2**17, r=8, p=1)\n",
    }))
    assert not [h for h in reglas(r2, "kdf") if h.nivel in (ALTA, MEDIA)]


def test_kdf_sin_parametros_ni_secreto_es_dudoso_no_alta(tmp_path):
    r = fuente.analizar(escribir(tmp_path / "x", {"a.py": "from argon2 import PasswordHasher\nph = PasswordHasher()\nk = argon2_hash(x)\n"}))
    h = reglas(r, "kdf")
    assert h and all(x.nivel == BAJA and x.dudoso for x in h)


# ---- random

def test_random_inseguro_en_contexto_de_seguridad_y_sin_falsos_positivos(tmp_path):
    r = fuente.analizar(escribir(tmp_path / "r", {
        "a.dart": "import 'dart:math';\nfinal salt = List.generate(16, (_) => Random().nextInt(256));\nfinal color = Random().nextInt(5);\n"
                  "final ok = Random.secure();\nfinal tokenOk = Random.secure().nextInt(9);\n",
        "b.py": "import random, secrets\nnonce = random.getrandbits(96)\ndelay = random.uniform(1, 2)\nk = secrets.token_bytes(16)\n",
        "C.java": "class C { byte[] iv = new byte[16];\n void f(){ new SecureRandom().nextBytes(iv);\n long token = new Random(42).nextLong(); } }\n",
    }))
    vistos = {(h.archivo, h.linea): h for h in reglas(r, "random")}
    assert ("a.dart", 2) in vistos and vistos[("a.dart", 2)].nivel == ALTA
    assert ("b.py", 2) in vistos and vistos[("b.py", 2)].nivel == ALTA
    assert ("C.java", 3) in vistos and "semilla" in vistos[("C.java", 3)].datos[0]
    assert ("a.dart", 3) not in vistos and ("b.py", 3) not in vistos and ("a.dart", 4) not in vistos and ("a.dart", 5) not in vistos
    assert ("b.py", 4) not in vistos


# ---- secretos en el código y archivos de llaves

def test_secreto_escrito_nunca_se_copia_al_resultado(tmp_path):
    clave = "AIza" + "Sy" + "a1B2c3D4e5F6g7H8i9J0kLmNoPqRsTuV"[:33]
    r = fuente.analizar(escribir(tmp_path / "s", {
        "lib/cfg.dart": f"const apiKey = '{clave}';\nconst passwordLabel = 'Contraseña';\nconst tokenUrl = 'https://x.dev/t';\n"
                        "final password = 'q9Zr7TpLw2Xv';\nconst secretName = 'secret_key';\n",
        "test/t.dart": "const password = 'q9Zr7TpLw2Xv';\n",
    }))
    s = {(h.archivo, h.linea): h for h in reglas(r, "secreto")}
    assert set(s) == {("lib/cfg.dart", 1)} and s[("lib/cfg.dart", 1)].lugares == ["lib/cfg.dart:1", "lib/cfg.dart:4"]
    assert s[("lib/cfg.dart", 1)].nivel == ALTA
    assert [(h.archivo, h.nivel) for h in r.pruebas] == [("test/t.dart", "info")]       # de prueba: aparte
    for h in r.hallazgos + r.pruebas:
        assert clave not in repr(h) and "q9Zr7TpLw2Xv" not in repr(h) and not h.delegable


def test_llaves_en_git_alta_y_ignoradas_no_dan_nada(tmp_path):
    base = tmp_path / "repo"
    escribir(base, {"a.py": "x = 1\n", "claves/id_rsa": "NO SE LEE", ".env": "A=1\n", "app.key": "k", ".gitignore": ".env\n"})
    (base / ".git").mkdir()
    (base / ".git" / "index").write_bytes(b"DIRC\0\0\0\2claves/id_rsa\0\0")
    r = fuente.analizar(base)
    ll = {h.archivo: h for h in reglas(r, "archivo-llave")}
    assert ll["claves/id_rsa"].nivel == ALTA and "aparece en el índice" in ll["claves/id_rsa"].datos[0]
    assert ll["app.key"].nivel == MEDIA and ".env" not in ll
    assert "NO SE LEE" not in repr(r.hallazgos)


# ---- nonce / IV

def test_nonce_fijo_y_repetido(tmp_path):
    r = fuente.analizar(escribir(tmp_path / "n", {
        "a.dart": "final iv = IV.fromUtf8('0123456789abcdef');\nfinal gcm = AesGcm.with256bits();\n",
        "b.py": "from Crypto.Cipher import AES\niv = b'0000000000000000'\nc = AES.new(key, AES.MODE_CBC, iv)\n",
        "C.java": "class C { void f(){ byte[] iv = new byte[12];\n new SecureRandom().nextBytes(iv);\n GCMParameterSpec s = new GCMParameterSpec(128, iv); } }\n",
        "d.py": "import os\nnonce = os.urandom(12)\niv = key[:16]\n",
    }))
    n = {(h.archivo, h.linea): h for h in reglas(r, "nonce")}
    assert n[("a.dart", 1)].nivel == ALTA and n[("b.py", 2)].nivel == MEDIA and n[("d.py", 3)].nivel == ALTA
    assert not [k for k in n if k[0] == "C.java"] and ("d.py", 2) not in n


# ---- servidor local y comparación

def test_servidor_sin_token_y_comparacion_no_constante(tmp_path):
    r = fuente.analizar(escribir(tmp_path / "sv", {
        "srv.py": "from http.server import HTTPServer, BaseHTTPRequestHandler\nHTTPServer(('0.0.0.0', 80), BaseHTTPRequestHandler).serve_forever()\n",
        "srv2.dart": "import 'dart:io';\nfinal s = await HttpServer.bind(InternetAddress.loopbackIPv4, 8080);\n",
        "auth.py": "def ok(token, esperado):\n    if len(token) == 0:\n        return False\n    return token == esperado\n",
        "auth.java": "class A { boolean ok(String token){ return MessageDigest.isEqual(token.getBytes(), exp); }\n boolean x(String signature){ return signature.equals(esperada); } }\n",
    }))
    sv = {h.archivo: h for h in reglas(r, "servidor")}
    assert sv["srv.py"].nivel == ALTA and sv["srv2.dart"].nivel == MEDIA
    c = {(h.archivo, h.linea) for h in reglas(r, "comparacion")}
    assert c == {("auth.py", 4), ("auth.java", 2)}


# ---- restaurar

def test_restaurar_sin_fecha_ni_version(tmp_path):
    r = fuente.analizar(escribir(tmp_path / "re", {
        "a.py": "import json\ndef restore_backup(ruta):\n    datos = json.load(open(ruta))\n    guardar(datos)\n    return datos\n\n"
                "def llamar():\n    restore_backup('x')\n",
        "b.py": "def restore_backup(ruta):\n    d = json.load(open(ruta))\n    if d['version'] != 3: raise ValueError\n    guardar(d)\n",
    }))
    h = reglas(r, "restaurar")
    assert [(x.archivo, x.linea, x.nivel) for x in h] == [("a.py", 2, MEDIA), ("b.py", 1, BAJA)]


# ---- recorrido

def test_recorrido_respeta_gitignore_topes_y_enlaces(tmp_path):
    base = tmp_path / "rec"
    escribir(base, {".gitignore": "generado/\n*.g.dart\n", "generado/x.py": "password = 'q9Zr7TpLw2Xv'\n",
                    "lib/a.g.dart": "password = 'q9Zr7TpLw2Xv'\n", "node_modules/m.py": "password = 'q9Zr7TpLw2Xv'\n",
                    "lib/grande.py": "x = 1\n" * 300000, "lib/ok.py": "x = 1\n"})
    r = fuente.analizar(base)
    assert r.archivos == {"python": 1} and not r.hallazgos
    assert any("grande.py" in n and "1 MB" in n for n in r.no_visto)


def test_numero_seguro():
    assert fuente._numero("2**14") == 16384 and fuente._numero("19 * 1024") == 19456 and fuente._numero("1 << 14") == 16384
    assert fuente._numero("9**9**9") is None and fuente._numero("__import__('os')") is None

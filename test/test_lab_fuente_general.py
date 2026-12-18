"""Reglas de /laboratorio fuente en GENERAL: pistas unidas entre archivos, pruebas aparte, repeticiones juntas y siempre el estado del
hardware. Fixtures INVENTADOS (nombres, lenguajes y valores distintos); no vienen de ningún proyecto real."""
import pytest

from core.x2.lab import fuente
from core.x2.lab.comun import ALTA, MEDIA
from test_lab_fuente import escribir


def kdf(r):
    return [h for h in r.hallazgos if h.regla == "kdf"]


# --- Dart: parámetros en constantes de otro archivo, largo y teclado del PIN en la interfaz
def dart_con_pin(largo, en_constantes=True):
    ajustes = "const kMemoriaKib = 19 * 1024;\nconst kPasadas = 2;\n" if en_constantes else ""
    llamada = "Argon2id(memory: kMemoriaKib, iterations: kPasadas, parallelism: 1, hashLength: 32)" if en_constantes else \
              "Argon2id(memory: 19456, iterations: 2, parallelism: 1, hashLength: 32)"
    return {
        "lib/ajustes/seguridad.dart": ajustes + "const kSal = 16;\n",
        "lib/servicios/caja_fuerte.dart": f"import 'package:cryptography/cryptography.dart';\nfinal derivador = {llamada};\n",
        "lib/pantallas/desbloqueo.dart": f"Widget campo() => TextField(\n  controller: pinCtrl,\n  maxLength: {largo},\n  keyboardType: TextInputType.number,\n);\n",
    }


@pytest.mark.parametrize("largo", [4, 6, 8])
def test_dart_constantes_en_otro_archivo_se_unen_en_un_solo_hallazgo(tmp_path, largo):
    r = fuente.analizar(escribir(tmp_path / f"d{largo}", dart_con_pin(largo)))
    h = kdf(r)
    assert len(h) == 1                                                      # un solo hallazgo, no uno por pista
    todo = " ".join(h[0].datos + h[0].inferencias)
    assert f"PIN numérico de {largo} dígitos" in todo and "kMemoriaKib = 19456 (lib/ajustes/seguridad.dart:1)" in todo
    assert "kPasadas = 2" in todo and "desbloqueo.dart" in todo
    assert "Atacante supuesto: 1 000 núcleos de CPU equivalentes" in todo and "offline en" in todo
    esperado = {4: MEDIA, 6: ALTA, 8: ALTA}[largo] if largo != 4 else ALTA
    assert h[0].nivel == esperado == ALTA


def test_mismo_proyecto_con_parametros_literales_da_lo_mismo(tmp_path):
    a = kdf(fuente.analizar(escribir(tmp_path / "a", dart_con_pin(6, True))))[0]
    b = kdf(fuente.analizar(escribir(tmp_path / "b", dart_con_pin(6, False))))[0]
    assert a.nivel == b.nivel == ALTA and a.titulo == b.titulo


# --- Kotlin con chip (StrongBox + autenticación) y sin chip
KOTLIN = {
    "app/src/main/kotlin/ajustes/Parametros.kt": "object Parametros {\n    const val MEM_KIB = 32768\n    const val PASES = 3\n    const val LARGO_PIN = 4\n}\n",
    "app/src/main/kotlin/crypto/Derivador.kt": "import org.bouncycastle.crypto.params.Argon2Parameters\nfun p() = Argon2Parameters.Builder(Argon2Parameters.ARGON2_id)\n"
        "    .withIterations(Parametros.PASES)\n    .withMemoryAsKB(Parametros.MEM_KIB)\n    .withParallelism(1)\n",
    "app/src/main/kotlin/ui/Codigo.kt": "val pinInput = EditText(ctx).apply {\n    inputType = InputType.TYPE_CLASS_NUMBER\n    filters = arrayOf(InputFilter.LengthFilter(Parametros.LARGO_PIN))\n}\n",
}
CHIP = ("import android.security.keystore.KeyGenParameterSpec\nval spec = KeyGenParameterSpec.Builder(\"k\", 3)"
        ".setIsStrongBoxBacked(true).setUserAuthenticationRequired(true).build()\n")


def test_kotlin_sin_chip_y_con_chip_siempre_dice_el_estado(tmp_path):
    sin = fuente.analizar(escribir(tmp_path / "sin", KOTLIN))
    assert sin.hardware.startswith("NO atada al hardware")
    h = kdf(sin)[0]
    assert h.nivel == ALTA and any("NO atada al hardware" in d for d in h.datos)
    con = fuente.analizar(escribir(tmp_path / "con", dict(KOTLIN, **{"app/src/main/kotlin/crypto/Almacen.kt": CHIP})))
    assert "StrongBox/Secure Enclave con atadura" in con.hardware
    h2 = kdf(con)[0]
    assert h2.nivel == ALTA and any("NO verificada como atada" in d for d in h2.datos)    # en otro archivo que el KDF: no bajo
    mismo = dict(KOTLIN)
    mismo["app/src/main/kotlin/crypto/Derivador.kt"] += CHIP
    assert kdf(fuente.analizar(escribir(tmp_path / "junto", mismo)))[0].nivel == MEDIA   # junto al KDF sí baja un nivel


def test_solo_keystore_sin_strongbox_se_dice(tmp_path):
    ficheros = dict(KOTLIN, **{"app/src/main/kotlin/crypto/Almacen.kt": "val ks = KeyStore.getInstance(\"AndroidKeyStore\")\n"})
    r = fuente.analizar(escribir(tmp_path / "ks", ficheros))
    assert r.hardware.startswith("Keystore por software/TEE") and "SIN StrongBox" in r.hardware


# --- Python scrypt con PIN de 8 y Java PBKDF2 con contraseña larga
def test_python_scrypt_pin_de_8_y_java_pbkdf2_con_contrasena(tmp_path):
    py = fuente.analizar(escribir(tmp_path / "py", {
        "boveda/clave.py": "import hashlib\nPIN_DIGITOS = 8\ndef derivar(pin, sal):\n    return hashlib.scrypt(pin.encode(), salt=sal, n=2**14, r=8, p=1)\n",
        "boveda/entrada.py": "def pide_pin(s):\n    pin = s.strip()\n    assert pin.isdigit()\n    return pin\n"}))
    h = kdf(py)[0]
    assert h.nivel == ALTA and "PIN numérico de 8 dígitos" in " ".join(h.datos) and py.hardware.startswith("NO atada")
    java = fuente.analizar(escribir(tmp_path / "ja", {
        "src/Frase.java": "class Frase { static final int MIN_PASSWORD_LENGTH = 14;\n}\n",
        "src/Llave.java": "import javax.crypto.spec.PBEKeySpec;\nclass Llave { Object k(char[] pw, byte[] sal){ return new PBEKeySpec(pw, sal, 600000, 256); } }\n"}))
    assert kdf(java) == [] and java.riesgo().startswith("sin señales")


def test_contrasena_corta_con_pbkdf2_flojo_es_media_o_mas(tmp_path):
    r = fuente.analizar(escribir(tmp_path / "pw", {
        "a/cfg.py": "MIN_PASSWORD_LENGTH = 8\n",
        "a/k.py": "import hashlib\ndef k(p, s):\n    return hashlib.pbkdf2_hmac('sha256', p, s, 1000)\n"}))
    assert kdf(r)[0].nivel in (ALTA, MEDIA) and "contraseña de largo mínimo 8" in " ".join(kdf(r)[0].datos)


# --- archivos de prueba: aparte
def test_archivos_de_prueba_van_aparte_y_no_cuentan(tmp_path):
    ficheros = {
        "lib/app.dart": "final x = 1;\n",
        "integration_test/flujo.dart": "final salt = Random().nextInt(9);\nconst password = 'q9Zr7TpLw2Xv';\n",
        "lib/util_test.dart": "final token = Random().nextInt(9);\n",
        "src/main/java/FooTest.java": "class FooTest { void f(){ long token = new Random(1).nextLong(); } }\n",
        "tests/test_cosas.py": "import random\nnonce = random.getrandbits(8)\n",
        "src/latest.py": "import random\ntoken = random.getrandbits(8)\n",              # «latest» NO es una prueba
    }
    r = fuente.analizar(escribir(tmp_path / "t", ficheros))
    assert {h.archivo for h in r.pruebas} == {"integration_test/flujo.dart", "lib/util_test.dart", "src/main/java/FooTest.java", "tests/test_cosas.py"}
    assert all(h.nivel == "info" for h in r.pruebas)
    assert [h.archivo for h in r.hallazgos] == ["src/latest.py"]


def test_los_tests_no_aportan_evidencia_del_proyecto(tmp_path):
    r = fuente.analizar(escribir(tmp_path / "ev", {
        "lib/k.dart": "final d = Argon2id(memory: 65536, iterations: 3, parallelism: 4);\n",
        "test/pin_test.dart": "const pinLength = 4;\nfinal f = [FilteringTextInputFormatter.digitsOnly]; // pin\nfinal ks = 'AndroidKeyStore';\n"}))
    assert kdf(r) == [] and r.hardware.startswith("NO atada")               # ni el PIN ni el Keystore de un test cuentan


# --- repetidos
def test_hallazgos_repetidos_de_la_misma_causa_se_juntan(tmp_path):
    ficheros = {"lib/a.dart": "".join(f"final token{i} = Random().nextInt(256);\n" for i in range(5)),
                "lib/b.dart": "final token9 = Random().nextInt(256);\n",
                "lib/c.dart": "final sesionToken = Random().nextInt(256);\n"}
    r = fuente.analizar(escribir(tmp_path / "rep", ficheros))
    rnd = [h for h in r.hallazgos if h.regla == "random"]
    assert r.senales == 7 and len(rnd) == 3 and {len(h.lugares) for h in rnd} == {5, 1}
    assert max(rnd, key=lambda h: len(h.lugares)).datos[-1].startswith("La misma causa se repite en 5 sitios")
    ficheros2 = {f"lib/m{i}.dart": "final sessionToken = Random().nextInt(256);\n" for i in range(4)}
    r2 = fuente.analizar(escribir(tmp_path / "rep2", ficheros2))
    assert len(r2.hallazgos) == 1 and len(r2.hallazgos[0].lugares) == 4          # misma línea copiada en varios archivos


def test_secretos_de_archivos_distintos_no_se_juntan(tmp_path):
    r = fuente.analizar(escribir(tmp_path / "sc", {"a.py": "password = 'q9Zr7TpLw2Xv'\n", "b.py": "password = 'q9Zr7TpLw2Xv'\n"}))
    assert len([h for h in r.hallazgos if h.regla == "secreto"]) == 2


def test_kdf_repetido_en_varios_archivos_con_mismos_datos_es_uno(tmp_path):
    ficheros = dart_con_pin(6)
    ficheros["lib/servicios/respaldo.dart"] = "final otro = Argon2id(memory: kMemoriaKib, iterations: kPasadas, parallelism: 1);\n"
    r = fuente.analizar(escribir(tmp_path / "dos", ficheros))
    assert len(kdf(r)) == 1 and len(kdf(r)[0].lugares) == 2


# --- proyectos limpios, otros lenguajes y nombres
LIMPIOS = {
    "flutter": {"lib/main.dart": "void main() => runApp(App());\n",
                "lib/seguridad/azar.dart": "final r = Random.secure();\nList<int> sal() => List.generate(16, (_) => r.nextInt(256));\n",
                "lib/seguridad/kdf.dart": "final k = Argon2id(memory: 65536, iterations: 3, parallelism: 4);\n",
                "lib/ui/frase.dart": "const minLength = 16;\nfinal passwordField = TextField(obscureText: true);\n",
                "lib/seguridad/hw.dart": "final s = FlutterSecureStorage(); // flutter_secure_storage\n",
                "integration_test/app_test.dart": "void main() { testWidgets('x', (t) async {}); }\n"},
    "kotlin": {"app/Hola.kt": "fun saluda() = println(\"hola\")\n",
               "app/Cripto.kt": "val sr = SecureRandom()\nval iv = ByteArray(12)\nfun f(){ sr.nextBytes(iv) }\n"},
    "java": {"src/Util.java": "class Util { static int suma(int a, int b){ return a+b; } }\n",
             "src/Firma.java": "class Firma { boolean ok(byte[] a, byte[] b){ return MessageDigest.isEqual(a, b); } }\n"},
    "python": {"servicio/app.py": "import hmac, secrets\nTOKEN = secrets.token_hex(32)\ndef ok(t):\n    return hmac.compare_digest(t, TOKEN)\n",
               "servicio/util.py": "def doble(x):\n    return x * 2\n",
               "servicio/web.py": "from http.server import HTTPServer\nAUTH = 'Authorization'\nHTTPServer(('127.0.0.1', 9), None).serve_forever()\n"},
    "vacio": {"README.md": "hola\n"},
}


@pytest.mark.parametrize("nombre", sorted(LIMPIOS))
def test_proyectos_limpios_no_dan_falsos_positivos(tmp_path, nombre):
    r = fuente.analizar(escribir(tmp_path / nombre, LIMPIOS[nombre]))
    assert r.hallazgos == [] and r.pruebas == []
    assert r.hardware                                                         # aun sin hallazgos dice algo del hardware

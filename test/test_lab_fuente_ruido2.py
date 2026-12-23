"""Segunda ronda de ruido de /laboratorio fuente: «restaurar» solo con flujo real (leer copia + escribir/instalar) y juntando la misma
causa entre archivos; «nonce» no se marca si un generador seguro de la misma función lo llena. Fixtures INVENTADOS."""
from core.x2.lab import fuente
from test_lab_fuente import escribir


def de(r, regla):
    return [h for h in r.hallazgos if h.regla == regla]


# ---------------------------------------------------------------- restaurar
RESTAURA_DART = """import 'dart:io';
Future<void> restaurarCopia(String ruta) async {
  final bytes = await File(ruta).readAsBytes();
  await File(destinoLocal).writeAsBytes(bytes);
}
"""


def test_restaurar_con_lectura_de_copia_y_escritura_se_marca(tmp_path):
    r = fuente.analizar(escribir(tmp_path, {"lib/a/respaldo.dart": RESTAURA_DART}))
    h = de(r, "restaurar")
    assert len(h) == 1 and h[0].archivo.endswith("respaldo.dart") and h[0].linea == 2


def test_palabras_sueltas_no_son_flujo_de_restaurar(tmp_path):
    r = fuente.analizar(escribir(tmp_path, {
        "lib/seguridad/limitador.dart": "class Limitador {\n  int intentos = 0;\n  void restaurarIntentos() {\n    intentos = 0;\n  }\n}\n",
        "lib/pantallas/inicio.dart": "Widget restaurarPantalla() {\n  return Text('copia de seguridad');\n}\n",
        "android/app/src/main/kotlin/Plataforma.kt": "class Plataforma {\n  fun restoreWindowState() {\n    estado = ventana.snapshot()\n  }\n}\n",
        "lib/estado.dart": "Future<void> restoreBackupFlag() async {\n  final f = File('x').readAsStringSync();\n  print(f);\n}\n",
    }))
    assert de(r, "restaurar") == []             # sin lectura de copia + escritura, o sin copia, no hay flujo


def test_misma_causa_en_varios_archivos_es_un_solo_hallazgo(tmp_path):
    kotlin = ("class Respaldo {\n  fun restoreBackup(f: File) {\n    val datos = f.readBytes()\n"
              "    File(destino).writeBytes(datos)\n  }\n}\n")
    python = "import shutil\ndef restore_backup(ruta):\n    with open(ruta, 'rb') as f:\n        datos = f.read()\n    shutil.copyfile(ruta, destino)\n"
    r = fuente.analizar(escribir(tmp_path, {"lib/uno.dart": RESTAURA_DART, "app/Respaldo.kt": kotlin, "tools/restaurar.py": python}))
    h = de(r, "restaurar")
    assert len(h) == 1 and len(h[0].lugares) == 3


def test_restaurar_con_version_y_fecha_no_se_marca(tmp_path):
    ok = RESTAURA_DART.replace("final bytes = await File(ruta).readAsBytes();",
                               "final bytes = await File(ruta).readAsBytes();\n  if (version != versionActual) throw StateError('otra versión');\n"
                               "  if (fecha < fechaLocal) throw StateError('copia vieja');")
    r = fuente.analizar(escribir(tmp_path, {"lib/b.dart": ok}))
    assert de(r, "restaurar") == []


# ---------------------------------------------------------------- nonce
def test_nonce_lleno_por_generador_seguro_en_la_misma_funcion_no_se_marca(tmp_path):
    r = fuente.analizar(escribir(tmp_path, {
        "lib/cifrar.dart": ("Uint8List cifrar(Uint8List texto) {\n  final rng = Random.secure();\n  final nonce = Uint8List(12);\n"
                            "  for (var i = 0; i < 12; i++) { nonce[i] = rng.nextInt(256); }\n  final c = aes.cifrar(texto, nonce: nonce);\n"
                            "  return Uint8List.fromList([...nonce, ...c]);\n}\n"),
        "app/Sellar.kt": ("fun sellar(t: ByteArray): ByteArray {\n    val azar = SecureRandom()\n\n    val nonce = ByteArray(12)\n"
                          "    azar.nextBytes(nonce)\n    return nonce + cifrarGcm(t, nonce)\n}\n"),
        "src/sello.py": "import os\n\ndef sellar(t):\n    sal = os.urandom(16)\n    nonce = bytearray(12)\n    nonce[:] = os.urandom(12)\n    return bytes(nonce) + gcm(t, nonce)\n",
    }))
    assert de(r, "nonce") == []


def test_nonce_fijo_sigue_marcandose_aunque_otra_funcion_use_azar(tmp_path):
    r = fuente.analizar(escribir(tmp_path, {
        "lib/mal.dart": ("Uint8List sal() {\n  return Random.secure().nextBytes(16);\n}\n\n"
                         "Uint8List cifrar(Uint8List t) {\n  final nonce = utf8.encode('doce-bytes-12');\n"
                         "  final iv = IV.fromUtf8('0123456789abcdef');\n  return aesGcm.cifrar(t, nonce);\n}\n"),
    }))
    h = de(r, "nonce")
    assert h and "lib/mal.dart:7" in h[0].lugares and not any(x.linea < 5 for x in h)


def test_nonce_literal_junto_a_generador_seguro_de_otra_parte_de_la_funcion_se_marca(tmp_path):
    r = fuente.analizar(escribir(tmp_path, {
        "app/Fijo.java": ("class Fijo {\n  byte[] sellar(byte[] t) {\n    byte[] sal = new byte[16];\n    new SecureRandom().nextBytes(sal);\n"
                          + "\n" * 8 + "    byte[] iv = \"abcdefghijkl\".getBytes();\n    return gcm(t, iv);\n  }\n}\n"),
    }))
    assert de(r, "nonce")                       # literal escrito: un generador lejano no lo salva


# ---------------------------------------------------------------- hallazgos de la revisión Opus
def test_generador_seguro_que_llena_otra_variable_no_oculta_un_iv_en_cero(tmp_path):
    r = fuente.analizar(escribir(tmp_path, {
        "lib/cero.dart": ("Uint8List sellar(Uint8List t) {\n  final llave = Key.fromSecureRandom(32);\n  final iv = IV.fromLength(16);\n"
                          "  return aesGcm(llave, iv).cifrar(t);\n}\n"),
        "src/cero.py": "import secrets\n\ndef sellar(t):\n    llave = secrets.token_bytes(32)\n    nonce = bytearray(12)\n    return gcm(llave, nonce, t)\n",
        "app/Cero.java": ("class Cero {\n  byte[] sellar(byte[] t) {\n    byte[] sal = new byte[16];\n    sr.nextBytes(sal);\n"
                          "    byte[] iv = new byte[12];\n    return gcm(t, iv);\n  }\n}\n"),
    }))
    assert {h.archivo for h in de(r, "nonce")} == {"lib/cero.dart", "src/cero.py", "app/Cero.java"}


def test_funciones_dart_y_java_con_parentesis_delimitan_su_alcance(tmp_path):
    r = fuente.analizar(escribir(tmp_path, {
        "lib/vecinas.dart": ("Future<void> otra(File f) async {\n  final rng = Random.secure();\n  rng.nextInt(9);\n}\n\n"
                             "Future<void> cifrar(Uint8List t) async {\n  final iv = Uint8List(12);\n  return aesGcm.cifrar(t, iv);\n}\n"),
        "app/Vecinas.java": ("class V {\n  public void a(byte[] x) {\n    new SecureRandom().nextBytes(x);\n  }\n\n"
                             "  public byte[] b(byte[] t) {\n    byte[] iv = new byte[12];\n    return gcm(t, iv);\n  }\n}\n"),
    }))
    assert len(de(r, "nonce")) == 2             # el generador de la función vecina no cuenta


def test_lineas_largas_de_restaurar_no_se_atascan(tmp_path):
    import time
    t0 = time.time()
    fuente.analizar(escribir(tmp_path, {"a.py": ("def " + "importar" * 250 + "(x):\n    pass\n") * 40}))
    assert time.time() - t0 < 5

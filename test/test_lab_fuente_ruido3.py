"""Tercera ronda de ruido de /laboratorio fuente: «restaurar» detecta descargar copia → abrir/instalar sin comparar fecha/contador/versión
(y no se calla por mencionar «version» o DateTime); «nonce» no marca la lectura de una envoltura ni lo llenado por una auxiliar segura,
pero sí a quien pasa un generador no seguro. Fixtures INVENTADOS."""
from core.x2.lab import fuente
from test_lab_fuente import escribir


def de(r, regla):
    return [h for h in r.hallazgos if h.regla == regla]


# ---------------------------------------------------------------- restaurar: descargar → abrir/instalar
NUBE_DART = """Future<void> restaurarDesdeNube(String id) async {
  final snap = await nube.descargarSnapshot(id);
  await boveda.abrirDesdeSnapshot(snap);
}
"""
NUBE_KT = """class Nube {
    fun restoreSnapshot(id: String) {
        val snap = servicio.downloadSnapshot(id)
        installSnapshot(snap)
    }
}
"""


def test_descargar_snapshot_e_instalarlo_sin_comparar_se_marca(tmp_path):
    r = fuente.analizar(escribir(tmp_path, {"lib/nube.dart": NUBE_DART, "app/Nube.kt": NUBE_KT}))
    h = de(r, "restaurar")
    assert len(h) == 1 and len(h[0].lugares) == 2 and "ni versión ni fecha" in h[0].titulo


def test_mencionar_version_o_fecha_sin_compararlas_no_calla_el_hallazgo(tmp_path):
    texto = NUBE_DART.replace("  await boveda", "  final version = snap.version;\n  final creada = DateTime.now();\n  log('v $version $creada');\n  await boveda")
    r = fuente.analizar(escribir(tmp_path, {"lib/nube.dart": texto}))
    assert len(de(r, "restaurar")) == 1


def test_descargar_e_instalar_comparando_fecha_y_version_no_se_marca(tmp_path):
    dart = NUBE_DART.replace("  await boveda", "  if (snap.fecha < local.fecha) throw StateError('copia vieja');\n"
                                                 "  if (snap.version != versionActual) throw StateError('otra versión');\n  await boveda")
    kt = NUBE_KT.replace("        installSnapshot", "        if (snap.generation <= local.generation) error(\"copia vieja\")\n"
                                                      "        if (snap.version != VERSION) error(\"otra versión\")\n        installSnapshot")
    py = ("def restore_snapshot(id):\n    snap = nube.download_snapshot(id)\n    if snap.is_older_than(local):\n        raise ValueError('vieja')\n"
          "    install_snapshot(snap)\n")
    r = fuente.analizar(escribir(tmp_path, {"lib/nube.dart": dart, "app/Nube.kt": kt, "tools/nube.py": py}))
    assert de(r, "restaurar") == []


def test_limitadores_y_pantallas_siguen_sin_marcarse_con_el_patron_nuevo(tmp_path):
    r = fuente.analizar(escribir(tmp_path, {
        "lib/limitador.dart": "class L {\n  void restaurarIntentos() {\n    intentos = 0;\n  }\n}\n",
        "lib/pantalla.dart": "Widget restaurarDesdeNube() {\n  return Text('Descarga tu snapshot');\n}\n",
        "app/Seguridad.kt": "class S {\n    fun restoreSnapshotState() {\n        estado = ventana.snapshot()\n    }\n}\n",
        "lib/boton.dart": "void restaurarSnapshot() {\n  Navigator.push(context, rutaRestaurar);\n}\n",
    }))
    assert de(r, "restaurar") == []


# ---------------------------------------------------------------- nonce: leer una envoltura no es fijarlo
def test_leer_el_nonce_de_una_envoltura_guardada_no_se_marca(tmp_path):
    r = fuente.analizar(escribir(tmp_path, {
        "lib/sobre.dart": ("class Sobre {\n  final Uint8List nonce;\n  Sobre(this.nonce);\n"
                           "  factory Sobre.fromJson(Map<String, dynamic> j) {\n    final nonce = Uint8List(12);\n"
                           "    nonce.setRange(0, 12, base64Decode(j['nonce'] as String));\n    return Sobre(nonce);\n  }\n}\n"),
        "app/Sobre.kt": ("fun abrirSobre(obj: JSONObject): ByteArray {\n    val nonce = Base64.decode(obj.getString(\"nonce\"), 0)\n"
                         "    val iv = Base64.decode(obj.optString(\"iv\"), 0)\n    return descifrarGcm(nonce, iv)\n}\n"),
        "src/sobre.py": ("def decode_envelope(data):\n    nonce = bytearray(12)\n    nonce[:] = data[:12]\n"
                         "    n2 = d.get(\"nonce\")\n    return gcm_open(nonce, data[12:])\n"),
    }))
    assert de(r, "nonce") == []


def test_un_nonce_escrito_sigue_marcandose_aunque_la_funcion_lea_una_envoltura(tmp_path):
    r = fuente.analizar(escribir(tmp_path, {
        "app/Sobre.kt": ("fun leerSobre(obj: JSONObject): ByteArray {\n    val clave = obj.getString(\"nonce\")\n"
                         "    val nonce = \"abcdefghijkl\".toByteArray()\n    return gcmOpen(nonce)\n}\n"),
        "lib/fijo.dart": "Uint8List cifrar(Uint8List t) {\n  final nonce = Uint8List(12);\n  return aesGcm.cifrar(t, nonce);\n}\n",
    }))
    assert {h.archivo for h in de(r, "nonce")} == {"app/Sobre.kt", "lib/fijo.dart"}


# ---------------------------------------------------------------- nonce: auxiliares con generador seguro
AZAR_DART = """Uint8List randomBytes(int n, Random rng) {
  final b = Uint8List(n);
  for (var i = 0; i < n; i++) { b[i] = rng.nextInt(256); }
  return b;
}

void rellenar(Uint8List destino, Random rng) {
  for (var i = 0; i < destino.length; i++) { destino[i] = rng.nextInt(256); }
}
"""


def test_nonce_llenado_por_auxiliar_con_generador_seguro_no_se_marca(tmp_path):
    r = fuente.analizar(escribir(tmp_path, {
        "lib/azar.dart": AZAR_DART,
        "lib/sellar.dart": ("Uint8List sellar(Uint8List t) {\n  final rng = Random.secure();\n  final nonce = Uint8List(12);\n"
                            "  rellenar(nonce, rng);\n  return aes.gcm(t, nonce);\n}\n"),
        "lib/sellar2.dart": ("Uint8List sellar2(Uint8List t) {\n  final nonce = Uint8List(12);\n  rellenar(nonce, Random.secure());\n"
                             "  final x = randomBytes(12, Random.secure());\n  return aes.gcm(t, nonce);\n}\n"),
        "app/Azar.kt": "object Azar {\n    fun llenar(b: ByteArray) {\n        SecureRandom().nextBytes(b)\n    }\n}\n",
        "app/Sellar.kt": ("fun sellar(t: ByteArray): ByteArray {\n    val nonce = ByteArray(12)\n    Azar.llenar(nonce)\n    return gcm(t, nonce)\n}\n"),
    }))
    assert de(r, "nonce") == [] and de(r, "generador") == []


def test_auxiliar_con_generador_no_seguro_se_marca_fuera_de_pruebas(tmp_path):
    r = fuente.analizar(escribir(tmp_path, {
        "lib/azar.dart": AZAR_DART,
        "lib/mal.dart": ("Uint8List sellarMal(Uint8List t) {\n  final rng = Random(42);\n  final nonce = Uint8List(12);\n"
                         "  rellenar(nonce, rng);\n  return aes.gcm(t, nonce);\n}\n"),
        "lib/mal2.dart": "Uint8List sal() {\n  return randomBytes(16, Random());\n}\n",
    }))
    assert {h.archivo for h in de(r, "generador")} == {"lib/mal.dart", "lib/mal2.dart"}
    assert {h.archivo for h in de(r, "nonce")} == {"lib/mal.dart"}      # la auxiliar no «limpia» el nonce si le pasan un generador flojo


def test_generador_no_seguro_en_pruebas_o_de_origen_desconocido_no_se_marca(tmp_path):
    r = fuente.analizar(escribir(tmp_path, {
        "lib/azar.dart": AZAR_DART,
        "test/azar_test.dart": "void main() {\n  final x = randomBytes(12, Random(1));\n  rellenar(Uint8List(12), Random(1));\n}\n",
        "lib/param.dart": "Uint8List nuevo(Random rng) {\n  return randomBytes(16, rng);\n}\n",
        "lib/otra.dart": "void otro() {\n  final rng = Random(3);\n  rng.nextInt(9);\n}\n",
    }))
    assert de(r, "generador") == []             # en pruebas no cuenta; un parámetro no se sabe de dónde viene


def test_auxiliar_que_exige_generador_seguro_no_se_marca(tmp_path):
    r = fuente.analizar(escribir(tmp_path, {
        "app/Azar.kt": "object Azar {\n    fun bytes(n: Int, rng: SecureRandom): ByteArray {\n        val b = ByteArray(n)\n        rng.nextBytes(b)\n        return b\n    }\n}\n",
        "app/Uso.kt": "fun usar() {\n    val nonce = Azar.bytes(12, Random(7))\n}\n",
    }))
    assert de(r, "generador") == []             # no compila con uno flojo: nada que avisar


# ---------------------------------------------------------------- hallazgos de la revisión Opus (commit 10)
def test_iv_en_cero_que_se_escribe_a_la_salida_sigue_marcandose(tmp_path):
    r = fuente.analizar(escribir(tmp_path, {
        "lib/a.dart": "Uint8List sellar(Uint8List t) {\n  final iv = Uint8List(12);\n  final out = Uint8List(40);\n  out.setRange(0, 12, iv);\n  return aesGcm(t, iv, out);\n}\n",
        "app/B.java": "class B {\n  byte[] s(byte[] t) {\n    byte[] iv = new byte[12];\n    byte[] out = new byte[40];\n    System.arraycopy(iv, 0, out, 0, 12);\n    return gcm(t, iv, out);\n  }\n}\n",
        "lib/c.dart": "Map sellar(Uint8List t) {\n  final iv = Uint8List(12);\n  final m = {};\n  m['iv'] = base64Encode(iv);\n  return aesGcm(m, iv);\n}\n",
    }))
    lugares = {l.split(":")[0] for h in de(r, "nonce") for l in h.lugares}          # la misma línea en dos archivos se junta
    assert lugares == {"lib/a.dart", "app/B.java", "lib/c.dart"}


def test_auxiliar_segura_que_no_llena_el_iv_no_lo_oculta(tmp_path):
    r = fuente.analizar(escribir(tmp_path, {
        "lib/enc.dart": "Uint8List encrypt(Uint8List key, Uint8List iv, Uint8List d) {\n  final sal = Random.secure();\n  return aes(key, iv, d, sal);\n}\n",
        "lib/uso.dart": "Uint8List usar(Uint8List key, Uint8List d) {\n  final iv = Uint8List(12);\n  return encrypt(key, iv, d);\n}\n",
    }))
    assert [h.archivo for h in de(r, "nonce")] == ["lib/uso.dart"]


def test_funcion_open_que_cifra_no_es_lectora(tmp_path):
    r = fuente.analizar(escribir(tmp_path, {
        "lib/v.dart": "Future<Box> openVault(Uint8List k) async {\n  final iv = Uint8List(16);\n  return encryptBytes(data, iv: IV(iv));\n}\n",
    }))
    assert de(r, "nonce")


def test_valor_por_defecto_seguro_no_hace_que_la_auxiliar_exija_uno_seguro(tmp_path):
    r = fuente.analizar(escribir(tmp_path, {
        "app/Azar.kt": "object Azar {\n    fun randomBytes(n: Int, rng: java.util.Random = SecureRandom()): ByteArray {\n        val b = ByteArray(n)\n        rng.nextBytes(b)\n        return b\n    }\n}\n",
        "app/Uso.kt": "fun usar() {\n    val a = Azar.randomBytes(12, java.util.Random(42))\n    val b = Azar.randomBytes(12, Random)\n}\n",
    }))
    assert de(r, "generador")


def test_comprobar_nulos_bucles_y_logs_no_cuentan_como_comparar(tmp_path):
    dart = ("Future<void> restaurarDesdeNube(String id) async {\n  final snap = await nube.descargarSnapshot(id);\n"
            "  if (snap.version != null && snap.createdAt != null) { log('stale snapshot'); }\n"
            "  for (var i = 0; i < formats.length; i++) { print(snap.timestamps[i]); }\n  await boveda.abrirDesdeSnapshot(snap);\n}\n")
    r = fuente.analizar(escribir(tmp_path, {"lib/nube.dart": dart}))
    assert len(de(r, "restaurar")) == 1

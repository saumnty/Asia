"""S+ · lector de APK: zip + AndroidManifest binario (permisos, componentes exportados) + lista de .dex. Sin ejecutar ni extraer."""
import struct
import zipfile

import pytest

from core.x2.lab import apk
from lab_fixtures import construir_apk, construir_axml


def textos(a, nivel=None):
    return [h.texto for h in a.hallazgos if nivel in (None, h.nivel)]


def test_manifiesto_permisos_y_componentes(tmp_path):
    ruta = construir_apk(tmp_path / "a.apk", permisos=["android.permission.READ_SMS", "android.permission.INTERNET",
                                                       "android.permission.CAMERA"],
                         actividades=[(".Main", False)], servicios=[(".Expuesto", True), (".Privado", False)])
    a = apk.analizar_archivo(ruta)
    assert not a.errores
    assert a.datos["paquete"] == "com.ejemplo.juguete"
    assert a.datos["permisos"] == ["android.permission.READ_SMS", "android.permission.INTERNET", "android.permission.CAMERA"]
    assert [p for p, _ in a.datos["permisos_delicados"]] == ["android.permission.READ_SMS", "android.permission.CAMERA"]
    assert a.datos["expuestos"] == [("service", ".Expuesto")]
    assert any("service exportado sin permiso: .Expuesto" in t for t in textos(a, "media"))
    assert not any(".Privado" in t for t in textos(a))
    assert [d["nombre"] for d in a.datos["dex"]] == ["classes.dex"] and a.datos["dex"][0]["cabecera_valida"]


def test_depurable_y_trafico_sin_cifrar(tmp_path):
    el = [("manifest", {"package": "x.y"}), ("application", {"android:debuggable": ("bool", True),
                                                             "android:usesCleartextTraffic": ("bool", True),
                                                             "android:allowBackup": ("bool", False)}),
          ("/application", {}), ("/manifest", {})]
    a = apk.analizar_archivo(construir_apk(tmp_path / "d.apk", manifiesto=construir_axml(el)))
    assert any("debuggable" in t for t in textos(a, "alta"))
    assert any("HTTP sin cifrar" in t for t in textos(a, "media"))
    assert not any("allowBackup" in t for t in textos(a))


def test_varios_dex_y_dex_falso(tmp_path):
    ruta = construir_apk(tmp_path / "m.apk", dex=(b"dex\n035\0" + b"\0" * 8, b"dex\n039\0" + b"\0" * 8, b"NO ES UN DEX" * 3))
    a = apk.analizar_archivo(ruta)
    assert [d["nombre"] for d in a.datos["dex"]] == ["classes.dex", "classes2.dex", "classes3.dex"]
    assert [d["cabecera_valida"] for d in a.datos["dex"]] == [True, True, False]
    assert any("classes3.dex no tiene una cabecera dex válida" in t for t in textos(a))


def test_ruta_peligrosa_en_el_zip_y_nada_se_extrae(tmp_path):
    ruta = construir_apk(tmp_path / "p.apk", extra={"../fuera.txt": b"x", "assets/payload.apk": b"PK"})
    antes = set(tmp_path.iterdir())
    a = apk.analizar_archivo(ruta)
    assert any("ruta peligrosa" in t for t in textos(a, "alta"))
    assert any("lleva ejecutables o paquetes dentro" in t for t in textos(a))
    assert set(tmp_path.iterdir()) == antes and not (tmp_path.parent / "fuera.txt").exists()


def test_firma_v1_y_sin_firma(tmp_path):
    con = apk.analizar_archivo(construir_apk(tmp_path / "f.apk", extra={"META-INF/CERT.RSA": b"x", "META-INF/CERT.SF": b"x"}))
    sin = apk.analizar_archivo(construir_apk(tmp_path / "s.apk"))
    assert con.datos["firma"] == {"v1": True, "v2_o_mas": False, "verificada": False}
    assert any("NO la verifiqué" in t for t in textos(con)) and any("sin firma visible" in t for t in textos(sin, "media"))


def test_bomba_de_compresion_no_se_lee(tmp_path):
    ruta = tmp_path / "b.apk"
    with zipfile.ZipFile(ruta, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("AndroidManifest.xml", b"\0" * (20 * 1024 * 1024))
    a = apk.analizar_archivo(ruta)
    assert any("absurdos" in t for t in textos(a, "alta")) and any("manifiesto" in n for n in a.no_visto)


def test_manifiesto_dañado_no_revienta(tmp_path):
    bueno = construir_axml([("manifest", {"package": "a.b"}), ("/manifest", {})])
    for corte in range(0, len(bueno), 7):
        a = apk.analizar_archivo(construir_apk(tmp_path / f"c{corte}.apk", manifiesto=bueno[:corte] or b"\0"))
        assert isinstance(a.errores, list)


def test_no_es_zip_y_sin_manifiesto(tmp_path):
    f = tmp_path / "x.apk"
    f.write_bytes(b"hola")
    assert apk.analizar_archivo(f).errores
    z = tmp_path / "y.apk"
    with zipfile.ZipFile(z, "w") as zz:
        zz.writestr("otra.txt", "a")
    assert any("no tiene AndroidManifest.xml" in t for t in textos(apk.analizar_archivo(z), "alta"))


def test_lo_que_no_se_ve_se_dice(tmp_path):
    a = apk.analizar_archivo(construir_apk(tmp_path / "n.apk"))
    assert any(".dex" in n and "decompila" in n for n in a.no_visto)


def test_manifiesto_mutado_nunca_lanza(tmp_path):
    import random
    azar = random.Random(8)
    base = construir_axml([("manifest", {"package": "a.b"}), ("application", {"android:debuggable": ("bool", True)}),
                           ("service", {"android:name": ".S", "android:exported": ("bool", True)}), ("/service", {}),
                           ("/application", {}), ("/manifest", {})])
    for _ in range(1500):
        b = bytearray(base)
        for _ in range(azar.randint(1, 8)):
            b[azar.randrange(len(b))] = azar.randrange(256)
        a = apk.Analisis("apk", "x")
        apk.analizar_manifiesto(bytes(b), a)

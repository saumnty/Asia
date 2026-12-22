"""S+ · firmware: firmas conocidas y entropía por bloques. No extrae ni descomprime nada."""
import gzip
import os
import random

from core.x2.lab import firmware


def textos(a, nivel=None):
    return [h.texto for h in a.hallazgos if nivel in (None, h.nivel)]


def imagen():
    azar = random.Random(3).randbytes
    return (b"\0" * 4096 + b"hsqs" + azar(30000) + gzip.compress(b"hola" * 200) + b"BusyBox v1.30 telnetd" + b"\xff" * 8000)


def test_firmas_y_desplazamientos():
    a = firmware.analizar_bytes(imagen())
    assert a.datos["firmas"]["squashfs (LE)"]["desplazamientos"][0] == 4096
    assert "gzip" in a.datos["firmas"] and "BusyBox" in a.datos["componentes"]
    assert any("squashfs (LE) en 0x1000" in t for t in textos(a))
    assert any("telnetd" in t for t in textos(a, "baja"))


def test_entropia_por_bloques_y_regiones():
    a = firmware.analizar_bytes(imagen())
    assert a.datos["entropia"]["maxima"] > 7.5 and a.datos["entropia"]["minima"] < 0.5
    inicio, fin, media = a.datos["regiones_altas"][0]
    assert inicio >= 4096 and media > 7.5
    assert any("alta entropía" in t for t in textos(a))
    assert a.datos["fraccion_vacia"] > 0


def test_cifrado_sin_firmas_se_marca_probable():
    a = firmware.analizar_bytes(random.Random(9).randbytes(200_000))
    assert any("probablemente está CIFRADO" in t for t in textos(a, "media"))


def test_secretos_solo_tipo_y_lugar():
    b = (b"\0" * 100 + b"-----BEGIN RSA PRIVATE KEY-----\nMIIsecretoqueNOdebesalir\n-----END RSA PRIVATE KEY-----\n"
         b"admin:$6$salt$abcdefghijklmn:0:0\nhttp://root:hunter2@10.0.0.1/\n")
    a = firmware.analizar_bytes(b)
    todo = "\n".join(textos(a))
    assert "CLAVE PRIVADA" in todo and "usuario:hash" in todo and "usuario y contraseña" in todo
    assert "secretoqueNOdebesalir" not in todo and "hunter2" not in todo and "abcdefghijklmn" not in todo
    assert len(textos(a, "alta")) == 3


def test_firmas_debiles_repetidas_no_inundan():
    a = firmware.analizar_bytes(b"\x78\x9c" * 500 + b"relleno" * 100)
    assert not any("zlib" in t for t in textos(a))


def test_vacio_y_no_extrae(tmp_path):
    assert firmware.analizar_bytes(b"").errores
    f = tmp_path / "fw.bin"
    f.write_bytes(imagen())
    antes = sorted(tmp_path.iterdir())
    a = firmware.analizar_archivo(f)
    assert sorted(tmp_path.iterdir()) == antes
    assert any("no se extrajo ni se descomprimió nada" in n for n in a.no_visto)


def test_lo_que_no_hay_se_dice():
    a = firmware.analizar_bytes(b"texto sin formato " * 50)
    assert any("no reconozco ninguna firma" in t for t in textos(a))


def test_aleatorio_nunca_lanza():
    azar = random.Random(5)
    for _ in range(100):
        firmware.analizar_bytes(azar.randbytes(azar.randint(1, 5000)))

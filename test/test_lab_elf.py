"""S+ · lector ELF mínimo: cabecera, segmentos, secciones, librerías pedidas."""
import random
import struct

from core.x2.lab import elf


def construir_elf(libs=("libc.so.6",), codigo=b"\x90" * 64, rwx=False, simbolos=True):
    dynstr = b"\0" + b"".join(l.encode() + b"\0" for l in libs)
    offs, pos = [], 1
    for l in libs:
        offs.append(pos)
        pos += len(l) + 1
    dyn = b"".join(struct.pack("<qQ", 1, o) for o in offs) + struct.pack("<qQ", 0, 0)
    nombres = [b"", b".text", b".dynamic", b".dynstr", b".symtab", b".shstrtab"]
    shstr, nom_off, p = b"", [], 0
    for n in nombres:
        nom_off.append(p)
        shstr += n + b"\0"
        p += len(n) + 1
    base = 64
    cuerpo = [codigo, dyn, dynstr, b"\0" * 24, shstr]
    offs_c, o = [], base
    for c in cuerpo:
        offs_c.append(o)
        o += len(c)
    shoff = o
    secs = [(0, 0, 0, 0, 0, 0)]
    secs.append((nom_off[1], 1, 6 + (1 if rwx else 0) * 1, offs_c[0], len(codigo), 0))      # flags: A(2)+X(4)
    secs.append((nom_off[2], 6, 3, offs_c[1], len(dyn), 3))
    secs.append((nom_off[3], 3, 2, offs_c[2], len(dynstr), 0))
    secs.append((nom_off[4] if simbolos else nom_off[4], 2 if simbolos else 1, 0, offs_c[3], 24, 0))
    secs.append((nom_off[5], 3, 0, offs_c[4], len(shstr), 0))
    cab = b"\x7fELF" + bytes([2, 1, 1, 0]) + b"\0" * 8
    cab += struct.pack("<HHIQQQIHHHHHH", 2, 62, 1, base, 0, shoff, 0, 64, 0, 0, 64, len(secs), 5)
    tabla = b"".join(struct.pack("<IIQQQQIIQQ", n, t, f, 0, off, tam, link, 0, 1, 0) for n, t, f, off, tam, link in secs)
    return cab + b"".join(cuerpo) + tabla


def test_cabecera_secciones_y_librerias():
    a = elf.analizar_bytes(construir_elf(libs=("libc.so.6", "libssl.so.3")))
    assert not a.errores and a.datos["clase"] == "64 bits" and a.datos["maquina"] == "x86-64" and a.datos["tipo_elf"] == "ejecutable"
    assert a.datos["librerias"] == ["libc.so.6", "libssl.so.3"]
    assert [s["nombre"] for s in a.datos["secciones"]][1:3] == [".text", ".dynamic"]
    assert a.datos["stripped"] is False


def test_stripped_y_codigo_cifrado():
    ruido = random.Random(2).randbytes(8000)
    a = elf.analizar_bytes(construir_elf(codigo=ruido, simbolos=False))
    assert a.datos["stripped"] is True
    assert any("puede estar empaquetada" in h.texto for h in a.hallazgos)


def test_no_es_elf_y_truncados():
    assert elf.analizar_bytes(b"MZ" + b"\0" * 100).errores
    b = construir_elf()
    for corte in range(0, len(b), 13):
        elf.analizar_bytes(b[:corte])                    # nunca lanza


def test_aleatorio_nunca_lanza():
    azar, base = random.Random(4), construir_elf()
    for _ in range(2000):
        b = bytearray(base)
        for _ in range(azar.randint(1, 10)):
            b[azar.randrange(len(b))] = azar.randrange(256)
        elf.analizar_bytes(bytes(b))

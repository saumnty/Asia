"""S+ · lector PE propio: cabeceras, secciones, entropía, imports, exports, firma, overlay y empaquetado. Solo bytes de juguete."""
import os
import random
import struct
import sys
from pathlib import Path

import pytest

from core.x2.lab import comun, pe
from lab_fixtures import CODIGO, DATOS_INI, EJECUTAR, ESCRIBIR, LEER, construir_pe


def textos(a, nivel=None):
    return [h.texto for h in a.hallazgos if nivel in (None, h.nivel)]


def test_cabeceras_secciones_e_imports():
    b = construir_pe(imports={"kernel32.dll": ["ExitProcess", "GetProcAddress"], "user32.dll": ["MessageBoxA"]})
    a = pe.analizar_bytes(b)
    assert not a.errores
    assert a.datos["formato"] == "PE32+" and a.datos["maquina"] == "x64" and a.datos["subsistema"] == "consola"
    assert [s["nombre"] for s in a.datos["secciones"]] == [".text", ".idata"]
    assert a.datos["imports"] == {"kernel32.dll": ["ExitProcess", "GetProcAddress"], "user32.dll": ["MessageBoxA"]}
    assert len(a.datos["imphash"]) == 32
    assert a.datos["compilado"] == "2023-11-14"


def test_pe32_y_ordinales():
    a = pe.analizar_bytes(construir_pe(pe32=True, imports={"x.dll": ["a", "b"]}, ordinal=True))
    assert a.datos["formato"] == "PE32" and a.datos["maquina"] == "x86"
    assert a.datos["imports"] == {"x.dll": ["ord1", "ord2"]}


def test_firma_presente_no_es_valida():
    sin = pe.analizar_bytes(construir_pe())
    con = pe.analizar_bytes(construir_pe(firma=128))
    assert sin.datos["firma"]["presente"] is False and "sin firma Authenticode" in textos(sin, "baja")
    assert con.datos["firma"] == {"presente": True, "tam": 128, "verificada": False}
    assert any("NO la verifiqué" in t for t in textos(con))
    assert any("validez de la firma" in n for n in con.no_visto)


def test_entropia_y_empaquetado_probable():
    ruido = random.Random(1).randbytes(4096)
    b = construir_pe([("UPX0", b"", CODIGO | LEER | ESCRIBIR | EJECUTAR, 0x20000), ("UPX1", ruido, CODIGO | LEER | EJECUTAR)],
                     imports={"kernel32.dll": ["LoadLibraryA", "GetProcAddress"]}, entrada=0x21000)
    a = pe.analizar_bytes(b)
    assert a.datos["empaquetado"] == "probable"
    assert any("UPX" in p for p in a.datos["empaquetado_pistas"])
    assert max(s["entropia"] for s in a.datos["secciones"]) > 7.5
    assert any("escribible y ejecutable" in t for t in textos(a, "media"))


def test_programa_normal_no_se_ve_empaquetado():
    a = pe.analizar_bytes(construir_pe(imports={"kernel32.dll": ["CreateFileA", "ReadFile", "WriteFile", "CloseHandle", "ExitProcess",
                                                                 "GetLastError", "HeapAlloc"]}))
    assert a.datos["empaquetado"] == "no se ve"


def test_pyinstaller_se_reconoce_y_no_se_extrae():
    b = construir_pe(overlay=pe.COOKIE_PYINSTALLER + os.urandom(2000))
    a = pe.analizar_bytes(b)
    assert a.datos["pyinstaller"] is True
    assert any("no lo extraje" in t for t in textos(a))
    assert a.datos["overlay"]["tam"] > 2000


def test_api_sospechosas_son_pistas():
    a = pe.analizar_bytes(construir_pe(imports={"kernel32.dll": ["VirtualAllocEx", "WriteProcessMemory", "CreateRemoteThread"],
                                               "wininet.dll": ["InternetOpenA"]}))
    assert "inyección de código" in a.datos["api_sospechosas"]
    assert any("pista, no prueba" in t for t in textos(a, "media"))


def test_cadenas_e_indicadores():
    datos = b"\0\0http://ejemplo.org/x.php\0\0ruido\0 10.1.2.3 \0\0clave HKLM\\Software\\Prueba\\Run\0\0\0" + "C:\\Users\\yo\\a.txt".encode("utf-16le")
    b = construir_pe([(".data", datos, DATOS_INI | LEER)])
    ind = pe.analizar_bytes(b).datos["indicadores"]
    assert "http://ejemplo.org/x.php" in ind["url"] and "10.1.2.3" in ind["ip"]
    assert any(r.startswith("HKLM") for r in ind["registro"]) and any(r.startswith("C:\\Users") for r in ind["ruta"])


def test_dotnet_se_nota_pero_no_se_decompila():
    a = pe.analizar_bytes(construir_pe(clr=True))
    assert a.datos["dotnet"] is True and any("IL de .NET" in n for n in a.no_visto)


@pytest.mark.parametrize("corte", [0, 1, 2, 0x3c, 0x40, 0x84, 0x100, 0x180, 0x200])
def test_archivos_truncados_no_revientan(corte):
    b = construir_pe(imports={"kernel32.dll": ["ExitProcess"]})
    a = pe.analizar_bytes(b[:corte])
    assert a.errores or a.no_visto                     # dice que no pudo, nunca lanza


def test_cabecera_mentirosa_se_anota():
    b = bytearray(construir_pe())
    struct.pack_into("<I", b, 0x3c, 0xFFFFFF)          # e_lfanew fuera
    assert "e_lfanew" in pe.analizar_bytes(bytes(b)).errores[0]
    c = bytearray(construir_pe())
    struct.pack_into("<H", c, 0x80 + 6, 60000)         # 60000 secciones
    a = pe.analizar_bytes(bytes(c))
    assert any("secciones" in t for t in textos(a, "media")) or a.no_visto


def test_imports_apuntan_fuera_no_revienta():
    b = bytearray(construir_pe(imports={"k.dll": ["f"]}))
    off = 0x80 + 24 + 112 + 8                          # directorio de importaciones
    struct.pack_into("<I", b, off, 0x7FFFFFF0)
    a = pe.analizar_bytes(bytes(b))
    assert a.datos["imports"] == {} and any("importaciones" in n for n in a.no_visto)


def test_no_es_pe():
    assert pe.analizar_bytes(b"hola mundo" * 20).errores


def test_aleatorio_nunca_lanza():
    azar = random.Random(7)
    base = construir_pe(imports={"kernel32.dll": ["ExitProcess", "GetProcAddress"]}, overlay=b"zz", firma=32)
    for _ in range(2000):
        b = bytearray(base)
        for _ in range(azar.randint(1, 12)):
            b[azar.randrange(len(b))] = azar.randrange(256)
        pe.analizar_bytes(bytes(b))


def test_entropia_basica():
    assert comun.entropia(b"") == 0 and comun.entropia(b"a" * 100) == 0
    assert comun.entropia(bytes(range(256)) * 4) == pytest.approx(8.0)


def test_python_real_de_este_equipo():
    """Un PE de verdad y propio: el python.exe del .venv del proyecto (se lee, no se ejecuta)."""
    exe = Path(sys.executable)
    if exe.suffix.lower() != ".exe" or not exe.is_file():
        pytest.skip("no es un .exe de Windows")
    a = pe.analizar_archivo(exe)
    assert not a.errores and a.datos["formato"] in ("PE32", "PE32+") and a.datos["secciones"] and a.datos["imports"]
    assert any(d.startswith(("kernel32", "api-ms-win")) for d in a.datos["imports"])

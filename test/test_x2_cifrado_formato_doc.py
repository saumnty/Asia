"""El script de docs/CIFRADO_FORMATO.md abre de verdad un archivo hecho por Asia (sin importar Asia)."""
import re
import subprocess
import sys
from pathlib import Path

from core import paths
from core.x2 import cifrado

DOC = paths.PROJECT_ROOT / "docs" / "CIFRADO_FORMATO.md"
CLAVE = "contraseña de la prueba"


def script(tmp_path) -> Path:
    texto = DOC.read_text(encoding="utf-8")
    codigo = re.search(r"```python\n(.*?)```", texto, re.S).group(1)
    destino = tmp_path / "scripts" / "abrir_asiacif.py"
    destino.parent.mkdir()
    destino.write_text(codigo, encoding="utf-8")
    return destino


def test_el_script_del_documento_abre_un_archivo_de_produccion(tmp_path, monkeypatch):
    monkeypatch.setattr(cifrado, "PERFIL", cifrado.PRODUCCION)
    carpeta = tmp_path / "datos"
    carpeta.mkdir()
    (carpeta / "factura.pdf").write_bytes(b"contenido de prueba " * 20)
    hecho = cifrado.cifrar_ruta(carpeta / "factura.pdf", CLAVE)
    (carpeta / "factura.pdf").unlink()
    # getpass lee de la terminal: se le da la contraseña por un parche de getpass en un envoltorio.
    envoltorio = tmp_path / "scripts" / "correr.py"
    envoltorio.write_text("import getpass, runpy, sys\n"
                          f"getpass.getpass = lambda *a, **k: {CLAVE!r}\n"
                          "sys.argv = ['abrir_asiacif.py', sys.argv[1]]\n"
                          "runpy.run_path(sys.argv[0] if False else " + repr(str(script(tmp_path))) + ", run_name='__main__')\n",
                          encoding="utf-8")
    salida = subprocess.run([sys.executable, "-I", str(envoltorio), str(hecho.destino)], capture_output=True, text=True, timeout=60)
    assert salida.returncode == 0, salida.stderr
    assert (carpeta / "factura.pdf").read_bytes() == b"contenido de prueba " * 20 and "Listo" in salida.stdout
    # y una segunda vez no pisa lo que ya existe
    segunda = subprocess.run([sys.executable, "-I", str(envoltorio), str(hecho.destino)], capture_output=True, text=True, timeout=60)
    assert segunda.returncode != 0 and "ya existe" in segunda.stderr


def test_el_documento_dice_los_parametros_de_produccion():
    texto = DOC.read_text(encoding="utf-8")
    assert "65536" in texto and "ASIACIF1" in texto and "200 MB" in texto
    p = cifrado.PRODUCCION
    assert (p.parametros.memoria_kib, p.parametros.pasadas, p.parametros.carriles) == (65536, 3, 4)

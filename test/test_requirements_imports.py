"""Todo import de terceros del repo está en algún requirements*.txt, o aquí con su motivo."""
import ast
import re
import subprocess
import sys
import warnings

from core import paths

# Nombre del import -> nombre del paquete en pip, cuando no coinciden.
PAQUETE = {"PIL": "pillow", "bs4": "beautifulsoup4", "faster_whisper": "faster-whisper", "google": "google-genai",
           "piper": "piper-tts", "fitz": "pymupdf", "yaml": "PyYAML", "docx": "python-docx"}

# Fuera de requirements a propósito. Añadir aquí es una decisión: escribe por qué.
SIN_FIJAR = {
    "bpy": "solo existe dentro de Blender (core/x2/avatar/boxer_blender.py lo importa protegido); no se instala con pip",
    "bmesh": "solo existe dentro de Blender (mismo archivo)",
    "mathutils": "solo existe dentro de Blender (mismo archivo)",
    "addon_utils": "solo existe dentro de Blender (scripts/avatar/iniciar_blender_mcp.py)",
    "av": "llega con faster-whisper; solo en test/manual",
    "defusedxml": "opcional (core/formatos.py lo usa si está y rechaza DOCTYPE sin él)",
    "fitz": "opcional (core/pdf_lector.py); sin él se usa pypdf",
    "httpx": "llega con ollama, que sí está fijado",
    "hypothesis": "opcional; su prueba se salta si no está",
    "numpy": "llega con faster-whisper y chromadb",
    "onnxruntime": "llega con faster-whisper y chromadb",
    "pandas": "solo en los casos de ejemplo de test/manual",
    "psutil": "opcional (decisión F5 pendiente)",
    "scipy": "llega con openwakeword; solo en scripts de voz",
    "webview": "opcional: ventana propia de la app (core/x2/avatar_app.py); se instala con scripts/x2/instalar_pywebview.ps1",
    "zeroconf": "opcional 2.x (core/x2/dispositivos_real.py); sin él solo ARP",
}


def _del_repo() -> list:
    salida = subprocess.check_output(["git", "ls-files", "*.py"], cwd=paths.PROJECT_ROOT, text=True)
    return [paths.PROJECT_ROOT / nombre for nombre in salida.splitlines()]


def _terceros() -> dict:
    """{módulo de primer nivel: un archivo que lo importa}, sin la biblioteca estándar ni lo del repo."""
    archivos = [a for a in _del_repo() if a.is_file()]
    propios = {a.stem for a in archivos}
    propios |= {a.relative_to(paths.PROJECT_ROOT).parts[0] for a in archivos}
    usados = {}

    for archivo in archivos:
        with warnings.catch_warnings():     # escapes raros en cadenas de otros archivos: no son de esta prueba
            warnings.simplefilter("ignore")
            arbol = ast.parse(archivo.read_text(encoding="utf-8-sig"))

        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.Import):
                nombres = [alias.name for alias in nodo.names]
            elif isinstance(nodo, ast.ImportFrom) and nodo.level == 0:
                nombres = [nodo.module]
            else:
                continue

            for nombre in nombres:
                modulo = nombre.split(".")[0]

                if modulo not in sys.stdlib_module_names and modulo not in propios:
                    usados.setdefault(modulo, archivo.relative_to(paths.PROJECT_ROOT).as_posix())

    return usados


def _normal(nombre: str) -> str:
    return re.sub(r"[-_.]+", "-", nombre).lower()


def _fijados() -> set:
    fijados = set()

    for archivo in paths.PROJECT_ROOT.glob("requirements*.txt"):
        for linea in archivo.read_text(encoding="utf-8").splitlines():
            encontrado = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*==", linea)

            if encontrado:
                fijados.add(_normal(encontrado.group(1)))

    return fijados


def test_cada_import_de_terceros_esta_en_requirements():
    fijados = _fijados()
    faltan = {modulo: donde for modulo, donde in _terceros().items()
              if modulo not in SIN_FIJAR and _normal(PAQUETE.get(modulo, modulo)) not in fijados}

    assert faltan == {}


def test_las_excepciones_siguen_haciendo_falta():
    usados, fijados = _terceros(), _fijados()

    for modulo in SIN_FIJAR:
        assert modulo in usados, f"{modulo} ya no se importa: quítalo de SIN_FIJAR"
        assert _normal(PAQUETE.get(modulo, modulo)) not in fijados, f"{modulo} ya está fijado"


def test_pillow_y_pypdf_estan_en_los_requisitos_de_asia():
    texto = (paths.PROJECT_ROOT / "requirements.txt").read_text(encoding="utf-8")

    assert "pillow==" in texto and "pypdf==" in texto

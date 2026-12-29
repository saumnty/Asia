"""CLI-Anything con plantilla de Asia: generar, informe, instalar y ejecutar por F2 con «sí»."""
import json
from types import SimpleNamespace

import pytest

from config.settings_manager import SettingsManager
from core import paths
from core.permissions import PermissionEngine
from core.x2 import cli_anything, cli_generar as gen

SI = lambda *a: ("sí", "texto")
NO = lambda *a: ("no", "texto")


@pytest.fixture
def mundo(tmp_path):
    s = SettingsManager()
    s.set("asia_2_0", True)
    s.set("asia_2_x", True)
    spec = {"app": "editor", "programa": str(tmp_path / "editor.exe"),
            "comandos": [{"nombre": "exportar", "ayuda": "saca un pdf", "args": ["--salida", "{destino}"]}]}
    archivo = tmp_path / "spec.json"
    archivo.write_text(json.dumps(spec), encoding="utf-8")
    return SimpleNamespace(settings=s), archivo, spec, tmp_path


def cli(mundo, resto, ask=SI):
    brain, *_, tmp = mundo
    return cli_anything.comando_cli(brain, resto, PermissionEngine(folders=[tmp]), ask)


def test_de_punta_a_punta_con_f2_real(mundo):
    brain, archivo, _, _ = mundo
    assert "Generado" in cli(mundo, f'generar "{archivo}"')
    informe = cli(mundo, "informe editor")
    assert "sin instalar" in informe and "nada (ni PATH" in informe
    assert "no está instalado" in cli(mundo, "ejecutar editor exportar destino=a.pdf")
    assert "Instalado" in cli(mundo, "registrar editor")
    salida = cli(mundo, "ejecutar editor exportar destino=a.pdf")        # F2 de verdad: venv desechable
    assert "[simulado] correría" in salida and "--salida a.pdf" in salida


def instalado(mundo):
    cli(mundo, f'generar "{mundo[1]}"')
    cli(mundo, "registrar editor")


class Runner:
    def __init__(self):
        self.codigos = []

    def run(self, codigo, nombre="script.py"):
        self.codigos.append(codigo)
        return SimpleNamespace(returncode=0, stdout="ok", stderr="", timed_out=False, seconds=0.1)


def test_cada_ejecucion_pregunta(mundo):
    instalado(mundo)
    mundo[0].runner_f2 = Runner()
    for ask in (None, NO):
        cli(mundo, "ejecutar editor exportar destino=a", ask)
    assert not mundo[0].runner_f2.codigos
    preguntas = []
    for _ in range(2):
        cli(mundo, "ejecutar editor exportar destino=a", lambda q, d: preguntas.append(q) or ("sí", "texto"))
    assert len(preguntas) == 2 and len(mundo[0].runner_f2.codigos) == 2


def test_cambiado_despues_de_instalar_no_corre(mundo):
    instalado(mundo)
    script = paths.CLI_GENERATED_DIR / "editor" / "cli.py"
    script.write_text(script.read_text(encoding="utf-8") + "print(1)\n", encoding="utf-8")
    mundo[0].runner_f2 = Runner()
    assert "plantilla" in cli(mundo, "ejecutar editor exportar destino=a") and not mundo[0].runner_f2.codigos


@pytest.mark.parametrize("cambio", [{"app": "../x"}, {"programa": "editor.exe"}, {"programa": "C:\\Windows\\System32\\cmd.exe"},
                                    {"programa": "C:\\x\\cli-hub.exe"}, {"programa": "C:\\x\\a.bat"}, {"comandos": []},
                                    {"comandos": [{"nombre": "a", "args": ["x & y"]}]}])
def test_especificacion_mala(mundo, cambio):
    mundo[1].write_text(json.dumps({**mundo[2], **cambio}), encoding="utf-8")
    assert "No generé" in cli(mundo, f'generar "{mundo[1]}"')
    assert not paths.CLI_GENERATED_DIR.exists()


def test_lo_tuyo_es_dato_no_codigo(mundo):
    spec = gen.validar({**mundo[2], "comandos": [{"nombre": "a", "ayuda": "''' + __import__('os') \\", "args": ["'\"){}"]}]})
    compile(gen.codigo_de(spec), "cli.py", "exec")
    assert "ayuda" in gen.codigo_de(spec)


@pytest.mark.parametrize("valor", ["-rf", "/c", "a&b", "..\\x", "a%PATH%"])
def test_la_plantilla_rechaza_valores_raros(mundo, valor):
    modulo = {"__name__": "otro"}
    exec(compile(gen.codigo_de(gen.validar(mundo[2])), "cli.py", "exec"), modulo)
    with pytest.raises(SystemExit):
        modulo["armar"](["exportar", f"destino={valor}"])

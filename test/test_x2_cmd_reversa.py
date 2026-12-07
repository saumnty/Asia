"""2.x: /reversa con un runner de sandbox simulado. Solo objetivos tuyos o con permiso escrito."""
from types import SimpleNamespace

from core.permissions import PermissionEngine
from core.x2 import cableado


def si(p, d):
    return "sí", "texto"


class Runner:
    sandbox, red = True, False

    def __init__(self):
        self.corridas = []

    def __call__(self, herramienta, ruta):
        self.corridas.append(herramienta.nombre)
        return {"hallazgos": ["cadena http://ejemplo"]}


def exe(tmp_path):
    ruta = tmp_path / "mio.exe"
    ruta.write_bytes(b"MZ" + b"\0" * 200)
    return ruta


def cerebro(tmp_path, objetivos, ask=si, runner=None):
    engine = PermissionEngine(folders=[tmp_path])
    brain = SimpleNamespace(settings={"asia_2_x": True, "reversa": {"objetivos": objetivos}},
                            sesion_permisos=lambda: SimpleNamespace(motor=lambda: engine),
                            correr_con_permisos=lambda nombre, fn: fn(ask))
    if runner:
        brain.runner_reversa = runner
    return brain


def test_lo_que_no_esta_anotado_no_se_analiza(tmp_path):
    runner = Runner()
    texto = cableado.comando(cerebro(tmp_path, [], runner=runner), f"/reversa {exe(tmp_path)}")
    assert "reversa.objetivos" in texto and not runner.corridas


def test_sin_sandbox_solo_dice_que_correria(tmp_path):
    ruta = exe(tmp_path)
    texto = cableado.comando(cerebro(tmp_path, [{"ruta": str(ruta), "permiso": "propio"}]), f'/reversa "{ruta}"')
    assert "no hay sandbox" in texto and "Habría corrido: strings" in texto


def test_con_sandbox_simulado_y_sin_si(tmp_path):
    ruta, runner = exe(tmp_path), Runner()
    objetivos = [{"ruta": str(ruta), "permiso": "propio"}]
    texto = cableado.comando(cerebro(tmp_path, objetivos, runner=runner), f"/reversa {ruta}")
    assert "con_hallazgos" in texto and "frida" not in runner.corridas

    otro = Runner()
    cableado.comando(cerebro(tmp_path, objetivos, ask=lambda p, d: None, runner=otro), f"/reversa {ruta}")
    assert not otro.corridas


def test_un_documento_de_permiso_que_no_existe_no_vale(tmp_path):
    ruta, runner = exe(tmp_path), Runner()
    objetivos = [{"ruta": str(ruta), "permiso": "documento", "documento": str(tmp_path / "no.pdf")}]
    assert "no existe" in cableado.comando(cerebro(tmp_path, objetivos, runner=runner), f"/reversa {ruta}")
    assert not runner.corridas

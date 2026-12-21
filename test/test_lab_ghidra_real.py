"""S+ · runner real de Ghidra: se prueba con carpetas temporales y un lanzador falso (nunca arranca Ghidra de verdad)."""
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.permissions import PermissionEngine
from core.x2.lab import adaptadores, ghidra_real as g
from test_lab_adaptadores import si


def instalacion(tmp_path):
    gh = tmp_path / "ghidra" / "ghidra_x"
    (gh / "support").mkdir(parents=True, exist_ok=True)
    (gh / "support" / "analyzeHeadless.bat").write_text("@echo off")
    jdk = tmp_path / "jdk" / "jdk-25"
    (jdk / "bin").mkdir(parents=True, exist_ok=True)
    (jdk / "bin" / "java.exe").write_text("x")
    return g.Instalacion(gh, jdk)


def settings_para(tmp_path):
    return {"laboratorio_estatico": {"ghidra_dir": str(tmp_path / "ghidra"), "jdk_dir": str(tmp_path / "jdk")}}


def test_localizar_encuentra_la_carpeta_con_nivel_extra(tmp_path):
    instalacion(tmp_path)
    inst = g.localizar(settings_para(tmp_path))
    assert inst.analizar.name == "analyzeHeadless.bat" and inst.java.name == "java.exe"


def test_localizar_sin_instalar_da_none(tmp_path):
    assert g.localizar({"laboratorio_estatico": {"ghidra_dir": str(tmp_path / "x"), "jdk_dir": str(tmp_path / "y")}}) is None
    assert g.crear_runner({}) is None          # el fixture apunta los defectos a una carpeta que no existe


def test_orden_sin_shell_y_con_rutas_temporales(tmp_path):
    inst = instalacion(tmp_path)
    orden = g.orden_headless(inst, tmp_path / "p", tmp_path / "e" / "m_ab.bin", tmp_path / "s")
    assert isinstance(orden, list) and "-deleteProject" in orden and "-import" in orden
    assert orden.count("-postScript") == 1 and orden[orden.index("-postScript") + 1] == "AsiaResumen.java"


@pytest.mark.parametrize("malo", ["a&calc", "a|b", "a^b", "a%PATH%", 'a"b', "a!b", "a<b"])
def test_orden_rechaza_caracteres_de_cmd(tmp_path, malo):
    inst = instalacion(tmp_path)
    with pytest.raises(ValueError):
        g.orden_headless(inst, tmp_path / malo, tmp_path / "e.bin", tmp_path / "s")


def test_hallazgos_solo_de_lineas_asia():
    texto = "INFO algo (X)\nINFO  AsiaResumen.java> N1|ASIA|funciones|198 (GhidraScript)\nN1|ASIA|import|K32!Sleep\nruido\nASIA|import|falso\nN1|ASIA|fin|ok\n"
    assert g.hallazgos_de(texto, "N1") == ["funciones: 198", "import: K32!Sleep"]       # sin el nonce, nada se acepta


def test_entorno_minimo_sin_el_del_usuario(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "secreto-de-prueba")
    env = g._entorno(instalacion(tmp_path), tmp_path)
    assert "GEMINI_API_KEY" not in env and "secreto" not in " ".join(env.values())
    assert env["JAVA_HOME"] == str(instalacion(tmp_path).jdk_dir) and env["MAXMEM"] == g.MAXMEM_JVM
    assert str(tmp_path) in env["USERPROFILE"]


class Lanzador:
    def __init__(self, registro="INFO> {n}|ASIA|funciones|3 (GhidraScript)\n{n}|ASIA|fin|ok\n", agotado=False, codigo=0):
        self.registro, self.agotado, self.codigo, self.vistas = registro, agotado, codigo, []

    def __call__(self, orden, env, cwd, salida, job, tiempo):
        self.vistas.append({"orden": orden, "env": env, "cwd": cwd, "tiempo": tiempo, "copia": Path(orden[orden.index("-import") + 1])})
        self.vistas[-1]["copia_existia"] = self.vistas[-1]["copia"].is_file()
        Path(salida).write_text(self.registro.replace("{n}", orden[orden.index("AsiaResumen.java") + 1]), encoding="utf-8")
        return self.codigo, self.agotado, 1500 * 1048576


def runner_falso(tmp_path, lanzar=None, job=lambda ram: 1):
    return g.GhidraRunner(instalacion(tmp_path), lanzar=lanzar or Lanzador(), job=job)


def archivo(tmp_path, nombre="ras trero & raro.exe"):
    ruta = tmp_path / nombre
    ruta.write_bytes(b"MZ" + b"\0" * 100)
    return ruta


def test_runner_copia_con_nombre_neutro_y_limpia(tmp_path, monkeypatch):
    monkeypatch.setattr(g, "_cerrar_job", lambda j: None)
    lanz = Lanzador()
    r = runner_falso(tmp_path, lanz)
    salida = r("ghidra", [], archivo(tmp_path))
    v = lanz.vistas[0]
    assert v["copia_existia"] and v["copia"].name.startswith("m_") and "ras" not in str(v["copia"])
    assert not v["copia"].parent.exists()                       # la carpeta temporal se borró
    assert salida["hallazgos"] == ["funciones: 3"] and r.ultimo["completo"] and r.ultimo["pico_ram_mb"] == 1500
    assert v["tiempo"] == g.TIEMPO_MAX_S


def test_runner_tiempo_agotado_y_parcial_se_dicen(tmp_path, monkeypatch):
    monkeypatch.setattr(g, "_cerrar_job", lambda j: None)
    r = runner_falso(tmp_path, Lanzador(registro="", agotado=True, codigo=None))
    salida = r("ghidra", [], archivo(tmp_path))
    assert any("pasó el tope" in h for h in salida["hallazgos"]) and r.ultimo["agotado"]
    r2 = runner_falso(tmp_path, Lanzador(registro="{n}|ASIA|funciones|3\n"))
    assert any("sin completar" in h for h in r2("ghidra", [], archivo(tmp_path))["hallazgos"])


def test_runner_sin_job_no_lanza(tmp_path):
    lanz = Lanzador()
    r = runner_falso(tmp_path, lanz, job=lambda ram: None)
    assert r.sandbox is False
    with pytest.raises(OSError):
        r("ghidra", [], archivo(tmp_path))
    assert lanz.vistas == []


def test_runner_rechaza_enlaces_y_otros_nombres(tmp_path):
    r = runner_falso(tmp_path)
    with pytest.raises(ValueError):
        r("frida", [], archivo(tmp_path))
    with pytest.raises(ValueError):
        r("ghidra", [], tmp_path)


def test_adaptador_con_runner_real_pasa_por_el_motor(tmp_path, monkeypatch):
    monkeypatch.setattr(g, "_cerrar_job", lambda j: None)
    r = runner_falso(tmp_path)
    ruta = archivo(tmp_path, "mio.exe")
    engine = PermissionEngine(folders=[tmp_path], mode="normal", attended=True)
    brain = SimpleNamespace(settings={"asia_2_x": True})
    dicho = adaptadores.ghidra(brain, ruta, engine, si, r)
    assert "funciones: 3" in dicho and "Aislamiento real" in dicho and "cortafuegos" in dicho and "pico de RAM" in dicho
    no_lanza = adaptadores.ghidra(brain, ruta, engine, lambda p, d: ("no", ""), r)
    assert "funciones" not in no_lanza


@pytest.mark.skipif(os.name != "nt", reason="Job Object de Windows")
def test_job_object_real_se_puede_crear_y_cerrar():
    job = g.crear_job(256)
    assert job
    g._cerrar_job(job)


@pytest.mark.skipif(os.name != "nt", reason="Job Object de Windows")
def test_job_mata_al_pasarse_del_tiempo(tmp_path):
    import sys
    job = g.crear_job(512)
    codigo, agotado, pico = g.lanzar_en_job([sys.executable, "-c", "import time; time.sleep(30)"], {"SystemRoot": os.environ["SystemRoot"]},
                                           str(tmp_path), str(tmp_path / "s.log"), job, 1)
    assert agotado and codigo is None


@pytest.mark.skipif(os.name != "nt", reason="Job Object de Windows")
def test_job_corta_el_exceso_de_ram(tmp_path):
    import sys
    job = g.crear_job(100)
    codigo, agotado, _ = g.lanzar_en_job([sys.executable, "-c", "b = bytearray(400*1024*1024); print(len(b))"],
                                         {"SystemRoot": os.environ["SystemRoot"]}, str(tmp_path), str(tmp_path / "s.log"), job, 20)
    assert not agotado and codigo != 0


def test_un_binario_no_falsifica_el_resultado(tmp_path, monkeypatch):
    monkeypatch.setattr(g, "_cerrar_job", lambda j: None)
    falso = "ASIA|import|FALSO\nASIA|fin|ok\nxx|ASIA|fin|ok\n"
    r = runner_falso(tmp_path, Lanzador(registro=falso))
    salida = r("ghidra", [], archivo(tmp_path))
    assert not any("FALSO" in h for h in salida["hallazgos"]) and any("sin completar" in h for h in salida["hallazgos"])


# ---------------------------------------------------------------- cortafuegos (scripts/x2/firewall_ghidra.ps1)

JAVA = r"C:\herramientas\jdk\bin\java.exe"
REGLA_ES = (f"Nombre de regla:                       {g.REGLA_FIREWALL}\nHabilitada:                           Sí\nDirección:                            Salida\n"
            f"Programa:                             {JAVA}\nAcción:                               Bloquear\n")


def test_cortafuegos_activa_con_la_regla_en_espanol_e_ingles():
    assert g.cortafuegos(JAVA, lambda o: (0, REGLA_ES)) == "activa"
    ingles = REGLA_ES.replace("Sí", "Yes").replace("Salida", "Out").replace("Bloquear", "Block").replace("Habilitada", "Enabled")
    assert g.cortafuegos(JAVA, lambda o: (0, ingles)) == "activa"


def test_cortafuegos_sin_regla_apagada_otro_programa_o_error():
    assert g.cortafuegos(JAVA, lambda o: (1, "No hay reglas que coincidan con los criterios especificados.")) == "no"
    assert g.cortafuegos(JAVA, lambda o: (0, REGLA_ES.replace("Sí", "No"))) == "no"
    assert g.cortafuegos(JAVA, lambda o: (0, REGLA_ES.replace("Bloquear", "Permitir"))) == "no"
    assert g.cortafuegos(JAVA, lambda o: (0, REGLA_ES.replace(JAVA, r"D:\otro\java.exe"))) == "no"
    assert g.cortafuegos(JAVA, lambda o: (5, "")) == "?"

    def falla(o):
        raise OSError("sin netsh")
    assert g.cortafuegos(JAVA, falla) == "?"


@pytest.mark.parametrize("estado, texto", [("activa", "BLOQUEADA"), ("no", "firewall_ghidra.ps1"), ("?", "no pude comprobar")])
def test_el_informe_de_ghidra_dice_el_estado_del_cortafuegos(tmp_path, estado, texto):
    r = runner_falso(tmp_path)
    r.firewall = lambda java: estado
    assert texto in r.aislamiento and "Job Object" in r.aislamiento


def test_el_script_del_firewall_es_reversible_y_solo_toca_ese_java():
    s = (Path(__file__).resolve().parents[1] / "scripts" / "x2" / "firewall_ghidra.ps1").read_text(encoding="utf-8")
    assert g.REGLA_FIREWALL in s and "-Quitar" in s and "Remove-NetFirewallRule" in s
    assert "-Direction Outbound" in s and "-Action Block" in s and "-Program $java" in s and "IsInRole" in s

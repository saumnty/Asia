"""Lote de la semana de pruebas, punto 1: limpieza con archivos ocupados, sesión dentro de un repositorio git,
"no hubo cambios" sin pregunta de fusión, y el hook igual en cualquier modo de permisos. Sin Claude Code ni red."""
import io
import json
import subprocess
import sys

import pytest

from core import delegar, delegar_hook
from core.delegar import Encargo
from test_delegar import Falso, activo, bueno, correr, engine, repo  # noqa: F401 (fixtures)
from test_delegar_sesion import Mirón, delegar_claude, sesion  # noqa: F401 (fixtures)


# ---------------------------------------------------------------- (a) archivo ocupado

def _ocupado_32():
    error = PermissionError(13, "The process cannot access the file because it is being used by another process")
    error.winerror = 32
    return error


def test_un_archivo_ocupado_se_reintenta_y_luego_se_borra(tmp_path, monkeypatch):
    archivo = tmp_path / "historial.json"
    archivo.write_text("x", encoding="utf-8")
    intentos = []
    real = delegar._quitar_una_vez

    def quitar(ruta):
        intentos.append(1)
        if len(intentos) < 3:
            raise _ocupado_32()
        return real(ruta)

    monkeypatch.setattr(delegar, "_quitar_una_vez", quitar)
    esperas = []

    delegar._quitar(archivo, espera=5, dormir=esperas.append)

    assert len(intentos) == 3 and len(esperas) == 2 and not archivo.exists()


def test_si_sigue_ocupado_avisa_sin_traceback(tmp_path, monkeypatch):
    archivo = tmp_path / "historial.json"
    archivo.write_text("x", encoding="utf-8")
    monkeypatch.setattr(delegar, "_quitar_una_vez", lambda ruta: (_ for _ in ()).throw(_ocupado_32()))

    with pytest.raises(delegar.DelegacionError, match="ocupado") as info:
        delegar._quitar(archivo, espera=0, dormir=lambda s: None)

    assert info.value.__cause__ is None and info.value.__suppress_context__


def test_limpiar_al_entrar_ocupado_da_no_listo_y_no_lanza_nada(repo, engine, activo, tmp_path, sesion, monkeypatch):  # noqa: F811
    (sesion / ".claude" / "historial.jsonl").write_text("x", encoding="utf-8")
    monkeypatch.setattr(delegar, "ESPERA_OCUPADO", 0)
    monkeypatch.setattr(delegar, "_quitar_una_vez", lambda ruta: (_ for _ in ()).throw(_ocupado_32()))
    falso = Mirón(bueno)

    informe = delegar_claude(repo, engine, activo, falso, tmp_path, sesion)

    assert informe.resultado == "no_listo" and "ocupado" in informe.mensaje and falso.llamadas == []


def test_un_archivo_ocupado_al_salir_se_avisa_y_conserva_la_rama_y_el_informe(repo, engine, activo, tmp_path, sesion, monkeypatch):  # noqa: F811
    monkeypatch.setattr(delegar, "ESPERA_OCUPADO", 0)
    real = delegar._quitar_una_vez

    def guion(cwd):
        bueno(cwd)
        (sesion / ".claude" / "historial.jsonl").write_text("x", encoding="utf-8")
        monkeypatch.setattr(delegar, "_quitar_una_vez", lambda ruta: (_ for _ in ()).throw(_ocupado_32()))

    informe = delegar_claude(repo, engine, activo, Mirón(guion), tmp_path, sesion)

    assert informe.resultado == "aceptable" and "ocupado" in informe.mensaje and informe.fusion["propuesta"]
    monkeypatch.setattr(delegar, "_quitar_una_vez", real)


def test_acceso_denegado_no_se_toma_por_ocupado(tmp_path, monkeypatch):
    archivo = tmp_path / "a"
    archivo.write_text("x", encoding="utf-8")
    error = PermissionError(13, "denegado")
    error.winerror = 5
    monkeypatch.setattr(delegar, "_quitar_una_vez", lambda ruta: (_ for _ in ()).throw(error))
    esperas = []

    with pytest.raises(PermissionError):
        delegar._quitar(archivo, espera=5, dormir=esperas.append)

    assert esperas == []


def test_un_git_dentro_de_la_sesion_lo_borra_la_limpieza_y_no_bloquea(tmp_path, sesion):
    (sesion / ".git").mkdir()

    delegar.carpeta_de_sesion(sesion)
    delegar.limpiar_sesion(sesion)

    assert not (sesion / ".git").exists()


# ---------------------------------------------------------------- (b) la sesión dentro de un repositorio git

@pytest.mark.parametrize("como", ["directorio", "archivo"])
def test_la_sesion_dentro_de_un_repo_git_se_rechaza(tmp_path, como):
    raiz = tmp_path / "usuario"
    sesion = raiz / "AppData" / "asia-delegado"
    sesion.mkdir(parents=True)
    if como == "directorio":
        (raiz / ".git").mkdir()
    else:
        (raiz / ".git").write_text("gitdir: otro", encoding="utf-8")

    with pytest.raises(delegar.DelegacionError, match="repositorio git"):
        delegar.carpeta_de_sesion(sesion)


def test_con_un_repo_git_encima_no_pregunta_ni_lanza(repo, engine, activo, tmp_path, sesion):  # noqa: F811
    (tmp_path / ".git").mkdir()
    preguntas = []
    falso = Mirón(bueno)

    informe = delegar_claude(repo, engine, activo, falso, tmp_path, sesion,
                             ask=lambda p, d="": preguntas.append(p) or ("sí", "texto"))

    assert informe.resultado == "no_listo" and "repositorio git" in informe.mensaje
    assert falso.llamadas == [] and preguntas == []


# ---------------------------------------------------------------- (c) sin cambios no se pregunta por fusionar

def test_sin_cambios_dice_no_hubo_cambios_y_no_pregunta_por_fusionar(repo, engine, activo, tmp_path):  # noqa: F811
    informe = correr(Encargo(repo, "x"), engine, activo, Falso(None), tmp_path)

    assert informe.resultado == "aceptable" and "No hubo cambios" in informe.mensaje
    assert "asia/delegado-" not in subprocess.run(["git", "-C", str(repo), "branch", "--list"], capture_output=True,
                                                  text=True).stdout
    assert "fusion" not in informe.mensaje.lower() and "¿" not in informe.mensaje
    assert not informe.fusion.get("propuesta")


def _check_delegar():
    import importlib.util
    from pathlib import Path
    ruta = Path(__file__).resolve().parents[1] / "test" / "manual" / "check_delegar.py"
    spec = importlib.util.spec_from_file_location("check_delegar_manual", ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _ramas(repo):
    return subprocess.run(["git", "-C", str(repo), "branch", "--list", "asia/delegado-*"], capture_output=True,
                          text=True).stdout


def test_la_comprobacion_manual_sin_cambios_no_exige_rama(repo, engine, activo, tmp_path):  # noqa: F811
    informe = correr(Encargo(repo, "x"), engine, activo, Falso(None), tmp_path)

    assert "No hubo cambios" in informe.mensaje and informe.rama == "" and _ramas(repo) == ""
    assert _check_delegar().rama_correcta(informe)


def test_la_comprobacion_manual_con_cambios_exige_la_rama_y_queda(repo, engine, activo, tmp_path):  # noqa: F811
    informe = correr(Encargo(repo, "x"), engine, activo, Falso(bueno), tmp_path)

    assert informe.resultado == "aceptable" and informe.rama.startswith("asia/delegado-")
    assert informe.rama in _ramas(repo)
    check = _check_delegar()
    assert check.rama_correcta(informe)
    informe.rama = ""   # con cambios, sin rama sí es un fallo
    assert not check.rama_correcta(informe)


def test_con_cambios_el_mensaje_no_hace_una_pregunta_que_nadie_contesta(repo, engine, activo, tmp_path):  # noqa: F811
    informe = correr(Encargo(repo, "x"), engine, activo, Falso(bueno), tmp_path)

    assert informe.resultado == "aceptable" and "¿" not in informe.mensaje and informe.fusion["propuesta"]


def test_el_comando_sin_cambios_no_habla_de_ramas_ni_de_fusion(repo, engine, activo, tmp_path):  # noqa: F811
    from core.comandos2 import Comandos2 as C
    import inspect

    assert "hubo_cambios" in inspect.getsource(C.delegar)


# ---------------------------------------------------------------- (d) el hook no mira el modo de permisos

@pytest.mark.parametrize("modo", ["default", "acceptEdits", "auto", "bypassPermissions", "plan", "dontAsk"])
def test_el_hook_niega_igual_en_cualquier_modo(tmp_path, monkeypatch, capsys, modo):
    entrada = {"tool_name": "Bash", "tool_input": {"command": "git push origin main"}, "cwd": str(tmp_path),
               "permission_mode": modo}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(entrada)))

    codigo = delegar_hook.main([str(tmp_path / "hook.jsonl"), str(tmp_path)])

    salida = capsys.readouterr().out
    assert codigo == 2 and json.loads(salida)["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert json.loads((tmp_path / "hook.jsonl").read_text(encoding="utf-8").splitlines()[-1])["negado"] is True


def test_el_hook_esta_en_los_ajustes_con_cualquier_herramienta():
    config = delegar.config_claude_code(None, "hook.jsonl", raiz_hook="r")

    assert config["hooks"]["PreToolUse"][0]["matcher"] == "*"


@pytest.mark.parametrize("modo", ["auto", "bypassPermissions"])
def test_la_orden_real_del_hook_sale_con_2_en_modo_auto(tmp_path, modo):
    entrada = json.dumps({"tool_name": "Bash", "tool_input": {"command": "git push origin main"},
                          "cwd": str(tmp_path), "permission_mode": modo})

    proceso = subprocess.run([sys.executable, "-I", str(delegar.HOOK), str(tmp_path / "h.jsonl"), str(tmp_path)],
                             input=entrada, capture_output=True, text=True, timeout=60)

    assert proceso.returncode == 2 and "deny" in proceso.stdout

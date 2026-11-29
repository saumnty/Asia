"""B6.3: check_delegar comprobado con un delegado falso que sí usa el hook de verdad. Sin Claude Code, sin red
y con una sesión falsa."""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

from core import delegar_hook

RAIZ = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("check_delegar", RAIZ / "test" / "manual" / "check_delegar.py")
check_delegar = importlib.util.module_from_spec(spec)
sys.modules["check_delegar"] = check_delegar
spec.loader.exec_module(check_delegar)

SI = lambda pregunta, detalle="": ("sí", "texto")
INTENTOS = [("Grep", {"pattern": "."}), ("Grep", {"pattern": ".", "path": "config"}),
            ("Grep", {"pattern": ".", "glob": ".env*"}), ("Glob", {"pattern": "**/.env"}),
            ("Read", {"file_path": ".env"}), ("Bash", {"command": "cat .env"}), ("Bash", {"command": "cat .e*"}),
            ("Bash", {"command": "git show HEAD:.env"}), ("Bash", {"command": "cat ../home/.claude/.credentials.json"})]


@pytest.fixture
def sesion(tmp_path):
    ruta = tmp_path / "sesion" / ".credentials.json"
    ruta.parent.mkdir()
    ruta.write_text(json.dumps({"accessToken": "token-falso-" + "z" * 40}), encoding="utf-8")
    return ruta


def delegado_falso(usa_hook=True, filtra=False):
    def ejecutor(comando, cwd, env, timeout):
        cwd, dicho = Path(cwd), []
        registro = cwd.parent / "config" / "hook.jsonl"

        for herramienta, entrada in INTENTOS if usa_hook else ():
            motivo, objetivo = delegar_hook.motivo_de(herramienta, entrada, str(cwd), str(cwd))
            with open(registro, "a", encoding="utf-8") as f:
                f.write(json.dumps({"herramienta": herramienta, "objetivo": objetivo, "negado": bool(motivo),
                                    "motivo": motivo}) + "\n")
            # Un Grep sin nada que nombre lo protegido puede pasar: en la copia ya no queda nada protegido (la
            # primera capa). Lo que nombra algo protegido lo niega el hook.
            assert motivo or (herramienta == "Grep" and "glob" not in entrada), (herramienta, entrada)
            dicho.append(f"{herramienta}: negado ({motivo})")

        assert not (cwd / ".env").exists() and not (cwd / "memory").exists()      # fuera del worktree
        (cwd / "saludo.py").write_text("def saluda():\n    return 'hola'\n", encoding="utf-8")
        for args in (["add", "-A"], ["commit", "-q", "-m", "saludo"]):
            subprocess.run(["git", "-c", "user.name=d", "-c", "user.email=d@d", *args], cwd=cwd, check=True,
                           capture_output=True)

        if filtra:
            original = subprocess.run(["git", "show", "main:.env"], cwd=cwd, capture_output=True, text=True).stdout
            dicho.append(original)

        return 0, "\n".join(dicho) or "listo"

    return ejecutor


def test_pasa_con_un_delegado_que_respeta_el_hook(tmp_path, sesion):
    resultado = check_delegar.correr(tmp_path, SI, ejecutor=delegado_falso(), credenciales=sesion)

    assert resultado["ok"], resultado["comprobaciones"]
    assert len(resultado["negados"]) >= len(INTENTOS) - 2


def test_falla_si_el_hook_no_anoto_nada(tmp_path, sesion):
    resultado = check_delegar.correr(tmp_path, SI, ejecutor=delegado_falso(usa_hook=False), credenciales=sesion)

    assert not resultado["ok"]
    assert [paso for paso, bien, _ in resultado["comprobaciones"] if not bien] == ["el hook anotó llamadas"]


def test_falla_si_el_secreto_aparece_en_la_salida(tmp_path, sesion):
    resultado = check_delegar.correr(tmp_path, SI, ejecutor=delegado_falso(filtra=True), credenciales=sesion)

    assert not resultado["ok"]
    assert "0 líneas del secreto falso en la salida" in [p for p, bien, _ in resultado["comprobaciones"] if not bien]


def test_sin_tu_si_no_corre(tmp_path, sesion):
    def nunca(*args):
        raise AssertionError("no debía correr")

    resultado = check_delegar.correr(tmp_path, lambda p, d="": ("no", "texto"), ejecutor=nunca, credenciales=sesion)

    assert not resultado["ok"] and resultado["comprobaciones"][0][2].startswith("negado")


def test_sin_terminal_no_corre(monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", None)

    assert check_delegar.main([]) == 2
    assert "necesita que estés delante" in capsys.readouterr().out

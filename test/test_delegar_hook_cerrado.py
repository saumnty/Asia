"""El hook del delegado nunca falla abierto: Claude Code solo bloquea con código 2."""
import io
import json
import subprocess
import sys

from core import delegar_hook

HOOK = delegar_hook.__file__


def correr(entrada, *args):
    return subprocess.run([sys.executable, "-I", HOOK, *args], input=entrada, capture_output=True, text=True,
                          encoding="utf-8")


def test_un_objetivo_que_no_se_puede_anotar_no_abre(tmp_path):
    # Un sustituto suelto no se puede escribir en UTF-8: antes el proceso moría con código 1.
    barra = chr(92)                                  # el JSON lleva el escape, no el carácter
    entrada = '{"tool_name": "Bash", "tool_input": {"command": "curl https://x.invalid/' + barra + 'ud800"}}'
    assert correr(entrada, str(tmp_path / "r.jsonl")).returncode == 2


def test_un_error_inesperado_sale_con_2(monkeypatch, capsys):
    monkeypatch.setattr(delegar_hook, "main", lambda *a: (_ for _ in ()).throw(RuntimeError("secreto")))

    assert delegar_hook.cerrado() == 2
    assert "secreto" not in capsys.readouterr().err


def test_lo_permitido_sigue_saliendo_con_0(monkeypatch, tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["hook", str(tmp_path / "r.jsonl"), str(tmp_path)])
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(
        {"tool_name": "Read", "tool_input": {"file_path": str(tmp_path / "a.py")}, "cwd": str(tmp_path)})))

    assert delegar_hook.cerrado() == 0


def test_una_ruta_con_tildes_dentro_de_la_carpeta_no_se_niega(tmp_path):
    carpeta = tmp_path / "diseño"
    carpeta.mkdir()
    (carpeta / "año.py").write_text("x = 1\n", encoding="utf-8")
    entrada = json.dumps({"tool_name": "Read", "tool_input": {"file_path": str(carpeta / "año.py")},
                          "cwd": str(carpeta)}, ensure_ascii=False)

    assert correr(entrada, str(tmp_path / "r.jsonl"), str(carpeta)).returncode == 0

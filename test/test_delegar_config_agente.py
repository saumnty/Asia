"""El delegado no puede apagar su hook ni darse permisos con archivos de su propia carpeta."""
import pytest

from core import delegar, delegar_hook

RUTAS = [".claude/settings.local.json", "sub/.claude/settings.json", "CLAUDE.md", ".mcp.json", ".vscode/tasks.json",
         ".CLAUDE./x.json"]


@pytest.mark.parametrize("ruta", RUTAS)
def test_el_hook_no_deja_escribirlos_pero_si_leerlos(tmp_path, ruta):
    entrada = {"file_path": ruta}
    assert delegar_hook.motivo_de("Write", entrada, str(tmp_path))[0]
    assert not delegar_hook.motivo_de("Read", entrada, str(tmp_path))[0]


def test_la_auditoria_los_rechaza():
    aud = delegar.Auditoria()
    motivos = []
    crudo = ":000000 100644 0 1 A\0.claude/settings.local.json\0"
    delegar._leer_diff(crudo, aud, motivos.append, None)
    assert any("configuración de agentes" in m for m in motivos)


def test_los_ajustes_no_leen_el_worktree_ni_permiten_apagar_hooks(tmp_path):
    config = delegar.config_claude_code(tmp_path)
    assert config["disableAllHooks"] is False
    assert "Write(./.claude/**)" in config["permissions"]["deny"]
    prep = type("P", (), {"contenedor": tmp_path, "repo": tmp_path, "rama": "r", "worktree": tmp_path})()
    comando = delegar.preparar_comando(delegar.Encargo(tmp_path, "x", delegado="claude-code"), prep)[0]
    assert comando[comando.index("--setting-sources") + 1] == "user"

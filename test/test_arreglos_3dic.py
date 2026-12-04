"""Menores de las pruebas del 3-dic: BOM, aviso de .env duplicado, repo de fuera y cuenta de ventanas."""
import subprocess

from config.settings_manager import SettingsManager
from core.laboratorio import exposicion
from core.permissions import PermissionEngine


def test_los_json_de_config_admiten_bom(tmp_path):
    (tmp_path / "defaults.json").write_text('{"a": 1}', encoding="utf-8-sig")
    (tmp_path / "settings.json").write_text('{"b": 2}', encoding="utf-8-sig")
    (tmp_path / "permisos.json").write_text('{"reglas": [], "siempre": []}', encoding="utf-8-sig")

    datos = SettingsManager(tmp_path / "defaults.json", tmp_path / "settings.json").load()
    PermissionEngine(folders=[tmp_path], config_path=tmp_path / "permisos.json",
                     audit_path=tmp_path / "bitacora.jsonl")

    assert (datos["a"], datos["b"]) == (1, 2)


def test_el_env_se_avisa_una_sola_vez(tmp_path):
    def git(*args):
        subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=a", "-c", "user.email=a@b.invalid", *args],
                       check=True, capture_output=True)

    git("init", "-q")
    (tmp_path / ".env").write_text("CLAVE=valor_inventado_123456\n", encoding="utf-8")
    git("add", "-f", ".env")
    git("commit", "-qm", "x")

    motivo = exposicion.puerta_git(tmp_path)

    assert motivo.count("env en .env") == 1 and "valor_inventado" not in motivo

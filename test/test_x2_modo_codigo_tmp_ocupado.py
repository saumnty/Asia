"""Un tmp suelto de la casa de código que otro programa tiene abierto no impide limpiar ni llamar a Claude."""
import errno

import pytest

from core import delegar


def _ocupado():
    error = PermissionError(errno.EACCES, "ocupado")
    error.winerror = 32
    return error


def test_limpiar_sesion_no_se_bloquea_por_un_tmp_ocupado_de_la_casa(tmp_path, monkeypatch):
    home = tmp_path / "casa"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / ".credentials.json").write_text("{}")
    (home / "tmp").mkdir()
    (home / "tmp" / "abierto.txt").write_text("x")
    (home / "basura.txt").write_text("x")
    real = delegar._quitar_una_vez

    def quitar(ruta):
        if ruta.name == "tmp":
            raise _ocupado()
        return real(ruta)

    monkeypatch.setattr(delegar, "_quitar_una_vez", quitar)
    monkeypatch.setattr(delegar, "ESPERA_OCUPADO", 0)
    delegar.limpiar_sesion(home)                              # no truena
    assert (home / "tmp").exists() and not (home / "basura.txt").exists()
    assert (home / ".claude" / ".credentials.json").is_file()


def test_lo_ocupado_dentro_de_claude_si_sigue_siendo_error(tmp_path, monkeypatch):
    home = tmp_path / "casa"
    (home / ".claude" / "historial").mkdir(parents=True)
    real = delegar._quitar_una_vez
    monkeypatch.setattr(delegar, "_quitar_una_vez", lambda ruta: (_ for _ in ()).throw(_ocupado()) if ruta.name == "historial" else real(ruta))
    monkeypatch.setattr(delegar, "ESPERA_OCUPADO", 0)
    with pytest.raises(delegar.DelegacionError):
        delegar.limpiar_sesion(home)

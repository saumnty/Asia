"""La sesión del delegado tampoco puede quedar dentro de un repositorio «bare» (sin carpeta .git)."""
import pytest

from core import delegar


def test_dentro_de_un_repo_bare_se_niega(tmp_path):
    bare = tmp_path / "juguete.git"
    (bare / "objects").mkdir(parents=True)
    (bare / "refs").mkdir()
    (bare / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")

    with pytest.raises(delegar.DelegacionError, match="repositorio git"):
        delegar.carpeta_de_sesion(bare / "sesion")


def test_una_carpeta_con_solo_un_head_no_cuenta(tmp_path):
    (tmp_path / "HEAD").write_text("nada\n", encoding="utf-8")

    assert delegar.carpeta_de_sesion(tmp_path / "sesion") == (tmp_path / "sesion").resolve()

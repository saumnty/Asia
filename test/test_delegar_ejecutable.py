"""B6.1: el delegado se lanza por su ruta absoluta (la de los ajustes o la extensión de VS Code), nunca por el
PATH ni desde dentro del proyecto. Con carpetas falsas: no se toca la extensión real ni se lanza nada."""
import os

import pytest

from core import delegar
from core.delegar import DelegacionError, Encargo, ejecutable_de
from test_delegar import Falso, activo, bueno, correr, engine, repo  # noqa: F401 (fixtures)

BINARIO = "claude.exe" if os.name == "nt" else "claude"


def extension(carpeta, version, con_binario=True):
    destino = carpeta / f"anthropic.claude-code-{version}-win32-x64" / "resources" / "native-binary"
    destino.mkdir(parents=True)
    if con_binario:
        (destino / BINARIO).write_bytes(b"falso")
    return destino / BINARIO


def test_toma_la_extension_mas_nueva_por_numero_y_no_por_texto(tmp_path):
    extension(tmp_path, "2.1.9")
    nueva = extension(tmp_path, "2.1.10")
    extension(tmp_path, "2.2.0", con_binario=False)          # a medio instalar: no vale

    assert ejecutable_de("claude-code", {}, None, tmp_path) == str(nueva.resolve())


@pytest.mark.parametrize("delegado", ["claude-code", "opencode"])
def test_sin_nada_que_lanzar_lo_dice_y_no_cae_en_el_path(tmp_path, monkeypatch, delegado):
    monkeypatch.setenv("PATH", str(tmp_path))
    (tmp_path / f"{delegado}.exe").write_bytes(b"x")
    (tmp_path / BINARIO).write_bytes(b"x")

    with pytest.raises(DelegacionError, match="ruta absoluta"):
        ejecutable_de(delegado, {}, None, tmp_path / "sin-extensiones")


def test_la_ruta_de_los_ajustes_gana_y_debe_ser_absoluta_y_existir(tmp_path):
    programa = tmp_path / "opencode.exe"
    programa.write_bytes(b"x")

    assert ejecutable_de("opencode", {"delegar": {"opencode_ruta": str(programa)}}) == str(programa.resolve())

    for mala in ("opencode.exe", str(tmp_path / "no-esta.exe")):
        with pytest.raises(DelegacionError):
            ejecutable_de("opencode", {"delegar": {"opencode_ruta": mala}})


def test_no_vale_un_programa_dentro_del_proyecto(tmp_path):
    programa = tmp_path / "proyecto" / "claude.exe"
    programa.parent.mkdir()
    programa.write_bytes(b"x")

    with pytest.raises(DelegacionError, match="dentro del proyecto"):
        ejecutable_de("claude-code", {"delegar": {"claude_code_ruta": str(programa)}}, tmp_path / "proyecto")


def test_el_comando_lleva_la_ruta_absoluta(repo, engine, activo, tmp_path):  # noqa: F811
    falso = Falso(bueno)

    correr(Encargo(repo, "x", "claude-code"), engine, activo, falso, tmp_path,
           localizar=lambda delegado, settings, proyecto: r"C:\herramientas\claude.exe")

    assert falso.llamadas[0][0][0] == r"C:\herramientas\claude.exe"


def test_si_no_se_encuentra_no_pregunta_ni_prepara(repo, engine, activo, tmp_path):  # noqa: F811
    preguntas = []

    def sin_programa(*args):
        raise DelegacionError("no encuentro claude-code")

    informe = correr(Encargo(repo, "x", "claude-code"), engine, activo, Falso(bueno), tmp_path,
                     ask=lambda p, d="": preguntas.append(p) or ("sí", "texto"), localizar=sin_programa)

    assert informe.resultado == "no_listo" and preguntas == [] and not (tmp_path / "cont").exists()


def test_con_el_ejecutor_real_siempre_se_busca_la_ruta(repo, engine, activo, tmp_path, monkeypatch):  # noqa: F811
    from core import paths

    monkeypatch.setattr(paths, "VSCODE_EXTENSIONS_DIR", tmp_path / "sin-extensiones")

    informe = delegar.delegar(Encargo(repo, "x", "claude-code"), engine, lambda p, d="": ("sí", "texto"),
                              settings=activo, contenedor=tmp_path / "cont", registro=tmp_path / "reg.jsonl")

    assert informe.resultado == "no_listo" and "ruta absoluta" in informe.mensaje

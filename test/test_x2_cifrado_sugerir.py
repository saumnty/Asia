"""2.x: /cifra sugerir: recomienda sin cifrar y sin mostrar secretos."""
from types import SimpleNamespace

import pytest

from core.permissions import PermissionEngine
from core.x2 import cifrado, cifrado_sugerir as sug
from core import paths

ON = {"asia_2_x": True}
CLAVE_GEMINI = "AIzaSyD" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R"


@pytest.fixture
def proyecto(tmp_path):
    raiz = tmp_path / "Asia"

    for sub in ("config", "memory/backups", "core", "data/config_buena", "docs", ".git"):
        (raiz / sub).mkdir(parents=True)

    (raiz / "config" / "settings.json").write_text(f'{{"gemini_api_key": "{CLAVE_GEMINI}"}}', encoding="utf-8")
    (raiz / "config" / "apps.json").write_text("{}")
    (raiz / "memory" / "memory.json").write_text("{}")
    (raiz / "memory" / "backups" / "m1.json").write_text("{}")
    (raiz / "data" / "config_buena" / "settings.json").write_text("{}")
    (raiz / "core" / "x.py").write_text("x = 1")
    (raiz / "docs" / "notas.txt").write_text("hola")
    (raiz / "docs" / "apuntes.txt").write_text(f"mi clave de gemini: {CLAVE_GEMINI}")
    (raiz / "suelto.env").write_text("A=1")
    (raiz / ".env").write_text("B=2")
    (raiz / ".git" / "config").write_text(f"token = {CLAVE_GEMINI}")
    (raiz / "binario.bin").write_bytes(b"\x00\x01" * 100)
    return raiz


def brain(tmp_path, raiz, ask=None):
    engine = PermissionEngine(folders=[raiz.parent])
    return SimpleNamespace(settings=ON, raiz_proyecto=raiz, sesion_permisos=lambda: SimpleNamespace(motor=lambda: engine),
                           correr_con_permisos=lambda n, fn: fn(ask or (lambda p, d: ("sí", "texto"))))


def test_sugiere_sin_cifrar_nada_y_sin_mostrar_el_secreto(tmp_path, proyecto):
    antes = sorted(str(p) for p in tmp_path.rglob("*"))
    lista = sug.sugerir(proyecto)
    texto = "\n".join(f"{r} {m}" for r, m, _ in lista)
    assert CLAVE_GEMINI not in texto and "AIzaSy" not in texto
    assert sorted(str(p) for p in tmp_path.rglob("*")) == antes
    por_ruta = {r: t for r, _, t in lista}
    assert por_ruta[".env"] == "cifrar" and por_ruta["suelto.env"] == "cifrar"
    assert por_ruta["docs/apuntes.txt"] == "cifrar"
    assert por_ruta["memory/backups"] == "cifrar" and por_ruta["data/config_buena"] == "cifrar"


def test_para_settings_json_recomienda_sacar_la_clave_no_cifrar(tmp_path, proyecto):
    lista = {r: (m, t) for r, m, t in sug.sugerir(proyecto)}
    motivo, tipo = lista["config/settings.json"]
    assert tipo == "sacar" and "no lo cifres" in motivo and "saca la clave" in motivo


def test_lo_que_no_se_cifra_no_se_sugiere_como_cifrar(tmp_path, proyecto):
    for ruta, _, tipo in sug.sugerir(proyecto):
        if tipo == "cifrar":
            assert not cifrado.no_cifrar(proyecto / ruta, proyecto), ruta


def test_no_mira_ni_git_ni_binarios_ni_lo_que_ya_es_asiacif(tmp_path, proyecto):
    (proyecto / "docs" / "ya.txt.asiacif").write_bytes(cifrado.MAGIC + b"x" * 80)
    rutas = [r for r, _, _ in sug.sugerir(proyecto)]
    assert not any(r.startswith(".git") or r.endswith(".bin") or r.endswith(".asiacif") for r in rutas)


def test_archivos_grandes_no_se_leen(tmp_path, proyecto, monkeypatch):
    (proyecto / "docs" / "grande.txt").write_text(CLAVE_GEMINI + " " + "x" * 300_000)
    assert "docs/grande.txt" not in [r for r, _, _ in sug.sugerir(proyecto)]


def test_el_comando_lista_y_dice_que_no_cifro_nada(tmp_path, proyecto):
    from core.x2 import cifrado_cmd

    salida = cifrado_cmd.comando_cifra(brain(tmp_path, proyecto), "sugerir", PermissionEngine(folders=[proyecto.parent]),
                                       lambda p, d: ("sí", "texto"))
    assert "no cifré nada" in salida and ".env" in salida and CLAVE_GEMINI not in salida and "config/settings.json" in salida


def test_sin_un_si_no_revisa(tmp_path, proyecto):
    engine = PermissionEngine(folders=[tmp_path / "otra"])
    salida = sug.comando(brain(tmp_path, proyecto), engine, lambda p, d: ("no", "texto"))
    assert "CLAVE" not in salida and CLAVE_GEMINI not in salida and "no" in salida.lower()


def test_proyecto_limpio(tmp_path):
    raiz = tmp_path / "limpio"
    raiz.mkdir()
    (raiz / "a.txt").write_text("hola")
    assert sug.sugerir(raiz) == []

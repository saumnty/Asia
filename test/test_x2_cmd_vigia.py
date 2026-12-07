"""2.x: /vigia alta|revisar|resumen con git simulado. La copia de archivo no se toca y nada se aplica."""
from types import SimpleNamespace

from core.permissions import PermissionEngine
from core.x2 import cableado, comandos, copia_archivo

URL = "https://example.com/org/herramienta.git"


def si(p, d):
    return "sí", "texto"


def no(p, d):
    return "no", "texto"


class GitFalso:
    def __init__(self):
        self.ordenes = []

    def __call__(self, args, cwd):
        self.ordenes.append(args)
        if "init" in args:
            return ""
        if "rev-list" in args:
            return "3\n"
        if "--numstat" in args:
            return "1\t0\tsrc/a.py\n"
        if "show" in args:
            return "MIT License\n"
        if "-U0" in args:
            return "+++ b/src/a.py\n+import socket\n"
        return ""


def copia(tmp_path):
    ruta = tmp_path / "herramienta"
    (ruta / ".git" / "refs" / "heads").mkdir(parents=True)
    (ruta / ".git" / "config").write_text(f'[core]\n\tbare = false\n[remote "origin"]\n\turl = {URL}\n', encoding="utf-8")
    (ruta / ".git" / "HEAD").write_text("ref: refs/heads/master\n", encoding="utf-8")
    (ruta / ".git" / "refs" / "heads" / "master").write_text("a" * 40 + "\n", encoding="utf-8")
    return ruta


def cerebro(tmp_path, ask=si, git=None, settings=None):
    engine = PermissionEngine(folders=[tmp_path])
    brain = SimpleNamespace(settings={"asia_2_x": True} if settings is None else settings, vigia_dir=tmp_path / "vigia",
                            resolver_dns=lambda host: ["93.184.216.34"],
                            sesion_permisos=lambda: SimpleNamespace(motor=lambda: engine),
                            correr_con_permisos=lambda nombre, fn: fn(ask))
    if git is not None:
        brain.git_vigia = git
    return brain


def foto(carpeta):
    return {p.relative_to(carpeta).as_posix(): p.read_bytes() for p in carpeta.rglob("*") if p.is_file()}


def test_lee_la_copia_sin_git(tmp_path):
    ruta = copia(tmp_path)
    assert (copia_archivo.url(ruta), copia_archivo.rama(ruta), copia_archivo.commit(ruta)) == (URL, "master", "a" * 40)


def test_sin_git_real_pedido_no_se_conecta(tmp_path):
    brain = cerebro(tmp_path)
    assert cableado.comando(brain, f"/vigia alta {copia(tmp_path)}") == comandos.SIN_GIT
    assert "no tiene repos" in cableado.comando(brain, "/vigia")


def test_alta_revisar_y_resumen(tmp_path):
    ruta, git = copia(tmp_path), GitFalso()
    antes, brain = foto(ruta), cerebro(tmp_path, git=git)

    assert "Dado de alta «herramienta»" in cableado.comando(brain, f'/vigia alta "{ruta}"')
    assert "sin revisar todavía" in cableado.comando(brain, "/vigia resumen")

    informe = cableado.comando(brain, "/vigia revisar herramienta")
    assert "# Vigía · herramienta" in informe and "src/a.py" in informe and "nunca aplica" in informe
    assert cableado.comando(brain, "/vigia resumen herramienta") == informe
    assert foto(ruta) == antes
    assert any("+refs/heads/master:" in a for orden in git.ordenes for a in orden)


def test_sin_si_o_en_local_no_hay_fetch(tmp_path):
    ruta, git = copia(tmp_path), GitFalso()
    cableado.comando(cerebro(tmp_path, git=git), f"/vigia alta {ruta}")
    git.ordenes.clear()

    assert "sin tu sí" in cableado.comando(cerebro(tmp_path, ask=no, git=git), "/vigia revisar") \
        or "no lo hago" in cableado.comando(cerebro(tmp_path, ask=no, git=git), "/vigia revisar").lower()
    local = cerebro(tmp_path, git=git, settings={"asia_2_x": True, "confidential_mode": "local"})
    assert "modo local" in cableado.comando(local, "/vigia revisar")
    assert not git.ordenes


def test_aplicar_no_existe(tmp_path):
    assert cableado.comando(cerebro(tmp_path, git=GitFalso()), "/vigia aplicar x") == comandos.USO_VIGIA


def test_una_rama_que_es_ruta_de_red_no_se_abre(tmp_path):
    ruta = copia(tmp_path)

    for mala in ("//servidor.example/s/x", "/Users/x/secreto"):
        (ruta / ".git" / "HEAD").write_text(f"ref: refs/heads/{mala}\n", encoding="utf-8")
        assert copia_archivo.rama(ruta) == "main" and copia_archivo.commit(ruta) == ""


def test_en_local_o_sin_nadie_ni_se_resuelve_el_nombre(tmp_path):
    ruta = copia(tmp_path)

    def resolver(host):
        raise AssertionError("no debía resolver")

    for brain in (cerebro(tmp_path, git=GitFalso(), settings={"asia_2_x": True, "confidential_mode": "local"}),
                  cerebro(tmp_path, git=GitFalso(), ask=None)):
        brain.resolver_dns = resolver
        assert "No lo di de alta" in cableado.comando(brain, f"/vigia alta {ruta}")

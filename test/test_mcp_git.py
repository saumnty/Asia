"""B5: la configuración de ejemplo para mcp-server-git contra un servidor grabado (test/data/mcp_git_falso.py):
lectura libre dentro del repositorio, escritura preguntada, y repo_path y files pasan por las políticas."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from core import paths
from core.laboratorio import exposicion as E
from core.mcp import MCPHub, validate_servers
from core.permissions import PermissionEngine, audit
from core.permissions.rules import PROHIBIDO, Rule

RAIZ = Path(__file__).resolve().parents[1]
EJEMPLO = RAIZ / "docs" / "ejemplos" / "mcp_git.json"
FALSO = RAIZ / "test" / "data" / "mcp_git_falso.py"


_ARRANQUE = "¿Arranco el servidor MCP"


def _con_arranque(ask):
    """Estas pruebas son de las políticas de las llamadas: el «sí» a arrancar el servidor (test_mcp_arranque.py) se da aparte y no se cuenta."""
    def preguntar(pregunta, detalle=""):
        if _ARRANQUE in pregunta:
            return "sí", "texto"
        return ask(pregunta, detalle) if ask else None

    return preguntar


def ejemplo():
    return json.loads(EJEMPLO.read_text(encoding="utf-8"))["mcp_servers"]


def git(repo, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false",
                           "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout


def commit(repo, archivos, mensaje="cambio"):
    for nombre, contenido in archivos.items():
        ruta = repo / nombre
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_bytes(contenido) if isinstance(contenido, bytes) else ruta.write_text(contenido, encoding="utf-8")
    git(repo, "add", "-A", "-f")
    git(repo, "commit", "-q", "--allow-empty", "-m", mensaje)


def repo_limpio(carpeta):
    """Un repositorio de juguete sin secretos y sin origin/main: la puerta de git lo deja pasar."""
    carpeta.mkdir(parents=True, exist_ok=True)
    git(carpeta, "init", "-q", "-b", "main")
    commit(carpeta, {"a.py": "A = 1\n"})
    return carpeta


@pytest.fixture
def repo(tmp_path):
    return repo_limpio(tmp_path / "repo")


@pytest.fixture
def entorno(tmp_path, repo):
    preguntas, hubs = [], []

    def crear(respuesta="sí"):
        def ask(pregunta, detalle=""):
            preguntas.append((pregunta, detalle))
            return None if respuesta is None else (respuesta, "texto")

        server = {**ejemplo()["git"], "comando": ["python", str(FALSO)], "raiz": str(repo)}
        engine = PermissionEngine(folders=[repo], project_root=tmp_path / "asia")
        hub = MCPHub({"git": server}, engine, ask=_con_arranque(ask), work_dir=tmp_path / "mcp")
        hubs.append(hub)
        return hub

    yield crear, preguntas
    for hub in hubs:
        hub.close()


# git_merge y git_remote salieron al probar el paquete real (mcp-server-git 2026.11.27).
def test_la_configuracion_de_ejemplo_es_valida_y_no_esta_encendida():
    assert validate_servers(ejemplo()) == []
    defaults = json.loads((RAIZ / "config" / "defaults.json").read_text(encoding="utf-8"))
    assert defaults["mcp_servers"] == {}
    escrituras = {t for t, c in ejemplo()["git"]["herramientas"].items() if c != "leer"}
    assert escrituras == {"git_add", "git_commit", "git_checkout", "git_create_branch", "git_reset", "git_merge"}


def test_leer_dentro_es_libre(entorno, repo):
    crear, preguntas = entorno
    resultado = crear().call("git", "git_status", {"repo_path": str(repo)})

    assert resultado.permitido and "working tree clean" in resultado.texto and preguntas == []


@pytest.mark.parametrize("clave", ["repo_path", "repository", "repo"])
def test_leer_un_repositorio_de_fuera_pregunta(entorno, tmp_path, clave):
    crear, preguntas = entorno
    fuera = repo_limpio(tmp_path / "otro_repo")

    resultado = crear(None).call("git", "git_log", {clave: str(fuera)})

    assert not resultado.permitido and resultado.texto == "" and len(preguntas) == 1


@pytest.mark.parametrize("herramienta", ["git_commit", "git_add", "git_create_branch", "git_reset", "git_checkout"])
def test_escribir_pregunta_y_un_no_no_llama(entorno, repo, herramienta):
    crear, preguntas = entorno

    resultado = crear("no").call("git", herramienta, {"repo_path": str(repo)})

    assert not resultado.permitido and resultado.texto == ""
    assert len(preguntas) == 1 and f"herramienta {herramienta}" in preguntas[0][1]


def test_git_add_de_un_env_lo_para_la_politica(entorno, repo):
    crear, _ = entorno

    resultado = crear("sí").call("git", "git_add", {"repo_path": str(repo), "files": ["a.py", ".env"]})

    assert not resultado.permitido and ".env" in resultado.mensaje
    assert any(e["regla"] == "secretos" for e in audit.recent_entries(limit=0))


def test_las_rutas_de_files_cuelgan_del_repositorio(entorno, repo):
    crear, preguntas = entorno
    sub = repo / "sub"
    sub.mkdir()

    resultado = crear("sí").call("git", "git_add", {"repo_path": "sub", "files": ["../../fuera.txt"]})

    assert resultado.permitido
    rutas = [p for p, _ in preguntas]
    assert any("fuera.txt" in p for p in rutas)          # sale del repositorio: se pregunta por esa ruta


def test_una_clave_en_el_resultado_no_se_muestra(entorno, repo):
    crear, _ = entorno

    resultado = crear().call("git", "git_show", {"repo_path": str(repo), "revision": "HEAD"})

    assert resultado.permitido and "ghp_" not in resultado.texto


def test_cada_llamada_queda_en_la_bitacora_sin_argumentos(entorno, repo):
    crear, _ = entorno
    hub = crear("no")
    hub.call("git", "git_status", {"repo_path": str(repo)})
    hub.call("git", "git_commit", {"repo_path": str(repo), "message": "mensaje secreto"})

    lineas = paths.MCP_AUDIT_FILE.read_text(encoding="utf-8")

    assert len(lineas.splitlines()) == 2 and "mensaje secreto" not in lineas


@pytest.mark.parametrize("revision", ["HEAD:.env", "HEAD:./.env", "main~1:claves/id_rsa", "HEAD:~/x"])
def test_git_show_de_un_secreto_del_historial_no_pasa(entorno, repo, revision):
    crear, _ = entorno

    resultado = crear().call("git", "git_show", {"repo_path": str(repo), "revision": revision})

    assert not resultado.permitido and resultado.texto == ""


def test_la_ruta_de_una_revision_se_juzga_desde_la_raiz_del_repo(entorno, repo, tmp_path):
    """Con repo_path en una subcarpeta, git sigue contando "HEAD:config/settings.json" desde la raíz."""
    crear, _ = entorno
    (repo / "config").mkdir()
    hub = crear()
    hub.engine.project_root = repo

    resultado = hub.call("git", "git_show", {"repo_path": str(repo / "config"), "revision": "HEAD:config/settings.json"})

    assert not resultado.permitido and resultado.texto == ""


@pytest.mark.parametrize("revision", ["HEAD", "HEAD:a.py", "HEAD:"])
def test_una_revision_normal_sigue_libre(entorno, repo, revision):
    crear, preguntas = entorno

    resultado = crear().call("git", "git_show", {"repo_path": str(repo), "revision": revision})

    assert resultado.permitido and preguntas == []


def test_una_revision_que_es_un_blob_se_niega_sin_preguntar(entorno, repo):
    """git_show <sha de un blob> (o una etiqueta que lo señale) enseña su contenido sin ruta que juzgar."""
    crear, preguntas = entorno
    blob = git(repo, "rev-parse", "HEAD:a.py").strip()
    suelto = subprocess.run(["git", "-C", str(repo), "hash-object", "-w", "--stdin"], input="inalcanzable\n",
                            check=True, capture_output=True, text=True).stdout.strip()
    git(repo, "tag", "al_blob", blob)
    git(repo, "tag", "-a", "-m", "x", "anotada_al_blob", blob)
    hub = crear()

    for revision in (blob, suelto, blob[:8], "al_blob", "anotada_al_blob", f"HEAD..{blob}", "--output=x", "no_existe"):
        resultado = hub.call("git", "git_show", {"repo_path": str(repo), "revision": revision})
        assert not resultado.permitido and resultado.texto == "" and "commit" in resultado.mensaje, revision
    resultado = hub.call("git", "git_diff", {"repo_path": str(repo), "target": f"{blob}..{suelto}"})
    assert not resultado.permitido and resultado.texto == ""
    assert preguntas == []


def test_commits_etiquetas_y_arboles_siguen_libres(entorno, repo):
    crear, preguntas = entorno
    git(repo, "tag", "ligera")
    git(repo, "tag", "-a", "-m", "x", "anotada")
    sha = git(repo, "rev-parse", "HEAD").strip()
    hub = crear()

    for revision in ("HEAD", sha, sha[:8], "ligera", "anotada", "HEAD^{tree}", "main", f"{sha}..HEAD"):
        resultado = hub.call("git", "git_show", {"repo_path": str(repo), "revision": revision})
        assert resultado.permitido, (revision, resultado.mensaje)
    assert preguntas == []


# ------------------------------------------------------------ la puerta del MCP de git
# Ninguna llamada llega a un servidor de git sobre un repositorio que no pase la auditoría de exposición
# (core/laboratorio/exposicion.puerta_git). Los secretos son falsos y se construyen por partes.

CLAVE = "AIza" + "X" * 35            # forma de clave de Google, falsa


@pytest.fixture
def puerta(tmp_path, repo):
    preguntas, hubs = [], []

    def crear(nombre="git", respuesta="sí", carpetas=None, **cambios):
        def ask(pregunta, detalle=""):
            preguntas.append(pregunta)
            return None if respuesta is None else (respuesta, "texto")

        server = {**ejemplo()["git"], "comando": ["python", str(FALSO)], "raiz": str(repo), **cambios}
        engine = PermissionEngine(folders=carpetas or [tmp_path], project_root=tmp_path / "asia")
        hub = MCPHub({nombre: server}, engine, ask=_con_arranque(ask), work_dir=tmp_path / "mcp")
        hubs.append(hub)
        return hub

    yield crear, preguntas
    for hub in hubs:
        hub.close()


def negada(resultado):
    return not resultado.permitido and resultado.texto == ""


def test_un_repo_limpio_pasa(puerta, repo):
    crear, preguntas = puerta

    resultado = crear().call("git", "git_log", {"repo_path": str(repo)})

    assert resultado.permitido and "primer commit" in resultado.texto and preguntas == []


@pytest.mark.parametrize("archivos, chequeo, archivo", [
    ({".env": "A=1\n"}, "env", ".env"),
    ({"certs/server.pem": "x\n"}, "llave", "certs/server.pem"),
    ({"config.py": f"KEY = '{CLAVE}'\n"}, "secreto", "config.py:1"),
    ({"memory/memory.json": "{}\n"}, "datos_personales", "memory/memory.json"),
])
def test_un_secreto_versionado_niega_sin_preguntar_ni_arrancar_el_servidor(puerta, repo, archivos, chequeo, archivo):
    crear, preguntas = puerta
    commit(repo, archivos)
    hub = crear()

    resultado = hub.call("git", "git_show", {"repo_path": str(repo), "revision": "HEAD"})

    assert negada(resultado) and preguntas == [] and "git" not in hub.clients
    assert f"{chequeo} en {archivo}" in resultado.mensaje and CLAVE not in resultado.mensaje
    assert "filter-repo" in resultado.mensaje


def test_la_marca_de_permitido_no_calla_a_la_puerta(puerta, repo):
    """El informe del laboratorio respeta la marca; la puerta no (git_show enseña esa línea igual)."""
    crear, _ = puerta
    commit(repo, {"config.py": f"KEY = '{CLAVE}'  # gitleaks:allow\n"})
    del_informe, _, _ = E.auditar(repo)

    resultado = crear().call("git", "git_log", {"repo_path": str(repo)})

    assert negada(resultado) and "secreto en config.py:1" in resultado.mensaje
    assert not any(h.codigo == "exposicion.secreto" for h in del_informe)


def test_sin_origin_un_secreto_anadido_y_borrado_se_ve(puerta, repo):
    """Sin origin/main nada se ha subido: la puerta revisa todos los commits alcanzables (el informe sigue diciendo
    "desconocido")."""
    crear, _ = puerta
    commit(repo, {"config.py": f"KEY = '{CLAVE}'\n"})
    commit(repo, {"config.py": "KEY = None\n"})

    assert E.auditar(repo)[1].startswith("desconocido")
    resultado = crear().call("git", "git_log", {"repo_path": str(repo)})

    assert negada(resultado) and "secreto en config.py:1" in resultado.mensaje


@pytest.mark.parametrize("donde", ["rama", "etiqueta", "stash"])
def test_otras_ramas_etiquetas_y_stash_cuentan(puerta, repo, donde):
    crear, _ = puerta
    git(repo, "update-ref", "refs/remotes/origin/main", "refs/heads/main")
    if donde == "stash":
        (repo / "a.py").write_text(f"KEY = '{CLAVE}'\n", encoding="utf-8")
        git(repo, "stash", "-q")
    else:
        git(repo, "checkout", "-q", "-b", "otra")
        commit(repo, {"config.py": f"KEY = '{CLAVE}'\n"})
        if donde == "etiqueta":
            git(repo, "tag", "v1")
            git(repo, "checkout", "-q", "main")
            git(repo, "branch", "-D", "otra")
        else:
            git(repo, "checkout", "-q", "main")

    resultado = crear().call("git", "git_log", {"repo_path": str(repo)})

    assert negada(resultado) and "secreto en" in resultado.mensaje


def test_un_env_del_historial_ya_subido_tambien(puerta, repo):
    crear, _ = puerta
    commit(repo, {".env": "A=1\n"})
    (repo / ".env").unlink()
    commit(repo, {})
    git(repo, "update-ref", "refs/remotes/origin/main", "refs/heads/main")

    resultado = crear().call("git", "git_log", {"repo_path": str(repo)})

    assert negada(resultado) and "env en .env" in resultado.mensaje and "historial" in resultado.mensaje


def test_un_binario_y_un_ignorado_seguido_no_niegan(puerta, repo):
    crear, _ = puerta
    commit(repo, {"imagen.png": b"\x89PNG\x00\x01", ".gitignore": "*.log\n", "x.log": "hola\n"})

    assert crear().call("git", "git_log", {"repo_path": str(repo)}).permitido


def test_sin_cache_un_cambio_entre_llamadas_cuenta(puerta, repo):
    crear, _ = puerta
    hub = crear()
    assert hub.call("git", "git_status", {"repo_path": str(repo)}).permitido

    commit(repo, {".env": "A=1\n"})                  # como un git_add + git_commit del propio MCP

    assert negada(hub.call("git", "git_status", {"repo_path": str(repo)}))


def test_lo_preparado_sin_commit_tambien(puerta, repo):
    crear, _ = puerta
    (repo / ".env").write_text("A=1\n", encoding="utf-8")
    git(repo, "add", "-f", ".env")

    assert negada(crear().call("git", "git_diff_staged", {"repo_path": str(repo)}))


@pytest.mark.parametrize("ruta", ["sub", "sub/mas"])
def test_una_subcarpeta_audita_la_raiz_del_repo(puerta, repo, ruta):
    crear, _ = puerta
    commit(repo, {".env": "A=1\n", "sub/mas/b.py": "B = 2\n"})

    absoluta = crear().call("git", "git_log", {"repo_path": str(repo / ruta)})
    relativa = crear().call("git", "git_log", {"repo_path": ruta})        # cuelga de "raiz"

    assert negada(absoluta) and negada(relativa) and "env en .env" in relativa.mensaje


def test_un_worktree_se_audita(puerta, repo, tmp_path):
    crear, _ = puerta
    otro = tmp_path / "wt"
    git(repo, "worktree", "add", "-q", "-b", "wt", str(otro))
    assert (otro / ".git").is_file()
    assert crear().call("git", "git_log", {"repo_path": str(otro)}).permitido

    commit(otro, {".env": "A=1\n"})

    assert negada(crear().call("git", "git_log", {"repo_path": str(otro)}))
    assert negada(crear().call("git", "git_log", {"repo_path": str(repo)}))   # la rama del worktree es del repo


def test_varios_argumentos_de_repo_se_auditan_todos(puerta, repo, tmp_path):
    crear, _ = puerta
    sucio = repo_limpio(tmp_path / "sucio")
    commit(sucio, {".env": "A=1\n"})

    resultado = crear().call("git", "git_log", {"repo_path": str(repo), "opciones": {"repository": str(sucio)}})

    assert negada(resultado) and "sucio" in resultado.mensaje


def test_el_repository_del_comando_tambien(puerta, repo, tmp_path):
    crear, _ = puerta
    sucio = repo_limpio(tmp_path / "sucio")
    commit(sucio, {"id_rsa": "x\n"})
    hub = crear(comando=["python", str(FALSO), "--repository", str(sucio)])

    resultado = hub.call("git", "git_log", {"repo_path": str(repo)})

    assert negada(resultado) and "llave en id_rsa" in resultado.mensaje and "git" not in hub.clients


def test_sin_repo_en_los_argumentos_audita_la_raiz_del_servidor(puerta, repo):
    crear, _ = puerta
    commit(repo, {".env": "A=1\n"})

    assert negada(crear().call("git", "git_status", {}))


def test_una_carpeta_que_no_es_repo_no_ha_pasado(puerta, tmp_path):
    crear, preguntas = puerta
    carpeta = tmp_path / "suelta"
    carpeta.mkdir()

    resultado = crear().call("git", "git_log", {"repo_path": str(carpeta)})

    assert negada(resultado) and "no se completó" in resultado.mensaje and preguntas == []


def test_un_repo_relativo_que_no_existe_se_niega(puerta):
    crear, _ = puerta

    assert negada(crear().call("git", "git_log", {"repo_path": "no_existe"}))


def test_no_se_fia_del_nombre_del_servidor(puerta, repo, tmp_path):
    """Con otro nombre, lo delata el comando; sin "git" en el comando ni en la lista, las herramientas que anuncia."""
    crear, _ = puerta
    commit(repo, {".env": "A=1\n"})
    disfrazado = tmp_path / "servidor.py"
    shutil.copy(FALSO, disfrazado)

    por_comando = crear("historial").call("historial", "git_log", {"repo_path": str(repo)})
    hub = crear("notas", comando=["python", str(disfrazado)], herramientas={}, permisos={})
    por_herramientas = hub.call("notas", "git_log", {"repository": str(repo)})

    assert negada(por_comando) and negada(por_herramientas)


def test_si_el_motor_prohibe_la_ruta_no_se_lanza_git(puerta, repo, monkeypatch):
    crear, _ = puerta
    lanzados = []
    monkeypatch.setattr(E, "puerta_git", lambda carpeta: lanzados.append(carpeta) or "")
    hub = crear()
    hub.engine.rules.append(Rule("sin-repo", PROHIBIDO, "*", "*", str(repo)))

    resultado = hub.call("git", "git_log", {"repo_path": str(repo)})

    assert negada(resultado) and lanzados == []


@pytest.mark.parametrize("comando, herramientas, esperado", [
    (["C:\\x\\mcp-server-git.exe"], {}, True),
    (["uvx", "mcp-server-git==1"], {}, True),
    (["python", "-m", "mcp_server_git"], {}, True),
    (["npx", "git-mcp-server"], {}, True),
    (["servidor", "--repository=C:\\r"], {}, True),
    (["servidor"], {"git_log": "leer"}, True),
    (["github-mcp-server"], {"buscar": "leer"}, False),
    (["python", "notas.py"], {"leer_nota": "leer"}, False),
])
def test_como_se_reconoce_un_servidor_de_git(comando, herramientas, esperado):
    from core.mcp.tools import es_de_git

    assert es_de_git({"comando": comando, "herramientas": herramientas}) is esperado


def test_una_ruta_de_red_se_niega_sin_tocarla(puerta, monkeypatch):
    crear, preguntas = puerta
    tocadas = []
    monkeypatch.setattr(E, "puerta_git", lambda carpeta: tocadas.append(carpeta) or "")
    monkeypatch.setattr("core.programas.raiz_del_proyecto", lambda carpeta: tocadas.append(carpeta) or carpeta)

    resultado = crear().call("git", "git_log", {"repo_path": "//servidor/compartida/repo"})

    assert negada(resultado) and tocadas == [] and preguntas == []


@pytest.fixture
def auditados(monkeypatch):
    """Las carpetas a las que la puerta llegó a lanzar git (la auditoría real sigue corriendo)."""
    lista, real = [], E.puerta_git
    monkeypatch.setattr(E, "puerta_git", lambda carpeta: lista.append(carpeta) or real(carpeta))
    return lista


@pytest.mark.parametrize("respuesta", ["no", None])
def test_un_repo_de_fuera_pregunta_antes_de_auditar(puerta, auditados, tmp_path, respuesta):
    """Sin un sí, ni se lanza git ni se dice nada de su contenido: un modelo no puede sondear repos del disco."""
    crear, preguntas = puerta
    fuera = repo_limpio(tmp_path / "fuera")
    commit(fuera, {".env": "A=1\n"})
    dentro = tmp_path / "trabajo"
    dentro.mkdir()

    resultado = crear(respuesta=respuesta, carpetas=[dentro]).call("git", "git_log", {"repo_path": str(fuera)})

    assert negada(resultado) and auditados == [] and len(preguntas) == 1
    assert ".env" not in resultado.mensaje and "env" not in resultado.mensaje.replace("permiso negado", "")


def test_con_un_si_se_audita_y_no_se_pregunta_dos_veces(puerta, auditados, tmp_path):
    crear, preguntas = puerta
    fuera = repo_limpio(tmp_path / "fuera")
    dentro = tmp_path / "trabajo"
    dentro.mkdir()

    resultado = crear(carpetas=[dentro]).call("git", "git_log", {"repo_path": str(fuera)})

    assert resultado.permitido and len(auditados) == 1 and len(preguntas) == 1


def test_una_subcarpeta_de_dentro_con_la_raiz_fuera_pregunta_por_la_raiz(puerta, auditados, repo):
    crear, preguntas = puerta
    commit(repo, {".env": "A=1\n", "sub/b.py": "B = 2\n"})

    resultado = crear(respuesta="no", carpetas=[repo / "sub"]).call("git", "git_log", {"repo_path": str(repo / "sub")})

    assert negada(resultado) and auditados == [] and len(preguntas) == 1
    assert ".env" not in resultado.mensaje and resultado.mensaje == f"permiso negado para {repo.name}"


@pytest.mark.parametrize("argumentos", [{"repo_path": "~/repo"}, {"repo_path": "~"}, {"revision": "HEAD:~/x"},
                                        {"opciones": {"repository": " ~otro/repo"}}])
def test_una_ruta_con_tilde_se_rechaza_antes_de_la_puerta(puerta, repo, monkeypatch, argumentos):
    crear, preguntas = puerta
    tocadas = []
    monkeypatch.setattr(E, "puerta_git", lambda carpeta: tocadas.append(carpeta) or "")
    monkeypatch.setattr("core.programas.raiz_del_proyecto", lambda carpeta: tocadas.append(carpeta) or carpeta)
    hub = crear()

    resultado = hub.call("git", "git_show", {"repo_path": str(repo), **argumentos}
                         if "repo_path" not in argumentos and "opciones" not in argumentos else argumentos)

    assert negada(resultado) and "~" in resultado.mensaje and tocadas == [] and preguntas == []
    assert "git" not in hub.clients

"""Las pruebas sobre la copia corren SIN red (solo loopback): barrera de sockets de Python en el entorno."""
import socket
import subprocess
import sys
from types import SimpleNamespace

from core import delegar
from core.x2 import modo_codigo as mc


def _py(env, codigo, cwd):
    return subprocess.run([sys.executable, "-c", codigo], env=env, cwd=str(cwd), capture_output=True, text=True, timeout=60)


def _entorno(tmp_path):
    import os
    return mc.entorno_sin_red({k: v for k, v in os.environ.items() if k not in ("PYTHONPATH",)}, tmp_path)


def test_python_sin_red_corta_internet_pero_deja_el_loopback(tmp_path):
    env = _entorno(tmp_path)
    fuera = _py(env, "import socket\ntry:\n    socket.create_connection(('192.0.2.1', 80), timeout=2)\nexcept OSError as e:\n    print('BLOQUEADO', e)", tmp_path)
    assert "BLOQUEADO" in fuera.stdout and "sin red" in fuera.stdout, fuera.stderr
    dns = _py(env, "import socket\ntry:\n    socket.getaddrinfo('example.com', 80)\nexcept OSError as e:\n    print('DNS-BLOQUEADO')", tmp_path)
    assert "DNS-BLOQUEADO" in dns.stdout, dns.stderr
    udp = _py(env, "import socket\ns = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)\ntry:\n    s.sendto(b'x', ('192.0.2.1', 9))\nexcept OSError:\n    print('UDP-BLOQUEADO')", tmp_path)
    assert "UDP-BLOQUEADO" in udp.stdout, udp.stderr

    inversa = _py(env, "import socket\ntry:\n    socket.gethostbyaddr('8.8.8.8')\nexcept OSError:\n    print('INVERSA-BLOQUEADA')", tmp_path)
    assert "INVERSA-BLOQUEADA" in inversa.stdout, inversa.stderr
    servidor = socket.socket()
    servidor.bind(("127.0.0.1", 0))
    servidor.listen(1)
    try:
        dentro = _py(env, f"import socket\ns = socket.create_connection(('127.0.0.1', {servidor.getsockname()[1]}), timeout=5)\nprint('LOOPBACK-OK')", tmp_path)
        assert "LOOPBACK-OK" in dentro.stdout, dentro.stderr
    finally:
        servidor.close()


def _prep(tmp_path, con_venv):
    repo, contenedor = tmp_path / "repo", tmp_path / "cont"
    (repo / ".venv" / "Scripts").mkdir(parents=True)
    (contenedor / "proyecto").mkdir(parents=True)

    if con_venv:
        (repo / ".venv" / "Scripts" / "python.exe").write_text("")

    return SimpleNamespace(repo=repo, contenedor=contenedor, worktree=contenedor / "proyecto")


def _capturar(monkeypatch):
    llamadas = []
    monkeypatch.setattr(delegar, "entorno_delegado", lambda prep, extra, sesion=None: {"BASE": "1"})
    monkeypatch.setattr(delegar, "ejecutor_real", lambda cmd, cwd, env, tope: llamadas.append((cmd, env)) or (0, "1 passed"))
    return llamadas


def test_sin_venv_tambien_sin_red(tmp_path, monkeypatch):
    llamadas = _capturar(monkeypatch)
    salida = mc._correr_pytest(_prep(tmp_path, con_venv=False), 60)
    cmd, env = llamadas[0]
    assert cmd[0] == sys.executable and "AVISO" in salida and "no tiene .venv" in salida and "código de salida 0" in salida
    assert (tmp_path / "cont" / "sinred" / "sitecustomize.py").is_file() and env["PYTHONPATH"] == str(tmp_path / "cont" / "sinred")


def test_con_venv_tambien_sin_red(tmp_path, monkeypatch):
    llamadas = _capturar(monkeypatch)
    salida = mc._correr_pytest(_prep(tmp_path, con_venv=True), 60)
    cmd, env = llamadas[0]
    assert cmd[0].endswith("python.exe") and ".venv" in cmd[0] and "AVISO" not in salida
    assert "sinred" in env["PYTHONPATH"] and "*" not in env["NO_PROXY"] and env["HTTPS_PROXY"].endswith(":9")


def test_el_pythonpath_previo_se_conserva_y_el_proxy_muerto_no_se_anula(tmp_path):
    env = mc.entorno_sin_red({"PYTHONPATH": "C:/otro"}, tmp_path)
    assert env["PYTHONPATH"].endswith("C:/otro") and "sinred" in env["PYTHONPATH"]
    assert env["NO_PROXY"] == "localhost,127.0.0.1,::1"

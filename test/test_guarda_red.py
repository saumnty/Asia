"""La guarda de conftest.py: ninguna prueba toca el Ollama real ni internet sin la marca red_real."""
import socket
import subprocess

import conftest
import pytest


def intento(accion, error):
    with pytest.raises(error):
        accion()

    return conftest.take_network_attempts()


@pytest.mark.parametrize("destino", [("127.0.0.1", 11434), ("192.0.2.1", 80)])
def test_conectar_se_corta_y_queda_anotado(destino):
    with socket.socket() as sock:
        assert intento(lambda: sock.connect(destino), ConnectionRefusedError) == [f"{destino[0]}:{destino[1]}"]


def test_resolver_un_nombre_de_fuera_se_corta():
    assert intento(lambda: socket.getaddrinfo("ejemplo.invalid", 443), socket.gaierror) == ["nombre ejemplo.invalid"]


def test_lanzar_ollama_se_corta():
    assert intento(lambda: subprocess.run(["ollama", "ps"]), FileNotFoundError) == ["programa ollama ps"]


def test_otro_puerto_de_esta_maquina_se_puede():
    with socket.socket() as servidor, socket.socket() as cliente:
        servidor.bind(("127.0.0.1", 0))
        servidor.listen()
        cliente.connect(servidor.getsockname())

    assert conftest.take_network_attempts() == []

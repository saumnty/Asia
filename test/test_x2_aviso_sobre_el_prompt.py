"""Un aviso (recordatorio, /programar) que llega con el prompt abierto sale por encima y queda impreso."""
import threading
import time

import launcher


def test_sin_prompt_en_marcha_es_un_print_normal(capsys):
    lector = launcher.PromptReader(type("S", (), {"app": None})())
    lector.print_above("\n⏰ sacar la ropa")

    assert "sacar la ropa" in capsys.readouterr().out


def test_con_el_prompt_abierto_el_aviso_sale_por_run_in_terminal_y_el_prompt_sigue(capsys):
    from prompt_toolkit import PromptSession
    from prompt_toolkit.input import create_pipe_input
    from prompt_toolkit.output import DummyOutput

    with create_pipe_input() as entrada:
        sesion = PromptSession(input=entrada, output=DummyOutput())
        lector = launcher.PromptReader(sesion)
        resultado = []
        hilo = threading.Thread(target=lambda: resultado.append(lector("Tú: ")), daemon=True)
        hilo.start()

        for _ in range(100):                       # espera a que el prompt esté en marcha
            if sesion.app.is_running:
                break

            time.sleep(0.02)

        entrada.send_text("ho")
        lector.print_above("\n⏰ sacar la ropa")
        time.sleep(0.3)
        entrada.send_text("la\r")
        hilo.join(5)

    assert resultado == ["hola"]                    # lo escrito a medias sigue ahí y Enter lo cierra
    assert capsys.readouterr().out.count("sacar la ropa") == 1


def test_el_vigia_de_recordatorios_usa_la_impresion_del_prompt():
    class Lector:
        def print_above(self, texto):
            pass

    brain = type("B", (), {"reminder_tick": lambda self: [], "settings": {"asia_2_x": True}})()
    vigia = launcher.start_reminder_watcher(brain, Lector())

    try:
        assert vigia.show.__func__ is Lector.print_above
    finally:
        vigia.stop()

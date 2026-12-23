"""/deshacer: un archivo creado y luego cambiado vuelve de una vez a como estaba, sin «restaurar» y después «borrar»."""
from core.permissions import PermissionEngine
from core.permissions.undo import UndoJournal, write_file


def _montar(tmp_path):
    carpeta = tmp_path / "proyecto"
    carpeta.mkdir()
    diario = UndoJournal(folder=tmp_path / "undo", session="t")
    motor = PermissionEngine(folders=[carpeta])
    preguntas = []

    def ask(pedido, detalle=""):
        preguntas.append(pedido)
        return ("sí", "texto")

    return carpeta, diario, motor, ask, preguntas


def test_creado_y_cambiado_se_deshace_en_un_solo_paso(tmp_path):
    carpeta, diario, motor, ask, preguntas = _montar(tmp_path)
    saludo = carpeta / "saludo.py"
    write_file(motor, diario, saludo, "print('hola')\n", ask)
    write_file(motor, diario, saludo, "print('hola, mundo')\n", ask)
    antes = len(preguntas)

    salidas = diario.undo(motor, 1, ask)

    assert len(salidas) == 1 and salidas[0].hecho and not saludo.exists()      # directo al estado original, un solo paso
    assert len(preguntas) - antes <= 1
    assert diario.pending() == []
    assert diario.undo(motor, 1, ask) == []                                    # nada más que deshacer


def test_cambiado_dos_veces_vuelve_al_original_y_otro_archivo_cuenta_aparte(tmp_path):
    carpeta, diario, motor, ask, _ = _montar(tmp_path)
    a, b = carpeta / "a.py", carpeta / "b.py"
    a.write_text("original\n", encoding="utf-8")
    write_file(motor, diario, a, "uno\n", ask)
    write_file(motor, diario, a, "dos\n", ask)
    write_file(motor, diario, b, "nuevo\n", ask)

    salidas = diario.undo(motor, 2, ask)

    assert [s.hecho for s in salidas] == [True, True]
    assert a.read_text(encoding="utf-8") == "original\n" and not b.exists()


def test_si_el_archivo_cambio_despues_no_se_toca(tmp_path):
    carpeta, diario, motor, ask, _ = _montar(tmp_path)
    saludo = carpeta / "saludo.py"
    write_file(motor, diario, saludo, "uno\n", ask)
    write_file(motor, diario, saludo, "dos\n", ask)
    saludo.write_text("lo cambié yo\n", encoding="utf-8")

    salidas = diario.undo(motor, 1, ask)

    assert not salidas[0].hecho and saludo.read_text(encoding="utf-8") == "lo cambié yo\n"

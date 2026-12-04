"""La copia previa de un archivo sin cambios desde hace meses sobrevive a la limpieza."""
import os
import time

from core.permissions.undo import UndoJournal


def test_la_copia_de_un_archivo_viejo_no_se_purga(tmp_path):
    memoria = tmp_path / "memory.json"
    memoria.write_text('{"a": 1}', encoding="utf-8")
    hace_90_dias = time.time() - 90 * 86400
    os.utime(memoria, (hace_90_dias, hace_90_dias))
    diario = UndoJournal(folder=tmp_path / "deshacer")

    assert diario.snapshot("0123456789ab", memoria)

    assert diario.purge() == 0
    assert (diario.copies / "0123456789ab").read_text(encoding="utf-8") == '{"a": 1}'

"""Lote b1 · punto 8 (menores): /opciones lista los de 2.x, «/aprender comfirmar» sugiere «confirmar», avisos.py apunta a PRUEBAS_2_1.md
y se entiende, el resumen de sesión no dice que creó archivos que no existen y /laboratorio apk detecta Flutter y lista las .so."""
import re
from pathlib import Path
from types import SimpleNamespace

from core import ayuda_2x, paths, reflection
from core.aprendizaje.comandos import ComandosAprendizaje
from core.x2 import avisos
from core.x2.lab import apk, informe
from lab_fixtures import construir_apk


def test_opciones_con_2x_lista_debate_bots_animo_maestro_y_proveedores():
    texto = ayuda_2x.opciones_2x()

    for comando in ("/debate", "/bots", "/animo", "/maestro", "/proveedores", "/laboratorio binario"):
        assert re.search(rf"^  {re.escape(comando)}  ", texto, re.MULTILINE), comando

    assert "ej.: /debate" in texto and texto.startswith("\nAsia 2.x")


def test_brain_agrega_los_de_2x_a_opciones_solo_con_el_flag():
    from test_ayuda_2x import brain

    con, sin = brain(asia_2_x=True).process("/opciones"), brain(asia_2_x=False).process("/opciones")
    assert "/debate" in con and "/bots" in con and "/animo" in con
    assert "/debate" not in sin and "Asia 2.x" not in sin


class Aprendiz:
    def poner_confirmar(self, valor):
        return "ok"

    def auto(self, valor):
        return "auto"


def test_aprender_comfirmar_sugiere_confirmar():
    comandos = ComandosAprendizaje(None, Aprendiz())
    texto = comandos.handle("/aprender comfirmar on")
    assert texto.startswith("¿Quisiste decir «/aprender confirmar»?") and "Uso: /aprender auto on|off" in texto
    assert comandos.handle("/aprender confirmar on") == "ok"
    assert not comandos.handle("/aprender zzzz").startswith("¿Quisiste")


def test_el_aviso_de_sin_searxng_apunta_al_documento_nuevo_y_el_horario_se_entiende():
    assert "PRUEBAS_SEMANA" not in avisos.SIN_SEARXNG
    ruta = re.search(r"docs/planes/\S+\.md", avisos.SIN_SEARXNG)[0]
    assert (paths.PROJECT_ROOT / ruta).exists() and "1.F" in avisos.SIN_SEARXNG
    vigia = SimpleNamespace(repetir="diario", hora=9, consulta="batallas", ciudad="Ciudad de México")
    texto = avisos.propuesta_texto(vigia)
    assert "sin horario" not in texto and "Solo busco y aviso entre las 6:00 y las 24:00" in texto


class Log:
    def __init__(self, turnos):
        self.turns = turnos

    def __len__(self):
        return len(self.turns)


def _log(*turnos):
    return Log([{"accion": a, "texto": t, "respuesta": r} for a, t, r in turnos])


def test_un_resumen_que_dice_que_creo_yaml_sin_archivos_se_descarta():
    chat = _log(("chat", "crea un YAML con 2 claves", "Aquí tienes:\n```yaml\na: 1\nb: 2\n```"))
    assert reflection.claims_unmade_files("El usuario pidió un YAML y Asia creó dos archivos YAML.", chat)
    assert reflection.claims_unmade_files("Asia guardó el archivo de configuración.", chat)
    assert not reflection.claims_unmade_files("El usuario pidió un YAML y Asia lo mostró en el chat.", chat)


def test_si_de_verdad_se_creo_el_resumen_puede_decirlo():
    hecho = _log(("chat", "crea un excel", "Listo: creé frutas.xlsx en data\\documentos."))
    assert not reflection.claims_unmade_files("Asia creó un archivo Excel.", hecho)
    assert not reflection.claims_unmade_files("Asia creó un archivo.", _log(("create_file", "crea a.txt", "ok")))


def test_el_resumen_con_un_archivo_inexistente_no_se_guarda(tmp_path, monkeypatch):
    guardados = []
    monkeypatch.setattr(reflection, "save_summary", lambda *a: guardados.append(a))
    log = _log(("chat", "crea un YAML con 2 claves", "Aquí tienes el YAML en el chat."))
    resumidor = reflection.SessionSummarizer(log, model=lambda m: "El usuario pidió YAML y Asia creó dos archivos YAML.", idle=0)
    resumidor.wait_for_quiet = lambda stopped: True
    resumidor.update(SimpleNamespace(is_set=lambda: False), 1, [{"role": "user", "content": "crea un YAML con 2 claves YAML archivos"}])
    assert not guardados and resumidor.failed == 1


def test_el_prompt_del_resumen_distingue_mostrar_en_el_chat_de_crear_un_archivo():
    from core import prompts

    assert "NO es un archivo creado" in prompts.session_summary("x")


def test_apk_de_flutter_se_detecta_y_se_listan_las_so(tmp_path):
    ruta = construir_apk(tmp_path / "f.apk", extra={"lib/arm64-v8a/libflutter.so": b"x", "lib/arm64-v8a/libapp.so": b"y",
                                                    "assets/flutter_assets/AssetManifest.json": b"{}"})
    a = apk.analizar_archivo(ruta)
    assert a.datos["flutter"] is True and a.datos["librerias_nativas"] == ["lib/arm64-v8a/libapp.so", "lib/arm64-v8a/libflutter.so"]
    assert any("libapp.so" in n for n in a.no_visto)
    md = informe.texto_informe(a)
    assert "Framework: **Flutter**" in md and "## Librerías nativas (.so): 2" in md and "libflutter.so" in md


def test_apk_normal_no_es_flutter(tmp_path):
    a = apk.analizar_archivo(construir_apk(tmp_path / "n.apk", extra={"lib/x86/libotra.so": b"z"}))
    assert a.datos["flutter"] is False
    md = informe.texto_informe(a)
    assert "Flutter" not in md and "libotra.so" in md

"""Registro de diagnóstico de la voz (--timing): tiempos por etapa, sin contenido y sin cambiar el comportamiento."""
import json
import time

import numpy as np

from core.timing import ModelCall, Timings
from core.voice import diagnostico
from core.voice.reading import Reading

SECRETO = "TEXTO-SECRETO-QUE-NO-DEBE-SALIR"


class Altavoz:
    def play(self, audio, rate):
        time.sleep(0.01)

    def stop(self):
        pass


class Voz:
    def synthesize(self, text):
        time.sleep(0.005)
        return np.zeros(100, dtype="float32"), 22050


def lee(texto, on_done=None):
    reading = Reading(Voz(), Altavoz())
    reading.on_done = on_done
    reading.feed(texto)
    reading.finish(texto)
    assert reading.wait(timeout=10)
    return reading


def test_el_registro_lleva_las_cuatro_etapas_y_conteos(tmp_path):
    reading = lee(f"Primera frase {SECRETO}. Segunda frase. Tercera frase.")
    timings = Timings()
    timings.calls.append(ModelCall("ollama", "m", seconds=1.5))
    ruta = tmp_path / "logs" / "voz.jsonl"

    assert diagnostico.anota(timings, reading, "lectura", ruta=ruta)
    datos = json.loads(ruta.read_text(encoding="utf-8"))

    assert set(datos["etapas"]) >= {"generacion_s", "troceo_s", "sintesis_s", "reproduccion_s"}
    assert datos["etapas"]["generacion_s"] == 1.5
    assert datos["etapas"]["sintesis_s"] > 0 and datos["etapas"]["reproduccion_s"] > 0
    assert datos["conteos"]["tramos_a_voz"] == datos["conteos"]["tramos_sintetizados"] == datos["conteos"]["tramos_reproducidos"] >= 1
    assert datos["estado"]["terminada"] is True and datos["estado"]["error"] is None


def test_el_registro_no_lleva_el_texto(tmp_path):
    reading = lee(f"Dime {SECRETO} ahora. Gracias.")
    ruta = tmp_path / "voz.jsonl"
    diagnostico.anota(Timings(), reading, "turno", ruta=ruta)

    assert SECRETO not in ruta.read_text(encoding="utf-8")


def test_un_fallo_de_la_voz_solo_deja_el_nombre_de_la_clase(tmp_path):
    class VozRota:
        def synthesize(self, text):
            raise RuntimeError(f"no pude con {SECRETO}")

    reading = Reading(VozRota(), Altavoz())
    reading.feed("Una frase. ")
    reading.finish("Una frase.")
    reading.wait(timeout=10)
    ruta = tmp_path / "voz.jsonl"
    diagnostico.anota(Timings(), reading, "lectura", ruta=ruta)
    texto = ruta.read_text(encoding="utf-8")

    assert SECRETO not in texto and json.loads(texto)["estado"]["error"] == "RuntimeError"


def test_on_done_se_llama_al_terminar_la_lectura():
    llamadas = []
    lee("Una frase. Otra frase.", on_done=lambda: llamadas.append(1))

    assert llamadas == [1]


def test_un_on_done_que_falla_no_rompe_la_lectura():
    def mal():
        raise RuntimeError("x")

    reading = lee("Una frase.", on_done=mal)
    assert reading.done.is_set() and reading.error is None


def test_si_no_se_puede_escribir_no_lanza(tmp_path):
    bloqueo = tmp_path / "archivo"
    bloqueo.write_text("x")
    reading = lee("Una frase.")

    assert diagnostico.anota(Timings(), reading, "turno", ruta=bloqueo / "dentro" / "voz.jsonl") is False


def test_sin_medicion_no_se_escribe_nada(tmp_path, monkeypatch):
    """El launcher solo engancha on_done con --timing: una Reading normal no tiene gancho ni escribe."""
    monkeypatch.setattr(diagnostico, "LOGS_DIR", tmp_path)
    reading = lee("Una frase.")

    assert reading.on_done is None and not list(tmp_path.iterdir())


def test_el_comportamiento_de_la_voz_no_cambia():
    reading = lee("Primera. Segunda. Tercera.")

    assert reading.spoken == ["Primera.", "Segunda.", "Tercera."]


# --- En el launcher (usa los ayudantes de test_voice_reading) ----------------------------------

def _corre(monkeypatch, tmp_path, medir):
    import test_voice_reading as base

    monkeypatch.setattr(diagnostico, "LOGS_DIR", tmp_path)
    voice, _ = base.session([])
    voice._speaker = speaker = base.BlockingSpeaker(blocking=False)
    ajustes = {"show_timing": True} if medir else {}
    brain = base.voice_brain(["Un grafo tiene dos lados. ", "Las aristas cruzan. ", "Fin."], speaker, **ajustes)
    base.launcher.interactive_mode(brain, read=base.patient(["qué es un grafo", "salir"], voice), voice=voice)
    return tmp_path / diagnostico.ARCHIVO


def test_con_timing_el_launcher_anota_el_diagnostico(monkeypatch, tmp_path):
    ruta = _corre(monkeypatch, tmp_path, medir=True)
    deadline = time.time() + 5

    while time.time() < deadline and not (ruta.exists() and '"lectura"' in ruta.read_text(encoding="utf-8")):
        time.sleep(0.05)

    lineas = [json.loads(l) for l in ruta.read_text(encoding="utf-8").splitlines()]
    assert any(l["momento"] == "lectura" for l in lineas)
    assert "grafo" not in ruta.read_text(encoding="utf-8")


def test_sin_timing_el_launcher_no_escribe_diagnostico(monkeypatch, tmp_path):
    ruta = _corre(monkeypatch, tmp_path, medir=False)
    time.sleep(0.3)

    assert not ruta.exists()


def test_la_etapa_intencion_se_desglosa():
    timings = Timings()
    timings.intent, timings.intent_request, timings.intent_unload, timings.restore_wait = 10.0, 9.0, 0.5, 2.0
    timings.intent_call = ModelCall("ollama", "m", load=4.0, prompt_eval=3.0, eval=1.0)

    etapas = diagnostico.intencion(timings)

    assert etapas == {"intencion_s": 10.0, "intencion_ollama_s": 9.0, "intencion_descarga_otros_s": 0.5,
                      "intencion_carga_s": 4.0, "intencion_clasificacion_s": 4.0, "intencion_espera_s": 2.0,
                      "espera_restauracion_s": 2.0}


def test_sin_llamada_al_modelo_el_desglose_queda_vacio():
    assert set(diagnostico.intencion(Timings()).values()) == {None}
    assert set(diagnostico.intencion(None).values()) == {None}


def test_el_intent_engine_anota_la_llamada_y_la_descarga(monkeypatch):
    from core import intent_engine, timing

    class Cliente:
        def chat(self, **kwargs):
            time.sleep(0.02)
            return {"message": {"content": '{"action": "chat", "params": {}}'}, "load_duration": 1_000_000,
                    "prompt_eval_duration": 2_000_000, "eval_duration": 3_000_000, "model": "m"}

    monkeypatch.setattr(intent_engine, "unload_others", lambda *args, **kwargs: time.sleep(0.02))
    monkeypatch.setattr(intent_engine, "think_kwargs", lambda *args: {})
    engine = intent_engine.IntentEngine()
    engine.client = Cliente()

    with timing.measure_request() as timings:
        with timing.intent_stage():
            engine.detect("hola")

    etapas = diagnostico.intencion(timings)
    assert etapas["intencion_ollama_s"] >= 0.015 and etapas["intencion_descarga_otros_s"] >= 0.015
    assert etapas["intencion_carga_s"] == 0.001 and etapas["intencion_clasificacion_s"] == 0.005

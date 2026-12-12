"""2.x: normalización para la voz (asia_2_x). Texto a texto, sin audio."""
import pytest

from core.voice.speakable import to_speakable


def di(texto):
    return to_speakable(texto, note=False, normalizar=True)


@pytest.mark.parametrize("texto, esperado", [
    ("Subió 50% hoy", "Subió 50 porciento hoy."),
    ("Están a 20 °C", "Están a 20 grados centígrados."),
    ("Gira 1° más", "Gira 1 grado más."),
    ("Faltan 5 km y 1 h", "Faltan 5 kilómetros y 1 hora."),
    ("Pesa 2,5 kg", "Pesa 2,5 kilos."),
    ("Tarda 300 ms", "Tarda 300 milisegundos."),
    ("Ocupa 512 MB", "Ocupa 512 megas."),
    ("Nos vemos 18:30", "Nos vemos 18 y 30."),
    ("A las 07:00", "A las 7 en punto."),
    ("Cuesta $1,200.50", "Cuesta 1200.50 pesos."),
    ("Tope de 5 USD", "Tope de 5 dólares."),
    ("El 1er intento y la 2.ª vez", "El primer intento y la segunda vez."),
    ("Abre el PDF", "Abre el pe de efe."),
])
def test_se_dice_con_palabras(texto, esperado):
    assert di(texto) == esperado


@pytest.mark.parametrize("texto", [
    "Formato 16:9", "El siglo XV", "Tengo 3 manzanas", "La versión 3.12 salió", "Usa la opción 2 y sigue",
])
def test_lo_que_no_es_una_medida_se_queda(texto):
    assert di(texto) == to_speakable(texto, note=False)


def test_lo_que_ya_estaba_resuelto_no_cambia():
    for texto in ("Va a 80 km/h", "Son 3/4 del total", "Abierto 24/7", "Tiene 16 GB de RAM"):
        assert di(texto) == to_speakable(texto, note=False)


def test_sin_el_flag_nada_cambia():
    assert to_speakable("Subió 50% a las 18:30", note=False) == "Subió 50% a las 18:30."


@pytest.mark.parametrize("encendido, esperado", [(True, "50 porciento."), (False, "50%.")])
def test_la_sesion_de_voz_lo_usa_solo_con_asia_2_x(encendido, esperado):
    from core.voice.reading import Reading
    from test_voice_input import FakeSpeaker, FakeTTS

    lectura = Reading(FakeTTS(), FakeSpeaker(), normalizar=encendido)
    lectura.finish("50%")
    lectura.wait(5)

    assert lectura.spoken == [esperado]


def test_una_racha_larga_de_cifras_no_congela_la_lectura():
    import time

    inicio = time.perf_counter()
    di("1" * 20000 + " y " + "1," * 5000)

    assert time.perf_counter() - inicio < 3


@pytest.mark.parametrize("texto, esperado", [
    ("Vive en el 5º piso", "Vive en el quinto piso."),
    ("Va en 5º semestre", "Va en quinto semestre."),
    ("Estamos a 5º", "Estamos a 5 grados."),
    ("Hace 8º afuera", "Hace 8 grados afuera."),
    ("Quedó a -5º", "Quedó a -5 grados."),
    ("Marca 3º bajo cero", "Marca 3 grados bajo cero."),
    ("Gira 45º a la izquierda", "Gira 45 grados a la izquierda."),
    ("Un ángulo de 1º", "Un ángulo de 1 grado."),
])
def test_5o_es_quinto_solo_cuando_es_ordinal(texto, esperado):
    assert di(texto) == esperado


@pytest.mark.parametrize("texto, esperado", [
    ("Lee Juan 3:16", "Lee Juan 3, 16."),
    ("En 1 Corintios 13:4-7 dice", "En 1 Corintios 13, 4 al 7 dice."),
    ("Salmo 23:1", "Salmo 23, 1."),
    ("Juan llega 3:16", "Juan llega 3 y 16."),
    ("Marcos, 18:30", "Marcos, 18 y 30."),
    ("Avísale a Pedro 18:05", "Avísale a Pedro 18 y 5."),
])
def test_una_cita_biblica_no_es_una_hora(texto, esperado):
    assert di(texto) == esperado


@pytest.mark.parametrize("texto, esperado", [
    ("Cuesta MX$5", "Cuesta 5 pesos."),
    ("Son MXN$ 1,200 hoy", "Son 1200 pesos hoy."),
    ("Paga MX$1", "Paga 1 peso."),
    ("Paga MX$5 MXN", "Paga 5 pesos."),
])
def test_mx_pesos(texto, esperado):
    assert di(texto) == esperado


@pytest.mark.parametrize("escrito, dicho", [
    ("Son 1,200 pasos.", "Son 1200 pasos."),
    ("Hay 12,500,000 filas.", "Hay 12500000 filas."),
    ("Vale 1,200.50 hoy.", "Vale 1200.50 hoy."),
    ("Pesa 0,125 gramos y 3,5 más.", "Pesa 0,125 gramos y 3,5 más."),
    ("Los puntos 1,2 y 3.", "Los puntos 1,2 y 3."),
])
@pytest.mark.parametrize("normalizar", [False, True])
def test_la_coma_de_millares_no_se_lee_como_coma(escrito, dicho, normalizar):
    assert to_speakable(escrito, note=False, normalizar=normalizar) == dicho


@pytest.mark.parametrize("escrito", ["El cincuenta por ciento.", "El cincuenta Por Ciento."])
def test_por_ciento_se_dice_de_corrido(escrito):
    # Con tu voz, "por ciento" separado se cortaba ("cincuenta p... ciento").
    assert to_speakable(escrito, note=False) == "El cincuenta porciento."


def test_el_porcentaje_se_expande_antes_de_separar_frases():
    from core.voice.reading import SentenceSplitter
    from core.voice.normalizar import porcentajes

    # El «%» llega en otro trozo, o tras un espacio donde se corta: nunca queda suelto.
    splitter = SentenceSplitter(porcentajes)
    partes = splitter.feed("Subió 50") + splitter.feed("%") + splitter.feed(" hoy. Y el 20 %") + splitter.feed(" más. ")
    assert "".join(partes) == "Subió 50 por ciento hoy. Y el 20 por ciento más."
    assert "%" not in "".join(partes) + splitter.flush()


def test_sin_normalizar_el_troceador_no_toca_el_porcentaje():
    from core.voice.reading import SentenceSplitter

    splitter = SentenceSplitter()
    assert "".join(splitter.feed("Subió 50% hoy. ")) == "Subió 50% hoy."


def test_reading_dice_porciento_de_corrido_con_el_flag():
    import numpy as np
    from core.voice.reading import Reading

    dicho = []

    class Voz:
        def synthesize(self, text):
            dicho.append(text)
            return np.zeros(10, dtype="float32"), 22050

    class Altavoz:
        def play(self, audio, rate):
            pass

        def stop(self):
            pass

    for normalizar in (True, False):
        dicho.clear()
        reading = Reading(Voz(), Altavoz(), normalizar=normalizar)

        for trozo in ("Subió 50", "%", " y ya."):
            reading.feed(trozo)

        reading.finish()
        reading.wait(5)
        assert " ".join(dicho) == ("Subió 50 porciento y ya." if normalizar else "Subió 50% y ya.")

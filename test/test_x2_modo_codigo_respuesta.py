"""La respuesta de Claude no se corta a media frase: entera si cabe; si no, en un final de frase y con aviso."""
from core.x2 import modo_codigo as mc


def test_una_respuesta_larga_pero_razonable_sale_entera():
    texto = "Hice el arreglo. " * 100                 # ~1700 caracteres: antes se cortaba a los 600
    assert mc.recortar_respuesta(texto) == texto.strip()


def test_una_respuesta_enorme_se_corta_en_final_de_frase_y_avisa():
    frases = [f"Frase número {i} con algo de texto." for i in range(400)]
    texto = " ".join(frases)
    salida = mc.recortar_respuesta(texto, tope=1000)
    cuerpo, _, aviso = salida.partition("\n… (recortado")
    assert cuerpo.endswith(".") and aviso and f"de {len(texto)} caracteres" in aviso and "no se guarda" in aviso
    assert cuerpo in texto and len(cuerpo) <= 1000


def test_sin_final_de_frase_corta_en_espacio_no_a_media_palabra():
    texto = "palabra " * 500
    salida = mc.recortar_respuesta(texto, tope=100)
    assert salida.split("\n")[0].endswith("palabra") and "recortado" in salida


def test_una_respuesta_corta_no_lleva_aviso():
    assert mc.recortar_respuesta("Listo.") == "Listo." and mc.recortar_respuesta("") == ""

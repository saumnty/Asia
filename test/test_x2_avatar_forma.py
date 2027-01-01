"""La forma de la boxer (pura, sin Blender): piezas, esqueleto, pesos y colores de las fotos."""
import pytest

from core.x2.avatar import boxer_forma as f


def claro(rgb):
    return sum(rgb) / 3


def test_hex_a_rgba():
    assert f.hex_a_rgba("#FFFFFF") == (1.0, 1.0, 1.0, 1.0)
    assert f.hex_a_rgba("000000")[:3] == (0.0, 0.0, 0.0)
    r, g, b, a = f.hex_a_rgba("#808080")
    assert r == g == b and 0.2 < r < 0.25 and a == 1.0   # sRGB 50 % es ~0.216 lineal

    with pytest.raises(ValueError):
        f.hex_a_rgba("#FFF")


def test_medidas_relativas_al_largo_sin_cambiar_los_parametros():
    antes = dict(f.PARAMETROS)
    m = f.medidas({"largo_cuerpo_m": 1.0})

    assert m["alto"] == pytest.approx(0.70) and m["cola"] == pytest.approx(0.45) and m["hocico"] == pytest.approx(0.10)
    assert f.medidas({"largo_cuerpo_m": 2.0})["cabeza"] == pytest.approx(0.60)
    assert f.PARAMETROS == antes

    with pytest.raises(ValueError):
        f.medidas({"largo_cuerpo_m": 0})


def test_esqueleto_con_los_padres_antes_y_un_hueso_para_cada_forma():
    vistos = set()

    for nombre, padre, cabeza, cola in f.huesos():
        assert padre is None or padre in vistos
        assert cabeza != cola
        vistos.add(nombre)

    assert {"mandibula", "cabeza", "oreja_d", "oreja_i", "parpado_d", "cola_3", "pata_tra_i_pie"} <= vistos

    for lista in f.formas().values():
        assert {pieza["hueso"] for pieza in lista} <= vistos


def test_la_cola_es_mas_larga_con_el_parametro():
    assert f.cadena_cola({"largo_cola": 0.8})[-1][1] < f.cadena_cola({"largo_cola": 0.2})[-1][1]


def test_los_pesos_suman_uno_y_una_pata_no_arrastra_a_la_otra():
    cuerpo = f.formas()["cuerpo"]
    derecha = next(c for c in cuerpo if c["hueso"] == "pata_del_d_inf")
    medio = tuple((a + b) / 2 for a, b in zip(derecha["a"], derecha["b"]))
    pesos = dict(f.pesos(medio, cuerpo))

    assert sum(pesos.values()) == pytest.approx(1.0) and len(pesos) <= 4
    assert max(pesos, key=pesos.get) == "pata_del_d_inf" and not [h for h in pesos if "_i_" in h]


def test_cara_y_manchas_como_en_las_fotos():
    frente = f.color(f.a_mundo((0.0, 0.69, 1.0)), "cuerpo")
    hocico = f.color(f.a_mundo((0.03, 0.745, 0.87)), "cuerpo")
    lomo = f.color((0.05, -0.10, 0.70), "cuerpo")
    pecho = f.color((0.0, 0.53, 0.50), "cuerpo")
    dedos = f.color((0.16, 0.37, 0.03), "cuerpo")
    caña = f.color((0.16, 0.34, 0.20), "cuerpo")

    assert claro(hocico) < claro(frente)                                  # máscara
    assert min(pecho) > 0.7 and min(dedos) > 0.7                          # blanco
    assert claro(caña) < 0.6 and lomo[0] > lomo[1] > lomo[2]              # leonado rojizo


def test_el_menton_tiene_canas():
    muestras = [f.color(f.a_mundo((x / 200, 0.74, 0.800)), "mandibula") for x in range(-8, 9)]

    assert max(claro(c) for c in muestras) > 0.35


def test_la_cara_se_coloca_y_se_deshace():
    punto = (0.05, 0.70, 0.90)

    assert f.a_cabeza(f.a_mundo(punto)) == pytest.approx(punto)

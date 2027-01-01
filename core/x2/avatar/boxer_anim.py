"""Las animaciones de la boxer como datos (sin Blender): boxer_blender.py las convierte en acciones y salen en el glTF.

Giros en GRADOS sobre los ejes del mundo (x = cabeceo: + levanta el hocico y adelanta una pata; y = ladeo;
z = giro a los lados; la perra mira a +y) y desplazamientos en «largos de cuerpo». A 30 cuadros por segundo.
"""
import math

FPS = 30
CERO = (0.0, 0.0, 0.0)


def _muestrear(duracion, funcion, paso=2):
    """{hueso: [(cuadro, giro, desplazamiento)]} evaluando funcion(fase 0..1) cada `paso` cuadros."""
    cuadros = sorted({*range(0, duracion + 1, paso), duracion})
    pistas = {}

    for cuadro in cuadros:
        for hueso, valor in funcion(cuadro / duracion).items():
            giro, mover = valor if isinstance(valor[0], tuple) else (valor, CERO)
            pistas.setdefault(hueso, []).append((cuadro, giro, mover))

    return pistas


def _onda(fase, veces=1.0, desfase=0.0):
    return math.sin(2 * math.pi * (fase * veces + desfase))


def _golpe(fase, centro, ancho):
    """1 en `centro`, 0 a `ancho` de distancia: un parpadeo, un coletazo."""
    d = abs(fase - centro)
    return max(0.0, 1.0 - d / ancho)


def _parpadeo(cierre):
    giro = (-66.0 * cierre, 0.0, 0.0)
    return {"parpado_d": giro, "parpado_i": giro}


def _cola(fase, veces, grados, alto=0.0):
    return {f"cola_{i}": (alto if i == 1 else 0.0, 0.0, grados * _onda(fase, veces, -0.08 * i)) for i in (1, 2, 3)}


def reposo(f):
    respira = _onda(f, 2)
    return {
        "pecho": ((0.6 * respira, 0.0, 0.0), (0.0, 0.0, 0.004 * respira)),
        "cuello": (1.2 * _onda(f, 1, 0.1), 0.0, 2.5 * _onda(f, 1)),
        "cabeza": (1.5 * _onda(f, 2, 0.3), 2.0 * _onda(f, 1, 0.25), 3.5 * _onda(f, 1, 0.05)),
        "mandibula": (-1.2 * max(0.0, respira), 0.0, 0.0),
        "oreja_d": (0.0, 2.0 * _onda(f, 2, 0.4), 0.0),
        "oreja_i": (0.0, -2.0 * _onda(f, 2, 0.4), 0.0),
        **_parpadeo(max(_golpe(f, 0.32, 0.035), _golpe(f, 0.78, 0.035))),
        **_cola(f, 2, 7.0),
    }


def escuchar(f):
    """Cabeza inclinada y orejas atentas."""
    return {
        "pecho": ((0.4 * _onda(f, 2), 0.0, 0.0), CERO),
        "cuello": (4.0, 7.0, 0.0),
        "cabeza": (3.0 + 1.5 * _onda(f, 1), 19.0 + 3.0 * _onda(f, 1, 0.25), 4.0 * _onda(f, 1)),
        "oreja_d": (6.0, -16.0 + 3.0 * _onda(f, 3), 10.0),
        "oreja_i": (6.0, 12.0 - 3.0 * _onda(f, 3), -10.0),
        **_parpadeo(_golpe(f, 0.6, 0.06)),
        **_cola(f, 3, 12.0),
    }


def correr(f):
    """Un galope en el sitio: patas delanteras y traseras alternadas, cuerpo que bota y orejas al aire."""
    pistas = {}

    for nombre, desfase in (("pata_del_d", 0.0), ("pata_del_i", 0.10), ("pata_tra_d", 0.52), ("pata_tra_i", 0.62)):
        vaiven = _onda(f, 1, desfase)
        recoge = max(0.0, _onda(f, 1, desfase + 0.25))
        delantera = "del" in nombre
        pistas[f"{nombre}_sup"] = (38.0 * vaiven, 0.0, 0.0)
        pistas[f"{nombre}_inf"] = ((-70.0 if delantera else 45.0) * recoge, 0.0, 0.0)
        pistas[f"{nombre}_pie"] = ((-35.0 if delantera else -25.0) * recoge, 0.0, 0.0)

    bote = abs(_onda(f, 1, 0.15))
    pistas.update({
        "raiz": (CERO, (0.0, 0.0, 0.065 * bote)),
        "cadera": ((5.0 * _onda(f, 1, 0.35), 0.0, 0.0), CERO),
        "pecho": ((-6.0 * _onda(f, 1, 0.35), 0.0, 0.0), CERO),
        "cuello": (-7.0 + 5.0 * _onda(f, 1, 0.3), 0.0, 0.0),
        "cabeza": (6.0 - 4.0 * _onda(f, 1, 0.2), 0.0, 0.0),
        "mandibula": (-11.0 - 3.0 * bote, 0.0, 0.0),
        "oreja_d": (0.0, -28.0 * bote - 6.0, 0.0),
        "oreja_i": (0.0, 28.0 * bote + 6.0, 0.0),
        **_cola(f, 1, 9.0, alto=-28.0),
    })
    return pistas


def saltar(f):
    """Se agacha, salta, encoge las patas, cae y se asienta."""
    agacha = _golpe(f, 0.18, 0.18) + 0.7 * _golpe(f, 0.76, 0.14)
    vuelo = max(0.0, 1.0 - ((f - 0.48) / 0.24) ** 2)
    pistas = {
        "raiz": (CERO, (0.0, 0.0, 0.34 * vuelo - 0.075 * agacha)),
        "cadera": ((10.0 * _golpe(f, 0.32, 0.14) - 8.0 * _golpe(f, 0.66, 0.14), 0.0, 0.0), CERO),
        "cuello": (14.0 * vuelo - 12.0 * agacha, 0.0, 0.0),
        "cabeza": (6.0 * vuelo, 0.0, 0.0),
        "mandibula": (-16.0 * vuelo, 0.0, 0.0),
        "oreja_d": (0.0, -34.0 * _golpe(f, 0.62, 0.22), 0.0),
        "oreja_i": (0.0, 34.0 * _golpe(f, 0.62, 0.22), 0.0),
        **_parpadeo(_golpe(f, 0.76, 0.08)),
        **_cola(f, 2, 14.0, alto=-30.0 * vuelo),
    }

    for nombre in ("pata_del_d", "pata_del_i"):
        pistas[f"{nombre}_sup"] = (24.0 * agacha + 48.0 * vuelo, 0.0, 0.0)
        pistas[f"{nombre}_inf"] = (-46.0 * agacha - 88.0 * vuelo, 0.0, 0.0)
        pistas[f"{nombre}_pie"] = (22.0 * agacha - 30.0 * vuelo, 0.0, 0.0)

    for nombre in ("pata_tra_d", "pata_tra_i"):
        pistas[f"{nombre}_sup"] = (30.0 * agacha - 45.0 * vuelo, 0.0, 0.0)
        pistas[f"{nombre}_inf"] = (-52.0 * agacha + 30.0 * vuelo, 0.0, 0.0)
        pistas[f"{nombre}_pie"] = (24.0 * agacha - 20.0 * vuelo, 0.0, 0.0)

    return pistas


def hablar(f):
    """Boca y cabeza a sílabas. En la app la boca la manda el volumen de la voz; esto es para video y sin audio."""
    silaba = abs(_onda(f, 4.5)) * (0.55 + 0.45 * abs(_onda(f, 1.5, 0.2)))
    return {
        "mandibula": (-24.0 * silaba, 0.0, 0.0),
        "cabeza": (3.5 * silaba - 1.0 + 2.5 * _onda(f, 2), 4.0 * _onda(f, 1), 5.0 * _onda(f, 1, 0.3)),
        "cuello": (1.5 * _onda(f, 2, 0.2), 0.0, 2.0 * _onda(f, 1, 0.3)),
        "oreja_d": (0.0, -4.0 * silaba, 0.0),
        "oreja_i": (0.0, 4.0 * silaba, 0.0),
        **_parpadeo(_golpe(f, 0.55, 0.05)),
        **_cola(f, 3, 8.0),
    }


# nombre del clip: (función, cuadros, cada cuántos se guarda una clave)
CLIPS = {"reposo": (reposo, 150, 3), "escuchar": (escuchar, 90, 3), "correr": (correr, 18, 1),
         "saltar": (saltar, 40, 1), "hablar": (hablar, 90, 2)}


def clip(nombre):
    funcion, duracion, paso = CLIPS[nombre]
    return duracion, _muestrear(duracion, funcion, paso)

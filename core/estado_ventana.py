"""Estado y onda de la ventanita (2.x, flag asia_2_x): una línea con lo que Asia está haciendo y un nivel de audio.

Solo texto fijo: el estado sale de una lista y la onda son bloques de barra; nunca lo escrito, oído ni respondido.
"""
BLOQUES = "▁▂▃▄▅▆▇█"
ANCHO = 24
ESTADOS = {"libre": "Lista", "pensando": "Pensando…", "escuchando": "Escuchando la reunión…"}
ESCALA = 0.1        # la amplitud (RMS, float32 de −1 a 1) que cuenta como nivel máximo; la voz suele quedar por debajo


def nivel_de(tramo) -> float:
    """El nivel de un tramo de audio float32, de 0 a 1 (raíz de la media de cuadrados contra ESCALA); 0 si no se puede."""
    try:
        valores = [float(v) for v in tramo]
    except (TypeError, ValueError):
        return 0.0

    if not valores:
        return 0.0

    rms = (sum(v * v for v in valores) / len(valores)) ** 0.5

    return 0.0 if rms != rms else min(rms / ESCALA, 1.0)


def onda(niveles, ancho: int = ANCHO) -> str:
    """Los últimos `ancho` niveles (0 a 1) como bloques; los que faltan a la izquierda, el más bajo."""
    ultimos = list(niveles or [])[-ancho:]
    bloques = []

    for nivel in ultimos:
        try:
            valor = min(max(float(nivel), 0.0), 1.0)
        except (TypeError, ValueError):
            valor = 0.0

        bloques.append(BLOQUES[round(valor * (len(BLOQUES) - 1))] if valor == valor else BLOQUES[0])

    return BLOQUES[0] * (ancho - len(bloques)) + "".join(bloques)


def linea(estado: str, niveles=()) -> dict:
    """El evento para la ventana: {"type": "estado", "texto", "onda"}. Un estado que no está en la lista es «libre»."""
    clave = estado if estado in ESTADOS else "libre"
    return {"type": "estado", "texto": ESTADOS[clave], "onda": onda(niveles if clave == "escuchando" else ())}

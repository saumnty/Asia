"""La forma, los colores y el esqueleto de la boxer de Asia, sin Blender: datos y cuentas puras que boxer_blender.py usa.

Medidas en «largos de cuerpo» (pecho a grupa = 1.0, docs/avatar/REFERENCIA_BOXER.md); `largo_cuerpo_m` las pasa a metros.
Ejes: x = ancho (x > 0 es la derecha DE LA PERRA), y = hacia su frente, z = arriba; el suelo es z = 0.
"""
import math

# ── PARAMETROS ──────────────────────────────────────────────────────────────────────────────────────────────────
PARAMETROS = {
    "largo_cuerpo_m": 0.70,   # pecho a grupa en metros: el tamaño total.
    "alto_cruz": 0.70,        # alto a la cruz (suelo a lomo).
    "ancho_pecho": 0.43,      # ancho del pecho: más para una perra más rellena.
    "largo_cabeza": 0.30,
    "largo_hocico": 0.10,     # corto: ~un tercio de la cabeza.
    "largo_oreja": 0.14,
    "largo_cola": 0.45,
    "panza": 0.12,            # cuánto baja y se llena el vientre. 0 = atlética.
    "prognatismo": 0.012,     # cuánto adelanta el mentón (en largos de cuerpo).
    "caida_oreja": 0.45,      # 0 = oreja pegada a la cabeza, 1 = muy abierta.
    "curva_cola": 0.35,       # cuánto baja la cola (0 = recta hacia atrás).
}

# Paleta sacada de las fotos: manto rojizo, máscara casi negra con muchas canas, blanco del mentón al pecho y dedos.
PALETA = {
    "pelaje": "#A9632F",
    "pelaje_lomo": "#87461F",
    "pelaje_claro": "#C4864C",
    "atigrado": "#5E3418",
    "mascara": "#2B211E",
    "encanecido": "#B4ACA2",
    "blanco": "#EFEAE0",
    "orejas": "#3B2620",
    "ojo": "#3A2012",
    "nariz": "#1C1718",
    "labio": "#3A2626",
    "lengua": "#C9707A",
    "boca": "#3B1518",
}


def hex_a_srgb(texto):
    limpio = str(texto).strip().lstrip("#")

    if len(limpio) != 6:
        raise ValueError(f"color inválido: {texto!r}")

    return tuple(int(limpio[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def lineal(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_a_rgba(texto, alfa=1.0):
    """'#RRGGBB' a (r, g, b, a) lineales de 0 a 1 (Blender y glTF trabajan en lineal; el hex es sRGB)."""
    return (*(lineal(c) for c in hex_a_srgb(texto)), alfa)


def medidas(parametros=None):
    """Las medidas absolutas en metros a partir de los parámetros relativos."""
    p = dict(PARAMETROS)
    p.update(parametros or {})
    largo = float(p["largo_cuerpo_m"])

    if largo <= 0:
        raise ValueError("largo_cuerpo_m debe ser positivo")

    return {
        "largo": largo,
        "alto": largo * p["alto_cruz"],
        "ancho": largo * p["ancho_pecho"],
        "cabeza": largo * p["largo_cabeza"],
        "hocico": largo * p["largo_hocico"],
        "oreja": largo * p["largo_oreja"],
        "cola": largo * p["largo_cola"],
        "panza": largo * p["panza"],
        "prognatismo": largo * p["prognatismo"],
        "caida_oreja": float(p["caida_oreja"]),
        "curva_cola": float(p["curva_cola"]),
    }


# ── PUNTOS CLAVE ────────────────────────────────────────────────────────────────────────────────────────────────
CABEZA = (0.0, 0.57, 0.92)
OJO = (0.068, 0.670, 0.938)       # el derecho; el izquierdo con x negativa
RADIO_OJO = 0.029
BOCA = (0.0, 0.60, 0.815)         # bisagra de la mandíbula
NARIZ = (0.0, 0.757, 0.878)


# La cara se describe en sus propias medidas y se coloca así: algo más grande (se ve mejor en video), baja y sobre un
# cuello corto. a_cabeza deshace el cambio para pintar.
ESCALA_CABEZA = 1.13
MOVER_CABEZA = (0.0, -0.035, -0.080)


def a_mundo(punto):
    return tuple(CABEZA[i] + (punto[i] - CABEZA[i]) * ESCALA_CABEZA + MOVER_CABEZA[i] for i in range(3))


def a_cabeza(punto):
    return tuple(CABEZA[i] + (punto[i] - MOVER_CABEZA[i] - CABEZA[i]) / ESCALA_CABEZA for i in range(3))


def _p(parametros):
    p = dict(PARAMETROS)
    p.update(parametros or {})
    return p


def cadena_cola(parametros=None):
    """Los puntos de la cola, de la grupa a la punta: sale algo alta y baja en curva."""
    p = _p(parametros)
    largo, curva = p["largo_cola"], p["curva_cola"]
    puntos, y, z = [(0.0, -0.47, 0.60)], -0.47, 0.60

    for i in range(3):
        y -= largo / 3 * 0.93
        z -= largo / 3 * curva * (i * 0.9 - 0.25)
        puntos.append((0.0, y, z))

    return puntos


def _pata(lado, delantera, ancho):
    """(cadera u hombro, rodilla o codo, tobillo, pie) de una pata. lado: +1 derecha, -1 izquierda."""
    x = lado * ancho * 0.36

    if delantera:
        return ((x, 0.27, 0.46), (x * 1.02, 0.28, 0.24), (x * 1.04, 0.30, 0.08), (x * 1.06, 0.335, 0.045))

    return ((x * 0.95, -0.34, 0.48), (x * 1.05, -0.27, 0.27), (x * 1.05, -0.40, 0.11), (x * 1.08, -0.36, 0.045))


PATAS = (("pata_del_d", 1, True), ("pata_del_i", -1, True), ("pata_tra_d", 1, False), ("pata_tra_i", -1, False))


def huesos(parametros=None):
    """[(nombre, padre, cabeza, cola)] del esqueleto, los padres antes que los hijos."""
    p = _p(parametros)
    ancho = p["ancho_pecho"]
    lista = [
        ("raiz", None, (0.0, 0.0, 0.0), (0.0, 0.0, 0.15)),
        ("cadera", "raiz", (0.0, -0.30, 0.52), (0.0, -0.05, 0.52)),
        ("pecho", "cadera", (0.0, -0.05, 0.52), (0.0, 0.32, 0.55)),
        ("cuello", "pecho", (0.0, 0.31, 0.57), (0.0, 0.45, 0.74)),
        ("cabeza", "cuello", (0.0, 0.45, 0.74), a_mundo((0.0, 0.58, 1.02))),
        ("mandibula", "cabeza", a_mundo(BOCA), a_mundo((0.0, 0.73, 0.775))),
    ]

    for sufijo, lado in (("d", 1), ("i", -1)):
        base = (lado * 0.108, 0.560, 0.992)
        punta = (lado * (0.140 + 0.045 * p["caida_oreja"]), 0.622, 0.992 - p["largo_oreja"])
        lista.append((f"oreja_{sufijo}", "cabeza", a_mundo(base), a_mundo(punta)))
        ojo = (lado * OJO[0], OJO[1], OJO[2])
        lista.append((f"parpado_{sufijo}", "cabeza", a_mundo(ojo), a_mundo((ojo[0], ojo[1], ojo[2] + 0.04))))

    cola = cadena_cola(parametros)

    for i in range(3):
        lista.append((f"cola_{i + 1}", "cadera" if i == 0 else f"cola_{i}", cola[i], cola[i + 1]))

    for nombre, lado, delantera in PATAS:
        arriba, medio, tobillo, pie = _pata(lado, delantera, ancho)
        lista.append((f"{nombre}_sup", "pecho" if delantera else "cadera", arriba, medio))
        lista.append((f"{nombre}_inf", f"{nombre}_sup", medio, tobillo))
        lista.append((f"{nombre}_pie", f"{nombre}_inf", tobillo, pie))

    return lista


def _elipsoide(hueso, centro, radios):
    return {"tipo": "elipsoide", "hueso": hueso, "centro": centro, "radios": radios}


def _capsula(hueso, a, b, r1, r2):
    return {"tipo": "capsula", "hueso": hueso, "a": a, "b": b, "r1": r1, "r2": r2}


def formas(parametros=None):
    """{malla: [formas]}: cada malla se funde en una sola superficie lisa (remalla) a partir de sus formas."""
    p = _p(parametros)
    ancho, panza, cabeza = p["ancho_pecho"] / 2, p["panza"], p["largo_cabeza"] / 0.30
    hocico, prog = p["largo_hocico"] / 0.10, p["prognatismo"]
    cuerpo = [
        _elipsoide("pecho", (0, 0.19, 0.50), (ancho, 0.26, 0.20)),
        _elipsoide("pecho", (0, 0.31, 0.49), (ancho * 0.82, 0.18, 0.175)),
        _elipsoide("pecho", (0, -0.04, 0.50 - panza * 0.25), (ancho * 0.92, 0.28, 0.165 + panza * 0.25)),
        _elipsoide("cadera", (0, -0.27, 0.52), (ancho * 0.88, 0.23, 0.165)),
        _elipsoide("pecho", (0, 0.20, 0.60), (ancho * 0.70, 0.17, 0.11)),           # cruz
        _capsula("cuello", (0, 0.30, 0.56), (0, 0.48, 0.76), 0.165, 0.122),
        _capsula("cuello", (0, 0.39, 0.57), (0, 0.53, 0.73), 0.095, 0.070),         # papada
        _elipsoide("cabeza", CABEZA, (0.142 * cabeza, 0.128 * cabeza, 0.130 * cabeza)),
        _elipsoide("cabeza", (0, 0.545, 0.975), (0.105 * cabeza, 0.100, 0.082 * cabeza)),   # frente cuadrada
        _elipsoide("cabeza", (0, 0.668, 0.862), (0.095, 0.076 * hocico, 0.058)),    # hocico
        _elipsoide("cabeza", (0, 0.708, 0.868), (0.072, 0.058 * hocico, 0.050)),
    ]

    for lado in (1, -1):
        cuerpo += [
            _elipsoide("cabeza", (lado * 0.082, 0.605, 0.882), (0.062, 0.065, 0.062)),  # carrillo
            _elipsoide("cabeza", (lado * 0.063, 0.668, 0.974), (0.044, 0.030, 0.019)),  # ceja
        ]

    for nombre, lado, delantera in PATAS:
        arriba, medio, tobillo, pie = _pata(lado, delantera, p["ancho_pecho"])
        sup, inf, dedos = f"{nombre}_sup", f"{nombre}_inf", f"{nombre}_pie"

        if delantera:
            cuerpo += [_elipsoide("pecho", (arriba[0], 0.25, 0.47), (0.072, 0.13, 0.15)),
                       _capsula(sup, arriba, medio, 0.082, 0.060), _capsula(inf, medio, tobillo, 0.060, 0.046)]
        else:
            cuerpo += [_elipsoide(sup, (arriba[0] * 0.92, -0.31, 0.43), (0.078, 0.14, 0.16)),
                       _capsula(sup, arriba, medio, 0.095, 0.062), _capsula(inf, medio, tobillo, 0.056, 0.040)]

        cuerpo.append(_capsula(dedos, tobillo, pie, 0.046, 0.047))
        cuerpo += [_elipsoide(dedos, (pie[0] + dx, pie[1] + 0.030 - abs(dx) * 0.4, 0.028), (0.020, 0.032, 0.026))
                   for dx in (-0.030, -0.010, 0.010, 0.030)]

    cola = cadena_cola(parametros)
    radios = (0.040, 0.026, 0.019, 0.012)
    cuerpo += [_capsula(f"cola_{i + 1}", cola[i], cola[i + 1], radios[i], radios[i + 1]) for i in range(3)]

    mandibula = [
        _elipsoide("mandibula", (0, 0.665, 0.793), (0.066, 0.075, 0.022)),
        _elipsoide("mandibula", (0, 0.710 + prog, 0.792), (0.047, 0.037, 0.025)),   # mentón
    ]
    belfos = []

    for lado in (1, -1):
        belfos += [_elipsoide("cabeza", (lado * 0.048, 0.706, 0.838), (0.052, 0.048, 0.041)),
                   _elipsoide("cabeza", (lado * 0.071, 0.662, 0.820), (0.033, 0.058, 0.046))]

    nariz = [_elipsoide("cabeza", NARIZ, (0.038, 0.022, 0.024))]
    nariz += [_elipsoide("cabeza", (lado * 0.020, NARIZ[1] + 0.002, NARIZ[2] - 0.004), (0.019, 0.021, 0.017)) for lado in (1, -1)]

    for f in (*cuerpo, *mandibula, *belfos, *nariz):
        if f["hueso"] in ("cabeza", "mandibula"):
            f["centro"] = a_mundo(f["centro"])
            f["radios"] = tuple(r * ESCALA_CABEZA for r in f["radios"])

    return {"cuerpo": cuerpo, "mandibula": mandibula, "belfos": belfos, "nariz": nariz}


def distancia(punto, forma):
    """Distancia (aproximada en elipsoides) de un punto a la superficie de una forma; negativa dentro."""
    if forma["tipo"] == "elipsoide":
        k = math.sqrt(sum(((punto[i] - forma["centro"][i]) / forma["radios"][i]) ** 2 for i in range(3)))
        return (k - 1.0) * min(forma["radios"])

    a, b = forma["a"], forma["b"]
    ab = [b[i] - a[i] for i in range(3)]
    t = sum((punto[i] - a[i]) * ab[i] for i in range(3)) / (sum(v * v for v in ab) or 1.0)
    t = min(1.0, max(0.0, t))
    cerca = [a[i] + ab[i] * t for i in range(3)]
    return math.dist(punto, cerca) - (forma["r1"] + (forma["r2"] - forma["r1"]) * t)


def pesos(punto, lista, suavidad=0.055, tope=4):
    """[(hueso, peso)] de un vértice: manda la forma más cercana y las vecinas se funden con ella. Suman 1."""
    por_hueso = {}

    for forma in lista:
        d = distancia(punto, forma)
        por_hueso[forma["hueso"]] = min(d, por_hueso.get(forma["hueso"], d))

    menor = min(por_hueso.values())
    crudos = sorted(((max(0.0, 1.0 - (d - menor) / suavidad) ** 3, h) for h, d in por_hueso.items()), reverse=True)[:tope]
    total = sum(peso for peso, _ in crudos)
    return [(hueso, peso / total) for peso, hueso in crudos if peso > 0]


# ── COLORES ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _hash(x, y, z):
    n = (x * 374761393 + y * 668265263 + z * 1442695041) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFF) / 65535.0


def ruido(punto, escala, estira=(1.0, 1.0, 1.0)):
    """Ruido suave de 0 a 1, repetible (sin random): el mismo punto da siempre el mismo valor."""
    q = [punto[i] * escala * estira[i] for i in range(3)]
    base = [math.floor(v) for v in q]
    f = [(v - b) ** 2 * (3 - 2 * (v - b)) for v, b in zip(q, base)]
    total = 0.0

    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                peso = (f[0] if dx else 1 - f[0]) * (f[1] if dy else 1 - f[1]) * (f[2] if dz else 1 - f[2])
                total += peso * _hash(base[0] + dx, base[1] + dy, base[2] + dz)

    return total


def paso(borde0, borde1, x):
    """0 antes de borde0, 1 después de borde1, suave en medio (sirve también al revés)."""
    t = min(1.0, max(0.0, (x - borde0) / (borde1 - borde0)))
    return t * t * (3 - 2 * t)


def mezcla(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def _tramo(punto, a, b):
    """Distancia de un punto (x, z) a un segmento (x, z)."""
    ab, ap = (b[0] - a[0], b[1] - a[1]), (punto[0] - a[0], punto[1] - a[1])
    t = min(1.0, max(0.0, (ap[0] * ab[0] + ap[1] * ab[1]) / (ab[0] ** 2 + ab[1] ** 2)))
    return math.hypot(ap[0] - ab[0] * t, ap[1] - ab[1] * t)


def arruga(punto):
    """0..1: cuánto es este punto un surco de la cara (frente, entrecejo y pliegues del hocico)."""
    x, y, z = punto

    if y < 0.60 or z < 0.83:
        return 0.0

    lado = abs(x)
    surcos = (
        (_tramo((lado, z), (0.000, 0.950), (0.000, 1.040)), 0.006),     # surco central de la frente
        (_tramo((lado, z), (0.018, 0.955), (0.050, 1.025)), 0.005),
        (_tramo((lado, z), (0.005, 0.915), (0.052, 0.900)), 0.006),     # pliegue sobre el hocico
        (_tramo((lado, z), (0.052, 0.900), (0.100, 0.835)), 0.006),     # del hocico al carrillo
    )
    return max(paso(ancho * 1.8, ancho * 0.3, d) for d, ancho in surcos)


def color(punto, malla, paleta=None):
    """El color sRGB de un punto de la superficie de una malla ('cuerpo', 'mandibula', 'belfos', 'nariz', 'oreja'…)."""
    c = {nombre: hex_a_srgb(valor) for nombre, valor in {**PALETA, **(paleta or {})}.items()}
    x, y, z = punto
    grano = 1.0 + (ruido(punto, 190, (1.0, 0.35, 1.0)) - 0.5) * 0.18 + (ruido(punto, 22) - 0.5) * 0.10
    canas = 0.45 + 0.55 * paso(0.28, 0.75, 0.6 * ruido(punto, 240, (1.0, 0.4, 1.0)) + 0.4 * ruido(punto, 60))
    mundo = punto

    if malla != "cuerpo":
        punto = a_cabeza(punto)         # las medidas de la cara
        x, y, z = punto

    if malla == "nariz":
        base = mezcla(c["nariz"], c["labio"], 0.4 * ruido(punto, 300))

        for lado in (1, -1):   # orificios
            base = mezcla(base, (0.02, 0.01, 0.01), paso(0.015, 0.008, math.dist(punto, (lado * 0.024, NARIZ[1] + 0.022, NARIZ[2] - 0.004))))
    elif malla == "lengua":
        base = mezcla(c["lengua"], c["boca"], paso(0.70, 0.62, y))
    elif malla == "boca":
        base = c["boca"]
    elif malla == "oreja":
        base = mezcla(c["orejas"], c["pelaje_lomo"], paso(0.93, 1.02, z) * 0.6)
    elif malla == "parpado":
        base = mezcla(c["mascara"], c["pelaje_lomo"], paso(OJO[2] + 0.012, OJO[2] + 0.032, z) * 0.5)
    elif malla in ("mandibula", "belfos"):
        base = mezcla(c["mascara"], c["encanecido"], canas * (0.90 if malla == "mandibula" else 0.72) * paso(0.60, 0.68, y))

        if malla == "belfos":
            base = mezcla(base, c["labio"], paso(0.815, 0.795, z))
        else:
            base = mezcla(base, c["labio"], paso(0.800, 0.815, z))
            base = mezcla(base, c["blanco"], paso(0.785, 0.765, z) * paso(0.060, 0.030, abs(x)))
    else:
        base = _color_cuerpo(mundo, c, canas)

    return tuple(min(1.0, max(0.0, v * grano)) for v in base)


def _color_cuerpo(punto, c, canas):
    x, y, z = punto
    cx, cy, cz = cara = a_cabeza(punto)
    borde = (ruido(punto, 38) - 0.5) * 0.035         # las manchas no tienen borde de compás
    base = mezcla(c["pelaje"], c["pelaje_lomo"], paso(0.52, 0.66, z) * paso(0.48, 0.30, y))
    base = mezcla(base, c["pelaje_claro"], paso(0.40, 0.31, z) * paso(-0.45, -0.25, y) * paso(0.45, 0.30, y))
    base = mezcla(base, c["pelaje_claro"], paso(0.22, 0.08, z) * 0.6)

    # Atigrado sutil en lomo y coronilla.
    raya = paso(0.62, 0.80, ruido((x * 0.35, y * 2.2, z * 0.7), 24))
    donde = max(paso(0.58, 0.66, z) * paso(0.40, 0.25, y), paso(0.99, 1.03, cz) * paso(0.62, 0.55, cy))
    base = mezcla(base, c["atigrado"], raya * donde * 0.40)

    # Cara: máscara alrededor del hocico y de los ojos, canas encima.
    d = math.sqrt((cx / 0.118) ** 2 + ((cy - 0.728) / 0.108) ** 2 + ((cz - 0.850) / 0.090) ** 2) + borde * 2.5
    mascara = paso(1.30, 0.86, d) * paso(0.60, 0.65, cy)
    ojos = 0.0
    cejas = 0.0

    for lado in (1, -1):
        dx, dz = cx - lado * OJO[0], cz - OJO[2]
        ojos = max(ojos, paso(0.064, 0.028, math.hypot(dx, dz * 1.30) + borde * 0.4))
        cejas = max(cejas, paso(0.042, 0.012, math.hypot(dx * 0.75, dz - 0.043) + borde * 0.5))

    ojos *= paso(0.62, 0.66, cy)
    base = mezcla(base, c["mascara"], max(mascara, ojos * 0.80))
    hocico_cano = mascara * canas * (0.42 + 0.34 * paso(0.035, 0.075, abs(cx)) + 0.30 * paso(0.86, 0.80, cz))
    base = mezcla(base, c["encanecido"], min(0.85, hocico_cano))
    base = mezcla(base, c["encanecido"], cejas * canas * 0.45 * paso(0.62, 0.66, cy))
    base = mezcla(base, c["atigrado"], arruga(cara) * 0.40)

    # Puntos de los bigotes.
    if mascara > 0.5 and cy > 0.70 and 0.02 < abs(cx) and cz < 0.885:
        base = mezcla(base, c["nariz"], paso(0.72, 0.84, ruido(punto, 150)) * 0.8)

    # Blanco: pechera (ancha abajo, estrecha hacia el cuello), garganta hasta el mentón y dedos.
    mitad = 0.125 - 0.068 * paso(0.48, 0.68, z) - 0.065 * paso(0.40, 0.30, z)
    frente = paso(-0.015, 0.025, y - (0.335 + (z - 0.46) * 0.55))
    pechera = paso(mitad + 0.022, mitad - 0.012, abs(x) + borde) * frente * paso(0.28, 0.33, z) * paso(0.76, 0.70, z)
    garganta = paso(0.064, 0.030, abs(x) + borde) * paso(0.825, 0.785, cz) * paso(0.48, 0.56, cy) * paso(0.62, 0.68, z)
    dedos = paso(0.080 if y > 0 else 0.064, 0.052 if y > 0 else 0.042, z + borde)
    return mezcla(base, c["blanco"], max(pechera, garganta, dedos))

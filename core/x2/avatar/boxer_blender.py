"""Boceto base del boxer de Asia para Blender (2.x, flag asia_2_x; diseño en docs/planes/2x_DISENO.md, sección 27).

CÓMO SE USA (a mano, Asia nunca ejecuta Blender):
    1. Abre Blender (escena vacía, o una cualquiera: el script solo toca objetos llamados «Boxer_…»).
    2. Pestaña «Scripting» > «Open» > este archivo > «Run Script» (Alt+P).
    3. Aparece el boceto. Ajusta los números de PARAMETROS y vuelve a correrlo: borra sus objetos anteriores y rehace.

FUERA DE BLENDER no hace nada: `import bpy` está protegido y `construir()` avisa que falta Blender. Así se puede importar
desde Asia y desde pytest sin que reviente.

Medidas y colores salen de docs/avatar/REFERENCIA_BOXER.md. Son aproximadas y sin verificar: compáralas con las fotos del
perro y cambia PARAMETROS (ver «QUÉ AJUSTAR» más abajo). Es un boceto de formas simples (elipsoides y cilindros): el
modelado fino, el atigrado, el rig y las animaciones se hacen a mano.
"""
try:
    import bpy  # solo existe dentro de Blender
except ImportError:
    bpy = None

PREFIJO = "Boxer_"

# ── PARAMETROS ──────────────────────────────────────────────────────────────────────────────────────────────────
# Unidades: metros de Blender. Todo lo demás se saca del largo del cuerpo, igual que la tabla de la ficha
# (largo del cuerpo = 1.0). Cambia aquí y vuelve a correr.
PARAMETROS = {
    "largo_cuerpo_m": 0.70,   # pecho a grupa en metros. Sube o baja para el tamaño total.
    # Proporciones relativas al largo del cuerpo (REFERENCIA_BOXER.md, sección 3):
    "alto_cruz": 0.70,        # alto a la cruz (suelo a lomo).
    "ancho_pecho": 0.38,      # ancho del pecho. Más para un perro más pasado de peso.
    "largo_cabeza": 0.30,
    "largo_hocico": 0.10,     # corto: ~un tercio de la cabeza.
    "largo_oreja": 0.14,
    "largo_cola": 0.45,
    "panza": 0.12,            # cuánto baja el vientre (peso). 0 = atlético; sube si el perro está más gordo.
    "prognatismo": 0.012,     # cuánto adelanta el mentón al hocico superior (en metros).
    "caida_oreja": 0.45,      # 0 = oreja pegada a la cabeza, 1 = muy abierta hacia afuera.
    "curva_cola": 0.35,       # cuánto baja la cola en curva (0 = recta hacia atrás).
}

# Paleta (REFERENCIA_BOXER.md, sección 2). Cambia el hex para afinar el color con las fotos.
PALETA = {
    "pelaje": "#B87A3D",
    "pelaje_claro": "#D2A064",
    "atigrado": "#6B4423",
    "mascara": "#1E1A18",
    "encanecido": "#9A9A98",
    "blanco": "#F2EFE8",
    "orejas": "#3A2A20",
    "ojo": "#3B2417",
    "nariz": "#2A2224",
}

# ── QUÉ AJUSTAR PARA ACERCARLO A LAS FOTOS ─────────────────────────────────────────────────────────────────────
#   - Peso: «panza» y «ancho_pecho». El perro está algo pasado de peso: súbelos hasta que el torso se vea igual.
#   - Cara: «largo_hocico» y «prognatismo». Hocico corto y mentón que adelanta; compara de perfil.
#   - Orejas: «caida_oreja» y «largo_oreja»; el color en PALETA["orejas"].
#   - Cola: «largo_cola» y «curva_cola». Es larga, sin cortar.
#   - Color: PALETA. La máscara negra y el encanecido son zonas aparte (hocico) para que no se mezclen.
#   - Lo que este boceto NO hace y se pinta o esculpe a mano: atigrado en cabeza y lomo, arrugas del hocico, belfos
#     colgantes (aquí solo hay dos bultos oscuros), párpado inferior caído, manchas blancas de los dedos, pelo, rig y animaciones (reposo, escuchando, hablando, pensando).
# ────────────────────────────────────────────────────────────────────────────────────────────────────────────────


def hex_a_rgba(texto, alfa=1.0):
    """'#RRGGBB' a (r, g, b, a) lineales de 0 a 1 (Blender trabaja en lineal; el hex es sRGB)."""
    limpio = str(texto).strip().lstrip("#")

    if len(limpio) != 6:
        raise ValueError(f"color inválido: {texto!r}")

    def lineal(canal):
        c = int(canal, 16) / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    return (lineal(limpio[0:2]), lineal(limpio[2:4]), lineal(limpio[4:6]), alfa)


def medidas(parametros=None):
    """Las medidas absolutas en metros a partir de los parámetros relativos. Pura: no usa Blender."""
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
        "prognatismo": float(p["prognatismo"]),
        "caida_oreja": float(p["caida_oreja"]),
        "curva_cola": float(p["curva_cola"]),
    }


def _material(nombre, hex_color):
    mat = bpy.data.materials.new(PREFIJO + nombre)
    mat.use_nodes = True
    color = hex_a_rgba(hex_color)
    # Por tipo y no por nombre: Blender en otro idioma llama distinto al nodo («BSDF guiado por principios»…).
    nodo = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)

    if nodo is None:
        mat.diffuse_color = color
    else:
        nodo.inputs["Base Color"].default_value = color

    return mat


def _esfera(nombre, centro, radios, material):
    """Un elipsoide: esfera con escala por eje (x ancho, y largo hacia el frente, z alto)."""
    bpy.ops.mesh.primitive_uv_sphere_add(radius=1.0, location=centro)
    obj = bpy.context.active_object
    obj.name = PREFIJO + nombre
    obj.scale = radios
    bpy.ops.object.shade_smooth()
    obj.data.materials.append(material)
    return obj


def _cilindro(nombre, centro, radio, largo, rotacion, material):
    bpy.ops.mesh.primitive_cylinder_add(radius=radio, depth=largo, location=centro, rotation=rotacion)
    obj = bpy.context.active_object
    obj.name = PREFIJO + nombre
    bpy.ops.object.shade_smooth()
    obj.data.materials.append(material)
    return obj


def _borrar_anteriores():
    """Quita solo lo «Boxer_…» de una corrida anterior (objetos, mallas, materiales); el resto de la escena no se toca."""
    try:
        bpy.ops.object.mode_set(mode="OBJECT")  # los operadores fallan en modo edición
    except (RuntimeError, AttributeError):
        pass

    for obj in [o for o in bpy.data.objects if o.name.startswith(PREFIJO)]:
        bpy.data.objects.remove(obj, do_unlink=True)

    # También sus mallas y materiales, para que repetir la corrida no acumule datos huérfanos en el .blend.
    for coleccion in (bpy.data.meshes, bpy.data.materials):
        for dato in [d for d in coleccion if d.name.startswith(PREFIJO)]:
            coleccion.remove(dato)


def construir(parametros=None, paleta=None):
    """Arma el boceto en la escena abierta. Devuelve los nombres de los objetos creados, o [] si no hay Blender.

    Ejes: x = ancho, y = hacia el frente del perro (la cola queda en −y), z = arriba; el suelo es z = 0.
    """
    if bpy is None:
        print("boxer_blender: esto solo corre dentro de Blender (no hay bpy); no se hizo nada.")
        return []

    m = medidas(parametros)
    col = dict(PALETA)
    col.update(paleta or {})
    _borrar_anteriores()

    mats = {nombre: _material(nombre, valor) for nombre, valor in col.items()}
    creados = []

    largo, alto, ancho = m["largo"], m["alto"], m["ancho"]
    pata = alto * 0.45                      # alto de las patas: casi la mitad de la altura a la cruz
    z_torso = pata + (alto - pata) * 0.45   # centro del torso
    rx, ry = ancho / 2, largo / 2

    # Cuerpo: torso, pecho (más ancho, adelante) y vientre (peso).
    creados.append(_esfera("cuerpo", (0, 0, z_torso), (rx * 0.9, ry, (alto - pata) * 0.5), mats["pelaje"]))
    creados.append(_esfera("pecho", (0, ry * 0.55, z_torso - alto * 0.02), (rx, ry * 0.45, (alto - pata) * 0.55), mats["pelaje"]))
    creados.append(_esfera("vientre", (0, -ry * 0.1, z_torso - m["panza"] * 0.5), (rx * 0.8, ry * 0.7, (alto - pata) * 0.4 + m["panza"] * 0.3), mats["pelaje_claro"]))
    creados.append(_esfera("pecho_blanco", (0, ry * 0.55, z_torso - alto * 0.06), (rx * 0.55, ry * 0.5, (alto - pata) * 0.45), mats["blanco"]))

    # Cuatro patas (del = delantera, tra = trasera; d/i = derecha/izquierda DEL PERRO, que mira a +y, así que x>0 es su
    # derecha): cilindros; las de adelante llevan un «dedo» blanco (ajusta cuáles según las fotos).
    for nombre, lado, y in (("pata_del_d", 1, 0.55), ("pata_del_i", -1, 0.55), ("pata_tra_d", 1, -0.6), ("pata_tra_i", -1, -0.6)):
        x = lado * rx * 0.62
        creados.append(_cilindro(nombre, (x, y * ry, pata / 2), ancho * 0.11, pata, (0, 0, 0), mats["pelaje"]))
        creados.append(_esfera(nombre + "_pie", (x, y * ry + ancho * 0.03, ancho * 0.07), (ancho * 0.12, ancho * 0.16, ancho * 0.07),
                               mats["blanco"] if y > 0 else mats["pelaje"]))

    # Cabeza: cuadrada y grande; cuello corto y grueso.
    cab = m["cabeza"]
    y_cab = ry + cab * 0.35
    z_cab = alto * 0.95
    creados.append(_cilindro("cuello", (0, ry * 0.8, z_cab - cab * 0.35), ancho * 0.24, cab * 0.9, (-0.9, 0, 0), mats["pelaje"]))
    creados.append(_esfera("cabeza", (0, y_cab, z_cab), (cab * 0.5, cab * 0.5, cab * 0.5), mats["pelaje"]))

    # Hocico corto con máscara negra, encanecido encima (asoma por arriba del hocico) y mentón que adelanta (prognatismo).
    y_hoc = y_cab + cab * 0.42
    creados.append(_esfera("hocico", (0, y_hoc, z_cab - cab * 0.12), (cab * 0.34, m["hocico"], cab * 0.25), mats["mascara"]))
    creados.append(_esfera("hocico_cano", (0, y_hoc + m["hocico"] * 0.1, z_cab - cab * 0.02), (cab * 0.3, m["hocico"] * 0.75, cab * 0.2), mats["encanecido"]))
    creados.append(_esfera("menton", (0, y_hoc + m["prognatismo"] + m["hocico"] * 0.55, z_cab - cab * 0.3), (cab * 0.22, m["hocico"] * 0.5, cab * 0.1), mats["encanecido"]))
    creados.append(_esfera("nariz", (0, y_hoc + m["hocico"] * 0.95, z_cab - cab * 0.08), (cab * 0.1, cab * 0.06, cab * 0.07), mats["nariz"]))

    # Belfos colgantes: dos bultos a los lados de la boca.
    for lado in (1, -1):
        creados.append(_esfera(f"belfo_{'d' if lado > 0 else 'i'}", (lado * cab * 0.3, y_hoc + m["hocico"] * 0.2, z_cab - cab * 0.32),
                               (cab * 0.1, m["hocico"] * 0.6, cab * 0.1), mats["nariz"]))

    # Ojos grandes, café oscuro, con la máscara negra alrededor (el aro).
    for lado in (1, -1):
        sufijo = "d" if lado > 0 else "i"
        x, y, z = lado * cab * 0.24, y_cab + cab * 0.4, z_cab + cab * 0.08
        creados.append(_esfera(f"mascara_ojo_{sufijo}", (x, y - cab * 0.01, z), (cab * 0.12, cab * 0.07, cab * 0.1), mats["mascara"]))
        creados.append(_esfera(f"ojo_{sufijo}", (x, y + cab * 0.02, z), (cab * 0.075, cab * 0.05, cab * 0.07), mats["ojo"]))

    # Orejas naturales, caídas, oscuras: «caida_oreja» las abre hacia afuera.
    for lado in (1, -1):
        sufijo = "d" if lado > 0 else "i"
        x = lado * (cab * 0.5 + m["oreja"] * 0.05 + m["caida_oreja"] * m["oreja"] * 0.25)
        creados.append(_esfera(f"oreja_{sufijo}", (x, y_cab - cab * 0.02, z_cab + cab * 0.2 - m["oreja"] * 0.3),
                               (cab * 0.06, m["oreja"] * 0.4, m["oreja"] * 0.5), mats["orejas"]))

    # Cola larga, sin cortar: una cadena de segmentos que sale alta y baja en curva.
    segmentos = 6
    largo_seg = m["cola"] / segmentos
    y_c, z_c = -ry * 0.95, z_torso + (alto - pata) * 0.35

    for i in range(segmentos):
        radio = ancho * 0.045 * (1 - 0.6 * i / segmentos)
        creados.append(_esfera(f"cola_{i}", (0, y_c, z_c), (radio, largo_seg * 0.65, radio), mats["pelaje"]))
        y_c -= largo_seg * 0.8
        z_c -= largo_seg * m["curva_cola"] * (0.3 + i / segmentos)

    return [obj.name for obj in creados]


if bpy is not None and __name__ == "__main__":
    construir()

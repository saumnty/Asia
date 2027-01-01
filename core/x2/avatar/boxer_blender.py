"""La boxer de Asia en Blender: malla lisa pintada por vértices, esqueleto y animaciones, y su exportación a glTF.

CÓMO SE USA (Asia nunca ejecuta Blender):
    - A mano: pestaña «Scripting» > «Open» > este archivo > Alt+P. Borra solo sus objetos «Boxer_…» y rehace.
    - Sin ventana, y exportando el modelo de la app:
        blender --background --factory-startup --python core/x2/avatar/boxer_blender.py -- --exportar
    - Con el MCP de Blender: docs/avatar/BLENDER_MCP.md.

FUERA DE BLENDER no hace nada: `import bpy` está protegido y `construir()` avisa que falta Blender.

La forma, los colores y los huesos están en boxer_forma.py (ahí se ajustan PARAMETROS y PALETA); las animaciones,
en boxer_anim.py. Referencia: docs/avatar/REFERENCIA_BOXER.md.
"""
import math
import sys
from pathlib import Path

try:
    import bpy  # solo existe dentro de Blender
    import bmesh
    from mathutils import Euler, Vector
except ImportError:
    bpy = None

# Dentro de Blender el repo no está en el path de Python.
RAIZ = Path(__file__).resolve().parents[3]

if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from core.x2.avatar import boxer_anim as anim  # noqa: E402
from core.x2.avatar import boxer_forma as forma  # noqa: E402

PREFIJO = "Boxer_"
PARAMETROS, PALETA, hex_a_rgba, medidas = forma.PARAMETROS, forma.PALETA, forma.hex_a_rgba, forma.medidas
MODELO = RAIZ / "core" / "x2" / "escritorio_web" / "modelo" / "boxer.glb"

# Tamaño del vóxel de la remalla (en largos de cuerpo) y cuánto se aligera después.
ALISADO = {"cuerpo": 22, "mandibula": 8, "belfos": 8, "nariz": 4}
REMALLA = {"cuerpo": (0.0085, 0.75), "mandibula": (0.0050, 0.6), "belfos": (0.0050, 0.6), "nariz": (0.0030, 0.5)}


def _material(nombre, rugosidad, brillo=0.5):
    """Un material que toma su color de los vértices."""
    mat = bpy.data.materials.new(PREFIJO + nombre)
    mat.use_nodes = True
    arbol = mat.node_tree
    # Por tipo y no por nombre: Blender en otro idioma llama distinto al nodo («BSDF guiado por principios»…).
    nodo = next((n for n in arbol.nodes if n.type == "BSDF_PRINCIPLED"), None)

    if nodo is None:
        return mat

    atributo = arbol.nodes.new("ShaderNodeVertexColor")
    atributo.layer_name = "Color"
    arbol.links.new(atributo.outputs["Color"], nodo.inputs["Base Color"])
    nodo.inputs["Roughness"].default_value = rugosidad
    nodo.inputs["Specular IOR Level"].default_value = brillo
    return mat


def _objeto(nombre, vertices, caras):
    malla = bpy.data.meshes.new(PREFIJO + nombre)
    malla.from_pydata(vertices, [], caras)
    malla.update()
    obj = bpy.data.objects.new(PREFIJO + nombre, malla)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _sumar_forma(bm, f, k):
    """Añade a bm la superficie cerrada de una forma (elipsoide o cápsula), ya en metros."""
    def esfera(centro, radios):
        creado = bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=1.0)["verts"]

        for v in creado:
            v.co = Vector((v.co.x * radios[0] + centro[0], v.co.y * radios[1] + centro[1], v.co.z * radios[2] + centro[2])) * k

    if f["tipo"] == "elipsoide":
        esfera(f["centro"], f["radios"])
        return

    # Cápsula: esferas solapadas a lo largo del eje; la remalla las funde.
    a, b = Vector(f["a"]), Vector(f["b"])
    n = max(2, int((b - a).length / (min(f["r1"], f["r2"]) * 0.45)) + 1)

    for i in range(n):
        t = i / (n - 1)
        r = f["r1"] + (f["r2"] - f["r1"]) * t
        esfera(a.lerp(b, t), (r, r, r))


def _aplicar_modificadores(obj):
    final = bpy.data.meshes.new_from_object(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    vieja = obj.data
    obj.modifiers.clear()
    obj.data = final
    nombre = vieja.name
    bpy.data.meshes.remove(vieja)
    final.name = nombre


def _malla_fundida(nombre, lista, k):
    bm = bmesh.new()

    for f in lista:
        _sumar_forma(bm, f, k)

    malla = bpy.data.meshes.new(PREFIJO + nombre)
    bm.to_mesh(malla)
    bm.free()
    obj = bpy.data.objects.new(PREFIJO + nombre, malla)
    bpy.context.scene.collection.objects.link(obj)
    voxel, aligera = REMALLA[nombre]
    remalla = obj.modifiers.new("remalla", "REMESH")
    remalla.mode, remalla.voxel_size = "VOXEL", voxel * k
    alisa = obj.modifiers.new("alisa", "SMOOTH")
    alisa.factor, alisa.iterations = 0.6, ALISADO[nombre]
    obj.modifiers.new("aligera", "DECIMATE").ratio = aligera
    _aplicar_modificadores(obj)
    return obj


def _surcos(obj, k):
    """Hunde las arrugas de la cara."""
    normales = [v.normal.copy() for v in obj.data.vertices]

    for vertice, normal in zip(obj.data.vertices, normales):
        hondo = forma.arruga(forma.a_cabeza(tuple(vertice.co / k)))

        if hondo:
            vertice.co -= normal * (0.0050 * k * hondo)


def _pintar(obj, zona, k, paleta):
    atributo = obj.data.color_attributes.new("Color", "FLOAT_COLOR", "POINT")

    for i, vertice in enumerate(obj.data.vertices):
        rgb = forma.color(tuple(vertice.co / k), zona, paleta)
        atributo.data[i].color = (*(forma.lineal(c) for c in rgb), 1.0)


def _pegar(obj, esqueleto, pesos_por_vertice):
    """Une la malla al esqueleto. pesos_por_vertice: [[(hueso, peso)]]."""
    grupos = {}

    for i, lista in enumerate(pesos_por_vertice):
        for hueso, peso in lista:
            if hueso not in grupos:
                grupos[hueso] = obj.vertex_groups.new(name=hueso)

            grupos[hueso].add([i], peso, "REPLACE")

    obj.parent = esqueleto
    obj.modifiers.new("esqueleto", "ARMATURE").object = esqueleto


def _acabar(obj, esqueleto, zona, k, paleta, material, pesos_por_vertice):
    for poligono in obj.data.polygons:
        poligono.use_smooth = True

    _pintar(obj, zona, k, paleta)
    obj.data.materials.append(material)
    _pegar(obj, esqueleto, pesos_por_vertice)
    return obj


def _todo_a(obj, hueso):
    return [[(hueso, 1.0)]] * len(obj.data.vertices)


def _esqueleto(k, parametros):
    datos = bpy.data.armatures.new(PREFIJO + "esqueleto")
    obj = bpy.data.objects.new(PREFIJO + "esqueleto", datos)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode="EDIT")

    for nombre, padre, cabeza, cola in forma.huesos(parametros):
        hueso = datos.edit_bones.new(nombre)
        hueso.head, hueso.tail = Vector(cabeza) * k, Vector(cola) * k

        if padre:
            hueso.parent = datos.edit_bones[padre]

    bpy.ops.object.mode_set(mode="OBJECT")
    return obj


def _rejilla(nombre, filas, columnas, punto):
    """Una lámina de filas×columnas a partir de punto(u, v) con u, v de 0 a 1."""
    verts = [punto(j / (columnas - 1), i / (filas - 1)) for i in range(filas) for j in range(columnas)]
    caras = [(i * columnas + j, i * columnas + j + 1, (i + 1) * columnas + j + 1, (i + 1) * columnas + j)
             for i in range(filas - 1) for j in range(columnas - 1)]
    return _objeto(nombre, verts, caras)


def _oreja(lado, k, m, parametros):
    """Oreja caída: nace arriba, se pliega hacia afuera y cuelga hasta la mejilla."""
    hueso = {n: (Vector(a), Vector(b)) for n, _, a, b in forma.huesos(parametros)}["oreja_d" if lado > 0 else "oreja_i"]
    base, punta = hueso
    largo = m["oreja"] / k * forma.ESCALA_CABEZA

    def punto(u, v):
        eje = base.lerp(punta, v)
        ancho = 0.135 * (1.0 - 0.74 * v ** 2.0) * math.sqrt(1.0 - 0.75 * v ** 7) * largo / 0.16
        a = u - 0.5
        # La lámina mira hacia adelante y afuera (de frente se ve el triángulo) y se separa de la cara al plegarse.
        afuera = 0.030 * math.sin(math.pi * min(1.0, v * 1.1)) + 0.010 * (1 - (2 * a) ** 2) * (1 - v)
        return ((eje.x + lado * (a * ancho * 0.62 + afuera * 0.75)) * k, (eje.y - a * ancho * 0.72 + afuera * 0.55) * k,
                (eje.z - (a ** 2) * 0.05 + 0.014 * math.sin(math.pi * min(1.0, v * 2.2))) * k)

    obj = _rejilla("oreja_d" if lado > 0 else "oreja_i", 14, 9, punto)
    grueso = obj.modifiers.new("grueso", "SOLIDIFY")
    grueso.thickness, grueso.offset = 0.011 * k, 0.0
    obj.modifiers.new("alisa", "SUBSURF").levels = 1
    _aplicar_modificadores(obj)
    return obj


def _bola(nombre, centro, radios, k, segmentos=24):
    bm = bmesh.new()

    for v in bmesh.ops.create_uvsphere(bm, u_segments=segmentos, v_segments=segmentos * 2 // 3, radius=1.0)["verts"]:
        v.co = Vector((v.co.x * radios[0] + centro[0], v.co.y * radios[1] + centro[1], v.co.z * radios[2] + centro[2])) * k

    malla = bpy.data.meshes.new(PREFIJO + nombre)
    bm.to_mesh(malla)
    bm.free()
    obj = bpy.data.objects.new(PREFIJO + nombre, malla)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _ojo(lado, esqueleto, k, paleta, material):
    """Globo café con pupila y dos brillos, pintados por vértice."""
    sufijo = "d" if lado > 0 else "i"
    centro = Vector(forma.a_mundo((lado * forma.OJO[0], forma.OJO[1], forma.OJO[2])))
    r = forma.RADIO_OJO * forma.ESCALA_CABEZA
    obj = _bola("ojo_" + sufijo, centro, (r, r, r), k, 48)
    mira = Vector((lado * 0.14, 0.99, 0.02)).normalized()
    brillos = [(Vector((0.34, 0.86, 0.38)).normalized(), 0.17), (Vector((-0.22, 0.95, -0.22)).normalized(), 0.08)]
    iris = forma.hex_a_srgb(paleta.get("ojo", PALETA["ojo"]))
    atributo = obj.data.color_attributes.new("Color", "FLOAT_COLOR", "POINT")

    for i, vertice in enumerate(obj.data.vertices):
        d = (vertice.co / k - centro).normalized()
        angulo = math.degrees(d.angle(mira))
        rgb = (0.50, 0.40, 0.36) if angulo > 64 else (0.035, 0.018, 0.012) if angulo < 31 else iris

        if 58 < angulo <= 64:
            rgb = (0.10, 0.05, 0.03)

        if any(math.degrees(d.angle(b)) < math.degrees(t) for b, t in brillos):
            rgb = (0.97, 0.97, 1.0)

        atributo.data[i].color = (*(forma.lineal(c) for c in rgb), 1.0)

    for poligono in obj.data.polygons:
        poligono.use_smooth = True

    obj.data.materials.append(material)
    _pegar(obj, esqueleto, _todo_a(obj, "cabeza"))
    return obj


def _parpado(lado, k):
    """Media cáscara sobre el ojo: en reposo tapa la parte de arriba (mirada tierna); al girar, parpadea."""
    centro = Vector(forma.a_mundo((lado * forma.OJO[0], forma.OJO[1], forma.OJO[2])))
    r = forma.RADIO_OJO * forma.ESCALA_CABEZA * 1.13

    def punto(u, v):
        azimut = math.radians(-100 + 200 * u)                   # alrededor del ojo, mirando a +y
        altura = math.radians(30 + 110 * v)           # pasa por arriba: al cerrar no deja hueco
        p = centro + Vector((math.sin(azimut) * math.cos(altura), math.cos(azimut) * math.cos(altura), math.sin(altura))) * r
        return tuple(p * k)

    obj = _rejilla("parpado_d" if lado > 0 else "parpado_i", 11, 17, punto)
    grueso = obj.modifiers.new("grueso", "SOLIDIFY")
    grueso.thickness, grueso.offset = 0.004 * k, 1.0
    _aplicar_modificadores(obj)
    return obj


def _borrar_anteriores():
    """Quita solo lo «Boxer_…» de una corrida anterior; el resto de la escena no se toca."""
    try:
        bpy.ops.object.mode_set(mode="OBJECT")
    except (RuntimeError, AttributeError):
        pass

    for obj in [o for o in bpy.data.objects if o.name.startswith(PREFIJO)]:
        bpy.data.objects.remove(obj, do_unlink=True)

    nombres = set(anim.CLIPS)

    for coleccion in (bpy.data.meshes, bpy.data.materials, bpy.data.armatures, bpy.data.actions):
        for dato in [d for d in coleccion if d.name.startswith(PREFIJO) or (coleccion is bpy.data.actions and d.name in nombres)]:
            coleccion.remove(dato)


def _animar(esqueleto, k):
    """Una acción por clip, cada una en su pista NLA (así salen con su nombre en el glTF)."""
    for pose in esqueleto.pose.bones:
        pose.rotation_mode = "QUATERNION"

    datos = esqueleto.animation_data_create()

    for nombre in anim.CLIPS:
        _, pistas = anim.clip(nombre)
        accion = bpy.data.actions.new(nombre)
        datos.action = accion

        for hueso, claves in pistas.items():
            pose = esqueleto.pose.bones[hueso]
            reposo = pose.bone.matrix_local.to_quaternion()
            anterior = None

            for cuadro, giro, mover in claves:
                mundo = Euler([math.radians(g) for g in giro], "XYZ").to_quaternion()
                local = reposo.inverted() @ mundo @ reposo

                if anterior is not None:
                    local.make_compatible(anterior)

                anterior = local
                pose.rotation_quaternion = local
                pose.keyframe_insert("rotation_quaternion", frame=cuadro)

                if any(any(m) for _, _, m in claves):
                    pose.location = reposo.inverted() @ (Vector(mover) * k)
                    pose.keyframe_insert("location", frame=cuadro)

        datos.action = None

        for pose in esqueleto.pose.bones:
            pose.rotation_quaternion, pose.location = (1, 0, 0, 0), (0, 0, 0)

        pista = datos.nla_tracks.new()
        pista.name = nombre
        pista.strips.new(nombre, 0, accion)
        pista.mute = True

    bpy.context.scene.render.fps = anim.FPS


def construir(parametros=None, paleta=None):
    """Arma la boxer en la escena abierta. Devuelve los nombres de los objetos creados, o [] si no hay Blender."""
    if bpy is None:
        print("boxer_blender: esto solo corre dentro de Blender (no hay bpy); no se hizo nada.")
        return []

    m = medidas(parametros)
    k = m["largo"]
    col = {**PALETA, **(paleta or {})}
    _borrar_anteriores()

    pelo = _material("pelo", 0.72, 0.25)
    humedo = _material("humedo", 0.48, 0.4)
    vidrio = _material("ojo", 0.06, 0.9)
    esqueleto = _esqueleto(k, parametros)
    creados = [esqueleto]

    for nombre, lista in forma.formas(parametros).items():
        obj = _malla_fundida(nombre, lista, k)

        if nombre == "cuerpo":
            _surcos(obj, k)

        pesos = [forma.pesos(tuple(v.co / k), lista) for v in obj.data.vertices]
        creados.append(_acabar(obj, esqueleto, nombre, k, col, humedo if nombre == "nariz" else pelo, pesos))

    for lado in (1, -1):
        sufijo = "d" if lado > 0 else "i"
        oreja = _oreja(lado, k, m, parametros)
        # El nacimiento de la oreja sigue a la cabeza; lo que cuelga, a su hueso.
        pesos = [[("cabeza", 1 - t), (f"oreja_{sufijo}", t)] for t in
                 (forma.paso(1.010, 0.950, forma.a_cabeza(tuple(v.co / k))[2]) for v in oreja.data.vertices)]
        creados.append(_acabar(oreja, esqueleto, "oreja", k, col, pelo, pesos))
        creados.append(_ojo(lado, esqueleto, k, col, vidrio))
        parpado = _parpado(lado, k)
        creados.append(_acabar(parpado, esqueleto, "parpado", k, col, pelo, _todo_a(parpado, f"parpado_{sufijo}")))

    # Dentro de la boca: el paladar oscuro (con la cabeza) y la lengua (con la mandíbula).
    for nombre, centro, radios, hueso, zona in (("paladar", (0, 0.655, 0.822), (0.052, 0.068, 0.012), "cabeza", "boca"),
                                                ("lengua", (0, 0.675, 0.811), (0.032, 0.060, 0.008), "mandibula", "lengua")):
        obj = _bola(nombre, forma.a_mundo(centro), tuple(r * forma.ESCALA_CABEZA for r in radios), k)
        creados.append(_acabar(obj, esqueleto, zona, k, col, humedo, _todo_a(obj, hueso)))

    _animar(esqueleto, k)
    return [obj.name for obj in creados]


def exportar(ruta=MODELO):
    """Escribe el glTF binario (.glb) con el modelo, el esqueleto y las animaciones. Antes hay que construir()."""
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")

    for obj in bpy.data.objects:
        obj.select_set(obj.name.startswith(PREFIJO))

    bpy.ops.export_scene.gltf(filepath=str(ruta), export_format="GLB", use_selection=True, export_yup=True,
                              export_animations=True, export_animation_mode="NLA_TRACKS", export_force_sampling=True,
                              export_optimize_animation_size=True, export_cameras=False, export_lights=False)
    return ruta


if bpy is not None and __name__ == "__main__":
    construir()

    if "--exportar" in sys.argv:
        print("boxer_blender: exportado", exportar())

"""Avatar: el script de Blender (con un bpy falso), las animaciones y el glTF que usa la app."""
import importlib
import json
import math
import struct
import sys
from types import SimpleNamespace

from core.x2.avatar import boxer_anim as anim
from core.x2.avatar import boxer_blender as b
from core.x2.avatar import boxer_forma as forma


def test_importa_sin_bpy_y_no_hace_nada(capsys):
    assert "bpy" not in sys.modules
    modulo = importlib.reload(b)
    assert modulo.bpy is None
    assert modulo.construir() == []
    assert "Blender" in capsys.readouterr().out


class Enchufes(dict):
    def __missing__(self, nombre):
        self[nombre] = SimpleNamespace(default_value=None)
        return self[nombre]


def test_el_material_busca_el_nodo_por_tipo_no_por_nombre(monkeypatch):
    # Como en Blender en español: el nombre del nodo cambia, el tipo no.
    principal = SimpleNamespace(name="BSDF guiado por principios", type="BSDF_PRINCIPLED", inputs=Enchufes())
    salida = SimpleNamespace(name="Salida de material", type="OUTPUT_MATERIAL", inputs=Enchufes())

    class Nodos(list):
        def new(self, tipo):
            return SimpleNamespace(outputs={"Color": "salida de color"}, layer_name="")

    enlaces = []
    arbol = SimpleNamespace(nodes=Nodos([salida, principal]), links=SimpleNamespace(new=lambda a, c: enlaces.append((a, c))))
    materiales = SimpleNamespace(new=lambda nombre: SimpleNamespace(name=nombre, node_tree=arbol))
    monkeypatch.setattr(b, "bpy", SimpleNamespace(data=SimpleNamespace(materials=materiales)))

    assert b._material("pelo", 0.7).name == "Boxer_pelo"
    assert enlaces == [("salida de color", principal.inputs["Base Color"])]
    assert principal.inputs["Roughness"].default_value == 0.7


def test_solo_borra_lo_suyo(monkeypatch):
    class Coleccion(list):
        def remove(self, dato, do_unlink=False):
            list.remove(self, dato)

    def nombres(*valores):
        return Coleccion(SimpleNamespace(name=v) for v in valores)

    datos = SimpleNamespace(objects=nombres("Cube", "Boxer_viejo"), meshes=nombres("Boxer_cuerpo", "Cube"),
                            materials=nombres("Boxer_pelo", "Material"), armatures=nombres("Boxer_esqueleto"),
                            actions=nombres("reposo", "MiAccion"))
    monkeypatch.setattr(b, "bpy", SimpleNamespace(data=datos, ops=SimpleNamespace(
        object=SimpleNamespace(mode_set=lambda mode: None))))
    b._borrar_anteriores()

    assert [[d.name for d in c] for c in (datos.objects, datos.meshes, datos.materials, datos.armatures, datos.actions)] == \
        [["Cube"], ["Cube"], ["Material"], [], ["MiAccion"]]


def test_cada_animacion_usa_huesos_que_existen_y_cierra_el_bucle():
    huesos = {nombre for nombre, *_ in forma.huesos()}
    assert set(anim.CLIPS) == {"reposo", "escuchar", "correr", "saltar", "hablar"}

    for nombre in anim.CLIPS:
        duracion, pistas = anim.clip(nombre)
        assert set(pistas) <= huesos

        for hueso, claves in pistas.items():
            assert claves[0][0] == 0 and claves[-1][0] == duracion
            assert math.dist(claves[0][1], claves[-1][1]) < 0.5, (nombre, hueso)
            assert math.dist(claves[0][2], claves[-1][2]) < 0.005, (nombre, hueso)


def giros(nombre, hueso, eje):
    return [giro[eje] for _, giro, _ in anim.clip(nombre)[1][hueso]]


def test_cada_animacion_hace_lo_suyo():
    assert min(giros("escuchar", "cabeza", 1)) > 12                        # cabeza inclinada
    assert min(giros("hablar", "mandibula", 0)) < -18                      # abre la boca
    assert max(giros("correr", "pata_del_d_sup", 0)) > 30
    assert max(mover[2] for _, _, mover in anim.clip("saltar")[1]["raiz"]) > 0.25


def leer_glb():
    datos = b.MODELO.read_bytes()
    assert datos[:4] == b"glTF" and len(datos) < 10_000_000              # el tope del servidor de la app
    largo = struct.unpack("<I", datos[12:16])[0]
    return json.loads(datos[20:20 + largo])


def test_el_glb_de_la_app_trae_esqueleto_colores_y_las_cinco_animaciones():
    gltf = leer_glb()

    assert {a["name"] for a in gltf["animations"]} == set(anim.CLIPS)
    assert {"mandibula", "cabeza", "parpado_d", "cola_1"} <= {n["name"] for n in gltf["nodes"]}
    assert len(gltf["skins"][0]["joints"]) == len(forma.huesos())
    assert all("COLOR_0" in m["primitives"][0]["attributes"] for m in gltf["meshes"])
    assert "images" not in gltf                                           # ni una foto dentro

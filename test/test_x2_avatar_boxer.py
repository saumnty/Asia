"""2.x avatar: el script de Blender importa sin bpy, no hace nada fuera de Blender y, con un bpy falso, arma el boceto."""
import importlib
import sys
from types import SimpleNamespace

import pytest

from core.x2.avatar import boxer_blender as b


class Nodo:
    def __init__(self):
        self.default_value = None


class Datos(list):
    """Una colección de bpy.data con remove."""


class FalsoBpy:
    """Lo mínimo de bpy que usa el script, con lista de objetos para ver qué crea y qué borra."""

    def __init__(self, objetos_previos=()):
        self.objs = [SimpleNamespace(name=n) for n in objetos_previos]
        self.quitados = []
        self.activo = None
        self.materiales = []
        falso = self

        def nuevo(**kw):
            falso.activo = SimpleNamespace(name="", scale=None, location=kw.get("location"), data=SimpleNamespace(materials=[]))
            falso.objs.append(falso.activo)

        def material(nombre):
            nodo = Nodo()
            mat = SimpleNamespace(name=nombre, use_nodes=False,
                                  # Como en Blender en español: el nombre del nodo cambia, el tipo no. Se recorre la colección.
                                  node_tree=SimpleNamespace(nodes=[
                                      SimpleNamespace(name="Salida de material", type="OUTPUT_MATERIAL", inputs={}),
                                      SimpleNamespace(name="BSDF guiado por principios", type="BSDF_PRINCIPLED",
                                                      inputs={"Base Color": nodo})]), nodo=nodo)
            falso.materiales.append(mat)
            return mat

        self.ops = SimpleNamespace(mesh=SimpleNamespace(primitive_uv_sphere_add=nuevo, primitive_cylinder_add=nuevo),
                                   object=SimpleNamespace(shade_smooth=lambda: None, mode_set=lambda mode: None))
        self.data = SimpleNamespace(materials=None, meshes=Datos(), objects=None)  # materials y objects los pone _con_falso
        self.nuevo_material = material

    @property
    def context(self):
        return SimpleNamespace(active_object=self.activo)


def _con_falso(monkeypatch, previos=(), mallas_previas=(), materiales_previos=()):
    falso = FalsoBpy(previos)
    # bpy.data.objects debe poder recorrerse y tener remove: una lista con remove.

    class Objetos(list):
        def remove(self, obj, do_unlink=False):
            falso.quitados.append(obj.name)
            list.remove(self, obj)

    class Materiales(Datos):
        def new(self, nombre):
            mat = falso.nuevo_material(nombre)
            self.append(mat)
            return mat

    falso.objs = Objetos(falso.objs)
    falso.data.objects = falso.objs
    falso.data.materials = Materiales(SimpleNamespace(name=n) for n in materiales_previos)
    falso.data.meshes = Datos(SimpleNamespace(name=n) for n in mallas_previas)
    monkeypatch.setattr(b, "bpy", falso)
    return falso


def test_importa_sin_bpy_y_no_hace_nada(capsys):
    # En el entorno de pruebas no hay Blender: el módulo importa y construir() avisa y devuelve [].
    assert "bpy" not in sys.modules
    modulo = importlib.reload(b)
    assert modulo.bpy is None
    assert modulo.construir() == []
    assert "Blender" in capsys.readouterr().out


def test_hex_a_rgba():
    assert b.hex_a_rgba("#FFFFFF") == (1.0, 1.0, 1.0, 1.0)
    assert b.hex_a_rgba("000000")[:3] == (0.0, 0.0, 0.0)
    r, g, bl, a = b.hex_a_rgba("#808080")
    assert r == g == bl and 0.2 < r < 0.25 and a == 1.0   # sRGB 50 % es ~0.216 lineal

    with pytest.raises(ValueError):
        b.hex_a_rgba("#FFF")


def test_paleta_son_hex_validos():
    for valor in b.PALETA.values():
        assert len(b.hex_a_rgba(valor)) == 4


def test_medidas_relativas_al_largo():
    m = b.medidas({"largo_cuerpo_m": 1.0})
    assert m["alto"] == pytest.approx(0.70) and m["cola"] == pytest.approx(0.45) and m["hocico"] == pytest.approx(0.10)
    assert b.medidas({"largo_cuerpo_m": 2.0})["cabeza"] == pytest.approx(0.60)

    with pytest.raises(ValueError):
        b.medidas({"largo_cuerpo_m": 0})


def test_medidas_no_cambian_los_parametros_por_defecto():
    antes = dict(b.PARAMETROS)
    b.medidas({"largo_cuerpo_m": 5})
    assert b.PARAMETROS == antes


def test_construir_con_bpy_falso_arma_las_partes(monkeypatch):
    falso = _con_falso(monkeypatch)
    nombres = b.construir()

    for parte in ("cuerpo", "pecho", "pecho_blanco", "cabeza", "hocico", "menton", "nariz", "oreja_i", "oreja_d", "ojo_i", "ojo_d", "cola_0", "cola_5"):
        assert b.PREFIJO + parte in nombres
    assert len(nombres) == len(set(nombres)) == len(falso.objs)
    assert all(n.startswith(b.PREFIJO) for n in nombres)
    assert all(o.data.materials for o in falso.objs)          # cada pieza lleva su material
    assert len(falso.materiales) == len(b.PALETA)


def test_construir_pone_el_color_de_la_paleta(monkeypatch):
    falso = _con_falso(monkeypatch)
    b.construir(paleta={"pelaje": "#FF0000"})
    pelaje = next(m for m in falso.materiales if m.name == b.PREFIJO + "pelaje")
    assert pelaje.nodo.default_value == b.hex_a_rgba("#FF0000")


def test_construir_solo_borra_lo_suyo(monkeypatch):
    falso = _con_falso(monkeypatch, previos=["Cube", "Camera", "Boxer_cuerpo", "Boxer_viejo"])
    nombres = b.construir()
    assert sorted(falso.quitados) == ["Boxer_cuerpo", "Boxer_viejo"]
    assert {"Cube", "Camera"} <= {o.name for o in falso.objs}
    assert "Cube" not in nombres


def test_construir_borra_mallas_y_materiales_viejos_y_no_acumula(monkeypatch):
    falso = _con_falso(monkeypatch, mallas_previas=["Boxer_cuerpo", "Cube"], materiales_previos=["Boxer_pelaje", "Material"])
    b.construir()
    assert [m.name for m in falso.data.meshes] == ["Cube"]
    assert sorted(m.name for m in falso.data.materials if not m.name.startswith(b.PREFIJO)) == ["Material"]
    assert sum(m.name == "Boxer_pelaje" for m in falso.data.materials) == 1


def test_orientacion_cuello_hacia_arriba_y_encanecido_asoma(monkeypatch):
    # Regresiones de la revisión: el cuello sube del pecho a la cabeza; el gris no queda dentro del hocico negro.
    falso = _con_falso(monkeypatch)
    b.construir()
    por = {o.name: o for o in falso.objs}
    cano, hocico = por["Boxer_hocico_cano"], por["Boxer_hocico"]
    assert cano.location[2] + cano.scale[2] > hocico.location[2] + hocico.scale[2]
    assert {"Boxer_pata_del_d", "Boxer_pata_del_i", "Boxer_pata_tra_d", "Boxer_pata_tra_i"} <= set(por)


def test_la_cola_es_mas_larga_con_el_parametro(monkeypatch):
    falso = _con_falso(monkeypatch)
    b.construir({"largo_cola": 0.2})
    corta = min(o.location[1] for o in falso.objs if o.name.startswith(b.PREFIJO + "cola_"))
    falso = _con_falso(monkeypatch)
    b.construir({"largo_cola": 0.8})
    larga = min(o.location[1] for o in falso.objs if o.name.startswith(b.PREFIJO + "cola_"))
    assert larga < corta

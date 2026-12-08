"""2.x: Knowledge Manager híbrido con un embedder falso. El índice BM25 no se toca. En tmp_path."""
from core.conocimiento import BaseConocimiento
from core.permissions import PermissionEngine
from core.x2 import hibrido


class Falso:
    """Vector por temas: «coche» y «automóvil» caen en el mismo, sin compartir palabras."""
    model = "falso"

    def __init__(self):
        self.documentos = 0

    @staticmethod
    def vector(texto):
        t = texto.lower()
        return [float("coche" in t or "automóvil" in t), float("pan" in t or "harina" in t), 0.1]

    def embed_documents(self, textos):
        self.documentos += len(textos)
        return [self.vector(t) for t in textos]

    def embed_query(self, texto):
        return self.vector(texto)


def montar(tmp_path):
    notas = tmp_path / "notas"
    notas.mkdir()
    (notas / "motor.md").write_text("El automóvil necesita aceite cada año.\n", encoding="utf-8")
    (notas / "cocina.md").write_text("La masa lleva harina y agua.\n", encoding="utf-8")
    engine, falso = PermissionEngine(folders=[tmp_path]), Falso()
    base = hibrido.BaseHibrida(engine, tmp_path / "base" / "base.sqlite3", embedder=falso)
    assert base.agregar(notas).nuevos == 2
    return base, falso, engine


def test_encuentra_lo_que_bm25_no_ve(tmp_path):
    base, _, engine = montar(tmp_path)
    assert not BaseConocimiento(engine, base.ruta).buscar("mantenimiento del coche")
    assert base.buscar("mantenimiento del coche")[0].archivo.endswith("motor.md")


def test_el_indice_bm25_no_cambia_y_el_de_vectores_se_rehace(tmp_path):
    base, falso, _ = montar(tmp_path)
    antes = base.ruta.read_bytes()
    base.buscar("coche")
    assert falso.documentos == 2
    base.buscar("harina")
    assert falso.documentos == 2                      # ya estaban
    assert base.reconstruir() == 2 and base.ruta.read_bytes() == antes
    assert b"harina y agua" not in base.vectores.read_bytes()


def test_sin_ollama_queda_bm25_y_se_dice(tmp_path):
    base, falso, _ = montar(tmp_path)

    def roto(textos):
        raise ConnectionError("apagado")

    falso.embed_documents = falso.embed_query = roto
    assert base.buscar("harina")[0].archivo.endswith("cocina.md") and "BM25" in base.aviso


def test_apagada_salvo_flag_y_ajuste(tmp_path):
    pide = {"conocimiento_2x": {"hibrido": True}}

    for settings in ({}, {"asia_2_x": True}, pide):
        assert type(hibrido.base_para(settings, None, tmp_path / "b.db")) is BaseConocimiento

    assert isinstance(hibrido.base_para({"asia_2_x": True, **pide}, None, tmp_path / "b.db"), hibrido.BaseHibrida)


def test_el_primero_de_bm25_no_baja(tmp_path):
    notas = tmp_path / "notas"
    notas.mkdir()
    (notas / "taller.md").write_text("Aceite, aceite y aceite.\n", encoding="utf-8")
    (notas / "masa.md").write_text("La harina se mezcla con agua, sal, levadura y un poco de aceite.\n", encoding="utf-8")
    (notas / "molino.md").write_text("La harina sale del molino.\n", encoding="utf-8")
    engine = PermissionEngine(folders=[tmp_path])
    base = hibrido.BaseHibrida(engine, tmp_path / "base" / "base.sqlite3", embedder=Falso())
    assert base.agregar(notas).nuevos == 3
    # Los vectores prefieren la harina («pan»); por palabras manda el taller, y se queda primero.
    assert BaseConocimiento(engine, base.ruta).buscar("aceite pan")[0].archivo.endswith("taller.md")
    citas = base.buscar("aceite pan")
    assert [c.archivo.rsplit("\\", 1)[-1].rsplit("/", 1)[-1] for c in citas] == ["taller.md", "masa.md", "molino.md"]
    assert base.buscar("aceite pan", 1)[0].archivo.endswith("taller.md")

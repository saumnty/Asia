"""«qué es X»: el principio del artículo titulado X va antes que su historia (examen buscar-04)."""
import libzim.reader

from core.rag import embedding_cache, wikipedia
from core.rag.library import Library

LEAD = ("Teorema de Pitágoras\nEl cuadrado de la hipotenusa es la suma de los cuadrados de los catetos del "
        "triángulo rectángulo, una relación conocida de la geometría.")
HISTORY = "Teorema de Pitágoras > Historia\nEl teorema de Pitágoras fue comprobado en Grecia."
OTHER = "Teorema de Pitágoras inverso\nEl teorema de Pitágoras inverso no es la proposición de Euclides."


class Embedder:
    """Como el real en ese caso: la historia queda más cerca de la pregunta que la definición."""
    model = "falso"

    def embed_documents(self, texts):
        return [[1.0 if "Historia" in t else 0.5 if "inverso" in t else 0.0] for t in texts]

    def embed_query(self, text):
        return [1.0]


def hits(monkeypatch, tmp_path, question, n_results=2):
    def fragment(key, text):
        return key, text, {"relative_path": key, "label": text.partition("\n")[0]}

    found = [fragment("a::1", LEAD), fragment("a::14", HISTORY), fragment("b::1", OTHER)]
    monkeypatch.setattr(libzim.reader, "Archive", lambda path: None)
    monkeypatch.setattr(wikipedia, "zim_pages", lambda *a, **k: (question, "spanish", []))
    monkeypatch.setattr(wikipedia, "article_fragments", lambda *a, **k: found)
    monkeypatch.setattr(wikipedia, "EmbeddingCache", lambda: embedding_cache.EmbeddingCache(tmp_path / "v.sqlite"))
    source = type("Source", (), {"path": tmp_path / "w.zim", "language": "es"})()
    return [hit.document for hit in wikipedia.wikipedia_hits(question, source, n_results, Embedder())]


def test_que_es_x_empieza_por_la_definicion(monkeypatch, tmp_path):
    found = hits(monkeypatch, tmp_path, "qué es el teorema de Pitágoras")

    assert found[0] == LEAD and len(found) == 2


def test_la_definicion_entra_aunque_no_pase_el_corte_de_candidatos(monkeypatch, tmp_path):
    monkeypatch.setattr(wikipedia, "CANDIDATES", 1)

    assert hits(monkeypatch, tmp_path, "qué es el teorema de Pitágoras")[0] == LEAD


def test_preguntar_algo_mas_que_el_titulo_no_cambia_el_orden(monkeypatch, tmp_path):
    found = hits(monkeypatch, tmp_path, "cuándo se comprobó el teorema de Pitágoras en Grecia", n_results=3)

    assert found[0] == HISTORY

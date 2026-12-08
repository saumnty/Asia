"""El primer /saber híbrido calcula muchos embeddings: se dice antes de bloquear."""
from core.x2 import hibrido


class Embedder:
    model = "falso"

    def __init__(self, orden):
        self.orden = orden

    def embed_documents(self, textos):
        self.orden.append("calcular")
        return [[1.0, 0.0] for _ in textos]


def base(tmp_path, orden):
    return hibrido.BaseHibrida(ruta=tmp_path / "k.sqlite3", embedder=Embedder(orden), avisar=orden.append)


def filas(n):
    return [("a", str(i), f"texto {i}", 1, "") for i in range(n)]


def test_con_muchos_pendientes_avisa_antes_de_calcular(tmp_path):
    orden = []

    base(tmp_path, orden).actualizar(filas(70))

    assert orden[0] == hibrido.CALCULANDO.format(n=70) and orden[1] == "calcular"


def test_con_pocos_o_ya_calculados_no_avisa(tmp_path):
    orden = []
    base(tmp_path, orden).actualizar(filas(3))
    base(tmp_path, orden).actualizar(filas(3))

    assert orden == ["calcular"]

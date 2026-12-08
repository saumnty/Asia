"""Knowledge Manager híbrido (asia_2_x): BM25 (core/conocimiento.py, intacto) más embeddings locales.

Los vectores van a OTRO archivo (vectores.sqlite3, junto a la base): el índice BM25 solo se lee y borrar el de
vectores no pierde nada (se reconstruye de sus fragmentos). Se guardan por hash del modelo y el texto, sin el texto.
La búsqueda junta las dos listas por posición (Reciprocal Rank Fusion), salvo el primero de BM25, que se queda
primero: los vectores solo ordenan lo que va detrás. Si Ollama o el modelo fallan, queda BM25.
Los embeddings salen de tu Ollama (core/rag/embedder.py niega un host que no sea de confianza).

APAGADO: hace falta además "conocimiento_2x": {"hibrido": true}. Medido el 8-dic con test/manual/check_saber_hibrido.py
(14 preguntas sobre docs/): primero 4 -> 4, en los 5 primeros 4 -> 6, MRR 0,286 -> 0,345. La regla del primero se
eligió mirando esas mismas 14 preguntas.
"""
import contextlib
import hashlib
import sqlite3

from core import flag_2x
from core.conocimiento import BaseConocimiento, Cita

CANDIDATOS = 20
RRF = 60
TANDA = 64
CALCULANDO = "Calculando {n} embeddings en tu equipo (solo la primera vez); puede tardar."
SIN_VECTORES = "(sin embeddings: resultados solo por palabras, BM25)"


def clave(modelo: str, texto: str) -> str:
    return hashlib.sha256(f"{modelo}\0{texto}".encode("utf-8", "replace")).hexdigest()


class BaseHibrida(BaseConocimiento):
    def __init__(self, engine=None, ruta=None, embedder=None, avisar=print):
        super().__init__(engine, ruta)
        self._embedder, self.aviso = embedder, ""
        self.avisar = avisar

    @property
    def vectores(self):
        return self.ruta.with_name("vectores.sqlite3")

    @property
    def embedder(self):
        if self._embedder is None:
            from core.rag.embedder import OllamaEmbedder

            self._embedder = OllamaEmbedder()

        return self._embedder

    @contextlib.contextmanager
    def _vec(self):
        self.vectores.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.vectores)

        try:
            db.execute("CREATE TABLE IF NOT EXISTS vectores (clave TEXT PRIMARY KEY, vector BLOB NOT NULL)")

            with db:
                yield db
        finally:
            db.close()

    def _fragmentos(self) -> list:
        """[(ruta, ubicación, texto, fuente_id, título)] de la base BM25. Solo lee."""
        with self._db() as db:
            return db.execute("SELECT a.ruta, g.ubicacion, g.texto, a.fuente_id, a.titulo "
                              "FROM fragmentos g JOIN archivos a ON a.id = g.archivo_id").fetchall()

    def actualizar(self, filas=None) -> int:
        """Calcula los vectores que faltan y borra los de fragmentos que ya no están. Devuelve los calculados."""
        import numpy as np

        filas = self._fragmentos() if filas is None else filas
        modelo = self.embedder.model
        textos = {clave(modelo, f[2]): f[2] for f in filas}

        with self._vec() as db:
            hay = {r[0] for r in db.execute("SELECT clave FROM vectores")}
            db.executemany("DELETE FROM vectores WHERE clave = ?", [(c,) for c in hay - set(textos)])

        faltan = [c for c in textos if c not in hay]

        if len(faltan) > TANDA:
            self.avisar(CALCULANDO.format(n=len(faltan)))

        for inicio in range(0, len(faltan), TANDA):         # por tandas: lo hecho queda aunque se corte
            tanda = faltan[inicio:inicio + TANDA]
            hechos = self.embedder.embed_documents([textos[c] for c in tanda])

            with self._vec() as db:
                db.executemany("INSERT OR REPLACE INTO vectores VALUES (?, ?)",
                               [(c, np.asarray(v, dtype=np.float32).tobytes()) for c, v in zip(tanda, hechos)])

        return len(faltan)

    def reconstruir(self) -> int:
        """Borra el índice de vectores y lo rehace. El BM25 no se toca."""
        self.vectores.unlink(missing_ok=True)
        return self.actualizar()

    def _por_vector(self, consulta: str, filas: list) -> list:
        """Las filas ordenadas por coseno con la consulta (las mejores CANDIDATOS)."""
        import numpy as np

        self.actualizar(filas)
        modelo = self.embedder.model

        with self._vec() as db:
            guardados = dict(db.execute("SELECT clave, vector FROM vectores"))

        matriz = np.stack([np.frombuffer(guardados[clave(modelo, f[2])], dtype=np.float32) for f in filas])
        pregunta = np.asarray(self.embedder.embed_query(consulta), dtype=np.float32)
        normas = np.linalg.norm(matriz, axis=1) * np.linalg.norm(pregunta)
        cosenos = matriz @ pregunta / np.where(normas == 0, 1, normas)
        return [filas[i] for i in np.argsort(-cosenos, kind="stable")[:CANDIDATOS]]

    def buscar(self, consulta: str, limite: int = 5) -> list:
        self.aviso = ""
        palabras = super().buscar(consulta, CANDIDATOS)

        if not str(consulta or "").strip():
            return palabras[:limite]

        try:
            filas = self._fragmentos()
            vecinos = self._por_vector(consulta, filas) if filas else []
        except Exception as error:                  # Ollama apagado, sin modelo, host no permitido…
            self.aviso = f"{SIN_VECTORES[:-1]}; {type(error).__name__})"
            return palabras[:limite]

        puntos, citas = {}, {}

        for posicion, cita in enumerate(palabras):
            llave = (cita.archivo, cita.ubicacion, cita.texto)
            citas[llave] = cita
            puntos[llave] = puntos.get(llave, 0) + 1 / (RRF + posicion + 1)

        for posicion, (ruta, ubicacion, texto, fuente_id, titulo) in enumerate(vecinos):
            llave = (ruta, ubicacion, texto)
            citas.setdefault(llave, Cita(ruta, ubicacion, texto, 0.0, fuente_id, titulo or ""))
            puntos[llave] = puntos.get(llave, 0) + 1 / (RRF + posicion + 1)

        mejores = sorted(puntos, key=puntos.get, reverse=True)

        if palabras:                                # sin esto, un primer puesto bueno bajaba al 5
            primero = (palabras[0].archivo, palabras[0].ubicacion, palabras[0].texto)
            mejores.remove(primero)
            mejores.insert(0, primero)

        return [Cita(c.archivo, c.ubicacion, c.texto, puntos[k], c.fuente_id, c.titulo)
                for k in mejores[:limite] for c in (citas[k],)]


def activo(settings) -> bool:
    config = settings.get("conocimiento_2x") if flag_2x.activo(settings) else None
    return isinstance(config, dict) and config.get("hibrido") is True


def base_para(settings, engine, ruta=None) -> BaseConocimiento:
    """La híbrida solo con asia_2_x y tu ajuste; si no, la de siempre."""
    return BaseHibrida(engine, ruta) if activo(settings) else BaseConocimiento(engine, ruta)

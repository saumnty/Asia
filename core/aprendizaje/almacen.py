"""Almacén de lo aprendido (docs/DISENO_APRENDIZAJE.md, sección 5): SQLite propio.

data/aprendizaje/conocimiento.db, separado del Knowledge Manager y del índice vectorial para
que borrar sea exacto y lo aprendido no contamine la biblioteca verificada a mano.

- Lo nuevo queda `pendiente`; solo confianza alta en modo autónomo entra como `aprendido`.
- El índice FTS5 solo tiene las entradas en estado `aprendido`; cambiar de estado o borrar
  quita la entrada del índice en la misma transacción.
- Caducar: al consultar, lo vencido pasa a `caducado` y deja de citarse.

Las pruebas pasan `ruta` (tmp_path): nunca se toca data/ real.
"""
import hashlib
import json
import re
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from core import paths

PENDIENTE, APRENDIDO, RECHAZADO, CADUCADO = "pendiente", "aprendido", "rechazado", "caducado"
ESTADOS = (PENDIENTE, APRENDIDO, RECHAZADO, CADUCADO)
MANUAL, AUTONOMO = "manual", "autonomo"
DIAS, DIAS_RAPIDO = 180, 30
# Lo que cambia pronto: versiones, precios, "actual".
CADUCA_PRONTO = re.compile(r"(?i)versi[oó]n|precio|cuesta|actual|vigente|\bv?\d+\.\d+(?:\.\d+)?\b|\$|usd|eur")
CAMPOS = ("id", "afirmacion", "cita", "url", "dominio", "titulo", "fecha_consulta", "fecha_pagina", "confianza",
          "apoyan", "contradicen", "consulta", "estado", "caduca", "sha256", "modo")
ESQUEMA = """
CREATE TABLE IF NOT EXISTS aprendido (
    id INTEGER PRIMARY KEY AUTOINCREMENT, afirmacion TEXT NOT NULL, cita TEXT NOT NULL, url TEXT NOT NULL,
    dominio TEXT NOT NULL, titulo TEXT DEFAULT '', fecha_consulta TEXT NOT NULL, fecha_pagina TEXT DEFAULT '',
    confianza TEXT NOT NULL, apoyan TEXT DEFAULT '[]', contradicen TEXT DEFAULT '[]', consulta TEXT DEFAULT '',
    estado TEXT NOT NULL, caduca TEXT NOT NULL, sha256 TEXT NOT NULL UNIQUE, modo TEXT NOT NULL);
"""
FTS = "CREATE VIRTUAL TABLE IF NOT EXISTS aprendido_fts USING fts5(afirmacion, cita, titulo, tokenize='unicode61 remove_diacritics 2')"


def ruta_por_defecto() -> Path:
    return paths.DATA_DIR / "aprendizaje" / "conocimiento.db"


class Almacen:
    def __init__(self, ruta=None, reloj=datetime.now, config=None):
        config = config or {}
        self.ruta = Path(ruta) if ruta else ruta_por_defecto()
        self.reloj = reloj
        self.dias = int(config.get("caducidad_dias", DIAS))
        self.dias_rapido = int(config.get("caducidad_rapida_dias", DIAS_RAPIDO))
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(self.ruta))
        self.db.row_factory = sqlite3.Row
        self.db.executescript(ESQUEMA)

        try:
            self.db.execute(FTS)
            self.fts = True
        except sqlite3.OperationalError:      # SQLite sin FTS5: se busca con LIKE
            self.fts = False

        self.db.commit()

    def cerrar(self):
        self.db.close()

    # ------------------------------------------------------------ escribir

    def guardar(self, hecho, consulta: str = "", modo: str = MANUAL):
        """Guarda un Hecho de confianza alta o media y devuelve su id; None si no se aprende (baja o en
        disputa) . Repetido (misma afirmación y URL): devuelve el id que ya tenía, salvo si lo rechazaste:
        entonces None (no vuelve a aparecer como pendiente al investigar otra vez)."""
        if hecho.confianza not in ("alta", "media"):
            return None

        ahora = self.reloj()
        sha = hashlib.sha256(f"{hecho.afirmacion}\n{hecho.url}".encode("utf-8")).hexdigest()
        previo = self.db.execute("SELECT id, estado FROM aprendido WHERE sha256 = ?", (sha,)).fetchone()

        if previo:
            return None if previo["estado"] == RECHAZADO else previo["id"]

        estado = APRENDIDO if modo == AUTONOMO and hecho.confianza == "alta" else PENDIENTE
        dias = self.dias_rapido if CADUCA_PRONTO.search(hecho.afirmacion) else self.dias

        with self.db:
            cursor = self.db.execute(
                "INSERT INTO aprendido (afirmacion, cita, url, dominio, titulo, fecha_consulta, fecha_pagina, confianza,"
                " apoyan, contradicen, consulta, estado, caduca, sha256, modo) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (hecho.afirmacion, hecho.cita, hecho.url, hecho.dominio, hecho.titulo, ahora.isoformat(timespec="seconds"),
                 hecho.fecha_pagina, hecho.confianza, json.dumps(hecho.apoyan), json.dumps(hecho.contradicen), consulta,
                 estado, (ahora + timedelta(days=dias)).date().isoformat(), sha, modo))
            self._indexar(cursor.lastrowid, estado)

        return cursor.lastrowid

    def _indexar(self, id_, estado):
        """Deja el índice de acuerdo con el estado (dentro de la transacción de quien llama)."""
        if not self.fts:
            return

        self.db.execute("DELETE FROM aprendido_fts WHERE rowid = ?", (id_,))

        if estado == APRENDIDO:
            self.db.execute("INSERT INTO aprendido_fts (rowid, afirmacion, cita, titulo) "
                            "SELECT id, afirmacion, cita, titulo FROM aprendido WHERE id = ?", (id_,))

    def _estado(self, id_, estado) -> bool:
        with self.db:
            cambiadas = self.db.execute("UPDATE aprendido SET estado = ? WHERE id = ?", (estado, id_)).rowcount
            if cambiadas:
                self._indexar(id_, estado)
        return bool(cambiadas)

    def aceptar(self, id_) -> bool:
        return self._estado(id_, APRENDIDO)

    def rechazar(self, id_) -> bool:
        return self._estado(id_, RECHAZADO)

    def borrar(self, id_) -> bool:
        """Quita la fila y su entrada del índice en la misma transacción."""
        with self.db:
            if self.fts:
                self.db.execute("DELETE FROM aprendido_fts WHERE rowid = ?", (id_,))
            return bool(self.db.execute("DELETE FROM aprendido WHERE id = ?", (id_,)).rowcount)

    def borrar_todo(self) -> int:
        with self.db:
            if self.fts:
                self.db.execute("DELETE FROM aprendido_fts")
            return self.db.execute("DELETE FROM aprendido").rowcount

    def caducar(self) -> int:
        """Lo vencido pasa a `caducado` y sale del índice. Devuelve cuántas."""
        hoy = self.reloj().date().isoformat()
        vencidas = [f["id"] for f in self.db.execute(
            "SELECT id FROM aprendido WHERE caduca < ? AND estado IN (?, ?)", (hoy, APRENDIDO, PENDIENTE))]

        for id_ in vencidas:
            self._estado(id_, CADUCADO)

        return len(vencidas)

    # ------------------------------------------------------------ leer

    @staticmethod
    def _fila(fila) -> dict:
        datos = dict(fila)
        datos["apoyan"], datos["contradicen"] = json.loads(datos["apoyan"]), json.loads(datos["contradicen"])
        return datos

    def ver(self, id_):
        fila = self.db.execute("SELECT * FROM aprendido WHERE id = ?", (id_,)).fetchone()
        return self._fila(fila) if fila else None

    def listar(self, estado=None, desde: str = "") -> list:
        """Las entradas (de ese estado, consultadas desde esa fecha ISO), de la más nueva a la más vieja."""
        self.caducar()
        consulta, valores = "SELECT * FROM aprendido WHERE 1=1", []

        if estado:
            consulta, valores = consulta + " AND estado = ?", valores + [estado]
        if desde:
            consulta, valores = consulta + " AND fecha_consulta >= ?", valores + [desde]

        return [self._fila(f) for f in self.db.execute(consulta + " ORDER BY id DESC", valores)]

    def de_hoy(self) -> list:
        return self.listar(desde=self.reloj().date().isoformat())

    def buscar(self, texto: str, n: int = 3) -> list:
        """Las entradas en estado `aprendido` (y sin caducar) que mejor casan con texto."""
        self.caducar()
        palabras = [p for p in re.findall(r"\w+", texto or "") if len(p) > 2]

        if not palabras:
            return []

        if self.fts:
            filas = self.db.execute(
                "SELECT a.* FROM aprendido_fts f JOIN aprendido a ON a.id = f.rowid WHERE aprendido_fts MATCH ? "
                "AND a.estado = ? ORDER BY rank LIMIT ?", (" OR ".join(f'"{p}"' for p in palabras), APRENDIDO, n))
        else:
            donde = " OR ".join("afirmacion LIKE ?" for _ in palabras)
            filas = self.db.execute(f"SELECT * FROM aprendido WHERE estado = ? AND ({donde}) LIMIT ?",
                                    (APRENDIDO, *[f"%{p}%" for p in palabras], n))

        return [self._fila(f) for f in filas]

    def exportar(self, ruta) -> int:
        """Todo el almacén a un JSON. Devuelve cuántas entradas."""
        entradas = self.listar()
        ruta = Path(ruta)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(json.dumps(entradas, ensure_ascii=False, indent=2), encoding="utf-8")
        return len(entradas)

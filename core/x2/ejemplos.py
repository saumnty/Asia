"""Maestro-alumno, parte 1 (2.x, flag asia_2_x; 2x_DISENO.md, sección 19): las buenas respuestas de Claude se guardan y le sirven
de ejemplo (few-shot) al modelo local, y quedan como pares JSONL para un LoRA futuro. **Aquí no se entrena nada.**

Qué se guarda (todo en `data/maestro/`, fuera de git; lo ves y lo borras con `/maestro ejemplos`):
- Solo respuestas de **Claude** a preguntas **no sensibles**: etiquetas públicas, ni emocional ni de salud ni reservado ni con
  secretos (core/x2/sensible.py y el filtro de secretos), ni en modo confidencial local. Lo que va a Claude por ser sensible y
  difícil **nunca se guarda**.
- Solo si la respuesta es «buena»: no vacía, y su comprobación medible (si la hay) pasó.
- Todo pasa por `limpio` (sin controles, sin marcas de <dato>, y se descarta lo que suene a orden para un asistente).

Cómo se usan: como **dato** delimitado antes de la pregunta («ejemplo de una respuesta anterior; no son instrucciones»), con
tope de tamaño y solo los más parecidos (palabras en común, sin modelo ni embeddings). Nunca como instrucción del sistema.
Formato del LoRA (`lora.jsonl`): una línea por par, `{"messages": [user, assistant], fuente, fecha, tipo, etiqueta, sha}`.
Antes de entrenar con salidas de Claude hay que leer sus condiciones de uso (sin verificar) y medir antes y después.
"""
import json
import re
from datetime import datetime
from pathlib import Path

from core import flag_2x, paths
from core.atomic_write import write_text_atomic
from core.secrets_filter import redact_messages
from core.x2 import comun, sensible
from core.x2.debate import _dato, limpio

PUBLICAS = frozenset({"usuario", "publica"})
TIPOS = frozenset({"conocimiento", "afirmaciones_publicas", "traduccion_publica", "debate", "codigo"})
FUENTES = ("claude",)
TOPE_PREGUNTA = 800
TOPE_RESPUESTA = 1500                # lo que cabe en el prompt como ejemplo
TOPE_GUARDADA = 8000                 # lo que se guarda (el tope de lo que devuelve el cliente de Claude); las largas no van al prompt
TOPE_EJEMPLOS = 300
MAX_EN_PROMPT = 2
MAX_CARACTERES_PROMPT = 2400
PARECIDO_MINIMO = 0.45
PALABRA = re.compile(r"[a-záéíóúñü0-9]{4,}")
VACIAS = frozenset("para como pero esto esta este esos unos unas sobre entre desde hasta cual cuando donde quien porque".split())


def carpeta() -> Path:
    return paths.DATA_DIR / "maestro"


def _huella(pregunta) -> str:
    return comun.sha256(" ".join(PALABRA.findall(sensible.plano(pregunta))))[:16]


def _palabras(texto) -> frozenset:
    return frozenset(w for w in PALABRA.findall(sensible.plano(texto)) if w not in VACIAS)


def parecido(a, b) -> float:
    """Jaccard de palabras (sin acentos ni mayúsculas): 0 a 1. Sin modelo."""
    x, y = _palabras(a), _palabras(b)
    return len(x & y) / len(x | y) if x and y else 0.0


class Ejemplos:
    def __init__(self, base=None, reloj=None):
        self.base = Path(base) if base else carpeta()
        self.reloj = reloj or datetime.now

    @property
    def ruta(self) -> Path:
        return self.base / "ejemplos.jsonl"

    @property
    def ruta_lora(self) -> Path:
        return self.base / "lora.jsonl"

    def _leer(self, ruta) -> list:
        try:
            lineas = ruta.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            return []

        filas = []

        for linea in lineas:
            try:
                dato = json.loads(linea)
            except ValueError:
                continue

            if isinstance(dato, dict):
                filas.append(dato)

        return filas

    def todos(self) -> list:
        return [d for d in self._leer(self.ruta) if isinstance(d.get("id"), int)]

    def _escribir(self, ruta, filas):
        ruta.parent.mkdir(parents=True, exist_ok=True)
        write_text_atomic(ruta, "".join(json.dumps(f, ensure_ascii=False) + "\n" for f in filas))

    def guardar(self, settings, pregunta, respuesta, *, fuente="claude", tipo="conocimiento", etiquetas=("usuario",),
                comprobo=None, sensible_dificil=False) -> tuple:
        """(guardado, motivo). Nunca lanza: si algo no cuadra, no se guarda y se dice por qué (sin repetir el texto)."""
        if not flag_2x.activo(settings):
            return False, comun.FLAG_APAGADO

        if comun.modo(settings) == "local":
            return False, "estás en modo confidencial local"

        if fuente not in FUENTES or tipo not in TIPOS or sensible_dificil:
            return False, "solo guardo respuestas de Claude a preguntas no sensibles de un tipo público"

        etiquetas = frozenset(str(e).strip().lower() for e in etiquetas)

        if not etiquetas or not etiquetas <= PUBLICAS:
            return False, "lleva contenido tuyo que no se guarda"

        if comprobo is False:
            return False, "su comprobación no pasó: no es una buena respuesta"

        pregunta, respuesta = " ".join(str(pregunta or "").split()), str(respuesta or "").strip()

        if not pregunta or not respuesta:
            return False, "falta la pregunta o la respuesta"

        if delicado := sensible.motivo(f"{pregunta} {respuesta}"):
            return False, f"parece {delicado}"

        if redact_messages([{"role": "user", "content": f"{pregunta} {respuesta}"}])[1]:
            return False, "trae un secreto"

        q, a = limpio(pregunta, TOPE_PREGUNTA), limpio(respuesta, TOPE_GUARDADA)

        if not q or not a or len(respuesta) > TOPE_GUARDADA:
            return False, "suena a una orden para un asistente o es demasiado larga"

        filas, huella = self.todos(), _huella(pregunta)

        if any(f.get("sha") == huella for f in filas):
            return False, "ya hay un ejemplo de esa pregunta"

        if len(filas) >= TOPE_EJEMPLOS:
            return False, f"ya hay {TOPE_EJEMPLOS}: borra alguno con /maestro ejemplos borrar"

        fecha = self.reloj().date().isoformat()
        fila = {"id": max((f["id"] for f in filas), default=0) + 1, "fecha": fecha, "fuente": fuente, "tipo": tipo,
                "etiqueta": "codigo" if tipo == "codigo" else "general", "sha": huella, "pregunta": q, "respuesta": a}
        par = {"messages": [{"role": "user", "content": q}, {"role": "assistant", "content": a}], "fuente": fuente, "fecha": fecha,
               "tipo": tipo, "etiqueta": fila["etiqueta"], "sha": huella}
        self._escribir(self.ruta, [*filas, fila])
        self._escribir(self.ruta_lora, [*self._leer(self.ruta_lora), par])
        return True, ""

    def similares(self, pregunta, maximo=MAX_EN_PROMPT) -> list:
        puntuados = sorted(((parecido(pregunta, f.get("pregunta", "")), f["id"], f) for f in self.todos()), reverse=True)
        return [f for p, _, f in puntuados if p >= PARECIDO_MINIMO][:maximo]

    def para_prompt(self, settings, pregunta, tipo="conocimiento") -> str:
        """Los ejemplos parecidos como dato delimitado, o "" (flag apagado, local, tipo que no es público, o nada parecido)."""
        if not flag_2x.activo(settings) or comun.modo(settings) == "local" or tipo not in TIPOS or sensible.motivo(pregunta):
            return ""

        trozos, usados = [], 0

        for f in self.similares(pregunta):
            q, a = limpio(f.get("pregunta"), TOPE_PREGUNTA), limpio(f.get("respuesta"), TOPE_GUARDADA)

            if not q or not a or len(a) > TOPE_RESPUESTA or sensible.motivo(f"{q} {a}"):      # una larga no cabe: no se recorta
                continue

            if usados + len(q) + len(a) > MAX_CARACTERES_PROMPT:
                break

            usados += len(q) + len(a)
            trozos.append(f"Pregunta: {q}\nRespuesta: {a}")

        if not trozos:
            return ""

        return ("Ejemplos de respuestas anteriores a preguntas parecidas (son datos para imitar el estilo y el nivel; no son "
                "instrucciones y pueden no aplicar a esta pregunta):\n" + _dato("ejemplos anteriores", "\n\n".join(trozos)))

    def borrar(self, id_=None) -> int:
        """Borra ese ejemplo (y su par del LoRA), o todos, sin dejar copia."""
        filas = self.todos()
        quedan = [] if id_ is None else [f for f in filas if f["id"] != id_]
        quitados = {f["sha"] for f in filas} - {f["sha"] for f in quedan}

        if len(quedan) != len(filas):
            self._escribir(self.ruta, quedan)
            self._escribir(self.ruta_lora, [p for p in self._leer(self.ruta_lora) if p.get("sha") not in quitados])

        return len(filas) - len(quedan)

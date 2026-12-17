"""Maestro y alumno (2.x, flag asia_2_x). Diseño en 2x_DISENO.md, sección 19. Comando: /maestro.

Cada corrección es un par error → corrección con su lección, en `data/maestro/correcciones.jsonl` (fuera de git).

- **Nunca** lo emocional ni lo confidencial: ni con etiquetas que no sean públicas, ni en modo confidencial «local»,
  ni si el texto lo parece (core/x2/sensible.py, la misma vara que los niveles y el debate).
- Lo que escriba un maestro es **dato**: nace «propuesta» y solo lo que apruebas tú con `/maestro aprobar` llega a
  `lecciones()`. Hoy ningún prompt las usa.
- El maestro que revisa lo pone quien llama (en las pruebas, uno falso). Asia no conecta ninguno: no sale nada.
- Lo ves, lo apruebas y lo borras tú; no hay copias ocultas.
"""
import json
import re
from datetime import datetime
from pathlib import Path

from core import flag_2x, paths
from core.atomic_write import write_text_atomic
from core.x2 import comun, sensible
from core.x2.debate import SIN_ORDENES, _dato, limpio

ETIQUETAS = ("general", "codigo")
PUBLICAS = frozenset({"usuario", "publica"})
CAMPOS = ("error", "correccion", "leccion")
TOPE_CAMPO = 500
TOPE_PARES = 500
PROPUESTA, APROBADA = "propuesta", "aprobada"
NO_SE_GUARDA = "No lo guardo"


def ruta_por_defecto() -> Path:
    return paths.DATA_DIR / "maestro" / "correcciones.jsonl"


class Rechazo(ValueError):
    """Por qué no se guardó. El mensaje nunca trae el texto."""


class Banco:
    def __init__(self, ruta=None, reloj=None):
        self.ruta = Path(ruta) if ruta else ruta_por_defecto()
        self.reloj = reloj or datetime.now

    def _lineas(self) -> list:
        """[(dict o None, línea original)]: una línea que no se entiende se conserva tal cual."""
        try:
            texto = self.ruta.read_text(encoding="utf-8")
        except FileNotFoundError:
            return []

        filas = []

        for linea in texto.splitlines():
            try:
                dato = json.loads(linea)
                dato = dato if isinstance(dato, dict) and type(dato.get("id")) is int else None
            except ValueError:
                dato = None

            if linea.strip():
                filas.append((dato, linea))

        return filas

    def pares(self) -> list:
        return [d for d, _ in self._lineas() if d is not None]

    def _escribir(self, filas):
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        write_text_atomic(self.ruta, "".join(f"{linea}\n" for _, linea in filas))

    def anotar(self, settings, error, correccion, leccion, *, fuente="tú", etiqueta="general",
               etiquetas=("usuario",)) -> dict:
        """Guarda una propuesta, o lanza Rechazo."""
        if not flag_2x.activo(settings):
            raise Rechazo(comun.FLAG_APAGADO)

        if comun.modo(settings) == "local":
            raise Rechazo("estás en modo confidencial local")

        etiquetas = frozenset(str(e).strip().lower() for e in etiquetas)

        if not etiquetas or not etiquetas <= PUBLICAS:
            raise Rechazo("lleva contenido tuyo que no se guarda")

        textos = {c: " ".join(str(v or "").split()) for c, v in zip(CAMPOS, (error, correccion, leccion))}

        if delicado := sensible.motivo(" · ".join(textos.values())):
            raise Rechazo(f"parece {delicado}")

        textos = {c: limpio(v, TOPE_CAMPO) for c, v in textos.items()}       # vacío si suena a orden

        if not all(textos.values()):
            raise Rechazo("faltan el error, la corrección o la lección (o suenan a una orden para un asistente)")

        filas = self._lineas()
        pares = [d for d, _ in filas if d is not None]

        if len(pares) >= TOPE_PARES:
            raise Rechazo(f"ya hay {TOPE_PARES}: borra alguna")

        par = {"id": max((d["id"] for d in pares), default=0) + 1, "fecha": self.reloj().date().isoformat(),
               "fuente": str(fuente)[:40], "etiqueta": etiqueta if etiqueta in ETIQUETAS else "general",
               "estado": PROPUESTA, **textos}
        self._escribir([*filas, (par, json.dumps(par, ensure_ascii=False))])
        return par

    def aprobar(self, id_: int) -> bool:
        filas, hecho = self._lineas(), False

        for i, (dato, _) in enumerate(filas):
            if dato is not None and dato["id"] == id_:
                dato = {**dato, "estado": APROBADA}
                filas[i], hecho = (dato, json.dumps(dato, ensure_ascii=False)), True

        if hecho:
            self._escribir(filas)

        return hecho

    def borrar(self, id_=None) -> int:
        """Borra ese par, o todo (id_=None), sin dejar copia."""
        filas = self._lineas()
        quedan = [] if id_ is None else [(d, linea) for d, linea in filas if d is None or d["id"] != id_]

        if len(quedan) != len(filas):
            self._escribir(quedan)

        return len(filas) - len(quedan)

    def lecciones(self, etiqueta="general") -> str:
        """Lo aprobado, como dato delimitado para un prompt; "" si no hay nada."""
        lineas = [limpio(d.get("leccion"), TOPE_CAMPO) for d in self.pares()
                  if d.get("estado") == APROBADA and d.get("etiqueta") == etiqueta]
        lineas = [f"- {t}" for t in lineas if t and not sensible.motivo(t)]
        return _dato("lecciones aprobadas", "\n".join(lineas)) if lineas else ""


def revisar(settings, maestro, pregunta, respuesta, banco, *, fuente="maestro", etiqueta="general",
            etiquetas=("usuario",)):
    """Un maestro (chat(prompt)->str) revisa la respuesta del alumno. Devuelve la propuesta guardada o None.

    Solo un maestro que declare `local = True`: aquí no hay vista previa ni «sí», así que nada puede salir.

    Antes de dárselo al maestro se comprueba que se podría guardar: lo delicado no se revisa."""
    if not flag_2x.activo(settings) or comun.modo(settings) == "local" or getattr(maestro, "local", None) is not True:
        return None

    if not frozenset(etiquetas) <= PUBLICAS or sensible.motivo(f"{pregunta} {respuesta}"):
        return None

    prompt = (f"Eres el maestro. {SIN_ORDENES} Revisa la respuesta del alumno. Contesta SOLO JSON: "
              '{"hay_error": false, "error": "…", "correccion": "…", "leccion": "una frase"}.\n'
              f"{_dato('pregunta', limpio(pregunta, 2000))}\n{_dato('alumno', limpio(respuesta, 4000))}")

    try:
        texto = str(maestro(prompt))
        datos = json.loads(texto[texto.find("{"):texto.rfind("}") + 1])

        if datos.get("hay_error") is not True:
            return None

        return banco.anotar(settings, datos.get("error"), datos.get("correccion"), datos.get("leccion"),
                            fuente=fuente, etiqueta=etiqueta, etiquetas=etiquetas)
    except Exception:                   # sin JSON, maestro caído o par rechazado: no se guarda nada
        return None


USO = ("Uso: /maestro · /maestro anotar [codigo] <error> || <corrección> || <lección> · /maestro aprobar <número> · "
       "/maestro borrar <número>|todo · /maestro ejemplos [borrar <número>|todo]")
_NUMERO = re.compile(r"\d{1,6}")


def comando_maestro(brain, resto, engine, ask) -> str:
    banco = getattr(brain, "banco_maestro", None) or Banco()
    accion, _, cola = resto.strip().partition(" ")
    accion, cola = accion.lower() or "listar", cola.strip()

    if accion == "ejemplos":
        return _ejemplos(brain, cola)

    if accion == "listar" and not cola:
        pares = banco.pares()

        if not pares:
            return f"No hay correcciones guardadas. {USO}"

        return "\n".join(f"{p['id']}. [{p.get('estado')}, {p.get('etiqueta')}] {limpio(p.get('error'), 120)} → "
                         f"{limpio(p.get('correccion'), 120)}" for p in pares[-30:])

    if accion == "anotar":
        etiqueta, _, sigue = cola.partition(" ")
        etiqueta, cola = (etiqueta.lower(), sigue) if etiqueta.lower() == "codigo" else ("general", cola)
        partes = [p.strip() for p in cola.split("||")]

        if len(partes) != 3:
            return USO

        try:
            par = banco.anotar(brain.settings, *partes, etiqueta=etiqueta)
        except Rechazo as motivo:
            return f"{NO_SE_GUARDA}: {motivo}."

        return f"Guardada como propuesta {par['id']}. No se usa hasta que escribas /maestro aprobar {par['id']}."

    if accion == "aprobar" and _NUMERO.fullmatch(cola):
        return f"Aprobada la {cola}." if banco.aprobar(int(cola)) else f"No hay ninguna corrección {cola}."

    if accion == "borrar" and (cola.lower() == "todo" or _NUMERO.fullmatch(cola)):
        cuantas = banco.borrar(None if cola.lower() == "todo" else int(cola))
        return f"Borradas: {cuantas}."

    return USO


def _ejemplos(brain, cola) -> str:
    """Los ejemplos que Claude dejó (core/x2/ejemplos.py): verlos y borrarlos es tuyo."""
    from core.x2.ejemplos import Ejemplos

    banco = getattr(brain, "ejemplos_2x", None) or Ejemplos()
    accion, _, numero = cola.strip().partition(" ")

    if accion.lower() == "borrar" and (numero.strip().lower() == "todo" or _NUMERO.fullmatch(numero.strip())):
        return f"Borrados: {banco.borrar(None if numero.strip().lower() == 'todo' else int(numero))}."

    if accion:
        return USO

    filas = banco.todos()

    if not filas:
        return "No hay ejemplos guardados de Claude."

    return "\n".join(f"{f['id']}. [{f.get('tipo')}] {limpio(f.get('pregunta'), 100)}" for f in filas[-30:]) + \
        f"\n({len(filas)} en data/maestro/ejemplos.jsonl; los pares del LoRA, en lora.jsonl. Borra con /maestro ejemplos borrar <n>|todo)"

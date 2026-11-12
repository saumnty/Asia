"""Programación (2.0, bloque 4): recordatorios y acciones a una hora, persistentes.

No es lo mismo que los "pendientes" de 1.0 (core/tasks.py): aquí las cosas ocurren a una hora.
Brain todavía no lo usa: el punto de entrada es `manejar(texto, ...)`, que devuelve None mientras
el flag `asia_2_0` esté apagado (por defecto).

- Un recordatorio solo se avisa. Una acción se ejecuta únicamente si el motor de permisos la permite
  en ese momento CON NADIE PRESENTE (lo que preguntaría se niega y queda como "necesita tu sí").
- Crear o borrar un programado es escribir: pasa por el motor. Una acción se autoriza también al
  crearla (con quien esté presente), así que dinero o red se preguntan entonces, nunca después.
- El reloj se inyecta (`ahora`); nada duerme ni espera. Quien llame a `tick` decide cada cuánto.
- El registro de corridas (logs/programacion.jsonl) guarda id, tipo, hora y resultado; nunca el texto.

    /programar <frase>: <texto>    ej.: /programar en 10 minutos: sacar la ropa
    /programados                   lista lo activo
    /desprogramar <id>             quita uno
"""
import json
import os
import re
import unicodedata
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path

from core import paths
from core.atomic_write import write_json_atomic
from core.permissions import Request

FLAG = "asia_2_0"
FORMATO = "%Y-%m-%dT%H:%M:%S"
DIAS = {"lunes": 0, "martes": 1, "miercoles": 2, "jueves": 3, "viernes": 4, "sabado": 5, "domingo": 6}
UNIDADES = {"minuto": "minutos", "minutos": "minutos", "hora": "horas", "horas": "horas"}


def habilitada(settings) -> bool:
    getter = getattr(settings, "get", None)
    return bool(getter(FLAG, False)) if getter else False


@dataclass
class Programado:
    id: str
    tipo: str                       # "recordatorio" | "accion"
    texto: str
    cuando: datetime                # hora local de la próxima vez
    repetir: str | None = None      # None | "diario" | "semanal" | "cada N minutos" | "cada N horas"
    accion: tuple | None = None     # (herramienta, accion, objetivo) para el motor
    creado: datetime | None = None
    ultima_vez: datetime | None = None
    activo: bool = True

    def a_dict(self) -> dict:
        d = asdict(self)
        for campo in ("cuando", "creado", "ultima_vez"):
            d[campo] = d[campo].strftime(FORMATO) if d[campo] else None
        d["accion"] = list(self.accion) if self.accion else None
        return d

    @classmethod
    def de_dict(cls, d: dict) -> "Programado":
        def fecha(v):
            return datetime.strptime(v, FORMATO) if v else None

        accion = tuple(str(x) for x in d["accion"]) if d.get("accion") else None
        if d["tipo"] not in ("recordatorio", "accion") or (accion is not None and len(accion) != 3):
            raise ValueError("programado inválido")
        return cls(str(d["id"]), d["tipo"], str(d["texto"]), fecha(d["cuando"]), d.get("repetir"), accion,
                   fecha(d.get("creado")), fecha(d.get("ultima_vez")), bool(d.get("activo", True)))


# ---------------------------------------------------------------- frases en español

def _norm(texto: str) -> str:
    sin = unicodedata.normalize("NFD", texto.lower())
    sin = "".join(c for c in sin if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", sin).strip(" .,;")


def _hora(h: str, m: str | None):
    hh, mm = int(h), int(m or 0)
    return (hh, mm) if 0 <= hh <= 23 and 0 <= mm <= 59 else None


def _intervalo(n: int, unidad: str) -> timedelta:
    return timedelta(minutes=n) if unidad == "minutos" else timedelta(hours=n)


def interpretar(frase: str, ahora: datetime):
    """(cuando, repetir) o None si no se entiende. Nunca adivina: "hoy a las 8" ya pasada es None."""
    f = _norm(frase or "")
    hora = r"a las (\d{1,2})(?::(\d{2}))?"

    if m := re.fullmatch(r"en (\d+) (minutos?|horas?)", f):
        n = int(m[1])
        return (ahora + _intervalo(n, UNIDADES[m[2]]), None) if n > 0 else None

    if m := re.fullmatch(r"cada (\d+) (minutos?|horas?)", f):
        n, u = int(m[1]), UNIDADES[m[2]]
        return (ahora + _intervalo(n, u), f"cada {n} {u}") if n > 0 else None

    if m := re.fullmatch(rf"(hoy|manana) {hora}", f):
        h = _hora(m[2], m[3])
        if not h:
            return None
        dia = ahora.replace(hour=h[0], minute=h[1], second=0, microsecond=0)
        if m[1] == "manana":
            dia += timedelta(days=1)
        return (dia, None) if dia > ahora else None

    if m := re.fullmatch(rf"(?:el|cada) ({'|'.join(DIAS)}) {hora}", f):
        h = _hora(m[2], m[3])
        if not h:
            return None
        dia = ahora.replace(hour=h[0], minute=h[1], second=0, microsecond=0)
        dia += timedelta(days=(DIAS[m[1]] - dia.weekday()) % 7)
        if dia <= ahora:
            dia += timedelta(days=7)
        return dia, ("semanal" if f.startswith("cada") else None)

    if m := re.fullmatch(rf"(?:todos los dias|cada dia) {hora}", f):
        h = _hora(m[1], m[2])
        if not h:
            return None
        dia = ahora.replace(hour=h[0], minute=h[1], second=0, microsecond=0)
        return (dia if dia > ahora else dia + timedelta(days=1)), "diario"

    return None


def _paso(repetir: str):
    if repetir == "diario":
        return timedelta(days=1)
    if repetir == "semanal":
        return timedelta(days=7)
    m = re.fullmatch(r"cada (\d+) (minutos|horas)", repetir or "")
    return _intervalo(int(m[1]), m[2]) if m and int(m[1]) > 0 else None


def siguiente(cuando: datetime, repetir: str, ahora: datetime):
    """(próxima vez > ahora, cuántas veces se perdieron además de la que tocaba)."""
    paso = _paso(repetir)
    if paso is None:
        return None, 0
    saltos = (ahora - cuando) // paso + 1
    return cuando + paso * saltos, max(0, saltos - 1)


# ---------------------------------------------------------------- almacén

class Almacen:
    """JSON atómico. Si está roto no se pisa: se mueve a .roto, se guarda el error y se empieza vacío."""

    def __init__(self, ruta=None):
        self.ruta = Path(ruta or paths.SCHEDULE_FILE)
        self.error: str | None = None

    def cargar(self) -> list[Programado]:
        if not self.ruta.exists():
            return []
        try:
            datos = json.loads(self.ruta.read_text(encoding="utf-8"))
            return [Programado.de_dict(d) for d in datos["programados"]]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            destino = self.ruta.with_name(self.ruta.name + ".roto")
            n = 1
            while destino.exists():
                n += 1
                destino = self.ruta.with_name(f"{self.ruta.name}.roto{n}")
            os.replace(self.ruta, destino)
            self.error = f"{self.ruta.name} estaba roto ({type(exc).__name__}); copia en {destino.name}"
            return []

    def guardar(self, lista: list[Programado]):
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(self.ruta, {"programados": [p.a_dict() for p in lista]})


# ---------------------------------------------------------------- programador

class Programador:
    """ejecutor(herramienta, accion, objetivo) -> str se inyecta (el real lo conecta quien lo use)."""

    def __init__(self, engine, ejecutor=None, ruta=None, registro=None, reloj=None):
        self.engine = engine
        self.ejecutor = ejecutor
        self.almacen = Almacen(ruta)
        self.registro = Path(registro or paths.SCHEDULE_LOG_FILE)
        self.reloj = reloj or datetime.now

    def listar(self) -> list[Programado]:
        return [p for p in self.almacen.cargar() if p.activo]

    def crear(self, frase: str, texto: str, accion=None, ask=None):
        """(Programado, mensaje) o (None, motivo). Pasa por el motor al crear."""
        ahora = self.reloj()
        texto = " ".join((texto or "").split())
        if not texto:
            return None, "Falta el texto."
        cuando = interpretar(frase, ahora)
        if cuando is None:
            return None, f"No entendí cuándo: «{frase}»."
        if accion is not None and (len(accion) != 3 or not all(isinstance(x, str) and x for x in accion[:2])):
            return None, "La acción debe ser (herramienta, accion, objetivo)."

        if not self.engine.authorize(Request("programacion", "crear", texto[:60], nivel="escribir"), ask).permitido:
            return None, "No tengo permiso para programar eso."
        if accion is not None and not self.engine.authorize(Request(*accion), ask).permitido:
            return None, "No tengo permiso para esa acción: no la programo."

        lista = self.almacen.cargar()
        nuevo_id = str(1 + max([int(p.id) for p in lista if p.id.isdigit()] or [0]))
        p = Programado(nuevo_id, "accion" if accion else "recordatorio", texto, cuando[0], cuando[1],
                       tuple(accion) if accion else None, ahora)
        lista.append(p)
        self.almacen.guardar(lista)
        return p, f"Programado #{p.id} para {p.cuando:%d/%m %H:%M}" + (f" ({p.repetir})." if p.repetir else ".")

    def borrar(self, id_: str, ask=None) -> str:
        lista = self.almacen.cargar()
        p = next((x for x in lista if x.id == id_ and x.activo), None)
        if p is None:
            return f"No hay un programado #{id_}."
        if not self.engine.authorize(Request("programacion", "borrar", f"#{id_}", nivel="escribir"), ask).permitido:
            return "No tengo permiso para quitarlo."
        self.almacen.guardar([x for x in lista if x.id != id_])
        return f"Quité el programado #{id_}."

    def vencidos(self, ahora: datetime) -> list[Programado]:
        return [p for p in self.almacen.cargar() if p.activo and p.cuando <= ahora]

    def tick(self, ahora: datetime, engine=None, ask=None) -> list[dict]:
        """Procesa lo que toca. Devuelve avisos {id, tipo, texto, estado, mensaje, perdidas}; estado:
        aviso | ejecutada | necesita_si | error. `ask` se ignora a propósito: nadie está presente."""
        engine = engine or self.engine
        lista = self.almacen.cargar()
        avisos = []
        for p in lista:
            if not (p.activo and p.cuando <= ahora):
                continue
            perdidas = 0
            if p.repetir:
                p.cuando, perdidas = siguiente(p.cuando, p.repetir, ahora)
            else:
                p.activo = False
            p.ultima_vez = ahora
            estado, mensaje = self._correr(p, engine)
            if perdidas:
                mensaje += f" (se perdieron {perdidas} más mientras estuvo apagado; cuento una sola vez)"
            avisos.append({"id": p.id, "tipo": p.tipo, "texto": p.texto, "estado": estado,
                           "mensaje": mensaje, "perdidas": perdidas})
            self._registrar(p, ahora, estado)
        if avisos:
            self.almacen.guardar([p for p in lista if p.activo])
        return avisos

    def _correr(self, p: Programado, engine):
        if p.tipo == "recordatorio":
            return "aviso", f"Recordatorio: {p.texto}"
        previo = engine.attended
        engine.attended = False                 # corrida programada: lo que preguntaría se niega
        try:
            permitido = engine.authorize(Request(*p.accion), None).permitido
        finally:
            engine.attended = previo
        if not permitido:
            return "necesita_si", f"Necesito tu sí para: {p.texto}"
        if self.ejecutor is None:
            return "error", f"No hay ejecutor para: {p.texto}"
        try:
            salida = self.ejecutor(*p.accion)
        except Exception as exc:
            return "error", f"Falló «{p.texto}»: {type(exc).__name__}"
        return "ejecutada", f"Hecho: {p.texto}" + (f" ({salida})" if salida else "")

    def _registrar(self, p: Programado, ahora: datetime, resultado: str):
        self.registro.parent.mkdir(parents=True, exist_ok=True)
        linea = {"id": p.id, "tipo": p.tipo, "hora": ahora.strftime(FORMATO), "resultado": resultado}
        with open(self.registro, "a", encoding="utf-8") as f:
            f.write(json.dumps(linea, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- comandos de texto

def manejar(texto: str, programador: Programador, settings=None, ask=None) -> str | None:
    """None si el flag está apagado o el texto no es de estos comandos."""
    if not habilitada(settings):
        return None
    partes = (texto or "").strip().split(None, 1)
    if not partes:
        return None
    nombre, resto = partes[0].lower(), (partes[1].strip() if len(partes) > 1 else "")

    if nombre == "/programar":
        corte = re.search(r":\s", resto + " ")        # el primer ":" seguido de espacio (18:30 no corta)
        frase, cuerpo = (resto[:corte.start()], resto[corte.end():]) if corte else (resto, "")
        if not cuerpo.strip():
            return "Uso: /programar <frase>: <texto>   (ej. /programar en 10 minutos: sacar la ropa)"
        return programador.crear(frase, cuerpo, ask=ask)[1]

    if nombre == "/programados":
        activos = programador.listar()
        if programador.almacen.error:
            return f"Aviso: {programador.almacen.error}."
        if not activos:
            return "No hay nada programado."
        return "\n".join(f"#{p.id} {p.cuando:%d/%m %H:%M}" + (f" ({p.repetir})" if p.repetir else "")
                         + f" [{p.tipo}] {p.texto}" for p in sorted(activos, key=lambda x: x.cuando))

    if nombre == "/desprogramar":
        return programador.borrar(resto.lstrip("#"), ask) if resto else "Uso: /desprogramar <id>"

    return None

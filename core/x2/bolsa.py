"""Q · /bolsa: SOLO asesora. Nunca compra ni vende: no hay órdenes, ni brókeres, ni claves de bróker (solo con asia_2_x).

    /bolsa <SÍMBOLO> | comparar <A> <B> | estado

Los datos salen de un `Proveedor`. Hoy solo está `ProveedorSimulado` (cifras inventadas, deterministas, marcadas SIMULADO);
uno real se inyecta (`brain.proveedor_bolsa`) declarando `red = True`: entonces cada consulta pasa por el motor de permisos
(nivel red), el modo local la corta y solo sale el símbolo. Tus posiciones, saldos o metas no se piden ni se guardan.
Tope de consultas al día (settings "bolsa_2x": {"consultas_dia": 20}). Cada respuesta lleva fuente, fecha y el aviso.
"""
import json
import math
import random
import re
from dataclasses import dataclass
from datetime import date, timedelta

from core import paths
from core.atomic_write import write_json_atomic
from core.permissions import RED, Request
from core.x2 import comun

AVISO = "No es consejo financiero. Asia no compra ni vende nada: la decisión es tuya."
USO = "Uso: /bolsa <SÍMBOLO> | comparar <A> <B> | estado. Solo informa; no compra ni vende."
NO_OPERA = "Asia solo asesora: no compra, no vende, no transfiere y no se conecta a ningún bróker."
SIMBOLO = re.compile(r"^[A-Z0-9]{1,8}([.\-][A-Z]{1,4})?$")
ORDENES = frozenset({"comprar", "compra", "vender", "vende", "buy", "sell", "orden", "order", "transferir", "operar", "invertir"})
TOPE_DEFECTO = 20
TOPE_MAXIMO = 500
DIAS = 30


@dataclass
class Cotizacion:
    simbolo: str
    precio: float
    moneda: str
    fecha: str
    cierres: tuple          # del más antiguo al más reciente
    fuente: str


class ProveedorSimulado:
    """Interfaz de un proveedor: `nombre`, `red` y `cotizacion(simbolo) -> Cotizacion`."""
    nombre = "SIMULADO (cifras inventadas)"
    red = False

    def __init__(self, hoy=date.today):
        self.hoy = hoy

    def cotizacion(self, simbolo: str) -> Cotizacion:
        azar = random.Random(f"asia:{simbolo}")          # la misma cifra siempre para el mismo símbolo
        precio, cierres = azar.uniform(10, 500), []
        for _ in range(DIAS):
            precio *= 1 + azar.uniform(-0.03, 0.03)
            cierres.append(round(precio, 2))
        return Cotizacion(simbolo, cierres[-1], "USD", (self.hoy() - timedelta(days=1)).isoformat(), tuple(cierres), self.nombre)


def tope(settings) -> int:
    valor = settings.get("bolsa_2x") if hasattr(settings, "get") else None
    n = valor.get("consultas_dia") if isinstance(valor, dict) else None
    return min(n, TOPE_MAXIMO) if isinstance(n, int) and not isinstance(n, bool) and n >= 0 else TOPE_DEFECTO


def usadas(hoy: str) -> int:
    try:
        datos = json.loads(paths.BOLSA_COUNTER_FILE.read_text(encoding="utf-8"))
        return int(datos["n"]) if datos.get("fecha") == hoy else 0
    except FileNotFoundError:
        return 0
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return TOPE_MAXIMO                   # un contador roto no regala consultas


def _contar(hoy: str, n: int):
    paths.BOLSA_COUNTER_FILE.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(paths.BOLSA_COUNTER_FILE, {"fecha": hoy, "n": n})


def _valida(c, simbolo) -> bool:
    numeros = [c.precio, *c.cierres] if isinstance(c, Cotizacion) else []
    return (bool(numeros) and c.simbolo == simbolo and len(c.cierres) >= 2
            and all(isinstance(x, (int, float)) and math.isfinite(x) and x > 0 for x in numeros))


def resumen(c: Cotizacion) -> str:
    """Cifras calculadas por el código, sin modelo y sin recomendar nada."""
    ini, fin = c.cierres[0], c.cierres[-1]
    cambios = [b / a - 1 for a, b in zip(c.cierres, c.cierres[1:])]
    media = sum(cambios) / len(cambios)
    volatilidad = math.sqrt(sum((x - media) ** 2 for x in cambios) / len(cambios))
    limpio = lambda t: "".join(ch for ch in str(t) if ch.isprintable())[:60]
    return (f"{c.simbolo}: {c.precio:.2f} {limpio(c.moneda)} ({limpio(c.fecha)})\n"
            f"  {len(c.cierres)} cierres: {fin / ini - 1:+.1%}; rango {min(c.cierres):.2f}–{max(c.cierres):.2f}; "
            f"variación diaria típica {volatilidad:.1%}\n  Fuente: {limpio(c.fuente)}")


def consultar(settings, engine, simbolos, ask=None, proveedor=None, hoy=date.today) -> str:
    """Una o dos cotizaciones. Cada símbolo cuenta para el tope; lo que no cabe no se consulta."""
    if not comun.flag_2x.activo(settings):
        return comun.FLAG_APAGADO
    proveedor = proveedor or ProveedorSimulado(hoy)
    dia = hoy().isoformat()
    gastadas, limite = usadas(dia), tope(settings)
    if gastadas + len(simbolos) > limite:
        return f"Llevas {gastadas} de {limite} consultas de hoy (bolsa_2x.consultas_dia): no consulto más."
    if getattr(proveedor, "red", True):
        paso = comun.puerta(settings, engine, Request(
            "proveedor", "enviar", "bolsa", nivel=RED, origen="bolsa", etiquetas=frozenset({"usuario"}),
            detalle=f"Sale solo: {', '.join(simbolos)}", sha256=comun.sha256(",".join(simbolos)),
            pregunta=f"¿Consulto {', '.join(simbolos)} en el proveedor de datos?"), ask, red=True)
        if not paso:
            return paso.motivo or "No consulté nada."
    lineas = []
    for simbolo in simbolos:
        gastadas += 1
        _contar(dia, gastadas)              # antes de llamar: un fallo también cuenta
        try:
            c = proveedor.cotizacion(simbolo)
        except Exception as error:
            lineas.append(f"{simbolo}: el proveedor falló ({type(error).__name__}).")
            continue
        lineas.append(resumen(c) if _valida(c, simbolo) else f"{simbolo}: el proveedor devolvió datos que no cuadran.")
    return "\n".join([*lineas, AVISO])


def comando_bolsa(brain, resto, engine, ask) -> str:
    partes = str(resto or "").split()
    if not partes:
        return USO
    if any(p.lower().strip(",.!¿?") in ORDENES for p in partes):
        return f"{NO_OPERA}\n{AVISO}"
    if partes[0].lower() == "estado" and len(partes) == 1:
        nombre = getattr(getattr(brain, "proveedor_bolsa", None), "nombre", ProveedorSimulado.nombre)
        return f"Proveedor: {nombre}. Hoy: {usadas(date.today().isoformat())} de {tope(brain.settings)} consultas.\n{AVISO}"
    simbolos = partes[1:] if partes[0].lower() == "comparar" else partes
    if len(simbolos) != (2 if partes[0].lower() == "comparar" else 1):
        return USO
    simbolos = [s.upper() for s in simbolos]
    if not all(SIMBOLO.match(s) for s in simbolos):
        return "Eso no parece un símbolo (letras y números, como AAPL o WALMEX.MX).\n" + USO
    return consultar(brain.settings, engine, simbolos, ask, getattr(brain, "proveedor_bolsa", None))

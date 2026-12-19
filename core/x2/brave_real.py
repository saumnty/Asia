"""2.x · búsqueda real con Brave, con tope de consultas y de gasto, sobre core/x2/busqueda_web.py (solo con asia_2_x).

- La clave sale SOLO de BRAVE_API_KEY. Si falta (o el flag está apagado) no hay red: resultado simulado y vacío, sin
  inventar páginas. Una clave en la config se ignora y se avisa sin mostrarla.
- Tope duro: el contador cuenta cada petición ANTES de enviarla (también las que fallan) y corta al llegar al tope. Lo
  que pongas en settings["brave_2x"] solo puede bajar el techo (consultas_mes, usd_mes), nunca subirlo.
  Los techos son los del plan gratis que se supone (no verificado: confirma cuota y precio en tu cuenta de Brave).
- Un hecho solo se da por confirmado con al menos 2 fuentes de dominios independientes (busqueda_web) y nunca desde un
  resultado simulado.
"""
import json
import math
import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from core import flag_2x, paths
from core.web.busqueda import BRAVE_CLAVE, BRAVE_USD, BuscadorWeb
from core.x2 import busqueda_web as bw
from core.x2 import comun

TECHO_CONSULTAS_MES = 1000          # supuesto del plan gratis: sin verificar
TECHO_USD_MES = 0.0                 # gratis: ningún gasto; con 0 el tope que manda es el de consultas
ARCHIVO = paths.DATA_DIR / "brave" / "consumo.json"
SIN_CLAVE = "simulado: falta BRAVE_API_KEY en el entorno; no se hizo ninguna búsqueda"


class ErrorTope(Exception):
    pass


def _numero(valor, techo, por_defecto):
    """valor recortado a [0, techo]; None, texto o NaN valen por_defecto."""
    try:
        n = float(valor)
    except (TypeError, ValueError):
        return por_defecto

    return por_defecto if math.isnan(n) or n < 0 else min(n, techo)


class TopeBrave:
    """Cuenta consultas y dólares del mes en un archivo (el mes que cambia, reinicia)."""

    def __init__(self, archivo=None, consultas_mes=None, usd_mes=None, usd_por_consulta=BRAVE_USD, reloj=datetime.now):
        self.archivo = Path(archivo or ARCHIVO)
        self.consultas_mes = int(_numero(consultas_mes, TECHO_CONSULTAS_MES, TECHO_CONSULTAS_MES))
        self.usd_mes = _numero(usd_mes, TECHO_USD_MES, TECHO_USD_MES)
        self.usd_por_consulta = _numero(usd_por_consulta, 1.0, BRAVE_USD)
        self.reloj = reloj

    @classmethod
    def desde(cls, settings, archivo=None, reloj=datetime.now):
        c = settings.get("brave_2x") if hasattr(settings, "get") else None
        c = c if isinstance(c, dict) else {}
        return cls(archivo, c.get("consultas_mes"), c.get("usd_mes"), c.get("usd_por_consulta", BRAVE_USD), reloj)

    def _leer(self) -> dict:
        mes = self.reloj().strftime("%Y-%m")

        if not self.archivo.exists():
            return {"mes": mes, "consultas": 0, "usd": 0.0}

        try:
            datos = json.loads(self.archivo.read_text(encoding="utf-8"))
            consultas, usd = int(datos.get("consultas", 0)), float(datos.get("usd", 0.0))

            if consultas < 0 or usd < 0 or math.isnan(usd):
                raise ValueError
        except (OSError, ValueError, TypeError, AttributeError):
            raise ErrorTope("el archivo de consumo está dañado: no busco hasta que lo revises") from None   # falla cerrado

        return {"mes": mes, "consultas": consultas, "usd": usd} if datos.get("mes") == mes else \
            {"mes": mes, "consultas": 0, "usd": 0.0}

    def uso(self) -> dict:
        try:
            return self._leer()
        except ErrorTope:
            return {"mes": "", "consultas": self.consultas_mes, "usd": 0.0}      # dañado: se muestra como agotado

    def reservar(self):
        """Cuenta una consulta o lanza ErrorTope sin contarla si ya no cabe."""
        d = self._leer()
        costo = self.usd_por_consulta if self.usd_mes > 0 else 0.0

        if d["consultas"] + 1 > self.consultas_mes:
            raise ErrorTope(f"tope de {self.consultas_mes} consultas al mes")

        if costo and d["usd"] + costo > self.usd_mes + 1e-9:
            raise ErrorTope(f"tope de {self.usd_mes:.2f} USD al mes")

        d["consultas"] += 1
        d["usd"] = round(d["usd"] + costo, 6)
        self.archivo.parent.mkdir(parents=True, exist_ok=True)
        temporal = self.archivo.with_suffix(".tmp")
        temporal.write_text(json.dumps(d), encoding="utf-8")
        os.replace(temporal, self.archivo)


class TransporteConTope:
    """Cada get() pasa por el tope: no hay camino a Brave que no lo cuente."""

    def __init__(self, interior, tope: TopeBrave):
        self.interior, self.tope = interior, tope
        self.real = getattr(interior, "real", True)

    def get(self, *args, **kwargs):
        self.tope.reservar()
        return self.interior.get(*args, **kwargs)


@dataclass
class ResultadoBrave:
    informe: object = None
    simulado: bool = False
    motivo: str = ""
    uso: dict = field(default_factory=dict)

    @property
    def confirmado(self) -> bool:
        """Verdadero solo con búsqueda real y al menos 2 fuentes independientes."""
        return bool(self.informe and not self.simulado and self.informe.corroborada)


def buscar(settings, engine, consulta, ask=None, transporte=None, entorno=None, tope=None, n=8,
           *, etiquetas) -> ResultadoBrave:
    """`etiquetas` (obligatorio): la procedencia de la consulta. Quien llama la declara; no hay valor por defecto."""
    entorno = os.environ if entorno is None else entorno

    if not flag_2x.activo(settings):
        return ResultadoBrave(motivo=comun.FLAG_APAGADO, simulado=True)

    if not (entorno.get(BRAVE_CLAVE) or "").strip():
        return ResultadoBrave(motivo=SIN_CLAVE, simulado=True)

    tope = tope or TopeBrave.desde(settings)

    if transporte is None:
        from core.web.transporte import Transporte

        transporte = Transporte()

    config = settings.get("brave_2x") if hasattr(settings, "get") else None
    buscador = BuscadorWeb(["brave"], engine, None, TransporteConTope(transporte, tope),
                          {"brave_usd_por_consulta": 0.0}, entorno=entorno)      # el gasto lo cuenta el tope, no el libro
    informe = bw.buscar(settings, engine, buscador, consulta, ask, etiquetas=etiquetas, n=n, config=config if isinstance(config, dict) else None)
    cortado = any("tope de" in str(e) for e in [*informe.errores, *informe.negados])
    motivo = "tope alcanzado: no se hizo la búsqueda" if cortado else informe.motivo
    return ResultadoBrave(informe, False, motivo, tope.uso())


def _palabras(texto) -> set:
    return {p for p in re.findall(r"\w+", str(texto).casefold()) if len(p) >= 4}


def fuentes_que_lo_dicen(resultado: ResultadoBrave, hecho: str) -> list:
    """Dominios independientes cuyos resultados contienen TODAS las palabras (de 4+ letras) del hecho."""
    claves = _palabras(hecho)

    if not claves or not resultado.informe:
        return []

    return sorted({bw.dominio_base(r.url) for r in resultado.informe.resultados
                   if claves <= _palabras(f"{r.titulo} {r.resumen}")})


def afirmar(resultado: ResultadoBrave, hecho: str) -> str:
    """Un hecho se da por cierto solo con una búsqueda real y ≥2 dominios independientes que lo contengan."""
    fuentes = fuentes_que_lo_dicen(resultado, hecho) if resultado.confirmado else []

    if len(fuentes) >= bw.MINIMO_FUENTES:
        return f"Confirmado por {len(fuentes)} fuentes independientes: {hecho}"

    return f"No confirmado ({resultado.motivo or 'sin fuentes suficientes'}): {hecho}"

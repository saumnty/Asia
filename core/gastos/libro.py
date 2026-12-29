"""Libro de gastos: lo que cuesta dinero o cuota (proveedores externos, búsquedas de pago).

Archivo logs/gastos.jsonl (ruta inyectable): una línea por gasto con fecha, tipo, concepto corto, USD,
unidades y hash; nunca texto de mensajes ni claves. Las líneas con números NaN, infinitos o negativos se
ignoran al sumar; las líneas rotas, también.

Límites (config/defaults.json, "gastos"): {"usd_dia", "usd_mes", "busquedas_dia", "aviso"}. Los lee quien crea
el libro (`LibroGastos.desde_config`); el libro solo recibe el dict.
- Al llegar a cualquier tope, `puede` devuelve ok=False y quien llama debe negar (es nivel dinero).
- Sin ningún tope configurado, o con un tope en 0, se niega todo lo que cuesta ("sin presupuesto, se niega").
- Aviso al 80 % (parámetro "aviso"): una vez por día/mes y umbral, mientras viva el libro en memoria.
"""
import json
import math
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from core import paths
from core.secrets_filter import redact

TIPOS = ("proveedor", "busqueda")
CLAVES_TOPE = ("usd_dia", "usd_mes", "busquedas_dia")
AVISO_POR_DEFECTO = 0.8
MAX_CONCEPTO = 80
HEX = re.compile(r"^[0-9a-f]{8,64}$")
CONTROL = re.compile(r"[\x00-\x1f\x7f]+")


@dataclass
class Veredicto:
    ok: bool
    motivo: str = ""
    aviso: str | None = None


def _numero(valor, entero=False):
    """El número si es finito y no negativo; None si no (NaN, inf, negativo, texto, bool)."""
    if isinstance(valor, bool):
        return None
    try:
        numero = float(valor)
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(numero) or numero < 0:
        return None
    return int(numero) if entero else numero


class LibroGastos:
    def __init__(self, ruta=None, limites=None, reloj=None):
        self.ruta = Path(ruta) if ruta else None
        self.limites = dict(limites) if isinstance(limites, dict) else {}
        self.reloj = reloj or datetime.now
        self._avisados: set = set()
        self._memoria: list = []        # lo que no se pudo escribir: sigue contando durante la sesión

    @classmethod
    def desde_config(cls, config, ruta=None, reloj=None):
        limites = config.get("gastos") if isinstance(config, dict) else None
        return cls(ruta, limites, reloj)

    def _ruta(self) -> Path:
        return self.ruta or Path(paths.SPEND_FILE)

    # ---------------------------------------------------------------- límites

    def _topes(self) -> dict:
        topes = {}
        for clave in CLAVES_TOPE:
            valor = _numero(self.limites.get(clave))
            if valor is not None:
                topes[clave] = valor
        return topes

    def _umbral(self) -> float:
        valor = _numero(self.limites.get("aviso"))
        return valor if valor is not None and 0 < valor <= 1 else AVISO_POR_DEFECTO

    # ---------------------------------------------------------------- lectura

    def _lineas(self):
        ruta = self._ruta()
        try:
            texto = ruta.read_text(encoding="utf-8", errors="replace") if ruta.exists() else ""
        except OSError:
            texto = ""
        for linea in texto.splitlines():
            try:
                dato = json.loads(linea)
            except ValueError:
                continue
            if isinstance(dato, dict):
                yield dato
        yield from self._memoria

    def totales(self, ahora=None) -> dict:
        """usd_dia, usd_mes, busquedas_dia y, para la capa, llamadas_mes y tokens_mes de los externos."""
        ahora = ahora or self.reloj()
        dia, mes = ahora.strftime("%Y-%m-%d"), ahora.strftime("%Y-%m")
        total = {"usd_dia": 0.0, "usd_mes": 0.0, "busquedas_dia": 0, "llamadas_mes": 0, "tokens_mes": 0}

        for dato in self._lineas():
            fecha = str(dato.get("fecha", ""))
            usd = _numero(dato.get("usd"))
            unidades = _numero(dato.get("unidades", 1), entero=True)
            tokens_in, tokens_out = _numero(dato.get("tokens_in", 0), True), _numero(dato.get("tokens_out", 0), True)

            if usd is None or unidades is None or tokens_in is None or tokens_out is None:
                continue
            if not fecha.startswith(mes):
                continue

            total["usd_mes"] += usd
            if dato.get("externo"):
                total["llamadas_mes"] += 1
                total["tokens_mes"] += tokens_in + tokens_out
            if fecha.startswith(dia):
                total["usd_dia"] += usd
                if dato.get("tipo") == "busqueda":
                    total["busquedas_dia"] += unidades

        return total

    def por_concepto(self, prefijo, ahora=None) -> dict:
        """Lo gastado hoy y este mes en los conceptos que empiezan por `prefijo` (p. ej. «cloudflare:debate»): usd_dia, usd_mes,
        llamadas_dia. Sirve para topes por función; los números inválidos no cuentan."""
        ahora = ahora or self.reloj()
        dia, mes = ahora.strftime("%Y-%m-%d"), ahora.strftime("%Y-%m")
        total = {"usd_dia": 0.0, "usd_mes": 0.0, "llamadas_dia": 0}

        for dato in self._lineas():
            usd, fecha = _numero(dato.get("usd")), str(dato.get("fecha", ""))

            if usd is None or not str(dato.get("concepto", "")).startswith(prefijo) or not fecha.startswith(mes):
                continue

            total["usd_mes"] += usd
            if fecha.startswith(dia):
                total["usd_dia"] += usd
                total["llamadas_dia"] += 1

        return total

    def por_proveedor(self, ahora=None) -> list:
        """Lo de este mes por proveedor (o por lo que va antes de «:» en el concepto): [{"nombre", "usd", "llamadas"}]."""
        mes = (ahora or self.reloj()).strftime("%Y-%m")
        suma: dict = {}

        for dato in self._lineas():
            usd = _numero(dato.get("usd"))

            if usd is None or not str(dato.get("fecha", "")).startswith(mes):
                continue

            nombre = str(dato.get("proveedor") or str(dato.get("concepto", "")).partition(":")[0] or "otros")[:40]
            fila = suma.setdefault(nombre, {"nombre": nombre, "usd": 0.0, "llamadas": 0})
            fila["usd"] += usd
            fila["llamadas"] += 1

        return [{**f, "usd": round(f["usd"], 4)} for _, f in sorted(suma.items())]

    def tope_mes(self) -> float | None:
        return self._topes().get("usd_mes")

    def gastado(self) -> dict:
        total = self.totales()
        return {k: total[k] for k in CLAVES_TOPE}

    # ---------------------------------------------------------------- decisión

    def puede(self, usd=0.0, tipo="proveedor", unidades=1) -> Veredicto:
        """¿Cabe este gasto? Si no, ok=False y quien llama debe negar. `aviso` sale una vez por umbral."""
        if tipo not in TIPOS:
            return Veredicto(False, "tipo de gasto desconocido")

        importe, cantidad = _numero(usd), _numero(unidades, entero=True)
        if importe is None or cantidad is None:
            return Veredicto(False, "importe o cantidad inválidos")

        topes = self._topes()
        cuesta = importe > 0 or (tipo == "busqueda" and cantidad > 0)

        if not topes and cuesta:
            return Veredicto(False, "sin presupuesto, se niega")

        total = self.totales()
        uso = {"usd_dia": importe, "usd_mes": importe, "busquedas_dia": cantidad if tipo == "busqueda" else 0}

        for clave, tope in topes.items():
            if clave == "busquedas_dia" and tipo != "busqueda":
                continue
            if clave != "busquedas_dia" and tipo == "busqueda" and importe <= 0:
                continue
            if total[clave] + uso[clave] > tope or total[clave] >= tope:
                return Veredicto(False, f"tope alcanzado: {self._nombre(clave)}")

        proyeccion = {k: total[k] + uso[k] for k in CLAVES_TOPE}
        avisos = self._avisos(proyeccion, topes)
        return Veredicto(True, "", avisos[0] if avisos else None)

    @staticmethod
    def _nombre(clave) -> str:
        return {"usd_dia": "gasto del día", "usd_mes": "gasto del mes", "busquedas_dia": "búsquedas del día"}[clave]

    def _avisos(self, gastado: dict, topes: dict) -> list[str]:
        ahora = self.reloj()
        umbral, textos = self._umbral(), []

        for clave, tope in topes.items():
            if tope <= 0 or gastado[clave] < umbral * tope:
                continue
            periodo = ahora.strftime("%Y-%m") if clave == "usd_mes" else ahora.strftime("%Y-%m-%d")
            marca = (clave, periodo, umbral)
            if marca in self._avisados:
                continue
            self._avisados.add(marca)
            if clave == "busquedas_dia":
                textos.append(f"Búsquedas de pago de hoy al {gastado[clave] / tope:.0%} del tope "
                              f"({gastado[clave]:g} de {tope:g}).")
            else:
                texto = "del día" if clave == "usd_dia" else "del mes"
                textos.append(f"Gasto {texto} al {gastado[clave] / tope:.0%} del presupuesto "
                              f"({gastado[clave]:.4f} de {tope:.2f} USD).")

        return textos

    def avisos(self) -> list[str]:
        """Avisos nuevos con lo gastado hasta ahora (cada uno sale una sola vez por día/mes y umbral)."""
        return self._avisos(self.gastado(), self._topes())

    # ---------------------------------------------------------------- escritura

    def _agregar(self, linea: dict):
        ruta = self._ruta()
        try:
            ruta.parent.mkdir(parents=True, exist_ok=True)
            with ruta.open("a", encoding="utf-8") as f:
                f.write(json.dumps(linea, ensure_ascii=False) + "\n")
        except OSError:
            self._memoria.append(linea)

    def registrar(self, concepto, usd=0.0, unidades=1, tipo="proveedor", sha256=None) -> dict:
        """Anota un gasto. Devuelve la línea escrita, o {} si algo no valía (número inválido, tipo desconocido)."""
        importe, cantidad = _numero(usd), _numero(unidades, entero=True)

        if tipo not in TIPOS or importe is None or cantidad is None:
            return {}

        texto, _ = redact(CONTROL.sub(" ", str(concepto or "")))
        linea = {"fecha": self.reloj().isoformat(timespec="seconds"), "tipo": tipo,
                 "concepto": texto.strip()[:MAX_CONCEPTO], "usd": round(importe, 8), "unidades": cantidad,
                 "sha256": sha256 if isinstance(sha256, str) and HEX.match(sha256) else None}
        self._agregar(linea)
        return linea

    # ---------------------------------------------------------------- texto

    def resumen(self) -> str:
        total, topes = self.totales(), self._topes()

        def usd(valor):
            return f"{valor:.4f} USD"

        def cuenta(valor):
            return f"{valor:g}"

        def fila(nombre, valor, clave, formato):
            tope = topes.get(clave)
            if tope is None:
                return f"{nombre}: {formato(valor)} (sin tope)"
            if tope <= 0:
                return f"{nombre}: {formato(valor)} (tope 0: se niega)"
            return f"{nombre}: {formato(valor)} de {formato(tope)} ({valor / tope:.0%})"

        filas = [fila("Hoy", total["usd_dia"], "usd_dia", usd),
                 fila("Este mes", total["usd_mes"], "usd_mes", usd),
                 fila("Búsquedas de hoy", total["busquedas_dia"], "busquedas_dia", cuenta)]
        cabecera = "Gastos" if topes else "Gastos (sin presupuesto: se niega todo lo que cuesta)"
        return cabecera + "\n" + "\n".join(f"- {f}" for f in filas)

"""Contador y tope de las llamadas a Claude (tu plan Pro, compartido con tu uso normal). Solo con asia_2_x.

Cuenta por día y por semana (lunes a domingo) cuántas veces Asia le habló a Claude Code, por tipo: «delegar», «segunda
opinión» (el Laboratorio) y «nivel3» (la respuesta difícil o sensible). Guarda SOLO números por día y tipo: ni el texto, ni
rutas, ni hashes de lo enviado. Con el tope alcanzado, Asia no llama: lo dice y tú decides subirlo.

Ajustes (tu settings.json, opcionales): "claude_tope_2x": {"dia": 20, "semana": 80, "aviso": 0.8, "codigo_dia": 8}. Sin ellos valen esos números.
Los de Asia no son los de tu plan: Claude Code y el chat de Claude gastan del mismo plan y esto solo ve lo que hace Asia."""
import contextlib
import contextvars
import json
import os
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from core import atomic_write, paths

TIPOS = ("delegar", "segunda_opinion", "nivel3", "codigo")
NOMBRES = {"delegar": "delegar", "segunda_opinion": "segunda opinión", "nivel3": "nivel 3", "codigo": "modo código"}
POR_DEFECTO = {"dia": 20, "semana": 80, "aviso": 0.8, "codigo_dia": 8}
CONSERVAR_DIAS = 60
_TIPO = contextvars.ContextVar("tipo_claude", default="nivel3")
_candado = threading.Lock()


@contextlib.contextmanager
def como(tipo: str):
    """Marca el tipo de las llamadas que se hagan dentro (p. ej. «segunda_opinion» en el Laboratorio)."""
    marca = _TIPO.set(tipo if tipo in TIPOS else "nivel3")

    try:
        yield
    finally:
        _TIPO.reset(marca)


def tipo_actual() -> str:
    return _TIPO.get()


def topes(settings) -> dict:
    datos = settings.get("claude_tope_2x") if hasattr(settings, "get") else None
    datos = datos if isinstance(datos, dict) else {}
    salida = dict(POR_DEFECTO)

    for clave in ("dia", "semana", "codigo_dia"):
        valor = datos.get(clave)

        if isinstance(valor, int) and not isinstance(valor, bool) and valor >= 0:
            salida[clave] = valor

    aviso = datos.get("aviso")

    if isinstance(aviso, (int, float)) and not isinstance(aviso, bool) and 0 < aviso <= 1:
        salida["aviso"] = float(aviso)

    return salida


def _leer(ruta) -> dict:
    ruta = Path(ruta)

    if not ruta.exists():
        return {}

    try:        # un archivo que existe y no se lee falla CERRADO (ValueError): no se llama a Claude sin poder contar
        datos = json.loads(ruta.read_text(encoding="utf-8"))["dias"]
        return {d: v for d, v in datos.items() if isinstance(v, dict)}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise ValueError("el contador de llamadas a Claude está dañado") from None


def _ruta(ruta):
    return Path(ruta or paths.CLAUDE_COUNTER_FILE)


def conteo(ruta=None, hoy: date | None = None) -> dict:
    """{"dia": n, "semana": n, "por_tipo_dia": {...}, "por_tipo_semana": {...}} de lo ya registrado."""
    hoy = hoy or datetime.now().date()
    lunes = hoy - timedelta(days=hoy.weekday())
    dias = _leer(_ruta(ruta))
    dia = {t: int(dias.get(hoy.isoformat(), {}).get(t, 0)) for t in TIPOS}
    semana = {t: 0 for t in TIPOS}

    for n in range(7):
        fila = dias.get((lunes + timedelta(days=n)).isoformat(), {})

        for t in TIPOS:
            semana[t] += int(fila.get(t, 0)) if isinstance(fila.get(t, 0), int) else 0

    return {"dia": sum(dia.values()), "semana": sum(semana.values()), "por_tipo_dia": dia, "por_tipo_semana": semana}


def puede(settings, ruta=None, hoy=None, tipo=None) -> tuple:
    """(True, aviso_o_"") o (False, motivo). No registra nada. Con tipo="codigo" cuenta además el tope propio del modo código
    (`codigo_dia`, 8 por defecto), que está DENTRO del total: sus llamadas también suman al día y a la semana."""
    tope = topes(settings)

    try:
        cuenta = conteo(ruta, hoy)
    except ValueError:
        return False, "No llamo a Claude: el archivo del contador (data/claude/contador.json) está dañado; bórralo o arréglalo."

    for clave, etiqueta in (("dia", "de hoy"), ("semana", "de esta semana")):
        if cuenta[clave] >= tope[clave]:
            return False, (f"Tope {etiqueta} de llamadas a Claude alcanzado ({cuenta[clave]}/{tope[clave]}): no llamo. "
                           f"Súbelo en tu settings.json (\"claude_tope_2x\": {{\"{clave}\": N}}) si quieres seguir.")

    cerca = [f"{cuenta[c]}/{tope[c]} {e}" for c, e in (("dia", "hoy"), ("semana", "esta semana"))
             if tope[c] and cuenta[c] + 1 >= tope[c] * tope["aviso"]]

    if tipo == "codigo":
        hechas = cuenta["por_tipo_dia"]["codigo"]

        if hechas >= tope["codigo_dia"]:
            return False, (f"Tope de hoy del modo código alcanzado ({hechas}/{tope['codigo_dia']}): no llamo a Claude. "
                           f"Súbelo en tu settings.json (\"claude_tope_2x\": {{\"codigo_dia\": N}}) si quieres seguir.")

        if tope["codigo_dia"] and hechas + 1 >= tope["codigo_dia"] * tope["aviso"]:
            cerca.insert(0, f"{hechas}/{tope['codigo_dia']} del modo código hoy")
    return True, ("Ojo con tu plan de Claude: llevas " + " y ".join(cerca) + " (cuenta esta llamada).") if cerca else ""


ESPERA_BLOQUEO, BLOQUEO_VIEJO = 5.0, 30.0


@contextlib.contextmanager
def _bloqueo(ruta):
    """Bloqueo de archivo (junto al contador, creado en exclusiva) para que dos ventanas de Asia no lean-sumen-escriban a la vez.
    Un bloqueo de más de 30 s es de un proceso que murió. Si no se consigue en 5 s lanza TimeoutError."""
    candado = Path(str(_ruta(ruta)) + ".lock")
    candado.parent.mkdir(parents=True, exist_ok=True)
    limite = time.monotonic() + ESPERA_BLOQUEO

    while True:
        try:
            os.close(os.open(candado, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            break
        except FileExistsError:
            try:
                if time.time() - candado.stat().st_mtime > BLOQUEO_VIEJO:
                    candado.unlink()
                    continue
            except OSError:
                pass

            if time.monotonic() >= limite:
                raise TimeoutError("el contador de Claude está ocupado por otra ventana") from None

            time.sleep(0.05)

    try:
        yield
    finally:
        candado.unlink(missing_ok=True)


def reservar(settings, tipo, ruta=None, hoy=None) -> tuple:
    """(True, aviso) y suma la llamada, o (False, motivo): comprueba el tope y registra DENTRO del mismo bloqueo, así dos ventanas a la
    vez no pasan el tope. Si el contador no se puede bloquear, no se llama (falla cerrado)."""
    try:
        with _bloqueo(ruta):
            permitido, aviso = puede(settings, ruta, hoy, tipo=tipo)

            if permitido:
                _sumar(tipo, ruta, hoy)

            return permitido, aviso
    except (TimeoutError, OSError):
        return False, "No llamo a Claude: el contador está ocupado o no se puede bloquear; repite en unos segundos."


def devolver(tipo, ruta=None, hoy=None):
    """Quita la llamada que reservar() sumó, porque Claude no llegó a responder (nada se gastó). Bajo el mismo bloqueo; nunca baja de 0."""
    tipo = tipo if tipo in TIPOS else tipo_actual()
    hoy = hoy or datetime.now().date()

    try:
        with _bloqueo(ruta):
            with _candado:
                dias = _leer(_ruta(ruta))
                fila = dias.get(hoy.isoformat(), {})
                fila[tipo] = max(0, int(fila.get(tipo, 0)) - 1)
                atomic_write.write_json_atomic(_ruta(ruta), {"dias": dias})
    except (TimeoutError, OSError, ValueError):
        pass                                    # contar de más es lo seguro


def registrar(tipo=None, ruta=None, hoy=None):
    """Suma una llamada de hoy, con el bloqueo de archivo (si no se consigue, suma igual: contar de más es lo seguro)."""
    try:
        with _bloqueo(ruta):
            _sumar(tipo, ruta, hoy)
    except (TimeoutError, OSError):
        _sumar(tipo, ruta, hoy)


def _sumar(tipo=None, ruta=None, hoy=None):
    """Suma una llamada de hoy. Un fallo de disco no tumba nada (se pierde esa cuenta)."""
    tipo = tipo if tipo in TIPOS else tipo_actual()
    hoy = hoy or datetime.now().date()
    archivo = _ruta(ruta)

    with _candado:
        try:
            dias = _leer(archivo)
        except ValueError:
            return

        fila = dias.setdefault(hoy.isoformat(), {})
        fila[tipo] = int(fila.get(tipo, 0)) + 1
        corte = (hoy - timedelta(days=CONSERVAR_DIAS)).isoformat()
        dias = {d: v for d, v in dias.items() if d >= corte}

        try:
            archivo.parent.mkdir(parents=True, exist_ok=True)
            atomic_write.write_json_atomic(archivo, {"dias": dias})
        except OSError:
            pass


def resumen(settings, ruta=None, hoy=None) -> str:
    tope = topes(settings)

    try:
        c = conteo(ruta, hoy)
    except ValueError:
        return "Claude (tu plan): contador dañado; no llamo hasta que lo arregles."

    por = ", ".join(f"{NOMBRES[t]} {c['por_tipo_dia'][t]}" + (f"/{tope['codigo_dia']}" if t == "codigo" else "") for t in TIPOS)
    linea = f"Claude (tu plan): hoy {c['dia']}/{tope['dia']} ({por}) · semana {c['semana']}/{tope['semana']}"
    permitido, aviso = puede(settings, ruta, hoy)
    return linea + (" · TOPE ALCANZADO" if not permitido else f" · {aviso}" if aviso else "")

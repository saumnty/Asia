"""Las pantallas de la app que ya enseñan datos tuyos (2.x): Dispositivos y Modelos y gasto. Solo con asia_2_x y solo desde
este equipo (core/x2/servidor.py). Mirarlas no descubre nada en la red, no llama a ningún modelo y no escribe nada.

- Dispositivos: los aparatos emparejados (se pueden revocar), los que autorizaste con /dispositivos (se pueden olvidar) y
  las carpetas y programas de /pc (solo se ven). Nunca MAC, IP, rutas completas ni nombres que anuncie la red.
- Modelos y gasto: solo lectura. Cambiar de modelo o de tope escribe tu settings.json: se hace en él.
"""
import time

from core.confidential import ollama_is_external
from core.gastos.libro import LibroGastos
from core.permissions import Request
from core.x2 import contador_claude, mcp_pc, openrouter_real
from core.x2 import dispositivos as dv
from core.x2.confirmar_app import Plan, huella, peticion
from core.x2.panel import Fuente
from core.x2.proveedores import TOPE_MES

YA_NO = "Eso ya no está en la lista."
MAX_PROGRAMAS = 50


def _limpio(texto, tope=60) -> str:
    return "".join(c for c in str(texto) if c.isprintable())[:tope]


def _cuando(t) -> str:
    return time.strftime("%d/%m %H:%M", time.localtime(t)) if t else "nunca"


# ---------------------------------------------------------------- Dispositivos

def _almacen(brain):
    return getattr(brain, "autorizados_dispositivos", None) or dv.Autorizados()


def _emparejados(emparejador) -> list:
    return [d for d in emparejador.listar() if not d["revocado"]]


def dispositivos(brain, emparejador) -> Fuente:
    def leer(quien):
        filas = [{"id": "yo", "nombre": "Esta computadora", "tipo": "computadora", "estado": "conectada",
                  "ultimo": "ahora", "propio": True}]

        for d in _emparejados(emparejador):
            # Todas las ventanas de Windows se llaman «Win32»: el id y la fecha dicen cuál es cuál.
            filas.append({"id": f"emp:{d['id']}", "nombre": _limpio(d["nombre"], 40),
                          "tipo": f"emparejado el {_cuando(d['creado'])} · id {d['id'][:4]}",
                          "estado": "esta ventana" if d["id"] == quien else "con acceso",
                          "ultimo": _cuando(d["ultimo_uso"]), "propio": False, "accion": "revocar"})

        almacen = _almacen(brain)

        for a in almacen.cargar(apartar=False):
            filas.append({"id": f"red:{a['alias']}", "nombre": a["alias"], "tipo": dv.fabricante(a["mac"]),
                          "estado": "autorizado" if a["instancia"] else "solo para despertarlo",
                          "ultimo": "no comprobado ahora", "propio": False, "accion": "olvidar"})

        ajustes = mcp_pc.ajustes(brain.settings)
        programas = ajustes.get("binarios") if isinstance(ajustes.get("binarios"), list) else []
        return {"dispositivos": filas, "aviso": almacen.error,
                "pc": {"carpetas": [_limpio(n) for n in mcp_pc.carpetas(brain.settings)],
                       "programas": [_limpio(p) for p in programas[:MAX_PROGRAMAS] if isinstance(p, str)]}}

    def revocar(ident, valor, quien):
        clave = ident[4:] if isinstance(ident, str) and ident.startswith("emp:") else ""
        d = next((d for d in _emparejados(emparejador) if d["id"] == clave), None)

        if d is None:
            return None, YA_NO

        nombre = _limpio(d["nombre"], 40)
        # Sin la hora del último uso: un aparato activo la cambia y tu «sí» dejaría de coincidir con lo mostrado.
        detalle = f"«{nombre}» (id {clave[:4]}, emparejado el {_cuando(d['creado'])}) dejará de poder hablar con Asia."

        if clave == quien:
            detalle += " Es ESTA ventana: se desconectará y habrá que emparejarla otra vez."

        return Plan(peticion("revocar", f"emparejado-{clave}", f"¿Quito el acceso a «{nombre}» (id {clave[:4]})?", detalle),
                    huella([d["id"], d["nombre"], d["creado"]]),
                    lambda: "" if emparejador.revocar(clave) else "No pude revocarlo."), ""

    def olvidar(ident, valor, quien):
        alias = ident[4:] if isinstance(ident, str) and ident.startswith("red:") else ""
        almacen = _almacen(brain)
        a = next((a for a in almacen.cargar(apartar=False) if a["alias"] == alias), None)

        if a is None:
            return None, almacen.error or YA_NO

        def hacer():
            if not almacen.olvidar(alias, a["mac"]):
                return YA_NO

            dv.registrar("olvidar", alias, ruta=getattr(brain, "bitacora_dispositivos", None))
            return ""

        detalle = f"{dv.fabricante(a['mac'])} · {dv.enmascara(a['mac'])}. Para volver a usarlo habrá que autorizarlo en la terminal."
        return Plan(peticion("olvidar", f"aparato-{alias}", f"¿Olvido el aparato «{alias}»?", detalle),
                    huella([a["alias"], a["mac"], a["instancia"]]), hacer,
                    Request("dispositivos", "escribir", alias, nivel="escribir", origen="dispositivos")), ""

    return Fuente(leer, {"revocar": revocar, "olvidar": olvidar})


# ---------------------------------------------------------------- Modelos y gasto (solo lectura)

def _nota(funcion) -> str:
    try:
        return funcion()
    except Exception:
        return ""


def modelos(brain) -> Fuente:
    def leer(quien):
        settings = brain.settings
        donde = "en otro equipo" if ollama_is_external(settings) else "en tu computadora"
        filas = [{"id": clave, "nombre": _limpio(settings.get(clave)), "donde": donde, "nota": nota, "activo": clave == "ollama_model"}
                 for clave, nota in (("ollama_model", "Chat"), ("intent_model", "Entiende tus órdenes")) if settings.get(clave)]
        config = settings.get("proveedores_2x")
        externos = config.get("externos") if isinstance(config, dict) else None
        filas += [{"id": f"ext:{_limpio(n, 20)}", "nombre": _limpio(n, 20), "donde": "en internet",
                   "nota": "Cada envío pide tu «sí»", "activo": False}
                  for n in (externos if isinstance(externos, list) else []) if isinstance(n, str)]
        libro = getattr(brain, "libro_gastos_2x", None) or LibroGastos.desde_config({"gastos": settings.get("gastos")})
        notas = [_nota(lambda: contador_claude.resumen(settings, getattr(brain, "contador_claude_2x", None)))]

        if any(f["id"] == "ext:openrouter" for f in filas):       # lleva su propia cuenta: se dice, no se suma
            notas.append(_nota(lambda: openrouter_real.resumen(settings)))

        tope = libro.tope_mes()

        if any(f["id"].startswith("ext:") for f in filas):       # la capa de proveedores nunca pasa de TOPE_MES
            tope = TOPE_MES if tope is None else min(tope, TOPE_MES)
            notas.append(f"Proveedores externos: como mucho US${TOPE_MES:g} al mes (tope fijo).")

        return {"solo_lectura": True, "modelos": filas, "gasto": libro.por_proveedor(), "tope": tope,
                "notas": [n for n in notas if n]}

    return Fuente(leer)


def fuentes(brain, emparejador) -> dict:
    return {"dispositivos": dispositivos(brain, emparejador), "modelos": modelos(brain)}

"""Los datos de las pantallas de la app de Asia (2.x, solo con asia_2_x). **Todo lo de aquí es de ejemplo.**

El contrato para conectarlas de verdad es este y la interfaz no tiene que cambiar:
- `leer(pantalla)` -> {"pantalla", "ejemplo": bool, "datos": {...}} (GET /panel/<pantalla>).
- `accion(pantalla, accion, id, valor)` -> (True, lo mismo que leer) o (False, motivo) (POST /panel/<pantalla>).
Para conectar una pantalla se registra en REALES la función que da sus datos de verdad: solo entonces desaparece la etiqueta
«Datos de ejemplo», y sus acciones quedan cerradas hasta que se escriban las reales. **Antes de conectar un POST**: el veto
de hoy lo trata como lectura (motor_autorizar); olvidar, revocar, aprobar o cambiar ajustes piden su nivel y tu «sí».

Hoy las acciones solo cambian una copia en memoria: no leen ni escriben archivos, no tocan tus ajustes, tu memoria ni
tus permisos, y no sale nada a la red. Al apagar el servicio se pierden.
"""
import copy
import threading

MAX_TEXTO = 300
MAX_ELEMENTOS = 100
DECISIONES = ("permitir", "preguntar", "negar")
REALES: dict = {}       # pantalla -> función que da sus datos reales (ninguna todavía)

EJEMPLOS = {
    "agenda": {
        "eventos": [
            {"id": "e1", "cuando": "Hoy 16:00", "titulo": "Entrega de la práctica de redes", "lugar": "Plataforma de la escuela"},
            {"id": "e2", "cuando": "Mañana 09:30", "titulo": "Junta de proyecto", "lugar": "Videollamada"},
            {"id": "e3", "cuando": "Jueves 18:00", "titulo": "Entrenamiento", "lugar": "Gimnasio"},
        ],
        "pendientes": [
            {"id": "p1", "texto": "Respaldar la carpeta de proyectos", "hecho": False},
            {"id": "p2", "texto": "Revisar el informe del laboratorio", "hecho": False},
            {"id": "p3", "texto": "Comprar cable de red", "hecho": True},
        ],
        "avisos": [
            {"id": "a1", "cuando": "Hace 10 min", "texto": "Encontré una novedad en una de tus búsquedas vigiladas."},
            {"id": "a2", "cuando": "Ayer", "texto": "El disco de respaldo tiene menos de 10 GB libres."},
        ],
    },
    "permisos": {
        "modo": "normal",
        "reglas": [
            {"id": "r1", "nombre": "Leer archivos de tus carpetas permitidas", "decision": "permitir", "fija": False},
            {"id": "r2", "nombre": "Abrir apps", "decision": "preguntar", "fija": False},
            {"id": "r3", "nombre": "Escribir o borrar archivos", "decision": "preguntar", "fija": True},
            {"id": "r4", "nombre": "Ejecutar comandos o código", "decision": "preguntar", "fija": True},
            {"id": "r5", "nombre": "Salir a la red", "decision": "preguntar", "fija": True},
            {"id": "r6", "nombre": "Instalar o descargar", "decision": "preguntar", "fija": True},
        ],
        "recientes": [
            {"cuando": "Hoy 11:02", "que": "Abrir la calculadora", "resultado": "permitido"},
            {"cuando": "Hoy 10:47", "que": "Borrar un archivo temporal", "resultado": "negado por ti"},
            {"cuando": "Ayer 20:15", "que": "Buscar en la web", "resultado": "permitido con tu «sí»"},
        ],
    },
    "codigo": {
        "repo": "C:\\ejemplo\\mi-proyecto",
        "rama": "mejora-de-ejemplo",
        "sesion": "en pausa",
        "cambios": [
            {"id": "c1", "archivo": "src/calculadora.py", "estado": "pendiente",
             "diff": "-    return a / b\n+    if b == 0:\n+        raise ValueError('no se puede dividir entre cero')\n+    return a / b"},
            {"id": "c2", "archivo": "test/test_calculadora.py", "estado": "pendiente",
             "diff": "+def test_dividir_entre_cero():\n+    with pytest.raises(ValueError):\n+        dividir(1, 0)"},
        ],
        "bitacora": [
            {"quien": "tú", "texto": "Haz que dividir avise cuando el divisor es cero."},
            {"quien": "asia", "texto": "Preparé dos cambios. No escribo nada hasta que los apruebes."},
        ],
    },
    "memoria": {
        "recuerdos": [
            {"id": "m1", "tipo": "preferencia", "texto": "Prefieres respuestas cortas y en español.", "cuando": "3 dic"},
            {"id": "m2", "tipo": "dato", "texto": "Tu proyecto principal está escrito en Python.", "cuando": "10 dic"},
            {"id": "m3", "tipo": "rutina", "texto": "Haces respaldo los domingos por la noche.", "cuando": "15 dic"},
        ],
    },
    "modelos": {
        "modelos": [
            {"id": "o1", "nombre": "Modelo local grande (7B)", "donde": "en tu computadora", "nota": "Más capaz, más lento", "activo": True},
            {"id": "o2", "nombre": "Modelo local ligero", "donde": "en tu computadora", "nota": "Rápido, respuestas sencillas", "activo": False},
            {"id": "o3", "nombre": "Proveedor en la nube", "donde": "en internet", "nota": "Solo con tu «sí»", "activo": False},
        ],
        "tope": 5.0,
        "gasto": [
            {"nombre": "Local", "usd": 0.0, "llamadas": 214},
            {"nombre": "Búsqueda web", "usd": 0.6, "llamadas": 40},
            {"nombre": "Nube", "usd": 1.15, "llamadas": 9},
        ],
    },
    "dispositivos": {
        "dispositivos": [
            {"id": "d1", "nombre": "Esta computadora", "tipo": "computadora", "estado": "conectada", "ultimo": "ahora", "propio": True},
            {"id": "d2", "nombre": "Teléfono de ejemplo", "tipo": "teléfono", "estado": "emparejado", "ultimo": "ayer", "propio": False},
            {"id": "d3", "nombre": "Tele de la sala", "tipo": "tele", "estado": "detectada", "ultimo": "hace 3 días", "propio": False},
        ],
    },
    "ajustes": {
        "opciones": [
            {"id": "voz", "nombre": "Responder con voz", "valor": True},
            {"id": "palabra", "nombre": "Activarse al oír «Oye Asia»", "valor": False},
            {"id": "confidencial", "nombre": "Modo confidencial", "valor": False},
            {"id": "avisos", "nombre": "Mostrar avisos en la app", "valor": True},
        ],
    },
}


class Panel:
    def __init__(self):
        self._datos = copy.deepcopy(EJEMPLOS)
        self._candado = threading.Lock()
        self._n = 0

    def leer(self, pantalla: str) -> dict | None:
        with self._candado:
            if pantalla not in self._datos:
                return None

            fuente = REALES.get(pantalla)
            datos = fuente() if fuente else copy.deepcopy(self._datos[pantalla])
            return {"pantalla": pantalla, "ejemplo": fuente is None, "datos": datos}

    def accion(self, pantalla, accion, ident="", valor=None):
        """(True, lo que devuelve leer) o (False, motivo). Solo cambia la copia de ejemplo en memoria."""
        funcion = ACCIONES.get((pantalla, accion)) if isinstance(accion, str) else None

        if funcion is None:
            return False, "esa acción no existe"

        if pantalla in REALES:
            return False, "esto todavía no se puede cambiar desde la app"

        with self._candado:
            motivo = funcion(self, self._datos[pantalla], ident, valor)

        return (False, motivo) if motivo else (True, self.leer(pantalla))

    def _nuevo_id(self, prefijo):
        self._n += 1
        return f"{prefijo}n{self._n}"


def _buscar(lista, ident):
    return next((x for x in lista if x["id"] == ident), None)


def _texto(valor) -> str:
    if not isinstance(valor, str):
        return ""

    # Un sustituto suelto («\ud83d») no se puede escribir en UTF-8: guardado, rompía la pantalla entera.
    return " ".join(valor.encode("utf-8", "ignore").decode("utf-8").split())[:MAX_TEXTO]


def _quitar(lista, ident):
    elemento = _buscar(lista, ident)

    if elemento is None:
        return "no encontré ese elemento"

    lista.remove(elemento)
    return ""


def _agregar_pendiente(panel, datos, ident, valor):
    texto = _texto(valor)

    if not texto:
        return "escribe el pendiente"

    if len(datos["pendientes"]) >= MAX_ELEMENTOS:
        return "hay demasiados pendientes"

    datos["pendientes"].append({"id": panel._nuevo_id("p"), "texto": texto, "hecho": False})
    return ""


def _marcar_pendiente(panel, datos, ident, valor):
    elemento = _buscar(datos["pendientes"], ident)

    if elemento is None or not isinstance(valor, bool):
        return "no encontré ese pendiente"

    elemento["hecho"] = valor
    return ""


def _decidir(panel, datos, ident, valor):
    regla = _buscar(datos["reglas"], ident)

    if regla is None or valor not in DECISIONES:
        return "no encontré esa regla"

    # Como el motor de permisos: lo que escribe, ejecuta, instala o sale a la red nunca queda en «permitir» sin preguntar.
    if regla["fija"] and valor == "permitir":
        return "esa siempre te la voy a preguntar"

    regla["decision"] = valor
    return ""


def _resolver_cambio(estado):
    def resolver(panel, datos, ident, valor):
        cambio = _buscar(datos["cambios"], ident)

        if cambio is None or cambio["estado"] != "pendiente":
            return "ese cambio ya no está pendiente"

        cambio["estado"] = estado
        datos["bitacora"].append({"quien": "asia", "texto": f"(Ejemplo) Cambio {estado}: {cambio['archivo']}. No escribí ningún archivo."})
        del datos["bitacora"][:-MAX_ELEMENTOS]
        return ""

    return resolver


def _instruccion(panel, datos, ident, valor):
    texto = _texto(valor)

    if not texto:
        return "escribe la instrucción"

    datos["bitacora"] += [{"quien": "tú", "texto": texto},
                          {"quien": "asia", "texto": "(Ejemplo) Todavía no estoy conectada al modo código desde la app."}]
    del datos["bitacora"][:-MAX_ELEMENTOS]
    return ""


def _usar_modelo(panel, datos, ident, valor):
    if _buscar(datos["modelos"], ident) is None:
        return "no encontré ese modelo"

    for modelo in datos["modelos"]:
        modelo["activo"] = modelo["id"] == ident

    return ""


def _tope(panel, datos, ident, valor):
    # `bool` es subclase de int; NaN e infinito no pasan la comparación.
    if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not 0 <= valor <= 1000:
        return "el tope va de 0 a 1000 dólares"

    datos["tope"] = round(float(valor), 2)
    return ""


def _revocar(panel, datos, ident, valor):
    elemento = _buscar(datos["dispositivos"], ident)

    if elemento is not None and elemento["propio"]:
        return "esta computadora no se puede quitar"

    return _quitar(datos["dispositivos"], ident)


def _cambiar(panel, datos, ident, valor):
    opcion = _buscar(datos["opciones"], ident)

    if opcion is None or not isinstance(valor, bool):
        return "no encontré esa opción"

    opcion["valor"] = valor
    return ""


ACCIONES = {
    ("agenda", "agregar"): _agregar_pendiente,
    ("agenda", "marcar"): _marcar_pendiente,
    ("agenda", "descartar"): lambda p, d, i, v: _quitar(d["avisos"], i),
    ("permisos", "decidir"): _decidir,
    ("codigo", "aprobar"): _resolver_cambio("aprobado"),
    ("codigo", "rechazar"): _resolver_cambio("rechazado"),
    ("codigo", "instruccion"): _instruccion,
    ("memoria", "olvidar"): lambda p, d, i, v: _quitar(d["recuerdos"], i),
    ("modelos", "usar"): _usar_modelo,
    ("modelos", "tope"): _tope,
    ("dispositivos", "revocar"): _revocar,
    ("ajustes", "cambiar"): _cambiar,
}

"""Orquestador del autoaprendizaje: duda → consulta → búsqueda → descarga → verificación → almacén.

    aprendiz = Aprendiz(engine, buscador, descargador, almacen, modelo_consulta, modelo_extraccion, config)
    informe = aprendiz.investigar(duda, fragmentos)             # manual: devuelve la pregunta con la consulta exacta
    informe = aprendiz.investigar(duda, fragmentos, confirmado=True, ask=pregunta)

Todo va detrás de aprendizaje.activo (apagado por defecto). Nada sale sin pasar por la
barrera de la consulta (core/web/consulta.py) y cada petición de red pasa por el motor de
permisos y el libro de gastos (lo hacen BuscadorWeb y Descargador).

Modo autónomo (/aprender auto on, apagado por defecto): no pregunta cada vez. Lo implementa
con dos reglas de sesión en el motor de permisos (consultar y descargar de web libres), que
solo existen mientras está encendido: no se guardan, no abren nada de dinero (una regla libre
nunca paga: Brave sigue preguntando y, sin respuesta, no se usa) y el modo local sigue
negándolo todo. El presupuesto lo sigue mirando el libro de gastos.

Sin nadie presente y sin modo autónomo: se niega, queda en la bitácora de permisos y la duda
va a la cola (data/aprendizaje/cola.jsonl) para ofrecerla después.

TODO (Opus): enganchar `oferta()` en /buscar y en el chat sin respaldo (core/brain.py y
core/commands.py no se tocaron en esta fase); revisar si el modo autónomo debe exigir además
un «sí en esta sesión» previo por motor en vez de las reglas de sesión; pruebas pytest.
"""
import hashlib
import json
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from core import paths
from core.aprendizaje.almacen import AUTONOMO, MANUAL
from core.aprendizaje.verificacion import verificar
from core.permissions.rules import LIBRE, Rule
from core.web.consulta import preparar_consulta

OFERTA = "No lo encuentro en la biblioteca. ¿Lo investigo en la web?"
REGLAS_AUTO = (
    Rule("aprender-auto-consultar", LIBRE, "web", "consultar", "*", "modo autónomo de aprendizaje (esta sesión)"),
    Rule("aprender-auto-descargar", LIBRE, "web", "descargar", "*", "modo autónomo de aprendizaje (esta sesión)"),
)


@dataclass
class Informe:
    ok: bool = False
    estado: str = ""                 # apagado | no-sale | pregunta | en-cola | sin-resultados | hecho
    mensaje: str = ""                # para el usuario
    consulta: str = ""               # la que salió (exacta)
    sha256: str = ""                 # su hash, para la bitácora
    aprendidos: list = field(default_factory=list)       # ids del almacén (pendientes o aprendidos)
    sin_verificar: list = field(default_factory=list)    # Hecho de confianza baja o en disputa
    hechos: list = field(default_factory=list)
    busqueda: object = None
    descargas: object = None
    segundos: float = 0.0


def ruta_cola() -> Path:
    return paths.DATA_DIR / "aprendizaje" / "cola.jsonl"


class Aprendiz:
    def __init__(self, engine, buscador, descargador, almacen, modelo_consulta=None, modelo_extraccion=None,
                 config=None, datos_personales=(), cola=None, reloj=datetime.now):
        self.engine, self.buscador, self.descargador, self.almacen = engine, buscador, descargador, almacen
        self.modelo_consulta, self.modelo_extraccion = modelo_consulta, modelo_extraccion
        self.config = dict(config or {})
        self.datos_personales = list(datos_personales)
        self.cola = Path(cola) if cola else ruta_cola()
        self.reloj = reloj
        self.autonomo = False
        if self.config.get("autonomo", False):
            self.auto(True)

    # ------------------------------------------------------------ interruptores

    def activo(self) -> bool:
        return bool(self.config.get("activo", False))

    def oferta(self) -> str:
        """Lo que se ofrece cuando la biblioteca no responde ("" si el aprendizaje está apagado)."""
        return OFERTA if self.activo() else ""

    def auto(self, encendido: bool) -> str:
        """Enciende o apaga el modo autónomo en esta sesión (reglas de sesión en el motor de permisos)."""
        self.engine.rules = [r for r in self.engine.rules if r not in REGLAS_AUTO]
        self.autonomo = bool(encendido) and self.activo()

        if self.autonomo:
            self.engine.rules.extend(REGLAS_AUTO)
            return ("Modo autónomo encendido en esta sesión: investigo sin preguntar cada vez, dentro del presupuesto. "
                    "Lo de pago sigue preguntando.")
        if encendido:
            return "El aprendizaje está apagado (aprendizaje.activo): no enciendo el modo autónomo."
        return "Modo autónomo apagado."

    # ------------------------------------------------------------ cola

    def encolar(self, duda: str):
        """La duda queda en la cola local para ofrecerla cuando haya alguien."""
        self.cola.parent.mkdir(parents=True, exist_ok=True)
        with open(self.cola, "a", encoding="utf-8") as f:
            f.write(json.dumps({"fecha": self.reloj().isoformat(timespec="seconds"), "duda": duda},
                               ensure_ascii=False) + "\n")

    def en_cola(self) -> list:
        if not self.cola.exists():
            return []
        return [json.loads(linea) for linea in self.cola.read_text(encoding="utf-8").splitlines() if linea.strip()]

    def vaciar_cola(self):
        if self.cola.exists():
            self.cola.unlink()

    # ------------------------------------------------------------ investigar

    def proponer(self, duda: str, fragmentos=None):
        """La Salida de la barrera: la consulta exacta que saldría y el mensaje para el usuario."""
        return preparar_consulta(duda, fragmentos, self.modelo_consulta, self.datos_personales,
                                 motores=self.buscador.nombres_previstos())

    def investigar(self, duda: str, fragmentos=None, confirmado: bool = False, ask=None) -> Informe:
        """Investiga la duda. En modo manual, sin confirmado=True devuelve la pregunta con la consulta exacta
        (estado "pregunta"); el sí del usuario es volver a llamar con confirmado=True."""
        inicio = time.monotonic()

        if not self.activo():
            return Informe(estado="apagado", mensaje="El aprendizaje desde la web está apagado.")

        salida = self.proponer(duda, fragmentos)

        if not salida.ok:
            return Informe(estado="no-sale", mensaje=salida.mensaje)

        consulta = salida.consulta
        base = {"consulta": consulta.texto, "sha256": consulta.sha256}

        if not self.engine.attended and not self.autonomo:
            self.encolar(duda)
            return Informe(estado="en-cola", mensaje="No hay nadie para preguntar: lo dejo en la cola.", **base)

        if not self.autonomo and not confirmado:
            return Informe(estado="pregunta", mensaje=salida.mensaje, **base)

        modo = AUTONOMO if self.autonomo else MANUAL
        busqueda = self.buscador.buscar(consulta, ask=None if self.autonomo and ask is None else ask)

        if not busqueda.resultados:
            motivos = "; ".join(f"{motor}: {motivo}" for motor, motivo in busqueda.negados + busqueda.errores)
            if not self.engine.attended:
                self.encolar(duda)
            return Informe(estado="sin-resultados", mensaje=f"No encontré nada ({motivos or 'sin resultados'}).",
                           busqueda=busqueda, segundos=time.monotonic() - inicio, **base)

        descargas = self.descargador.descargar(busqueda.resultados, ask=ask)
        hechos = verificar(descargas.paginas, consulta.texto, self.modelo_extraccion, self.config) \
            if self.modelo_extraccion and descargas.paginas else []
        informe = Informe(ok=True, estado="hecho", hechos=hechos, busqueda=busqueda, descargas=descargas, **base)

        for hecho in hechos:
            id_ = self.almacen.guardar(hecho, consulta.texto, modo) if hecho.aprendible else None
            (informe.aprendidos if id_ else informe.sin_verificar).append(id_ or hecho)

        informe.mensaje = self._resumen(informe)
        informe.segundos = time.monotonic() - inicio
        return informe

    def _resumen(self, informe: Informe) -> str:
        lineas = []

        for id_ in informe.aprendidos:
            e = self.almacen.ver(id_)
            marca = "aprendido" if e["estado"] == "aprendido" else "pendiente de que lo aceptes"
            lineas.append(f"- [{id_}] {e['afirmacion']} ({e['confianza']}, {marca}) — {e['url']}")

        if informe.sin_verificar:
            lineas.append("Esto encontré, no está verificado:")
            lineas += [f"- {h.afirmacion} ({h.confianza}) — {h.url}" for h in informe.sin_verificar]

        return "\n".join(lineas) or "No encontré nada que pueda citar literalmente."


def hash_consulta(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()

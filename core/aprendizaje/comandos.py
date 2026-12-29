"""Comandos del autoaprendizaje: devuelven el texto de la respuesta, o None si no son suyos.

    /aprender auto on|off        modo autónomo en esta sesión (on pregunta; solo «sí en esta sesión» lo enciende)
    /aprendido                   lista lo pendiente y lo aprendido
    /aprendido ver N             una entrada con su cita y sus fuentes
    /aprendido aceptar N | rechazar N
    /aprendido borrar N | todo   pregunta "¿Borro…? s/N" y espera la respuesta
    /aprendido exportar          a data/aprendizaje/exportado.json (o la ruta que se dé al crear)
    /gastos                      resumen del libro de gastos
    qué aprendiste hoy

cita_para_buscar(pregunta) da el bloque "Aprendido de la web (sin revisar a mano)" que /buscar
pone aparte, nunca mezclado con el contexto de la biblioteca.

Brain (B2, core/actions/comandos_2_0.py) los despacha con asia_2_0 y llama a cita_para_buscar desde
/buscar. Los "s/N" de aquí los pregunta Brain con el motor de permisos.
"""
import re
from pathlib import Path

from core import paths
from core.permissions.answers import parse_answer
from core.rag.tokens import without_accents

TITULO_BUSCAR = "Aprendido de la web (sin revisar a mano)"
HOY = re.compile(r"^\W*que (has )?aprendi(ste|do) hoy\W*$")
SI = {"s", "si", "sí"}


class ComandosAprendizaje:
    def __init__(self, almacen, aprendiz=None, libro=None, exportar_a=None):
        self.almacen, self.aprendiz, self.libro = almacen, aprendiz, libro
        self.exportar_a = Path(exportar_a) if exportar_a else paths.DATA_DIR / "aprendizaje" / "exportado.json"
        self.pendiente = None        # ("borrar", id) o ("borrar", "todo"): espera el s/N

    @staticmethod
    def _parecido(palabra: str, validas) -> str:
        """La subopción válida que más se parece a lo escrito («comfirmar» → «confirmar»), o «»; la que ya es válida no se sugiere."""
        import difflib

        if not palabra or palabra in validas:
            return ""

        cerca = difflib.get_close_matches(palabra, list(validas), n=1, cutoff=0.7)
        return cerca[0] if cerca else ""

    def handle(self, texto: str, via=None):
        """via: por dónde llegó el mensaje ("texto" o "voz" si es del usuario). Solo cuenta para responder a
        la pregunta del modo autónomo: sin una vía del usuario, esa respuesta es un no."""
        texto = (texto or "").strip()
        plano = without_accents(texto.lower())

        if self.pendiente is not None:
            tipo, que = self.pendiente
            self.pendiente = None

            if tipo == "auto":
                respondido = parse_answer(texto) is not None
                mensaje = self.aprendiz.responder_auto(texto, via)
                if respondido:
                    return mensaje
                # Otra cosa no es una respuesta: no se enciende y el mensaje sigue su camino.
            elif plano in SI:
                if que == "todo":
                    return f"Borré {self.almacen.borrar_todo()} entradas."
                return f"Borré la entrada {que}." if self.almacen.borrar(que) else f"No hay entrada {que}."
            elif plano in ("n", "no", ""):
                return "No borro nada."
            # Cualquier otra cosa no es una respuesta: no se borra y el mensaje sigue su camino.

        if HOY.match(plano):
            return self._lista(self.almacen.de_hoy(), "Hoy no aprendí nada de la web.", "Hoy:")

        partes = plano.split()

        if not partes or partes[0] not in ("/aprender", "/aprendido", "/gastos"):
            return None

        if partes[0] == "/gastos":
            return self.libro.resumen() if self.libro is not None else "No hay libro de gastos."

        if partes[0] == "/aprender":
            if self.aprendiz is None:
                return "El aprendizaje no está disponible."
            if partes[1:2] == ["auto"] and partes[2:3] == ["off"]:
                return self.aprendiz.auto(False)
            if partes[1:2] == ["auto"] and partes[2:3] == ["on"]:
                texto, preguntar = self.aprendiz.pedir_auto()
                if preguntar:
                    self.pendiente = ("auto", None)
                return texto
            if partes[1:2] == ["confirmar"] and partes[2:3] in (["on"], ["off"]) and hasattr(self.aprendiz, "poner_confirmar"):
                return self.aprendiz.poner_confirmar(partes[2] == "on")
            sugerido = self._parecido(partes[1] if len(partes) > 1 else "", ("auto", "confirmar") if hasattr(self.aprendiz, "poner_confirmar") else ("auto",))
            quisiste = f"¿Quisiste decir «/aprender {sugerido}»? " if sugerido else ""
            return quisiste + "Uso: /aprender auto on|off" + (" · /aprender confirmar on|off" if hasattr(self.aprendiz, "poner_confirmar") else "")

        orden, numero = (partes[1] if len(partes) > 1 else ""), (partes[2] if len(partes) > 2 else "")

        if not orden:
            return self._lista(self.almacen.listar(), "Todavía no he aprendido nada de la web.", "Aprendido de la web:")
        if orden == "exportar":
            return f"Exporté {self.almacen.exportar(self.exportar_a)} entradas a {self.exportar_a}."
        if orden == "borrar" and numero == "todo":
            self.pendiente = ("borrar", "todo")
            return "¿Borro todo lo aprendido de la web? s/N"
        if orden in ("ver", "aceptar", "rechazar", "borrar") and numero.isdigit():
            return self._una(orden, int(numero))

        return "Uso: /aprendido [ver N | aceptar N | rechazar N | borrar N | borrar todo | exportar]"

    def _una(self, orden, id_):
        entrada = self.almacen.ver(id_)

        if entrada is None:
            return f"No hay entrada {id_}."
        if orden == "ver":
            lineas = [f"[{id_}] {entrada['afirmacion']}", f"Cita: «{entrada['cita']}»",
                      f"Fuente: {entrada['url']} ({entrada['titulo'] or entrada['dominio']})",
                      f"Consultado: {entrada['fecha_consulta'][:10]} · página: {entrada['fecha_pagina'] or 'sin fecha'}",
                      f"Confianza: {entrada['confianza']} · estado: {entrada['estado']} · caduca: {entrada['caduca']} · "
                      f"modo: {entrada['modo']}", f"Consulta: «{entrada['consulta']}»"]
            lineas += [f"Apoya: {u}" for u in entrada["apoyan"]] + [f"Contradice: {u}" for u in entrada["contradicen"]]
            return "\n".join(lineas)
        if orden == "aceptar":
            self.almacen.aceptar(id_)
            return f"Entrada {id_} aceptada: ya la cito como aprendida de la web."
        if orden == "rechazar":
            self.almacen.rechazar(id_)
            return f"Entrada {id_} rechazada: no la cito."

        self.pendiente = ("borrar", id_)
        return f"¿Borro la entrada {id_} («{entrada['afirmacion'][:80]}»)? s/N"

    @staticmethod
    def _lista(entradas, vacio, titulo):
        if not entradas:
            return vacio
        return "\n".join([titulo] + [f"- [{e['id']}] ({e['estado']}, {e['confianza']}) {e['afirmacion']} — {e['dominio']}"
                                     for e in entradas])


def cita_para_buscar(almacen, pregunta: str, n: int = 3) -> str:
    """El bloque aparte de /buscar con lo aprendido (solo estado `aprendido`, sin caducar), o ""."""
    entradas = almacen.buscar(pregunta, n)

    if not entradas:
        return ""

    return "\n".join([f"{TITULO_BUSCAR}:"] + [f"- {e['afirmacion']} — {e['url']} ({e['fecha_consulta'][:10]})"
                                               for e in entradas])

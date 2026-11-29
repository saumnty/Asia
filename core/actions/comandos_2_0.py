"""B2: los comandos "/" de 2.0, solo con el flag asia_2_0 y sobre el motor de la sesión.

Se reconocen por su primera palabra exacta (core/commands.py, COMMANDS_2_0): ningún texto de 1.0 empieza así.
Lo que responden no entra en el historial de la charla ni en el resumen de la sesión (puede traer contenido
de archivos o de herramientas, y como "texto del usuario" saldría a un proveedor externo).
"""
from pathlib import Path

from core.commands import COMMANDS_2_0, name_2_0
from core.permissions import puente
from core.provenance import Fragment, record
from core.session import Session


class Comandos2Actions:
    def command_2_0(self, text) -> str | None:
        """El nombre del comando de 2.0 con que empieza text, o None (también con el flag apagado)."""
        if not puente.activo(getattr(self, "settings", None)):
            return None

        return name_2_0(text)

    def handle_command_2_0(self, text) -> str:
        name = self.command_2_0(text)
        sesion = self.sesion_permisos()

        try:
            engine = sesion.motor()
        except (ValueError, KeyError, TypeError) as error:
            return puente.CONFIG_ROTA.format(error=type(error).__name__)

        handler = getattr(self, COMMANDS_2_0[name])
        return self.correr_con_permisos(name.lstrip("/"), lambda ask: handler(text, engine, ask))

    def comandos2(self, engine):
        """Comandos2 (y su servidor MCP) para el motor de la sesión; se rehace si el motor cambia."""
        from core.comandos2 import Comandos2

        current = getattr(self, "_comandos2", None)

        if current is None or current.engine is not engine:
            self.close_comandos2()
            current = self._comandos2 = Comandos2(engine, journal=puente.diario(), settings=self.settings,
                                                  ask=self.sesion_permisos().ask)

        return current

    def close_comandos2(self):
        current, self._comandos2 = getattr(self, "_comandos2", None), None

        if current is not None:
            current.close()

    def run_comandos2(self, text, engine, ask) -> str:
        return self.comandos2(engine).handle(text)

    def run_gastos(self, text, engine, ask) -> str:
        from core.gastos.comandos import manejar
        from core.gastos.libro import LibroGastos

        libro = LibroGastos.desde_config({"gastos": self.settings.get("gastos")})
        return manejar(text, libro) or "Uso: /gastos"

    def run_saber(self, text, engine, ask) -> str:
        from core import conocimiento

        base = conocimiento.BaseConocimiento(engine)
        vetoed = self.knowledge_veto(text, base)

        if vetoed:
            return vetoed

        answer = conocimiento.manejar(text, base, self.settings, ask)

        # Lo que sale de la base es de archivos del usuario: etiqueta "rag" (no sale sin autorización).
        if text.split()[1:2] == ["buscar"]:
            record(Fragment(conocimiento.ETIQUETA, answer))

        return answer

    def knowledge_veto(self, text, base) -> str | None:
        """/saber agregar y reindexar añaden o indexan fuentes: las mismas reglas prohibido que /indexar."""
        words = text.split(None, 2)
        sub = words[1].lower() if len(words) > 1 else ""

        if sub == "agregar" and len(words) > 2:
            paths = [words[2].strip().strip('"')]
        elif sub == "reindexar":
            paths = [row[1] for row in base.fuentes()]
        else:
            paths = []

        for path in paths:
            vetoed = puente.vetado_indexar("add_source", "saber", str(Path(path).expanduser()), self.settings)

            if vetoed:
                return vetoed

        return None

    def run_arnes(self, text, engine, ask) -> str:
        from core import arnes

        return arnes.manejar(text, Session.get_user_cwd(), engine, puente.diario(), self.settings, ask)

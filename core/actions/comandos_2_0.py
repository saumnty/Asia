"""B2: los comandos "/" de 2.0, solo con el flag asia_2_0 y sobre el motor de la sesión.

Se reconocen por su primera palabra exacta (core/commands.py, COMMANDS_2_0): ningún texto de 1.0 empieza así.
Lo que responden no entra en el historial de la charla ni en el resumen de la sesión (puede traer contenido
de archivos o de herramientas, y como "texto del usuario" saldría a un proveedor externo).
"""
from core.commands import COMMANDS_2_0, name_2_0
from core.permissions import puente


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

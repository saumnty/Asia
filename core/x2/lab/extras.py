"""Subcomandos de S+ que no son un lector: adaptadores (Ghidra, Frida, ARTEX) y comparar dos binarios."""
from pathlib import Path

from core.permissions import LEER, Request
from core.x2.comun import puerta
from core.x2.lab import adaptadores

USO_ADAPTADOR = "Uso: /laboratorio adaptador <ghidra|frida> <ruta> · /laboratorio adaptador artex <objetivo> · /laboratorio adaptadores"


def manejar(brain, sub, argumento, engine, ask) -> str:
    if sub == "adaptadores":
        return adaptadores.catalogo()
    if sub == "adaptador":
        palabras = argumento.split(maxsplit=1)
        if len(palabras) != 2 or palabras[0].lower() not in adaptadores.FICHAS:
            return USO_ADAPTADOR
        nombre, destino = palabras[0].lower(), palabras[1].strip().strip('"')
        runner = getattr(brain, f"runner_{nombre}", None)
        if nombre == "artex":
            return adaptadores.artex(brain, destino, engine, ask, runner)
        from core.x2.lab import comando
        ruta = comando.resolver(destino)
        paso = comando.autorizar_lectura(brain, engine, ask, ruta)
        if not paso:
            return paso.motivo or "Sin permiso para leer ese archivo."
        motivo = comando.validar(ruta)
        if motivo:
            return motivo
        return (adaptadores.ghidra if nombre == "ghidra" else adaptadores.frida)(brain, ruta, engine, ask, runner)
    return "Todavía no está."

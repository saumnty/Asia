"""Pedir una contraseña con la entrada oculta (2.x). Nunca por la línea del chat: lo que escribes en el chat va al historial y
al modelo; esto lee directo de la terminal, sin eco, y el resultado solo se pasa a core/x2/cifrado.py.

Sin terminal (salida redirigida, ventanita, voz) no se pide: devuelve None y el comando lo dice.
"""
import sys


def pedir(mensaje: str) -> str | None:
    """La contraseña tecleada (oculta), o None si no hay terminal, si cancelas (Ctrl+C, Ctrl+D) o si la dejas vacía."""
    try:
        if not sys.stdin.isatty():
            return None
    except (AttributeError, ValueError):
        return None

    try:
        try:
            from prompt_toolkit import prompt

            texto = prompt(mensaje, is_password=True)
        except ImportError:
            import getpass

            texto = getpass.getpass(mensaje)
    except (EOFError, KeyboardInterrupt):
        return None

    return texto or None


def pedir_dos_veces(pedir_una, mensaje: str, repetir: str = "Otra vez, para confirmar: ") -> tuple:
    """(contraseña, "") si las dos coinciden; (None, por qué) si no. `pedir_una` es secreto.pedir o lo que inyecte una prueba."""
    primera = pedir_una(mensaje)

    if primera is None:
        return None, "No hay contraseña (cancelado, o no hay una terminal donde pedirla oculta)."

    segunda = pedir_una(repetir)

    if segunda != primera:
        return None, "No coinciden las dos contraseñas: no hice nada."

    return primera, ""

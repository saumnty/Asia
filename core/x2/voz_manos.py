"""2.x: pulsar-y-hablar y conversación seguida sobre una VoiceSession. Comandos: /pulsar y /conversacion (on|off).

Cableado al launcher detrás de asia_2_x; **simulado, sin probar con micrófono ni teclado reales**. Encender cualquiera
de las dos pasa por el motor de permisos y vale solo para la sesión. Sin tecla por defecto: la de pulsar-y-hablar la
por defecto es Ctrl+Espacio (15-dic) y la puedes cambiar en settings.json («tecla_hablar_2x»: "F8", de F1 a F12, o
"ctrl+espacio", "ctrl+f8"…); solo se consulta, sin gancho de teclado.

La conversación seguida no escucha mientras haya una confirmación pendiente: un "sí" que se cuele de la sala no puede
aprobar nada.
"""
import os
import re
import sys
import threading
import time
from contextlib import contextmanager

from core.permissions import EJECUTAR, Request
from core.x2.comun import puerta

ESPERA_S = 8                # lo que espera a que sigas hablando
MAX_TURNOS = 10             # una sala con ruido no deja el micrófono abierto para siempre
SIN_FIN_MS = 10 ** 9        # con la tecla pulsada, una pausa no corta la frase
DESPEDIDAS = frozenset({"ya", "gracias", "nada mas", "nada más", "para", "silencio", "adios", "adiós"})
CONVERSACION = "conversacion_seguida_2x"      # valores de sesión
PULSAR = "pulsar_hablar_2x"
TECLA = "tecla_hablar_2x"                     # de tu settings.json
TECLA_DEFECTO = "ctrl+espacio"
VENTANA = "ventana_hablar_2x"                 # valor de sesión: la ventana donde encendiste /pulsar
CADA_S = 0.05
SIN_TECLA = f'La tecla de "{TECLA}" no vale: usa "ctrl+espacio", "F8" (de F1 a F12) o "ctrl+f8".'


PREGUNTAS = {"pulsar-y-hablar": "¿Enciendo la tecla para hablar en esta sesión?",
             "conversación seguida": "¿Dejo el micrófono abierto unos segundos después de cada respuesta, en esta sesión?"}


def activar(que: str, settings, engine, ask=None):
    """La puerta (flag y tu «sí») para "pulsar-y-hablar" o "conversación seguida"."""
    return puerta(settings, engine, Request(
        "voz", "ejecutar", que, nivel=EJECUTAR, origen="voz_manos",
        pregunta=PREGUNTAS.get(que, f"¿Activo {que} en esta sesión?"), detalle="Usa tu micrófono. El audio no se guarda en disco."), ask)


@contextmanager
def _config(session, **cambios):
    antes = session.config
    session.config = {**antes, **cambios}

    try:
        yield
    finally:
        session.config = antes


GRACIA = 12      # sondeos (~0,4 s) al empezar en los que una tecla «suelta» no corta: el vigía ya vio la pulsación
SUELTA = 3       # sondeos seguidos (~0,1 s) sin tecla para darla por soltada: un parpadeo de la ventana no corta


def soltada(pulsada, gracia: int = GRACIA, seguidos: int = SUELTA):
    """Una función stop_requested() para session.listen: True cuando la tecla lleva `seguidos` sondeos sin pulsarse,
    sin contar los primeros `gracia`. Así una tecla que parpadea al empezar (la ventana activa cambia un instante,
    el sondeo llega justo entre dos pulsaciones) no deja la escucha vacía."""
    estado = {"vistos": 0, "sueltos": 0}

    def parar() -> bool:
        estado["vistos"] += 1
        estado["sueltos"] = 0 if pulsada() else estado["sueltos"] + 1
        return estado["vistos"] > gracia and estado["sueltos"] >= seguidos

    return parar


ESPERA_TECLA_S = 0.3     # lo que se espera a ver la tecla al empezar: el vigía la vio, pero puede parpadear


def pulsar_y_hablar(session, pulsada, espera: float = ESPERA_TECLA_S, dormir=time.sleep):
    """Escucha mientras la tecla siga pulsada. Devuelve lo oído, o None si la tecla no se ve en `espera` segundos
    (una pulsación vieja o ajena no abre el micrófono)."""
    limite = time.monotonic() + espera

    while not pulsada():
        if time.monotonic() >= limite:
            return None

        dormir(CADA_S / 2)

    with _config(session, silence_ms=SIN_FIN_MS):
        return session.listen(stop_requested=soltada(pulsada))


def vaciar_teclado():
    """Tira las pulsaciones que se acumularon en la consola mientras se mantenía la tecla (la repetición automática de
    Ctrl+Espacio): sin esto llegarían todas al siguiente mensaje. Devuelve cuántas tiró."""
    try:
        import msvcrt
    except ImportError:
        return 0

    tiradas = 0

    while msvcrt.kbhit() and tiradas < 10_000:
        msvcrt.getwch()
        tiradas += 1

    return tiradas


def _primer_plano() -> int:
    if sys.platform != "win32":
        return 0

    import ctypes

    return int(ctypes.windll.user32.GetForegroundWindow() or 0)


def _consola() -> int:
    if sys.platform != "win32":
        return 0

    import ctypes

    return int(ctypes.windll.kernel32.GetConsoleWindow() or 0)


def _pid_de(ventana) -> int:
    """El proceso dueño de una ventana (0 si no se sabe)."""
    if sys.platform != "win32" or not ventana:
        return 0

    import ctypes
    from ctypes import wintypes

    pid = wintypes.DWORD(0)
    ctypes.windll.user32.GetWindowThreadProcessId(wintypes.HWND(ventana), ctypes.byref(pid))
    return int(pid.value)


def _procesos() -> dict:
    """{pid: (pid del padre, nombre del ejecutable, creado)} de todos los procesos (Windows; {} en otro sistema)."""
    if sys.platform != "win32":
        return {}

    import ctypes
    from ctypes import wintypes

    class Entrada(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_void_p), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]

    kernel = ctypes.windll.kernel32
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel.OpenProcess.restype = wintypes.HANDLE
    foto = kernel.CreateToolhelp32Snapshot(0x2, 0)             # TH32CS_SNAPPROCESS

    if foto in (None, wintypes.HANDLE(-1).value):
        return {}

    def creado(pid) -> int:
        manejador = kernel.OpenProcess(0x1000, False, pid)     # PROCESS_QUERY_LIMITED_INFORMATION

        if not manejador:
            return 0

        tiempos = [wintypes.FILETIME() for _ in range(4)]
        ok = kernel.GetProcessTimes(manejador, *[ctypes.byref(t) for t in tiempos])
        kernel.CloseHandle(manejador)
        return (tiempos[0].dwHighDateTime << 32 | tiempos[0].dwLowDateTime) if ok else 0

    tabla = {}

    try:
        entrada = Entrada()
        entrada.dwSize = ctypes.sizeof(Entrada)
        hay = kernel.Process32FirstW(foto, ctypes.byref(entrada))

        while hay:
            tabla[int(entrada.th32ProcessID)] = (int(entrada.th32ParentProcessID), entrada.szExeFile.lower(), 0)
            hay = kernel.Process32NextW(foto, ctypes.byref(entrada))
    finally:
        kernel.CloseHandle(foto)

    return {pid: (padre, exe, creado(pid)) for pid, (padre, exe, _) in tabla.items()}


# Solo estos cuentan como «Asia»: intérpretes y terminales. Un programa con muchas ventanas (VS Code, el Explorador,
# un gestor de archivos) que lanzó a Asia corta la cadena: Ctrl+Espacio es el IntelliSense de VS Code, por ejemplo.
# Para esos vale solo la ventana donde encendiste /pulsar.
PERMITIDOS = frozenset({"python.exe", "pythonw.exe", "py.exe", "cmd.exe", "powershell.exe", "pwsh.exe", "bash.exe",
                        "sh.exe", "conhost.exe", "openconsole.exe", "windowsterminal.exe", "wt.exe"})
MAX_PROFUNDIDAD = 12


def pids_de_asia(tabla: dict, pid: int, consola: int = 0) -> frozenset:
    """Asia (su pid) y la cadena de procesos que la lanzó (shell, OpenConsole, Windows Terminal, VS Code…), más el
    dueño de la ventana de su consola. Se corta en el primer padre que no es intérprete ni terminal (PERMITIDOS), en
    uno que no existe o pudo nacer después del hijo (pid reutilizado; sin su hora de creación, tampoco se fía) y a las
    MAX_PROFUNDIDAD vueltas."""
    propios = {pid}
    actual, visto = pid, set()

    for _ in range(MAX_PROFUNDIDAD):
        if actual not in tabla or actual in visto:
            break

        visto.add(actual)
        padre, _, nacio = tabla[actual]

        if padre not in tabla or tabla[padre][1] not in PERMITIDOS or padre == actual:
            break

        if nacio and (not tabla[padre][2] or tabla[padre][2] > nacio):  # el padre es posterior o no se sabe: pid reutilizado
            break

        propios.add(padre)
        actual = padre

    if consola:
        propios.add(consola)

    return frozenset(propios)


_PROPIOS = None


def _raiz(ventana) -> int:
    """La ventana de más arriba de la que cuelga otra (GA_ROOTOWNER); la misma si no se sabe."""
    if sys.platform != "win32" or not ventana:
        return ventana

    import ctypes

    return int(ctypes.windll.user32.GetAncestor(ventana, 3) or ventana)


def _propios() -> frozenset:
    """Los pids de Asia y su terminal; se calculan una vez (la cadena de padres no cambia mientras corre)."""
    global _PROPIOS

    if _PROPIOS is None:
        tabla = _procesos()
        dueno = _pid_de(_raiz(_consola()))              # Windows Terminal: la ventana de la consola cuelga de la suya
        _PROPIOS = pids_de_asia(tabla, os.getpid(), dueno if tabla.get(dueno, (0, ""))[1] in PERMITIDOS else 0)

    return _PROPIOS


def en_foco(ventana=None) -> bool:
    """La ventana activa es de Asia: su proceso es Asia o uno de los que la lanzaron (la terminal), no otro programa.
    Se compara el PID, no solo el handle; además vale la ventana exacta donde encendiste /pulsar (`ventana`: así
    funciona también con VS Code o con una terminal que no lanzó Asia). En Windows Terminal cuenta cualquier pestaña."""
    activa = _primer_plano()

    if not activa:
        return False

    pid = _pid_de(activa)
    return pid in _propios() or activa == ventana if pid else activa in (ventana, _consola())


VK_CTRL, VK_ESPACIO, VK_F1 = 0x11, 0x20, 0x70


def codigos_de(nombre) -> tuple:
    """Los códigos de tecla de «ctrl+espacio», «F8» o «ctrl+f8»; () si no vale. Sin nombre: la de por defecto."""
    partes = [p.strip().lower() for p in str(nombre or TECLA_DEFECTO).split("+")]
    teclas = {"ctrl": VK_CTRL, "control": VK_CTRL, "espacio": VK_ESPACIO, "space": VK_ESPACIO}
    codigos = []

    for p in partes:
        funcion = re.fullmatch(r"f([1-9]|1[0-2])", p)
        codigo = VK_F1 + int(funcion[1]) - 1 if funcion else teclas.get(p)

        if codigo is None or codigo in codigos:
            return ()

        codigos.append(codigo)

    # válidas: una tecla de función sola, o Ctrl + (espacio o una tecla de función). Espacio solo, nunca.
    esfuncion = lambda c: VK_F1 <= c <= VK_F1 + 11
    valida = (len(codigos) == 1 and esfuncion(codigos[0])) or \
             (len(codigos) == 2 and codigos[0] == VK_CTRL and (codigos[1] == VK_ESPACIO or esfuncion(codigos[1])))
    return tuple(codigos) if valida else ()


def _abajo(codigo) -> bool:
    import ctypes

    return bool(ctypes.windll.user32.GetAsyncKeyState(codigo) & 0x8000)


def tecla_pulsada(nombre, ventana=None):
    """Una función pulsada() para la tecla (Windows), o None si no vale. La tecla es global, así que solo cuenta con
    la ventana de Asia delante: Ctrl+Espacio en otro programa no abre el micrófono."""
    codigos = codigos_de(nombre)

    if not codigos or sys.platform != "win32":
        return None

    return lambda: all(_abajo(c) for c in codigos) and en_foco(ventana)


class VigiaTecla:
    """Mientras se espera el mensaje, mira la tecla y avisa una vez al pulsarla."""

    def __init__(self, pulsada, avisar, cada: float = CADA_S):
        self.pulsada, self.avisar, self.cada = pulsada, avisar, cada
        self._fin = threading.Event()
        self._hilo = threading.Thread(target=self._mirar, name="asia-tecla", daemon=True)

    def start(self):
        self._hilo.start()
        return self

    def _mirar(self):
        # Una tecla que ya estaba pulsada al empezar no cuenta: hay que soltarla antes.
        antes = True

        while not self._fin.wait(self.cada):
            ahora = bool(self.pulsada())

            if ahora and not antes:
                self.avisar()
                return

            antes = ahora

    def stop(self):
        self._fin.set()
        self._hilo.join(1)


def despedida(texto: str) -> bool:
    return " ".join(texto.lower().strip(" .,!¡¿?").split()) in DESPEDIDAS


def conversacion_seguida(session, responder, hay_pendiente, max_turnos: int = MAX_TURNOS) -> int:
    """Tras una respuesta, sigue escuchando ESPERA_S sin palabra de activación. responder(texto) atiende cada frase.
    Termina con silencio, una despedida, una confirmación pendiente o max_turnos. Devuelve las frases atendidas."""
    turnos = 0

    while turnos < max_turnos and (oido := escuchar_seguido(session, hay_pendiente)) is not None:
        responder(oido.text)
        turnos += 1

    return turnos


def escuchar_seguido(session, hay_pendiente, parar=lambda: False):
    """Una frase de seguimiento, o None: con algo pendiente, silencio o una despedida no hay más."""
    if hay_pendiente():
        return None

    session.wait_reading()                          # que no se oiga a sí misma

    with _config(session, start_timeout_s=ESPERA_S):
        oido = session.listen(parar)

    # Otra vez: la pregunta pudo salir mientras escuchaba.
    if not oido.text or despedida(oido.text) or hay_pendiente():
        return None

    return oido


def _interruptor(brain, resto, engine, ask, que: str, clave: str, uso: str) -> str:
    from core.actions.models import set_session

    accion = str(resto or "").strip().lower()

    if accion == "off":
        set_session(**{clave: None})
        return f"Apagado: {que}."

    if accion != "on":
        return f"{uso} · ahora: {'on' if brain.settings.get(clave) else 'off'}."

    if clave == PULSAR and not codigos_de(brain.settings.get(TECLA)):
        return SIN_TECLA

    puerta_ = activar(que, brain.settings, engine, ask)

    if not puerta_.permitido:
        return puerta_.motivo or "No lo activé."

    if clave == PULSAR:
        set_session(**{VENTANA: _primer_plano() or None})
        _propios()                                                  # la cadena de procesos, ahora y no en la 1.ª pulsación

    set_session(**{clave: True})
    return f"Activado para esta sesión: {que}. Necesita el modo voz (/voz) y no funciona en /silencio."


def comando_conversacion(brain, resto, engine, ask) -> str:
    return _interruptor(brain, resto, engine, ask, "conversación seguida", CONVERSACION, "Uso: /conversacion on|off")


def comando_pulsar(brain, resto, engine, ask) -> str:
    return _interruptor(brain, resto, engine, ask, "pulsar-y-hablar", PULSAR, "Uso: /pulsar on|off")

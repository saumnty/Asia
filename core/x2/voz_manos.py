"""2.x: pulsar-y-hablar y conversación seguida sobre una VoiceSession. Comandos: /pulsar (on|off) y /conversacion [on|off].

Cableado al launcher detrás de asia_2_x; **simulado, sin probar con micrófono ni teclado reales**. Encender cualquiera
de las dos pasa por el motor de permisos y vale solo para la sesión. La tecla de pulsar-y-hablar es Ctrl+F8 por defecto
(Windows Terminal se queda Ctrl con la barra espaciadora) y la puedes cambiar en settings.json («tecla_hablar_2x»: "F8",
de F1 a F12, o "ctrl+f8"…); solo se consulta, sin gancho de teclado.

La conversación seguida no escucha mientras haya una confirmación pendiente: un "sí" que se cuele de la sala no puede
aprobar nada.
"""
import os
import re
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass

from core import diagnostico
from core import plataforma
from core.permissions import EJECUTAR, Request
from core.x2.comun import puerta

ESPERA_S = 15               # lo que espera a que sigas hablando
ESPERA = "conversacion_espera_2x"            # de tu settings.json: segundos de esa ventana (entre 3 y 60)
MAX_TURNOS = 10             # una sala con ruido no deja el micrófono abierto para siempre
SIN_FIN_MS = 10 ** 9        # con la tecla pulsada, una pausa no corta la frase
DESPEDIDAS = frozenset({"ya", "gracias", "nada mas", "nada más", "para", "silencio", "adios", "adiós"})
CONVERSACION = "conversacion_seguida_2x"      # valores de sesión
PULSAR = "pulsar_hablar_2x"
PRUEBA = "pulsar_prueba_2x"                   # valor de sesión: cada pulsación muestra el diagnóstico en vez de enviar
NATIVO = "pulsar_nativo_2x"                   # valor de sesión: el micrófono se abre a su frecuencia propia y se remuestrea
TECLA = "tecla_hablar_2x"                     # de tu settings.json
TECLA_DEFECTO = "ctrl+f8"
VENTANA = "ventana_hablar_2x"                 # valor de sesión: la ventana donde encendiste /pulsar
CADA_S = 0.05
SIN_TECLA = f'La tecla de "{TECLA}" no vale: usa "ctrl+f8", "F8" (de F1 a F12) o "ctrl+espacio".'
SIN_VER_TRAS = 5      # líneas enviadas con /pulsar encendido y sin ver la tecla antes de avisar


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


@contextmanager
def microfono_modo(session, nativo: bool):
    """Mismo micrófono y mismo session.listen que Enter; solo cambia, si se pide, que se abra a la frecuencia propia."""
    mic = getattr(session, "microphone", None)
    antes = getattr(mic, "nativo", False)

    if mic is not None and nativo:
        mic.nativo = True

    try:
        yield
    finally:
        if mic is not None:
            mic.nativo = antes


def ruta_micro(session) -> str:
    """Qué camino abrió la última escucha (dispositivo, frecuencias, blocksize, latencia, modo y cuándo se abrió)."""
    ruta = getattr(getattr(session, "microphone", None), "ruta", None) or {}

    if not ruta:
        return "Camino del micrófono: (no se abrió)"

    latencia = ruta.get("latencia")
    return (f"Camino del micrófono: {ruta.get('modo')} · {ruta.get('dispositivo')} · abre a {ruta.get('frecuencia')} Hz"
            f" (Asia usa {ruta.get('destino')}) · blocksize {ruta.get('blocksize')} · latencia "
            f"{f'{latencia * 1000:.0f} ms' if isinstance(latencia, (int, float)) else '?'} · stream abierto {ruta.get('apertura')}"
            " · el mismo session.listen que Enter")


def pulsar_y_hablar(session, pulsada, espera: float = ESPERA_TECLA_S, dormir=time.sleep, nativo: bool = False,
                    al_abrir=None):
    """Escucha mientras la tecla siga pulsada. Devuelve lo oído, o None si la tecla no se ve en `espera` segundos
    (una pulsación vieja o ajena no abre el micrófono). al_abrir() se llama justo antes de abrirlo."""
    limite = time.monotonic() + espera

    while not pulsada():
        if time.monotonic() >= limite:
            return None

        dormir(CADA_S / 2)

    if al_abrir:
        al_abrir()

    with _config(session, silence_ms=SIN_FIN_MS), microfono_modo(session, nativo):
        return session.listen(stop_requested=soltada(pulsada))


def info_entrada(sd=None) -> list:
    """Las líneas sobre el micrófono: dispositivo de entrada, canales, frecuencia propia y si acepta la de Asia (16 kHz).
    Sin sounddevice o sin dispositivo lo dice; nunca lanza."""
    from core.voice.audio import SAMPLE_RATE

    try:
        if sd is None:
            import sounddevice as sd

        dispositivo = sd.query_devices(kind="input")
        indice = dispositivo.get("index", "?")
        lineas = [f"Dispositivo de entrada: [{indice}] {dispositivo.get('name')} (canales {dispositivo.get('max_input_channels')})",
                  f"Frecuencia propia del dispositivo: {int(dispositivo.get('default_samplerate') or 0)} Hz · Asia graba a "
                  f"{SAMPLE_RATE} Hz"]

        try:
            sd.check_input_settings(device=dispositivo.get("index"), samplerate=SAMPLE_RATE, channels=1, dtype="float32")
            lineas.append(f"El dispositivo acepta {SAMPLE_RATE} Hz mono: sí")
        except Exception as error:
            lineas.append(f"El dispositivo acepta {SAMPLE_RATE} Hz mono: NO ({type(error).__name__}: {error})")

        return lineas
    except Exception as error:
        return [f"No pude consultar el micrófono ({type(error).__name__}: {error})"]


@dataclass
class Prueba:
    """Lo medido en una pulsación de /pulsar prueba."""
    espera_ms: int = 0              # lo que tardó en verse la tecla (o lo esperado si no se vio)
    vista: bool = False
    sondeos: int = 0                # cuántas veces se miró la tecla mientras se grababa
    sondeos_pulsada: int = 0
    primer_suelta: int = 0          # sondeo en que se dio por soltada (0: no se soltó antes de acabar la grabación)
    tramos: int = 0                 # tramos grabados (32 ms cada uno)
    pico: float = 0.0               # nivel máximo de la señal, de 0 a 1
    rms_max: float = 0.0
    motivo: str = ""
    texto: str = ""
    error: str = ""
    en_foco: bool | None = None
    bajada: bool | None = None


def _db(nivel: float) -> str:
    import math

    return f"{20 * math.log10(nivel):.0f} dBFS" if nivel > 0 else "-inf dBFS (silencio absoluto)"


def prueba_pulsar(session, pulsada, bajada=None, foco=None, espera: float = ESPERA_TECLA_S, dormir=time.sleep,
                  nativo: bool = False) -> Prueba:
    """Lo mismo que pulsar_y_hablar, pero midiendo: cuánto tardó en verse la tecla, cuántos sondeos la vieron, cuántos
    tramos se grabaron, el nivel máximo del audio y por qué paró. `bajada()` es la tecla sin mirar la ventana y `foco()`
    si Asia está delante: así se ve si falla la tecla, la ventana o el audio. No guarda audio."""
    datos = Prueba()
    inicio = time.monotonic()
    limite = inicio + espera

    def instantanea():
        datos.bajada = bool(bajada()) if bajada else None
        datos.en_foco = bool(foco()) if foco else None

    while not pulsada():
        if time.monotonic() >= limite:
            datos.espera_ms = int((time.monotonic() - inicio) * 1000)
            instantanea()
            return datos

        dormir(CADA_S / 2)

    datos.vista, datos.espera_ms = True, int((time.monotonic() - inicio) * 1000)
    def mirada() -> bool:                    # una sola mirada por sondeo, como en la escucha real
        hay = bool(pulsada())
        datos.sondeos += 1
        datos.sondeos_pulsada += hay
        return hay

    parar = soltada(mirada)

    def contar() -> bool:
        fin = parar()

        if fin and not datos.primer_suelta:
            datos.primer_suelta = datos.sondeos

        return fin

    def nivel(tramo):
        import numpy as np

        datos.tramos += 1
        absoluto = np.abs(np.asarray(tramo, dtype=np.float32))

        if len(absoluto):
            datos.pico = max(datos.pico, float(absoluto.max()))
            datos.rms_max = max(datos.rms_max, float(np.sqrt(np.mean(np.square(absoluto)))))

    try:
        with _config(session, silence_ms=SIN_FIN_MS), microfono_modo(session, nativo):
            oido = session.listen(stop_requested=contar, on_level=nivel)

        datos.motivo, datos.texto = str(getattr(oido, "reason", "") or ""), str(getattr(oido, "text", "") or "")
    except Exception as error:
        datos.error = f"{type(error).__name__}: {error}"

    # session.listen llama «enter» a cualquier corte pedido desde fuera: aquí quien corta es la tecla.
    if datos.motivo == "enter" and datos.primer_suelta:
        datos.motivo = "se soltó la tecla"

    instantanea()
    return datos


def informe_prueba(datos: Prueba, entrada=()) -> str:
    """El diagnóstico de una pulsación, en líneas cortas; con la causa probable solo cuando los datos la dicen."""
    from core.voice.audio import FRAME, SAMPLE_RATE

    ms = int(datos.tramos * FRAME / SAMPLE_RATE * 1000)
    lineas = ["── /pulsar prueba ──", *entrada,
              f"Tecla: {'vista' if datos.vista else 'NO vista'} tras {datos.espera_ms} ms (tope {int(ESPERA_TECLA_S * 1000)} ms)"
              f" · tecla bajada (sin mirar la ventana): {_si_no(datos.bajada)} · Asia delante: {_si_no(datos.en_foco)}"]

    if datos.vista:
        lineas.append(f"Sondeos de la tecla: {datos.sondeos} ({datos.sondeos_pulsada} con la tecla bajada)"
                      + (f" · la dio por soltada en el sondeo {datos.primer_suelta}" if datos.primer_suelta else ""))
        lineas.append(f"Grabó: {ms} ms ({datos.tramos} tramos de 32 ms) · nivel máximo: {datos.pico:.4f} ({_db(datos.pico)})"
                      f" · RMS máximo: {datos.rms_max:.4f} ({_db(datos.rms_max)})")
        lineas.append(f"Motivo de fin: {datos.motivo or '(ninguno)'} · texto: «{datos.texto}»")

    if datos.vista and datos.tramos and datos.pico == 0:
        lineas.append("Audio todo ceros: prueba «/pulsar prueba nativo» (abre el micrófono a su frecuencia propia y remuestrea)"
                      " o revisa el micrófono en Windows.")

    if datos.error:
        lineas.append(f"Error al escuchar: {datos.error}")

    return "\n".join(lineas)


def _si_no(valor) -> str:
    return "?" if valor is None else "sí" if valor else "no"


def vaciar_teclado():
    """Tira las pulsaciones que se acumularon en la consola mientras se mantenía la tecla (la repetición automática de
    la tecla de hablar): sin esto llegarían todas al siguiente mensaje. Devuelve cuántas tiró."""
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
    if not plataforma.es_windows():
        return 0

    import ctypes

    return int(ctypes.windll.user32.GetForegroundWindow() or 0)


def _consola() -> int:
    if not plataforma.es_windows():
        return 0

    import ctypes

    return int(ctypes.windll.kernel32.GetConsoleWindow() or 0)


def _pid_de(ventana) -> int:
    """El proceso dueño de una ventana (0 si no se sabe)."""
    if not plataforma.es_windows() or not ventana:
        return 0

    import ctypes
    from ctypes import wintypes

    pid = wintypes.DWORD(0)
    ctypes.windll.user32.GetWindowThreadProcessId(wintypes.HWND(ventana), ctypes.byref(pid))
    return int(pid.value)


def _procesos() -> dict:
    """{pid: (pid del padre, nombre del ejecutable, creado)} de todos los procesos (Windows; {} en otro sistema)."""
    if not plataforma.es_windows():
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
# un gestor de archivos) que lanzó a Asia corta la cadena: sus atajos son suyos.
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
    if not plataforma.es_windows() or not ventana:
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
    """Los códigos de tecla de «ctrl+f8», «F8» o «ctrl+espacio»; () si no vale. Sin nombre: la de por defecto."""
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
    la ventana de Asia delante: la tecla en otro programa no abre el micrófono."""
    codigos = codigos_de(nombre)

    if not codigos or not plataforma.es_windows():
        return None

    return lambda: all(_abajo(c) for c in codigos) and en_foco(ventana)


def info_ventana(ventana=None) -> str:
    """La ventana que tiene el foco y por qué cuenta (o no) como de Asia; para el diagnóstico. Nunca lanza."""
    try:
        activa = _primer_plano()
        pid = _pid_de(activa)
        nombre = (_procesos().get(pid) or (0, "?"))[1]
        return (f"Ventana activa: {activa} (pid {pid}, {nombre}) · ventana de /pulsar on: {ventana or '?'} · "
                f"consola de Asia: {_consola()} · pids de Asia y su terminal: {sorted(_propios())}")
    except Exception as error:
        return f"No pude ver la ventana activa ({type(error).__name__})"


def prueba_de_pulsacion(session, brain) -> str:
    """/pulsar prueba: una pulsación medida de punta a punta (la misma tecla y el mismo micrófono que /pulsar); el informe."""
    ventana = brain.settings.get(VENTANA)
    nombre = brain.settings.get(TECLA)
    codigos = codigos_de(nombre)
    pulsada = getattr(brain, "tecla_2x", None) or tecla_pulsada(nombre, ventana)

    if pulsada is None:
        return "Esta prueba necesita Windows y una tecla válida."

    bajada = (lambda: all(_abajo(c) for c in codigos)) if codigos and plataforma.es_windows() else None
    datos = prueba_pulsar(session, pulsada, bajada, lambda: en_foco(ventana), nativo=bool(brain.settings.get(NATIVO)))
    return informe_prueba(datos, [*info_entrada(), ruta_micro(session), info_ventana(ventana)])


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


def espera_seguida(settings) -> float:
    """Los segundos de la ventana de la conversación seguida: ESPERA_S, o tu «conversacion_espera_2x»."""
    try:
        return min(60.0, max(3.0, float(settings.get(ESPERA) or ESPERA_S)))
    except (TypeError, ValueError):
        return ESPERA_S


def nombre_tecla(nombre=None) -> str:
    """«ctrl+f8» → «Ctrl+F8», para los mensajes."""
    return "+".join(parte.strip().capitalize() for parte in str(nombre or TECLA_DEFECTO).split("+"))


def aviso_sin_tecla(nombre=None) -> str:
    return (f"(Desde que encendiste /pulsar no he recibido {nombre_tecla(nombre)}. Si la mantuviste y no salió "
            "«Escuchando…», tu terminal u otro programa se la queda: cambia «tecla_hablar_2x» en settings.json, "
            "o usa Enter en una línea vacía.)")


def escuchar_seguido(session, hay_pendiente, parar=lambda: False, espera: float = ESPERA_S):
    """Una frase de seguimiento, o None: con algo pendiente, silencio o una despedida no hay más."""
    ajustes = getattr(session, "settings", None)

    if hay_pendiente():
        diagnostico.anotar("V05", "seguida_no_escucha", settings=ajustes, motivo="algo pendiente")
        return None

    session.wait_reading()                          # que no se oiga a sí misma

    with _config(session, start_timeout_s=espera):
        oido = session.listen(parar)

    # Otra vez: la pregunta pudo salir mientras escuchaba.
    motivo = ("sin texto" if not oido.text else "despedida" if despedida(oido.text)
              else "algo pendiente" if hay_pendiente() else "")
    diagnostico.anotar("V05", "seguida_oyo", settings=ajustes, fin=getattr(oido, "reason", ""), largo=len(oido.text or ""),
                       espera_s=espera, descartado=motivo)
    return None if motivo else oido


def _interruptor(brain, resto, engine, ask, que: str, clave: str, uso: str) -> str:
    from core.actions.models import set_session

    accion = str(resto or "").strip().lower()

    if accion == "off":
        set_session(**{clave: None, **({PRUEBA: None, NATIVO: None} if clave == PULSAR else {})})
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
    texto = f"Activado para esta sesión: {que}. Necesita el modo voz (/voz) y no funciona en /silencio."

    if clave != PULSAR:
        return texto

    tecla = nombre_tecla(brain.settings.get(TECLA))
    return (f"{texto} Mantén {tecla} mientras hablas; si no sale «Escuchando…», Asia no está recibiendo la tecla "
            "(tu terminal u otro programa se la queda).")


def comando_conversacion(brain, resto, engine, ask) -> str:
    return _interruptor(brain, str(resto or "").strip() or "on", engine, ask, "conversación seguida", CONVERSACION,
                        "Uso: /conversacion [on|off]")


PRUEBA_TEXTO = ("Modo prueba: con /voz, mantén la tecla, habla y suéltala. En vez de enviar lo que digas, te muestro el micrófono, "
                "la frecuencia, cuántos ms grabó y el nivel máximo. «/pulsar prueba off» sale; no se guarda audio.")


def comando_pulsar(brain, resto, engine, ask) -> str:
    uso = "Uso: /pulsar on|off|prueba"
    partes = str(resto or "").strip().lower().split()

    if partes[:1] == ["prueba"] and len(partes) <= 2:
        from core.actions.models import set_session

        if partes[1:] == ["off"]:
            set_session(**{PRUEBA: None, NATIVO: None})
            return "Salí del modo prueba de /pulsar."

        if partes[1:] and partes[1:] != ["nativo"]:
            return uso

        if not brain.settings.get(PULSAR):
            respuesta = _interruptor(brain, "on", engine, ask, "pulsar-y-hablar", PULSAR, uso)

            if not brain.settings.get(PULSAR):
                return respuesta

        set_session(**{PRUEBA: True, NATIVO: True if partes[1:] else None})
        return PRUEBA_TEXTO + (" Micrófono a su frecuencia propia, remuestreado a 16 kHz (también vale para /pulsar en esta sesión)."
                               if partes[1:] else "")

    return _interruptor(brain, resto, engine, ask, "pulsar-y-hablar", PULSAR, uso)

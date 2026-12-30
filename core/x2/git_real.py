"""El git real del vigía, con topes: tiempo total de la revisión, bytes que añade cada orden y bytes de salida.

git no sabe decir cuánto va a bajar ni tiene tope de tamaño: se mira desde fuera mientras corre y, al pasarse, se mata
el árbol entero (git lanza git-remote-https e index-pack). Lo que quede a medias es «desconocido», nunca «sin cambios».
Sin shell, con entorno mínimo, sin tu configuración global de git y sin preguntar contraseñas. La del sistema se deja
(Git para Windows guarda ahí los certificados); las opciones del vigía (GLOBALES) mandan sobre ella.
"""
import os
import subprocess
import tempfile
import time
from pathlib import Path

from core import programas
from core.maraton.aislamiento import _Job
from core.x2.vigia import ErrorTope, ErrorVigia
from tools.sandbox import kill_tree, minimal_env

TOPE_SEGUNDOS = 120
TOPE_BYTES = 200 * 1024 * 1024
TOPE_SALIDA = 20 * 1024 * 1024
PAUSA = 0.1
_SUSPENDIDO, _SIN_VENTANA = 0x00000004, 0x08000000


def tamano(carpeta) -> int:
    total, pendientes = 0, [str(carpeta)]
    while pendientes:
        try:
            with os.scandir(pendientes.pop()) as entradas:
                for entrada in entradas:
                    try:
                        if entrada.is_dir(follow_symlinks=False):
                            pendientes.append(entrada.path)
                        else:
                            # os.stat y no entrada.stat(): en Windows el segundo da el tamaño atrasado de un
                            # archivo que se está escribiendo.
                            total += os.stat(entrada.path, follow_symlinks=False).st_size
                    except OSError:
                        pass                    # un temporal de git que ya se borró
        except OSError:
            pass
    return total


class GitReal:
    """`git(args, cwd) -> str`, lo que espera Vigia. `programa` es una lista (las pruebas ponen un falso)."""

    def __init__(self, programa=None, tope_segundos=TOPE_SEGUNDOS, tope_bytes=TOPE_BYTES, tope_salida=TOPE_SALIDA):
        self.programa = list(programa) if programa else None
        self.tope_segundos, self.tope_bytes, self.tope_salida = tope_segundos, tope_bytes, tope_salida
        self.limite = None

    def iniciar(self):
        """Empieza a contar el tiempo total: vale para todas las órdenes hasta el siguiente `iniciar`."""
        self.limite = time.monotonic() + self.tope_segundos

    def _orden(self) -> list:
        if self.programa:
            return self.programa
        ruta = programas.git()
        if not ruta:
            raise ErrorVigia("no encuentro git")
        return [ruta]

    def __call__(self, args, cwd) -> str:
        limite = self.limite or time.monotonic() + self.tope_segundos
        if time.monotonic() >= limite:
            raise ErrorTope(f"se pasó el tope de tiempo total ({self.tope_segundos} s)")

        orden = [*self._orden(), *[str(a) for a in args]]

        with tempfile.TemporaryDirectory(prefix="asia_vigia_", ignore_cleanup_errors=True) as temporal:
            env = minimal_env(Path(temporal))
            env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0", GIT_LFS_SKIP_SMUDGE="1",
                       GCM_INTERACTIVE="never")
            salida = Path(temporal) / "salida"
            antes = tamano(cwd)
            job = _Job(None, solo_uno=False) if os.name == "nt" else None
            # Sin job object, en su propio grupo: kill_tree mata el grupo entero (git lanza git-remote-https y otros).
            opciones = {"creationflags": _SUSPENDIDO | _SIN_VENTANA} if job else {"start_new_session": True}
            try:
                with open(salida, "wb") as destino:
                    proceso = subprocess.Popen(orden, cwd=str(cwd), env=env, stdin=subprocess.DEVNULL, stdout=destino,
                                               stderr=subprocess.DEVNULL, **opciones)
                    try:
                        if job:
                            job.adopt(proceso)
                        motivo = self._vigilar(proceso, cwd, salida, limite, antes)
                    finally:
                        if proceso.poll() is None:
                            job.kill() if job else kill_tree(proceso)
                            proceso.kill()
                            proceso.wait(timeout=10)
            except OSError as error:
                raise ErrorVigia(f"no pude correr git ({type(error).__name__})") from None
            finally:
                if job:
                    job.close()

            if motivo:
                raise ErrorTope(motivo)
            if proceso.returncode != 0:
                raise ErrorVigia(f"git falló (código {proceso.returncode})")
            return salida.read_bytes().decode("utf-8", errors="replace")

    def _vigilar(self, proceso, cwd, salida, limite, antes) -> str:
        """Espera a que acabe mirando los topes. "" si no se pasó ninguno (también se miran al terminar)."""
        while True:
            terminado = proceso.poll() is not None
            if tamano(cwd) - antes > self.tope_bytes:
                return f"esta orden pasó el tope de {self.tope_bytes // (1024 * 1024)} MB descargados"
            if salida.stat().st_size > self.tope_salida:
                return "la salida de git pasó el tope"
            if terminado:
                return ""
            if time.monotonic() >= limite:
                return f"se pasó el tope de tiempo total ({self.tope_segundos} s)"
            time.sleep(PAUSA)

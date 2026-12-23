"""Tu llavero local de contraseñas de archivos cifrados (2.x). Un solo archivo, `llavero.asiacif`, cifrado con el mismo formato y con
una **contraseña maestra** que no se guarda en ningún sitio (ni en disco, ni en logs, ni en la memoria de Asia, ni en ningún proveedor).

Guarda etiqueta → contraseña y los nombres de los archivos que la usaron. Se abre al usarlo y se cierra solo a los 10 minutos (o con
`cerrar()`, que llama /salir): mientras está abierto, la maestra y su contenido viven solo en la memoria de este proceso.
`etiquetas()` nunca devuelve contraseñas. Si pierdes la maestra, pierdes el llavero entero: sin ella nadie lo abre.
"""
import atexit
import json
import shutil
import time
from pathlib import Path

from core import paths
from core.atomic_write import write_bytes_atomic
from core.x2 import cifrado
from core.x2.cifrado import ErrorCifrado

MINUTOS = 10
MAX_ETIQUETA = 40
MAX_ENTRADAS = 500
MAX_ARCHIVOS_POR_ETIQUETA = 200
NOMBRE_INTERNO = "llavero.json"


class ErrorLlavero(ErrorCifrado):
    """Un problema del llavero que se le dice al usuario tal cual."""


def etiqueta_valida(texto) -> str:
    etiqueta = " ".join(str(texto or "").split())

    if not etiqueta or len(etiqueta) > MAX_ETIQUETA or not etiqueta.isprintable():
        raise ErrorLlavero(f"La etiqueta tiene que ser un nombre corto (hasta {MAX_ETIQUETA} caracteres).")

    return etiqueta


class Llavero:
    def __init__(self, archivo=None, perfil=None, reloj=time.monotonic, minutos=MINUTOS):
        self.archivo = Path(archivo or paths.LLAVERO_FILE)
        self.perfil = perfil
        self.reloj = reloj
        self.duracion = minutos * 60
        self._datos = None
        self._maestra = None
        self._expira = 0.0

    # ------------------------------------------------------------ estado

    def existe(self) -> bool:
        return self.archivo.is_file()

    @property
    def abierto(self) -> bool:
        if self._datos is not None and self.reloj() >= self._expira:
            self.cerrar()

        return self._datos is not None

    def cerrar(self):
        """Olvida la maestra y el contenido de la memoria."""
        if self._datos is not None:
            for entrada in self._datos.values():
                entrada["clave"] = ""

        self._datos, self._maestra, self._expira = None, None, 0.0

    def _abierto(self) -> dict:
        if not self.abierto:
            raise ErrorLlavero("El llavero está cerrado: ábrelo con /llavero listar.")

        return self._datos

    def _abrir_con(self, maestra, datos):
        self._datos, self._maestra, self._expira = datos, maestra, self.reloj() + self.duracion

    # ------------------------------------------------------------ crear y abrir

    def crear(self, maestra: str):
        if self.existe():
            raise ErrorLlavero("Ya hay un llavero: ábrelo con tu contraseña maestra.")

        self.archivo.parent.mkdir(parents=True, exist_ok=True)
        self._abrir_con(maestra, {})

        try:
            self._guardar()
        except (ErrorCifrado, OSError):
            self.cerrar()
            raise

    def abrir(self, maestra: str):
        """ErrorCifrado (con el mensaje de contraseña mala) si la maestra no es la correcta; el llavero queda cerrado."""
        try:
            blob = self.archivo.read_bytes()
        except OSError:
            raise ErrorLlavero("No pude leer el llavero.") from None

        datos, _ = cifrado.descifrar_bytes(blob, maestra, perfil=self.perfil)

        try:
            contenido = json.loads(datos.decode("utf-8"))
            entradas = contenido["entradas"]
            limpias = {}

            for etiqueta, entrada in entradas.items():
                limpias[str(etiqueta)] = {"clave": str(entrada["clave"]),
                                          "archivos": [str(a) for a in entrada.get("archivos", [])][:MAX_ARCHIVOS_POR_ETIQUETA]}
        except (ValueError, KeyError, TypeError, AttributeError):
            raise ErrorLlavero("El llavero abrió pero su contenido está dañado.") from None

        self._abrir_con(maestra, limpias)

    def _guardar(self, con_copia=True):
        datos = self._abierto()
        contenido = json.dumps({"version": 1, "entradas": datos}, ensure_ascii=False).encode("utf-8")
        blob = cifrado.cifrar_bytes(contenido, self._maestra, NOMBRE_INTERNO, perfil=self.perfil)

        # Se comprueba antes de reemplazar: un llavero que no se pueda abrir de vuelta no sustituye al bueno.
        comprobado, _ = cifrado.descifrar_bytes(blob, self._maestra, perfil=self.perfil)

        if comprobado != contenido:
            raise ErrorLlavero("No pude comprobar el llavero nuevo: sigue el anterior.")

        copia = self.archivo.with_name(self.archivo.name + ".bak")

        if con_copia and self.archivo.exists():
            shutil.copyfile(self.archivo, copia)

        write_bytes_atomic(self.archivo, blob)

        if not con_copia:
            # Al olvidar una etiqueta, la copia anterior todavía la tendría: se quita para que olvidar sea de verdad.
            copia.unlink(missing_ok=True)

    # ------------------------------------------------------------ uso

    def etiquetas(self) -> list:
        """[(etiqueta, [nombres de archivo])]: jamás las contraseñas."""
        return [(e, list(v["archivos"])) for e, v in sorted(self._abierto().items())]

    def obtener(self, etiqueta) -> str | None:
        entrada = self._abierto().get(etiqueta_valida(etiqueta))
        return entrada["clave"] if entrada else None

    def todas(self) -> list:
        """[(etiqueta, contraseña)] para probarlas una a una (nunca se muestran)."""
        return [(e, v["clave"]) for e, v in sorted(self._abierto().items())]

    def guardar(self, etiqueta, contrasena, archivo=None):
        datos = self._abierto()
        etiqueta = etiqueta_valida(etiqueta)

        if not isinstance(contrasena, str) or len(contrasena) < cifrado.MIN_CONTRASENA:
            raise ErrorLlavero(f"La contraseña necesita al menos {cifrado.MIN_CONTRASENA} caracteres.")

        if etiqueta not in datos and len(datos) >= MAX_ENTRADAS:
            raise ErrorLlavero("El llavero está lleno: olvida alguna etiqueta primero.")

        previo = datos.get(etiqueta)

        if previo is not None and previo["clave"] != contrasena:
            raise ErrorLlavero(f"«{etiqueta}» ya guarda otra contraseña: no la cambio sin que la olvides antes "
                               "(los archivos cifrados con la anterior dejarían de tener cómo abrirse).")

        entrada = previo or {"clave": contrasena, "archivos": []}
        nombre = cifrado_nombre(archivo)

        if nombre and nombre not in entrada["archivos"] and len(entrada["archivos"]) < MAX_ARCHIVOS_POR_ETIQUETA:
            entrada["archivos"].append(nombre)

        anterior = dict(datos)
        datos[etiqueta] = entrada

        try:
            self._guardar()
        except (ErrorCifrado, OSError):
            datos.clear()
            datos.update(anterior)
            raise

    def olvidar(self, etiqueta) -> bool:
        datos = self._abierto()
        etiqueta = etiqueta_valida(etiqueta)

        if etiqueta not in datos:
            return False

        anterior = dict(datos)
        del datos[etiqueta]

        try:
            self._guardar(con_copia=False)
        except (ErrorCifrado, OSError):
            datos.clear()
            datos.update(anterior)
            raise

        return True


def cifrado_nombre(ruta) -> str:
    """Solo el nombre base: el llavero no guarda rutas."""
    texto = str(ruta or "").replace("\\", "/").rstrip("/").split("/")[-1]
    return "".join(c for c in texto if c.isprintable())[:120]


_sesion = {"llavero": None}


def sesion() -> Llavero:
    """El llavero de este proceso (el de tu carpeta de datos)."""
    if _sesion["llavero"] is None:
        _sesion["llavero"] = Llavero()
        atexit.register(cerrar_todo)             # al salir (/salir o cerrar la terminal) la maestra se olvida

    return _sesion["llavero"]


def cerrar_todo():
    """Lo que llama /salir: olvida la maestra y el contenido."""
    if _sesion["llavero"] is not None:
        _sesion["llavero"].cerrar()

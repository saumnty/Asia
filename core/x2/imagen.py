"""/imagen (2.x, flag asia_2_x): arreglos clásicos de una foto, solo con Pillow. Sin modelos, sin red, sin OpenCV.

    /imagen <archivo> aclarar | contraste | recortar | enderezar | ruido | ampliar [2|3|4]

Reglas (2x_DISENO.md, secciones 11 y 15.1):
- **Nunca toca el original.** La copia va a una carpeta de salida propia (data/imagenes/, ignorada por git) con el
  nombre `<original>_<operación>.png` y creación exclusiva; si existe, `_2`, `_3`… hasta 100 y luego error.
- Leer pasa por el motor de permisos (fuera de la carpeta de trabajo pregunta; rutas de red, enlaces y flujos NTFS
  los trata el motor) y escribir también. Sin nadie que conteste, lo que preguntaría se niega.
- Tope de bytes (se leen como mucho MAX_BYTES + 1) y de píxeles de entrada y de salida, mirados **antes de decodificar**
  (la cabecera dice el tamaño). Lista cerrada de formatos por los primeros bytes, no por la extensión:
  PNG, JPEG, WebP y BMP. Un archivo con varios cuadros se procesa solo por el primero, y lo dice.
- La orientación EXIF se aplica antes de borrar los metadatos. La copia no lleva EXIF (ubicación incluida), ni
  texto, ni perfil de color: si el original tenía perfil, lo dice.
- «enderezar» solo escribe si ve una inclinación clara; si no, lo dice y no escribe nada. Igual «recortar».
- Bitácora (logs/imagen.jsonl): operación, formato, tamaños y resultado; **nunca el nombre ni el contenido**.
- Lo que vuelve de la imagen es solo un archivo nuevo: ningún texto leído de ella entra a la charla ni dispara nada.
"""
import io
import json
import math
import os
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from core import flag_2x, paths
from core.permissions import Request
from core.x2 import vision

MAX_BYTES = 25 * 1024 * 1024               # punto de partida a medir (2x_DISENO.md, 15.1)
MAX_PIXELES_ENTRADA = 40_000_000
MAX_PIXELES_SALIDA = 40_000_000
MAX_INTENTOS_NOMBRE = 100
OPERACIONES = ("aclarar", "contraste", "recortar", "enderezar", "ruido", "ampliar")
FACTORES = (2, 3, 4)
FORMATOS = ("PNG", "JPEG", "WEBP", "BMP")

USO = ("Uso: /imagen <archivo> aclarar | contraste | recortar | enderezar | ruido | ampliar [2|3|4]. "
       "Nunca cambia el original: deja una copia PNG sin metadatos en data/imagenes/.")
FLAG_APAGADO = "Esto es de 2.x: enciende asia_2_x en tu settings.json."


@dataclass
class Resultado:
    ok: bool
    mensaje: str
    salida: Path | None = None


class ImagenError(Exception):
    """Algo que se le dice al usuario tal cual (sin datos del archivo)."""


# ---------------------------------------------------------------- leer con topes

def formato_por_cabecera(datos: bytes) -> str | None:
    """PNG, JPEG, WEBP o BMP según los primeros bytes; None si no es ninguno."""
    if datos.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if datos.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if datos[:4] == b"RIFF" and datos[8:12] == b"WEBP":
        return "WEBP"
    if datos[:2] == b"BM":
        return "BMP"
    return None


def leer_bytes(ruta: Path) -> bytes:
    """Los bytes del archivo, con tope: no se lee más de MAX_BYTES + 1."""
    if ruta.is_symlink() or os.path.normcase(os.path.realpath(ruta)) != os.path.normcase(os.path.abspath(ruta)):
        raise ImagenError("Ese archivo es un enlace o pasa por uno: no lo sigo.")
    if not ruta.is_file():
        raise ImagenError("No encuentro ese archivo (o no es un archivo).")

    with open(ruta, "rb") as archivo:
        datos = archivo.read(MAX_BYTES + 1)

    if len(datos) > MAX_BYTES:
        raise ImagenError(f"Pesa más de {MAX_BYTES // (1024 * 1024)} MB: no la abro.")
    if not datos:
        raise ImagenError("El archivo está vacío.")

    return datos


def abrir(datos: bytes):
    """(imagen decodificada, formato, avisos). Mira el tamaño en la cabecera antes de decodificar."""
    from PIL import Image, ImageOps

    formato = formato_por_cabecera(datos[:16])

    if formato is None:
        raise ImagenError("No reconozco el formato: solo abro PNG, JPEG, WebP y BMP (por su contenido, no por la extensión).")

    avisos = []

    try:
        imagen = Image.open(io.BytesIO(datos), formats=[formato])
        ancho, alto = imagen.size

        if ancho < 1 or alto < 1 or ancho * alto > MAX_PIXELES_ENTRADA:
            raise ImagenError(f"Tiene demasiados píxeles (tope {MAX_PIXELES_ENTRADA // 1_000_000} megapíxeles): no la decodifico.")

        cuadros = getattr(imagen, "n_frames", 1)
        if cuadros > 1:
            avisos.append(f"Tiene {cuadros} cuadros: solo uso el primero.")
            imagen.seek(0)

        if imagen.info.get("icc_profile"):
            avisos.append("Tenía perfil de color y la copia no lo conserva (los colores pueden verse algo distintos).")

        imagen.load()
        imagen = ImageOps.exif_transpose(imagen)            # la orientación, antes de borrar los metadatos
    except ImagenError:
        raise
    except Exception as error:                              # Pillow: archivo corrupto, bomba de descompresión…
        raise ImagenError(f"No pude abrirla ({type(error).__name__}).") from None

    return imagen, formato, avisos


# ---------------------------------------------------------------- las operaciones

def _rgb_y_alfa(imagen):
    """(RGB, canal alfa o None): las operaciones trabajan en RGB y el alfa se reaplica igual."""
    from PIL import Image

    tiene_alfa = "A" in imagen.getbands() or "transparency" in imagen.info

    if tiene_alfa:
        rgba = imagen.convert("RGBA")
        return rgba.convert("RGB"), rgba.getchannel("A")

    if imagen.mode in ("I", "I;16", "F"):
        imagen = imagen.point(lambda v: v / 256) if imagen.mode != "F" else imagen.convert("L")

    return imagen.convert("RGB"), None


def _con_alfa(rgb, alfa):
    if alfa is None:
        return rgb

    rgb = rgb.convert("RGBA")
    rgb.putalpha(alfa)
    return rgb


def aclarar(imagen):
    from PIL import ImageEnhance, ImageOps

    rgb, alfa = _rgb_y_alfa(imagen)
    rgb = ImageOps.autocontrast(rgb, cutoff=1)
    return _con_alfa(ImageEnhance.Brightness(rgb).enhance(1.3), alfa), "Aclarada (autocontraste suave y +30 % de brillo)."


def contraste(imagen):
    from PIL import ImageEnhance, ImageOps

    rgb, alfa = _rgb_y_alfa(imagen)
    rgb = ImageOps.autocontrast(rgb, cutoff=1)
    return _con_alfa(ImageEnhance.Contrast(rgb).enhance(1.3), alfa), "Más contraste (autocontraste y +30 %)."


def ruido(imagen):
    """Quita el ruido de sal y pimienta con un filtro de mediana 3×3 de Pillow (sin OpenCV). Suaviza un poco los bordes
    finos: es la copia, el original no cambia."""
    from PIL import ImageFilter

    rgb, alfa = _rgb_y_alfa(imagen)
    return _con_alfa(rgb.filter(ImageFilter.MedianFilter(3)), alfa), "Ruido reducido (filtro de mediana 3×3 de Pillow; puede suavizar detalles finos)."


def _color_de_fondo(rgb):
    """El color más repetido de las cuatro esquinas."""
    ancho, alto = rgb.size
    esquinas = [rgb.getpixel(p) for p in ((0, 0), (ancho - 1, 0), (0, alto - 1), (ancho - 1, alto - 1))]
    return max(set(esquinas), key=esquinas.count)


def recortar(imagen):
    from PIL import Image, ImageChops

    rgb, alfa = _rgb_y_alfa(imagen)
    fondo = _color_de_fondo(rgb)
    diferencia = ImageChops.difference(rgb, Image.new("RGB", rgb.size, fondo)).convert("L").point(lambda v: 255 if v > 24 else 0)
    caja = diferencia.getbbox()

    if caja is None:
        raise ImagenError("No hay nada distinto del fondo: no recorté.")

    ancho, alto = rgb.size
    margen = 2
    caja = (max(caja[0] - margen, 0), max(caja[1] - margen, 0), min(caja[2] + margen, ancho), min(caja[3] + margen, alto))
    area = (caja[2] - caja[0]) * (caja[3] - caja[1])

    if area >= 0.98 * ancho * alto:
        raise ImagenError("No veo bordes sobrantes que recortar; no escribí nada.")

    cortada = rgb.crop(caja)
    alfa = alfa.crop(caja) if alfa is not None else None
    return _con_alfa(cortada, alfa), f"Recortada de {ancho}×{alto} a {cortada.width}×{cortada.height}."


ANGULOS = [a / 2 for a in range(-16, 17)]                # de −8° a 8°, de medio en medio
MEJORA_MINIMA = 1.15                                      # cuánto más «ordenadas» deben quedar las filas
ANGULO_MINIMO = 0.5


def _puntaje(chica, angulo) -> float:
    """Cuánto varían las medias de las filas tras girar: con texto o líneas rectas, es máximo al enderezar."""
    from PIL import Image

    girada = chica.rotate(angulo, resample=Image.BILINEAR, fillcolor=255)
    columna = girada.resize((1, girada.height), Image.BOX)
    filas = list(getattr(columna, "get_flattened_data", columna.getdata)())
    media = sum(filas) / len(filas)
    return sum((f - media) ** 2 for f in filas) / len(filas)


def enderezar(imagen):
    """Gira hasta ±8°. Solo con Pillow: mejor puntaje de las filas. Si no hay inclinación clara, no escribe nada."""
    from PIL import Image, ImageOps

    rgb, alfa = _rgb_y_alfa(imagen)
    gris = ImageOps.autocontrast(rgb.convert("L"))
    gris.thumbnail((400, 400))

    if gris.getextrema()[1] - gris.getextrema()[0] < 40:
        raise ImagenError("La imagen es casi lisa: no hay con qué medir la inclinación. No escribí nada.")

    base = _puntaje(gris, 0)
    mejor_angulo, mejor = max(((a, _puntaje(gris, a)) for a in ANGULOS), key=lambda par: par[1])

    if abs(mejor_angulo) < ANGULO_MINIMO or base <= 0 or mejor / base < MEJORA_MINIMA:
        raise ImagenError("No veo una inclinación clara con solo Pillow; no la giré ni escribí nada.")

    fondo = _color_de_fondo(rgb)
    rad = math.radians(abs(mejor_angulo))
    ancho_g = rgb.width * math.cos(rad) + rgb.height * math.sin(rad)
    alto_g = rgb.width * math.sin(rad) + rgb.height * math.cos(rad)

    if ancho_g * alto_g > MAX_PIXELES_SALIDA:                # antes de reservar la memoria del giro
        raise ImagenError("Girada pasaría el tope de píxeles de salida; no la giré.")

    girada = rgb.rotate(mejor_angulo, resample=Image.BICUBIC, expand=True, fillcolor=fondo)

    if girada.width * girada.height > MAX_PIXELES_SALIDA:
        raise ImagenError("Girada pasaría el tope de píxeles de salida; no la giré.")

    if alfa is not None:
        alfa = alfa.rotate(mejor_angulo, resample=Image.BICUBIC, expand=True, fillcolor=0)

    return _con_alfa(girada, alfa), f"Enderezada {mejor_angulo:+.1f}° (estimado; con solo Pillow puede no ser exacto)."


def ampliar(imagen, factor=2):
    from PIL import Image

    ancho, alto = imagen.size

    if factor not in FACTORES:
        raise ImagenError("El factor es 2, 3 o 4.")
    if ancho * factor * alto * factor > MAX_PIXELES_SALIDA:
        raise ImagenError(f"Ampliada ×{factor} pasaría de {MAX_PIXELES_SALIDA // 1_000_000} megapíxeles: no la amplié.")

    rgb, alfa = _rgb_y_alfa(imagen)
    grande = rgb.resize((ancho * factor, alto * factor), Image.LANCZOS)
    alfa = alfa.resize(grande.size, Image.LANCZOS) if alfa is not None else None
    return _con_alfa(grande, alfa), f"Ampliada ×{factor} ({ancho}×{alto} → {grande.width}×{grande.height}, remuestreo Lanczos; no añade detalle nuevo)."


# ---------------------------------------------------------------- escribir sin tocar el original

def nombre_seguro(ruta: Path) -> str:
    base = re.sub(r"[^\w.-]+", "_", ruta.stem, flags=re.UNICODE).strip("._") or "imagen"
    return base[:60]


def candidatos(carpeta: Path, base: str):
    for n in range(1, MAX_INTENTOS_NOMBRE + 1):
        yield carpeta / (f"{base}.png" if n == 1 else f"{base}_{n}.png")


def siguiente_libre(carpeta: Path, base: str) -> Path:
    """El primer `<base>.png`, `<base>_2.png`… que no existe (tope MAX_INTENTOS_NOMBRE)."""
    for destino in candidatos(carpeta, base):
        if not os.path.lexists(destino):
            return destino

    raise ImagenError(f"Ya hay {MAX_INTENTOS_NOMBRE} copias con ese nombre: borra alguna.")


def escribir_exclusivo(carpeta: Path, base: str, imagen) -> Path:
    """Escribe en el primer nombre libre con creación exclusiva (no pisa nada, ni con una carrera). Sin metadatos."""
    carpeta.mkdir(parents=True, exist_ok=True)
    imagen.info.clear()                                   # sin EXIF, texto ni perfil de color

    for destino in candidatos(carpeta, base):
        try:
            with open(destino, "xb") as archivo:
                try:
                    imagen.save(archivo, format="PNG", optimize=False)
                except BaseException:
                    archivo.close()
                    destino.unlink(missing_ok=True)          # nada de una copia a medias
                    raise
            return destino
        except FileExistsError:
            continue

    raise ImagenError(f"Ya hay {MAX_INTENTOS_NOMBRE} copias con ese nombre: borra alguna.")


def registrar(evento: str, operacion: str, formato="", entrada=(0, 0), salida=(0, 0), n_bytes=0, nota="", ruta=None):
    """Una línea por intento: operación, formato, tamaños y resultado. Nunca el nombre ni el contenido."""
    ruta = Path(ruta or paths.IMAGEN_LOG_FILE)

    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        linea = {"hora": datetime.now().isoformat(timespec="seconds"), "evento": evento, "operacion": operacion,
                 "formato": formato, "entrada": list(entrada), "salida": list(salida), "bytes": int(n_bytes),
                 "nota": str(nota)[:60]}

        with open(ruta, "a", encoding="utf-8") as archivo:
            archivo.write(json.dumps(linea, ensure_ascii=False) + "\n")
    except OSError:
        pass


# ---------------------------------------------------------------- el comando

def analizar(resto: str):
    """(ruta, operación, factor) del texto de /imagen, o None. La operación va al final; la ruta puede llevar espacios."""
    texto = str(resto or "").strip()
    factor = 2
    m = re.search(r"\s+ampliar\s+([2-4])\s*$", texto, re.IGNORECASE)

    if m:
        factor, texto, operacion = int(m.group(1)), texto[:m.start()], "ampliar"
    else:
        m = re.search(r"\s+(" + "|".join(OPERACIONES) + r")\s*$", texto, re.IGNORECASE)

        if not m:
            return None

        texto, operacion = texto[:m.start()], m.group(1).lower()

    ruta = texto.strip().strip('"').strip("'").strip()
    return (ruta, operacion, factor) if ruta else None


def procesar(ruta, operacion, factor, engine, ask=None, salida=None, bitacora=None) -> Resultado:
    """Una imagen, una operación. engine: el motor de permisos; ask: quien contesta (o None: se niega lo que pregunte)."""
    ruta = Path(ruta)
    formato, entrada, tam = "", (0, 0), 0

    try:
        permiso = engine.authorize(Request("archivo", "leer", str(ruta), origen="imagen"), ask)

        if not permiso.permitido:
            registrar("negado", operacion, ruta=bitacora)
            return Resultado(False, permiso.mensaje or "No tengo permiso para leer ese archivo.")

        datos = leer_bytes(ruta)
        tam = len(datos)
        imagen, formato, avisos = abrir(datos)
        entrada = imagen.size
        funcion = {"aclarar": aclarar, "contraste": contraste, "recortar": recortar, "enderezar": enderezar,
                   "ruido": ruido}.get(operacion)
        nueva, que = (ampliar(imagen, factor) if operacion == "ampliar" else funcion(imagen))
        carpeta = Path(salida or paths.IMAGENES_DIR)
        base = f"{nombre_seguro(ruta)}_{operacion}"
        previsto = siguiente_libre(carpeta, base)

        escritura = engine.authorize(Request("archivo", "crear", str(previsto), origen="imagen", existe=False), ask)

        if not escritura.permitido:
            registrar("negado", operacion, formato, entrada, ruta=bitacora)
            return Resultado(False, escritura.mensaje or "No tengo permiso para escribir la copia.")

        destino = escribir_exclusivo(carpeta, base, nueva)
        registrar("hecho", operacion, formato, entrada, nueva.size, destino.stat().st_size, ruta=bitacora)
        extra = (" " + " ".join(avisos)) if avisos else ""
        return Resultado(True, f"{que} Copia en {destino} (sin metadatos; el original sigue igual).{extra}", destino)
    except ImagenError as error:
        registrar("sin_cambios", operacion, formato, entrada, n_bytes=tam, nota=type(error).__name__, ruta=bitacora)
        return Resultado(False, str(error))
    except OSError as error:
        registrar("error", operacion, formato, entrada, n_bytes=tam, nota=type(error).__name__, ruta=bitacora)
        return Resultado(False, f"No pude leer o escribir ({type(error).__name__}).")
    except Exception as error:                            # un modo raro de imagen o un fallo de Pillow: no tumba Asia
        registrar("error", operacion, formato, entrada, n_bytes=tam, nota=type(error).__name__, ruta=bitacora)
        return Resultado(False, f"No pude procesarla ({type(error).__name__}); no escribí nada.")


def comando_imagen(brain, resto, engine, ask, salida=None, bitacora=None) -> str:
    """/imagen … (solo con asia_2_x; cableado.comando ya miró el flag)."""
    if not flag_2x.activo(getattr(brain, "settings", None)):
        return FLAG_APAGADO

    partes = str(resto or "").strip().rsplit(maxsplit=1)
    if len(partes) == 2 and partes[1].lower() in vision.OPERACIONES:          # leer lo que dice o lo que se ve
        return vision.comando(brain, partes[0].strip().strip('"'), partes[1].lower(), engine, ask)

    pedido = analizar(resto)

    if pedido is None:
        return USO

    ruta, operacion, factor = pedido
    return procesar(ruta, operacion, factor, engine, ask, salida=salida, bitacora=bitacora).mensaje

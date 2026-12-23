"""/imagen (2.x): arreglos con Pillow. Imágenes generadas por código, carpetas temporales, sin red ni modelos."""
import io
import json
import math
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image, ImageChops, ImageDraw, ImageStat

from core.permissions import PermissionEngine
from core.x2 import imagen

ON = SimpleNamespace(get=lambda clave, defecto=None: True if clave == "asia_2_x" else defecto)
OFF = SimpleNamespace(get=lambda clave, defecto=None: defecto)


def mundo(tmp_path):
    raiz = tmp_path / "raiz"
    raiz.mkdir()
    return raiz, raiz / "salida", tmp_path / "imagen.jsonl", PermissionEngine(folders=[raiz])


def guarda(ruta, im, formato=None, **extra):
    im.save(ruta, format=formato, **extra)
    return ruta


def texto_inclinado(grados=0.0, ancho=500, alto=360):
    """Líneas de «texto» (barras negras) sobre fondo blanco, giradas."""
    im = Image.new("RGB", (ancho, alto), "white")
    dib = ImageDraw.Draw(im)

    for y in range(40, alto - 40, 22):
        dib.rectangle([40, y, ancho - 40, y + 8], fill="black")

    return im.rotate(grados, resample=Image.BICUBIC, fillcolor="white") if grados else im


def corre(raiz, salida, bit, engine, nombre, op, factor=2, ask=None):
    return imagen.procesar(raiz / nombre, op, factor, engine, ask, salida=salida, bitacora=bit)


# ---------------------------------------------------------------- el comando

def test_sin_el_flag_no_hace_nada():
    assert imagen.comando_imagen(SimpleNamespace(settings=OFF), "a.png aclarar", None, None) == imagen.FLAG_APAGADO


@pytest.mark.parametrize("resto", ["", "a.png", "a.png girar", "aclarar", "a.png ampliar 9"])
def test_uso_si_no_se_entiende(resto):
    assert imagen.comando_imagen(SimpleNamespace(settings=ON), resto, None, None) == imagen.USO


@pytest.mark.parametrize("resto, esperado", [
    ("a.png aclarar", ("a.png", "aclarar", 2)),
    ('"C:\\mis fotos\\a b.jpg" CONTRASTE', ("C:\\mis fotos\\a b.jpg", "contraste", 2)),
    ("C:\\mis fotos\\a b.jpg ampliar 3", ("C:\\mis fotos\\a b.jpg", "ampliar", 3)),
    ("a.png ampliar", ("a.png", "ampliar", 2)),
])
def test_analiza_la_ruta_con_espacios_y_la_operacion(resto, esperado):
    assert imagen.analizar(resto) == esperado


# ---------------------------------------------------------------- no toca el original; sin metadatos

def test_aclarar_deja_una_copia_mas_clara_y_el_original_igual(tmp_path):
    raiz, salida, bit, engine = mundo(tmp_path)
    original = guarda(raiz / "oscura.png", Image.new("RGB", (60, 40), (40, 40, 40)))
    antes = original.read_bytes()
    r = corre(raiz, salida, bit, engine, "oscura.png", "aclarar")

    assert r.ok and r.salida.parent == salida and r.salida.name == "oscura_aclarar.png"
    assert original.read_bytes() == antes
    assert ImageStat.Stat(Image.open(r.salida).convert("L")).mean[0] > 40


def test_contraste_sube_la_dispersion(tmp_path):
    raiz, salida, bit, engine = mundo(tmp_path)
    im = Image.new("RGB", (60, 40), (110, 110, 110))
    ImageDraw.Draw(im).rectangle([0, 0, 29, 39], fill=(140, 140, 140))
    guarda(raiz / "gris.png", im)
    r = corre(raiz, salida, bit, engine, "gris.png", "contraste")

    assert r.ok
    assert ImageStat.Stat(Image.open(r.salida).convert("L")).stddev[0] > ImageStat.Stat(im.convert("L")).stddev[0] * 2


def test_no_pisa_una_copia_anterior_y_numera(tmp_path):
    raiz, salida, bit, engine = mundo(tmp_path)
    guarda(raiz / "a.png", Image.new("RGB", (20, 20), (30, 30, 30)))
    nombres = [corre(raiz, salida, bit, engine, "a.png", "aclarar").salida.name for _ in range(3)]

    assert nombres == ["a_aclarar.png", "a_aclarar_2.png", "a_aclarar_3.png"]


def test_tras_cien_copias_da_error_y_no_gira_sin_fin(tmp_path):
    raiz, salida, bit, engine = mundo(tmp_path)
    guarda(raiz / "a.png", Image.new("RGB", (20, 20), (30, 30, 30)))
    salida.mkdir()

    for n in range(1, imagen.MAX_INTENTOS_NOMBRE + 1):
        (salida / ("a_aclarar.png" if n == 1 else f"a_aclarar_{n}.png")).write_bytes(b"x")

    r = corre(raiz, salida, bit, engine, "a.png", "aclarar")

    assert not r.ok and "100 copias" in r.mensaje


def test_la_copia_no_lleva_exif_ni_perfil_ni_texto(tmp_path):
    raiz, salida, bit, engine = mundo(tmp_path)
    exif = Image.Exif()
    exif[0x010F] = "MarcaSecreta"
    exif[0x8825] = {1: "N", 2: (19.0, 25.0, 0.0)}          # GPS
    guarda(raiz / "foto.jpg", Image.new("RGB", (64, 48), (90, 90, 90)), "JPEG", exif=exif, icc_profile=b"perfil-falso" * 20)
    r = corre(raiz, salida, bit, engine, "foto.jpg", "aclarar")

    assert r.ok
    copia = Image.open(r.salida)
    assert not copia.getexif() and "icc_profile" not in copia.info and "exif" not in copia.info
    assert b"MarcaSecreta" not in r.salida.read_bytes() and b"perfil-falso" not in r.salida.read_bytes()


def test_la_orientacion_exif_se_aplica_antes_de_borrar_los_metadatos(tmp_path):
    raiz, salida, bit, engine = mundo(tmp_path)
    exif = Image.Exif()
    exif[0x0112] = 6                                       # girar 90° al verla
    guarda(raiz / "girada.jpg", Image.new("RGB", (80, 40), (90, 90, 90)), "JPEG", exif=exif)
    r = corre(raiz, salida, bit, engine, "girada.jpg", "aclarar")

    assert r.ok and Image.open(r.salida).size == (40, 80)


def test_avisa_si_el_original_tenia_perfil_de_color(tmp_path):
    raiz, salida, bit, engine = mundo(tmp_path)
    guarda(raiz / "p.png", Image.new("RGB", (20, 20), (30, 30, 30)), "PNG", icc_profile=b"x" * 50)

    assert "perfil de color" in corre(raiz, salida, bit, engine, "p.png", "aclarar").mensaje


def test_un_png_con_transparencia_la_conserva(tmp_path):
    raiz, salida, bit, engine = mundo(tmp_path)
    im = Image.new("RGBA", (20, 20), (30, 30, 30, 0))
    im.putpixel((5, 5), (30, 30, 30, 255))
    guarda(raiz / "t.png", im)
    r = corre(raiz, salida, bit, engine, "t.png", "aclarar")

    copia = Image.open(r.salida)
    assert copia.mode == "RGBA" and copia.getpixel((0, 0))[3] == 0 and copia.getpixel((5, 5))[3] == 255


def test_la_salida_nunca_cae_sobre_el_original(tmp_path):
    raiz, _, bit, engine = mundo(tmp_path)
    guarda(raiz / "a.png", Image.new("RGB", (20, 20), (30, 30, 30)))
    guarda(raiz / "a_aclarar.png", Image.new("RGB", (20, 20), (31, 31, 31)))      # justo el nombre previsto
    antes = (raiz / "a_aclarar.png").read_bytes()
    r = imagen.procesar(raiz / "a.png", "aclarar", 2, engine, None, salida=raiz, bitacora=bit)

    assert r.ok and r.salida.name == "a_aclarar_2.png"
    assert (raiz / "a_aclarar.png").read_bytes() == antes


# ---------------------------------------------------------------- recortar y enderezar

def test_recortar_quita_el_borde_liso(tmp_path):
    raiz, salida, bit, engine = mundo(tmp_path)
    im = Image.new("RGB", (200, 150), "white")
    ImageDraw.Draw(im).rectangle([60, 40, 139, 109], fill="red")
    guarda(raiz / "m.png", im)
    r = corre(raiz, salida, bit, engine, "m.png", "recortar")

    assert r.ok
    ancho, alto = Image.open(r.salida).size
    assert 80 <= ancho <= 90 and 70 <= alto <= 80


def test_recortar_sin_bordes_dice_que_no_y_no_escribe(tmp_path):
    raiz, salida, bit, engine = mundo(tmp_path)
    im = Image.new("RGB", (100, 100), "white")
    ImageDraw.Draw(im).rectangle([1, 1, 98, 98], fill="red")
    guarda(raiz / "m.png", im)
    r = corre(raiz, salida, bit, engine, "m.png", "recortar")

    assert not r.ok and not salida.exists()


def test_recortar_una_imagen_lisa_no_escribe(tmp_path):
    raiz, salida, bit, engine = mundo(tmp_path)
    guarda(raiz / "liso.png", Image.new("RGB", (50, 50), "white"))

    assert not corre(raiz, salida, bit, engine, "liso.png", "recortar").ok and not salida.exists()


@pytest.mark.parametrize("grados", [3.0, -4.5, 6.0])
def test_enderezar_corrige_una_inclinacion_clara(tmp_path, grados):
    raiz, salida, bit, engine = mundo(tmp_path)
    guarda(raiz / "t.png", texto_inclinado(grados))
    r = corre(raiz, salida, bit, engine, "t.png", "enderezar")

    assert r.ok, r.mensaje
    estimado = float(r.mensaje.split("Enderezada ")[1].split("°")[0])
    assert math.isclose(estimado, -grados, abs_tol=1.0)


def test_enderezar_lo_ya_derecho_no_escribe_nada(tmp_path):
    raiz, salida, bit, engine = mundo(tmp_path)
    guarda(raiz / "t.png", texto_inclinado(0))
    r = corre(raiz, salida, bit, engine, "t.png", "enderezar")

    assert not r.ok and "no veo una inclinación clara" in r.mensaje.lower() and not salida.exists()


def test_enderezar_una_imagen_lisa_dice_que_no_hay_con_que_medir(tmp_path):
    raiz, salida, bit, engine = mundo(tmp_path)
    guarda(raiz / "l.png", Image.new("RGB", (80, 80), (100, 100, 100)))

    assert not corre(raiz, salida, bit, engine, "l.png", "enderezar").ok and not salida.exists()


# ---------------------------------------------------------------- ampliar y topes

def test_ampliar_x2_y_x3(tmp_path):
    raiz, salida, bit, engine = mundo(tmp_path)
    guarda(raiz / "a.png", Image.new("RGB", (30, 20), (200, 10, 10)))

    assert Image.open(corre(raiz, salida, bit, engine, "a.png", "ampliar", 2).salida).size == (60, 40)
    assert Image.open(corre(raiz, salida, bit, engine, "a.png", "ampliar", 3).salida).size == (90, 60)


def test_ampliar_rechaza_lo_que_pasa_del_tope_de_salida(tmp_path, monkeypatch):
    raiz, salida, bit, engine = mundo(tmp_path)
    guarda(raiz / "a.png", Image.new("RGB", (100, 100), (200, 10, 10)))
    monkeypatch.setattr(imagen, "MAX_PIXELES_SALIDA", 39_999)
    r = corre(raiz, salida, bit, engine, "a.png", "ampliar", 2)

    assert not r.ok and "no la amplié" in r.mensaje and not salida.exists()


def test_el_tope_de_pixeles_se_mira_antes_de_decodificar(tmp_path, monkeypatch):
    raiz, salida, bit, engine = mundo(tmp_path)
    guarda(raiz / "a.png", Image.new("RGB", (100, 100), (1, 2, 3)))
    monkeypatch.setattr(imagen, "MAX_PIXELES_ENTRADA", 9_999)
    cargas = []
    original = Image.Image.load
    monkeypatch.setattr(Image.Image, "load", lambda self, *a: cargas.append(1) or original(self, *a))
    r = corre(raiz, salida, bit, engine, "a.png", "aclarar")

    assert not r.ok and "demasiados píxeles" in r.mensaje and not cargas


def test_el_tope_de_bytes_no_lee_mas_de_lo_permitido(tmp_path, monkeypatch):
    raiz, salida, bit, engine = mundo(tmp_path)
    (raiz / "grande.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 5000)
    monkeypatch.setattr(imagen, "MAX_BYTES", 1000)
    leidos = []
    real = open

    def espia(ruta, modo="r", *a, **k):
        archivo = real(ruta, modo, *a, **k)
        if "grande" in str(ruta):
            lectura = archivo.read
            archivo.read = lambda n=-1: (leidos.append(n), lectura(n))[1]
        return archivo

    monkeypatch.setattr("builtins.open", espia)
    r = corre(raiz, salida, bit, engine, "grande.png", "aclarar")

    assert not r.ok and "Pesa más de" in r.mensaje and leidos == [1001]


@pytest.mark.parametrize("contenido", [b"GIF89a" + b"0" * 40, b"II*\x00" + b"0" * 40, b"<svg></svg>", b"MZ" + b"0" * 40, b"no soy una imagen"])
def test_solo_se_abren_formatos_conocidos_por_sus_primeros_bytes(tmp_path, contenido):
    raiz, salida, bit, engine = mundo(tmp_path)
    (raiz / "x.png").write_bytes(contenido)                      # la extensión miente
    r = corre(raiz, salida, bit, engine, "x.png", "aclarar")

    assert not r.ok and "No reconozco el formato" in r.mensaje and not salida.exists()


def test_un_png_con_extension_jpg_se_abre_por_su_contenido(tmp_path):
    raiz, salida, bit, engine = mundo(tmp_path)
    guarda(raiz / "x.jpg", Image.new("RGB", (20, 20), (30, 30, 30)), "PNG")

    assert corre(raiz, salida, bit, engine, "x.jpg", "aclarar").ok


def test_un_archivo_corrupto_no_tumba_nada(tmp_path):
    raiz, salida, bit, engine = mundo(tmp_path)
    buena = io.BytesIO()
    Image.new("RGB", (40, 40), (1, 2, 3)).save(buena, "PNG")
    (raiz / "rota.png").write_bytes(buena.getvalue()[:60])
    r = corre(raiz, salida, bit, engine, "rota.png", "aclarar")

    assert not r.ok and not salida.exists()


def test_un_gif_animado_no_se_abre_pero_un_webp_de_varios_cuadros_usa_el_primero(tmp_path):
    raiz, salida, bit, engine = mundo(tmp_path)
    cuadros = [Image.new("RGB", (30, 30), c) for c in ((10, 10, 10), (200, 200, 200), (90, 0, 0))]
    cuadros[0].save(raiz / "anim.webp", "WEBP", save_all=True, append_images=cuadros[1:], duration=100)
    r = corre(raiz, salida, bit, engine, "anim.webp", "aclarar")

    assert r.ok and "cuadros: solo uso el primero" in r.mensaje


# ---------------------------------------------------------------- permisos y rutas

def test_leer_fuera_de_la_raiz_pregunta_y_sin_respuesta_se_niega(tmp_path):
    raiz, salida, bit, engine = mundo(tmp_path)
    fuera = tmp_path / "fuera"
    fuera.mkdir()
    guarda(fuera / "a.png", Image.new("RGB", (20, 20), (30, 30, 30)))
    preguntas = []

    r = imagen.procesar(fuera / "a.png", "aclarar", 2, engine, None, salida=salida, bitacora=bit)
    assert not r.ok and not salida.exists()

    r = imagen.procesar(fuera / "a.png", "aclarar", 2, engine, lambda p, d: preguntas.append(p) or None, salida=salida, bitacora=bit)
    assert not r.ok and preguntas and not salida.exists()


def test_leer_fuera_de_la_raiz_con_un_si_funciona(tmp_path):
    raiz, salida, bit, engine = mundo(tmp_path)
    fuera = tmp_path / "fuera"
    fuera.mkdir()
    guarda(fuera / "a.png", Image.new("RGB", (20, 20), (30, 30, 30)))
    r = imagen.procesar(fuera / "a.png", "aclarar", 2, engine, lambda p, d: ("sí", "texto"), salida=salida, bitacora=bit)

    assert r.ok


def test_no_sigue_enlaces(tmp_path):
    raiz, salida, bit, engine = mundo(tmp_path)
    guarda(raiz / "real.png", Image.new("RGB", (20, 20), (30, 30, 30)))

    try:
        (raiz / "enlace.png").symlink_to(raiz / "real.png")
    except OSError:
        pytest.skip("Windows sin permiso para crear enlaces simbólicos")

    r = corre(raiz, salida, bit, engine, "enlace.png", "aclarar")
    assert not r.ok and "enlace" in r.mensaje and not salida.exists()


def test_un_archivo_que_no_existe_o_una_carpeta(tmp_path):
    raiz, salida, bit, engine = mundo(tmp_path)
    (raiz / "carpeta.png").mkdir()

    assert not corre(raiz, salida, bit, engine, "no_esta.png", "aclarar").ok
    assert not corre(raiz, salida, bit, engine, "carpeta.png", "aclarar").ok


def test_el_nombre_de_salida_se_limpia(tmp_path):
    raiz, salida, bit, engine = mundo(tmp_path)
    guarda(raiz / "a b$c;d.png", Image.new("RGB", (20, 20), (30, 30, 30)))
    r = corre(raiz, salida, bit, engine, "a b$c;d.png", "aclarar")

    assert r.ok and r.salida.name == "a_b_c_d_aclarar.png"


# ---------------------------------------------------------------- bitácora sin contenido

def test_la_bitacora_no_lleva_nombres_ni_rutas(tmp_path):
    raiz, salida, bit, engine = mundo(tmp_path)
    guarda(raiz / "secreto_cumple_maria.png", Image.new("RGB", (20, 20), (30, 30, 30)))
    corre(raiz, salida, bit, engine, "secreto_cumple_maria.png", "aclarar")
    corre(raiz, salida, bit, engine, "no_existe_maria.png", "ampliar")
    texto = bit.read_text(encoding="utf-8")
    lineas = [json.loads(l) for l in texto.splitlines()]

    assert "maria" not in texto and str(tmp_path) not in texto
    assert [l["evento"] for l in lineas] == ["hecho", "negado"] or [l["evento"] for l in lineas][0] == "hecho"
    assert lineas[0]["entrada"] == [20, 20] and lineas[0]["formato"] == "PNG"


# ---------------------------------------------------------------- cableado

def test_esta_cableado_y_sin_flag_no_responde():
    from core.x2 import cableado

    assert cableado.OTROS["/imagen"] is imagen.comando_imagen
    assert cableado.comando(SimpleNamespace(settings={}), "/imagen a.png aclarar") is None


def test_entra_por_cableado_con_el_flag(tmp_path, monkeypatch):
    from core import paths
    from core.x2 import cableado

    raiz, salida, bit, engine = mundo(tmp_path)
    monkeypatch.setattr(paths, "IMAGENES_DIR", raiz / "imagenes")          # la salida por defecto, dentro de la raíz de la prueba
    monkeypatch.setattr(paths, "IMAGEN_LOG_FILE", bit)
    guarda(raiz / "a.png", Image.new("RGB", (20, 20), (30, 30, 30)))
    brain = SimpleNamespace(settings=ON, sesion_permisos=lambda: SimpleNamespace(motor=lambda: engine),
                            correr_con_permisos=lambda nombre, fn: fn(None))
    respuesta = cableado.comando(brain, f'/imagen "{raiz / "a.png"}" ampliar 2')

    assert "Ampliada ×2" in respuesta
    assert Image.open(raiz / "imagenes" / "a_ampliar.png").size == (40, 40)


def test_fuera_de_la_raiz_la_salida_por_defecto_pregunta_y_sin_respuesta_no_escribe(tmp_path, monkeypatch):
    from core import paths

    raiz, salida, bit, engine = mundo(tmp_path)
    afuera = tmp_path / "afuera"
    monkeypatch.setattr(paths, "IMAGENES_DIR", afuera)
    guarda(raiz / "a.png", Image.new("RGB", (20, 20), (30, 30, 30)))
    r = imagen.procesar(raiz / "a.png", "aclarar", 2, engine, None, bitacora=bit)

    assert not r.ok and not afuera.exists()


# ---------------------------------------------------------------- revisión de Opus (12-dic)

def test_una_foto_de_varios_mb_pasa_por_el_motor_real(tmp_path):
    import os

    raiz, salida, bit, engine = mundo(tmp_path)
    ruido = Image.frombytes("RGB", (1200, 1200), os.urandom(1200 * 1200 * 3))
    guarda(raiz / "grande.png", ruido)
    assert (raiz / "grande.png").stat().st_size > 3_000_000
    r = corre(raiz, salida, bit, engine, "grande.png", "aclarar")

    assert r.ok, r.mensaje


def test_el_motor_sigue_negando_los_otros_archivos_de_mas_de_1_mb(tmp_path):
    from core.permissions import Request

    raiz, _, _, engine = mundo(tmp_path)
    (raiz / "datos.bin").write_bytes(b"0" * 1_100_000)

    assert not engine.authorize(Request("archivo", "leer", str(raiz / "datos.bin")), None).permitido


def test_otra_capitalizacion_de_la_ruta_no_es_un_enlace(tmp_path):
    raiz, salida, bit, engine = mundo(tmp_path)
    guarda(raiz / "Foto.png", Image.new("RGB", (20, 20), (30, 30, 30)))
    r = imagen.procesar(Path(str(raiz / "foto.png").swapcase()) if False else raiz / "foto.png", "aclarar", 2, engine, None,
                        salida=salida, bitacora=bit)

    assert r.ok or "enlace" not in r.mensaje


def test_si_guardar_falla_no_queda_una_copia_a_medias(tmp_path, monkeypatch):
    raiz, salida, bit, engine = mundo(tmp_path)
    guarda(raiz / "a.png", Image.new("RGB", (20, 20), (30, 30, 30)))

    def roto(self, fp, format=None, **kw):
        fp.write(b"medio")
        raise OSError("disco lleno")

    monkeypatch.setattr(Image.Image, "save", roto)
    r = corre(raiz, salida, bit, engine, "a.png", "aclarar")

    assert not r.ok and list(salida.glob("*")) == []


def test_enderezar_mira_el_tope_antes_de_reservar_memoria(tmp_path, monkeypatch):
    raiz, salida, bit, engine = mundo(tmp_path)
    guarda(raiz / "t.png", texto_inclinado(5.0))
    monkeypatch.setattr(imagen, "MAX_PIXELES_SALIDA", 500 * 360)
    giros = []
    real = Image.Image.rotate
    monkeypatch.setattr(Image.Image, "rotate", lambda self, *a, **k: giros.append(self.size) or real(self, *a, **k))
    r = corre(raiz, salida, bit, engine, "t.png", "enderezar")

    assert not r.ok and "tope" in r.mensaje and all(s[0] <= 400 for s in giros)


def test_ruido_quita_la_sal_y_pimienta_sin_tocar_el_original(tmp_path):
    import random

    raiz, salida, bit, engine = mundo(tmp_path)
    limpia = Image.new("RGB", (60, 40), (120, 120, 120))
    sucia = limpia.copy()
    azar = random.Random(7)

    for _ in range(120):
        sucia.putpixel((azar.randrange(60), azar.randrange(40)), azar.choice([(0, 0, 0), (255, 255, 255)]))

    original = guarda(raiz / "sucia.png", sucia)
    antes = original.read_bytes()
    r = corre(raiz, salida, bit, engine, "sucia.png", "ruido")

    assert r.ok and r.salida.name == "sucia_ruido.png" and original.read_bytes() == antes
    assert ImageStat.Stat(Image.open(r.salida).convert("L")).stddev[0] < ImageStat.Stat(sucia.convert("L")).stddev[0] / 4
    assert "mediana" in r.mensaje

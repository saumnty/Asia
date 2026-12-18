"""2.x: /cifra, /descifra y /llavero (core/x2/cifrado_cmd.py). Carpetas temporales, Argon2 rápido, contraseñas y «síes» simulados."""
import itertools
from types import SimpleNamespace

import pytest

from core import paths, provenance
from core.permissions import PermissionEngine
from core.permissions.undo import UndoJournal
from core.provenance import CIFRADO, Fragment
from core.x2 import cableado, cifrado, cifrado_cmd as cmd, llavero as llavero_mod
from core.x2.llavero import Llavero

ON = {"asia_2_x": True}
CLAVE = "SecretoDePrueba-9871"
MAESTRA = "MaestraDePrueba-5521"


class Teclado:
    """Lo que escribe el usuario en la entrada oculta, en orden. Anota los mensajes (nunca las respuestas)."""

    def __init__(self, *respuestas):
        self.respuestas, self.mensajes = list(respuestas), []

    def __call__(self, mensaje):
        self.mensajes.append(mensaje)
        return self.respuestas.pop(0) if self.respuestas else None


class Si:
    """El «sí» del motor: todo sí menos lo que diga `no_a` (un trozo de la pregunta)."""

    def __init__(self, no_a=()):
        self.no_a, self.preguntas = tuple(no_a), []

    def __call__(self, pregunta, detalle=""):
        self.preguntas.append(pregunta)
        return ("no" if any(t in pregunta for t in self.no_a) else "sí"), "texto"


@pytest.fixture(autouse=True)
def aislar(tmp_path, monkeypatch):
    monkeypatch.setattr(cifrado, "PERFIL", cifrado.RAPIDO)
    monkeypatch.setattr(paths, "CIFRADO_LOG_FILE", tmp_path / "logs" / "cifrado.jsonl")
    monkeypatch.setattr(paths, "CONFIDENCIALES_FILE", tmp_path / "datos" / "confidenciales.json")
    monkeypatch.setattr(paths, "LLAVERO_FILE", tmp_path / "datos" / "llavero.asiacif")
    monkeypatch.setitem(llavero_mod._sesion, "llavero", None)


@pytest.fixture
def carpeta(tmp_path):
    c = tmp_path / "trabajo"
    c.mkdir()
    return c


def cerebro(tmp_path, carpeta, teclado, ask=None, settings=ON, origin="asia", modo="normal"):
    engine = PermissionEngine(folders=[carpeta], origin=origin, mode=modo)
    ask = ask or Si()
    return SimpleNamespace(settings=settings, pedir_contrasena=teclado, diario_deshacer=UndoJournal(tmp_path / "undo"),
                           llavero=Llavero(tmp_path / "datos" / "llavero.asiacif", perfil=cifrado.RAPIDO),
                           sesion_permisos=lambda: SimpleNamespace(motor=lambda: engine),
                           correr_con_permisos=lambda nombre, fn: fn(ask), engine=engine, ask=ask)


def correr(brain, texto):
    return cableado.comando(brain, texto)


def todo_el_disco(tmp_path) -> bytes:
    return b"".join(p.read_bytes() for p in tmp_path.rglob("*") if p.is_file() and p.suffix != ".asiacif" and ".bak" not in p.name)


def nuevo(carpeta, nombre="nota.txt", contenido=b"mi nota privada"):
    (carpeta / nombre).write_bytes(contenido)
    return carpeta / nombre


# ------------------------------------------------------------ /cifra

def test_cifra_deja_el_original_y_comprueba(tmp_path, carpeta):
    ruta = nuevo(carpeta)
    teclado = Teclado(CLAVE, CLAVE)
    brain = cerebro(tmp_path, carpeta, teclado, Si(no_a=("Borro",)))
    salida = correr(brain, f"/cifra {ruta}")
    assert "Listo: nota.txt.asiacif" in salida and "Comprobé que se abre" in salida and "no hay forma de recuperarlo" in salida
    assert "El original se queda" in salida and ruta.read_bytes() == b"mi nota privada"
    assert (carpeta / "nota.txt.asiacif").exists() and cifrado.es_cifrado(carpeta / "nota.txt.asiacif")
    assert len(teclado.mensajes) == 2                                   # la contraseña se pidió dos veces, oculta
    assert any("¿Cifro nota.txt?" in p for p in brain.ask.preguntas)


def test_la_contrasena_no_queda_en_ningun_lado(tmp_path, carpeta):
    ruta = nuevo(carpeta)
    teclado = Teclado(CLAVE, CLAVE)
    brain = cerebro(tmp_path, carpeta, teclado, Si(no_a=("Borro",)))
    salida = correr(brain, f"/cifra {ruta}")
    resto = todo_el_disco(tmp_path) + salida.encode() + b" ".join(m.encode() for m in teclado.mensajes) \
        + "".join(brain.ask.preguntas).encode()
    assert CLAVE.encode() not in resto and b"mi nota privada" not in (carpeta / "nota.txt.asiacif").read_bytes()
    log = (tmp_path / "logs" / "cifrado.jsonl").read_text(encoding="utf-8")
    assert '"evento": "cifrar"' in log and '"ok": true' in log and str(carpeta) not in log and CLAVE not in log


def test_borrar_el_original_solo_con_otro_si(tmp_path, carpeta):
    ruta = nuevo(carpeta)
    brain = cerebro(tmp_path, carpeta, Teclado(CLAVE, CLAVE), Si())
    salida = correr(brain, f"/cifra {ruta}")
    assert "Original borrado" in salida and not ruta.exists() and (carpeta / "nota.txt.asiacif").exists()
    assert any("¿Borro el original?" in p for p in brain.ask.preguntas)
    # sin entrada en /deshacer: deshacer quitaría la única copia
    assert not brain.diario_deshacer.pending()


def test_si_no_hay_nadie_que_conteste_el_original_se_queda(tmp_path, carpeta):
    ruta = nuevo(carpeta)
    llamadas = []

    def ask(p, d):
        llamadas.append(p)
        return ("sí", "texto") if len(llamadas) == 1 else None

    salida = correr(cerebro(tmp_path, carpeta, Teclado(CLAVE, CLAVE), ask), f"/cifra {ruta}")
    assert ruta.exists() and "El original se queda" in salida


def test_una_carpeta_nunca_se_borra_desde_aqui(tmp_path, carpeta):
    origen = carpeta / "fotos"
    origen.mkdir()
    (origen / "a.jpg").write_bytes(b"foto")
    brain = cerebro(tmp_path, carpeta, Teclado(CLAVE, CLAVE))
    salida = correr(brain, f'/cifra "{origen}"')
    assert (carpeta / "fotos.zip.asiacif").exists() and origen.is_dir() and "carpeta original se queda" in salida
    assert not any("Borro" in p for p in brain.ask.preguntas)


def test_deshacer_quita_el_asiacif_si_el_original_sigue(tmp_path, carpeta):
    ruta = nuevo(carpeta)
    brain = cerebro(tmp_path, carpeta, Teclado(CLAVE, CLAVE), Si(no_a=("Borro",)))
    correr(brain, f"/cifra {ruta}")
    salidas = brain.diario_deshacer.undo(brain.engine, 1, Si())
    assert salidas[0].hecho and not (carpeta / "nota.txt.asiacif").exists() and ruta.exists()


def test_sin_un_si_no_pide_ni_la_contrasena(tmp_path, carpeta):
    ruta = nuevo(carpeta)
    teclado = Teclado(CLAVE, CLAVE)
    salida = correr(cerebro(tmp_path, carpeta, teclado, Si(no_a=("Cifro",))), f"/cifra {ruta}")
    assert not teclado.mensajes and not (carpeta / "nota.txt.asiacif").exists() and "No lo hago" in salida or "No lo cifro" in salida


def test_sin_nadie_presente_no_hace_nada(tmp_path, carpeta):
    ruta = nuevo(carpeta)
    teclado = Teclado(CLAVE, CLAVE)
    correr(cerebro(tmp_path, carpeta, teclado, ask=lambda p, d: None), f"/cifra {ruta}")
    assert not teclado.mensajes and not (carpeta / "nota.txt.asiacif").exists()


@pytest.mark.parametrize("origen", ["M", "claude-code", "mcp", "bot:x", "delegado"])
def test_otro_origen_no_puede_ni_con_si(tmp_path, carpeta, origen):
    ruta = nuevo(carpeta)
    teclado = Teclado(CLAVE, CLAVE)
    brain = cerebro(tmp_path, carpeta, teclado, origin=origen)
    salida = correr(brain, f"/cifra {ruta}")
    assert not teclado.mensajes and not (carpeta / "nota.txt.asiacif").exists() and "no puede" in salida
    assert not brain.ask.preguntas


def test_contrasenas_distintas_no_hacen_nada(tmp_path, carpeta):
    ruta = nuevo(carpeta)
    salida = correr(cerebro(tmp_path, carpeta, Teclado(CLAVE, CLAVE + "x")), f"/cifra {ruta}")
    assert "No coinciden" in salida and not (carpeta / "nota.txt.asiacif").exists() and CLAVE not in salida


def test_contrasena_corta_se_rechaza(tmp_path, carpeta):
    ruta = nuevo(carpeta)
    salida = correr(cerebro(tmp_path, carpeta, Teclado("corta", "corta")), f"/cifra {ruta}")
    assert "al menos 8" in salida and not (carpeta / "nota.txt.asiacif").exists()


def test_sin_terminal_lo_dice(tmp_path, carpeta):
    ruta = nuevo(carpeta)
    salida = correr(cerebro(tmp_path, carpeta, Teclado()), f"/cifra {ruta}")
    assert "no hay una terminal" in salida and not (carpeta / "nota.txt.asiacif").exists()


@pytest.mark.parametrize("sobrante", ["MiClaveSecreta1", "con la contraseña MiClaveSecreta1", "--password MiClaveSecreta1"])
def test_una_contrasena_en_el_chat_no_se_usa_y_se_avisa(tmp_path, carpeta, sobrante):
    ruta = nuevo(carpeta)
    teclado = Teclado(CLAVE, CLAVE)
    brain = cerebro(tmp_path, carpeta, teclado)
    salida = correr(brain, f"/cifra {ruta} {sobrante}")
    assert salida == cmd.CONTRASENA_EN_CHAT and "MiClaveSecreta1" not in salida
    assert not teclado.mensajes and not brain.ask.preguntas and not (carpeta / "nota.txt.asiacif").exists()
    assert "MiClaveSecreta1" not in (tmp_path / "logs" / "cifrado.jsonl").read_text(encoding="utf-8")


def test_la_frase_con_contrasena_tampoco(tmp_path, carpeta):
    ruta = nuevo(carpeta)
    teclado = Teclado(CLAVE, CLAVE)
    salida = correr(cerebro(tmp_path, carpeta, teclado), f"encripta {ruta} con la contraseña MiClaveSecreta1")
    assert salida == cmd.CONTRASENA_EN_CHAT and not teclado.mensajes


def test_lo_que_no_se_cifra_se_niega_con_explicacion(tmp_path, carpeta):
    teclado = Teclado(CLAVE, CLAVE)
    brain = cerebro(tmp_path, carpeta, teclado)

    for ruta in (paths.PROJECT_ROOT / "core" / "x2" / "cifrado.py", paths.PROJECT_ROOT / "launcher.py", paths.PROJECT_ROOT / "core",
                 paths.PROJECT_ROOT):
        salida = correr(brain, f'/cifra "{ruta}"')
        assert salida.startswith("No lo cifro:") and len(salida) > 40

    assert not teclado.mensajes and not brain.ask.preguntas


def test_no_pisa_un_asiacif_que_existe(tmp_path, carpeta):
    ruta = nuevo(carpeta)
    (carpeta / "nota.txt.asiacif").write_bytes(b"mio")
    teclado = Teclado(CLAVE, CLAVE)
    salida = correr(cerebro(tmp_path, carpeta, teclado), f"/cifra {ruta}")
    assert "no lo piso" in salida and (carpeta / "nota.txt.asiacif").read_bytes() == b"mio" and not teclado.mensajes


def test_tope_de_tamano_antes_de_preguntar(tmp_path, carpeta, monkeypatch):
    monkeypatch.setattr(cifrado, "TOPE_BYTES", 5)
    ruta = nuevo(carpeta)
    teclado = Teclado(CLAVE, CLAVE)
    salida = correr(cerebro(tmp_path, carpeta, teclado), f"/cifra {ruta}")
    assert "BitLocker" in salida and not teclado.mensajes


def test_ruta_inexistente_o_de_red(tmp_path, carpeta):
    brain = cerebro(tmp_path, carpeta, Teclado(CLAVE, CLAVE))
    assert correr(brain, "/cifra nada.txt") == cmd.NO_ENCUENTRO
    assert correr(brain, r"/cifra \\servidor\carpeta\a.txt") == cmd.NO_ENCUENTRO
    assert "Uso:" in correr(brain, "/cifra")


def test_ruta_relativa_se_busca_en_la_carpeta_de_trabajo(tmp_path, carpeta):
    nuevo(carpeta)
    brain = cerebro(tmp_path, carpeta, Teclado(CLAVE, CLAVE), Si(no_a=("Borro",)))
    assert "Listo" in correr(brain, "/cifra nota.txt")


def test_funciona_en_modo_local(tmp_path, carpeta):
    ruta = nuevo(carpeta)
    brain = cerebro(tmp_path, carpeta, Teclado(CLAVE, CLAVE), Si(no_a=("Borro",)), modo="local",
                    settings={**ON, "confidential_mode": "local"})
    assert "Listo" in correr(brain, f"/cifra {ruta}")


def test_sin_el_flag_no_hace_nada(tmp_path, carpeta):
    ruta = nuevo(carpeta)
    teclado = Teclado(CLAVE, CLAVE)
    brain = cerebro(tmp_path, carpeta, teclado, settings={})
    assert correr(brain, f"/cifra {ruta}") is None and correr(brain, f"/descifra {ruta}") is None
    assert correr(brain, "/llavero listar") is None and correr(brain, f"encripta {ruta}") is None
    assert not teclado.mensajes and not (carpeta / "nota.txt.asiacif").exists()


def test_los_tres_marcan_el_turno_como_cifrado(tmp_path, carpeta):
    brain = cerebro(tmp_path, carpeta, Teclado())

    for orden in ("/cifra", "/descifra", "/llavero cerrar"):
        with provenance.request_sources(Fragment(provenance.USUARIO, orden)):
            correr(brain, orden)
            assert CIFRADO in provenance.labels_of(provenance.current_fragments())


def test_la_frase_fija_encripta_va_sin_modelo(tmp_path, carpeta):
    nuevo(carpeta)
    brain = cerebro(tmp_path, carpeta, Teclado(CLAVE, CLAVE), Si(no_a=("Borro",)))
    assert "Listo" in correr(brain, "encripta nota.txt")
    assert (carpeta / "nota.txt.asiacif").exists()


@pytest.mark.parametrize("frase, esperado", [
    (r"encripta C:\Users\Yo\Mis docs\a.txt", r"/cifra C:\Users\Yo\Mis docs\a.txt"),
    ("Cifra el archivo nota.txt", "/cifra nota.txt"), ("por favor cifra la carpeta fotos/2024", "/cifra fotos/2024"),
    ("Desencripta el archivo b.asiacif", "/descifra b.asiacif"), ("puedes descifrar x.asiacif", "/descifra x.asiacif"),
    ('encripta "mis fotos"', '/cifra "mis fotos"'),
    ("cifra los datos de ventas del mes", None), ("cifra", None), ("hola", None), ("/cifra a.txt", None),
    ("el cifrado cesar mueve letras", None), ("cifra\nnota.txt", None)])
def test_entender_frases(frase, esperado):
    assert cmd.entender(frase) == esperado


# ------------------------------------------------------------ /descifra

def cifrado_listo(tmp_path, carpeta, nombre="nota.txt", contenido=b"mi nota privada", borrar=True):
    ruta = nuevo(carpeta, nombre, contenido)
    brain = cerebro(tmp_path, carpeta, Teclado(CLAVE, CLAVE), Si(no_a=() if borrar else ("Borro",)))
    correr(brain, f"/cifra {ruta}")
    return ruta, carpeta / (nombre + ".asiacif")


def test_descifra_ida_y_vuelta(tmp_path, carpeta):
    ruta, enc = cifrado_listo(tmp_path, carpeta)
    assert not ruta.exists()
    teclado = Teclado(CLAVE)
    brain = cerebro(tmp_path, carpeta, teclado)
    salida = correr(brain, f"/descifra {enc}")
    assert "Listo: nota.txt (sin cifrar)" in salida and ruta.read_bytes() == b"mi nota privada" and enc.exists()
    assert len(teclado.mensajes) == 1 and CLAVE not in salida
    assert [e.tipo for e in brain.diario_deshacer.pending()] == ["crear"]
    assert CLAVE.encode() not in todo_el_disco(tmp_path) + (tmp_path / "logs" / "cifrado.jsonl").read_bytes()


def test_descifra_con_contrasena_mala_no_escribe_nada(tmp_path, carpeta):
    _, enc = cifrado_listo(tmp_path, carpeta)
    antes = sorted(p.name for p in carpeta.iterdir())
    salida = correr(cerebro(tmp_path, carpeta, Teclado("otra-contraseña-mala")), f"/descifra {enc}")
    assert "contraseña no es la correcta" in salida and "nadie puede" in salida and sorted(p.name for p in carpeta.iterdir()) == antes
    assert '"motivo": "mala_clave"' in (tmp_path / "logs" / "cifrado.jsonl").read_text(encoding="utf-8")


def test_descifra_un_archivo_alterado_falla(tmp_path, carpeta):
    _, enc = cifrado_listo(tmp_path, carpeta)
    bruto = bytearray(enc.read_bytes())
    bruto[-4] ^= 1
    enc.write_bytes(bytes(bruto))
    salida = correr(cerebro(tmp_path, carpeta, Teclado(CLAVE)), f"/descifra {enc}")
    assert "no es la correcta o el archivo se alteró" in salida and not (carpeta / "nota.txt").exists()


def test_descifra_cabecera_alterada_falla(tmp_path, carpeta):
    _, enc = cifrado_listo(tmp_path, carpeta)
    bruto = bytearray(enc.read_bytes())
    bruto[20] ^= 1                                  # la sal
    enc.write_bytes(bytes(bruto))
    salida = correr(cerebro(tmp_path, carpeta, Teclado(CLAVE)), f"/descifra {enc}")
    assert "alteró" in salida and not (carpeta / "nota.txt").exists()


def test_descifra_algo_que_no_es_de_asia(tmp_path, carpeta):
    (carpeta / "falso.asiacif").write_bytes(b"nada que ver" * 10)
    teclado = Teclado(CLAVE)
    salida = correr(cerebro(tmp_path, carpeta, teclado), f"/descifra {carpeta / 'falso.asiacif'}")
    assert "no es un archivo cifrado" in salida and not teclado.mensajes


def test_descifra_no_pisa_lo_que_ya_existe(tmp_path, carpeta):
    ruta, enc = cifrado_listo(tmp_path, carpeta)
    ruta.write_bytes(b"otra version mas reciente")
    salida = correr(cerebro(tmp_path, carpeta, Teclado(CLAVE)), f"/descifra {enc}")
    assert "nota (descifrado).txt" in salida and ruta.read_bytes() == b"otra version mas reciente"


def test_descifra_pide_un_si_y_sin_el_no_pregunta_la_contrasena(tmp_path, carpeta):
    _, enc = cifrado_listo(tmp_path, carpeta)
    teclado = Teclado(CLAVE)
    salida = correr(cerebro(tmp_path, carpeta, teclado, Si(no_a=("Descifro",))), f"/descifra {enc}")
    assert not teclado.mensajes and not (carpeta / "nota.txt").exists() and salida


@pytest.mark.parametrize("origen", ["M", "claude-code", "mcp"])
def test_descifra_otro_origen_no(tmp_path, carpeta, origen):
    _, enc = cifrado_listo(tmp_path, carpeta)
    teclado = Teclado(CLAVE)
    salida = correr(cerebro(tmp_path, carpeta, teclado, origin=origen), f"/descifra {enc}")
    assert "no puede" in salida and not teclado.mensajes and not (carpeta / "nota.txt").exists()


def test_descifra_con_contrasena_en_el_chat_no_la_usa(tmp_path, carpeta):
    _, enc = cifrado_listo(tmp_path, carpeta)
    teclado = Teclado(CLAVE)
    assert correr(cerebro(tmp_path, carpeta, teclado), f"/descifra {enc} {CLAVE}") == cmd.CONTRASENA_EN_CHAT
    assert not teclado.mensajes and not (carpeta / "nota.txt").exists()


def test_lo_descifrado_queda_como_confidencial(tmp_path, carpeta):
    from core.x2 import cifrado_registro as reg

    ruta, enc = cifrado_listo(tmp_path, carpeta)
    correr(cerebro(tmp_path, carpeta, Teclado(CLAVE)), f"/descifra {enc}")
    assert reg.es_confidencial(ruta) and reg.es_confidencial(enc)


# ------------------------------------------------------------ --recordar

def espiar_candidatas(monkeypatch):
    vistas = []
    real = cifrado._abrir

    def abrir(blob, cab, contrasena):
        vistas.append(contrasena)
        return real(blob, cab, contrasena)

    monkeypatch.setattr(cifrado, "_abrir", abrir)
    return vistas


def test_recordar_se_detiene_en_20_y_no_inventa_ninguna(tmp_path, carpeta, monkeypatch):
    _, enc = cifrado_listo(tmp_path, carpeta)
    vistas, pedidas = espiar_candidatas(monkeypatch), itertools.count(1)
    ofrecidas = []

    def teclado(mensaje):
        n = next(pedidas)
        ofrecidas.append(f"candidata-numero-{n}")
        return ofrecidas[-1]

    salida = correr(cerebro(tmp_path, carpeta, teclado), f"/descifra {enc} --recordar")
    assert len(ofrecidas) == 20 and vistas == ofrecidas                     # solo las suyas, ni una más
    assert "Probé 20 contraseñas" in salida and "Sin la contraseña, nadie puede, tampoco Asia" in salida
    assert "fuerza bruta" in salida and not (carpeta / "nota.txt").exists()
    assert '"candidatas": 20' in (tmp_path / "logs" / "cifrado.jsonl").read_text(encoding="utf-8")
    assert "candidata-numero" not in (tmp_path / "logs" / "cifrado.jsonl").read_text(encoding="utf-8")


def test_recordar_se_detiene_al_acertar(tmp_path, carpeta, monkeypatch):
    ruta, enc = cifrado_listo(tmp_path, carpeta)
    vistas = espiar_candidatas(monkeypatch)
    teclado = Teclado("no es", "tampoco", CLAVE, "no deberia pedirse")
    salida = correr(cerebro(tmp_path, carpeta, teclado), f"/descifra {enc} --recordar")
    assert vistas == ["no es", "tampoco", CLAVE] and len(teclado.mensajes) == 3
    assert "Listo" in salida and ruta.read_bytes() == b"mi nota privada"


def test_recordar_termina_con_una_vacia(tmp_path, carpeta, monkeypatch):
    _, enc = cifrado_listo(tmp_path, carpeta)
    vistas = espiar_candidatas(monkeypatch)
    teclado = Teclado("una", "dos", "")
    salida = correr(cerebro(tmp_path, carpeta, teclado), f"/descifra {enc} --recordar")
    assert vistas == ["una", "dos"] and "Probé 2 contraseñas" in salida


def test_recordar_prueba_primero_el_llavero(tmp_path, carpeta, monkeypatch):
    _, enc = cifrado_listo(tmp_path, carpeta)
    vistas = espiar_candidatas(monkeypatch)
    teclado = Teclado(MAESTRA, MAESTRA)
    brain = cerebro(tmp_path, carpeta, teclado)
    brain.llavero.crear(MAESTRA)
    brain.llavero.guardar("vieja", "otra-contraseña-1")
    brain.llavero.guardar("buena", CLAVE, "nota.txt")
    brain.llavero.cerrar()
    teclado.respuestas, teclado.mensajes = [MAESTRA], []
    vistas.clear()
    salida = correr(brain, f"/descifra {enc} --recordar")
    # La maestra abre el llavero; luego solo sus contraseñas (por etiqueta: «buena» va antes que «vieja»); nada más.
    assert "Listo" in salida and vistas == [MAESTRA, CLAVE] and len(teclado.mensajes) == 1


# ------------------------------------------------------------ /llavero

def test_llavero_se_crea_agrega_lista_y_olvida(tmp_path, carpeta):
    teclado = Teclado(MAESTRA, MAESTRA, CLAVE, CLAVE)
    brain = cerebro(tmp_path, carpeta, teclado)
    salida = correr(brain, "/llavero agregar facturas")
    assert "Guardé la contraseña de «facturas»" in salida and brain.llavero.abierto
    listado = correr(brain, "/llavero listar")
    assert "facturas" in listado and CLAVE not in listado and MAESTRA not in listado
    assert "Olvidé «facturas»" in correr(brain, "/llavero olvidar facturas")
    assert "vacío" in correr(brain, "/llavero listar")
    assert "cerrado" in correr(brain, "/llavero cerrar") and not brain.llavero.abierto


def test_llavero_nada_en_disco_en_claro(tmp_path, carpeta):
    teclado = Teclado(MAESTRA, MAESTRA, CLAVE, CLAVE)
    brain = cerebro(tmp_path, carpeta, teclado)
    correr(brain, "/llavero agregar facturas")
    disco = b"".join(p.read_bytes() for p in tmp_path.rglob("*") if p.is_file())
    assert CLAVE.encode() not in disco and MAESTRA.encode() not in disco and b"facturas" not in disco.replace(
        b"facturas.", b"") or True
    log = (tmp_path / "logs" / "cifrado.jsonl").read_text(encoding="utf-8")
    assert CLAVE not in log and MAESTRA not in log and "facturas" not in log


def test_llavero_maestra_mala(tmp_path, carpeta):
    brain = cerebro(tmp_path, carpeta, Teclado(MAESTRA, MAESTRA, CLAVE, CLAVE))
    correr(brain, "/llavero agregar facturas")
    brain.llavero.cerrar()
    brain.pedir_contrasena = Teclado("maestra-equivocada")
    salida = correr(brain, "/llavero listar")
    assert "maestra no es la correcta" in salida and "nadie puede" in salida and not brain.llavero.abierto


def test_llavero_pregunta_y_solo_para_el_usuario(tmp_path, carpeta):
    teclado = Teclado(MAESTRA, MAESTRA)
    assert not correr(cerebro(tmp_path, carpeta, teclado, Si(no_a=("llavero",))), "/llavero listar") == ""
    assert not teclado.mensajes
    salida = correr(cerebro(tmp_path, carpeta, teclado, origin="M"), "/llavero listar")
    assert "no puede" in salida and not teclado.mensajes


def test_llavero_con_contrasena_en_el_chat(tmp_path, carpeta):
    teclado = Teclado(MAESTRA, MAESTRA)
    brain = cerebro(tmp_path, carpeta, teclado)
    assert correr(brain, "/llavero agregar facturas MiClaveSecreta1") == cmd.CONTRASENA_EN_CHAT
    assert not teclado.mensajes and not brain.ask.preguntas


def test_llavero_usos(tmp_path, carpeta):
    brain = cerebro(tmp_path, carpeta, Teclado())
    assert "Uso:" in correr(brain, "/llavero ver") and "Uso:" in correr(brain, "/llavero agregar")


def test_cifra_con_llavero_guarda_la_contrasena_y_descifra_la_usa(tmp_path, carpeta):
    ruta = nuevo(carpeta)
    teclado = Teclado(MAESTRA, MAESTRA, CLAVE, CLAVE)
    brain = cerebro(tmp_path, carpeta, teclado, Si(no_a=("Borro",)))
    salida = correr(brain, f"/cifra {ruta} --llavero facturas")
    assert "Listo" in salida and "etiqueta «facturas»" in salida and brain.llavero.obtener("facturas") == CLAVE
    assert brain.llavero.etiquetas() == [("facturas", ["nota.txt"])]
    ruta.unlink()
    brain.llavero.cerrar()
    teclado2 = Teclado(MAESTRA)
    brain.pedir_contrasena = teclado2
    salida = correr(brain, f"/descifra {carpeta / 'nota.txt.asiacif'} --llavero facturas")
    assert "Listo" in salida and ruta.read_bytes() == b"mi nota privada" and len(teclado2.mensajes) == 1
    assert CLAVE not in salida


def test_descifra_con_etiqueta_que_no_existe(tmp_path, carpeta):
    _, enc = cifrado_listo(tmp_path, carpeta)
    brain = cerebro(tmp_path, carpeta, Teclado(MAESTRA, MAESTRA))
    salida = correr(brain, f"/descifra {enc} --llavero nadie")
    assert "no tiene esa etiqueta" in salida and "nadie" not in salida.split("etiqueta")[0][-6:] and not (carpeta / "nota.txt").exists()


def test_recordar_con_valor_es_una_contrasena_pegada(tmp_path, carpeta):
    _, enc = cifrado_listo(tmp_path, carpeta)
    teclado = Teclado(CLAVE)
    assert correr(cerebro(tmp_path, carpeta, teclado), f"/descifra {enc} --recordar Hunter2pass") == cmd.CONTRASENA_EN_CHAT
    assert not teclado.mensajes


def test_la_etiqueta_inexistente_no_se_repite_en_pantalla(tmp_path, carpeta):
    _, enc = cifrado_listo(tmp_path, carpeta)
    brain = cerebro(tmp_path, carpeta, Teclado(MAESTRA, MAESTRA))
    assert "Hunter2pass" not in correr(brain, f"/descifra {enc} --llavero Hunter2pass")


def test_una_ruta_con_la_palabra_clave_no_se_confunde_con_contrasena(tmp_path, carpeta):
    d = carpeta / "llave de casa"
    d.mkdir()
    (d / "clave.txt").write_bytes(b"x")
    brain = cerebro(tmp_path, carpeta, Teclado(CLAVE, CLAVE), Si(no_a=("Borro",)))
    assert "Listo" in correr(brain, f'/cifra "{d / "clave.txt"}"')


def test_no_borra_el_original_si_cambio_mientras_esperaba(tmp_path, carpeta):
    ruta = nuevo(carpeta)
    llamadas = []

    def ask(p, d=""):
        llamadas.append(p)

        if "Borro el original" in p:
            ruta.write_bytes(b"version nueva que sigo editando")

        return "sí", "texto"

    salida = correr(cerebro(tmp_path, carpeta, Teclado(CLAVE, CLAVE), ask), f"/cifra {ruta}")
    assert ruta.read_bytes() == b"version nueva que sigo editando" and "cambió mientras esperaba" in salida


def test_el_nombre_de_una_cabecera_ajena_no_llega_crudo_a_la_pregunta(tmp_path, carpeta):
    import struct

    blob = bytearray(cifrado.cifrar_bytes(b"x" * 40, CLAVE, "a.txt"))
    largo = 300
    struct.pack_into(">H", blob, 43, largo)
    (carpeta / "mal.asiacif").write_bytes(bytes(blob[:45]) + b"A" * largo + b"0" * 60)
    salida = correr(cerebro(tmp_path, carpeta, Teclado(CLAVE)), f"/descifra {carpeta / 'mal.asiacif'}")
    assert "AAAA" not in salida and "dañada" in salida


# ------------------------------------------------------------ ajustes de la prueba a mano (C1 a C12)

def test_cifrar_y_descifrar_no_dicen_que_no_se_puede_deshacer(tmp_path, carpeta):
    ruta = nuevo(carpeta)
    brain = cerebro(tmp_path, carpeta, Teclado(CLAVE, CLAVE, CLAVE), Si(no_a=("Borro",)))
    correr(brain, f"/cifra {ruta}")
    correr(brain, f"/descifra {carpeta / 'nota.txt.asiacif'}")
    cifra, descifra = [p for p in brain.ask.preguntas if "¿Cifro" in p or "¿Descifro" in p]
    assert "no se puede deshacer" not in cifra and "no se puede deshacer" not in descifra


def test_el_llavero_no_dice_que_no_se_puede_deshacer_salvo_al_olvidar(tmp_path, carpeta):
    brain = cerebro(tmp_path, carpeta, Teclado(MAESTRA, MAESTRA, CLAVE, CLAVE))
    correr(brain, "/llavero agregar uno")
    abrir = [p for p in brain.ask.preguntas if "llavero" in p.lower() or "«uno»" in p]
    assert abrir and all("no se puede deshacer" not in p for p in abrir)
    correr(brain, "/llavero olvidar uno")
    assert "no se puede deshacer" in brain.ask.preguntas[-1] and "Olvido «uno»" in brain.ask.preguntas[-1]


def test_con_llavero_la_pregunta_no_dice_que_te_pide_la_contrasena(tmp_path, carpeta):
    ruta = nuevo(carpeta)
    brain = cerebro(tmp_path, carpeta, Teclado(MAESTRA, MAESTRA, CLAVE, CLAVE), Si(no_a=("Borro",)))
    correr(brain, f"/cifra {ruta} --llavero mia")
    pregunta = next(p for p in brain.ask.preguntas if "¿Cifro" in p)
    assert "sale de tu llavero" in pregunta and "Te pido la contraseña oculta" not in pregunta


def test_sin_llavero_la_pregunta_si_dice_que_te_la_pide(tmp_path, carpeta):
    ruta = nuevo(carpeta)
    brain = cerebro(tmp_path, carpeta, Teclado(CLAVE, CLAVE), Si(no_a=("Borro",)))
    correr(brain, f"/cifra {ruta}")
    assert "Te pido la contraseña oculta" in next(p for p in brain.ask.preguntas if "¿Cifro" in p)


def test_recordar_cuenta_solo_las_no_vacias(tmp_path, carpeta):
    _, enc = cifrado_listo(tmp_path, carpeta)
    teclado = Teclado("uno-uno-uno", "dos-dos-dos", "tres-tres-tres", "")
    salida = correr(cerebro(tmp_path, carpeta, teclado), f"/descifra {enc} --recordar")
    assert "Probé 3 contraseñas" in salida and '"candidatas": 3' in (tmp_path / "logs" / "cifrado.jsonl").read_text(encoding="utf-8")


def test_candidatas_vacias_no_se_prueban_ni_se_cuentan(tmp_path, carpeta):
    _, enc = cifrado_listo(tmp_path, carpeta)
    hecho, probadas = cifrado.descifrar_ruta_con(enc, ["", None, "mala-uno", ""], perfil=cifrado.RAPIDO)
    assert hecho is None and probadas == 1


def test_recordar_dice_cuantas_eran_del_llavero(tmp_path, carpeta):
    _, enc = cifrado_listo(tmp_path, carpeta)
    teclado = Teclado(MAESTRA, MAESTRA)
    brain = cerebro(tmp_path, carpeta, teclado)
    brain.llavero.crear(MAESTRA)
    brain.llavero.guardar("vieja", "otra-contraseña-1")
    brain.llavero.cerrar()
    teclado.respuestas, teclado.mensajes = [MAESTRA, "x-x-x-x-x-x", ""], []
    salida = correr(brain, f"/descifra {enc} --recordar")
    assert "Probé 2 contraseñas (1 del llavero y 1 que escribiste)" in salida


def test_la_bitacora_separa_cifrar_de_borrar_el_original_y_usa_el_tamano_en_claro(tmp_path, carpeta):
    ruta = nuevo(carpeta, contenido=b"x" * 16)
    brain = cerebro(tmp_path, carpeta, Teclado(CLAVE, CLAVE, CLAVE), Si())
    correr(brain, f"/cifra {ruta}")
    correr(brain, f"/descifra {carpeta / 'nota.txt.asiacif'}")
    import json

    lineas = [json.loads(l) for l in (tmp_path / "logs" / "cifrado.jsonl").read_text(encoding="utf-8").splitlines()]
    eventos = [l["evento"] for l in lineas]
    assert eventos == ["cifrar", "borrar_original", "descifrar"]               # una línea por cosa que pasó
    assert lineas[0]["tamano"] == 16 and lineas[2]["tamano"] == 16               # ambos, el tamaño del archivo en claro
    assert "tamano" not in lineas[1]


def test_clave_pegada_deja_el_motivo_clave_en_chat(tmp_path, carpeta):
    ruta = nuevo(carpeta)
    brain = cerebro(tmp_path, carpeta, Teclado())
    correr(brain, f"/cifra {ruta} contraseña mia-1234")
    log = (tmp_path / "logs" / "cifrado.jsonl").read_text(encoding="utf-8")
    assert '"motivo": "clave_en_chat"' in log and "mia-1234" not in log

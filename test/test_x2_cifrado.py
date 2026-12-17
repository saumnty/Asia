"""2.x: cifrar y descifrar archivos (core/x2/cifrado.py). Carpetas temporales; Argon2 rápido salvo donde se prueba el de producción."""
import dataclasses
import struct

import pytest

from core.x2 import cifrado
from core.x2.cifrado import ErrorCifrado

CLAVE = "una clave larga"


@pytest.fixture(autouse=True)
def rapido(monkeypatch):
    monkeypatch.setattr(cifrado, "PERFIL", cifrado.RAPIDO)


def test_ida_y_vuelta_de_bytes():
    blob = cifrado.cifrar_bytes(b"hola secreto", CLAVE, "nota.txt")
    assert b"hola secreto" not in blob and blob.startswith(cifrado.MAGIC)
    assert cifrado.descifrar_bytes(blob, CLAVE) == (b"hola secreto", "nota.txt")


def test_dos_cifrados_del_mismo_texto_no_se_parecen():
    a, b = cifrado.cifrar_bytes(b"x" * 50, CLAVE, "a.txt"), cifrado.cifrar_bytes(b"x" * 50, CLAVE, "a.txt")
    assert a != b


def test_contrasena_mala_falla_con_un_solo_mensaje():
    blob = cifrado.cifrar_bytes(b"datos", CLAVE, "a.txt")

    with pytest.raises(ErrorCifrado) as error:
        cifrado.descifrar_bytes(blob, "otra clave distinta")

    assert str(error.value) == cifrado.MALA_CLAVE and "nadie puede" in str(error.value)


def test_la_misma_contrasena_con_otra_forma_unicode_abre():
    import unicodedata

    compuesta = "contraseña-ñ-é"
    blob = cifrado.cifrar_bytes(b"datos", compuesta, "a.txt")
    assert cifrado.descifrar_bytes(blob, unicodedata.normalize("NFD", compuesta))[0] == b"datos"


def test_contrasena_corta_o_vacia_no_cifra():
    for mala in ("", "corta", None, 12345678):
        with pytest.raises(ErrorCifrado):
            cifrado.cifrar_bytes(b"x", mala, "a.txt")


@pytest.mark.parametrize("posicion", [0, 8, 9, 13, 14, 15, 20, 40, 45, 50, -1, -17])
def test_cualquier_byte_alterado_falla(posicion):
    blob = bytearray(cifrado.cifrar_bytes(b"datos importantes", CLAVE, "a.txt"))
    blob[posicion] ^= 1

    with pytest.raises(ErrorCifrado):
        cifrado.descifrar_bytes(bytes(blob), CLAVE)


def test_el_nombre_original_va_autenticado():
    blob = cifrado.cifrar_bytes(b"datos", CLAVE, "factura.pdf")
    cambiado = blob.replace(b"factura.pdf", b"virus!!!.pdf")
    assert cambiado != blob

    with pytest.raises(ErrorCifrado):
        cifrado.descifrar_bytes(cambiado, CLAVE)


def test_cortado_o_ajeno_no_se_abre():
    blob = cifrado.cifrar_bytes(b"datos", CLAVE, "a.txt")

    for malo in (b"", b"hola", blob[:20], blob[:-20] if len(blob) > 80 else blob[:60]):
        with pytest.raises(ErrorCifrado):
            cifrado.descifrar_bytes(malo, CLAVE)


def test_version_desconocida():
    blob = bytearray(cifrado.cifrar_bytes(b"datos", CLAVE, "a.txt"))
    blob[8] = 9

    with pytest.raises(ErrorCifrado, match="Versión"):
        cifrado.descifrar_bytes(bytes(blob), CLAVE)


def test_produccion_rechaza_parametros_por_debajo_del_minimo(monkeypatch):
    blob = cifrado.cifrar_bytes(b"datos", CLAVE, "a.txt")           # hecho con el perfil rápido (8 KiB, 1 pasada)
    monkeypatch.setattr(cifrado, "PERFIL", cifrado.PRODUCCION)

    with pytest.raises(ErrorCifrado, match="fuera de lo que Asia acepta"):
        cifrado.descifrar_bytes(blob, CLAVE)

    flojo = dataclasses.replace(cifrado.PRODUCCION, parametros=cifrado.RAPIDO.parametros)

    with pytest.raises(ErrorCifrado, match="fuera de lo que Asia acepta"):
        cifrado.cifrar_bytes(b"x", CLAVE, "a.txt", perfil=flojo)


def test_produccion_rechaza_parametros_exagerados(monkeypatch):
    blob = bytearray(cifrado.cifrar_bytes(b"datos", CLAVE, "a.txt"))
    struct.pack_into(">I", blob, 9, 4 * 1024 * 1024 * 1024 - 1)       # 4 TiB de memoria en la cabecera

    with pytest.raises(ErrorCifrado, match="fuera de lo que Asia acepta"):
        cifrado.descifrar_bytes(bytes(blob), CLAVE)


def test_produccion_de_verdad_ida_y_vuelta(monkeypatch):
    monkeypatch.setattr(cifrado, "PERFIL", cifrado.PRODUCCION)
    blob = cifrado.cifrar_bytes(b"datos", CLAVE, "a.txt")
    cab = cifrado.leer_cabecera(blob)
    assert cab["parametros"] == cifrado.Parametros(65536, 3, 4)
    assert cifrado.descifrar_bytes(blob, CLAVE)[0] == b"datos"


def test_el_perfil_de_produccion_no_baja_de_lo_acordado():
    p, m = cifrado.PRODUCCION.parametros, cifrado.PRODUCCION.minimo
    assert (p.memoria_kib, p.pasadas, p.carriles) == (65536, 3, 4)
    assert m.memoria_kib >= 65536 and m.pasadas >= 3


@pytest.mark.parametrize("nombre", ["", "..", ".", "a:b", "con", "nul.txt", "a" * 300, "x|y.txt", "\x00\x01"])
def test_nombres_no_validos(nombre):
    with pytest.raises(ErrorCifrado):
        cifrado.nombre_seguro(nombre)


def test_el_nombre_pierde_las_carpetas():
    assert cifrado.nombre_seguro("..\\..\\Windows\\hola.txt") == "hola.txt"
    assert cifrado.nombre_seguro("a/b/c.txt") == "c.txt"


# ------------------------------------------------------------ archivos

def test_cifrar_ruta_deja_el_original_y_comprueba(tmp_path):
    original = tmp_path / "nota.txt"
    original.write_bytes(b"mi nota privada")
    hecho = cifrado.cifrar_ruta(original, CLAVE)
    assert hecho.destino == tmp_path / "nota.txt.asiacif" and original.read_bytes() == b"mi nota privada"
    assert b"privada" not in hecho.destino.read_bytes() and cifrado.es_cifrado(hecho.destino)
    assert not [p for p in tmp_path.iterdir() if p.suffix == ".tmp"]


def test_descifrar_ruta_escribe_al_lado_y_deja_el_cifrado(tmp_path):
    (tmp_path / "nota.txt").write_bytes(b"mi nota")
    cifrado.cifrar_ruta(tmp_path / "nota.txt", CLAVE)
    (tmp_path / "nota.txt").unlink()
    hecho = cifrado.descifrar_ruta(tmp_path / "nota.txt.asiacif", CLAVE)
    assert hecho.destino == tmp_path / "nota.txt" and hecho.destino.read_bytes() == b"mi nota"
    assert (tmp_path / "nota.txt.asiacif").exists()


def test_descifrar_no_pisa_lo_que_existe(tmp_path):
    (tmp_path / "nota.txt").write_bytes(b"version A")
    cifrado.cifrar_ruta(tmp_path / "nota.txt", CLAVE)
    (tmp_path / "nota.txt").write_bytes(b"version B, mas nueva")
    hecho = cifrado.descifrar_ruta(tmp_path / "nota.txt.asiacif", CLAVE)
    assert hecho.destino.name == "nota (descifrado).txt" and hecho.destino.read_bytes() == b"version A"
    assert (tmp_path / "nota.txt").read_bytes() == b"version B, mas nueva"
    segundo = cifrado.descifrar_ruta(tmp_path / "nota.txt.asiacif", CLAVE)
    assert segundo.destino.name == "nota (descifrado 2).txt"


def test_cifrar_no_pisa_un_asiacif_que_ya_existe(tmp_path):
    (tmp_path / "nota.txt").write_bytes(b"x")
    (tmp_path / "nota.txt.asiacif").write_bytes(b"otra cosa mia")

    with pytest.raises(ErrorCifrado, match="no lo piso"):
        cifrado.cifrar_ruta(tmp_path / "nota.txt", CLAVE)

    assert (tmp_path / "nota.txt.asiacif").read_bytes() == b"otra cosa mia"


def test_contrasena_mala_al_descifrar_no_escribe_nada(tmp_path):
    (tmp_path / "nota.txt").write_bytes(b"x")
    cifrado.cifrar_ruta(tmp_path / "nota.txt", CLAVE)
    (tmp_path / "nota.txt").unlink()

    with pytest.raises(ErrorCifrado):
        cifrado.descifrar_ruta(tmp_path / "nota.txt.asiacif", "no es esta clave")

    assert [p.name for p in tmp_path.iterdir()] == ["nota.txt.asiacif"]


def test_archivo_alterado_en_disco_falla_y_no_escribe(tmp_path):
    (tmp_path / "nota.txt").write_bytes(b"datos")
    hecho = cifrado.cifrar_ruta(tmp_path / "nota.txt", CLAVE)
    bruto = bytearray(hecho.destino.read_bytes())
    bruto[-3] ^= 255
    hecho.destino.write_bytes(bytes(bruto))
    (tmp_path / "nota.txt").unlink()

    with pytest.raises(ErrorCifrado):
        cifrado.descifrar_ruta(hecho.destino, CLAVE)

    assert not (tmp_path / "nota.txt").exists()


def test_carpeta_se_empaqueta_en_zip_y_vuelve(tmp_path):
    import io
    import zipfile

    carpeta = tmp_path / "docs"
    (carpeta / "sub").mkdir(parents=True)
    (carpeta / "a.txt").write_bytes(b"A")
    (carpeta / "sub" / "b.txt").write_bytes(b"B")
    hecho = cifrado.cifrar_ruta(carpeta, CLAVE)
    assert hecho.destino == tmp_path / "docs.zip.asiacif" and carpeta.is_dir()
    salida = cifrado.descifrar_ruta(hecho.destino, CLAVE)
    assert salida.destino.name == "docs.zip"

    with zipfile.ZipFile(io.BytesIO(salida.destino.read_bytes())) as z:
        assert sorted(z.namelist()) == ["a.txt", "sub/b.txt"] and z.read("sub/b.txt") == b"B"


def test_tope_de_tamano(tmp_path, monkeypatch):
    monkeypatch.setattr(cifrado, "TOPE_BYTES", 100)
    (tmp_path / "grande.bin").write_bytes(b"0" * 101)

    with pytest.raises(ErrorCifrado, match="BitLocker"):
        cifrado.cifrar_ruta(tmp_path / "grande.bin", CLAVE)

    with pytest.raises(ErrorCifrado, match="BitLocker"):
        cifrado.cifrar_bytes(b"0" * 101, CLAVE, "a.bin")

    carpeta = tmp_path / "carpeta"
    carpeta.mkdir()

    for n in range(3):
        (carpeta / f"{n}.bin").write_bytes(b"0" * 60)

    with pytest.raises(ErrorCifrado, match="BitLocker"):
        cifrado.cifrar_ruta(carpeta, CLAVE)

    assert not list(tmp_path.glob("*.asiacif"))


def test_el_tope_de_produccion_son_200_mb():
    assert cifrado.TOPE_BYTES == 200 * 1024 * 1024


def test_lo_que_no_existe(tmp_path):
    with pytest.raises(ErrorCifrado, match="No encuentro"):
        cifrado.cifrar_ruta(tmp_path / "nada.txt", CLAVE)

    with pytest.raises(ErrorCifrado):
        cifrado.descifrar_ruta(tmp_path / "nada.asiacif", CLAVE)


def test_descifrar_algo_que_no_es_de_asia(tmp_path):
    (tmp_path / "x.asiacif").write_bytes(b"no soy cifrado" * 10)

    with pytest.raises(ErrorCifrado, match="no es un archivo cifrado"):
        cifrado.descifrar_ruta(tmp_path / "x.asiacif", CLAVE)


def test_la_contrasena_no_queda_en_el_archivo_ni_en_el_nombre(tmp_path):
    (tmp_path / "n.txt").write_bytes(b"x")
    hecho = cifrado.cifrar_ruta(tmp_path / "n.txt", "SecretoDePrueba123")
    assert b"SecretoDePrueba123" not in hecho.destino.read_bytes()
    assert "SecretoDePrueba123" not in "".join(p.name for p in tmp_path.iterdir())


def test_perfil_se_puede_pasar_a_mano(tmp_path):
    otro = dataclasses.replace(cifrado.RAPIDO, parametros=cifrado.Parametros(16, 2, 1))
    blob = cifrado.cifrar_bytes(b"d", CLAVE, "a.txt", perfil=otro)
    assert cifrado.leer_cabecera(blob)["parametros"] == cifrado.Parametros(16, 2, 1)


# ------------------------------------------------------------ lo que no se cifra

@pytest.fixture
def proyecto(tmp_path):
    raiz = tmp_path / "Asia"

    for sub in ("config", "memory/backups", "memory/projects", "core", ".git", "data", "docs"):
        (raiz / sub).mkdir(parents=True)

    for f in ("config/settings.json", "config/permisos.json", "config/apps.json", "memory/memory.json", "core/x.py",
              "launcher.py", "docs/notas.txt", "data/dato.txt", ".git/HEAD", "memory/backups/m1.json",
              "memory/projects/p.json", "config/pronunciacion.json"):
        (raiz / f).write_text("x")

    return raiz


@pytest.mark.parametrize("ruta", ["config/settings.json", "config/permisos.json", "config/apps.json", "memory/memory.json",
                                  "memory", "memory/projects", "memory/projects/p.json", "core", "core/x.py", ".git", ".git/HEAD", "launcher.py",
                                  "config", "config/pronunciacion.json"])
def test_lista_no_cifrar_se_niega_con_motivo(proyecto, ruta):
    motivo = cifrado.no_cifrar(proyecto / ruta, proyecto)
    assert motivo and len(motivo) > 20


def test_lo_demas_si_se_puede_cifrar(proyecto):
    assert cifrado.no_cifrar(proyecto / "docs" / "notas.txt", proyecto) == ""
    assert cifrado.no_cifrar(proyecto / "data" / "dato.txt", proyecto) == ""
    assert cifrado.no_cifrar(proyecto / "memory" / "backups", proyecto) == ""
    assert cifrado.no_cifrar(proyecto / "memory" / "backups" / "m1.json", proyecto) == ""
    assert cifrado.no_cifrar(proyecto.parent / "fuera.txt", proyecto) == ""


def test_no_cifrar_un_asiacif_ni_con_otra_forma(proyecto):
    assert "cifrado" in cifrado.no_cifrar(proyecto / "docs" / "a.txt.ASIACIF", proyecto)


def test_no_cifrar_con_rutas_disfrazadas(proyecto):
    assert cifrado.no_cifrar(proyecto / "docs" / ".." / "config" / "settings.json", proyecto)
    assert cifrado.no_cifrar(str(proyecto / "CONFIG" / "SETTINGS.JSON"), proyecto)


def test_parametros_maximos_mas_bajos(monkeypatch):
    blob = bytearray(cifrado.cifrar_bytes(b"datos", CLAVE, "a.txt"))
    struct.pack_into(">I", blob, 9, 1024 * 1024)          # 1 GiB: ya no se acepta
    with pytest.raises(ErrorCifrado, match="fuera de lo que Asia acepta"):
        cifrado.descifrar_bytes(bytes(blob), CLAVE)


@pytest.mark.parametrize("nombre", ["CON .txt", "COM\u00b9", "LPT\u00b2.txt", "CONIN$", "CONOUT$", "nul ."])
def test_nombres_reservados_extra(nombre):
    with pytest.raises(ErrorCifrado):
        cifrado.nombre_seguro(nombre)


def test_leer_inicio_no_carga_todo(tmp_path):
    (tmp_path / "g.bin").write_bytes(b"0" * 200_000)
    assert len(cifrado.leer_inicio(tmp_path / "g.bin")) == 64 * 1024


def test_una_junction_no_mete_lo_de_otro_sitio_en_el_zip(tmp_path):
    import io, subprocess, zipfile

    fuera = tmp_path / "fuera"
    fuera.mkdir()
    (fuera / "secreto.txt").write_bytes(b"NO DEBE ENTRAR")
    carpeta = tmp_path / "datos"
    carpeta.mkdir()
    (carpeta / "a.txt").write_bytes(b"A")
    hecho = subprocess.run(["cmd", "/c", "mklink", "/J", str(carpeta / "enlace"), str(fuera)], capture_output=True)

    if hecho.returncode != 0:
        pytest.skip("no se pudo crear la junction")

    with zipfile.ZipFile(io.BytesIO(cifrado.empaquetar(carpeta))) as z:
        assert z.namelist() == ["a.txt"]

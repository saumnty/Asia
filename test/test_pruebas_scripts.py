"""scripts/pruebas/bloqueN.ps1 y docs/planes/PRUEBAS_2_1.md: ajustes temporales seguros y nada que instale, descargue o salga a la red."""
import importlib.util
import json
import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
CARPETA = RAIZ / "scripts" / "pruebas"
DOC = RAIZ / "docs" / "planes" / "PRUEBAS_2_1.md"


def _cargar_ayudante():
    spec = importlib.util.spec_from_file_location("ajustes_temporales", CARPETA / "ajustes_temporales.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _sin_comentarios(texto):
    return "\n".join(l for l in texto.splitlines() if not l.lstrip().startswith("#"))


def _leer(ruta):
    return ruta.read_text(encoding="utf-8-sig")


# ---------------------------------------------------------------- ajustes temporales (carpetas temporales)

def test_fijar_claves_con_punto_crea_anidados_y_respeta_el_resto(tmp_path):
    ayudante = _cargar_ayudante()
    ajustes = tmp_path / "settings.json"
    ajustes.write_text(json.dumps({"asia_2_x": False, "proveedores_2x": {"externos": ["claude"], "nombres": ["Ñu"]}, "k": "secreto"},
                                  ensure_ascii=False), encoding="utf-8")
    tocadas = ayudante.fijar(str(ajustes), {"asia_2_x": True, "proveedores_2x.externos": [], "dispositivos_2x.redes_casa": ["192.168.1.0/24"]})
    datos = json.loads(ajustes.read_text(encoding="utf-8"))
    assert datos["asia_2_x"] is True
    assert datos["proveedores_2x"] == {"externos": [], "nombres": ["Ñu"]}
    assert datos["dispositivos_2x"] == {"redes_casa": ["192.168.1.0/24"]}
    assert datos["k"] == "secreto"
    assert sorted(tocadas) == sorted(["asia_2_x", "proveedores_2x.externos", "dispositivos_2x.redes_casa"])
    assert not Path(str(ajustes) + ".tmp").exists()


def test_fijar_sobre_un_valor_que_no_es_diccionario_lo_reemplaza_sin_romper(tmp_path):
    ayudante = _cargar_ayudante()
    ajustes = tmp_path / "settings.json"
    ajustes.write_text(json.dumps({"servidor_2x": True}), encoding="utf-8")
    ayudante.fijar(str(ajustes), {"servidor_2x.red_local": False})
    assert json.loads(ajustes.read_text(encoding="utf-8")) == {"servidor_2x": {"red_local": False}}


def test_json_invalido_no_toca_el_archivo(tmp_path):
    ayudante = _cargar_ayudante()
    ajustes = tmp_path / "settings.json"
    ajustes.write_text("{ esto no es json", encoding="utf-8")
    with pytest.raises(ValueError):
        ayudante.fijar(str(ajustes), {"a": 1})
    assert ajustes.read_text(encoding="utf-8") == "{ esto no es json"
    ajustes.write_text("[1, 2]", encoding="utf-8")
    with pytest.raises(ValueError):
        ayudante.fijar(str(ajustes), {"a": 1})
    assert ajustes.read_text(encoding="utf-8") == "[1, 2]"


def test_la_salida_solo_nombra_claves_nunca_valores(tmp_path, capsys, monkeypatch):
    ayudante = _cargar_ayudante()
    ajustes = tmp_path / "settings.json"
    ajustes.write_text("{}", encoding="utf-8")
    monkeypatch.setattr("sys.stdin", __import__("io").StringIO(json.dumps({"gemini_api_key": "VALOR-SECRETO-123"})))
    assert ayudante.main(["x", str(ajustes), "-"]) == 0
    salida = capsys.readouterr().out
    assert "gemini_api_key" in salida
    assert "VALOR-SECRETO-123" not in salida


def test_cambios_que_no_son_un_objeto_se_rechazan(tmp_path, capsys):
    ayudante = _cargar_ayudante()
    ajustes = tmp_path / "settings.json"
    ajustes.write_text("{}", encoding="utf-8")
    assert ayudante.main(["x", str(ajustes), "[1]"]) == 2
    assert json.loads(ajustes.read_text(encoding="utf-8")) == {}


# ---------------------------------------------------------------- los scripts no instalan, no descargan, no salen solos

PROHIBIDO = re.compile(
    r"pip(3)?\s+install|npm\s+(install|i)\b|ollama\s+(pull|create|run)|Invoke-WebRequest|Invoke-RestMethod|\biwr\b|\bcurl\b|\bwget\b|"
    r"docker\s+(pull|compose|run|build)|winget|choco\s|Start-BitsTransfer|Install-Module|git\s+(push|clone)|instalar_gemini|instalar_pywebview|(?<!\w)-Si\b",
    re.IGNORECASE)


@pytest.mark.parametrize("nombre", ["_comun.ps1"] + [f"bloque{n}.ps1" for n in range(1, 6)])
def test_los_scripts_no_instalan_ni_descargan_ni_salen_a_la_red(nombre):
    codigo = _sin_comentarios(_leer(CARPETA / nombre))
    # «-Si» solo puede aparecer como texto de aviso (en cadenas), nunca como argumento de una llamada
    for numero, linea in enumerate(codigo.splitlines(), 1):
        if re.search(r"(?<!\w)-Si\b", linea) and "Write-Host" not in linea and '"' not in linea:
            pytest.fail(f"{nombre}:{numero} pasa -Si a un script")
        sin_cadenas = re.sub(r'"[^"]*"', '""', linea)
        assert not PROHIBIDO.search(sin_cadenas), f"{nombre}:{numero}: {linea.strip()}"


@pytest.mark.parametrize("n", range(1, 6))
def test_cada_bloque_usa_la_envoltura_que_restaura_settings(n):
    codigo = _leer(CARPETA / f"bloque{n}.ps1")
    assert '. "$PSScriptRoot\\_comun.ps1"' in codigo
    assert "Invoke-Bloque" in codigo
    assert "Set-Content" not in codigo and "Out-File" not in codigo      # nunca escriben settings por su cuenta
    assert "config\\settings.json" not in _sin_comentarios(codigo)


def test_la_envoltura_copia_antes_y_restaura_en_finally_y_para_ollama():
    comun = _leer(CARPETA / "_comun.ps1")
    assert "Copy-Item $script:Settings $script:Respaldo" in comun
    cuerpo = comun[comun.index("function Invoke-Bloque"):]
    assert "} finally {" in cuerpo
    final = cuerpo[cuerpo.index("} finally {"):]
    assert "Restore-Ajustes" in final and "Clear-ClavesTemporales" in final and "Stop-ModelosOllama" in final
    assert "Stop-ModelosOllama" in cuerpo[:cuerpo.index("} finally {")]                  # y entre pasos
    assert "ollama stop" in comun
    assert "Get-FileHash" in comun                                                     # comprueba la restauración


def test_los_pasos_con_red_o_gasto_piden_si_en_el_script():
    comun = _leer(CARPETA / "_comun.ps1")
    assert "$p.Cuesta -and -not (Confirm-Si" in comun
    bloque3 = _leer(CARPETA / "bloque3.ps1")
    assert bloque3.count("Cuesta =") >= 8


def test_las_claves_se_piden_sin_mostrar_y_no_se_escriben_en_ningun_sitio():
    comun = _leer(CARPETA / "_comun.ps1")
    assert "-AsSecureString" in comun
    for ruta in CARPETA.glob("*.ps1"):
        codigo = _sin_comentarios(_leer(ruta))
        assert "Write-Host $v" not in codigo and "Write-Host $env:" not in codigo


# ---------------------------------------------------------------- el documento de pruebas

def _filas_del_doc():
    filas = {}
    for linea in _leer(DOC).splitlines():
        m = re.match(r"\|\s*([LVRDC]\d{2})\s*\|", linea)
        if m:
            filas[m.group(1)] = linea
    return filas


def test_las_filas_tienen_id_unico_y_cuatro_columnas():
    vistas = []
    for linea in _leer(DOC).splitlines():
        m = re.match(r"\|\s*([LVRDC]\d{2})\s*\|", linea)
        if not m:
            continue
        vistas.append(m.group(1))
        columnas = re.split(r"(?<!\\)\|", linea.strip().strip("|"))
        assert len(columnas) == 4, linea
        assert columnas[3].strip() == "☐", linea
    assert len(vistas) == len(set(vistas))


def test_los_rangos_de_filas_que_citan_los_scripts_existen_en_el_doc():
    filas = _filas_del_doc()
    for n in range(1, 6):
        codigo = _leer(CARPETA / f"bloque{n}.ps1")
        for letra, desde, hasta in re.findall(r"\b([LVRDC])(\d{2}) a [LVRDC](\d{2})\b", codigo):
            for i in range(int(desde), int(hasta) + 1):
                assert f"{letra}{i:02d}" in filas, f"bloque{n}: falta {letra}{i:02d} en PRUEBAS_2_1.md"


def test_el_doc_cita_scripts_que_existen():
    texto = _leer(DOC)
    for nombre in set(re.findall(r"scripts\\pruebas\\(bloque\d\.ps1)", texto)):
        assert (CARPETA / nombre).exists()
    for ruta in set(re.findall(r"`PS> (scripts\\x2\\[\w\\]+\.ps1)", texto)):
        assert (RAIZ / ruta.replace("\\", "/")).exists(), ruta


def test_el_doc_viejo_esta_archivado_y_el_nuevo_existe():
    assert DOC.exists()
    assert (RAIZ / "docs" / "planes" / "archivo" / "PRUEBAS_SEMANA.md").exists()
    assert not (RAIZ / "docs" / "planes" / "PRUEBAS_SEMANA.md").exists()


def test_ninguna_llamada_nativa_usa_2_mayor_null_en_los_scripts():
    """En PowerShell 5, «exe 2>$null» con ErrorActionPreference=Stop lanza NativeCommandError y aborta el bloque."""
    for ruta in CARPETA.glob("*.ps1"):
        assert "2>$null" not in _sin_comentarios(_leer(ruta)), ruta.name
    comun = _leer(CARPETA / "_comun.ps1")
    assert 'cmd /c "$Linea 2>nul"' in comun and 'Invoke-Nativo "ollama stop $n"' in comun

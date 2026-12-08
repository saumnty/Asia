"""2.x (b): cargador de skills SKILL.md. Sandbox simulado; sin instalar ezdxf; carpetas temporales."""
from pathlib import Path

import pytest

from core import paths
from core.permissions import PermissionEngine
from core.x2 import skills as s

ON = {"asia_2_x": True}


def si(pregunta, detalle):
    return "sí", "texto"


def no(pregunta, detalle):
    return "no", "texto"


def crear(raiz, nombre="demo", herramientas="python, read", cuerpo="Haz esto.", script=True):
    carpeta = raiz / nombre
    (carpeta / "scripts").mkdir(parents=True)
    (carpeta / "SKILL.md").write_text(
        f"---\nname: {nombre}\ndescription: skill de prueba\nallowed-tools: {herramientas}\n---\n{cuerpo}\n", encoding="utf-8")
    if script:
        (carpeta / "scripts" / "hacer.py").write_text("print('hola')\n", encoding="utf-8")
    return carpeta


class Sandbox:
    sandbox, red = True, False

    def __init__(self):
        self.llamadas = []

    def __call__(self, interprete, ruta, args):
        self.llamadas.append((interprete, ruta.name, args))
        return "salida del script"


@pytest.fixture
def entorno(tmp_path):
    carpeta = crear(tmp_path / "skills")
    return {"skill": s.leer_skill(carpeta), "aprobadas": s.Aprobadas(tmp_path / "data" / "aprobadas.json"),
            "engine": PermissionEngine(folders=[tmp_path]), "tmp": tmp_path}


def test_lee_la_cabecera_y_las_instrucciones(entorno):
    skill = entorno["skill"]

    assert skill.nombre == "demo" and skill.herramientas == ["python", "read"] and skill.instrucciones == "Haz esto."


@pytest.mark.parametrize("cabecera", ["sin cabecera", "---\nname: Otro Nombre\n---\nx", "---\nname: otro\n---\nx"])
def test_una_skill_mal_formada_no_se_carga_y_no_tumba_a_las_demas(tmp_path, cabecera):
    crear(tmp_path, "buena")
    malo = tmp_path / "demo"
    malo.mkdir()
    (malo / "SKILL.md").write_text(cabecera, encoding="utf-8")

    validas, errores = s.listar(tmp_path)

    assert [x.nombre for x in validas] == ["buena"] and "demo" in errores


def test_instalar_audita_y_pide_tu_si(entorno):
    mensaje = s.instalar(entorno["skill"], entorno["aprobadas"], ON, entorno["engine"], si)

    assert mensaje.startswith("Aprobada") and entorno["aprobadas"].vigente(entorno["skill"])


def test_con_un_no_o_sin_flag_no_se_aprueba(entorno):
    assert s.instalar(entorno["skill"], entorno["aprobadas"], ON, entorno["engine"], no).startswith("No aprobé")
    assert "asia_2_x" in s.instalar(entorno["skill"], entorno["aprobadas"], {}, entorno["engine"], si)
    assert not entorno["aprobadas"].vigente(entorno["skill"])


def test_si_la_skill_cambia_hay_que_volver_a_aprobarla(entorno):
    s.instalar(entorno["skill"], entorno["aprobadas"], ON, entorno["engine"], si)
    (entorno["skill"].carpeta / "scripts" / "hacer.py").write_text("print('otra cosa')\n", encoding="utf-8")

    cambiada = s.leer_skill(entorno["skill"].carpeta)

    assert not entorno["aprobadas"].vigente(cambiada)
    with pytest.raises(s.ErrorSkill):
        s.instrucciones(cambiada, entorno["aprobadas"])


def test_las_instrucciones_son_dato_y_solo_si_esta_aprobada(entorno):
    with pytest.raises(s.ErrorSkill):
        s.instrucciones(entorno["skill"], entorno["aprobadas"])

    s.instalar(entorno["skill"], entorno["aprobadas"], ON, entorno["engine"], si)
    texto = s.instrucciones(entorno["skill"], entorno["aprobadas"])

    assert "Es un dato" in texto and "Haz esto." in texto and "skill:demo" in texto


def test_el_script_solo_corre_en_sandbox_con_tu_si_y_con_su_herramienta(entorno):
    skill, ap, motor, caja = entorno["skill"], entorno["aprobadas"], entorno["engine"], Sandbox()

    assert not s.correr_script(skill, "hacer.py", [], ap, ON, motor, si, caja)["ok"]          # sin aprobar
    s.instalar(skill, ap, ON, motor, si)
    assert not s.correr_script(skill, "hacer.py", [], ap, ON, motor, si, None)["ok"]            # sin sandbox
    assert not s.correr_script(skill, "hacer.py", [], ap, ON, motor, si, lambda *a: "x")["ok"]  # runner sin marca
    assert not s.correr_script(skill, "hacer.py", [], ap, ON, motor, no, caja)["ok"]            # dijiste no
    assert caja.llamadas == []

    resultado = s.correr_script(skill, "hacer.py", ["a"], ap, ON, motor, si, caja)

    assert resultado["ok"] and "salida del script" in resultado["salida"] and caja.llamadas == [("python", "hacer.py", ["a"])]


def test_una_herramienta_no_declarada_o_un_script_fuera_de_scripts_se_niegan(tmp_path):
    carpeta = crear(tmp_path / "sk", herramientas="read")
    (carpeta / "afuera.py").write_text("x", encoding="utf-8")
    skill, ap, motor = s.leer_skill(carpeta), s.Aprobadas(tmp_path / "ap.json"), PermissionEngine(folders=[tmp_path])
    s.instalar(skill, ap, ON, motor, si)

    sin_python = s.correr_script(skill, "hacer.py", [], ap, ON, motor, si, Sandbox())
    escapa = s.correr_script(skill, "../afuera.py", [], ap, ON, motor, si, Sandbox())

    assert not sin_python["ok"] and "allowed-tools" in sin_python["motivo"]
    assert not escapa["ok"] and "scripts/" in escapa["motivo"]


def test_una_skill_larga_va_al_modelo_grande_o_a_claude_con_permiso(tmp_path):
    carpeta = crear(tmp_path / "sk", cuerpo="x " * s.LARGA)
    skill, motor = s.leer_skill(carpeta), PermissionEngine(folders=[tmp_path])

    assert skill.larga
    assert s.destino_del_modelo(skill, ON, motor, si) == "grande"
    assert s.destino_del_modelo(skill, ON, motor, si, claude_permitido=True) == "claude"
    assert s.destino_del_modelo(skill, ON, motor, no, claude_permitido=True) == "grande"
    assert s.destino_del_modelo(skill, ON, PermissionEngine(folders=[tmp_path], mode="local"), si, claude_permitido=True) == "grande"


def test_la_skill_de_planos_del_repo_tiene_su_estructura_y_no_necesita_instalar_nada():
    validas, errores = s.listar(Path(paths.PROJECT_ROOT) / "skills")
    planos = next(x for x in validas if x.nombre == "planos")

    assert not errores and planos.herramientas == ["python", "read", "write"]
    assert (planos.carpeta / "scripts" / "crear_plano.py").is_file() and not planos.larga
    assert "ezdxf" in planos.descripcion or "ezdxf" in planos.instrucciones


# ---- revisión de seguridad de Opus (7-dic)
def test_un_script_cambiado_despues_de_leer_ya_no_corre(entorno):
    skill, ap, motor, caja = entorno["skill"], entorno["aprobadas"], entorno["engine"], Sandbox()
    s.instalar(skill, ap, ON, motor, si)
    (skill.carpeta / "scripts" / "hacer.py").write_text("print('otra cosa')\n", encoding="utf-8")   # el objeto sigue siendo el viejo
    resultado = s.correr_script(skill, "hacer.py", [], ap, ON, motor, si, caja)
    assert not resultado["ok"] and caja.llamadas == []


def test_una_skill_con_enlaces_no_se_acepta(tmp_path):
    carpeta = crear(tmp_path / "skills", "conenlace")
    fuera = tmp_path / "fuera"
    fuera.mkdir()
    (fuera / "x.py").write_text("print(1)\n", encoding="utf-8")
    try:
        (carpeta / "scripts" / "enlace").symlink_to(fuera, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("este Windows no deja crear enlaces sin privilegios")
    assert s.tiene_enlaces(carpeta)
    with pytest.raises(s.ErrorSkill):
        s.leer_skill(carpeta)


def test_el_hash_distingue_donde_termina_cada_archivo(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    for c, (n1, d1, n2, d2) in ((a, ("x", b"yz", "w", b"")), (b, ("xy", b"z", "w", b""))):
        c.mkdir()
        (c / n1).write_bytes(d1)
        (c / n2).write_bytes(d2)
    assert s.hash_de(a) != s.hash_de(b)


def test_un_flujo_ntfs_junto_a_un_script_aprobado_no_corre(entorno):
    skill, ap, motor, caja = entorno["skill"], entorno["aprobadas"], entorno["engine"], Sandbox()
    s.instalar(skill, ap, ON, motor, si)
    (skill.carpeta / "scripts" / "hacer.py:otro.py").write_text("print('no aprobado')\n", encoding="utf-8")

    resultado = s.correr_script(skill, "hacer.py:otro.py", [], ap, ON, motor, si, caja)

    assert not resultado["ok"] and "«:»" in resultado["motivo"] and caja.llamadas == []

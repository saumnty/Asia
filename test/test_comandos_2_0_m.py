"""B3: /m plan|hacer|retomar|estado desde Brain, con un modelo falso. Todo en tmp_path; las pruebas del
sandbox corren con la guardia real. Cada pytest de M se pregunta y se contesta en el mensaje siguiente."""
import json
import subprocess

import pytest

from core import paths
from core.commands import COMMANDS_2_0, name_2_0, resolve
from core.maraton import comandos, trabajo
from core.permissions import PermissionEngine, puente
from core.session import Session
from memory.memory_manager import MemoryManager
from test_confidencial import make_brain
from test_sesion_permisos import encender

CALC = "def suma(a, b):\n    return a + b\n"
PRUEBA = "from calc import suma\n\n\ndef test_suma():\n    assert suma(2, 3) == 5\n"
ENV = "CLAVE_FALSA=no-debe-salir-nunca\n"


def bloque(ruta, contenido):
    return f"=== ARCHIVO: {ruta} ===\n{contenido}=== FIN ===\n"


class ModeloFalso:
    """Plan grabado y las respuestas de cada intento de paso; anota cada prompt."""

    def __init__(self, plan="1. Crear suma con su prueba", pasos=None):
        self.plan = plan
        self.pasos = list(pasos if pasos is not None else [bloque("calc.py", CALC) + bloque("test_calc.py", PRUEBA)])
        self.prompts, self.creados = [], 0

    def fabrica(self):
        self.creados += 1
        return self

    def __call__(self, prompt):
        self.prompts.append(prompt)
        if prompt.startswith("Divide esta tarea"):
            return self.plan
        if prompt.startswith("Este paso"):
            return ""
        return self.pasos.pop(0) if self.pasos else ""


@pytest.fixture
def work(tmp_path, monkeypatch):
    folder = tmp_path / "proyecto"
    folder.mkdir()
    (folder / "LEEME.md").write_text("Proyecto de prueba.\n", encoding="utf-8")
    monkeypatch.setattr(Session, "user_cwd", folder)
    monkeypatch.setattr(paths, "MEMORY_FILE", tmp_path / "memory" / "memory.json")
    return folder


@pytest.fixture
def modelo():
    return ModeloFalso()


@pytest.fixture
def brain(work, modelo):
    encender()
    brain = make_brain()
    brain.permisos_interactivos = True
    brain.memory = MemoryManager(paths.MEMORY_FILE)
    brain.m_chat_factory = modelo.fabrica
    yield brain
    brain.olvidar_permiso()
    brain.close_comandos2()


def foto(carpeta):
    return {p.relative_to(carpeta).as_posix(): p.read_bytes() for p in carpeta.rglob("*") if p.is_file()}


def id_de(texto):
    return comandos.ID.search(texto)[0]


def corridas():
    return [p for p in paths.M_DIR.iterdir() if (p / comandos.META).is_file()]


def meta():
    return json.loads((corridas()[0] / comandos.META).read_text(encoding="utf-8"))


def test_m_es_un_comando_de_2_0_y_no_choca_con_modo_ni_mcp():
    assert "/m" in COMMANDS_2_0
    assert name_2_0("/m estado") == "/m" and name_2_0("/mcp") == "/mcp" and name_2_0("/modo local") is None
    assert resolve("/modo local").command is not None


@pytest.mark.usefixtures("flag_apagado")
def test_sin_el_flag_no_existe_ni_crea_el_modelo(work, modelo):
    brain = make_brain()
    brain.m_chat_factory = modelo.fabrica

    assert "No conozco el comando /m" in brain.process("/m plan haz algo")
    assert modelo.creados == 0 and not paths.M_DIR.exists()


def test_uso_y_estado_vacio_sin_crear_el_modelo(brain, modelo):
    assert brain.process("/m").startswith("Uso: /m plan")
    assert brain.process("/m hacer").startswith("Uso: /m plan")
    assert brain.process("/m estado") == "M no tiene planes ni corridas todavía."
    assert modelo.creados == 0


def test_plan_propone_pasos_sin_escribir_en_la_carpeta_ni_preguntar(brain, work, modelo):
    antes = foto(work)

    respuesta = brain.process("/m plan crea una suma")

    assert "1. Crear suma con su prueba" in respuesta and "/m hacer " in respuesta
    assert foto(work) == antes and brain.pending_permiso is None
    assert len(modelo.prompts) == 1 and brain.provider_router.history == []
    assert "plan · 1 pasos" in brain.process("/m estado")
    assert "Crear suma" in brain.process(f"/m estado {id_de(respuesta)}")


@pytest.mark.capa_windows      # corre las pruebas aisladas de M
def test_hacer_pregunta_pytest_y_con_el_si_propone_el_diff_sin_tocar_la_carpeta(brain, work, modelo):
    antes = foto(work)

    pregunta = brain.process("/m hacer crea una suma")

    assert "Pregunto cada vez." in pregunta and "s/N" in pregunta
    assert "Cambios sin probar: calc.py, test_calc.py" in pregunta and "/m retomar " in pregunta

    respuesta = brain.process("sí")

    assert "1 de 1 pasos" in respuesta and "+++ b/calc.py" in respuesta and "no he tocado tu carpeta" in respuesta
    assert foto(work) == antes
    parche = corridas()[0] / comandos.PARCHE
    assert "+def suma(a, b):" in parche.read_text(encoding="utf-8")
    assert meta()["estado"] == "exito" and brain.provider_router.history == []
    sandbox = comandos.sandbox_de(meta()["id"])
    assert sandbox.is_relative_to(paths.M_WORK_DIR) and not sandbox.is_relative_to(paths.DATA_DIR)


@pytest.mark.capa_windows      # corre las pruebas aisladas de M
def test_el_parche_se_aplica_en_la_carpeta(brain, work):
    brain.process("/m hacer crea una suma")
    brain.process("sí")
    subprocess.run(["git", "init", "-q"], cwd=work, check=True)

    subprocess.run(["git", "apply", "--ignore-whitespace", str(corridas()[0] / comandos.PARCHE)], cwd=work, check=True)

    assert (work / "calc.py").read_text(encoding="utf-8") == CALC


@pytest.mark.capa_windows      # corre las pruebas aisladas de M
def test_por_voz_tambien_vale_el_si(brain):
    brain.process("/m hacer crea una suma")
    puente.entrada("voz")

    assert "1 de 1 pasos" in brain.process("sí")


@pytest.mark.capa_windows      # corre las pruebas aisladas de M
def test_un_no_para_a_m_sin_llamar_otra_vez_al_modelo_y_se_puede_retomar(brain, work, modelo):
    brain.process("/m hacer crea una suma")
    llamadas = len(modelo.prompts)

    respuesta = brain.process("no")

    assert len(modelo.prompts) == llamadas and brain.pending_permiso is None
    assert "/m retomar " in respuesta and "No hay cambios que proponer" in respuesta
    assert meta()["estado"] == "permiso_negado"

    modelo.pasos = [bloque("calc.py", CALC) + bloque("test_calc.py", PRUEBA)]
    assert "s/N" in brain.process(f"/m retomar {meta()['id']}")
    assert "+++ b/calc.py" in brain.process("sí")
    assert "ya terminó" in brain.process(f"/m retomar {meta()['id']}")


@pytest.mark.capa_windows      # corre las pruebas aisladas de M
def test_otro_mensaje_cancela_la_corrida_sin_probar_nada_y_se_retoma(brain, modelo):
    modelo.pasos = [bloque("colado.py", "X = 1\n") + bloque("calc.py", CALC) + bloque("test_calc.py", PRUEBA),
                    bloque("calc.py", CALC) + bloque("test_calc.py", PRUEBA)]
    brain.process("/m hacer crea una suma")
    run_id = meta()["id"]

    brain.process("/m estado")

    assert brain.pending_permiso is None and meta()["estado"] == "en curso"
    brain.process(f"/m retomar {run_id}")
    final = brain.process("sí")
    assert "+++ b/calc.py" in final and "colado.py" not in final
    assert not (comandos.sandbox_de(run_id) / "colado.py").exists()


def test_plan_hacer_y_retomar_avisan_que_es_experimental(brain, modelo):
    plan = brain.process("/m plan crea una suma")
    brain.process(f"/m hacer {id_de(plan)}")
    parado = brain.process("no")
    modelo.pasos = [bloque("calc.py", CALC) + bloque("test_calc.py", PRUEBA)]
    brain.process(f"/m retomar {meta()['id']}")
    retomado = brain.process("no")

    for respuesta in (plan, parado, retomado, brain.process("/m retomar 0123456789ab")):
        assert respuesta.endswith(comandos.AVISO)
    assert "revisa el diff antes de aplicar" in comandos.AVISO
    assert comandos.AVISO not in brain.process("/m estado") + brain.process("/m")


def test_hacer_usa_los_pasos_de_un_plan_guardado_sin_volver_a_planear(brain, modelo):
    plan = id_de(brain.process("/m plan crea una suma"))
    brain.process(f"/m hacer {plan}")

    assert sum(p.startswith("Divide esta tarea") for p in modelo.prompts) == 1
    assert meta()["pasos"] == ["Crear suma con su prueba"]


def test_un_plan_de_otra_carpeta_o_un_id_que_no_existe_no_corre(brain, work, tmp_path, monkeypatch):
    plan = id_de(brain.process("/m plan crea una suma"))
    otra = tmp_path / "otra"
    otra.mkdir()
    monkeypatch.setattr(Session, "user_cwd", otra)

    assert "es de otra carpeta" in brain.process(f"/m hacer {plan}")
    assert "No tengo un plan" in brain.process("/m hacer 0123456789ab")
    assert "No tengo una corrida" in brain.process("/m retomar ../../x")
    assert "No tengo nada" in brain.process("/m estado ../../x")
    assert not any(corridas())


def test_sin_nadie_presente_no_corre_pytest(work, modelo):
    encender()
    brain = make_brain()
    brain.memory = MemoryManager(paths.MEMORY_FILE)
    brain.m_chat_factory = modelo.fabrica

    respuesta = brain.process("/m hacer crea una suma")

    assert "permiso negado para las pruebas" in respuesta and meta()["estado"] == "permiso_negado"
    brain.close_comandos2()


def test_ni_secretos_ni_ignorados_llegan_al_modelo_ni_al_sandbox(brain, work, modelo):
    (work / ".env").write_text(ENV, encoding="utf-8")
    (work / "clave.pem").write_text(ENV, encoding="utf-8")
    (work / ".gitignore").write_text("privado.txt\n", encoding="utf-8")
    (work / "privado.txt").write_text(ENV, encoding="utf-8")
    for carpeta in ("node_modules", ".oculta"):
        (work / carpeta).mkdir()
        (work / carpeta / "x.py").write_text("# " + ENV, encoding="utf-8")

    brain.process("/m plan crea una suma")
    brain.process("/m hacer crea una suma")
    sandbox = comandos.sandbox_de(meta()["id"])

    assert "no-debe-salir-nunca" not in "".join(modelo.prompts)
    copiados = {p.relative_to(sandbox).as_posix() for p in sandbox.rglob("*")
                if p.is_file() and ".git" not in p.relative_to(sandbox).parts}
    assert "LEEME.md" in copiados and not copiados & {".env", "clave.pem", "privado.txt", "node_modules/x.py"}


def test_los_datos_de_asia_no_se_copian(tmp_path, monkeypatch):
    carpeta = tmp_path / "instalacion"
    for nombre, destino in (("memory", "MEMORY_DIR"), ("data", "DATA_DIR"), ("logs", "LOGS_DIR"),
                            ("config", "CONFIG_DIR")):
        (carpeta / nombre).mkdir(parents=True)
        (carpeta / nombre / "privado.md").write_text("secreto", encoding="utf-8")
        monkeypatch.setattr(paths, destino, carpeta / nombre)
    (carpeta / "a.py").write_text("A = 1\n", encoding="utf-8")
    engine = PermissionEngine(folders=[carpeta])

    archivos, _ = trabajo.copiar(engine, carpeta)

    assert list(archivos) == ["a.py"]


def test_una_regla_prohibido_leer_vale_para_la_copia(tmp_path):
    carpeta = tmp_path / "proyecto"
    carpeta.mkdir()
    (carpeta / "a.py").write_text("A = 1\n", encoding="utf-8")
    (carpeta / "diario.md").write_text("privado", encoding="utf-8")
    reglas = tmp_path / "permisos.json"
    reglas.write_text(json.dumps({"reglas": [{"id": "no-diario", "efecto": "prohibido", "herramienta": "archivo",
                                              "accion": "leer", "objetivo": "diario.md"}]}), encoding="utf-8")
    engine = PermissionEngine(folders=[carpeta], config_path=reglas)

    archivos, fuera = trabajo.copiar(engine, carpeta)

    assert list(archivos) == ["a.py"] and fuera == 1


@pytest.mark.parametrize("topes", [{"max_archivos": 2}, {"max_bytes": 10}])
def test_una_carpeta_demasiado_grande_se_rechaza_entera(tmp_path, topes):
    for n in range(3):
        (tmp_path / f"{n}.py").write_text("x = 'abcdefgh'\n", encoding="utf-8")

    with pytest.raises(trabajo.CarpetaNoValida):
        trabajo.copiar(PermissionEngine(folders=[tmp_path]), tmp_path, **topes)


def test_ni_la_carpeta_personal_ni_la_raiz_del_disco(tmp_path, monkeypatch):
    from pathlib import Path

    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))

    for carpeta in (tmp_path, Path(tmp_path.anchor)):
        with pytest.raises(trabajo.CarpetaNoValida):
            trabajo.comprobar_carpeta(carpeta)


def test_opciones_lista_m_solo_con_el_flag(brain):
    assert "/m plan|hacer|retomar|estado" in brain.process("/opciones")


def test_hacer_dice_el_id_de_la_corrida_y_que_el_del_plan_no_sirve_para_retomar(brain, modelo):
    plan = brain.process("/m plan crea una suma")
    plan_id = id_de(plan)
    assert "id del plan" in plan and "/m retomar" in plan

    brain.process(f"/m hacer {plan_id}")
    respuesta = brain.process("no")
    corrida = meta()["id"]

    assert corrida != plan_id
    assert f"Corrida {corrida}" in respuesta and "el id del plan no sirve para retomar" in respuesta
    assert f"/m retomar {corrida}" in respuesta and meta()["plan"] == plan_id


def test_retomar_con_el_id_del_plan_da_un_mensaje_claro_y_no_corre_nada(brain, modelo):
    plan_id = id_de(brain.process("/m plan crea una suma"))
    llamadas = len(modelo.prompts)

    respuesta = brain.process(f"/m retomar {plan_id}")

    assert "es el id de un plan, no de una corrida" in respuesta and f"/m hacer {plan_id}" in respuesta
    assert len(modelo.prompts) == llamadas and brain.pending_permiso is None
    assert "No tengo una corrida" not in respuesta

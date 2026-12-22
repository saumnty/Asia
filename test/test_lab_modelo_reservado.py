"""S+ · el modelo sin censura es SOLO del Laboratorio: cualquier otra ruta que intente cargarlo se niega, sin llamar a Ollama real."""
import re
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from providers import reservados
from providers.ollama_models import unload_others
from providers.ollama_provider import OllamaProvider

RAIZ = Path(__file__).resolve().parent.parent
MODELO = "huihui_ai/qwen2.5-coder-abliterate:7b"


class Cliente:
    def __init__(self):
        self.llamadas = []

    def ps(self):
        return SimpleNamespace(models=[])

    def generate(self, **k):
        self.llamadas.append(("generate", k))

    def chat(self, **k):
        self.llamadas.append(("chat", k))
        return {"message": {"content": "hola"}}


@pytest.mark.parametrize("nombre", [MODELO, "Josiefied-Qwen2.5-7B-Instruct-abliterated-v2", "foo/uncensored:7b", "HUIHUI_AI/x:latest"])
def test_los_reservados_se_reconocen(nombre):
    assert reservados.es_reservado(nombre)


@pytest.mark.parametrize("nombre", ["qwen2.5-coder:7b", "qwen3:4b", "nomic-embed-text", "", None])
def test_los_normales_no(nombre):
    assert not reservados.es_reservado(nombre)


def test_el_modelo_elegido_en_la_config_tambien_queda_reservado():
    ajustes = {"laboratorio_estatico": {"modelo": "otro/modelo:3b"}}
    assert reservados.es_reservado("otro/modelo:3b", ajustes) and not reservados.es_reservado("otro/modelo:3b", {})


def test_unload_others_se_niega_fuera_del_laboratorio_y_no_toca_ollama():
    c = Cliente()
    with pytest.raises(reservados.ModeloReservado):
        unload_others(c, MODELO, {})
    assert c.llamadas == []
    with reservados.para_laboratorio():
        assert unload_others(c, MODELO, {}) == []
    with pytest.raises(reservados.ModeloReservado):           # el permiso se cierra al salir
        unload_others(c, MODELO, {})


def test_el_permiso_no_pasa_a_otro_hilo():
    resultado = []

    def otro():
        try:
            reservados.comprobar(MODELO)
            resultado.append("pasó")
        except reservados.ModeloReservado:
            resultado.append("negado")

    with reservados.para_laboratorio():
        h = threading.Thread(target=otro)
        h.start()
        h.join()
    assert resultado == ["negado"]


def test_la_charla_no_lo_carga_aunque_sea_ollama_model():
    p = OllamaProvider()
    p.settings = {"ollama_model": MODELO}
    p.client = Cliente()
    with pytest.raises(reservados.ModeloReservado):
        p.complete([{"role": "user", "content": "hola"}])
    assert p.client.llamadas == []


def test_chatlocal_de_m_y_del_delegado_tampoco():
    from core.maraton.modelo import ChatLocal

    p = OllamaProvider()
    p.client = Cliente()
    chat = ChatLocal({"ollama_model": "qwen2.5-coder:7b"}, modelo=MODELO, proveedor=p)
    with pytest.raises(reservados.ModeloReservado):
        chat("hola")
    assert p.client.llamadas == []


def test_el_modelo_por_dominio_apuntando_al_reservado_se_niega():
    from core.maraton.modelo import ChatLocal

    p = OllamaProvider()
    p.client = Cliente()
    chat = ChatLocal({"ollama_model": "x", "models_by_domain": {"code": MODELO}}, proveedor=p)
    with pytest.raises(reservados.ModeloReservado):
        chat("hola")


def test_el_nombre_del_modelo_solo_aparece_en_el_laboratorio_y_el_guardia():
    """Ningún otro módulo de Asia nombra el modelo sin censura: ni el chat, ni M, ni el delegado, ni los proveedores por niveles."""
    permitidos = {Path("core/x2/lab/redactor.py"), Path("providers/reservados.py")}
    for carpeta in ("core", "providers", "launcher.py", "main.py"):
        base = RAIZ / carpeta
        for archivo in ([base] if base.is_file() else base.rglob("*.py")):
            rel = archivo.relative_to(RAIZ)
            if rel in permitidos or "__pycache__" in rel.parts:
                continue
            assert not re.search(r"abliterat|huihui", archivo.read_text(encoding="utf-8", errors="ignore"), re.I), rel


def test_el_redactor_abre_el_contexto_solo_al_explicar(tmp_path):
    from core.permissions import PermissionEngine
    from core.x2.lab import redactor
    from test_lab_adaptadores import si

    inf = tmp_path / "inf"
    inf.mkdir()
    (inf / "estatico-pe-x.md").write_text("# Informe", encoding="utf-8")
    vistos = []

    def chat(prompt):
        reservados.comprobar(MODELO)                 # dentro del Laboratorio pasa
        vistos.append(1)
        return "ok"

    brain = SimpleNamespace(settings={"asia_2_x": True}, carpeta_laboratorio=inf, chat_laboratorio=chat)
    redactor.explicar(brain, "estatico-pe-x.md", PermissionEngine(folders=[tmp_path], mode="normal", attended=True), si)
    assert vistos == [1]
    with pytest.raises(reservados.ModeloReservado):  # y al salir se cierra
        reservados.comprobar(MODELO)


def test_el_nombre_elegido_se_compara_sin_registro_ni_etiqueta():
    ajustes = {"laboratorio_estatico": {"modelo": "dolphin3"}}
    for nombre in ("dolphin3:8b", "registry.ollama.ai/library/dolphin3:8b", "DOLPHIN3:latest"):
        assert reservados.es_reservado(nombre, ajustes), nombre
    assert not reservados.es_reservado("dolphin4:8b", ajustes)


def test_calentar_la_intencion_con_un_modelo_reservado_se_niega_antes_de_llamar():
    from core.intent_engine import IntentEngine

    motor = IntentEngine.__new__(IntentEngine)
    motor.settings = {"intent_model": MODELO}
    motor.client = Cliente()
    motor.preload = lambda *a, **k: None
    with pytest.raises(reservados.ModeloReservado):
        motor.warm()
    assert motor.client.llamadas == []


def test_el_embedder_con_un_modelo_reservado_se_niega():
    from core.rag.embedder import OllamaEmbedder

    e = OllamaEmbedder(model=MODELO, host="http://127.0.0.1:11434", timeout=1)
    with pytest.raises(reservados.ModeloReservado):
        e.embed_many(["hola"])

"""core/actions/review.py: «revisa el proyecto» y «código muerto» con herramientas y modelo falsos."""
from core.actions.review import ReviewActions


class Registro:
    def __init__(self, archivos):
        self.archivos, self.llamadas = archivos, []

    def execute(self, nombre, **argumentos):
        self.llamadas.append((nombre, argumentos))
        return {"select_project_files": self.archivos, "review_project_files": "REPORTE",
                "detect_dead_code": "MUERTO"}[nombre]


class Modelo:
    def __init__(self):
        self.pedidos = []

    def ask(self, prompt, **opciones):
        self.pedidos.append((prompt, opciones))
        return "RESPUESTA"


def acciones(archivos=("a.py", "b.py"), sintesis=True):
    quien = ReviewActions()
    quien.tool_registry, quien.provider_router = Registro(list(archivos)), Modelo()
    quien.settings = {"review_project_synthesis": sintesis}
    quien.limit = lambda nombre: 7
    return quien


def test_sin_sintesis_devuelve_los_reportes_y_no_llama_al_modelo():
    quien = acciones(sintesis=False)

    respuesta = quien.handle_review_project("revisa el proyecto", {"folder_path": "mi_repo"})

    assert "- a.py\n- b.py" in respuesta and "REPORTE" in respuesta and "mi_repo" in respuesta
    assert quien.provider_router.pedidos == []
    assert quien.tool_registry.llamadas[1][1] == {"file_paths": ["a.py", "b.py"], "max_chars": 7,
                                                  "show_unverified": False}


def test_sin_archivos_lo_dice():
    assert "- ninguno" in acciones(archivos=(), sintesis=False).handle_review_project("revisa el proyecto", {})


def test_con_sintesis_pide_el_resumen_como_revision():
    quien = acciones()

    assert quien.handle_review_project("revisa el proyecto, muestra todo", {}) == "RESPUESTA"
    prompt, opciones = quien.provider_router.pedidos[0]
    assert "REPORTE" in prompt and opciones == {"review": True}
    assert quien.tool_registry.llamadas[1][1]["show_unverified"] is True


def test_codigo_muerto_pasa_el_informe_al_modelo():
    quien = acciones()

    assert quien.handle_detect_dead_code("busca código muerto", {"folder_path": "x"}) == "RESPUESTA"
    assert quien.tool_registry.llamadas == [("detect_dead_code", {"folder_path": "x"})]
    assert "MUERTO" in quien.provider_router.pedidos[0][0]

"""Con asia_2_x, /buscar por texto carga el modelo de las citas mientras busca; sin el flag, como antes."""
import pytest

from core.actions.explore import ExploreActions


class Motor:
    def __init__(self):
        self.cargas = []

    def preload(self, model=None, keep=()):
        self.cargas.append((model, keep))


def cerebro(**ajustes):
    brain = ExploreActions.__new__(ExploreActions)
    brain.intent_engine, brain.action_notice = Motor(), None
    brain.settings = {"embedding_model": "nomic-embed-text", **ajustes}
    return brain


@pytest.mark.parametrize("ajustes", [{}, {"asia_2_x": False}, {"asia_2_x": "true"}])
def test_sin_el_flag_por_texto_no_se_precarga(ajustes):
    brain = cerebro(**ajustes)

    assert brain.preload_answer_model() is None and brain.intent_engine.cargas == []


def test_con_el_flag_por_texto_se_precarga_sin_descargar_nomic():
    brain = cerebro(asia_2_x=True)

    brain.preload_answer_model().join(5)

    (_, keep), = brain.intent_engine.cargas
    assert keep == ["nomic-embed-text"]

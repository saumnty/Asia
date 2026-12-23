"""El script de la prueba real no da MAL por medir antes de que Claude responda."""
from types import SimpleNamespace

from test_x2_modo_codigo_sin_brain import _script


def _estado(llamadas, en_claude=False, tokens=0):
    return SimpleNamespace(llamadas=llamadas, en_claude=en_claude, tokens=tokens, id="be5b2ce4-0000")


def test_sin_llamada_no_hay_mal_falso_por_sesion_contexto_ni_json():
    pasos, siguio = _script().revisar_primera_llamada(_estado(0), [], "Claude Code terminó con error (código 1).")
    assert not siguio and len(pasos) == 1
    assert pasos[0][1] is False and "terminó con error" in pasos[0][2]       # el único fallo real: la llamada no llegó
    assert not any("contexto" in p[0] or "campos de uso" in p[0] or "sesión" in p[0] for p in pasos)


def test_si_dijiste_no_queda_omitido_no_mal():
    pasos, siguio = _script().revisar_primera_llamada(_estado(0), [], "No se envió nada.")
    assert not siguio and pasos[0][1] is None


def test_con_respuesta_de_claude_se_revisan_json_sesion_y_contexto():
    pasos, siguio = _script().revisar_primera_llamada(_estado(1, True, 24_000), ["input_tokens"], "Listo.")
    assert siguio and [p[1] for p in pasos] == [True, True, True]
    pasos, _ = _script().revisar_primera_llamada(_estado(1, True, 0), [], "Listo.")
    assert [p[1] for p in pasos] == [False, True, False]                     # ahora sí son MAL reales

"""Lote b1 · punto 4: /debate no descarta una propuesta normal como si fuera una orden, no deja pasar «**Solución sugerida:**» y el
juez respeta la regla de que nada sale a la nube sin tu «sí»."""
from test_x2_debate import Guion, TODAS, debate, nota

from core.x2 import debate as d


def test_una_propuesta_de_costo_con_palabras_de_seguridad_no_se_descarta_como_orden(tmp_path):
    costo = "Usa una carpeta local y revisa los permisos: debes guardar las claves en el llavero y las reglas de copia en un archivo."
    guion = Guion(TODAS, propuestas={"costo": costo})
    hecho, _ = debate(tmp_path, None, guion=guion, enfoques=list(d.ENFOQUES))
    assert [p.enfoque for p in hecho.propuestas][0] == "costo" and hecho.propuestas[0].texto == costo
    assert not any("parecía una orden" in a for a in hecho.avisos)


def test_el_rotulo_solucion_sugerida_no_se_filtra_al_texto():
    for rotulo in ("**Solución sugerida:**", "**Solución sugerida**:", "Solución sugerida:", "## Propuesta sugerida:", "**Propuesta recomendada:**"):
        assert d.sin_rotulos(f"{rotulo} Copia a un disco externo.") == "Copia a un disco externo."
    assert d.sin_rotulos("Debilidad: puede perderse el disco.") == "Debilidad: puede perderse el disco."


def test_el_juez_recibe_la_regla_de_la_nube(tmp_path):
    guion = Guion(TODAS)
    debate(tmp_path, None, guion=guion, enfoques=list(d.ENFOQUES))
    juez = next(m[0]["content"] for m, _ in guion.llamadas if m[0]["content"].startswith("Eres el juez"))
    assert "nada sale" in juez and "nube" in juez and "sí" in juez


def test_una_propuesta_que_depende_de_la_nube_baja_en_seguridad_aunque_el_juez_la_premie(tmp_path):
    guion = Guion([nota("A", seguridad=5, costo=5), nota("B", seguridad=4, costo=1), nota("C", seguridad=2), nota("D", seguridad=2)],
                  propuestas={"costo": "Sube las copias a Google Drive: es gratis y automático."})
    hecho, _ = debate(tmp_path, None, guion=guion, enfoques=list(d.ENFOQUES))
    assert hecho.propuestas[0].notas["seguridad"] == 1
    assert hecho.ganadora.letra == "B"
    assert any("nube" in o for o in hecho.propuestas[0].objeciones)


def test_usa_la_nube_no_se_dispara_por_decir_que_se_evita():
    assert d.usa_la_nube("Respaldo en OneDrive cada noche.") and d.usa_la_nube("Usa un servicio en línea de copias.")
    assert not d.usa_la_nube("Todo local, sin la nube.") and not d.usa_la_nube("Evita Dropbox y guarda en un disco externo.")
    assert not d.usa_la_nube("Copia a un disco externo cada semana.")


def test_sin_seguridad_entre_los_criterios_la_nube_pierde_en_el_primero(tmp_path):
    veredicto = [{"letra": x, "refutada": False, "motivo": "m", "costo": 5, "simplicidad": 3, "objeciones": []} for x in "ABCD"]
    guion = Guion(veredicto, propuestas={"costo": "Usa Firebase para guardar las copias."})
    hecho, _ = debate(tmp_path, None, guion=guion, enfoques=list(d.ENFOQUES), criterios=["costo", "simplicidad"])
    assert hecho.propuestas[0].notas["costo"] == 0 and hecho.ganadora.letra != "A"

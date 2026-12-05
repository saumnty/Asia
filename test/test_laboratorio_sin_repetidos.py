"""Los hallazgos repetidos salen una sola vez, en el adaptador (check_pip_audit) y en el informe (/laboratorio)."""
import json

from core.laboratorio import adaptadores as lab
from core.laboratorio import reporte
from core.permissions import PermissionEngine

DOS_VECES = [lab.hallazgo("pip-audit", lab.ALTA, "requirements", 0, "X-1", "requests 1.0: X-1")] * 2
OTRO = lab.hallazgo("pip-audit", lab.ALTA, "requirements", 0, "X-2", "requests 1.0: X-2")


def test_sin_repetidos_conserva_el_orden_y_lo_distinto():
    assert lab.sin_repetidos(DOS_VECES + [OTRO] + DOS_VECES) == [DOS_VECES[0], OTRO]


def test_el_adaptador_no_repite(tmp_path, monkeypatch):
    salida = {"dependencies": [{"name": "requests", "version": "1.0", "vulns": [{"id": "X-1"}, {"id": "X-1"}]}]}
    assert len(lab._pip_audit(json.dumps(salida), tmp_path)) == 2
    monkeypatch.setattr(lab.Adaptador, "_correr", lambda *a: (lab._pip_audit(json.dumps(salida), tmp_path), ""))

    hallazgos, nota = next(a for a in lab.ADAPTADORES if a.nombre == "pip-audit").correr(tmp_path, None)

    assert (len(hallazgos), nota) == (1, "")


class Falso:
    nombre = "pip-audit"

    def entra_en_la_corrida(self, repo):
        return False

    def correr(self, repo, engine, ask=None, alcances=None):
        return DOS_VECES + [OTRO], ""


def test_el_informe_no_repite(tmp_path):
    motor = PermissionEngine(folders=[tmp_path], project_root=tmp_path / "asia", audit_path=tmp_path / "p.jsonl",
                             config_path=tmp_path / "permisos.json")

    informe = reporte.analizar(tmp_path, motor, lambda *a: ("sí", "texto"), {"laboratorio_repos": [str(tmp_path)]},
                               adaptadores=[Falso()], carpeta=tmp_path / "informes")

    assert len(informe.hallazgos) == 2, informe.motivo
    assert informe.ruta.read_text(encoding="utf-8").count("requests 1.0: X-1") == 1

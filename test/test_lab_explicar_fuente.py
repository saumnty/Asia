"""/laboratorio explicar con un informe de código por estándares (se condensa sin perder cobertura ni amenazas) y --delegar solo para dudas altas."""
from types import SimpleNamespace

from core.permissions import PermissionEngine
from core.x2.lab import fuente, fuente_cmd, redactor
from test_lab_adaptadores import si
from test_lab_estandares import CASOS, IDOR_PY
from test_lab_fuente import escribir


def informe_de(tmp_path, ficheros):
    r = fuente.analizar(escribir(tmp_path / "proy", ficheros))
    carpeta = tmp_path / "inf"
    carpeta.mkdir(exist_ok=True)
    nombre = "fuente-proy-abc12345-2026-12-18.md"
    (carpeta / nombre).write_text(fuente_cmd.texto_informe(r), encoding="utf-8")
    return carpeta, nombre, r


def cerebro(carpeta, chat):
    return (SimpleNamespace(settings={"asia_2_x": True}, carpeta_laboratorio=carpeta, chat_laboratorio=chat,
                            modelos_instalados=lambda: ["huihui_ai/qwen2.5-coder-abliterate:7b"]),
            PermissionEngine(folders=[carpeta.parent], mode="normal", attended=True))


def test_explicar_un_informe_de_codigo_manda_cobertura_y_amenazas_y_pide_lo_que_no_se_cubre(tmp_path):
    carpeta, nombre, r = informe_de(tmp_path, {"app/rutas.py": IDOR_PY, "app/db.py": CASOS[0][2]})
    vistos = []
    brain, engine = cerebro(carpeta, lambda p: vistos.append(p) or "El hallazgo más grave es el acceso a pedidos ajenos.")
    salida = redactor.explicar(brain, nombre, engine, si)
    assert "pedidos ajenos" in salida
    prompt = vistos[0]
    assert "Cobertura por categoría" in prompt and "Modelo de amenazas del proyecto" in prompt and "Hallazgos (resumidos)" in prompt
    assert "lo que cada categoría NO ve" in prompt.lower() or "NO ve" in prompt
    assert "<<<DATOS" in prompt and "no escribas código nuevo, ni exploits" in prompt and "--delegar" in prompt
    assert len(prompt) < redactor.MAX_PROMPT_FUENTE + 2500


def test_un_informe_enorme_se_condensa_sin_perder_cobertura_ni_amenazas(tmp_path):
    ficheros = {f"app/m{i}.py": CASOS[0][2] for i in range(3)}
    ficheros["app/rutas.py"] = IDOR_PY
    ficheros.update({f"src/m{i}.js": "function f(el, n) {\n  el.innerHTML = n;\n}\n" for i in range(60)})
    ficheros.update({f"app/Sql{i}.java": CASOS[1][2] for i in range(60)})
    carpeta, nombre, r = informe_de(tmp_path, ficheros)
    texto = (carpeta / nombre).read_text(encoding="utf-8")
    condensado = redactor.condensar_fuente(texto)
    assert len(condensado) <= redactor.MAX_PROMPT_FUENTE
    assert "## Cobertura por categoría" in condensado and "## Modelo de amenazas del proyecto" in condensado
    assert condensado.count("### ") >= 1 and "Estándar" in condensado


def test_el_prompt_de_otros_informes_no_cambia(tmp_path):
    carpeta = tmp_path / "inf"
    carpeta.mkdir()
    (carpeta / "estatico-pe-x.md").write_text("# Informe\nImports: CreateRemoteThread", encoding="utf-8")
    vistos = []
    brain, engine = cerebro(carpeta, lambda p: vistos.append(p) or "ok")
    redactor.explicar(brain, "estatico-pe-x.md", engine, si)
    assert "analista de malware" in vistos[0] and "Hallazgos (resumidos)" not in vistos[0]


def test_delegar_nunca_manda_hallazgos_de_gravedad_baja(tmp_path):
    r = fuente.analizar(escribir(tmp_path, {"lib/api.dart": "const base = 'http://api.miapp.ejemplo-real.com/v1';\n",
                                            "app/web.py": "from flask import request\ndef f():\n    return eval(request.args['x'])\n"}))
    niveles = {h.regla: h.nivel for h in r.hallazgos}
    assert niveles["http-claro"] == "baja" and niveles["eval-py"] == "alta"
    elegidos = [h.regla for _, h in fuente_cmd.candidatos(r, 5)]
    assert "eval-py" in elegidos and "http-claro" not in elegidos

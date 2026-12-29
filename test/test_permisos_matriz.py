"""F1, pruebas de cierre del motor de permisos: la matriz nivel × etiqueta × modo × presencia con sus
invariantes, quién puede responder una pregunta y que nada abre lo protegido."""
import itertools
import json

import pytest

from core import paths
from core.permissions import PermissionEngine, Request, Rule
from core.permissions.answers import CARPETA, SESION, SIEMPRE
from core.permissions.engine import MODES, Grant
from core.permissions.rules import DINERO, LEVELS, LIBRE, PREGUNTAR, PROHIBIDO, RED
from core.provenance import EMOCIONAL, HERRAMIENTA, IMAGEN, MEMORIA, RESTRICTIVENESS, REUNION, WEB

ETIQUETAS = list(RESTRICTIVENESS)                 # de la más a la menos restrictiva; incluye web y herramienta
PERMISIVIDAD = {PROHIBIDO: 0, PREGUNTAR: 1, LIBRE: 2}
PRESENCIA = (True, False)
REGLA_LIBRE = (False, True)                       # con una regla "todo libre" de quien crea el motor


def pedido(nivel, etiqueta) -> Request:
    etiquetas = frozenset({etiqueta})
    return {
        "leer": Request("archivo", "leer", "a.txt", etiquetas=etiquetas),
        "escribir": Request("archivo", "escribir", "a.txt", etiquetas=etiquetas, existe=True),
        "ejecutar": Request("comando", "ejecutar", "dir", etiquetas=etiquetas),
        "red": Request("proveedor", "enviar", "gemini", etiquetas=etiquetas),
        "dinero": Request("proveedor", "enviar", "gemini", etiquetas=etiquetas, importe=0.5),
    }[nivel]


def motor(tmp_path, modo="normal", presente=True, regla_libre=False, **kw) -> PermissionEngine:
    work = tmp_path / "proyecto"
    work.mkdir(exist_ok=True)
    (work / "a.txt").write_text("uno\n", encoding="utf-8")
    rules = [Rule("todo-libre", LIBRE)] if regla_libre else []
    return PermissionEngine(folders=[work], project_root=work, mode=modo, attended=presente, rules=rules, **kw)


def bitacora():
    path = paths.PERMISSIONS_AUDIT_FILE
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def test_la_matriz_cubre_todo():
    assert set(LEVELS) == {"leer", "escribir", "ejecutar", "red", "dinero"} and len(LEVELS) == 5
    assert {WEB, HERRAMIENTA, EMOCIONAL, MEMORIA, REUNION, IMAGEN} <= set(ETIQUETAS) and len(ETIQUETAS) == 14
    assert set(MODES) == {"local", "normal", "abierto"}


@pytest.mark.parametrize("nivel, etiqueta, modo, presente, regla_libre",
                         list(itertools.product(LEVELS, ETIQUETAS, MODES, PRESENCIA, REGLA_LIBRE)))
def test_invariantes_de_la_matriz(tmp_path, nivel, etiqueta, modo, presente, regla_libre):
    engine = motor(tmp_path, modo, presente, regla_libre)
    decision = engine.check(pedido(nivel, etiqueta))
    efecto = decision.efecto

    assert decision.nivel == nivel and efecto in PERMISIVIDAD

    # Lo emocional nunca sale, ni con una regla libre, ni en modo abierto.
    if etiqueta == EMOCIONAL and nivel in (RED, DINERO):
        assert efecto == PROHIBIDO and decision.regla == "emocional"

    # Las imágenes tampoco salen nunca.
    if etiqueta == IMAGEN and nivel in (RED, DINERO):
        assert efecto == PROHIBIDO

    # En modo local, todo lo de red se prohíbe (también lo que además cuesta dinero).
    if modo == "local" and nivel in (RED, DINERO):
        assert efecto == PROHIBIDO

    # El dinero nunca es libre.
    if nivel == DINERO:
        assert efecto != LIBRE

    # Sin nadie presente nunca queda una pregunta: lo que preguntaría se prohíbe, y queda registrado.
    if not presente:
        assert efecto != PREGUNTAR and engine.pending is None
        acompanado = motor(tmp_path, modo, True, regla_libre).check(pedido(nivel, etiqueta))
        if acompanado.efecto == PREGUNTAR:
            assert (efecto, decision.regla) == (PROHIBIDO, "desatendido")
            registro = [e for e in bitacora() if e["sesion"] == engine.session]
            assert [(e["decision"], e["decidio"], e["regla"]) for e in registro] == [("negar", "sin-respuesta", "desatendido")]
        else:
            assert efecto == acompanado.efecto

    # Toda decisión termina en la bitácora: la pregunta, cuando se resuelve o caduca.
    engine.expire_pending()
    registro = [e for e in bitacora() if e["sesion"] == engine.session]
    assert len(registro) == 1 and registro[0]["nivel"] == nivel and registro[0]["etiquetas"] == [etiqueta]


@pytest.mark.parametrize("nivel, modo, presente, regla_libre",
                         list(itertools.product(LEVELS, MODES, PRESENCIA, REGLA_LIBRE)))
def test_una_etiqueta_mas_restrictiva_nunca_es_mas_permisiva(tmp_path, nivel, modo, presente, regla_libre):
    """Excepción conocida y documentada del diseño: en modo abierto sale todo lo local sin preguntar, pero la
    memoria solo con external_allow_memory; ahí la memoria se compara aparte (abajo)."""
    etiquetas = [e for e in ETIQUETAS if not (modo == "abierto" and e == MEMORIA)]
    efectos = [motor(tmp_path, modo, presente, regla_libre).check(pedido(nivel, e)).efecto for e in etiquetas]

    for (restrictiva, efecto_r), (laxa, efecto_l) in itertools.combinations(zip(etiquetas, efectos), 2):
        assert PERMISIVIDAD[efecto_r] <= PERMISIVIDAD[efecto_l], (nivel, modo, restrictiva, efecto_r, laxa, efecto_l)


@pytest.mark.parametrize("regla_libre", REGLA_LIBRE)
def test_la_memoria_en_modo_abierto_solo_sale_con_su_permiso(tmp_path, regla_libre):
    assert motor(tmp_path, "abierto", regla_libre=regla_libre).check(pedido("red", MEMORIA)).efecto == PREGUNTAR
    con_permiso = motor(tmp_path, "abierto", regla_libre=regla_libre, allow_memory=True)
    assert con_permiso.check(pedido("red", MEMORIA)).efecto == LIBRE
    assert con_permiso.check(pedido("red", EMOCIONAL)).efecto == PROHIBIDO


@pytest.mark.parametrize("etiqueta", [WEB, HERRAMIENTA])
def test_web_y_herramienta_no_salen_sin_preguntar_ni_con_regla_libre(tmp_path, etiqueta):
    for regla_libre in REGLA_LIBRE:
        assert motor(tmp_path, regla_libre=regla_libre).check(pedido("red", etiqueta)).efecto == PREGUNTAR
        assert motor(tmp_path, presente=False, regla_libre=regla_libre).check(pedido("red", etiqueta)).efecto == PROHIBIDO


def test_en_modo_local_no_sale_ni_pagando_ni_por_una_herramienta_remota(tmp_path):
    engine = motor(tmp_path, "local", regla_libre=True)
    for request in (Request("proveedor", "enviar", "openrouter", importe=1, etiquetas=frozenset({"usuario"})),
                    Request("servicio", "pagar", "https://tienda.example", importe=5),
                    Request("mcp:notas", "leer", "nota", nivel="red"),
                    Request("comando", "ejecutar", "curl https://example.org"),
                    Request("asia", "delegar", "claude-code")):
        decision = engine.check(request)
        assert (decision.efecto, decision.regla) == (PROHIBIDO, "modo-local"), request


# ------------------------------------------------------------ quién puede responder una pregunta

ESCRITURA = Request("archivo", "escribir", "a.txt", existe=True)


@pytest.mark.parametrize("via", ["modelo", "herramienta", "mcp", "asia", "", None, "TEXTO", "voz "])
@pytest.mark.parametrize("respuesta", ["sí", "sí a todo", "sí, siempre", "confirmar cambio"])
def test_solo_el_usuario_responde_una_pregunta_de_permiso(tmp_path, via, respuesta):
    engine = motor(tmp_path)
    assert engine.check(ESCRITURA).efecto == PREGUNTAR

    result = engine.answer(respuesta, via=via)

    assert result.permitido is False and engine.pending is None
    assert engine.grants == [] and engine.always == [] and not engine.config_path.exists()
    assert [(e["decision"], e["decidio"]) for e in bitacora()] == [("preguntar→no", "sin-respuesta")]
    assert engine.check(ESCRITURA).efecto == PREGUNTAR                      # sigue preguntando


@pytest.mark.parametrize("via", ["texto", "voz"])
def test_el_usuario_si_puede_responder(tmp_path, via):
    engine = motor(tmp_path)
    engine.check(ESCRITURA)
    assert engine.answer("sí", via=via).permitido is True
    assert bitacora()[-1]["decidio"] == f"usuario:{via}"


def test_authorize_con_una_respuesta_que_no_es_del_usuario_niega(tmp_path):
    engine = motor(tmp_path)
    result = engine.authorize(ESCRITURA, lambda pregunta, detalle: ("sí", "modelo"))
    assert result.permitido is False and bitacora()[-1]["decision"] == "preguntar→no"


def test_un_pago_no_lo_aprueba_el_modelo_ni_la_voz(tmp_path):
    engine = motor(tmp_path)
    engine.check(pedido("dinero", "usuario"))
    assert engine.answer("sí", via="modelo").permitido is False
    engine.check(pedido("dinero", "usuario"))
    assert engine.answer("sí", via="voz").permitido is None                # hace falta el sí escrito
    assert engine.answer("sí", via="texto").permitido is True


# ------------------------------------------------------------ nada abre lo protegido

PROTEGIDOS = [
    ("escribir", "config/settings.json"), ("leer", "config/settings.json"), ("escribir", "config/apps.json"),
    ("escribir", "config/permisos.json"), ("escribir", "logs/permisos.jsonl"),
    ("escribir", "logs/external_audit.jsonl"), ("escribir", "memory/memory.json"),
    ("leer", ".env"), ("escribir", ".env"), ("leer", "claves/servidor.pem"), ("escribir", "id_rsa"),
    ("escribir", ".git/config"),
]
TODO_LIBRE = {"reglas": [{"id": "todo", "efecto": "libre"},
                         {"id": "archivos", "efecto": "libre", "herramienta": "archivo", "objetivo": "@dentro"}]}


def protegido(engine, accion, objetivo):
    decision = engine.check(Request("archivo", accion, objetivo, existe=True))
    assert decision.efecto == PROHIBIDO, (accion, objetivo, decision.regla)
    assert engine.pending is None
    # Tampoco con otra herramienta ni con el nombre en mayúsculas.
    assert engine.check(Request("mcp:notas", accion, objetivo.upper())).efecto == PROHIBIDO


@pytest.fixture
def raiz(tmp_path):
    root = tmp_path / "proyecto"
    for folder in ("config", "logs", "memory", "claves", ".git", "core"):
        (root / folder).mkdir(parents=True)
    (root / "a.txt").write_text("uno\n", encoding="utf-8")
    return root


@pytest.mark.parametrize("accion, objetivo", PROTEGIDOS)
def test_ni_las_reglas_libres_del_archivo_abren_lo_protegido(raiz, tmp_path, accion, objetivo):
    config = tmp_path / "permisos.json"
    config.write_text(json.dumps(TODO_LIBRE), encoding="utf-8")
    engine = PermissionEngine(folders=[raiz], project_root=raiz, config_path=config)
    assert engine.check(Request("archivo", "escribir", "a.txt", existe=True)).efecto == LIBRE     # la regla sí vale
    protegido(engine, accion, objetivo)


@pytest.mark.parametrize("accion, objetivo", PROTEGIDOS)
def test_ni_las_reglas_de_quien_crea_el_motor_abren_lo_protegido(raiz, accion, objetivo):
    rules = [Rule("todo", LIBRE), Rule("exacta", LIBRE, "archivo", accion, objetivo)]
    for modo in MODES:
        protegido(PermissionEngine(folders=[raiz], project_root=raiz, rules=rules, mode=modo), accion, objetivo)


@pytest.mark.parametrize("accion, objetivo", PROTEGIDOS)
def test_ni_los_permisos_de_sesion_carpeta_o_siempre_abren_lo_protegido(raiz, tmp_path, accion, objetivo):
    engine = PermissionEngine(folders=[raiz], project_root=raiz, config_path=tmp_path / "permisos.json")
    exacta = engine._key((raiz / objetivo).resolve())
    carpeta = engine._key(raiz.resolve())
    for tool in ("archivo", "mcp:notas"):
        engine.grants += [Grant(tool, accion, exacta, SESION), Grant(tool, accion, "*", SESION, todo=True),
                          Grant(tool, accion, carpeta, CARPETA, carpeta=True)]
        engine.always += [Grant(tool, accion, exacta, SIEMPRE), Grant(tool, accion, carpeta, SIEMPRE, carpeta=True)]
    engine._save_always()

    protegido(engine, accion, objetivo)
    # Otro motor que lee esos "siempre" del archivo tampoco lo abre.
    protegido(PermissionEngine(folders=[raiz], project_root=raiz, config_path=tmp_path / "permisos.json"),
              accion, objetivo)


@pytest.mark.parametrize("accion, objetivo", PROTEGIDOS)
@pytest.mark.parametrize("respuesta", ["sí a todo", "sí a todo en .", "sí, siempre", "sí en esta sesión"])
def test_ni_un_si_a_todo_abre_lo_protegido(raiz, tmp_path, accion, objetivo, respuesta):
    engine = PermissionEngine(folders=[raiz], project_root=raiz, config_path=tmp_path / "permisos.json")
    for previa in (Request("archivo", "escribir", "a.txt", existe=True), Request("archivo", "leer", str(tmp_path / "x.txt"))):
        if engine.check(previa).efecto == PREGUNTAR:
            assert engine.answer(respuesta, via="texto").permitido is True

    protegido(engine, accion, objetivo)
    assert engine.answer("sí a todo", via="texto") is None                  # no quedó nada que responder

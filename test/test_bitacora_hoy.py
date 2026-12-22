"""F1, bitácora: filtro de secretos, "qué has hecho hoy" y enlace por sha256 con la de envíos."""
import json
from datetime import datetime, timedelta

import pytest

from config.settings_manager import SettingsManager
from core import audit as external_audit
from core import paths
from core.comandos2 import Comandos2
from core.permissions import PermissionEngine, Request, audit, puente
from providers.capa import Capa, Proveedor, RegistroGastos
from test_confidencial import make_brain

CLAVE_FALSA = "AIza" + "B" * 35                      # con forma de clave de Google: no es de nadie
TOKEN_FALSO = "ghp_" + "a1B2" * 9
MENSAJES = [{"role": "user", "content": "hola, resume esto"}]


def lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


@pytest.fixture
def engine(tmp_path):
    work = tmp_path / "proyecto"
    work.mkdir()
    return PermissionEngine(folders=[work])


# ------------------------------------------------------------ (1) secretos

def test_los_parametros_pasan_por_el_filtro_de_secretos(engine):
    engine.check(Request("comando", "ejecutar", f"curl -H 'x-goog-api-key: {CLAVE_FALSA}' https://example.org"))
    engine.check(Request("web", "consultar", f"https://example.org/?key={CLAVE_FALSA}"))
    engine.check(Request("archivo", "leer", f"notas-{TOKEN_FALSO}.txt"))
    engine.expire_pending()

    raw = paths.PERMISSIONS_AUDIT_FILE.read_text(encoding="utf-8")
    assert len(lines(paths.PERMISSIONS_AUDIT_FILE)) >= 3
    assert CLAVE_FALSA not in raw and TOKEN_FALSO not in raw
    assert "REDACTADO" in raw.upper() or "redactad" in raw.lower()


def test_ningun_texto_de_la_entrada_guarda_un_secreto(tmp_path):
    path = tmp_path / "permisos.jsonl"
    audit.log_decision({"origen": f"bot:{CLAVE_FALSA}", "herramienta": "mcp:notas", "accion": TOKEN_FALSO,
                        "parametros": {"objetivo": "x", "extra": [f"token {TOKEN_FALSO}"]},
                        "etiquetas": ["usuario"], "sha256": "ab" * 32, "sesion": "12345678"}, path)

    raw = path.read_text(encoding="utf-8")
    assert CLAVE_FALSA not in raw and TOKEN_FALSO not in raw
    assert lines(path)[0]["sha256"] == "ab" * 32 and lines(path)[0]["sesion"] == "12345678"


# ------------------------------------------------------------ (2) qué has hecho hoy

def entrada(fecha, decision, nivel, objetivo="a.txt"):
    return {"fecha": fecha.isoformat(timespec="seconds"), "sesion": "s", "origen": "asia", "herramienta": "archivo",
            "accion": "leer", "parametros": {"objetivo": objetivo}, "nivel": nivel, "etiquetas": [],
            "decision": decision, "decidio": "regla:x", "regla": "x", "alcance": None}


def escribir(path, entradas):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entradas) + "línea rota\n",
                    encoding="utf-8")


def test_resumen_de_hoy_cuenta_por_decision_y_nivel(tmp_path):
    ahora = datetime(2026, 11, 16, 15, 0)
    ayer = ahora - timedelta(days=1)
    path = tmp_path / "permisos.jsonl"
    escribir(path, [
        entrada(ayer, "permitir", "leer", "viejo.txt"),
        entrada(ahora.replace(hour=0, minute=0), "permitir", "leer"),
        entrada(ahora, "permitir", "leer"),
        entrada(ahora, "negar", "red", "gemini"),
        entrada(ahora, "preguntar→si", "escribir", "b.py"),
        entrada(ahora, "preguntar→no", "escribir", "c.py"),
    ])

    data = audit.today(2, path, ahora)
    assert data["total"] == 5
    assert data["por_decision"] == {"permitir": 2, "preguntar→si": 1, "preguntar→no": 1, "negar": 1}
    assert list(data["por_nivel"].items()) == [("leer", 2), ("escribir", 2), ("red", 1)]
    assert [e["parametros"]["objetivo"] for e in data["ultimas"]] == ["b.py", "c.py"]

    text = audit.today_summary(2, path, ahora)
    assert text.startswith("Hoy llevo 5 decisiones de permiso")
    assert "Por decisión: permitir 2 · preguntar→si 1 · preguntar→no 1 · negar 1." in text
    assert "Por nivel: leer 2 · escribir 2 · red 1." in text
    assert "viejo.txt" not in text and "c.py" in text and "a.txt" not in text


def test_resumen_de_hoy_sin_nada(tmp_path):
    assert audit.today_summary(path=tmp_path / "no-existe.jsonl").startswith("Hoy no he decidido nada")
    assert audit.today(path=tmp_path / "no-existe.jsonl")["total"] == 0


def test_permisos_log_hoy(engine):
    comandos = Comandos2(engine, settings={"asia_2_0": True})
    assert comandos.handle("/permisos log hoy").startswith("Hoy no he decidido nada")

    engine.check(Request("archivo", "leer", "a.txt"))
    answer = comandos.handle("/permisos log hoy 5")
    assert answer.startswith("Hoy llevo 1 decisiones") and "Por nivel: leer 1." in answer
    assert comandos.handle("/permisos log hoy 0").startswith("Uso: /permisos log")
    assert comandos.handle("/permisos log 3").startswith("Últimas 1 decisiones")      # el de siempre sigue igual


@pytest.mark.parametrize("texto", ["qué has hecho hoy", "¿Qué has hecho hoy?", "que has hecho hoy", "Que hiciste hoy."])
def test_frase_fija_con_el_flag(engine, texto):
    engine.check(Request("archivo", "leer", "a.txt"))
    SettingsManager.set_overrides({"asia_2_0": True})

    answer = make_brain().process(texto)
    assert answer.startswith("Hoy llevo 1 decisiones de permiso")


@pytest.mark.usefixtures("flag_apagado")
def test_frase_fija_sin_el_flag_no_existe(engine):
    engine.check(Request("archivo", "leer", "a.txt"))
    assert puente.frase("qué has hecho hoy", SettingsManager()) is None
    assert puente.frase("qué has hecho hoy", None) is None
    assert puente.frase("qué has hecho hoy", {"asia_2_0": False}) is None
    assert puente.frase("y qué has hecho hoy con eso", {"asia_2_0": True}) is None       # solo el texto exacto

    answer = make_brain().process("qué has hecho hoy")
    assert not (answer or "").startswith("Hoy ")


# ------------------------------------------------------------ (3) enlace por sha256

class Externo(Proveedor):
    nombre, local = "gemini", False

    def __init__(self, falla=None):
        self.falla = falla

    def completar(self, mensajes, **opciones):
        if self.falla:
            raise self.falla
        return "respuesta"


def test_decision_de_red_lleva_el_sha256_de_lo_enviado(engine):
    sha = external_audit.prompt_hash(MENSAJES)
    engine.mode = "abierto"             # en modo normal ese «enviar» pregunta y no queda como decisión libre
    decision = engine.check(Request("proveedor", "enviar", "gemini", etiquetas=frozenset({"usuario"}), sha256=sha))
    entry = external_audit.log_external_send("gemini", "modelo", {"usuario"}, MENSAJES, "exportable")

    logged = lines(paths.PERMISSIONS_AUDIT_FILE)[-1]
    assert decision.nivel == "red" and logged["nivel"] == "red"
    assert logged["sha256"] == entry["sha256"] == sha and len(sha) == 64


@pytest.mark.parametrize("falla", [None, RuntimeError("caído")])
def test_capa_enlaza_la_decision_con_la_bitacora_de_envios(engine, tmp_path, falla):
    capa = Capa([Externo(falla)], {"cadenas": {"general": ["gemini"]}}, engine, RegistroGastos(tmp_path / "g.jsonl"))

    try:
        capa.completar(MENSAJES, etiquetas={"usuario"}, ask=lambda pregunta, detalle: ("sí", "texto"))
    except Exception:
        assert falla is not None

    decision = lines(paths.PERMISSIONS_AUDIT_FILE)[-1]
    envio = lines(paths.EXTERNAL_AUDIT_FILE)[-1]
    assert decision["decision"] == "preguntar→si" and decision["herramienta"] == "proveedor"
    assert decision["sha256"] == envio["sha256"] == external_audit.prompt_hash(MENSAJES)
    assert envio["proveedor"] == "gemini" and envio["respuesta"] == ("error" if falla else "ok")
    assert "hola, resume esto" not in paths.EXTERNAL_AUDIT_FILE.read_text(encoding="utf-8")


def test_capa_no_anota_envio_si_el_motor_lo_niega_ni_si_es_local(engine, tmp_path):
    class Local(Proveedor):
        nombre, local = "ollama", True

        def completar(self, mensajes, **opciones):
            return "respuesta local"

    capa = Capa([Externo(), Local()], {"cadenas": {"general": ["gemini", "ollama"]}}, engine,
                RegistroGastos(tmp_path / "g.jsonl"))
    respuesta = capa.completar(MENSAJES, etiquetas={"usuario"}, ask=lambda pregunta, detalle: ("no", "texto"))

    assert respuesta.proveedor == "ollama"
    assert not paths.EXTERNAL_AUDIT_FILE.exists()

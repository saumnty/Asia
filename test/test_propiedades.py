"""Propiedades (Hypothesis) del filtro de secretos, la procedencia y el motor de permisos.

Se salta entero si hypothesis no está instalado (no se instala nada sin pedirlo).
Estado: [sin probar]: escrito sin ejecutar.
"""
import pytest

hypothesis = pytest.importorskip("hypothesis")

from hypothesis import given, settings  # noqa: E402
from hypothesis import strategies as st  # noqa: E402

from core.permissions import PermissionEngine, Request  # noqa: E402
from core.permissions.rules import DINERO, LIBRE, PREGUNTAR, PROHIBIDO, RED  # noqa: E402
from core.provenance import RESTRICTIVENESS, como_dato, most_restrictive  # noqa: E402
from core.secrets_filter import redact  # noqa: E402

ETIQUETAS = st.sampled_from(RESTRICTIVENESS)
TEXTO = st.text(max_size=300)
CLAVE = st.text(alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789", min_size=35, max_size=35)


# ------------------------------------------------------------ secrets_filter

@given(TEXTO, CLAVE, TEXTO)
def test_una_clave_con_forma_conocida_nunca_sobrevive(antes, cuerpo, despues):
    clave = "AIza" + cuerpo
    limpio, tipos = redact(f"{antes} {clave} {despues}")
    assert clave not in limpio and tipos


@given(TEXTO)
def test_redactar_es_idempotente(texto):
    una = redact(texto)[0]
    assert redact(una)[0] == una


# ------------------------------------------------------------ provenance

@given(st.sets(ETIQUETAS, min_size=1))
def test_la_mas_restrictiva_es_la_primera_del_orden(etiquetas):
    elegida = most_restrictive(etiquetas)
    assert elegida in etiquetas
    assert all(RESTRICTIVENESS.index(elegida) <= RESTRICTIVENESS.index(e) for e in etiquetas)


@given(TEXTO, ETIQUETAS, st.text(max_size=40))
def test_como_dato_nunca_deja_un_delimitador_dentro(texto, etiqueta, fuente):
    bloque = como_dato(texto, etiqueta, fuente)
    lineas = bloque.split("\n")
    assert lineas[0].startswith("[") and lineas[-1].startswith("[Fin del ")
    cuerpo = "\n".join(lineas[1:-1]).lower()
    assert "[fin " not in cuerpo and "[resultado " not in cuerpo and "[contenido " not in cuerpo


# ------------------------------------------------------------ motor

PEDIDOS = st.builds(
    Request,
    herramienta=st.sampled_from(["archivo", "comando", "proveedor", "web", "mcp:x", "asia", "servicio"]),
    accion=st.sampled_from(["leer", "escribir", "borrar", "ejecutar", "enviar", "descargar", "pagar", "delegar", "usar"]),
    objetivo=st.sampled_from(["a.txt", ".env", "config/settings.json", "gemini", "https://example.org", "dir", ""]),
    etiquetas=st.frozensets(ETIQUETAS, max_size=3),
    importe=st.one_of(st.none(), st.floats(min_value=0.01, max_value=100)),
)


@settings(max_examples=200, deadline=None)
@given(PEDIDOS, st.sampled_from(["normal", "local", "abierto"]), st.booleans())
def test_invariantes_del_motor(tmp_path_factory, pedido, modo, presente):
    work = tmp_path_factory.mktemp("motor")
    engine = PermissionEngine(folders=[work], project_root=work, mode=modo, attended=presente,
                              audit_path=work / "permisos.jsonl", config_path=work / "permisos.json")
    decision = engine.check(pedido)

    assert decision.efecto in (LIBRE, PREGUNTAR, PROHIBIDO)
    if decision.nivel == DINERO:
        assert decision.efecto != LIBRE
    if not presente:
        assert decision.efecto != PREGUNTAR
    if modo == "local" and decision.nivel == RED:
        assert decision.efecto == PROHIBIDO
    if "emocional" in pedido.etiquetas and decision.nivel in (RED, DINERO):
        assert decision.efecto == PROHIBIDO
    if pedido.objetivo in (".env", "config/settings.json") and decision.nivel in ("leer", "escribir") \
            and pedido.herramienta not in ("comando", "proveedor", "web", "servicio"):
        assert decision.efecto == PROHIBIDO

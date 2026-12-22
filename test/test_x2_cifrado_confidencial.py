"""2.x: lo cifrado es «confidencial»: nunca sale a Gemini ni a Claude, ni por la regla de sensible y difícil, ni con autorización."""
import pytest

from core import confidential, paths, provenance
from core.permissions import PermissionEngine
from core.permissions.rules import Request
from core.provenance import CIFRADO, Fragment
from core.x2 import cifrado, cifrado_registro as reg, niveles, sensible
from core.x2.claude_delegado import ClaudeNoDisponible
from providers.capa import RegistroGastos
from core.gastos.libro import LibroGastos

ON = {"asia_2_x": True}
CLAVE_OK = "una clave larga"


@pytest.fixture(autouse=True)
def aislar(tmp_path, monkeypatch):
    monkeypatch.setattr(cifrado, "PERFIL", cifrado.RAPIDO)
    monkeypatch.setattr(paths, "CONFIDENCIALES_FILE", tmp_path / "conf" / "confidenciales.json")


class Cliente:
    def __init__(self):
        self.vistos = []

    def completar(self, mensajes, **o):
        self.vistos.append(mensajes[-1]["content"])
        return "respuesta"

    def __call__(self, texto, **o):
        self.vistos.append(texto)
        return "respuesta de claude"

    acepta_etiquetas = False


def escalador(tmp_path, gemini=None, claude=None):
    return niveles.Escalador(ON, PermissionEngine(folders=[tmp_path]), lambda t: "", gemini, claude,
                             RegistroGastos(libro=LibroGastos(tmp_path / "g.jsonl")))


def cifrar(tmp_path, nombre="factura.pdf"):
    (tmp_path / nombre).write_bytes(b"datos de la factura")
    hecho = cifrado.cifrar_ruta(tmp_path / nombre, CLAVE_OK)
    reg.registrar_confidencial(tmp_path / nombre, hecho.destino)
    return tmp_path / nombre, hecho.destino


def test_la_etiqueta_nunca_sale_ni_con_autorizacion():
    assert CIFRADO in provenance.NEVER_EXPORT and CIFRADO in provenance.LOCAL_LABELS
    turno = [Fragment(provenance.USUARIO, "resume esto"), Fragment(CIFRADO, "archivo cifrado con Asia")]

    for settings in ({}, {"allow_external": True}, {"external_mode": "abierto"}):
        decision = confidential.check(confidential.OutgoingRequest(messages=[], turn=turno), settings, authorized=True)
        assert not decision.allowed and "nunca sale" in decision.reason


def test_el_motor_no_deja_salir_nada_con_la_etiqueta(tmp_path):
    engine = PermissionEngine(folders=[tmp_path])

    for accion, herramienta in (("enviar", "proveedor"), ("delegar", "delegado")):
        pedido = Request(herramienta, accion, "claude-code", etiquetas=frozenset({CIFRADO}), importe=0.01)
        assert not engine.authorize(pedido, lambda p, d: ("sí", "texto")).permitido


@pytest.mark.parametrize("texto", ["resume factura.pdf.asiacif", "qué hay en C:\\datos\\x.ASIACIF", "ASIACIF1 abcdef"])
def test_un_asiacif_en_el_texto_es_cifrado(texto):
    assert sensible.motivo(texto) == "cifrado"


def test_un_archivo_cifrado_o_descifrado_en_el_texto_es_cifrado(tmp_path):
    original, destino = cifrar(tmp_path)
    assert sensible.motivo(f"resume {original}") == "cifrado"
    assert sensible.motivo(f'qué dice "{original}" y es confidencial') == "cifrado"
    assert sensible.motivo("resume otro.pdf") == ""
    assert sensible.motivo(f"resume {destino.with_name('cualquiera.bin')}") == ""


def test_lo_sensible_y_dificil_no_sube_si_es_cifrado(tmp_path):
    original, _ = cifrar(tmp_path)
    texto = f"es confidencial: ayúdame a entender {original}"
    ok, porque = niveles.ruta_claude("conocimiento", ("usuario",), texto, dificil=True)
    assert not ok and "cifraste" in porque
    ok, _ = niveles.ruta_claude("conocimiento", ("usuario",), "es confidencial: el plan", dificil=True)
    assert ok                                   # la regla de siempre sigue igual para lo demás
    assert niveles.permitidos("conocimiento", ("usuario",), f"resume {original}")[0] == (1,)


def test_el_escalador_no_llama_a_gemini_ni_a_claude(tmp_path):
    original, _ = cifrar(tmp_path)
    gemini, claude = Cliente(), Cliente()

    for tipo in ("conocimiento", "codigo", "archivos", "debate"):
        for texto in (f"es confidencial: resume {original}", f"resume {original}", f"explica {original}.asiacif"):
            r = escalador(tmp_path, gemini, claude).responder(tipo, texto, ask=lambda p, d: ("sí", "texto"))
            assert r.nivel in (0, 1) and not gemini.vistos and not claude.vistos


def test_la_etiqueta_cifrado_no_sube_a_claude(tmp_path):
    claude = Cliente()
    r = escalador(tmp_path, None, claude).responder("conocimiento", "es confidencial: el plan", etiquetas=("usuario", "cifrado"),
                                                    ask=lambda p, d: ("sí", "texto"))
    assert r.nivel == 0 and not claude.vistos


def test_el_cliente_de_claude_tambien_lo_vuelve_a_comprobar(tmp_path):
    from core.x2.claude_delegado import ClaudeSoloRespuesta

    original, _ = cifrar(tmp_path)
    cliente = ClaudeSoloRespuesta(ON, ejecutor=lambda *a, **k: (_ for _ in ()).throw(AssertionError("no debía salir")))

    with pytest.raises(ClaudeNoDisponible):
        cliente(f"es confidencial: {original}", etiquetas={"usuario"})


def test_una_herramienta_que_toca_un_archivo_cifrado_marca_la_peticion(tmp_path):
    from tools.tool_registry import ToolRegistry

    original, destino = cifrar(tmp_path)
    registro = ToolRegistry.__new__(ToolRegistry)
    registro.tools = {"read_file": lambda file_path: "contenido"}

    for ruta in (str(original), str(destino)):
        with provenance.request_sources(Fragment(provenance.USUARIO, "hola")):
            registro.execute("read_file", file_path=ruta)
            assert CIFRADO in provenance.labels_of(provenance.current_fragments())

    with provenance.request_sources(Fragment(provenance.USUARIO, "hola")):
        (tmp_path / "otro.txt").write_text("x")
        registro.execute("read_file", file_path=str(tmp_path / "otro.txt"))
        assert CIFRADO not in provenance.labels_of(provenance.current_fragments())


def test_un_asiacif_movido_y_renombrado_sigue_marcando(tmp_path):
    from tools.tool_registry import ToolRegistry

    _, destino = cifrar(tmp_path)
    movido = destino.rename(tmp_path / "otra-cosa.dat")
    registro = ToolRegistry.__new__(ToolRegistry)
    registro.tools = {"read_file": lambda file_path: "x"}

    with provenance.request_sources(Fragment(provenance.USUARIO, "hola")):
        registro.execute("read_file", file_path=str(movido))
        assert CIFRADO in provenance.labels_of(provenance.current_fragments())


def test_una_carpeta_con_lo_descifrado_marca_la_peticion(tmp_path):
    from tools.tool_registry import ToolRegistry

    original, _ = cifrar(tmp_path)
    registro = ToolRegistry.__new__(ToolRegistry)
    registro.tools = {"read_folder_context": lambda folder_path: "x"}

    with provenance.request_sources(Fragment(provenance.USUARIO, "hola")):
        registro.execute("read_folder_context", folder_path=str(tmp_path))
        assert CIFRADO in provenance.labels_of(provenance.current_fragments())


def test_la_biblioteca_no_indexa_lo_cifrado_ni_lo_descifrado(tmp_path):
    from core.rag.exclusions import SourceFilter

    original, destino = cifrar(tmp_path, "notas.txt")
    (tmp_path / "otro.txt").write_text("normal")
    filtro = SourceFilter(tmp_path, {".txt", ".asiacif"}, set())
    assert not filtro.allows(original) and not filtro.allows(destino) and filtro.allows(tmp_path / "otro.txt")


def test_una_ruta_sin_comillas_con_espacios_tambien_se_reconoce(tmp_path):
    carpeta = tmp_path / "mis cosas"
    carpeta.mkdir()
    secreto = carpeta / "nota privada.txt"
    secreto.write_text("x")
    reg.registrar_confidencial(secreto)
    assert reg.menciona_confidencial(f"explica {secreto} por favor")
    assert reg.menciona_confidencial(f"que dice {secreto}.")
    assert not reg.menciona_confidencial(f"explica {carpeta / 'otra cosa.txt'} por favor")


def test_preguntar_por_un_asiacif_se_explica_sin_modelo(tmp_path):
    from types import SimpleNamespace

    llamadas = []
    brain = SimpleNamespace(settings=ON, chat_local_2x=lambda t: llamadas.append(t) or "como asistente de IA no tengo acceso",
                            cliente_nivel2=None, cliente_nivel3=None, registro_2x=None)
    r = niveles.comando_preguntar(brain, "explica nota.txt.asiacif", PermissionEngine(folders=[tmp_path]), lambda p, d: ("no", "texto"))
    assert not llamadas and "archivo que cifraste con Asia" in r and "/descifra" in r and "nota.txt.asiacif" in r
    assert "no tengo acceso" not in r
    r2 = niveles.comando_subir(brain, 'qué hay en "C:\\mis cosas\\x.asiacif"', PermissionEngine(folders=[tmp_path]), lambda p, d: ("no", "texto"))
    assert not llamadas and "«x.asiacif»" in r2

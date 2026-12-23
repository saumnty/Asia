"""/laboratorio revisar (punto 1): orquesta código + ARTEX + segunda opinión con lo que ya existe; un informe, un veredicto, sin filtrar token, nombre ni tráfico."""
import json
from types import SimpleNamespace

from core.x2 import cableado
from core.x2.lab import auditor_clases as ac, revisar
from test_lab_auditor_api_fixtures import http
from test_lab_auditor_datos import cerebro
from test_lab_auditor_delegado import con_si
from test_lab_arrancador import MundoFalso

TOKEN = "eyJhbGciOiJIUzI1NiJ9.TOKENSECRETO12345.firmafirma99"
NOMBRE = "Rodolfo Quispe"
RESPUESTA = json.dumps({"veredicto": "SOLIDO", "razon": "Todo cubierto.", "profundizar": [],
                        "riesgos": ["Falta revisar la subida de archivos, que nadie examinó."]})


class ClaudeFalso:
    """Lo único que se acepta como proveedor: Claude Code por /delegar (nombre «claude-code», no local)."""
    nombre, local = "claude-code", False

    def __init__(self, fn):
        self.fn = fn

    def __call__(self, texto, etiquetas=None):
        return self.fn(texto)


def codigo(tmp_path):
    c = tmp_path / "codigo"
    c.mkdir()
    (c / "UserRepo.java").write_text('package app;\npublic class UserRepo {\n  Object f(java.sql.Statement st, String n) throws Exception {\n'
                                     '    return st.executeQuery("SELECT * FROM users WHERE name = \'" + n + "\'");\n  }\n}\n', encoding="utf-8")
    (c / "app.js").write_text('function show(n){ document.getElementById("x").innerHTML = n; }\n', encoding="utf-8")
    (c / "application.properties").write_text("management.endpoints.web.exposure.include=*\n", encoding="utf-8")
    return c


def montar(tmp_path, monkeypatch, delegar=None, api=http, **extra):
    monkeypatch.setenv("ARTEX_API_TOKEN", TOKEN)
    brain, engine, _ = cerebro(tmp_path, http_auditor=api, chat_auditor=lambda p: "{}", **extra)
    brain.memory = SimpleNamespace(load=lambda: {"nombre": NOMBRE})
    brain.mundo_arrancador = MundoFalso()      # ARTEX «ya corre»: las pruebas nunca tocan Docker ni la red de verdad
    brain.bitacora_artex_lab = tmp_path / "logs" / "artex_lab.jsonl"      # la bitácora de las pruebas nunca es la real
    if delegar is not None:
        brain.cliente_nivel3 = ClaudeFalso(delegar)
    return brain, engine


def correr(brain, tmp_path, ask=None, extra=""):
    brain.ask_auditor = ask or con_si([])
    return cableado.comando(brain, f'/laboratorio revisar "{tmp_path / "codigo"}"{extra}')


def test_simulado_por_defecto_no_lee_ni_manda_nada(tmp_path, monkeypatch):
    enviados = []
    brain, engine = montar(tmp_path, monkeypatch, delegar=lambda m: enviados.append(m) or RESPUESTA)
    brain.settings["laboratorio_artex_2x"] = {}
    codigo(tmp_path)
    texto = correr(brain, tmp_path)
    assert "SIMULADO" in texto and "revision-" in texto and enviados == [] and not list((tmp_path / "informes").glob("*"))


def test_sin_flag_no_hace_nada(tmp_path, monkeypatch):
    brain, engine = montar(tmp_path, monkeypatch)
    brain.settings["asia_2_x"] = False
    assert cableado.comando(brain, "/laboratorio revisar x") is None


def test_revision_completa_un_informe_y_un_veredicto_con_la_parte_de_cada_fuente(tmp_path, monkeypatch):
    enviados = []
    brain, engine = montar(tmp_path, monkeypatch, delegar=lambda m: enviados.append(m) or RESPUESTA)
    codigo(tmp_path)
    preguntas = []
    texto = correr(brain, tmp_path, con_si(preguntas), extra=" --objetivo http://127.0.0.1:8080/app?x=1")
    assert "VEREDICTO ÚNICO: HUECO" in texto
    assert "código: HUECO" in texto and "ARTEX:" in texto and "segunda opinión:" in texto
    assert "Lo que el código halló y ARTEX no vio:" in texto and "XSS" in texto and "config Spring" in texto
    assert "Riesgo señalado por la segunda opinión" in texto
    informes = tmp_path / "informes"
    assert len(list(informes.glob("revision-*.md"))) == 1 and len(list(informes.glob("fuente-*.md"))) == 1 and not list(informes.glob("auditoria-*.md"))
    md = next(informes.glob("revision-*.md")).read_text(encoding="utf-8")
    for parte in ("## Veredicto único: HUECO", "| Código (análisis estático) |", "| ARTEX (informe y evidencia) |", "| Segunda opinión (Claude) |",
                  "prueba de informe hueco", "sin evidencia ni en el código ni en ARTEX", "http://127.0.0.1:8080/app"):
        assert parte in md
    assert "x=1" not in md                                    # el objetivo se anota sin consulta
    assert len(enviados) == 1
    assert any("laboratorio-revisar" in p and "Un solo llamado" in d and "No lleva cuerpos" in d for p, d in preguntas)      # el «sí» del envío


def test_a_la_segunda_opinion_solo_sale_el_resumen_sin_token_nombre_ni_trafico(tmp_path, monkeypatch):
    enviados = []
    brain, engine = montar(tmp_path, monkeypatch, delegar=lambda m: enviados.append(m) or RESPUESTA)
    brain.settings["proveedores_2x"] = {"nombres": [NOMBRE]}
    codigo(tmp_path)
    texto = correr(brain, tmp_path)
    (m,) = enviados
    assert "<<<RESUMEN" in m and "Consulta SQL" in m and "UserRepo.java" not in m and str(tmp_path) not in m
    for prohibido in (TOKEN, "TOKENSECRETO", NOMBRE, "Authorization", "Bearer", "HTTP/1.1", "executeQuery", "SELECT * FROM", "innerHTML"):
        assert prohibido not in m, prohibido
    md = next((tmp_path / "informes").glob("revision-*.md")).read_text(encoding="utf-8")
    log = (tmp_path / "permisos.jsonl").read_text(encoding="utf-8") if (tmp_path / "permisos.jsonl").exists() else ""
    for salida in (texto, md, log):
        assert TOKEN not in salida and "TOKENSECRETO" not in salida


def test_limpiar_envio_tapa_token_jwt_nombre_y_secretos(tmp_path, monkeypatch):
    brain, _ = montar(tmp_path, monkeypatch)
    brain.settings["proveedores_2x"] = {"nombres": [NOMBRE]}
    sucio = f"hola {NOMBRE}, token {TOKEN}, otro eyJabcdefgh.ijklmnopq.rstuvwx, ruta C:\\Users\\santy\\proyecto\\a.py, clave sk-ant-api03-ABCDEFGHIJKLMNOPQRSTUVWXYZ0123"
    limpio = revisar.limpiar_envio(brain, sucio)
    for x in (NOMBRE, "TOKENSECRETO", "eyJabcdefgh", "santy", "sk-ant-api03-ABC"):
        assert x not in limpio


def test_gemini_o_un_proveedor_que_entrena_nunca_se_usa(tmp_path, monkeypatch):
    enviados = []
    class Cliente:
        nombre, local = "gemini", False
        def __call__(self, texto, etiquetas=None):
            enviados.append(texto)
            return RESPUESTA
    brain, engine = montar(tmp_path, monkeypatch)
    brain.cliente_nivel3 = Cliente()
    brain.cliente_nivel2 = Cliente()
    codigo(tmp_path)
    texto = correr(brain, tmp_path)
    md = next((tmp_path / "informes").glob("revision-*.md")).read_text(encoding="utf-8")
    assert enviados == [] and "No hubo segunda opinión" in md and "entrene con lo enviado" in md
    assert "provisional" in texto


def test_claude_por_cliente_nivel3_sale_con_etiqueta_proyecto(tmp_path, monkeypatch):
    llamadas = []
    class Claude:
        nombre, local = "claude-code", False
        def __call__(self, texto, etiquetas=None):
            llamadas.append(etiquetas)
            return RESPUESTA
    brain, engine = montar(tmp_path, monkeypatch)
    brain.cliente_nivel3 = Claude()
    codigo(tmp_path)
    correr(brain, tmp_path)
    assert llamadas == [{"proyecto"}]


def test_la_segunda_opinion_puede_bajar_solido_a_parcial_y_jamas_subir():
    assert revisar.veredicto_segunda({"veredicto": "SOLIDO", "razon": "ok", "riesgos": ["x"]})[0] == revisar.PARCIAL
    assert revisar.veredicto_segunda({"veredicto": "SOLIDO", "razon": "ok", "riesgos": []})[0] == revisar.SOLIDO
    assert revisar.veredicto_segunda({"veredicto": "HUECO", "razon": "no", "riesgos": []})[0] == revisar.HUECO
    assert revisar.veredicto_segunda({}) is None


# ------------------------------------------------------------------ punto 2: robustez y ganchos

def _sin_datos(estado):
    return lambda ruta: (estado, "")


def test_sin_token_o_artex_apagado_hace_la_parte_de_codigo_y_dice_que_quedo_sin_cubrir(tmp_path, monkeypatch):
    for n, api in enumerate((_sin_datos(401), _sin_datos(0))):
        carpeta = tmp_path / str(n)
        carpeta.mkdir()
        enviados = []
        brain, engine = montar(carpeta, monkeypatch, delegar=lambda m: enviados.append(m) or RESPUESTA, api=api)
        codigo(carpeta)
        texto = correr(brain, carpeta)
        assert "ARTEX NO se auditó" in texto and "VEREDICTO ÚNICO: PARCIAL" in texto and "Qué quedó sin cubrir" in texto
        assert len(enviados) == 1, "sin ARTEX la segunda opinión igual sale, con el resumen del código (y tu «sí»)"
        assert "no se pudo consultar" in enviados[0] and TOKEN not in enviados[0] and str(carpeta) not in enviados[0]
        md = next((carpeta / "informes").glob("revision-*.md")).read_text(encoding="utf-8")
        assert "no se pudo leer" in md and "Consulta SQL" in md and TOKEN not in md + texto
        assert list((carpeta / "informes").glob("fuente-*.md"))


def test_sin_artex_y_sin_hallazgos_el_veredicto_tampoco_es_solido(tmp_path, monkeypatch):
    brain, engine = montar(tmp_path, monkeypatch, api=_sin_datos(0))
    (tmp_path / "codigo").mkdir()
    (tmp_path / "codigo" / "a.py").write_text("x = 1\n", encoding="utf-8")
    texto = correr(brain, tmp_path)
    assert "VEREDICTO ÚNICO: PARCIAL" in texto and "no puede ser SÓLIDO" in texto


def test_un_fallo_inesperado_de_la_api_no_tumba_el_comando(tmp_path, monkeypatch):
    def api(ruta):
        raise OSError("caída")
    brain, engine = montar(tmp_path, monkeypatch, api=api)
    codigo(tmp_path)
    texto = correr(brain, tmp_path)
    assert "ARTEX NO se auditó" in texto and "Informe:" in texto


def test_objetivo_invalido_o_con_credenciales_se_rechaza(tmp_path, monkeypatch):
    brain, engine = montar(tmp_path, monkeypatch)
    for malo in (" --objetivo", " --objetivo ftp://x", " --objetivo http://u:p@host/", " --objetivo a b"):
        assert "Uso" in correr(brain, tmp_path, extra=malo) or "URL http(s)" in correr(brain, tmp_path, extra=malo)
    assert revisar.objetivo_seguro("http://u:p@h/") == "" and revisar.objetivo_seguro("https://h:8080/a?q=1#f") == "https://h:8080/a"


def test_un_apk_o_binario_no_se_revisa_aqui_y_apunta_a_su_comando(tmp_path, monkeypatch):
    brain, engine = montar(tmp_path, monkeypatch)
    f = tmp_path / "app.apk"
    f.write_bytes(b"PK\x03\x04" + b"0" * 50)
    texto = cableado.comando(brain, f'/laboratorio revisar "{f}"')
    assert revisar.tipo_de_objetivo(f) == "apk" and "/laboratorio apk" in texto and "REVISAR.md" in texto


def test_gancho_de_corrida_fresca_se_puede_enchufar_y_hoy_solo_avisa(tmp_path, monkeypatch):
    brain, engine = montar(tmp_path, monkeypatch)
    assert revisar.corrida_fresca(brain, "http://127.0.0.1:8080")[0] is False
    brain.corrida_fresca_artex = lambda o: (True, f"lancé {o}")
    assert revisar.corrida_fresca(brain, "http://127.0.0.1:8080") == (True, "lancé http://127.0.0.1:8080")
    assert "tipo" in (revisar.__doc__ or "") or "codigo" in revisar.ANALIZADORES


# ------------------------------------------------------------------ arreglos de la revisión de seguridad (Opus 5.5)

def test_proveedor_solo_por_lista_permitida(tmp_path, monkeypatch):
    brain, _ = montar(tmp_path, monkeypatch)
    brain.delegar_respuesta = lambda m: RESPUESTA                                  # un callable sin nombre «claude-code» no vale
    assert revisar.proveedor_seguro(brain)[0] is None
    brain.cliente_nivel3 = ClaudeFalso(lambda m: RESPUESTA)
    assert revisar.proveedor_seguro(brain)[0] is not None


def test_el_resumen_no_lleva_rutas_ni_archivo_linea_ni_hallazgos_no_delegables():
    assert revisar._RUTA.sub("", "KDF largo en lib/x.dart:12 y src\\a.java:3 ok").split() == ["KDF", "largo", "en", "y", "ok"]


def test_el_hash_aprobado_es_el_del_texto_ya_limpio(tmp_path, monkeypatch):
    import hashlib
    class Claude:
        nombre, local = "claude-code", False
        def __call__(self, texto, etiquetas=None):
            self.visto = texto
            return RESPUESTA
    c = Claude()
    brain, engine = montar(tmp_path, monkeypatch)
    brain.cliente_nivel3 = c
    codigo(tmp_path)
    preguntas = []
    correr(brain, tmp_path, con_si(preguntas))
    md = next((tmp_path / "informes").glob("revision-*.md")).read_text(encoding="utf-8")
    assert hashlib.sha256(c.visto.encode()).hexdigest()[:12] in md and len(c.visto) <= 6000


# ------------------------------------------------------------------ punto 1 (bug «claude» pedido pero «sin proveedor seguro»)

def test_con_claude_en_externos_y_sin_cliente_conectado_se_engancha_solo_y_se_acepta(tmp_path, monkeypatch):
    brain, engine = montar(tmp_path, monkeypatch)
    brain.settings["asia_2_x"] = True
    brain.settings["proveedores_2x"] = {"externos": ["claude"]}
    brain.cliente_nivel3 = None                      # Asia abierta antes de pedir «claude»
    proveedor, aviso = revisar.proveedor_seguro(brain)
    assert proveedor is not None and aviso == ""
    assert brain.cliente_nivel3.nombre == "claude-code"      # el mismo cliente que engancha el arranque; aquí no se llamó


def test_el_diagnostico_dice_exactamente_que_falta(tmp_path, monkeypatch):
    brain, engine = montar(tmp_path, monkeypatch)
    brain.settings["asia_2_x"] = True
    brain.settings["proveedores_2x"] = {"externos": []}
    brain.cliente_nivel3 = None
    _, aviso = revisar.proveedor_seguro(brain)
    assert "proveedores_2x.externos" in aviso and "cliente_nivel3 no está conectado" in aviso and "SIN segunda opinión" in aviso
    brain.settings["asia_2_x"] = False
    assert any("asia_2_x está apagado" in f for f in revisar.diagnostico_proveedor(brain))
    class Otro:
        nombre, local = "gemini", False
    brain.cliente_nivel3 = Otro()
    assert any("«gemini», no «claude-code»" in f for f in revisar.diagnostico_proveedor(brain))


def test_sin_artex_la_segunda_opinion_pide_si_dice_que_no_lleva_evidencia_y_sin_si_no_sale_nada(tmp_path, monkeypatch):
    enviados = []
    brain, engine = montar(tmp_path, monkeypatch, delegar=lambda m: enviados.append(m) or RESPUESTA, api=_sin_datos(0))
    codigo(tmp_path)
    preguntas = []
    texto = correr(brain, tmp_path, ask=con_si(preguntas))
    envio = [p for p in preguntas if "Un solo llamado" in str(p)]
    assert len(envio) == 1 and "NO lleva evidencia dinámica" in str(envio[0]) and len(enviados) == 1
    assert "Veredicto del proveedor" in next((tmp_path / "informes").glob("revision-*.md")).read_text(encoding="utf-8")
    assert "VEREDICTO ÚNICO: PARCIAL" in texto
    # sin «sí»: no sale nada
    otro = tmp_path / "otro"
    otro.mkdir()
    sale = []
    brain2, _ = montar(otro, monkeypatch, delegar=lambda m: sale.append(m) or RESPUESTA, api=_sin_datos(0))
    codigo(otro)
    correr(brain2, otro, ask=lambda p, d: ("no", ""))
    assert sale == []


def test_el_informe_sin_artex_explica_por_que_el_veredicto_del_codigo_no_es_comparable(tmp_path, monkeypatch):
    brain, engine = montar(tmp_path, monkeypatch, api=_sin_datos(0))
    (tmp_path / "codigo").mkdir()
    (tmp_path / "codigo" / "a.py").write_text("x = 1\n", encoding="utf-8")
    correr(brain, tmp_path)
    md = next((tmp_path / "informes").glob("revision-*.md")).read_text(encoding="utf-8")
    assert "no es comparable con el de una revisión que sí tuvo ARTEX" in md

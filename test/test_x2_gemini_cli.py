"""Gemini CLI por tu plan de Google AI Pro, en modo solo respuesta. Todo simulado: ejecutor falso, sesión falsa, carpetas temporales.
No se lanza Gemini CLI ni sale nada a la red."""
import json
from pathlib import Path

import pytest

from core import delegar
from core.x2 import gemini_cli as gc
from core.x2.openrouter_real import _gratis_en as orr_gratis
from core.x2.gemini_cli import GeminiCli, GeminiCliNoDisponible

TOKEN = "ya29.FALSO-" + "x" * 40
ON = {"asia_2_x": True}


class Ejecutor:
    def __init__(self, salida="respuesta de gemini", codigo=0, falla=None):
        self.salida, self.codigo, self.falla, self.llamadas = salida, codigo, falla, []

    def __call__(self, orden, cwd, env, timeout):
        sesion = Path(env["HOME"])
        self.llamadas.append({"orden": list(orden), "cwd": Path(cwd), "env": dict(env), "timeout": timeout,
                              "cwd_vacia": not any(Path(cwd).iterdir()),
                              "archivos": sorted(p.name for p in Path(cwd).rglob("*") if p.is_file()),
                              "ajustes": json.loads((sesion / ".gemini" / "settings.json").read_text(encoding="utf-8"))})

        if self.falla:
            raise self.falla

        return self.codigo, self.salida


@pytest.fixture
def sesion(tmp_path):
    home = tmp_path / "sesion-gemini"
    (home / ".gemini").mkdir(parents=True)
    (home / ".gemini" / "oauth_creds.json").write_text(json.dumps({"access_token": TOKEN, "refresh_token": "1//" + "r" * 40}), encoding="utf-8")
    (home / ".gemini" / "settings.json").write_text(json.dumps({"security": {"auth": {"selectedType": "oauth-personal"}}, "ui": {"x": 1}}),
                                                     encoding="utf-8")
    return home


def cliente(tmp_path, sesion, ejecutor=None, settings=ON, **kw):
    ejecutor = ejecutor or Ejecutor()
    c = GeminiCli(settings, ejecutor=ejecutor, localizar=lambda s: ["C:/gemini.exe"], sesion=sesion, bitacora=tmp_path / "deleg.jsonl",
                  **{"base_temporal": tmp_path, **kw})
    return c, ejecutor


def filas(tmp_path):
    ruta = tmp_path / "deleg.jsonl"
    return [json.loads(f) for f in ruta.read_text(encoding="utf-8").splitlines()] if ruta.exists() else []


@pytest.fixture(autouse=True)
def externos(tmp_path, monkeypatch):
    monkeypatch.setattr("core.paths.EXTERNAL_AUDIT_FILE", tmp_path / "externos.jsonl")


def test_solo_respuesta_carpeta_vacia_sin_herramientas_ni_telemetria(tmp_path, sesion, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-no-debe-pasar")
    c, ej = cliente(tmp_path, sesion)
    assert c("qué es una matriz", etiquetas=("usuario",)) == "respuesta de gemini"
    uno = ej.llamadas[0]
    assert uno["orden"][0] == "C:/gemini.exe" and "-p" in uno["orden"] and "qué es una matriz" in uno["orden"][-1]
    assert "sin herramientas" in uno["orden"][-1].lower() or "No tienes herramientas" in uno["orden"][-1]
    assert not list(uno["cwd"].parent.glob("*.git"))
    assert uno["archivos"] == [".env", ".env"] and uno["env"]["GEMINI_SYSTEM_MD"] == "false"   # solo los .env vacíos que cortan la búsqueda hacia arriba
    assert uno["env"]["HOME"] == str(sesion.resolve()) and uno["env"]["USERPROFILE"] == str(sesion.resolve())
    assert "GEMINI_API_KEY" not in uno["env"] and uno["env"]["GEMINI_TELEMETRY_ENABLED"] == "false"
    a = uno["ajustes"]
    assert a["privacy"]["usageStatisticsEnabled"] is False and a["usageStatisticsEnabled"] is False and a["telemetry"]["enabled"] is False
    assert "run_shell_command" in a["tools"]["exclude"] and "web_fetch" in a["excludeTools"] and a["mcpServers"] == {}
    assert a["security"]["auth"]["selectedType"] == "oauth-personal" and a["ui"] == {"x": 1}        # lo del inicio de sesión se conserva
    assert uno["timeout"] == gc.TOPE_S
    assert not any(p.name.startswith("asia-gemini-") for p in tmp_path.iterdir()), "la carpeta temporal se borra"


@pytest.mark.parametrize("etiquetas", [("usuario", "archivo"), ("proyecto",), ("usuario", "codigo_apps"), ("emocional",), ("sensible",),
                                       ("confidencial",), ("memoria",), ("usuario", "reunion"), ("web",), (), ("Código",)])
def test_lo_que_nunca_sale_no_lanza_nada(tmp_path, sesion, etiquetas):
    c, ej = cliente(tmp_path, sesion)
    with pytest.raises(GeminiCliNoDisponible):
        c("una pregunta", etiquetas=etiquetas)
    assert ej.llamadas == []


def test_lo_emocional_o_cifrado_por_el_texto_tampoco_sale(tmp_path, sesion):
    c, ej = cliente(tmp_path, sesion)
    for texto in ("me siento muy triste y solo hoy", "mi diagnóstico del médico dice que estoy enfermo"):
        with pytest.raises(GeminiCliNoDisponible):
            c(texto, etiquetas=("usuario",))
    assert ej.llamadas == []


def test_modo_local_y_flag_apagado_no_envian(tmp_path, sesion):
    for ajustes in ({"asia_2_x": True, "confidential_mode": "local"}, {}):
        c, ej = cliente(tmp_path, sesion, settings=ajustes)
        with pytest.raises(GeminiCliNoDisponible):
            c("hola", etiquetas=("usuario",))
        assert ej.llamadas == []


def test_el_seudonimo_y_las_rutas_se_tapan_antes_de_enviar_y_un_secreto_no_sale_por_aqui(tmp_path, sesion):
    c, ej = cliente(tmp_path, sesion, nombres=lambda: ["Santiago"])
    c("soy Santiago y mi carpeta es C:\\Users\\santy\\notas", etiquetas=("usuario",))
    enviado = ej.llamadas[0]["orden"][-1]
    assert "Santiago" not in enviado and "el usuario" in enviado and "C:\\Users\\santy" not in enviado
    with pytest.raises(GeminiCliNoDisponible):                       # con un secreto delante no sale ni tapado
        c("mi clave es sk-abcdefghijklmnopqrstuvwx1234", etiquetas=("usuario",))
    assert len(ej.llamadas) == 1


def test_tope_de_tiempo_y_errores_no_llevan_el_contenido(tmp_path, sesion):
    c, _ = cliente(tmp_path, sesion, Ejecutor(falla=delegar.TiempoAgotado("120 s")))
    with pytest.raises(GeminiCliNoDisponible) as e:
        c("secreto-de-la-pregunta", etiquetas=("usuario",))
    assert "tope" in str(e.value) and "secreto-de-la-pregunta" not in str(e.value)
    c, _ = cliente(tmp_path, sesion, Ejecutor(codigo=2))
    with pytest.raises(GeminiCliNoDisponible) as e:
        c("hola", etiquetas=("usuario",))
    assert "código 2" in str(e.value)
    c, _ = cliente(tmp_path, sesion, Ejecutor(salida="   "))
    with pytest.raises(GeminiCliNoDisponible):
        c("hola", etiquetas=("usuario",))


def test_si_el_token_de_la_sesion_aparece_en_la_respuesta_se_descarta(tmp_path, sesion):
    c, _ = cliente(tmp_path, sesion, Ejecutor(salida=f"toma: {TOKEN}"))
    with pytest.raises(GeminiCliNoDisponible) as e:
        c("hola", etiquetas=("usuario",))
    assert "la descarté" in str(e.value) and TOKEN not in str(e.value)


def test_sin_iniciar_sesion_lo_dice_y_no_lanza(tmp_path):
    vacia = tmp_path / "sesion-vacia"
    vacia.mkdir()
    c, ej = cliente(tmp_path, vacia)
    with pytest.raises(GeminiCliNoDisponible) as e:
        c("hola", etiquetas=("usuario",))
    assert "iniciar sesión" in str(e.value) and ej.llamadas == []


def test_la_bitacora_guarda_hash_y_largo_nunca_el_texto(tmp_path, sesion):
    c, _ = cliente(tmp_path, sesion)
    c("una pregunta cualquiera", etiquetas=("usuario",))
    fila = filas(tmp_path)[0]
    assert fila["origen"] == "gemini-cli:solo-respuesta" and fila["resultado"] == "ok" and len(fila["sha256"]) == 64
    assert "pregunta" not in json.dumps(fila)
    externos = (tmp_path / "externos.jsonl").read_text(encoding="utf-8")
    assert "gemini-cli" in externos and "una pregunta cualquiera" not in externos


def test_como_proveedor_de_la_capa_recibe_mensajes_y_etiquetas(tmp_path, sesion):
    c, ej = cliente(tmp_path, sesion)
    assert c.completar([{"role": "user", "content": "hola"}], etiquetas=("usuario",)) == "respuesta de gemini"
    assert not c.local and c.nombre == "gemini-cli" and c.audita and ej.llamadas
    with pytest.raises(GeminiCliNoDisponible):
        c.completar([{"role": "user", "content": "hola"}], etiquetas=("archivo",))


def test_orden_base_solo_acepta_rutas_absolutas_que_existen_y_nada_de_cmd(tmp_path):
    exe, cmd, js, nodo = tmp_path / "gemini.exe", tmp_path / "gemini.cmd", tmp_path / "gemini.js", tmp_path / "node.exe"

    for f in (exe, cmd, js, nodo):
        f.write_text("x", encoding="utf-8")

    assert gc.orden_base({"gemini_cli_2x": {"ruta": str(exe)}}) == [str(exe.resolve())]
    assert gc.orden_base({"gemini_cli_2x": {"ruta": str(js), "node": str(nodo)}}) == [str(nodo.resolve()), str(js.resolve())]

    for malo in ({}, {"gemini_cli_2x": {"ruta": "gemini.exe"}}, {"gemini_cli_2x": {"ruta": str(cmd)}}, {"gemini_cli_2x": {"ruta": str(js)}},
                 {"gemini_cli_2x": {"ruta": str(tmp_path / "no-existe.exe")}}):
        with pytest.raises(GeminiCliNoDisponible):
            gc.orden_base(malo)


def test_la_carpeta_de_sesion_nunca_es_tu_carpeta_ni_esta_dentro_de_asia(tmp_path):
    with pytest.raises(GeminiCliNoDisponible):
        gc.carpeta_de_sesion(Path.home())
    with pytest.raises(GeminiCliNoDisponible):
        gc.carpeta_de_sesion(Path.home().parent)
    from core import paths
    with pytest.raises(GeminiCliNoDisponible):
        gc.carpeta_de_sesion(Path(paths.PROJECT_ROOT) / "data" / "sesion")
    assert gc.carpeta_de_sesion(tmp_path / "ok") == (tmp_path / "ok").resolve()


# ---------- el escalón 2 en orden: OpenRouter :free → Gemini CLI → Gemini API gratis

from providers.capa import Proveedor  # noqa: E402
from core.permissions import PermissionEngine  # noqa: E402
from core.gastos.libro import LibroGastos  # noqa: E402
from core.x2 import cableado, niveles  # noqa: E402
from providers.capa import RegistroGastos  # noqa: E402
from types import SimpleNamespace  # noqa: E402


class Falso(Proveedor):
    local = False
    audita = True

    def __init__(self, nombre, texto="", falla=False):
        self.nombre, self.texto, self.falla, self.vistos = nombre, texto or f"de {nombre}", falla, []

    def completar(self, mensajes, etiquetas=(), autorizacion="motor", **opciones):
        self.vistos.append(mensajes[-1]["content"])

        if self.falla:
            raise OSError("sin red")

        return self.texto


class Si:
    """Contesta «sí» a cada pregunta (o lo que se le dé en orden) y las guarda."""
    def __init__(self, *respuestas):
        self.respuestas, self.hechas = list(respuestas), []

    def __call__(self, pregunta, detalle):
        self.hechas.append(pregunta)
        return (self.respuestas.pop(0) if self.respuestas else "sí", "texto")


def escalador(tmp_path, cadena):
    engine = PermissionEngine(folders=[tmp_path])
    registro = RegistroGastos(libro=LibroGastos(tmp_path / "gastos.jsonl"))
    return niveles.Escalador(ON, engine, lambda t: "", cadena, None, registro)


def test_el_orden_del_escalon_2_es_openrouter_gemini_cli_gemini_api(tmp_path):
    uno, dos, tres = Falso("openrouter"), Falso("gemini-cli"), Falso("gemini")
    preguntas = Si()
    r = escalador(tmp_path, [uno, dos, tres]).responder("conocimiento", "¿qué es una matriz?", etiquetas=("usuario",), ask=preguntas)
    assert r.nivel == 2 and r.texto == "de openrouter" and uno.vistos and not dos.vistos and not tres.vistos
    assert len(preguntas.hechas) == 1 and "openrouter" in preguntas.hechas[0]


def test_si_uno_falla_pasa_al_siguiente_y_cada_uno_pide_su_propio_si(tmp_path):
    uno, dos, tres = Falso("openrouter", falla=True), Falso("gemini-cli"), Falso("gemini")
    preguntas = Si()
    r = escalador(tmp_path, [uno, dos, tres]).responder("conocimiento", "¿qué es una matriz?", etiquetas=("usuario",), ask=preguntas)
    assert r.nivel == 2 and r.texto == "de gemini-cli" and not tres.vistos
    assert len(preguntas.hechas) == 2 and "openrouter" in preguntas.hechas[0] and "gemini-cli" in preguntas.hechas[1]


def test_si_dices_que_no_al_primero_no_se_manda_nada_a_ese_pero_el_siguiente_pregunta_aparte(tmp_path):
    uno, dos = Falso("openrouter"), Falso("gemini-cli")
    preguntas = Si("no", "sí")
    r = escalador(tmp_path, [uno, dos]).responder("conocimiento", "¿qué es una matriz?", etiquetas=("usuario",), ask=preguntas)
    assert not uno.vistos and dos.vistos == ["¿qué es una matriz?"] and r.nivel == 2


def test_un_solo_cliente_sigue_funcionando_como_antes(tmp_path):
    solo = Falso("gemini")
    r = escalador(tmp_path, solo).responder("conocimiento", "¿qué es una matriz?", etiquetas=("usuario",), ask=Si())
    assert r.nivel == 2 and r.texto == "de gemini"


def test_cableado_arma_la_cadena_en_orden_y_solo_con_lo_que_pediste(tmp_path):
    def brain(externos):
        return SimpleNamespace(settings={"asia_2_x": True, "proveedores_2x": {"externos": externos}}, memory=SimpleNamespace(load=lambda: {}))

    gem = Falso("gemini")
    b = brain(["gemini", "gemini-cli", "openrouter"])                     # el orden de settings no manda: manda el de la cadena
    assert cableado.niveles_2(b, externos=[gem], openrouter=Falso("openrouter"), gemini_cli=Falso("gemini-cli"))
    assert [c.nombre for c in b.cliente_nivel2] == ["openrouter", "gemini-cli", "gemini"]
    b = brain(["gemini"])
    assert cableado.niveles_2(b, externos=[gem]) and b.cliente_nivel2.nombre == "gemini"
    b = brain([])
    assert not cableado.niveles_2(b, externos=[]) and not hasattr(b, "cliente_nivel2")
    b = brain(["gemini-cli"])                                             # cerrado: en su lugar va la API de AI Studio
    assert cableado.niveles_2(b, externos=[]) and b.cliente_nivel2.nombre == "gemini"


def test_el_proveedor_de_openrouter_para_la_cadena_usa_el_modelo_que_ya_respondio_y_no_vuelve_a_preguntar(tmp_path, monkeypatch):
    from core.x2 import openrouter_real as orr
    tope = orr.Tope(tmp_path / "e.json")
    tope.respondio("uno/dos:free")
    vistos = []

    def transporte(url, cab, cuerpo, timeout):
        vistos.append(json.loads(cuerpo)["model"])
        return 200, json.dumps({"model": "uno/dos:free", "choices": [{"message": {"content": "56"}}], "usage": {"cost": 0}}).encode()

    monkeypatch.setattr("core.paths.EXTERNAL_AUDIT_FILE", tmp_path / "externos.jsonl")
    p = orr.ProveedorOpenRouter(ON, PermissionEngine(folders=[tmp_path]), {"OPENROUTER_API_KEY": "sk-or-falsa-1234567890"}, transporte, tope)
    assert p.disponible() and p.modelo() == "uno/dos:free"
    assert p.completar([{"role": "user", "content": "¿7 por 8?"}], etiquetas=("usuario",)) == "56" and vistos == ["uno/dos:free"]
    with pytest.raises(orr.ErrorOpenRouter):                              # lo sensible nunca sale: la cadena pasa al siguiente
        p.completar([{"role": "user", "content": "x"}], etiquetas=("emocional",))
    sin_modelo = orr.ProveedorOpenRouter(ON, None, {"OPENROUTER_API_KEY": "sk-or-falsa-1234567890"}, transporte, orr.Tope(tmp_path / "otro.json"))
    assert sin_modelo.disponible() and not sin_modelo.modelo()            # la lista se pide después del «sí», no antes
    sin_clave = orr.ProveedorOpenRouter(ON, None, {}, transporte, tope)
    assert not sin_clave.disponible()


def test_los_scripts_de_instalacion_piden_si_antes_de_instalar_y_no_tocan_settings():
    raiz = Path(__file__).resolve().parents[1]
    instalar = (raiz / "scripts" / "x2" / "instalar_gemini_cli.ps1").read_text(encoding="utf-8")
    assert instalar.index("Read-Host") < instalar.index("& $npm install -g") and "-notin" in instalar
    assert "WriteAllText($ajustes" in instalar and "UTF8Encoding $false" in instalar and "-Encoding UTF8" not in instalar
    assert "gemini-sesion" in instalar and "Set-Content -Path config" not in instalar
    sesion = (raiz / "scripts" / "x2" / "iniciar_sesion_gemini_cli.ps1").read_text(encoding="utf-8")
    assert "GEMINI_API_KEY" in sesion and "gemini-sesion" in sesion and "$env:HOME = $sesion" in sesion
    guia = (raiz / "docs" / "GEMINI_CLI.md").read_text(encoding="utf-8")
    assert "usageStatisticsEnabled" in guia and "mejorar los modelos" in guia and "OpenRouter :free → Gemini CLI → Gemini API" in guia


def test_el_modelo_de_los_ajustes_no_puede_ser_una_opcion_del_cli(tmp_path, sesion):
    for malo in ("--yolo", "-x", "a b", "m;rm"):
        c, ej = cliente(tmp_path, sesion, settings={**ON, "gemini_cli_2x": {"modelo": malo}})
        with pytest.raises(GeminiCliNoDisponible):
            c("hola", etiquetas=("usuario",))
        assert ej.llamadas == []
    c, ej = cliente(tmp_path, sesion, settings={**ON, "gemini_cli_2x": {"modelo": "gemini-2.5-pro"}})
    c("hola", etiquetas=("usuario",))
    assert ej.llamadas[0]["orden"][-4:-2] == ["-m", "gemini-2.5-pro"]


def test_no_hay_linea_de_envio_si_nunca_se_llamo_al_cli(tmp_path, sesion):
    vacia = tmp_path / "otra"
    vacia.mkdir()
    c, _ = cliente(tmp_path, vacia)
    with pytest.raises(GeminiCliNoDisponible):
        c("hola", etiquetas=("usuario",))
    assert not (tmp_path / "externos.jsonl").exists() or "gemini-cli" not in (tmp_path / "externos.jsonl").read_text(encoding="utf-8")


def test_el_nivel_2_no_manda_codigo_a_gemini_cli_y_el_si_de_uno_no_vale_para_otro(tmp_path):
    cli, api = Falso("gemini-cli"), Falso("gemini")
    cli.sin_codigo = True
    preguntas = Si()
    r = escalador(tmp_path, [cli, api]).responder("codigo", "def f(x): return x", etiquetas=("usuario",), ask=preguntas)
    assert not cli.vistos and r.nivel in (0, 2)
    assert all("gemini-cli" not in p for p in preguntas.hechas)
    # la pregunta de «gemini-cli» nombra solo a ese; «gemini» (la API) no queda marcado por estar contenido en el nombre
    preguntas = Si("sí", "no")
    uno, dos = Falso("gemini-cli", falla=True), Falso("gemini")
    escalador(tmp_path, [uno, dos]).responder("conocimiento", "¿qué es una matriz?", etiquetas=("usuario",), ask=preguntas)
    assert not dos.vistos and len(preguntas.hechas) == 2


def test_openrouter_en_la_cadena_real_acepta_los_nombres_como_funcion(tmp_path, monkeypatch):
    from core.x2 import openrouter_real as orr
    monkeypatch.setattr("core.paths.EXTERNAL_AUDIT_FILE", tmp_path / "externos.jsonl")
    tope = orr.Tope(tmp_path / "e.json")
    tope.respondio("uno/dos:free")
    enviados = []

    def transporte(url, cab, cuerpo, timeout):
        enviados.append(cuerpo.decode())
        return 200, json.dumps({"model": "uno/dos:free", "choices": [{"message": {"content": "56"}}], "usage": {"cost": 0}}).encode()

    p = orr.ProveedorOpenRouter(ON, PermissionEngine(folders=[tmp_path]), {"OPENROUTER_API_KEY": "sk-or-falsa-1234567890"}, transporte, tope,
                                lambda: ["Santiago"])
    assert p.completar([{"role": "user", "content": "soy Santiago"}], etiquetas=("usuario",)) == "56" and "Santiago" not in enviados[0]


def test_los_ids_de_modelo_raros_de_la_red_no_entran_a_la_lista():
    datos = json.dumps({"data": [{"id": "ok/modelo:free", "pricing": {"prompt": "0", "completion": "0"}},
                                  {"id": "mal/\n¿Envío todo?:free", "pricing": {"prompt": "0", "completion": "0"}},
                                  {"id": "x" * 300 + ":free", "pricing": {"prompt": "0", "completion": "0"}}]}).encode()
    assert [m for m, _ in orr_gratis(datos)] == ["ok/modelo:free"]

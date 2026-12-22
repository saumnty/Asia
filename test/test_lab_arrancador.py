"""Arrancador del laboratorio (punto 2): prende ARTEX con tu «sí» en cada acción, saca el token sin dejarlo en disco ni logs y
ofrece apagar solo lo que Asia prendió. Todo con un mundo falso: nunca toca Docker, la red ni Settings reales."""
from pathlib import Path
import json

from core.x2.lab import arrancador as arr, revisar
from test_lab_auditor_datos import cerebro
from test_lab_auditor_delegado import con_si

TOKEN = "eyJhbGciOiJIUzI1NiJ9.TOKENDELLOGIN123.firmafirma99"
USUARIO, CLAVE = "ARTEX", "clave-secretisima-77"


class MundoFalso:
    """Lo que ve el arrancador. `sanos` = cuántas sondas de salud fallan antes de responder (None = nunca)."""

    def __init__(self, docker=True, fallan_salud=0, nunca=False, login=(200, TOKEN), restart_cura=True, ya_arriba=False, desktop_abierto=False):
        self.docker, self.fallan, self.nunca, self.login_resp, self.restart_cura = docker, fallan_salud, nunca, login, restart_cura
        self.ya_arriba, self.desktop_abierto, self.sondeos = ya_arriba, desktop_abierto, []
        self.comandos, self.abierto, self.esperas, self.logins, self.reiniciado = [], 0, 0, [], False

    def salud(self, url):
        if self.nunca and not (self.reiniciado and self.restart_cura):
            return 0
        if self.fallan > 0:
            self.fallan -= 1
            return 0
        return 200

    def docker_responde(self):
        return self.docker

    def ubicar_docker_desktop(self, fijada=""):
        self.fijada = fijada
        return getattr(self, "exe", "C:/Docker/Docker Desktop.exe")

    def abrir_docker_desktop(self, exe=""):
        self.abierto += 1
        self.abrio_con = exe
        self.docker = True
        return True

    def docker_desktop_abierto(self):
        return self.desktop_abierto

    def contenedor_arriba(self, h):
        return self.salud("") == 200

    def correr(self, argv, cwd, env, timeout):
        if argv[-3:] == ["-q", "--status", "running"]:           # el «¿ya corre el contenedor?» no es una acción
            self.sondeos.append(env)
            return 0, "abc123\n" if self.ya_arriba else "", ""
        if argv[-3:-1] == ["config", "--format"]:                  # la comprobación de aislamiento de Camelot
            return 0, json.dumps(self.config) if hasattr(self, "config") else json.dumps(
                {"services": {"app": {"networks": {"lab": None}}, "db": {"networks": {"lab": None}}}, "networks": {"lab": {"internal": True}}}), ""
        self.comandos.append((list(argv), cwd, dict(env)))
        if argv[-1] == "restart":
            self.reiniciado = True
        return 0, "", ""

    def esperar(self, s):
        self.esperas += 1

    def login(self, base, ruta, usuario, clave):
        self.logins.append((base, ruta, usuario, clave))
        return self.login_resp


def montar(tmp_path, monkeypatch, mundo=None, http=None, secretos=None, real=True, **extra):
    monkeypatch.delenv(arr.VARIABLE_TOKEN, raising=False)
    brain, engine, _ = cerebro(tmp_path, real=real, **extra)
    brain.mundo_arrancador = mundo or MundoFalso()
    brain.raiz_lab_artex = tmp_path / "lab"
    brain.bitacora_artex_lab = tmp_path / "logs" / "artex_lab.jsonl"
    if http is not None:
        brain.http_auditor = http
    if secretos is not None:
        pila = list(secretos)
        brain.pedir_secreto_arrancador = lambda mensaje: pila.pop(0) if pila else None
    return brain, engine


def con_fila(tmp_path, **cambios):
    base = arr.REGISTRO["artex"]
    return arr.Herramienta(**{**base.__dict__, "carpeta": str(tmp_path / "lab" / "artex-src"), **cambios})


def fila(tmp_path, monkeypatch, nombre="artex", **cambios):
    h = con_fila(tmp_path, **cambios)
    monkeypatch.setitem(arr.REGISTRO, nombre, h)
    return h


def test_si_ya_responde_no_hace_nada_ni_pregunta(tmp_path, monkeypatch):
    fila(tmp_path, monkeypatch)
    mundo = MundoFalso()
    brain, engine = montar(tmp_path, monkeypatch, mundo, http=lambda r: (200, "[]"))
    preguntas = []
    a = arr.asegurar(brain, "artex", engine, con_si(preguntas))
    assert a.listo and a.ya_corria and not a.prendio_herramienta and mundo.comandos == [] and preguntas == []
    assert arr.cerrar(brain, [a], engine, con_si(preguntas)) == [] and preguntas == []        # no prendió nada: no apaga nada


def test_docker_apagado_pide_si_abre_levanta_espera_y_al_final_apaga_solo_lo_suyo(tmp_path, monkeypatch):
    fila(tmp_path, monkeypatch)
    mundo = MundoFalso(docker=False, fallan_salud=3)
    brain, engine = montar(tmp_path, monkeypatch, mundo, http=lambda r: (200, "[]"))
    preguntas = []
    a = arr.asegurar(brain, "artex", engine, con_si(preguntas))
    assert a.listo and a.prendio_docker and a.prendio_herramienta and mundo.abierto == 1
    ficha = [x[0] for x in mundo.comandos]
    assert ficha == [["docker", "compose", "-f", "docker-compose.yml", "-f", "docker-compose.desktop.yml", "up", "-d"]]
    assert mundo.comandos[0][1].endswith("artex-src") and mundo.esperas >= 1
    assert [p for p, _ in preguntas].__len__() == 2         # un «sí» para abrir Docker y otro para el up
    antes = len(preguntas)
    cierre = arr.cerrar(brain, [a], engine, con_si(preguntas))
    assert len(preguntas) == antes + 2 and any("lo apagué" in x for x in cierre) and any("Docker Desktop: lo cerré" in x for x in cierre)
    assert mundo.comandos[-2][0][-1] == "stop" and mundo.comandos[-1][0] == ["docker", "desktop", "stop"]


def test_responde_vacio_tras_el_up_hace_un_restart_con_si(tmp_path, monkeypatch):
    fila(tmp_path, monkeypatch)
    mundo = MundoFalso(nunca=True)
    brain, engine = montar(tmp_path, monkeypatch, mundo, http=lambda r: (200, "[]"))
    preguntas = []
    a = arr.asegurar(brain, "artex", engine, con_si(preguntas))
    verbos = [c[0][-1] if c[0][-1] != "-d" else "up" for c in mundo.comandos]
    assert verbos == ["up", "restart"] and a.listo and len(preguntas) == 2
    assert mundo.esperas >= arr.TOPE_SALUD_S // arr.PASO_S              # esperó el tope completo antes del restart


def test_no_responde_ni_con_restart_avisa_y_no_revienta(tmp_path, monkeypatch):
    fila(tmp_path, monkeypatch)
    mundo = MundoFalso(nunca=True, restart_cura=False)
    brain, engine = montar(tmp_path, monkeypatch, mundo, http=lambda r: (200, "[]"))
    a = arr.asegurar(brain, "artex", engine, con_si([]))
    assert not a.listo and any("ni tras el restart" in x for x in a.avisos)


def test_sin_tu_si_no_ejecuta_nada(tmp_path, monkeypatch):
    fila(tmp_path, monkeypatch)
    mundo = MundoFalso(docker=False, nunca=True)
    brain, engine = montar(tmp_path, monkeypatch, mundo)
    a = arr.asegurar(brain, "artex", engine, lambda p, d: ("no", ""))
    assert not a.listo and mundo.comandos == [] and mundo.abierto == 0 and a.avisos


def test_al_cerrar_si_dices_no_lo_deja_prendido(tmp_path, monkeypatch):
    fila(tmp_path, monkeypatch)
    mundo = MundoFalso(fallan_salud=1)
    brain, engine = montar(tmp_path, monkeypatch, mundo, http=lambda r: (200, "[]"))
    a = arr.asegurar(brain, "artex", engine, con_si([]))
    n = len(mundo.comandos)
    cierre = arr.cerrar(brain, [a], engine, lambda p, d: ("no", ""))
    assert len(mundo.comandos) == n and any("lo dejo prendido" in x for x in cierre)


def test_token_401_pide_usuario_y_clave_ocultos_lo_deja_solo_en_memoria_y_lo_borra(tmp_path, monkeypatch):
    fila(tmp_path, monkeypatch)
    import os
    estado = {"tiene": False}
    def http(ruta):
        return (200, "[]") if os.environ.get(arr.VARIABLE_TOKEN) == TOKEN else (401, "")
    mundo = MundoFalso()
    brain, engine = montar(tmp_path, monkeypatch, mundo, http=http, secretos=[USUARIO, CLAVE])
    preguntas = []
    a = arr.asegurar(brain, "artex", engine, con_si(preguntas))
    assert a.listo and a.token_puesto and os.environ[arr.VARIABLE_TOKEN] == TOKEN
    assert mundo.logins == [("http://127.0.0.1:8787", "/api/auth/login", USUARIO, CLAVE)]          # un solo intento, a 127.0.0.1
    # nada de la clave ni del token en lo que se muestra, se pregunta o se anota
    visible = json.dumps([a.avisos, a.notas, preguntas], ensure_ascii=False)
    archivos = "".join(p.read_text(encoding="utf-8", errors="replace") for p in tmp_path.rglob("*") if p.is_file() and p.suffix in (".jsonl", ".json", ".md", ".log"))
    for secreto in (CLAVE, TOKEN, "TOKENDELLOGIN123"):
        assert secreto not in visible and secreto not in archivos
    # los procesos hijos (docker) no heredan el token
    assert all(arr.VARIABLE_TOKEN not in env for _, _, env in mundo.comandos)
    arr.cerrar(brain, [a], engine, con_si([]))
    assert arr.VARIABLE_TOKEN not in os.environ


def test_sin_terminal_o_login_fallido_sigue_sin_token_y_lo_dice(tmp_path, monkeypatch):
    fila(tmp_path, monkeypatch)
    import os
    brain, engine = montar(tmp_path, monkeypatch, MundoFalso(), http=lambda r: (401, ""), secretos=[])
    a = arr.asegurar(brain, "artex", engine, con_si([]))
    assert a.listo and not a.token_puesto and any("sin terminal" in x for x in a.avisos) and arr.VARIABLE_TOKEN not in os.environ
    brain, engine = montar(tmp_path, monkeypatch, MundoFalso(login=(429, None)), http=lambda r: (401, ""), secretos=[USUARIO, CLAVE])
    a = arr.asegurar(brain, "artex", engine, con_si([]))
    assert not a.token_puesto and any("demasiados intentos" in x for x in a.avisos) and CLAVE not in json.dumps(a.avisos)


def test_un_token_que_la_api_rechaza_se_quita_y_se_respeta_el_que_habia(tmp_path, monkeypatch):
    fila(tmp_path, monkeypatch)
    import os
    brain, engine = montar(tmp_path, monkeypatch, MundoFalso(), http=lambda r: (401, ""), secretos=[USUARIO, CLAVE])
    monkeypatch.setenv(arr.VARIABLE_TOKEN, "viejo.token.mio")
    a = arr.asegurar(brain, "artex", engine, con_si([]))
    assert not a.token_puesto and os.environ[arr.VARIABLE_TOKEN] == "viejo.token.mio" and any("tampoco fue aceptado" in x for x in a.avisos)


def test_una_fila_mala_no_arranca_nada(tmp_path, monkeypatch):
    for malo in ({"carpeta": "C:/Windows/System32"}, {"salud": "http://example.com:8787/api/health"}, {"archivos": ("../x.yml",)},
                 {"archivos": ("a.yml; calc",)}, {"login": "http://evil/x"}):
        fila(tmp_path, monkeypatch, **malo)
        mundo = MundoFalso(nunca=True)
        brain, engine = montar(tmp_path, monkeypatch, mundo)
        a = arr.asegurar(brain, "artex", engine, con_si([]))
        assert not a.listo and mundo.comandos == [] and any("no vale" in x for x in a.avisos), malo


def test_simulado_por_defecto_no_toca_nada(tmp_path, monkeypatch):
    fila(tmp_path, monkeypatch)
    mundo = MundoFalso(nunca=True)
    brain, engine = montar(tmp_path, monkeypatch, mundo, real=False)
    a = arr.asegurar(brain, "artex", engine, con_si([]))
    assert not a.listo and mundo.comandos == [] and mundo.abierto == 0


def test_sumar_otra_herramienta_es_una_fila_del_registro(tmp_path, monkeypatch):
    fila(tmp_path, monkeypatch, nombre="shannon", carpeta=str(tmp_path / "lab" / "shannon"), archivos=("compose.yml",),
         contenedor="shannon-1", salud="http://127.0.0.1:9100/health", login="")
    monkeypatch.setitem(arr.REGISTRO, "shannon", arr.Herramienta("shannon", str(tmp_path / "lab" / "shannon"), ("compose.yml",), "shannon-1",
                                                                   "http://127.0.0.1:9100/health"))
    mundo = MundoFalso(fallan_salud=1)
    brain, engine = montar(tmp_path, monkeypatch, mundo)
    a = arr.asegurar(brain, "shannon", engine, con_si([]))
    assert a.listo and mundo.comandos[0][0] == ["docker", "compose", "-f", "compose.yml", "up", "-d"]


def test_shannon_no_viene_conectado_de_fabrica():
    assert set(arr.REGISTRO) == {"artex", "camelot"}
    assert "shannon" in arr.DESHABILITADAS


def test_shannon_esta_deshabilitada_y_dice_que_falta(tmp_path, monkeypatch):
    mundo = MundoFalso()
    brain, engine = montar(tmp_path, monkeypatch, mundo)
    preguntas = []
    a = arr.asegurar(brain, "shannon", engine, con_si(preguntas))
    assert not a.listo and mundo.comandos == [] and preguntas == []
    assert any("deshabilitada" in x and "falta" in x and "mirror de solo lectura" in x for x in a.avisos)


def test_la_fila_de_camelot_es_valida_y_sin_puertos():
    h = arr.REGISTRO["camelot"]
    assert arr.invalida(h, Path("C:/lab")) == ""
    assert h.archivos == ("compose.yml",) and h.red == "camelot_lab" and h.servicio == "app" and h.salud == ""
    assert arr.argv_compose(h, "ps", h.servicio) == ["docker", "compose", "-f", "compose.yml", "ps", "-q", "--status", "running", "app"]


def test_una_fila_sin_puertos_no_acepta_red_del_host_ni_salud_url(tmp_path):
    base = arr.REGISTRO["camelot"]
    for cambios in ({"red": "host"}, {"red": ""}, {"salud": "http://127.0.0.1:80/x"}, {"servicio": "a b"}):
        h = arr.Herramienta(**{**base.__dict__, "carpeta": str(tmp_path / "lab" / "camelot"), **cambios})
        assert arr.invalida(h, tmp_path / "lab")


def test_camelot_se_prende_con_su_compose_y_su_salud_es_el_contenedor_app(tmp_path, monkeypatch):
    base = arr.REGISTRO["camelot"]
    monkeypatch.setitem(arr.REGISTRO, "camelot", arr.Herramienta(**{**base.__dict__, "carpeta": str(tmp_path / "lab" / "camelot")}))
    mundo = MundoFalso(fallan_salud=2)
    brain, engine = montar(tmp_path, monkeypatch, mundo)
    preguntas = []
    a = arr.asegurar(brain, "camelot", engine, con_si(preguntas))
    assert a.listo and a.prendio_herramienta and not a.token_puesto and mundo.logins == []
    assert mundo.comandos[0][0] == ["docker", "compose", "-f", "compose.yml", "up", "-d"] and mundo.esperas >= 1
    antes = len(preguntas)
    cierre = arr.cerrar(brain, [a], engine, con_si(preguntas))
    assert len(preguntas) == antes + 1 and any("lo apagué" in x for x in cierre) and mundo.comandos[-1][0][-1] == "stop"


def test_camelot_ya_arriba_no_se_toca_ni_se_apaga(tmp_path, monkeypatch):
    base = arr.REGISTRO["camelot"]
    monkeypatch.setitem(arr.REGISTRO, "camelot", arr.Herramienta(**{**base.__dict__, "carpeta": str(tmp_path / "lab" / "camelot")}))
    mundo = MundoFalso()
    brain, engine = montar(tmp_path, monkeypatch, mundo)
    a = arr.asegurar(brain, "camelot", engine, con_si([]))
    assert a.listo and a.ya_corria and mundo.comandos == [] and arr.cerrar(brain, [a], engine, con_si([])) == []


def test_las_carpetas_del_registro_cuentan_como_permitidas_solo_con_la_bandera_y_nada_mas():
    from core.laboratorio import reporte

    camelot, artex = Path("C:/lab/camelot").resolve(), Path("C:/lab/artex-src").resolve()
    con = reporte.repos_permitidos({"asia_2_x": True})
    assert camelot in con and artex in con and Path("C:/Asia").resolve() in con
    assert Path("C:/lab").resolve() not in con and Path("C:/lab/otra").resolve() not in con and Path("C:/lab/camelot/src").resolve() not in con
    sin = reporte.repos_permitidos({"asia_2_x": False})
    assert camelot not in sin and artex not in sin


def test_una_fila_invalida_no_suma_su_carpeta(monkeypatch):
    from core.laboratorio import reporte

    base = arr.REGISTRO["camelot"]
    monkeypatch.setitem(arr.REGISTRO, "mala", arr.Herramienta(**{**base.__dict__, "nombre": "mala", "carpeta": "C:/Users/x/robo"}))
    assert Path("C:/Users/x/robo").resolve() not in reporte.repos_permitidos({"asia_2_x": True})


# ------------------------------------------------------------------ dentro de /laboratorio revisar

def test_revisar_con_artex_caido_lo_prende_sigue_y_al_final_pregunta_si_lo_apaga(tmp_path, monkeypatch):
    from test_lab_revisar import codigo, correr, montar as montar_rev
    fila(tmp_path, monkeypatch)
    mundo = MundoFalso(fallan_salud=2)
    brain, engine = montar_rev(tmp_path, monkeypatch)
    brain.mundo_arrancador = mundo
    brain.raiz_lab_artex = tmp_path / "lab"
    codigo(tmp_path)
    preguntas = []
    texto = correr(brain, tmp_path, ask=con_si(preguntas))
    assert "Cierre:" in texto and "lo apagué" in texto
    assert [c[0][-1] for c in mundo.comandos] == ["-d", "stop"]
    md = next((tmp_path / "informes").glob("revision-*.md")).read_text(encoding="utf-8")
    assert "Arranque: Asia levantó artex" in md


def test_revisar_aunque_algo_reviente_borra_el_token_que_puso(tmp_path, monkeypatch):
    import os
    from test_lab_revisar import codigo, correr, montar as montar_rev
    fila(tmp_path, monkeypatch)
    brain, engine = montar_rev(tmp_path, monkeypatch)
    monkeypatch.delenv(arr.VARIABLE_TOKEN)
    brain.mundo_arrancador = MundoFalso()
    brain.raiz_lab_artex = tmp_path / "lab"
    brain.http_auditor = lambda ruta: (200, "[]") if os.environ.get(arr.VARIABLE_TOKEN) == TOKEN else (401, "")
    brain.pedir_secreto_arrancador = iter([USUARIO, CLAVE]).__next__
    codigo(tmp_path)
    def revienta(*a, **k):
        raise RuntimeError("boom")
    monkeypatch.setattr(revisar.auditor, "analizar_artex", revienta)
    try:
        correr(brain, tmp_path, ask=con_si([]))
    except RuntimeError:
        pass
    assert arr.VARIABLE_TOKEN not in os.environ


def test_la_ip_de_publicacion_se_fuerza_a_loopback_en_up_restart_y_stop(tmp_path, monkeypatch):
    fila(tmp_path, monkeypatch, bind_env="ARTEX_BIND_ADDR")
    mundo = MundoFalso(nunca=True)
    brain, engine = montar(tmp_path, monkeypatch, mundo)
    monkeypatch.setenv("ARTEX_BIND_ADDR", "0.0.0.0")
    a = arr.asegurar(brain, "artex", engine, con_si([]))
    arr.cerrar(brain, [a], engine, con_si([]))
    assert len(mundo.comandos) >= 3 and all(env.get("ARTEX_BIND_ADDR") == "127.0.0.1" for _, _, env in mundo.comandos)
    assert all(env.get("ARTEX_BIND_ADDR") == "127.0.0.1" for env in mundo.sondeos)


def test_si_el_contenedor_ya_corria_aunque_no_respondiera_no_se_ofrece_apagarlo(tmp_path, monkeypatch):
    fila(tmp_path, monkeypatch)
    mundo = MundoFalso(fallan_salud=2, ya_arriba=True)
    brain, engine = montar(tmp_path, monkeypatch, mundo, http=lambda r: (200, "[]"))
    a = arr.asegurar(brain, "artex", engine, con_si([]))
    assert a.listo and not a.prendio_herramienta
    n = len(mundo.comandos)
    assert arr.cerrar(brain, [a], engine, con_si([])) == [] and len(mundo.comandos) == n


def test_si_docker_desktop_ya_estaba_abierto_no_lo_abre_ni_lo_cierra(tmp_path, monkeypatch):
    fila(tmp_path, monkeypatch)
    mundo = MundoFalso(docker=False, desktop_abierto=True, fallan_salud=1)
    brain, engine = montar(tmp_path, monkeypatch, mundo, http=lambda r: (200, "[]"))
    mundo.docker_responde = lambda: mundo.esperas >= 1
    a = arr.asegurar(brain, "artex", engine, con_si([]))
    assert a.listo and mundo.abierto == 0 and not a.prendio_docker
    assert not any(c[0][:2] == ["docker", "desktop"] for c in mundo.comandos)


def test_una_excepcion_rara_a_mitad_igual_se_registra_y_cerrar_borra_el_token(tmp_path, monkeypatch):
    import os
    fila(tmp_path, monkeypatch)
    mundo = MundoFalso()
    llamadas = []
    def http(ruta):
        llamadas.append(ruta)
        if os.environ.get(arr.VARIABLE_TOKEN) == TOKEN:
            raise KeyboardInterrupt()                      # Ctrl+C justo tras poner el token
        return 401, ""
    brain, engine = montar(tmp_path, monkeypatch, mundo, http=http, secretos=[USUARIO, CLAVE])
    arranques = []
    try:
        arr.asegurar(brain, "artex", engine, con_si([]), arranques)
    except KeyboardInterrupt:
        pass
    assert len(arranques) == 1 and arranques[0].token_puesto and TOKEN == os.environ[arr.VARIABLE_TOKEN]
    arr.cerrar(brain, arranques, engine, con_si([]))
    assert arr.VARIABLE_TOKEN not in os.environ


def test_el_token_que_ya_tenias_se_te_devuelve_al_cerrar(tmp_path, monkeypatch):
    import os
    fila(tmp_path, monkeypatch)
    brain, engine = montar(tmp_path, monkeypatch, MundoFalso(), http=lambda r: (200, "[]") if os.environ.get(arr.VARIABLE_TOKEN) == TOKEN else (401, ""),
                           secretos=[USUARIO, CLAVE])
    monkeypatch.setenv(arr.VARIABLE_TOKEN, "caducado.token.mio")
    a = arr.asegurar(brain, "artex", engine, con_si([]))
    assert a.token_puesto and os.environ[arr.VARIABLE_TOKEN] == TOKEN
    arr.cerrar(brain, [a], engine, con_si([]))
    assert os.environ[arr.VARIABLE_TOKEN] == "caducado.token.mio"


def test_el_error_de_docker_no_lleva_su_stderr_al_aviso(tmp_path, monkeypatch):
    fila(tmp_path, monkeypatch)
    mundo = MundoFalso(nunca=True)
    mundo.correr_orig = mundo.correr
    mundo.correr = lambda argv, cwd, env, t: (1, "", r"error en C:\Users\Rodolfo Quispe\.docker\x") if argv[-1] == "-d" else mundo.correr_orig(argv, cwd, env, t)
    brain, engine = montar(tmp_path, monkeypatch, mundo)
    a = arr.asegurar(brain, "artex", engine, con_si([]))
    assert any("falló (código 1)" in x for x in a.avisos) and "Rodolfo" not in json.dumps(a.avisos)


def test_la_fila_no_acepta_localhost_ni_puerto_imposible_ni_enlaces(tmp_path, monkeypatch):
    for malo in ({"salud": "http://localhost:8787/api/health"}, {"salud": "http://127.0.0.1:99999/x"}):
        h = con_fila(tmp_path, **malo)
        assert arr.invalida(h, tmp_path / "lab"), malo


# ------------------------------------------------------------------ dónde está Docker Desktop

def _exe(carpeta):
    carpeta.mkdir(parents=True, exist_ok=True)
    f = carpeta / "Docker Desktop.exe"
    f.write_text("x")
    return str(f)


def _ubicar(**kw):
    kw.setdefault("entorno", {})
    kw.setdefault("registro", lambda: [])
    kw.setdefault("cual", lambda _: None)
    return arr.ubicar_docker_desktop(**kw)


def test_ubicar_docker_desktop_en_el_orden_pedido(tmp_path):
    fijo = _exe(tmp_path / "fijo")
    reg = _exe(tmp_path / "reg")
    pf = _exe(tmp_path / "pf" / "Docker" / "Docker")
    local = _exe(tmp_path / "local" / "Programs" / "DockerDesktop")
    entorno = {"ProgramFiles": str(tmp_path / "pf"), "LOCALAPPDATA": str(tmp_path / "local")}
    assert _ubicar(fijada=fijo, entorno=entorno, registro=lambda: [str(tmp_path / "reg")]) == fijo
    assert _ubicar(entorno=entorno, registro=lambda: [str(tmp_path / "reg")]) == reg
    assert _ubicar(entorno=entorno) == pf
    assert _ubicar(entorno={"LOCALAPPDATA": str(tmp_path / "local")}) == local


def test_ubicar_docker_desktop_deduce_de_docker_en_el_path_subiendo_de_resources_bin(tmp_path):
    raiz = tmp_path / "Apps" / "DockerDesktop"
    exe = _exe(raiz)
    (raiz / "resources" / "bin").mkdir(parents=True)
    assert _ubicar(cual=lambda _: str(raiz / "resources" / "bin" / "docker.exe")) == exe


def test_ubicar_docker_desktop_solo_acepta_un_archivo_llamado_docker_desktop_exe(tmp_path):
    otro = tmp_path / "malo.exe"
    otro.write_text("x")
    assert _ubicar(fijada=str(otro)) == ""
    assert _ubicar(fijada="Docker Desktop.exe") == ""           # relativa: no vale
    assert _ubicar(fijada=str(tmp_path / "no-existe" / "Docker Desktop.exe")) == ""


def test_sin_programa_prueba_docker_desktop_start_y_lo_dice_en_el_permiso(tmp_path, monkeypatch):
    fila(tmp_path, monkeypatch)

    class SinExe(MundoFalso):
        exe = ""

        def correr(self, argv, cwd, env, tope):
            if argv[:3] == ["docker", "desktop", "start"]:
                self.comandos.append((argv, cwd, env))
                self.docker = True
                return 0, "", ""
            return super().correr(argv, cwd, env, tope)
    mundo = SinExe(docker=False, fallan_salud=2)
    mundo.abrir_docker_desktop = lambda exe="": arr.Mundo.abrir_docker_desktop(mundo, exe)
    brain, engine = montar(tmp_path, monkeypatch, mundo, http=lambda r: (200, "[]"))
    preguntas = []
    a = arr.asegurar(brain, "artex", engine, con_si(preguntas))
    assert a.listo and a.prendio_docker
    assert any(c[0] == ["docker", "desktop", "start"] for c in mundo.comandos)
    assert any("docker desktop start" in str(p) for p in preguntas)


def test_la_ruta_fijada_en_settings_llega_al_buscador_y_a_la_pregunta(tmp_path, monkeypatch):
    fila(tmp_path, monkeypatch)
    mundo = MundoFalso(docker=False, fallan_salud=2)
    mundo.exe = "C:/mia/Docker Desktop.exe"
    brain, engine = montar(tmp_path, monkeypatch, mundo, http=lambda r: (200, "[]"))
    brain.settings["laboratorio_artex_2x"]["docker_desktop"] = "C:/mia/Docker Desktop.exe"
    preguntas = []
    arr.asegurar(brain, "artex", engine, con_si(preguntas))
    assert mundo.fijada == "C:/mia/Docker Desktop.exe" and mundo.abrio_con == "C:/mia/Docker Desktop.exe"
    assert any("C:/mia/Docker Desktop.exe" in str(p) for p in preguntas)


def test_si_no_se_pudo_abrir_el_aviso_dice_como_fijar_la_ruta(tmp_path, monkeypatch):
    fila(tmp_path, monkeypatch)
    mundo = MundoFalso(docker=False, fallan_salud=2)
    mundo.abrir_docker_desktop = lambda exe="": False
    brain, engine = montar(tmp_path, monkeypatch, mundo, http=lambda r: (200, "[]"))
    a = arr.asegurar(brain, "artex", engine, con_si([]))
    assert not a.listo and any("docker_desktop" in x for x in a.avisos)


# ------------------------------------------------------------------ si no arranca, se detiene (no consulta la API ni repite el aviso)

def test_si_docker_no_arranca_no_consulta_la_api_y_lo_dice_una_sola_vez(tmp_path, monkeypatch):
    from test_lab_revisar import codigo, correr, montar as montar_rev
    fila(tmp_path, monkeypatch)
    mundo = MundoFalso(docker=False, nunca=True)
    mundo.abrir_docker_desktop = lambda exe="": False
    llamadas = []
    brain, engine = montar_rev(tmp_path, monkeypatch, api=lambda ruta: llamadas.append(ruta) or (200, "[]"))
    brain.mundo_arrancador = mundo
    brain.raiz_lab_artex = tmp_path / "lab"
    codigo(tmp_path)
    texto = correr(brain, tmp_path, ask=con_si([]))
    assert llamadas == []                                           # no tocó la API de ARTEX
    assert "no pude abrir Docker Desktop" in texto and texto.count("no pude abrir Docker Desktop") == 1
    assert "¿está encendida" not in texto and "ARTEX avisó" not in texto
    assert "VEREDICTO ÚNICO: PARCIAL" in texto
    md = next((tmp_path / "informes").glob("revision-*.md")).read_text(encoding="utf-8")
    assert md.count("no pude abrir Docker Desktop") == 1 and "no se consultó" in md


def test_si_compose_up_falla_tampoco_consulta_la_api(tmp_path, monkeypatch):
    from test_lab_revisar import codigo, correr, montar as montar_rev
    fila(tmp_path, monkeypatch)

    class UpFalla(MundoFalso):
        def correr(self, argv, cwd, env, tope):
            if argv[-2:] == ["up", "-d"]:
                self.comandos.append((argv, cwd, env))
                return 1, "", "x"
            return super().correr(argv, cwd, env, tope)
    llamadas = []
    brain, engine = montar_rev(tmp_path, monkeypatch, api=lambda ruta: llamadas.append(ruta) or (200, "[]"))
    brain.mundo_arrancador = UpFalla(nunca=True)
    brain.raiz_lab_artex = tmp_path / "lab"
    codigo(tmp_path)
    texto = correr(brain, tmp_path, ask=con_si([]))
    assert llamadas == [] and "falló (código 1)" in texto and "¿está encendida" not in texto


def test_ubicar_rechaza_rutas_de_red_y_la_ficha_del_permiso_lleva_la_ruta(tmp_path, monkeypatch):
    assert not arr._es_exe_desktop("\\\\servidor\\share\\Docker Desktop.exe")
    fila(tmp_path, monkeypatch)
    mundo = MundoFalso(docker=False, fallan_salud=2)
    brain, engine = montar(tmp_path, monkeypatch, mundo, http=lambda r: (200, "[]"))
    visto = []
    from core.x2.lab import arrancador
    original = arrancador._permiso
    monkeypatch.setattr(arrancador, "_permiso", lambda b, e, a, ficha, *r, **k: visto.append(ficha) or original(b, e, a, ficha, *r, **k))
    arr.asegurar(brain, "artex", engine, con_si([]))
    assert any("C:/Docker/Docker Desktop.exe" in f for f in visto)


def test_camelot_no_se_levanta_si_su_compose_publica_puertos_o_tiene_red_abierta(tmp_path, monkeypatch):
    base = arr.REGISTRO["camelot"]
    monkeypatch.setitem(arr.REGISTRO, "camelot", arr.Herramienta(**{**base.__dict__, "carpeta": str(tmp_path / "lab" / "camelot")}))
    for config in ({"services": {"app": {"networks": {"lab": None}, "ports": ["8080:8080"]}}, "networks": {"lab": {"internal": True}}},
                   {"services": {"app": {"networks": {"lab": None}}}, "networks": {"lab": {}}},
                   {"services": {"app": {"network_mode": "host"}}, "networks": {"lab": {"internal": True}}}):
        mundo = MundoFalso(fallan_salud=2)
        mundo.config = config
        brain, engine = montar(tmp_path, monkeypatch, mundo)
        a = arr.asegurar(brain, "camelot", engine, con_si([]))
        assert not a.listo and mundo.comandos == [] and any("no lo levanto" in x for x in a.avisos)

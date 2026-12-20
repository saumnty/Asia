"""Arrancador del laboratorio (punto 2): prende ARTEX con tu «sí» en cada acción, saca el token sin dejarlo en disco ni logs y
ofrece apagar solo lo que Asia prendió. Todo con un mundo falso: nunca toca Docker, la red ni Settings reales."""
import json

from core.x2.lab import arrancador as arr, revisar
from test_lab_auditor_datos import cerebro
from test_lab_auditor_delegado import con_si

TOKEN = "eyJhbGciOiJIUzI1NiJ9.TOKENDELLOGIN123.firmafirma99"
USUARIO, CLAVE = "ARTEX", "clave-secretisima-77"


class MundoFalso:
    """Lo que ve el arrancador. `sanos` = cuántas sondas de salud fallan antes de responder (None = nunca)."""

    def __init__(self, docker=True, fallan_salud=0, nunca=False, login=(200, TOKEN), restart_cura=True):
        self.docker, self.fallan, self.nunca, self.login_resp, self.restart_cura = docker, fallan_salud, nunca, login, restart_cura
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

    def abrir_docker_desktop(self):
        self.abierto += 1
        self.docker = True
        return True

    def correr(self, argv, cwd, env, timeout):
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
    assert set(arr.REGISTRO) == {"artex"}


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

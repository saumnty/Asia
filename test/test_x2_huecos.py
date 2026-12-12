"""2.x: huecos de Vigía, Dispositivos y Avisos: archivos rotos, topes y mensajes claros. Todo en carpetas temporales."""
import json
from types import SimpleNamespace

from core.permissions import PermissionEngine
from core.x2 import avisos, cableado, dispositivos, vigia

ON = {"asia_2_x": True}
PUBLICA = lambda host: ["93.184.216.34"]


def motor(tmp_path):
    return PermissionEngine(folders=[tmp_path])


def si(p, d):
    return "sí", "texto"


def hacer_vigia(tmp_path, ask=si):
    return vigia.Vigia(ON, motor(tmp_path), ask, lambda args, cwd: "", tmp_path / "vigia", tmp_path / "lista.json",
                       lector_url=lambda ruta: "https://github.com/ejemplo/repo", resolver=PUBLICA)


def test_lista_de_repos_rota_se_aparta_y_el_alta_no_la_pisa(tmp_path):
    lista = tmp_path / "lista.json"
    lista.write_text("{roto", encoding="utf-8")
    vigilante = hacer_vigia(tmp_path)
    hecho = vigilante.alta("demo", tmp_path)

    assert not hecho["ok"] and "estaba roto" in hecho["motivo"]
    assert (tmp_path / "lista.json.roto").read_text(encoding="utf-8") == "{roto"
    assert vigilante.alta("demo", tmp_path)["ok"]


def test_entradas_no_validas_de_la_lista_se_saltan_con_aviso(tmp_path):
    (tmp_path / "lista.json").write_text(json.dumps({"bien": {"url": "https://x.test/r"}, "mal": 5, "sin": {},
                                                     "../x": {"url": "https://x.test/r"}}), encoding="utf-8")
    vigilante = hacer_vigia(tmp_path)

    assert list(vigilante.repos()) == ["bien"]
    assert "salté 3" in vigilante.error
    assert vigilante.revisar("sin") == {"ok": False, "motivo": "no está en la lista"}


def test_tope_de_repos_vigilados(tmp_path):
    datos = {f"r{i}": {"url": "https://x.test/r"} for i in range(vigia.MAX_REPOS)}
    (tmp_path / "lista.json").write_text(json.dumps(datos), encoding="utf-8")
    hecho = hacer_vigia(tmp_path).alta("uno-mas", tmp_path)

    assert not hecho["ok"] and str(vigia.MAX_REPOS) in hecho["motivo"]


def test_demasiados_archivos_cambiados_deja_el_resumen_como_desconocido(tmp_path, monkeypatch):
    monkeypatch.setattr(vigia, "MAX_ARCHIVOS", 2)
    (tmp_path / "lista.json").write_text(json.dumps({"demo": {"url": "https://github.com/e/r"}}), encoding="utf-8")
    vigilante = hacer_vigia(tmp_path)
    vigilante.git.git = lambda args, cwd: "1\t0\ta\n1\t0\tb\n1\t0\tc\n" if "--numstat" in args else ""
    (tmp_path / "vigia" / "demo.git").mkdir(parents=True)
    resumen = vigilante.revisar("demo")

    assert resumen.estado == "desconocido" and len(resumen.archivos) == 2


def test_avisos_con_un_vigia_invalido_sigue_enseñando_los_demas(tmp_path):
    ruta = tmp_path / "avisos.json"
    bueno = avisos.Vigia("1", "batallas de freestyle").a_dict()
    ruta.write_text(json.dumps({"vigias": [bueno, {"id": "x"}]}), encoding="utf-8")
    duet = avisos.Duet(ON, motor(tmp_path), ruta=ruta, bitacora=tmp_path / "log.jsonl")
    salida = avisos.comando_avisos(SimpleNamespace(settings=ON), "listar", duet.engine, None, duet=duet)

    assert "vigía inválido" in salida and "batallas de freestyle" in salida
    ruta.write_text(json.dumps({"vigias": [bueno]}), encoding="utf-8")
    assert duet.listar() and duet.almacen.error == ""


def test_un_fallo_de_disco_en_un_comando_de_2x_sale_como_mensaje_sin_ruta(tmp_path):
    def revienta(engine, ask):
        raise PermissionError("C:/secreto/ruta")

    brain = SimpleNamespace(sesion_permisos=lambda: SimpleNamespace(motor=lambda: motor(tmp_path)),
                            correr_con_permisos=lambda nombre, fn: fn(None))
    salida = cableado._con_motor(brain, "avisos", revienta)

    assert "/avisos" in salida and "PermissionError" in salida and "secreto" not in salida


def listar(tmp_path, arp="", mdns=""):
    carpeta = tmp_path / "simulado"
    carpeta.mkdir(exist_ok=True)
    (carpeta / "arp.txt").write_text(arp, encoding="utf-8")
    (carpeta / "mdns.json").write_text(mdns, encoding="utf-8")
    return dispositivos.comando_dispositivos(
        SimpleNamespace(settings=ON), "listar", motor(tmp_path), None, fuente=dispositivos.FuenteSimulada(carpeta),
        autorizados=dispositivos.Autorizados(tmp_path / "aut.json"), bitacora=tmp_path / "log.jsonl")


def test_datos_sin_ningun_aparato_valido_no_dice_que_faltan(tmp_path):
    salida = listar(tmp_path, arp="basura\n")

    assert "ningún aparato válido" in salida and "No hay datos simulados" not in salida


def test_mdns_roto_se_explica_en_vez_de_contarlo_como_descartado(tmp_path):
    salida = listar(tmp_path, arp="  192.168.1.20   b8-27-eb-00-00-01   dinámico\n", mdns="[{")

    assert "192.168.1.20" in salida and "no es una lista JSON válida" in salida and "descartados" not in salida

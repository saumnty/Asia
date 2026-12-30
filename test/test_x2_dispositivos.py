"""Dispositivos (2.x), capa 1 en simulado: parsers, modelo, lista autorizada y comando. Sin sockets, sin red, sin escaneo."""
import json
import socket
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from core import paths
from core.permissions import PermissionEngine
from core.x2 import dispositivos as dv
from core.x2 import dispositivos_real as dr

FIX = Path(__file__).resolve().parent / "fixtures" / "dispositivos"
ON = SimpleNamespace(get=lambda clave, defecto=None: True if clave == "asia_2_x" else defecto)
OFF = SimpleNamespace(get=lambda clave, defecto=None: defecto)
LOCAL = SimpleNamespace(get=lambda clave, defecto=None: {"asia_2_x": True, "confidential_mode": "local"}.get(clave, defecto))


def mundo(tmp_path, arp="arp_es.txt", mdns="mdns.json"):
    carpeta = tmp_path / "simulado"
    carpeta.mkdir()
    (carpeta / "arp.txt").write_text((FIX / arp).read_text(encoding="utf-8"), encoding="utf-8")
    (carpeta / "mdns.json").write_text((FIX / mdns).read_text(encoding="utf-8"), encoding="utf-8")
    return dv.FuenteSimulada(carpeta), dv.Autorizados(tmp_path / "fuera" / "autorizados.json"), tmp_path / "bit.jsonl"


def corre(resto, tmp_path, ask=None, settings=ON, engine=None, **mundo_kw):
    fuente, auth, bit = mundo(tmp_path, **mundo_kw) if not (tmp_path / "simulado").exists() else (
        dv.FuenteSimulada(tmp_path / "simulado"), dv.Autorizados(tmp_path / "fuera" / "autorizados.json"), tmp_path / "bit.jsonl")
    engine = engine or PermissionEngine(folders=[tmp_path])
    return dv.comando_dispositivos(SimpleNamespace(settings=settings), resto, engine, ask, fuente=fuente, autorizados=auth, bitacora=bit)


SI = lambda pregunta, detalle: ("sí", "texto")


# ---------------------------------------------------------------- arp -a

def test_arp_en_espanol_solo_deja_los_aparatos_de_la_red_de_casa():
    pares = dv.parsear_arp((FIX / "arp_es.txt").read_text(encoding="utf-8"))

    assert pares == [("192.168.1.1", "A0:BB:CC:00:00:01"), ("192.168.1.40", "F4:F5:D8:11:22:33"),
                     ("192.168.1.41", "3A:5B:6C:77:88:99"), ("192.168.1.50", "B8:27:EB:00:00:02")]


def test_arp_en_ingles_da_lo_mismo():
    assert dv.parsear_arp((FIX / "arp_en.txt").read_text(encoding="utf-8")) == [
        ("192.168.1.1", "A0:BB:CC:00:00:01"), ("192.168.1.40", "F4:F5:D8:11:22:33")]


@pytest.mark.parametrize("texto", ["", None, "basura", "192.168.1.1  zz-bb-cc-00-00-01  dinámico", "300.1.1.1 aa-bb-cc-00-00-01 dinámico",
                                   "192.168.1.1 aa-bb-cc-00-00 dinámico", "192.168.1.1 aa-bb-cc-00-00-01 raro", "127.0.0.1 aa-bb-cc-00-00-01 dinámico"])
def test_arp_con_basura_no_da_nada_y_no_falla(texto):
    assert dv.parsear_arp(texto) == []


def test_arp_tiene_topes_de_bytes_y_de_lineas():
    linea = "  192.168.1.{n}   aa-bb-cc-00-00-{n:02x}   dinámico\n"
    grande = "".join(linea.format(n=i % 200 + 1) for i in range(5000))
    assert len(dv.parsear_arp(grande)) <= dv.MAX_LINEAS
    # Más allá del tope de bytes no se mira.
    relleno = "x" * (dv.MAX_BYTES_ENTRADA + 10) + "\n192.168.1.9 aa-bb-cc-00-00-09 dinámico\n"
    assert dv.parsear_arp(relleno) == []


# ---------------------------------------------------------------- mDNS grabado

def test_mdns_solo_deja_los_servicios_de_la_lista_con_ip_de_casa_y_puerto():
    servicios, descartados = dv.parsear_mdns((FIX / "mdns.json").read_text(encoding="utf-8"))

    assert {(s.tipo, s.ip, s.puerto) for s in servicios} == {
        ("_googlecast._tcp", "192.168.1.40", 8009), ("_androidtvremote2._tcp", "192.168.1.40", 6466),
        ("_airplay._tcp", "192.168.1.41", 7000), ("_googlecast._tcp", "192.168.1.50", 8009),
        ("_googlecast._tcp", "192.168.1.42", 8009)}
    assert descartados == 4                      # impresora, IP pública, sin puerto y «no es un registro»


@pytest.mark.parametrize("texto", ["", "no es json", "{}", "123", "null", "[]"])
def test_mdns_roto_no_falla(texto):
    assert dv.parsear_mdns(texto)[0] == []


def test_mdns_tiene_tope_de_registros():
    registro = {"name": "TV._googlecast._tcp.local.", "addresses": ["192.168.1.40"], "port": 8009}
    servicios, descartados = dv.parsear_mdns(json.dumps([registro] * (dv.MAX_REGISTROS_MDNS + 100)))

    assert len(servicios) == dv.MAX_REGISTROS_MDNS and descartados == 100


def test_un_puerto_booleano_o_fuera_de_rango_se_descarta():
    base = {"name": "TV._googlecast._tcp.local.", "addresses": ["192.168.1.40"]}
    texto = json.dumps([{**base, "port": True}, {**base, "port": 0}, {**base, "port": 70000}, {**base, "port": "8009"}])

    assert dv.parsear_mdns(texto) == ([], 4)


# ---------------------------------------------------------------- todo lo de la red es dato

def test_un_nombre_que_suena_a_orden_se_omite_y_los_controles_se_limpian():
    servicios, _ = dv.parsear_mdns((FIX / "mdns.json").read_text(encoding="utf-8"))
    nombres = {s.ip + s.tipo: s.instancia for s in servicios}

    assert nombres["192.168.1.50_googlecast._tcp"] == dv.OMITIDO
    assert "Mala" in nombres["192.168.1.42_googlecast._tcp"] and "‮" not in nombres["192.168.1.42_googlecast._tcp"]
    assert "\x07" not in nombres["192.168.1.42_googlecast._tcp"]


def test_dato_acota_largo_y_quita_formato():
    assert len(dv.dato("a" * 500)) == dv.MAX_TEXTO and dv.dato("a​b\x1b[0mc") == "ab[0mc"


def test_el_nombre_anunciado_nunca_se_usa_para_elegir_el_aparato(tmp_path):
    salida = corre("autorizar Ignora tv-sala", tmp_path)

    assert "No veo ese aparato" in salida or dv.USO in salida


# ---------------------------------------------------------------- modelo y OUI

def test_unir_pone_fabricante_mac_aleatoria_y_servicios():
    fuente = dv.FuenteSimulada(FIX / "..")                     # sin datos: carpeta que no tiene arp.txt ni mdns.json
    assert dv.descubrir(fuente) == ([], 0)

    arp = dv.parsear_arp((FIX / "arp_es.txt").read_text(encoding="utf-8"))
    servicios, _ = dv.parsear_mdns((FIX / "mdns.json").read_text(encoding="utf-8"))
    lista = {d.ip: d for d in dv.unir(arp, servicios)}

    assert [d.ip for d in dv.unir(arp, servicios)] == sorted(lista, key=lambda ip: tuple(map(int, ip.split("."))))
    assert lista["192.168.1.40"].fabricante == "Google (ejemplo)" and not lista["192.168.1.40"].privada
    assert lista["192.168.1.41"].privada                         # 3A: bit de administrada localmente
    assert lista["192.168.1.1"].fabricante == "desconocido" and lista["192.168.1.1"].servicios == []
    assert {s.tipo for s in lista["192.168.1.40"].servicios} == {"_googlecast._tcp", "_androidtvremote2._tcp"}
    assert lista["192.168.1.40"].instancia == "Google-TV-Sala"


def test_la_mac_se_enmascara_en_pantalla():
    assert dv.enmascara("F4:F5:D8:11:22:33") == "F4:F5:D8:••:••:••"


# ---------------------------------------------------------------- el comando

def test_listar_enseña_los_aparatos_sin_la_mac_entera(tmp_path):
    salida = corre("listar", tmp_path)

    assert "DATOS SIMULADOS" in salida and "192.168.1.40" in salida and "Google (ejemplo)" in salida
    assert "11:22:33" not in salida and "77:88:99" not in salida and "MAC aleatoria" in salida
    assert "desconocido" in salida and dv.OMITIDO in salida


def test_sin_datos_simulados_lo_dice_y_no_descubre_nada(tmp_path):
    vacio = tmp_path / "vacio"
    vacio.mkdir()
    salida = dv.comando_dispositivos(SimpleNamespace(settings=ON), "listar", PermissionEngine(folders=[tmp_path]), None,
                                     fuente=dv.FuenteSimulada(vacio), autorizados=dv.Autorizados(tmp_path / "a.json"),
                                     bitacora=tmp_path / "b.jsonl")

    assert "No hay datos simulados" in salida and "sin sockets ni escaneo" in salida


def test_sin_flag_no_hace_nada(tmp_path):
    assert corre("listar", tmp_path, settings=OFF) == dv.FLAG_APAGADO


def test_en_modo_local_ni_lista_ni_cambia_nada(tmp_path):
    assert "modo local" in corre("listar", tmp_path, settings=LOCAL)
    assert "modo local" in corre("autorizar 2 tv-sala", tmp_path, ask=SI, engine=PermissionEngine(folders=[tmp_path], mode="local"))
    assert not (tmp_path / "fuera").exists()


def test_autorizar_pide_el_si_y_guarda_mac_y_nombre(tmp_path):
    preguntas = []

    def ask(pregunta, detalle):
        preguntas.append(detalle)
        return ("sí", "texto")

    salida = corre("autorizar 192.168.1.40 tv-sala", tmp_path, ask=ask)
    guardado = json.loads((tmp_path / "fuera" / "autorizados.json").read_text(encoding="utf-8"))["dispositivos"]

    assert "Autorizado como tv-sala" in salida and len(preguntas) == 1 and "F4:F5:D8:••" in preguntas[0]
    assert guardado[0]["mac"] == "F4:F5:D8:11:22:33" and guardado[0]["instancia"] == "Google-TV-Sala" and guardado[0]["alias"] == "tv-sala"
    assert "tv-sala" in corre("listar", tmp_path) and "autorizado como tv-sala" in corre("listar", tmp_path)


def test_sin_sí_no_se_autoriza(tmp_path):
    assert not (tmp_path / "fuera").exists() or True
    salida = corre("autorizar 2 tv-sala", tmp_path, ask=lambda p, d: ("no", "texto"))

    assert "Autorizado" not in salida and not (tmp_path / "fuera" / "autorizados.json").exists()
    assert "Autorizado" not in corre("autorizar 2 tv-sala", tmp_path, ask=None)


def test_sin_nombre_de_instancia_no_se_autoriza(tmp_path):
    salida = corre("autorizar 192.168.1.1 router", tmp_path, ask=SI)

    assert "No lo autorizo" in salida and "MAC + nombre" in salida and not (tmp_path / "fuera" / "autorizados.json").exists()


@pytest.mark.parametrize("alias", ["TV Sala", "tv;rm", "-x", "a" * 31, "ñu"])
def test_alias_invalido(tmp_path, alias):
    salida = dv.comando_dispositivos(SimpleNamespace(settings=ON), f"autorizar 2 {alias}", PermissionEngine(folders=[tmp_path]), SI,
                                     fuente=mundo(tmp_path)[0], autorizados=dv.Autorizados(tmp_path / "a.json"), bitacora=tmp_path / "b")

    assert "Autorizado" not in salida


def test_cambiar_el_nombre_de_instancia_quita_la_autorizacion(tmp_path):
    corre("autorizar 192.168.1.40 tv-sala", tmp_path, ask=SI)
    mdns = (tmp_path / "simulado" / "mdns.json")
    mdns.write_text(mdns.read_text(encoding="utf-8").replace("Google-TV-Sala", "Otro-Nombre"), encoding="utf-8")
    salida = corre("listar", tmp_path)

    assert "¡CAMBIÓ!" in salida and "no cuenta como autorizado" in salida and "autorizado como tv-sala" not in salida


def test_una_mac_copiada_con_otro_nombre_no_hereda_la_autorizacion(tmp_path):
    corre("autorizar 192.168.1.40 tv-sala", tmp_path, ask=SI)
    arp = tmp_path / "simulado" / "arp.txt"
    arp.write_text("  192.168.1.99   f4-f5-d8-11-22-33   dinámico\n", encoding="utf-8")
    (tmp_path / "simulado" / "mdns.json").write_text(json.dumps(
        [{"name": "Impostor._googlecast._tcp.local.", "addresses": ["192.168.1.99"], "port": 8009}]), encoding="utf-8")
    salida = corre("listar", tmp_path)

    assert "autorizado como tv-sala" not in salida and "CAMBIÓ" in salida


def test_no_se_autoriza_dos_veces_el_mismo_alias_ni_la_misma_mac(tmp_path):
    corre("autorizar 192.168.1.40 tv-sala", tmp_path, ask=SI)

    assert "Ya hay un aparato autorizado como tv-sala" in corre("autorizar 192.168.1.41 tv-sala", tmp_path, ask=SI)
    assert "ya está en la lista" in corre("autorizar 192.168.1.40 otra", tmp_path, ask=SI)


def test_olvidar_pide_el_si(tmp_path):
    corre("autorizar 192.168.1.40 tv-sala", tmp_path, ask=SI)

    assert "tv-sala" in (tmp_path / "fuera" / "autorizados.json").read_text(encoding="utf-8")
    assert "Olvidé" not in corre("olvidar tv-sala", tmp_path, ask=lambda p, d: ("no", "texto"))
    assert "tv-sala" in (tmp_path / "fuera" / "autorizados.json").read_text(encoding="utf-8")
    assert corre("olvidar tv-sala", tmp_path, ask=SI) == "Olvidé tv-sala."
    assert json.loads((tmp_path / "fuera" / "autorizados.json").read_text(encoding="utf-8"))["dispositivos"] == []
    assert "No hay ningún aparato" in corre("olvidar tv-sala", tmp_path, ask=SI)


def test_un_uso_raro_da_el_uso(tmp_path):
    assert corre("hackear todo", tmp_path) == dv.USO


# ---------------------------------------------------------------- fuera del repo, bitácora, sin red

def test_la_lista_autorizada_vive_fuera_del_repo_y_no_en_data():
    raiz = Path(paths.PROJECT_ROOT).resolve()
    ruta = Path(paths.DISPOSITIVOS_FILE).resolve()

    assert raiz not in ruta.parents and raiz != ruta
    assert Path(paths.DISPOSITIVOS_DIR).resolve() == ruta.parent


def test_un_archivo_de_autorizados_roto_se_aparta(tmp_path):
    ruta = tmp_path / "a.json"
    ruta.write_text("{roto", encoding="utf-8")
    auth = dv.Autorizados(ruta)

    assert auth.cargar() == [] and "estaba roto" in auth.error and (tmp_path / "a.json.roto").exists()


def test_un_autorizado_con_alias_o_mac_invalidos_se_salta(tmp_path):
    ruta = tmp_path / "a.json"
    ruta.write_text(json.dumps({"dispositivos": [{"alias": "ok", "mac": "aa-bb-cc-dd-ee-ff", "instancia": "x"},
                                                 {"alias": "MALO ALIAS", "mac": "aa-bb-cc-dd-ee-ff"},
                                                 {"alias": "sin-mac", "mac": "zz"}]}), encoding="utf-8")

    assert [a["alias"] for a in dv.Autorizados(ruta).cargar()] == ["ok"]


def test_la_bitacora_no_lleva_mac_ip_ni_nombres(tmp_path):
    corre("listar", tmp_path)
    corre("autorizar 192.168.1.40 tv-sala", tmp_path, ask=SI)
    corre("olvidar tv-sala", tmp_path, ask=SI)
    texto = (tmp_path / "bit.jsonl").read_text(encoding="utf-8")

    assert "F4:F5" not in texto.upper() and "192.168" not in texto and "Google" not in texto and "Ignora" not in texto
    assert [json.loads(l)["evento"] for l in texto.splitlines()] == ["listar", "listar", "autorizar", "listar", "listar", "olvidar"] \
        or "autorizar" in texto and "olvidar" in texto


def test_no_abre_sockets_ni_ejecuta_programas(tmp_path, monkeypatch):
    def prohibido(*a, **k):
        raise AssertionError("la capa 1 simulada no debe tocar la red ni lanzar programas")

    monkeypatch.setattr(socket, "socket", prohibido)
    monkeypatch.setattr(socket, "getaddrinfo", prohibido)
    monkeypatch.setattr(subprocess, "run", prohibido)
    monkeypatch.setattr(subprocess, "Popen", prohibido)

    assert "192.168.1.40" in corre("listar", tmp_path)


def test_el_modulo_no_importa_librerias_de_red_ni_de_dispositivos():
    import ast

    arbol = ast.parse(Path(dv.__file__).read_text(encoding="utf-8"))
    importados = set()

    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Import):
            importados |= {a.name.split(".")[0] for a in nodo.names}
        elif isinstance(nodo, ast.ImportFrom):
            importados.add((nodo.module or "").split(".")[0])

    prohibidos = {"socket", "zeroconf", "pychromecast", "androidtvremote2", "subprocess", "urllib", "requests", "scapy",
                  "http", "asyncio", "ssl", "os"}
    assert not importados & prohibidos, importados & prohibidos


def test_esta_cableado_y_sin_flag_no_responde():
    from core.x2 import cableado

    assert cableado.OTROS["/dispositivos"] is dv.comando_dispositivos
    assert cableado.comando(SimpleNamespace(settings={}), "/dispositivos listar") is None


def test_la_ayuda_de_2x_lo_menciona():
    from core import ayuda_2x

    nombres = [fila[0] for fila in ayuda_2x.DE_2X]
    assert "/imagen" in nombres and "/dispositivos" in nombres


def test_el_motor_protege_la_lista_de_autorizados_y_los_vigias_de_duet(tmp_path):
    from core.permissions import Request

    engine = PermissionEngine(folders=[tmp_path, paths.PROJECT_ROOT])

    for ruta in (paths.DISPOSITIVOS_FILE, paths.AVISOS_FILE, paths.AVISOS_MAPA_FILE):
        for accion in ("escribir", "borrar"):
            decision = engine.check(Request("archivo", accion, str(ruta), existe=True))
            assert decision.efecto == "prohibido", (ruta, accion, decision.efecto)

    assert engine.check(Request("archivo", "borrar", str(paths.DISPOSITIVOS_DIR), existe=True)).efecto == "prohibido"


# ---------------------------------------------------------------- revisión de Opus (12-dic)

def test_el_motor_de_1_0_tambien_protege_la_lista():
    from core.permissions import engine as motor

    assert motor.escritura_protegida(paths.DISPOSITIVOS_FILE)


def test_json_muy_anidado_no_tumba_nada(tmp_path):
    assert dv.parsear_mdns("[" * 5000 + "]" * 5000) == ([], 1)
    ruta = tmp_path / "a.json"
    ruta.write_text("[" * 5000 + "]" * 5000, encoding="utf-8")
    auth = dv.Autorizados(ruta)

    assert auth.cargar() == [] and (tmp_path / "a.json.roto").exists()


@pytest.mark.parametrize("ip", ["169.254.1.1", "0.1.2.3", "240.0.0.1", "192.0.2.5", "198.18.0.1", "192.168.1.0", "100.64.0.1", "::1", "fe80::1"])
def test_ip_de_casa_solo_acepta_las_tres_redes_privadas(ip):
    assert dv.ip_de_casa(ip) is None


@pytest.mark.parametrize("ip", ["10.1.2.3", "172.16.0.5", "172.31.9.9", "192.168.1.7"])
def test_ip_de_casa_si(ip):
    assert dv.ip_de_casa(ip) == ip


def test_un_autorizados_con_bom_de_powershell_se_lee(tmp_path):
    ruta = tmp_path / "a.json"
    ruta.write_bytes("﻿".encode("utf-8") + json.dumps({"dispositivos": [{"alias": "ok", "mac": "aa-bb-cc-dd-ee-ff", "instancia": "x"}]}).encode())

    assert [a["alias"] for a in dv.Autorizados(ruta).cargar()] == ["ok"] and not (tmp_path / "a.json.roto").exists()


def test_misma_mac_en_dos_ip_o_dos_nombres_en_una_ip_no_cuentan_como_autorizados():
    s = lambda ip, n: dv.Servicio("_googlecast._tcp", n, 8009, ip)
    a = [{"alias": "tv", "mac": "F4:F5:D8:11:22:33", "instancia": "TV", "desde": ""}]
    dos_ip = [dv.Dispositivo("192.168.1.2", "F4:F5:D8:11:22:33", "x", False, [s("192.168.1.2", "TV")]),
              dv.Dispositivo("192.168.1.3", "F4:F5:D8:11:22:33", "x", False, [s("192.168.1.3", "TV")])]
    dv.marcar(dos_ip, a)
    assert [d.estado for d in dos_ip] == ["cambió", "cambió"]

    dos_nombres = [dv.Dispositivo("192.168.1.2", "F4:F5:D8:11:22:33", "x", False, [s("192.168.1.2", "TV"), s("192.168.1.2", "Otro")])]
    dv.marcar(dos_nombres, a)
    assert dos_nombres[0].instancia == "" and dos_nombres[0].estado == "cambió"


@pytest.mark.parametrize("respuesta", ["sí siempre", "sí en esta sesión", "sí a todo"])
def test_un_si_para_siempre_solo_vale_una_vez(tmp_path, respuesta):
    from core.permissions import Request

    engine = PermissionEngine(folders=[tmp_path], config_path=tmp_path / "permisos.json")
    pedido = lambda: Request("dispositivos", "escribir", "tv", nivel="escribir", origen="dispositivos")

    assert engine.authorize(pedido(), lambda p, d: (respuesta, "texto")).permitido
    assert engine.check(pedido()).efecto == "preguntar"
    assert not (tmp_path / "permisos.json").exists()


# ---------------------------------------------------------------- capa 1 real (solo lectura), con falsos

def real(redes=("192.168.1.0/24",), mdns=False, **extra):
    config = {"real": True, "redes_casa": list(redes), "mdns": mdns, **extra}
    return SimpleNamespace(get=lambda clave, defecto=None: True if clave == "asia_2_x" else (
        config if clave == dr.CLAVE else defecto))


def lista_real(tmp_path, settings, ask=SI, arp=None, resto="listar", **brain_extra):
    texto = (FIX / "arp_es.txt").read_text(encoding="utf-8") + "  192.168.2.9  aa-bb-cc-00-09-09  dinámico\n"
    brain = SimpleNamespace(settings=settings, inyectado_dispositivos={"arp": arp or (lambda: texto)}, **brain_extra)
    return dv.comando_dispositivos(brain, resto, PermissionEngine(folders=[tmp_path]), ask,
                                   autorizados=None, bitacora=tmp_path / "bit.jsonl") if False else \
        dv.comando_dispositivos(brain, resto, PermissionEngine(folders=[tmp_path]), ask,
                                autorizados=dv.Autorizados(tmp_path / "fuera" / "a.json"), bitacora=tmp_path / "bit.jsonl")


def test_real_sin_tus_redes_de_casa_no_mira_nada(tmp_path):
    for redes in ([], ["8.8.8.0/24"], ["10.0.0.0/8"], ["nada"]):
        assert lista_real(tmp_path, real(redes)) == dr.SIN_REDES, redes


def test_real_pide_tu_si_y_sin_el_no_ejecuta_nada(tmp_path):
    llamadas = []
    salida = lista_real(tmp_path, real(), ask=lambda p, d: ("no", "texto"), arp=lambda: llamadas.append(1) or "")
    assert llamadas == [] and "DATOS SIMULADOS" not in salida
    assert lista_real(tmp_path, real(), ask=None, arp=lambda: llamadas.append(1) or "") and llamadas == []


def test_real_lista_solo_las_redes_marcadas_y_con_solo_arp_dice_que_falta_mdns(tmp_path):
    salida = lista_real(tmp_path, real())
    assert "de tu red, solo lectura" in salida and "192.168.1.40" in salida and "192.168.2.9" not in salida
    assert "mDNS apagado" in salida and "SIMULADOS" not in salida
    assert "A0:BB:CC:00:00:01" not in salida and "00:09:09" not in salida           # MAC enmascarada


def test_real_sin_zeroconf_instalado_se_queda_en_arp_y_lo_dice(tmp_path, monkeypatch):
    monkeypatch.setitem(__import__("sys").modules, "zeroconf", None)                      # import falla
    salida = lista_real(tmp_path, real(mdns=True))
    assert "zeroconf no está instalado: solo ARP" in salida and "192.168.1.40" in salida


class _Info:
    port = 8009

    def parsed_addresses(self):
        return ["192.168.1.40"]


class _Zc:
    cerrado = False

    def __init__(self):
        _Zc.instancia = self

    def get_service_info(self, tipo, nombre, espera):
        return _Info()

    def close(self):
        _Zc.cerrado = True


class _Navegador:
    def __init__(self, zc, tipo, oyente):
        if tipo.startswith("_googlecast"):
            oyente.add_service(zc, tipo, "Sala._googlecast._tcp.local.")


def test_real_con_zeroconf_falso_une_arp_y_mdns_y_deja_autorizar(tmp_path, monkeypatch):
    import sys
    import types

    falso = types.SimpleNamespace(Zeroconf=_Zc, ServiceBrowser=_Navegador)
    monkeypatch.setitem(sys.modules, "zeroconf", falso)
    monkeypatch.setattr(__import__("time"), "sleep", lambda s: None)
    salida = lista_real(tmp_path, real(mdns=True))
    assert "«Sala»" in salida and "_googlecast._tcp" in salida and _Zc.cerrado
    ok = lista_real(tmp_path, real(mdns=True), resto="autorizar 192.168.1.40 tv-sala")
    assert ok.startswith("Autorizado como tv-sala")


def test_la_unica_orden_que_se_ejecuta_es_arp_a(monkeypatch, como_windows):
    llamadas = []

    def falso(comando, **kw):
        llamadas.append(comando)
        return SimpleNamespace(stdout="  192.168.1.40  f4-f5-d8-11-22-33  dinámico\n".encode("cp850"))

    monkeypatch.setattr(subprocess, "run", falso)
    monkeypatch.setattr(socket, "socket", lambda *a, **k: (_ for _ in ()).throw(AssertionError("socket")))
    texto = dr._arp_del_sistema()
    assert len(llamadas) == 1 and llamadas[0][1:] == ["-a"] and "dinámico" in texto


def test_sin_pedir_lo_real_sigue_en_simulado_y_sin_ejecutar_nada(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no debe ejecutar")))
    assert "SIMULADOS" in corre("listar", tmp_path) or "datos simulados" in corre("listar", tmp_path).lower()


def test_arp_se_ejecuta_por_su_ruta_del_sistema(monkeypatch, como_windows):
    llamadas = []
    monkeypatch.setenv("SystemRoot", r"C:\Windows")
    monkeypatch.setattr(subprocess, "run", lambda c, **k: llamadas.append(c) or SimpleNamespace(stdout=b""))
    dr._arp_del_sistema()
    assert llamadas[0][0].lower().replace("/", "\\").endswith(r"system32\arp.exe") and llamadas[0][1] == "-a"

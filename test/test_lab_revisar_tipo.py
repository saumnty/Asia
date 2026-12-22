"""/laboratorio revisar por tipo de proyecto: web (como hoy) · Android y Flutter (código + APK + Ghidra en libs tuyas + Claude, sin ARTEX)."""
import json
from types import SimpleNamespace

import pytest

from core.x2 import cableado
from core.x2.lab import revisar, revisar_tipo as rt
from lab_fixtures import construir_apk
from test_lab_auditor_delegado import con_si
from test_lab_revisar import ClaudeFalso, RESPUESTA, montar


def flutter(base, con_apk=True, libs=None, nombre="app"):
    c = base / nombre
    (c / "lib").mkdir(parents=True)
    (c / "pubspec.yaml").write_text("name: demo\ndependencies:\n  flutter:\n    sdk: flutter\n", encoding="utf-8")
    (c / "lib" / "main.dart").write_text("void main() {}\n", encoding="utf-8")
    if con_apk:
        salida = c / "build" / "app" / "outputs" / "flutter-apk"
        salida.mkdir(parents=True)
        extra = libs if libs is not None else {"lib/arm64-v8a/libflutter.so": b"\x7fELF" + b"\0" * 60, "lib/arm64-v8a/libapp.so": b"\x7fELF" + b"\0" * 60}
        construir_apk(salida / "app-release.apk", permisos=["android.permission.INTERNET"], extra=extra)
    return c


# ------------------------------------------------------------------ detectar

def test_detecta_flutter_android_web_y_desconocido(tmp_path):
    f = flutter(tmp_path, con_apk=False)
    (f / "web").mkdir()
    (f / "web" / "index.html").write_text("<html>", encoding="utf-8")
    assert rt.detectar(f).tipo == "flutter" and rt.detectar(f).movil

    a = tmp_path / "nativo"
    (a / "app").mkdir(parents=True)
    (a / "app" / "build.gradle").write_text("plugins { id 'com.android.application' }\n", encoding="utf-8")
    assert rt.detectar(a).tipo == "android"

    rn = tmp_path / "rn"
    rn.mkdir()
    (rn / "package.json").write_text(json.dumps({"dependencies": {"react-native": "1"}}), encoding="utf-8")
    assert rt.detectar(rn).tipo == "android"

    w = tmp_path / "web"
    w.mkdir()
    (w / "package.json").write_text(json.dumps({"dependencies": {"express": "4"}}), encoding="utf-8")
    assert rt.detectar(w).tipo == "web" and not rt.detectar(w).movil

    p = tmp_path / "py"
    p.mkdir()
    (p / "requirements.txt").write_text("flask==3\n", encoding="utf-8")
    assert rt.detectar(p).tipo == "web"

    v = tmp_path / "vacio"
    v.mkdir()
    assert rt.detectar(v).tipo == "desconocido"


def test_un_paquete_dart_sin_flutter_no_es_movil(tmp_path):
    d = tmp_path / "dart"
    d.mkdir()
    (d / "pubspec.yaml").write_text("name: x\nenvironment:\n  sdk: '>=3.0.0 <4.0.0'\n", encoding="utf-8")
    assert not rt.detectar(d).movil


def test_extraer_apk():
    assert rt.extraer_apk('C:\\p --apk "C:\\a b\\x.apk"') == ("C:\\p", "C:\\a b\\x.apk", "")
    assert rt.extraer_apk("C:\\p --apk x.apk --objetivo http://a")[1] == "x.apk"
    assert rt.extraer_apk("C:\\p")[1:] == ("", "")
    assert rt.extraer_apk("C:\\p --apk")[2].startswith("--apk lleva una sola ruta")


def test_busca_el_apk_compilado_y_prefiere_release(tmp_path):
    c = flutter(tmp_path)
    debug = c / "build" / "app" / "outputs" / "apk" / "debug"
    debug.mkdir(parents=True)
    construir_apk(debug / "app-debug.apk")
    assert [p.name for p in rt.buscar_apks(c)][0] == "app-release.apk"
    assert len(rt.buscar_apks(c)) == 2
    assert rt.buscar_apks(tmp_path / "nada") == []


def test_las_librerias_utiles_no_son_el_motor_de_flutter(tmp_path):
    a = SimpleNamespace(datos={"librerias_nativas": ["lib/arm64-v8a/libflutter.so", "lib/arm64-v8a/libapp.so", "lib/x86_64/libnativa.so",
                                                      "lib/arm64-v8a/libnativa.so", "lib/arm64-v8a/libotra.so"]})
    assert rt.libs_utiles(a) == ["lib/arm64-v8a/libnativa.so", "lib/arm64-v8a/libotra.so"]


# ------------------------------------------------------------------ el flujo

class RunnerGhidra:
    sandbox, red, aislamiento = True, False, "falso"

    def __init__(self):
        self.vistos = []

    def __call__(self, nombre, orden, ruta):
        self.vistos.append((nombre, ruta.name, ruta.exists()))
        return {"hallazgos": ["función sospechosa en " + ruta.name]}


def revisar_movil(tmp_path, monkeypatch, carpeta, extra="", delegar=None, runner=None, preguntas=None):
    llamadas = []

    def api(*a, **k):
        llamadas.append(a)
        raise AssertionError("ARTEX no debe consultarse en un proyecto móvil")

    brain, engine = montar(tmp_path, monkeypatch, delegar=delegar, api=api)
    brain.mundo_arrancador.docker_responde = lambda: (_ for _ in ()).throw(AssertionError("no se prende Docker"))
    if runner is not None:
        brain.runner_ghidra = runner
    brain.ask_auditor = con_si(preguntas if preguntas is not None else [])
    return cableado.comando(brain, f'/laboratorio revisar "{carpeta}"{extra}'), llamadas, brain


def test_flutter_no_ofrece_artex_y_deja_un_veredicto_con_la_tabla_de_fuentes(tmp_path, monkeypatch):
    c = flutter(tmp_path)
    enviados = []
    texto, llamadas, brain = revisar_movil(tmp_path, monkeypatch, c, delegar=lambda m: enviados.append(m) or RESPUESTA)
    assert llamadas == []
    assert "Proyecto flutter (móvil)." in texto and "VEREDICTO ÚNICO" in texto
    assert "SÓLIDO" not in texto.split("De dónde viene")[0], "sin evidencia dinámica nunca es SÓLIDO"
    assert "Frida: pendiente (requiere emulador o VM)" in texto
    assert "Dart AOT" in texto and "ARTEX" not in texto
    informe = next((tmp_path / "informes").glob("revision-*.md")).read_text(encoding="utf-8")
    assert "| APK compilado (estático) |" in informe and "| Ghidra (librerías nativas) |" in informe and "| Código (análisis estático) |" in informe
    assert "| ARTEX" not in informe and "| Segunda opinión (Claude) |" in informe
    assert "app-release.apk" in informe


def test_a_claude_solo_le_va_el_resumen_estructurado_del_movil(tmp_path, monkeypatch):
    c = flutter(tmp_path)
    enviados = []
    revisar_movil(tmp_path, monkeypatch, c, delegar=lambda m: enviados.append(m) or RESPUESTA)
    assert len(enviados) == 1
    assert "móvil" in enviados[0] and "ARTEX" not in enviados[0] and "Spring" not in enviados[0] and str(c) not in enviados[0] and "Rodolfo" not in enviados[0]
    assert "no des SÓLIDO" in enviados[0]


def test_ghidra_solo_abre_las_librerias_tuyas_con_su_si_y_borra_la_copia(tmp_path, monkeypatch):
    c = flutter(tmp_path, libs={"lib/arm64-v8a/libflutter.so": b"\x7fELF" + b"\0" * 60, "lib/arm64-v8a/libapp.so": b"\x7fELF" + b"\0" * 60,
                                "lib/arm64-v8a/libnativa.so": b"\x7fELF" + b"\0" * 60})
    runner, preguntas = RunnerGhidra(), []
    texto, _, _ = revisar_movil(tmp_path, monkeypatch, c, runner=runner, preguntas=preguntas)
    assert [v[1] for v in runner.vistos] == ["libnativa.so"] and runner.vistos[0][2] is True
    assert any("ghidra" in p.lower() for p, _ in preguntas)
    informe = next((tmp_path / "informes").glob("revision-*.md")).read_text(encoding="utf-8")
    assert "función sospechosa en libnativa.so" in informe and "Dart AOT" in informe
    import tempfile
    from pathlib import Path
    assert not list(Path(tempfile.gettempdir()).glob("asia_apklib_*")), "la copia temporal se borra"


def test_sin_ghidra_conectado_lo_dice_y_no_inventa(tmp_path, monkeypatch):
    from core.x2.lab import ghidra_real
    monkeypatch.setattr(ghidra_real, "crear_runner", lambda settings=None: None)
    c = flutter(tmp_path, libs={"lib/arm64-v8a/libnativa.so": b"\x7fELF" + b"\0" * 60})
    texto, _, _ = revisar_movil(tmp_path, monkeypatch, c)
    assert "Ghidra no está conectado" in texto


def test_solo_motores_de_flutter_ghidra_no_abre_nada(tmp_path, monkeypatch):
    runner = RunnerGhidra()
    texto, _, _ = revisar_movil(tmp_path, monkeypatch, flutter(tmp_path), runner=runner)
    assert runner.vistos == [] and "solo las del motor de Flutter o de terceros" in texto


def test_apk_indicado_con_el_argumento_y_no_el_de_build(tmp_path, monkeypatch):
    c = flutter(tmp_path, con_apk=False)
    otro = construir_apk(tmp_path / "otro.apk", permisos=["android.permission.READ_SMS"])
    texto, _, _ = revisar_movil(tmp_path, monkeypatch, c, extra=f' --apk "{otro}"')
    informe = next((tmp_path / "informes").glob("revision-*.md")).read_text(encoding="utf-8")
    assert "otro.apk" in informe and "READ_SMS" in informe


def test_sin_apk_lo_dice_y_el_veredicto_no_sube(tmp_path, monkeypatch):
    texto, _, _ = revisar_movil(tmp_path, monkeypatch, flutter(tmp_path, con_apk=False))
    assert "No encontré un APK compilado" in texto and "PARCIAL" in texto and "APK: sin datos" in texto


def test_un_apk_ajeno_o_que_no_es_apk_no_se_lee(tmp_path, monkeypatch):
    c = flutter(tmp_path, con_apk=False)
    (tmp_path / "texto.txt").write_text("hola", encoding="utf-8")
    texto, _, _ = revisar_movil(tmp_path, monkeypatch, c, extra=f' --apk "{tmp_path / "texto.txt"}"')
    assert "--apk debe ser un archivo .apk" in texto


def test_un_apk_dañado_baja_el_veredicto_y_se_dice(tmp_path, monkeypatch):
    c = flutter(tmp_path, con_apk=False)
    malo = tmp_path / "roto.apk"
    malo.write_bytes(b"PK\x03\x04" + b"\0" * 40)
    texto, _, _ = revisar_movil(tmp_path, monkeypatch, c, extra=f' --apk "{malo}"')
    assert "PARCIAL" in texto and "SÓLIDO" not in texto.split("De dónde viene")[0]


def test_nueva_no_lanza_nada_en_un_proyecto_movil(tmp_path, monkeypatch):
    texto, llamadas, _ = revisar_movil(tmp_path, monkeypatch, flutter(tmp_path), extra=" --nueva")
    assert "--nueva no aplica" in texto and llamadas == []


def test_un_proyecto_web_ignora_apk_y_sigue_con_artex(tmp_path, monkeypatch):
    from test_lab_revisar import codigo
    codigo(tmp_path)
    (tmp_path / "codigo" / "package.json").write_text(json.dumps({"dependencies": {"express": "4"}}), encoding="utf-8")
    brain, engine = montar(tmp_path, monkeypatch)
    brain.ask_auditor = con_si([])
    texto = cableado.comando(brain, f'/laboratorio revisar "{tmp_path / "codigo"}" --apk "{tmp_path / "x.apk"}"')
    assert "--apk solo vale en un proyecto Android o Flutter" in texto and "sin ARTEX" not in texto.split("\n")[0]


def test_ghidra_se_salta_las_librerias_de_terceros_conocidas_y_lo_dice(tmp_path, monkeypatch):
    elf = b"\x7fELF" + b"\0" * 60
    c = flutter(tmp_path, libs={"lib/arm64-v8a/libsodium.so": elf, "lib/arm64-v8a/libdartjni.so": elf, "lib/arm64-v8a/libsqlcipher.so": elf,
                                "lib/arm64-v8a/libavcodec-59.so": elf, "lib/arm64-v8a/libflutter.so": elf, "lib/arm64-v8a/libmia.so": elf})
    runner = RunnerGhidra()
    texto, _, _ = revisar_movil(tmp_path, monkeypatch, c, runner=runner)
    assert [v[1] for v in runner.vistos] == ["libmia.so"]
    assert "se saltó librerías de terceros conocidas" in texto
    for nombre in ("libsodium.so", "libdartjni.so", "libsqlcipher.so", "libavcodec-59.so", "libflutter.so"):
        assert nombre in texto


def test_clasificar_libs_separa_las_tuyas_de_las_de_terceros():
    from types import SimpleNamespace
    a = SimpleNamespace(datos={"librerias_nativas": ["lib/arm64-v8a/libsodium.so", "lib/arm64-v8a/libmia.so", "lib/x86/libmia.so",
                                                      "lib/arm64-v8a/libapp.so", "lib/arm64-v8a/libFirebaseThing.so"]})
    tuyas, saltadas = rt.clasificar_libs(a)
    assert tuyas == ["lib/arm64-v8a/libmia.so"] and saltadas == ["libfirebasething.so", "libsodium.so"] or sorted(saltadas) == ["libfirebasething.so", "libsodium.so"]
    assert rt.libs_utiles(a) == tuyas


def test_la_jvm_de_ghidra_sin_cortafuegos_se_declara_pendiente_en_el_informe(tmp_path, monkeypatch):
    c = flutter(tmp_path, libs={"lib/arm64-v8a/libmia.so": b"\x7fELF" + b"\0" * 60})
    texto, _, _ = revisar_movil(tmp_path, monkeypatch, c, runner=RunnerGhidra())
    informe = next((tmp_path / "informes").glob("revision-*.md")).read_text(encoding="utf-8")
    assert "Ghidra sin red de verdad: pendiente" in informe and "Firewall de Windows" in informe and "Ghidra sin red de verdad" in texto


def test_el_informe_movil_no_lleva_textos_de_web(tmp_path, monkeypatch):
    c = flutter(tmp_path)
    enviados = []
    respuesta = json.dumps({"veredicto": "PARCIAL", "razon": "ok", "riesgos": ["El almacenamiento local no se revisó"],
                            "profundizar": [{"clase": "spring", "pista": "config Spring", "payloads": []}]})
    texto, _, _ = revisar_movil(tmp_path, monkeypatch, c, delegar=lambda m: enviados.append(m) or respuesta)
    informe = next((tmp_path / "informes").glob("revision-*.md")).read_text(encoding="utf-8")
    for web in ("ARTEX", "Spring", "pentester", "clases sin evidencia", "prueba de informe hueco"):
        assert web not in informe, web
        assert web not in texto, web
        assert web not in enviados[0], web
    assert "código + APK + segunda opinión" in informe and "El almacenamiento local no se revisó" in informe
    assert "auditor de seguridad de aplicaciones móviles" in enviados[0]

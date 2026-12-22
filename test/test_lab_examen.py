"""Examen de /laboratorio fuente con apps vulnerables: mide cobertura de fallos documentados y ruido. Fixtures INVENTADOS (no hay clones aún)."""
import io
import json
import subprocess
import tarfile

import pytest

from core.x2.lab import catalogo, examen, fuente
from test_lab_estandares import CASOS, CASOS2, MANIFIESTO
from test_lab_fuente import escribir

# Regla -> categoría (para armar la «verdad» de la tienda inventada)
CATEGORIA = {r.id: r.categoria for r in catalogo.REGLAS}
CATEGORIA["registro-sensible"] = "registros-sensibles"
ELEGIDOS = [c for c in CASOS + CASOS2 if c[0] in CATEGORIA]
VISTOS = set()
TIENDA = []
for i, (regla, archivo, malo, bueno) in enumerate(ELEGIDOS):
    if regla in VISTOS:
        continue
    VISTOS.add(regla)
    TIENDA.append((regla, f"m{len(TIENDA):02d}/{archivo}", malo, bueno))


def tienda(tmp_path, vulnerable):
    return escribir(tmp_path, {archivo: (malo if vulnerable else bueno) for _, archivo, malo, bueno in TIENDA})


def verdad():
    return [{"id": regla, "categoria": [CATEGORIA[regla]], "archivo": archivo, "descripcion": regla} for regla, archivo, _, _ in TIENDA]


# Código corriente y sano: debe pasar sin un solo hallazgo (mide el ruido).
BENIGNO = {
    "app/servicio.py": '''"""Servicio de ejemplo (inventado)."""
import hashlib
import logging
import random
import sqlite3

import requests

LOG = logging.getLogger(__name__)
API = "https://api.ejemplo.test/v1"
LOCAL = "http://localhost:8080/salud"


def huella(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def sorteo(items):
    random.shuffle(items)
    return items[0]


def buscar(con: sqlite3.Connection, nombre):
    return con.execute("SELECT id, nombre FROM clientes WHERE nombre = ?", (nombre,)).fetchall()


def inicio(usuario, password):
    LOG.info("inicio de sesión de %s", usuario)
    if len(password) < 12:
        raise ValueError("contraseña corta")
    return requests.get(API + "/token", timeout=10).json()


# eval("1 + 1") era un ejemplo viejo; ya no se usa. http://ejemplo.test no es una URL real.
''',
    "src/vista.js": '''const express = require('express');
const router = express.Router();
router.get('/salud', (req, res) => {
  res.json({ ok: true });
});
function pintar(el, nombre) {
  el.textContent = nombre;
  const caja = document.createElement('div');
  caja.className = 'tarjeta';
  el.appendChild(caja);
}
module.exports = router;
''',
    "app/src/main/kotlin/Sesion.kt": '''class Sesion(private val tienda: SecureStore) {
    fun guardar(token: String) {
        tienda.put("sesion", token)
        Log.d("Sesion", "sesión guardada (${token.length} caracteres)")
    }
}
''',
}


def test_la_tienda_vulnerable_se_encuentra_completa_y_sin_ruido(tmp_path):
    r = fuente.analizar(tienda(tmp_path / "v", True))
    m = examen.medir(r, verdad())
    assert m["documentados"] == len(TIENDA) >= 30
    assert m["cobertura"] == 1.0, [f["id"] for f in m["fallados"]]
    assert not m["extras"], [(h.regla, h.archivo) for h in m["extras"]]


def test_la_tienda_arreglada_no_trae_hallazgos(tmp_path):
    r = fuente.analizar(tienda(tmp_path / "s", False))
    assert not r.hallazgos, [(h.regla, h.archivo, h.linea, h.fragmento) for h in r.hallazgos]


def test_codigo_corriente_y_sano_no_mete_ruido(tmp_path):
    r = fuente.analizar(escribir(tmp_path, BENIGNO))
    assert not r.hallazgos, [(h.regla, h.archivo, h.linea, h.fragmento) for h in r.hallazgos]
    assert examen.medir(r, [])["ruido_por_mil_lineas"] == 0


def test_lo_documentado_sin_regla_cuenta_como_ciego_no_como_fallo(tmp_path):
    r = fuente.analizar(tienda(tmp_path / "v", True))
    fallos = verdad() + [{"id": "redireccion abierta", "categoria": [], "archivo": "", "descripcion": "sin regla"}]
    m = examen.medir(r, fallos)
    assert m["ciegos"] == 1 and m["cobertura"] == 1.0 and m["cobertura_total"] < 1.0


def test_un_fallo_que_la_revision_no_ve_baja_la_cobertura(tmp_path):
    r = fuente.analizar(escribir(tmp_path, {"app/a.py": "x = 1\n"}))
    m = examen.medir(r, [{"id": "sqli", "categoria": ["inyeccion-sql"], "archivo": "", "descripcion": ""}])
    assert m["cubribles"] == 1 and m["hallados"] == 0 and m["cobertura"] == 0.0 and m["fallados"][0]["id"] == "sqli"


def test_el_archivo_de_la_verdad_decide_si_coincide(tmp_path):
    r = fuente.analizar(escribir(tmp_path, {"app/db.py": CASOS[0][2]}))
    ok = examen.medir(r, [{"id": "a", "categoria": ["inyeccion-sql"], "archivo": "app/*.py", "descripcion": ""}])
    mal = examen.medir(r, [{"id": "a", "categoria": ["inyeccion-sql"], "archivo": "otra/*.py", "descripcion": ""}])
    assert ok["hallados"] == 1 and mal["hallados"] == 0 and len(mal["extras"]) == 1


def test_cargar_verdad_valida_el_formato():
    app, fallos = examen.cargar_verdad(json.dumps({"app": "x", "fallos": [{"id": "1", "categoria": "xss"}, {"id": "2", "categoria": []}, {"sin": "id"}]}))
    assert app == "x" and [f["categoria"] for f in fallos] == [["xss"], []]
    for malo in ("[]", '{"fallos": 3}', '{"fallos": [{"id": "1", "categoria": "inventada"}]}'):
        with pytest.raises(ValueError):
            examen.cargar_verdad(malo)


JUICE = """-
  name: 'Login Admin'
  category: 'Injection'
  difficulty: 2
-
  name: 'DOM XSS'
  category: 'XSS'
-
  name: 'Score Board'
  category: 'Miscellaneous'
-
  name: 'Vulnerable Library'
  category: 'Vulnerable Components'
"""


def test_challenges_de_juice_shop_se_leen_como_texto():
    fallos = examen.desde_challenges_yml(JUICE)
    assert [f["id"] for f in fallos] == ["Login Admin", "DOM XSS", "Score Board", "Vulnerable Library"]
    assert fallos[1]["categoria"] == ["xss"] and fallos[2]["categoria"] == [] and "dependencias" in fallos[3]["categoria"]
    assert examen.desde_challenges_yml("nada que ver") == []


def test_el_informe_del_examen_trae_tabla_ciegos_y_muestra(tmp_path):
    r = fuente.analizar(escribir(tmp_path, {"app/db.py": CASOS[0][2], "app/arch.py": CASOS[24][2]}))
    m = examen.medir(r, examen.desde_challenges_yml(JUICE))
    assert any(h.regla == "ruta-py" for h in m["extras"])
    texto = examen.texto_examen("Juice de prueba", m, muestra=3)
    assert "| Fallos documentados | 4 |" in texto and "Sin regla (ciegos por diseño)" in texto and "Muestra de" in texto
    assert "no es lo mismo que «falso positivo»" in texto


def test_rutas_seguras_del_espejo():
    for bien in ("a.py", "app/x/y.kt", "src/main/AndroidManifest.xml"):
        assert examen.ruta_segura(bien)
    for mal in ("../x.py", "/abs.py", "c:evil.py", "a\\..\\b.py", "a//b.py", "", "a/../b.py", "\\\\srv\\x.py"):
        assert not examen.ruta_segura(mal), mal


def test_un_espejo_con_filtro_smudge_hostil_no_ejecuta_nada(tmp_path):
    origen = tmp_path / "origen"
    origen.mkdir()
    (origen / "app.py").write_text("x = 1\n", encoding="utf-8")
    (origen / ".gitattributes").write_text("* filter=x\n", encoding="utf-8")
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@e.test"]
    for c in (["init", "-q"], ["add", "."], ["commit", "-q", "-m", "x"]):
        subprocess.run(git[:1] + ["-C", str(origen)] + git[1:] + c, check=True, capture_output=True)
    espejo = tmp_path / "x__y.git"
    subprocess.run(["git", "clone", "--mirror", "-q", str(origen), str(espejo)], check=True, capture_output=True)
    marca = tmp_path / "EJECUTADO.txt"
    subprocess.run(["git", "--git-dir", str(espejo), "config", "filter.x.smudge", f"python -c \"open(r'{marca}', 'w').write('x')\" & type"], check=True, capture_output=True)
    salida = tmp_path / "tmp"
    salida.mkdir()
    assert examen.extraer_espejo(espejo, salida) == 1
    assert not marca.exists() and (salida / "src" / "app.py").read_text(encoding="utf-8") == "x = 1\n"


def test_un_espejo_se_lee_sin_ejecutar_nada(tmp_path):
    origen = tmp_path / "origen"
    origen.mkdir()
    (origen / "app.py").write_text("def f(e):\n    return eval(e)\n", encoding="utf-8")
    comandos = [["init", "-q"], ["-c", "user.name=t", "-c", "user.email=t@e.test", "add", "."], ["-c", "user.name=t", "-c", "user.email=t@e.test", "commit", "-q", "-m", "x"]]
    for c in comandos:
        subprocess.run(["git", "-C", str(origen)] + c, check=True, capture_output=True)
    espejo = tmp_path / "x__y.git"
    subprocess.run(["git", "clone", "--mirror", "-q", str(origen), str(espejo)], check=True, capture_output=True)
    salida = tmp_path / "tmp"
    salida.mkdir()
    assert examen.extraer_espejo(espejo, salida) == 1
    assert "eval-py" in {h.regla for h in fuente.analizar(salida / "src").hallazgos}


def test_main_mide_una_carpeta_con_verdad(tmp_path, capsys):
    carpeta = escribir(tmp_path / "app", {"app/db.py": CASOS[0][2]})
    archivo = tmp_path / "verdad.json"
    archivo.write_text(json.dumps({"app": "demo", "fallos": [{"id": "sqli", "categoria": "inyeccion-sql", "archivo": "app/*.py"}]}), encoding="utf-8")
    salida = tmp_path / "informe.md"
    assert examen.main([str(carpeta), "--verdad", str(archivo), "--salida", str(salida)]) == 0
    assert "| Hallados | 1 (100% de los cubribles; 100% de todos) |" in salida.read_text(encoding="utf-8")
    assert examen.main([str(tmp_path / "no_existe")]) == 2

"""Catálogo por estándar de /laboratorio fuente (tramo 1: inyecciones, XSS, deserialización, SSRF, rutas, registros). Fixtures INVENTADOS:
para cada regla, un fragmento vulnerable (debe salir con su ID de estándar) y su versión segura (no debe salir)."""
import pytest

from core.x2.lab import catalogo, fuente, fuente_cmd
from test_lab_fuente import escribir


def reglas(r):
    return {h.regla for h in r.hallazgos}


CASOS = [
    # (regla, archivo, vulnerable, seguro)
    ("sql-llamada-py", "app/db.py",
     'def buscar(cur, nombre):\n    cur.execute(f"SELECT * FROM usuarios WHERE nombre = \'{nombre}\'")\n',
     'def buscar(cur, nombre):\n    cur.execute("SELECT * FROM usuarios WHERE nombre = ?", (nombre,))\n'),
    ("sql-concatenado", "app/Repo.java",
     'class Repo {\n  void f(String id) {\n    String sql = "SELECT * FROM cuentas WHERE id = " + id;\n  }\n}\n',
     'class Repo {\n  void f(String id) {\n    String sql = "SELECT * FROM cuentas WHERE id = ?";\n  }\n}\n'),
    ("sql-llamada-jvm", "app/Dao.kt",
     'class Dao {\n  fun f(id: String) {\n    db.rawQuery("SELECT * FROM notas WHERE id = " + id, null)\n  }\n}\n',
     'class Dao {\n  fun f(id: String) {\n    db.rawQuery("SELECT * FROM notas WHERE id = ?", arrayOf(id))\n  }\n}\n'),
    ("sql-llamada-js", "src/db.js",
     "function f(db, id) {\n  db.query(`SELECT * FROM pedidos WHERE id = ${id}`);\n}\n",
     "function f(db, id) {\n  db.query('SELECT * FROM pedidos WHERE id = $1', [id]);\n}\n"),
    ("sql-llamada-dart", "lib/db.dart",
     "Future<void> f(Database db, String id) async {\n  await db.rawQuery('SELECT * FROM notas WHERE id = $id');\n}\n",
     "Future<void> f(Database db, String id) async {\n  await db.rawQuery('SELECT * FROM notas WHERE id = ?', [id]);\n}\n"),
    ("cmd-os-py", "app/util.py",
     "import os\ndef f(host):\n    os.system('ping -c 1 ' + host)\n",
     "import os\ndef f():\n    os.system('clear')\n"),
    ("cmd-shell-py", "app/util.py",
     "import subprocess\ndef f(arg):\n    subprocess.run(arg, shell=True)\n",
     "import subprocess\ndef f():\n    subprocess.run('ls -la', shell=True)\n"),
    ("cmd-exec-jvm", "app/Run.java",
     'class Run {\n  void f(String c) throws Exception {\n    Runtime.getRuntime().exec(c);\n  }\n}\n',
     'class Run {\n  void f() throws Exception {\n    new ProcessBuilder("ls", "-la").start();\n  }\n}\n'),
    ("cmd-exec-js", "src/run.js",
     "const cp = require('child_process');\nfunction f(nombre) {\n  cp.exec(`convert ${nombre} out.png`);\n}\n",
     "const cp = require('child_process');\nfunction f(nombre) {\n  cp.execFile('convert', [nombre, 'out.png']);\n}\n"),
    ("cmd-proceso-dart", "lib/run.dart",
     "Future<void> f(String c) async {\n  await Process.run(c, [], runInShell: true);\n}\n",
     "Future<void> f() async {\n  await Process.run('ls', ['-la']);\n}\n"),
    ("eval-py", "app/calc.py",
     "def f(expr):\n    return eval(expr)\n",
     "import ast\ndef f(expr):\n    return ast.literal_eval(expr)\n"),
    ("eval-js", "src/calc.js",
     "function f(expr) {\n  return eval(expr);\n}\n",
     "function f(expr) {\n  return JSON.parse(expr);\n}\n"),
    ("plantilla-py", "app/web.py",
     "from flask import Flask, render_template_string\ndef f(nombre):\n    return render_template_string('Hola ' + nombre)\n",
     "from flask import Flask, render_template_string\nPLANTILLA = 'Hola {{ nombre }}'\ndef f(nombre):\n    return render_template_string(PLANTILLA, nombre=nombre)\n"),
    ("plantilla-js", "src/vista.js",
     "function f(ejs, texto) {\n  return ejs.render(`<p>${texto}</p>`);\n}\n",
     "function f(ejs, datos) {\n  return ejs.render(PLANTILLA, datos);\n}\n"),
    ("plantilla-jvm", "app/Expr.java",
     "class Expr {\n  Object f(String t) {\n    return new SpelExpressionParser().parseExpression(t).getValue();\n  }\n}\n",
     'class Expr {\n  Object f() {\n    return new SpelExpressionParser().parseExpression("1 + 1").getValue();\n  }\n}\n'),
    ("xss-html-js", "src/vista.js",
     "function f(el, nombre) {\n  el.innerHTML = nombre;\n}\n",
     "function f(el, nombre) {\n  el.textContent = nombre;\n}\n"),
    ("xss-html-py", "app/web.py",
     "from flask import request\ndef f():\n    return f\"<h1>Hola {request.args['n']}</h1>\"\n",
     "from flask import request\ndef f():\n    return 'Hola'\n"),
    ("xss-html-jvm", "app/Servlet.java",
     'class S {\n  void f(Req req, Resp resp) throws Exception {\n    resp.getWriter().println("<p>" + req.getParameter("n") + "</p>");\n  }\n}\n',
     'class S {\n  void f(Resp resp) throws Exception {\n    resp.getWriter().println("<p>hola</p>");\n  }\n}\n'),
    ("deser-py", "app/carga.py",
     "import pickle\ndef f(datos):\n    return pickle.loads(datos)\n",
     "import json\ndef f(datos):\n    return json.loads(datos)\n"),
    ("deser-py", "app/conf.py",
     "import yaml\ndef f(t):\n    return yaml.load(t)\n",
     "import yaml\ndef f(t):\n    return yaml.safe_load(t)\n"),
    ("deser-jvm", "app/Lee.java",
     "class Lee {\n  Object f(java.io.InputStream in) throws Exception {\n    return new ObjectInputStream(in).readObject();\n  }\n}\n",
     "class Lee {\n  Object f(String t) throws Exception {\n    return mapper.readValue(t, Dto.class);\n  }\n}\n"),
    ("ssrf-py", "app/proxy.py",
     "import requests\nfrom flask import request\ndef f():\n    url = request.args['u']\n    return requests.get(url).text\n",
     "import requests\nfrom flask import request\ndef f():\n    return requests.get('https://api.ejemplo.test/datos').text\n"),
    ("ssrf-js", "src/proxy.js",
     "const express = require('express');\nfunction f(req, res) {\n  const u = req.query.u;\n  fetch(u).then(r => r.text());\n}\n",
     "const express = require('express');\nfunction f(req, res) {\n  fetch('https://api.ejemplo.test/datos').then(r => r.text());\n}\n"),
    ("ssrf-jvm", "app/Proxy.java",
     "class P {\n  String f(@RequestParam String u) throws Exception {\n    return new URL(u).openStream().toString();\n  }\n}\n",
     "class P {\n  String f() throws Exception {\n    return new URL(\"https://api.ejemplo.test/datos\").openStream().toString();\n  }\n}\n"),
    ("ruta-py", "app/arch.py",
     "from flask import request, send_file\ndef f():\n    return send_file(request.args['ruta'])\n",
     "from flask import request, send_from_directory\ndef f():\n    return send_from_directory('pub', 'a.txt')\n"),
    ("ruta-js", "src/arch.js",
     "function f(req, res) {\n  res.sendFile(req.query.ruta);\n}\n",
     "function f(req, res) {\n  res.sendFile(path.join(BASE, 'a.txt'));\n}\n"),
    ("ruta-jvm", "app/Arch.java",
     "class A {\n  File f(HttpServletRequest rq) {\n    return new File(\"/datos/\" + rq.getParameter(\"n\"));\n  }\n}\n",
     "class A {\n  File f() {\n    return new File(\"/datos/fijo.txt\");\n  }\n}\n"),
    ("registro-sensible", "app/login.py",
     "import logging\ndef f(usuario, password):\n    logging.info(f'login de {usuario} con {password}')\n",
     "import logging\ndef f(usuario, password):\n    logging.info('login de %s', usuario)\n"),
    ("registro-sensible", "lib/auth.dart",
     "void f(String token) {\n  print('token: $token');\n}\n",
     "void f(String token) {\n  print('token recibido');\n}\n"),
    ("registro-sensible", "app/Auth.kt",
     'class A {\n  fun f(apiKey: String) {\n    Log.d("TAG", "clave $apiKey")\n  }\n}\n',
     'class A {\n  fun f(apiKey: String) {\n    Log.d("TAG", "clave recibida de ${apiKey.length} chars")\n  }\n}\n'),
]


@pytest.mark.parametrize("regla,archivo,malo,bueno", CASOS, ids=[f"{c[0]}:{c[1]}" for c in CASOS])
def test_regla_marca_lo_vulnerable_y_no_lo_seguro(tmp_path, regla, archivo, malo, bueno):
    r = fuente.analizar(escribir(tmp_path / "malo", {archivo: malo}))
    assert regla in reglas(r), [(h.regla, h.linea) for h in r.hallazgos]
    h = next(h for h in r.hallazgos if h.regla == regla)
    assert h.estandar and h.ataque and h.solucion and h.enlace.startswith("https://") and h.categoria in catalogo.CATEGORIAS
    assert any(x.startswith(("CWE-", "MASVS-")) for x in h.estandar)
    r2 = fuente.analizar(escribir(tmp_path / "bueno", {archivo: bueno}))
    assert regla not in reglas(r2), [(h.regla, h.linea, h.fragmento) for h in r2.hallazgos]


def test_hallazgo_en_pruebas_no_cuenta(tmp_path):
    r = fuente.analizar(escribir(tmp_path, {"tests/test_db.py": CASOS[0][2]}))
    assert not r.hallazgos and any(h.regla == "sql-llamada-py" for h in r.pruebas)


def test_los_hallazgos_de_cripto_y_llaves_de_antes_traen_estandar(tmp_path):
    r = fuente.analizar(escribir(tmp_path, {"app/a.py": "import random\ndef f():\n    token = random.randint(0, 999999)\n    return token\n"}))
    h = next(h for h in r.hallazgos if h.regla == "random")
    assert h.categoria == "cripto" and "CWE-338" in h.estandar and h.enlace.startswith("https://")


def test_el_informe_trae_estandar_ataque_solucion_y_enlace(tmp_path):
    r = fuente.analizar(escribir(tmp_path, {"app/calc.py": "def f(expr):\n    return eval(expr)\n"}))
    texto = fuente_cmd.texto_informe(r)
    assert "**Estándar**" in texto and "CWE-95" in texto and "Qué podría hacer un atacante" in texto
    assert "Cómo arreglarlo" in texto and "https://cwe.mitre.org/data/definitions/95.html" in texto


def test_enlaces_derivados_del_id():
    assert catalogo.enlace(("A03:2021", "CWE-89")) == "https://cwe.mitre.org/data/definitions/89.html"
    assert catalogo.enlace(("MASVS-STORAGE-1", "CWE-312")) == "https://mas.owasp.org/MASVS/controls/MASVS-STORAGE-1/"
    assert catalogo.enlace(("A05:2021",)) == "https://owasp.org/Top10/A05_2021-Security_Misconfiguration/"


def test_los_textos_del_catalogo_no_traen_pasos_ni_codigo_de_ataque():
    for regla in catalogo.REGLAS:
        for texto in (regla.ataque, regla.solucion):
            assert texto and "<" not in texto and "`" not in texto and "payload" not in texto.lower() and "exploit" not in texto.lower()
        assert regla.categoria in catalogo.CATEGORIAS and regla.estandar


def test_javascript_se_lee_pero_las_reglas_de_cripto_de_antes_no_se_rompen(tmp_path):
    r = fuente.analizar(escribir(tmp_path, {"src/a.js": "function f() { return 1; }\n", "app/a.py": "x = 1\n"}))
    assert r.archivos == {"javascript": 1, "python": 1} and not r.hallazgos

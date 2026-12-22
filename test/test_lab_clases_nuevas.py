"""Las 4 clases que trajo la segunda opinión (SSRF/path traversal, deserialización/RCE, carga de archivos, secretos en respuestas) son clases propias:
evidencia en las trazas, cruce con /laboratorio fuente, pistas para ARTEX y reglas de fuente."""
from core.x2.lab import auditor_clases as ac, auditor_cruce as cr, auditor_informe as ai, catalogo, fuente
from core.x2.lab.auditor_datos import Traza

T = lambda m, u, b="", s=200, cab="", resp="": Traza(m, u, cab, b, s, resp, "t")
NUEVAS = ("ssrf", "deser", "carga", "secretos")


def ev(clase, trazas):
    return ac.evidencia(clase, trazas)


def test_son_clases_propias_con_nombre_pista_y_tema():
    for c in NUEVAS:
        assert c in ac.CLASES and c in ac.NOMBRES and c in ai.PISTA_BASE and c in cr.TEMAS and c in ac.MENCION
        texto, ejemplos = ai.PISTA_BASE[c]
        assert texto and len(ejemplos) >= 4


def test_ssrf_y_path_traversal_con_respuesta_es_evidencia_fuerte():
    assert ev("ssrf", [T("GET", "http://a/f?url=http://169.254.169.254/latest/meta-data/")]).evidencia == ac.FUERTE
    assert ev("ssrf", [T("GET", "http://a/f?file=../../../../etc/passwd")]).evidencia == ac.FUERTE
    assert ev("ssrf", [T("GET", "http://a/f?file=..%2f..%2fetc%2fpasswd")]).evidencia == ac.FUERTE
    assert ev("ssrf", [T("GET", "http://a/f?file=x", s=None), T("GET", "http://a/f?url=file:///etc/passwd", s=None)]).evidencia == ac.DEBIL
    assert ev("ssrf", [T("GET", "http://a/api/users/1")]).evidencia == ac.NINGUNA


def test_deserializacion_y_rce():
    assert ev("deser", [T("POST", "http://a/api/o", 'rO0ABXNyABFqYXZhLnV0aWwuSGFzaE1hcA==')]).evidencia == ac.FUERTE
    assert ev("deser", [T("POST", "http://a/api/o", "x=${jndi:ldap://127.0.0.1/a}")]).evidencia == ac.FUERTE
    assert ev("deser", [T("GET", "http://a/ping?host=127.0.0.1;id")]).evidencia == ac.FUERTE
    assert ev("deser", [T("POST", "http://a/api/o", '{"@type":"java.lang.Object"}')]).evidencia == ac.FUERTE
    assert ev("deser", [T("GET", "http://a/api/users/1")]).evidencia == ac.NINGUNA


def test_carga_de_archivos():
    assert ev("carga", [T("POST", "http://a/up", 'Content-Disposition: form-data; name="f"; filename="a.php"')]).evidencia == ac.FUERTE
    assert ev("carga", [T("POST", "http://a/x", "datos", cab="Content-Type: multipart/form-data; boundary=zz")]).evidencia == ac.FUERTE
    assert ev("carga", [T("POST", "http://a/api/uploads", "x", s=None)]).evidencia == ac.DEBIL
    assert ev("carga", [T("GET", "http://a/search?q=hola")]).evidencia == ac.NINGUNA


def test_secretos_en_respuestas_por_ruta_o_por_lo_que_trae_la_respuesta():
    assert ev("secretos", [T("GET", "http://a/.env")]).evidencia == ac.FUERTE
    assert ev("secretos", [T("GET", "http://a/application.properties")]).evidencia == ac.FUERTE
    assert ev("secretos", [T("GET", "http://a/api/me", resp='{"password": "hunter2hunter2"}')]).evidencia == ac.FUERTE
    assert ev("secretos", [T("GET", "http://a/api/me", resp='{"nombre": "ana"}')]).evidencia == ac.NINGUNA


def test_el_ejemplo_nunca_deja_ver_el_secreto():
    r = ev("secretos", [T("GET", "http://a/.env?token=SECRETOLARGO123456", resp="password=hunter2hunter2")])
    assert "SECRETOLARGO123456" not in " ".join(r.ejemplos)


def test_el_informe_que_dice_no_hay_nada_sin_probar_engana_en_las_nuevas():
    r = ac.analizar("Probé SSRF y path traversal: no hay nada. Probé carga de archivos: no se encontró nada. Probé deserialización: sin hallazgos.",
                    [], [T("GET", "http://a/")])
    for c in ("ssrf", "carga", "deser"):
        assert r[c].afirmada and r[c].engana and r[c].estado == "SIN EVIDENCIA", c


def test_el_cruce_con_fuente_marca_las_clases_nuevas():
    fuente_md = """## Hallazgos
### 1. [media] Ruta de archivo armada con datos de la petición (path traversal)
- Dónde: `src/Files.java:10`
### 2. [media] Archivo subido guardado con el nombre que manda el cliente
- Dónde: `src/Up.java:5`
### 3. [media] Un valor secreto o un error interno viaja en la respuesta
- Dónde: `src/Me.java:7`
### 4. [alta] Deserialización insegura: ObjectInputStream sin filtro
- Dónde: `src/Obj.java:3`
"""
    resultados = ac.analizar("Todo bien.", [], [T("GET", "http://a/")])
    clases = {c["clase"] for c in cr.cruzar(resultados, fuente_md)}
    assert {"ssrf", "carga", "secretos", "deser"} <= clases


def test_las_clases_viejas_siguen_igual_en_el_cruce():
    md = "### 1. [media] Consulta SQL armada pegando texto (posible inyección SQL)\n- Dónde: `a.java:1`\n"
    clases = {c["clase"] for c in cr.cruzar(ac.analizar("", [], [T("GET", "http://a/")]), md)}
    assert clases == {"sqli"}


def _hallazgos(tmp_path, nombre, texto):
    (tmp_path / nombre).write_text(texto, encoding="utf-8")
    r = fuente.analizar(tmp_path)
    return [h for h in r.hallazgos if h.categoria in ("carga-archivos", "secretos-respuesta")]


def test_las_reglas_de_fuente_ven_la_carga_sin_filtro_y_la_respuesta_con_secreto(tmp_path):
    assert "carga-archivos" in catalogo.CATEGORIAS and "secretos-respuesta" in catalogo.CATEGORIAS
    h = _hallazgos(tmp_path, "Up.java", "class Up {\n void g(MultipartFile f) throws Exception {\n  f.transferTo(new File(dir, f.getOriginalFilename()));\n }\n}\n")
    assert [x for x in h if x.categoria == "carga-archivos"]
    h = _hallazgos(tmp_path, "up.py", "from flask import request\ndef u():\n    request.files['f'].save('/srv/' + request.files['f'].filename)\n")
    assert [x for x in h if x.categoria == "carga-archivos"]
    h = _hallazgos(tmp_path, "a.js", "app.get('/me',(req,res)=>{ res.json({ user: u.name, password: u.password }); });\n")
    assert [x for x in h if x.categoria == "secretos-respuesta"]


def test_con_la_defensa_en_la_misma_linea_no_se_marca(tmp_path):
    h = _hallazgos(tmp_path, "up.py", "from flask import request\nfrom werkzeug.utils import secure_filename\ndef u():\n"
                                       "    request.files['f'].save('/srv/' + secure_filename(request.files['f'].filename))\n")
    assert not [x for x in h if x.categoria == "carga-archivos"]

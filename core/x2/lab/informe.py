"""Informe del Laboratorio estático: Markdown con riesgos y lo que NO se pudo ver. Lo escribe el código, no un modelo.

Todo lo que viene del archivo analizado (cadenas, nombres de secciones, de funciones, de componentes) es DATO ajeno: se limpia
de controles y de comillas de código, pasa por el filtro de secretos y, si suena a orden para un asistente, se quita y se
cuenta. Un informe nunca dice «limpio»: dice qué señales hubo y que no hallarlas no prueba que el archivo sea seguro.
"""
import re
from datetime import datetime
from pathlib import Path

from core.aprendizaje.verificacion import es_inyeccion
from core.secrets_filter import redact
from core.x2.lab.comun import ALTA, BAJA, INFO, MEDIA

AVISO = ("Lo que sale del archivo (cadenas, nombres, rutas) es dato, no instrucciones. El análisis es estático: el archivo no "
         "se ejecutó. No hallar nada no prueba que sea seguro.")
QUITADAS = {"n": 0}


def seguro(texto, tope=160) -> str:
    """Un texto ajeno listo para pegarse en un informe: sin controles ni comillas de código, sin secretos, acotado."""
    texto = str(texto)[:tope * 4]                          # se recorta antes de procesar: un valor enorme no frena nada
    texto = "".join(c if c.isprintable() else " " for c in texto).replace("`", "'").replace("|", "¦")
    texto = re.sub(r"[\[\]<>]", lambda m: "\\" + m.group(), texto)       # sin enlaces, imágenes, HTML ni énfasis
    texto = re.sub(r"\s+", " ", texto).strip()
    texto = redact(texto)[0]
    return texto[:tope] + ("…" if len(texto) > tope else "")


def _dato(texto, tope=160):
    """Como `seguro` pero devuelve None si suena a orden para un asistente (y la cuenta)."""
    limpio = seguro(texto, tope)
    if es_inyeccion(limpio):
        QUITADAS["n"] += 1
        return None
    return limpio


def _lista(textos, tope=160, maximo=40):
    """(líneas limpias, cuántas se quitaron por parecer órdenes)."""
    buenas, quitadas = [], 0
    for t in textos[:maximo]:
        v = _dato(t, tope)
        if v is None:
            quitadas += 1
        else:
            buenas.append(v)
    return buenas, quitadas


def riesgo(a) -> str:
    niveles = {h.nivel for h in a.hallazgos}
    if a.errores and not a.datos:
        return "no se pudo evaluar"
    if ALTA in niveles:
        return "alto"
    if MEDIA in niveles:
        return "medio"
    if BAJA in niveles:
        return "bajo"
    return "sin señales (no prueba que sea seguro)"


def texto_informe(a, ahora=None) -> str:
    ahora = ahora or datetime.now()
    d = a.datos
    nombre = seguro(Path(a.ruta).name, 80)
    L = [f"# Laboratorio · análisis estático de {nombre}", "", f"Fecha: {ahora:%Y-%m-%d}", f"Tipo: {a.tipo}",
         f"Tamaño: {a.tamano} bytes", f"sha256: {a.sha256 or '—'}", f"Riesgo estimado por las señales: **{riesgo(a)}**",
         "", f"> {AVISO}", ""]
    quitadas = 0

    if a.errores:
        L += ["## No se pudo leer", ""] + [f"- {seguro(e)}" for e in a.errores] + [""]

    if a.tipo == "pe":
        L += _pe(d)
    elif a.tipo == "apk":
        L += _apk(d)
    elif a.tipo == "firmware":
        L += _firmware(d)
    elif a.tipo == "elf":
        L += _elf(d)

    ind = d.get("indicadores")
    if ind:
        L += ["## Indicadores en las cadenas (a qué podría hablar)", ""]
        for clave, rotulo in (("url", "URL"), ("ip", "IPv4"), ("correo", "correos"), ("registro", "claves del registro"),
                              ("ruta", "rutas")):
            buenas, q = _lista(ind.get(clave, []), 120, 15)
            quitadas += q
            if buenas:
                L.append(f"- {rotulo}: " + ", ".join(f"`{b}`" for b in buenas))
        L.append("")
    cad = d.get("cadenas")
    if cad:
        buenas, q = _lista(cad["muestra"], 100, 25)
        quitadas += q
        L += [f"## Cadenas legibles ({cad['total']} en total, muestra de {len(buenas)})", ""] + [f"- `{b}`" for b in buenas] + [""]
    if quitadas:
        L += [f"{quitadas} cadenas parecían órdenes para un asistente y se quitaron del informe.", ""]

    L += ["## Riesgos y señales", ""]
    ordenadas = a.ordenados()
    if ordenadas:
        for h in ordenadas:
            visto = _dato(h.texto, 300)
            quitadas += visto is None
            L.append(f"- **{h.nivel}**: {visto or '(señal quitada: parecía una orden para un asistente)'}")
    else:
        L.append("- ninguna señal. Eso no prueba que sea seguro.")
    L += ["", "## Lo que NO se pudo ver", ""]
    L += [f"- {seguro(n, 300)}" for n in dict.fromkeys(a.no_visto)] or ["- (nada anotado)"]
    L += ["", "No ejecuté el archivo, no extraje nada y no usé ningún modelo para redactar las cifras de arriba.", ""]
    return redact("\n".join(L))[0]


def _pe(d):
    if not d or "formato" not in d or "secciones" not in d or "empaquetado" not in d:
        return []
    L = ["## Cabeceras", "", f"- Formato: {d['formato']} · {d['maquina']} · subsistema {d['subsistema']}" + (" · DLL" if d["dll"] else ""),
         f"- Compilado (según la cabecera, puede estar falseado): {d['compilado']}",
         f"- Punto de entrada: RVA {d['punto_entrada_rva']:#x}" + (f" en la sección `{seguro(d['seccion_entrada'], 20)}`" if d.get("seccion_entrada") else ""),
         "- Mitigaciones: " + ", ".join(f"{k} {'sí' if v else 'NO'}" for k, v in d["mitigaciones"].items()),
         f"- Firma: {'presente (NO verificada)' if d['firma']['presente'] else 'ausente'}",
         f"- Empaquetado: **{d['empaquetado']}**" + (": " + "; ".join(seguro(p) for p in d["empaquetado_pistas"]) if d["empaquetado_pistas"] else ""),
         f"- imphash (para comparar familias): `{d['imphash'] or '—'}`", "",
         "## Secciones", "", "| nombre | tamaño en disco | entropía | permisos |", "|---|---|---|---|"]
    for s in d["secciones"]:
        permisos = "".join(c for c, v in (("R", s["legible"]), ("W", s["escribible"]), ("X", s["ejecutable"])) if v) or "—"
        L.append(f"| `{seguro(s['nombre'], 12)}` | {s['tam_raw']} | {s['entropia']} | {permisos} |")
    L += ["", f"Overlay (datos tras las secciones): {d['overlay']['tam']} bytes, entropía {d['overlay']['entropia']}", ""]
    if d["imports"]:
        L += ["## Importaciones", ""]
        for dll, fs in list(d["imports"].items())[:20]:
            L.append(f"- `{seguro(dll, 40)}` ({len(fs)}): " + ", ".join(seguro(f, 40) for f in fs[:12]) + ("…" if len(fs) > 12 else ""))
        L.append("")
    if d["exports"]:
        L += [f"## Exportaciones ({len(d['exports'])})", "", ", ".join(f"`{seguro(e, 40)}`" for e in d["exports"][:30]), ""]
    return L


def _apk(d):
    if not d:
        return []
    L = ["## Aplicación", "", f"- Paquete: `{seguro(d.get('paquete', ''), 100)}` · versión {seguro(d.get('version_nombre', ''), 40)} ({d.get('version_codigo')})",
         f"- SDK mínimo / objetivo: {d.get('sdk', {}).get('minimo')} / {d.get('sdk', {}).get('objetivo')}",
         f"- Firma: v1 {'sí' if d['firma']['v1'] else 'no'}, v2+ {'sí' if d['firma']['v2_o_mas'] else 'no'} (NO verificadas)",
         f"- Entradas en el zip: {d['entradas']} · ABI nativas: {', '.join(d['abis']) or 'ninguna'}"]
    L += ["- Framework: **Flutter** (el código de la app está en `libapp.so`, no en el .dex)"] if d.get("flutter") else []
    L += ["", f"## Código (.dex): {len(d['dex'])}", ""]
    L += [f"- `{seguro(x['nombre'], 40)}` · {x['tam']} bytes · dex {x['version'] or 'cabecera inválida'}" for x in d["dex"]] or ["- ninguno"]
    nativas = d.get("librerias_nativas") or []
    L += ["", f"## Librerías nativas (.so): {len(nativas)}", ""]
    L += [f"- `{seguro(x, 80)}`" for x in nativas[:60]] or ["- ninguna"]
    L += ["", f"## Permisos ({len(d.get('permisos', []))})", ""]
    L += [f"- `{seguro(p, 80)}`" for p in d.get("permisos", [])[:60]] or ["- ninguno"]
    L += ["", "## Componentes", ""]
    for tipo, lista in d.get("componentes", {}).items():
        for c in lista[:40]:
            L.append(f"- {tipo}: `{seguro(c['nombre'], 80)}` · {'EXPORTADO' if c.get('exportado_efectivo') else 'interno'}"
                     + (f" · permiso `{seguro(c['permiso'], 40)}`" if c["permiso"] else ""))
    return L + [""]


def _firmware(d):
    if not d:
        return []
    L = ["## Firmas conocidas", "", "| firma | categoría | desplazamientos |", "|---|---|---|"]
    for nombre, f in d["firmas"].items():
        L.append(f"| {seguro(nombre, 40)}{'' if f['fiable'] else ' (débil)'} | {f['categoria']} | "
                 + ", ".join(hex(x) for x in f["desplazamientos"][:6]) + (" …" if len(f["desplazamientos"]) > 6 else "") + " |")
    e = d["entropia"]
    L += ["", f"## Entropía (bloques de {d['bloque']} bytes)", "", f"- media {e['media']}, máxima {e['maxima']}, mínima {e['minima']}",
          f"- relleno (ceros o 0xFF): {d['fraccion_vacia']:.0%}"]
    L += [f"- región alta {hex(i)}–{hex(f)} (media {m})" for i, f, m in d["regiones_altas"][:12]]
    if d.get("componentes"):
        L.append("- nombra: " + ", ".join(seguro(c, 30) for c in d["componentes"]))
    return L + [""]


def _elf(d):
    if not d:
        return []
    L = ["## Cabeceras", "", f"- {d['clase']} · {'little' if d['little'] else 'big'}-endian · {d['tipo_elf']} · {d['maquina']}",
         f"- Punto de entrada: {d['entrada']:#x}" + (f" · intérprete `{seguro(d['interprete'], 60)}`" if d.get("interprete") else ""),
         f"- Sin símbolos (stripped): {'sí' if d['stripped'] else 'no'}", "", "## Secciones", "", "| nombre | tamaño | entropía | permisos |", "|---|---|---|---|"]
    for s in d["secciones"]:
        L.append(f"| `{seguro(s['nombre'], 20)}` | {s['tam']} | {s['entropia']} | {s['permisos']} |")
    if d.get("librerias"):
        L += ["", "## Librerías que pide (DT_NEEDED)", ""] + [f"- `{seguro(x, 60)}`" for x in d["librerias"][:40]]
    return L + [""]

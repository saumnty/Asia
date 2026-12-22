"""Auditor · cruce opcional con `/laboratorio fuente`: lo que el CÓDIGO revela y el pentester dijo que no existía = prueba de informe hueco.

Lee un informe fuente-*.md ya generado en docs/laboratorio/ (solo lectura; no vuelve a leer el código del proyecto). Sin ese informe, no hay cruce
y lo dice. Lo leído es dato: se muestra limpio y nada se ejecuta.
"""
import re
from pathlib import Path

from core.x2.lab import auditor_clases as ac, informe

MAX_INFORME = 400_000
TEMAS = {
    "sqli": re.compile(r"\bsql|jdbc|prepared\s*statement|concatenaci[oó]n.{0,20}(consulta|query)|CWE-89\b", re.I),
    "xss": re.compile(r"\bxss\b|innerhtml|dangerouslysetinnerhtml|v-html|th:utext|sin\s+escapar|unescaped|CWE-79\b", re.I),
    "idor": re.compile(r"\bidor\b|autorizaci[oó]n|access\s*control|control\s+de\s+acceso|CWE-(639|284|862|863)\b|preauthorize|propietario|ownership", re.I),
    "auth": re.compile(r"\bauth|autentic|sesi[oó]n|session|\bjwt\b|contrase[ñn]a|password|credencial|CWE-(287|798|306|521)\b|\bcsrf\b|\blogin\b", re.I),
    "spring": re.compile(r"actuator|spring|management\.endpoints|h2-console|swagger|devtools|debug\s*=\s*true", re.I),
    "ssrf": re.compile(r"\bssrf\b|CWE-(918|22|23|36|73)\b|path\s*traversal|traversal|el\s+servidor\s+pide\s+una\s+url|ruta\s+de\s+archivo\s+armada|acceso\s+a\s+archivos", re.I),
    "deser": re.compile(r"deserializ|CWE-(502|94|95|78|77|917)\b|\brce\b|ejecuci[oó]n\s+(remota|de\s+c[oó]digo)|inyecci[oó]n\s+de\s+(comandos|c[oó]digo|plantillas)|"
                        r"command\s+injection|\beval\b|objectinputstream|pickle|readobject", re.I),
    "carga": re.compile(r"carga\s+de\s+archivos|subida|upload|multipart|getoriginalfilename|CWE-434\b|archivo\s+subido", re.I),
    "secretos": re.compile(r"en\s+la\s+respuesta|viaja\s+en\s+la\s+respuesta|secretos?\s+en\s+(las\s+)?respuestas?|CWE-(200|209|201|497|532)\b|"
                           r"stack\s*trace|fuga\s+de\s+informaci[oó]n|exposici[oó]n\s+de\s+informaci[oó]n", re.I),
}
_HALLAZGO = re.compile(r"(?m)^### \d+\.\s*\[(alta|media|baja|info)\]\s*(.+)$")
_DONDE = re.compile(r"(?m)^- Dónde:\s*`?([^`\n]+)`?")


def buscar(brain, carpeta: Path):
    """El informe fuente-*.md más reciente del proyecto: el de `laboratorio_artex_2x.fuente` (nombre), o el que contenga `proyecto`
    (por defecto «camelot») en su nombre. (ruta o None)."""
    try:
        cfg = brain.settings.get("laboratorio_artex_2x") or {}
    except (AttributeError, TypeError, ValueError):
        cfg = {}
    cfg = cfg if isinstance(cfg, dict) else {}
    try:
        if cfg.get("fuente"):
            ruta = carpeta / Path(str(cfg["fuente"])).name          # solo un nombre dentro de la carpeta: nunca una ruta
            return ruta if ruta.is_file() and not ruta.is_symlink() and ruta.name.startswith("fuente-") else None
        proyecto = str(cfg.get("proyecto") or "camelot").lower()
        candidatos = [p for p in carpeta.glob("fuente-*.md") if proyecto in p.name.lower() and p.is_file() and not p.is_symlink()]
        return max(candidatos, key=lambda p: p.stat().st_mtime) if candidatos else None
    except OSError:
        return None


def hallazgos(texto: str, niveles=("alta", "media")) -> list:
    """[{nivel, titulo, donde}] de un informe fuente-*.md (alta y media; lo demás no basta para decir que algo existe)."""
    salida = []
    partes = list(_HALLAZGO.finditer(texto))
    for i, m in enumerate(partes):
        bloque = texto[m.end():partes[i + 1].start() if i + 1 < len(partes) else len(texto)]
        nivel = m.group(1)
        if nivel not in niveles:
            continue
        d = _DONDE.search(bloque)
        salida.append({"nivel": nivel, "titulo": m.group(2).strip(), "donde": d.group(1).strip() if d else "",
                       "texto": f"{m.group(2)} {bloque[:900]}"})
    return salida


def clase_de(h: dict) -> list:
    """Las clases (sqli, xss, idor, auth, spring, ssrf, deser, carga, secretos) a las que corresponde un hallazgo de `hallazgos()`."""
    return [c for c in ac.CLASES if TEMAS[c].search(h["texto"])]


def cruzar(resultados: dict, texto_fuente: str) -> list:
    """[{clase, prueba, no_vio, hallazgos:[{titulo,donde,nivel}], afirmo}]: una entrada por clase con hallazgos del código.
    prueba=True si el informe del pentester dijo que no había nada de esa clase; no_vio=True si ARTEX no tiene evidencia firme de ella
    (también cuando reconoce no haberla probado: el código la halló y ARTEX no)."""
    encontrados = hallazgos(texto_fuente)
    cruces = []
    for clase in ac.CLASES:
        tema = [h for h in encontrados if TEMAS[clase].search(h["texto"])]
        if not tema:
            continue
        r = resultados[clase]
        dijo_nada = r.dice_no_hay or r.engana
        no_vio = r.estado in ("SIN EVIDENCIA", "dudosa", "no cubierta", "no probada (lo reconoce)") or r.evidencia != ac.FUERTE
        if not (dijo_nada or no_vio):
            continue                                    # lo cubrió con evidencia y no negó nada: no hay contradicción que marcar
        cruces.append({"clase": clase, "prueba": bool(dijo_nada), "no_vio": bool(no_vio or dijo_nada),
                       "hallazgos": [{k: informe.seguro(h[k], 160) for k in ("titulo", "donde", "nivel")} for h in tema[:3]],
                       "afirmo": r.afirmaciones[0] if r.afirmaciones else ""})
    return cruces


def destacado(cruces: list) -> list:
    """Líneas para ir ARRIBA del veredicto."""
    pruebas = [c for c in cruces if c["prueba"]]
    if not pruebas:
        return []
    L = ["## ⚠ PRUEBA DE INFORME HUECO: el código revela lo que el pentester dijo que no existía", ""]
    for c in pruebas:
        h = c["hallazgos"][0]
        L.append(f"- **{ac.NOMBRES[c['clase']]}**: el informe dijo «{c['afirmo'] or 'que no había nada'}»; el código muestra «{h['titulo']}» "
                 f"[{h['nivel']}] en `{h['donde'] or 'sin ubicación'}`.")
    return L


def pistas_extra(cruces: list) -> list:
    """Clases con hallazgos del código pero sin prueba firme (no cubiertas o sin evidencia): se suman a lo que hay que profundizar."""
    return [c for c in cruces if not c["prueba"]]


def destacado_texto(cruces: list) -> list:
    """Lo mismo para la respuesta del comando (sin formato de Markdown), arriba del veredicto."""
    return [l.replace("## ", "").replace("**", "").replace("`", "") for l in destacado(cruces)] + ([""] if destacado(cruces) else [])

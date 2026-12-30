"""Examen de /laboratorio fuente con apps hechas para ser vulnerables (OWASP Juice Shop, WebGoat, InsecureBankv2…).

Mide dos cosas: cuántos de los fallos DOCUMENTADOS de una app encuentra la revisión (cobertura) y cuántos hallazgos mete que nadie
documentó (ruido probable, a revisar a mano con una muestra). Solo lee: nada de la app se ejecuta, ni se instala, ni se importa.

    python -m core.x2.lab.examen <carpeta | espejo.git> [--verdad verdad.json | --juice challenges.yml] [--muestra N] [--salida informe.md]

Un espejo (`git clone --mirror`, sin archivos) se extrae con `git ls-tree` y `git cat-file` (sin filtros ni LFS) a una carpeta temporal: eso no ejecuta nada de la app.
Formato de verdad.json: {"app": "nombre", "fallos": [{"id": "...", "categoria": "inyeccion-sql" | ["a","b"] | [], "archivo": "src/**/*.js" (opcional),
"descripcion": "..."}]}. Sin «archivo», basta con un hallazgo de esa categoría en cualquier parte. Con categoria vacía: el fallo no tiene regla (ciego).
"""
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from core.x2.lab import catalogo, fuente, informe

MAX_VERDAD = 2_000_000
MAX_FALLOS = 5000
# Categorías de Juice Shop (campo `category` de su challenges.yml) -> categorías de Asia. Vacío: ninguna regla lo cubre.
MAPA_JUICE = {
    "injection": ["inyeccion-sql", "inyeccion-comandos", "inyeccion-plantillas"],
    "xss": ["xss"],
    "broken access control": ["control-acceso", "archivos"],
    "broken authentication": ["autenticacion-sesiones"],
    "cryptographic issues": ["cripto", "llaves-secretos"],
    "sensitive data exposure": ["registros-sensibles", "llaves-secretos", "configuracion", "archivos"],
    "security misconfiguration": ["configuracion", "transporte"],
    "vulnerable components": ["dependencias"],
    "insecure deserialization": ["deserializacion"],
    "improper input validation": [],
    "unvalidated redirects": [],
    "xxe": [],
    "security through obscurity": [],
    "miscellaneous": [],
    "observability failures": [],
    "broken anti automation": [],
}


def cargar_verdad(texto: str) -> tuple:
    """(nombre de la app, lista de fallos) desde un verdad.json; ValueError si no tiene el formato."""
    if len(texto) > MAX_VERDAD:
        raise ValueError("la verdad es demasiado grande")
    datos = json.loads(texto)
    if not isinstance(datos, dict) or not isinstance(datos.get("fallos"), list):
        raise ValueError("falta la lista «fallos»")
    fallos = []
    for f in datos["fallos"][:MAX_FALLOS]:
        if not isinstance(f, dict) or not f.get("id"):
            continue
        cats = f.get("categoria", [])
        cats = [cats] if isinstance(cats, str) and cats else (list(cats) if isinstance(cats, list) else [])
        malas = [c for c in cats if c not in catalogo.CATEGORIAS]
        if malas:
            raise ValueError(f"categoría desconocida: {malas[0]}")
        fallos.append({"id": str(f["id"])[:120], "categoria": cats, "archivo": str(f.get("archivo") or ""), "descripcion": str(f.get("descripcion", ""))[:200]})
    return str(datos.get("app", "app"))[:80], fallos


def desde_challenges_yml(texto: str) -> list:
    """Fallos de un challenges.yml de Juice Shop leído como texto (sin YAML ni código): `name:` y `category:` de cada reto.
    El formato se asumió de memoria: si no salen retos, el resultado viene vacío y el informe lo dice."""
    fallos, nombre = [], None
    for linea in texto.splitlines()[:200_000]:
        m = re.match(r"\s*(?:-\s*)?name:\s*['\"]?(.{1,120}?)['\"]?\s*$", linea)
        if m:
            nombre = m.group(1)
            continue
        m = re.match(r"\s*category:\s*['\"]?(.{1,60}?)['\"]?\s*$", linea)
        if m and nombre:
            clave = m.group(1).lower()
            fallos.append({"id": nombre, "categoria": MAPA_JUICE.get(clave, []), "archivo": "", "descripcion": f"categoría Juice Shop: {m.group(1)}"})
            nombre = None
    return fallos[:MAX_FALLOS]


def _coincide(h, fallo) -> bool:
    if h.categoria not in fallo["categoria"]:
        return False
    if not fallo["archivo"]:
        return True
    return any(fnmatch.fnmatchcase(l.rsplit(":", 1)[0], fallo["archivo"]) for l in (h.lugares or [h.archivo]))


def medir(r, fallos: list) -> dict:
    """Cobertura (fallos documentados con ≥ 1 hallazgo que coincide), ciegos (sin regla), fallados y hallazgos fuera de lo documentado."""
    por_categoria = {}
    hallados, ciegos, fallados = [], [], []
    for f in fallos:
        if not f["categoria"]:
            ciegos.append(f)
            continue
        if any(_coincide(h, f) for h in r.hallazgos):
            hallados.append(f)
        else:
            fallados.append(f)
        for c in f["categoria"][:1]:
            d = por_categoria.setdefault(c, [0, 0])
            d[1] += 1
            d[0] += f in hallados
    extras = [h for h in r.hallazgos if not any(_coincide(h, f) for f in fallos)]
    lineas = sum(len(v) for v in r.lineas.values())
    cubribles = len(hallados) + len(fallados)
    return {"documentados": len(fallos), "cubribles": cubribles, "hallados": len(hallados), "ciegos": len(ciegos), "fallados": fallados, "ciegos_lista": ciegos,
            "extras": extras, "hallazgos": len(r.hallazgos), "lineas": lineas, "por_categoria": por_categoria,
            "cobertura": (len(hallados) / cubribles) if cubribles else 0.0, "cobertura_total": (len(hallados) / len(fallos)) if fallos else 0.0,
            "ruido_por_mil_lineas": (len(extras) * 1000 / lineas) if lineas else 0.0}


def texto_examen(nombre: str, m: dict, muestra: int = 0) -> str:
    L = [f"# Examen de /laboratorio fuente con {informe.seguro(nombre, 80)}", "",
         "| Medida | Valor |", "|---|---|",
         f"| Fallos documentados | {m['documentados']} |",
         f"| Con alguna regla que podría verlos | {m['cubribles']} |",
         f"| Hallados | {m['hallados']} ({m['cobertura']:.0%} de los cubribles; {m['cobertura_total']:.0%} de todos) |",
         f"| Sin regla (ciegos por diseño) | {m['ciegos']} |",
         f"| Hallazgos en total | {m['hallazgos']} |",
         f"| Hallazgos fuera de lo documentado (ruido probable, o fallos reales no documentados) | {len(m['extras'])} |",
         f"| …por cada 1000 líneas leídas | {m['ruido_por_mil_lineas']:.2f} |", "",
         "## Por categoría (hallados / documentados)", ""]
    for c, (a, b) in sorted(m["por_categoria"].items()):
        L.append(f"- {c}: {a} / {b}")
    if m["fallados"]:
        L += ["", "## Documentados que no encontró (con regla que podría verlos)", ""] + [f"- {informe.seguro(f['id'], 120)} → {', '.join(f['categoria'])}" for f in m["fallados"][:40]]
    if m["ciegos_lista"]:
        L += ["", "## Documentados sin regla (lo que queda ciego)", ""] + [f"- {informe.seguro(f['id'], 120)} ({informe.seguro(f['descripcion'], 160)})" for f in m["ciegos_lista"][:40]]
    por_regla = {}
    for h in m["extras"]:
        por_regla[h.regla] = por_regla.get(h.regla, 0) + 1
    if por_regla:
        L += ["", "## De qué reglas vienen los hallazgos no documentados", ""] + [f"- {k}: {v}" for k, v in sorted(por_regla.items(), key=lambda kv: -kv[1])]
    if muestra and m["extras"]:
        L += ["", f"## Muestra de {min(muestra, len(m['extras']))} hallazgos no documentados (para decidir a mano si son ruido)", ""]
        paso = max(1, len(m["extras"]) // muestra)
        for h in m["extras"][::paso][:muestra]:
            L.append(f"- [{h.regla}] `{informe.seguro(h.archivo, 100)}:{h.linea}` {informe.seguro(h.fragmento, 100)}")
    L += ["", "Nota: «fuera de lo documentado» no es lo mismo que «falso positivo»: una app vulnerable tiene más fallos de los que documenta. "
          "El ruido real se mide revisando la muestra a mano."]
    return "\n".join(L) + "\n"


ENTORNO_GIT = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_LFS_SKIP_SMUDGE": "1", "GIT_TERMINAL_PROMPT": "0", "GIT_ATTR_NOSYSTEM": "1"}
MAX_BLOB = 1024 * 1024


def _git(espejo: Path, *args, entrada: bytes = None) -> bytes:
    import os
    # Sin configuración del sistema ni del usuario (no hay filtros ni LFS) y sin `archive`/`checkout`, que sí aplican filtros smudge del repo.
    proceso = subprocess.run(["git", "--git-dir", str(espejo), "-c", "core.fsmonitor=false", *args], input=entrada, capture_output=True, timeout=900,
                             check=False, env={**os.environ, **ENTORNO_GIT})
    if proceso.returncode != 0:
        raise OSError("git falló: " + proceso.stderr.decode("utf-8", "replace")[:200])
    return proceso.stdout


def ruta_segura(nombre: str) -> bool:
    return bool(nombre) and not nombre.startswith(("/", "\\")) and ":" not in nombre and "\\" not in nombre and not any(p in ("..", "") for p in nombre.split("/"))


def extraer_espejo(espejo: Path, destino: Path) -> int:
    """Saca de HEAD los archivos que Asia sabe leer (código y configuración) con `git ls-tree` + `git cat-file --batch`: leen los objetos tal cual,
    sin filtros smudge, sin LFS y sin configuración del sistema. Sin enlaces ni submódulos, sin archivos de más de 1 MB. Devuelve cuántos extrajo."""
    listado = _git(espejo, "ls-tree", "-r", "-z", "--full-tree", "HEAD").split(b"\0")
    pedidos = []
    for entrada in listado:
        if not entrada or b"\t" not in entrada:
            continue
        meta, _, ruta = entrada.partition(b"\t")
        modo, tipo, sha = meta.decode("ascii", "replace").split()[:3]
        nombre = ruta.decode("utf-8", "replace")
        if tipo != "blob" or modo not in ("100644", "100755") or not ruta_segura(nombre) or not re.fullmatch(r"[0-9a-f]{40,64}", sha):
            continue
        if fuente.lenguaje_de(Path(nombre)) or fuente._es_llave(Path(nombre).name):
            pedidos.append((sha, nombre))
    if not pedidos:
        return 0
    salida = _git(espejo, "cat-file", "--batch", entrada="".join(f"{sha}\n" for sha, _ in pedidos).encode("ascii"))
    base = (destino / "src")
    n, pos = 0, 0
    for sha, nombre in pedidos:
        fin = salida.index(b"\n", pos)
        cabecera = salida[pos:fin].decode("ascii", "replace").split()
        if len(cabecera) < 3 or cabecera[1] != "blob":
            pos = fin + 1
            continue
        tam = int(cabecera[2])
        datos = salida[fin + 1:fin + 1 + tam]
        pos = fin + 1 + tam + 1
        if tam > MAX_BLOB or fuente._es_llave(Path(nombre).name):
            continue                                     # ni archivos enormes ni llaves: no se copian
        ruta = (base / nombre).resolve()
        if not ruta.is_relative_to(base.resolve()):
            continue
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_bytes(datos)
        n += 1
    base.mkdir(parents=True, exist_ok=True)
    return n


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    opciones = {"--verdad": None, "--juice": None, "--muestra": "0", "--salida": None}
    pos = []
    while argv:
        a = argv.pop(0)
        if a in opciones:
            if not argv:
                print(f"Falta el valor de {a}")
                return 2
            opciones[a] = argv.pop(0)
        else:
            pos.append(a)
    if len(pos) != 1:
        print(__doc__)
        return 2
    origen = Path(pos[0])
    if not origen.exists():
        print("No existe esa carpeta.")
        return 2
    nombre = origen.name.removesuffix(".git")
    temporal = None
    try:
        carpeta = origen
        if origen.is_dir() and (origen / "HEAD").is_file() and (origen / "objects").is_dir():
            temporal = Path(tempfile.mkdtemp(prefix="asia_examen_"))
            print(f"Extraigo HEAD de {origen.name} con git ls-tree/cat-file ({extraer_espejo(origen, temporal)} entradas)…")
            carpeta = temporal / "src"
        fallos, app = [], nombre
        if opciones["--verdad"]:
            app, fallos = cargar_verdad(Path(opciones["--verdad"]).read_text(encoding="utf-8"))
        elif opciones["--juice"]:
            fallos = desde_challenges_yml(Path(opciones["--juice"]).read_text(encoding="utf-8"))
            if not fallos:
                print("Aviso: no encontré retos en ese archivo (¿cambió el formato?). No mido cobertura.")
        r = fuente.analizar(carpeta)
        m = medir(r, fallos)
        texto = texto_examen(app, m, int(opciones["--muestra"] or 0))
        if opciones["--salida"]:
            Path(opciones["--salida"]).write_text(texto, encoding="utf-8")
            print(f"Informe: {opciones['--salida']}")
        print(texto)
        return 0
    finally:
        if temporal:
            shutil.rmtree(temporal, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())

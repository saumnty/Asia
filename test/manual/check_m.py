"""Tareas de prueba para medir a M (el modo maratón de 2.0) frente a un modelo directo.

Valida y lista las tareas de test/manual/check_m_tasks/*.json y, con --modo local,
las corre con M (core.maraton) y un modelo de Ollama local; openrouter y directo
quedan para 2.x (código 2):

    .venv\\Scripts\\python.exe test\\manual\\check_m.py --listar
    .venv\\Scripts\\python.exe test\\manual\\check_m.py --validar
    .venv\\Scripts\\python.exe test\\manual\\check_m.py --modo local --tarea 03_slugify
    .venv\\Scripts\\python.exe test\\manual\\check_m.py --validar --carpeta otra\\carpeta

Cada tarea trae archivos_iniciales (lo que ve el modelo), archivos_verificacion
(tests ocultos que se copian solo al verificar), criterio_exito (todos deben
cumplirse) y pasos_esperados (para medir "hasta dónde llegó"). Ver
validar_tarea() para el esquema completo.

Cada corrida deja el resultado en logs/checks/check_m_<fecha>.json (o en --out): una
lista de ResultadoTarea (con tokens y tiempo; usd queda en 0 en local), cuántas
veces se preguntó por ejecutar código de M y un resumen, p. ej.
    {"modo": "local", "modelo": "qwen2.5-coder:7b", "fecha": "2026-11-11T22:00",
     "preguntas_pytest": 31, "tareas": [...],
     "resumen": {"exitos": 7, "de": 10, "fraccion_media": 0.81, "tokens": 41230,
                 "usd": 0.0, "tiempo_s": 5400}}
"""
import argparse
import json
import re
import subprocess
import sys
import tempfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

# La consola de Windows (cp1252) no tiene emojis ni "≤": que imprimirlos no tumbe el check.
for _flujo in (sys.stdout, sys.stderr):
    if hasattr(_flujo, "reconfigure"):
        _flujo.reconfigure(encoding="utf-8", errors="replace")

CARPETA_TAREAS = Path(__file__).resolve().parent / "check_m_tasks"

CATEGORIAS = ("bug", "funcion", "refactor", "script", "lectura", "larga")
DIFICULTADES = ("facil", "media", "dificil")
MODOS = ("local", "openrouter", "directo")
TIPOS_CRITERIO = ("pytest", "comando", "archivo_contiene")

OBLIGATORIAS = (
    "id", "titulo", "prompt", "categoria", "dificultad", "archivos_iniciales",
    "criterio_exito", "pasos_esperados", "tope_pasos", "tope_tokens",
    "modos_aplicables",
)
OPCIONALES = ("archivos_verificacion",)

_RE_ID = re.compile(r"^[a-z0-9_]+$")
_SIN_VALOR = object()


@dataclass
class ResultadoTarea:
    """Resultado de correr una tarea (evaluar y correr_tarea; tokens, usd y sobrecosto aún sin medir).

    exito: si se cumplieron todos los criterios de criterio_exito.
    pasos_ok / pasos_total: pasos seguidos desde el primero cuyo criterio se
        cumple (los pasos con criterio null cuentan si el siguiente se cumple);
        fraccion = pasos_ok / pasos_total; ultimo_ok = descripcion del último.
    pasos_usados, tokens_entrada, tokens_salida, usd, tiempo_s: consumo real.
    motivo_fin: exito | tope_pasos | tope_tokens | error | escalera_agotada.
    sobrecosto: Asia frente al modo directo en la misma tarea
        ({"tokens_extra", "usd_extra", "fraccion"}); None si no hubo corrida directa.
    """
    id: str
    exito: bool = False
    pasos_ok: int = 0
    pasos_total: int = 0
    fraccion: float = 0.0
    ultimo_ok: Optional[str] = None
    pasos_usados: int = 0
    tokens_entrada: int = 0
    tokens_salida: int = 0
    usd: float = 0.0
    tiempo_s: float = 0.0
    motivo_fin: str = "error"
    sobrecosto: Optional[dict] = field(default=None)


# ---------------------------------------------------------------- validación

def _corto(valor):
    texto = repr(valor)
    return texto if len(texto) <= 40 else texto[:37] + "..."


def _err(nombre, ruta, que, valor=_SIN_VALOR):
    sufijo = "" if valor is _SIN_VALOR else f" (vino {_corto(valor)})"
    return f"{nombre}: {ruta}: {que}{sufijo}"


def _es_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _es_lista_str(v):
    return isinstance(v, list) and all(isinstance(x, str) for x in v)


def _ruta_invalida(ruta):
    """Devuelve el motivo si la ruta no es relativa y con '/', o None si es válida."""
    if not isinstance(ruta, str) or not ruta:
        return "debe ser una ruta no vacía"
    if "\\" in ruta:
        return "debe usar / como separador"
    if ruta.startswith("/") or re.match(r"^[A-Za-z]:", ruta):
        return "debe ser relativa, no absoluta"
    partes = ruta.split("/")
    if ".." in partes:
        return "no puede contener .."
    if "" in partes:
        return "no puede tener segmentos vacíos"
    return None


def _validar_archivos(nombre, ruta, valor):
    errores = []
    if not isinstance(valor, dict):
        return [_err(nombre, ruta, "debe ser un dict ruta -> contenido", valor)]
    for k, contenido in valor.items():
        motivo = _ruta_invalida(k)
        if motivo:
            errores.append(_err(nombre, f"{ruta}[{k!r}]", motivo, k))
        if not isinstance(contenido, str):
            errores.append(_err(nombre, f"{ruta}[{k!r}]", "el contenido debe ser str", contenido))
    return errores


def _validar_criterio(nombre, ruta, c):
    if not isinstance(c, dict):
        return [_err(nombre, ruta, "debe ser un objeto", c)]
    tipo = c.get("tipo", _SIN_VALOR)
    if tipo is _SIN_VALOR:
        return [_err(nombre, f"{ruta}.tipo", "falta el campo")]
    if tipo not in TIPOS_CRITERIO:
        return [_err(nombre, f"{ruta}.tipo",
                     "debe ser pytest, comando o archivo_contiene", tipo)]
    errores = []
    if tipo == "pytest":
        permitidas = {"tipo", "args"}
        args = c.get("args")
        if not _es_lista_str(args) or not args:
            errores.append(_err(nombre, f"{ruta}.args", "debe ser una lista no vacía de str", args))
    elif tipo == "comando":
        permitidas = {"tipo", "cmd", "codigo", "salida_contiene"}
        cmd = c.get("cmd")
        if not _es_lista_str(cmd) or not cmd:
            errores.append(_err(nombre, f"{ruta}.cmd", "debe ser una lista no vacía de str", cmd))
        elif cmd[0] not in ("python", "python3"):
            errores.append(_err(nombre, f"{ruta}.cmd[0]", "debe ser python (no se corren otros programas)", cmd[0]))
        if not _es_int(c.get("codigo")):
            errores.append(_err(nombre, f"{ruta}.codigo", "debe ser un entero", c.get("codigo")))
        if "salida_contiene" in c and not isinstance(c["salida_contiene"], str):
            errores.append(_err(nombre, f"{ruta}.salida_contiene", "debe ser str",
                                c["salida_contiene"]))
    else:
        permitidas = {"tipo", "ruta", "texto", "regex", "min_coincidencias"}
        motivo = _ruta_invalida(c.get("ruta"))
        if motivo:
            errores.append(_err(nombre, f"{ruta}.ruta", motivo, c.get("ruta")))
        tiene_texto, tiene_regex = "texto" in c, "regex" in c
        if tiene_texto == tiene_regex:
            errores.append(_err(nombre, ruta, "debe llevar texto o regex, uno solo"))
        elif tiene_texto and (not isinstance(c["texto"], str) or not c["texto"]):
            errores.append(_err(nombre, f"{ruta}.texto", "debe ser str no vacío", c["texto"]))
        elif tiene_regex:
            if not isinstance(c["regex"], str) or not c["regex"]:
                errores.append(_err(nombre, f"{ruta}.regex", "debe ser str no vacío", c["regex"]))
            else:
                try:
                    re.compile(c["regex"])
                except re.error as e:
                    errores.append(_err(nombre, f"{ruta}.regex",
                                        f"no compila ({e})", c["regex"]))
        if "min_coincidencias" in c:
            m = c["min_coincidencias"]
            if not _es_int(m) or m < 1:
                errores.append(_err(nombre, f"{ruta}.min_coincidencias",
                                    "debe ser un entero ≥ 1", m))
    for k in c:
        if k not in permitidas:
            errores.append(f"{nombre}: {ruta}: clave desconocida {k!r}")
    return errores


def _validar_criterios(nombre, ruta, lista):
    if not isinstance(lista, list) or not lista:
        return [_err(nombre, ruta, "debe ser una lista con al menos un criterio", lista)]
    errores = []
    for i, c in enumerate(lista):
        errores += _validar_criterio(nombre, f"{ruta}[{i}]", c)
    return errores


def validar_tarea(data, nombre):
    """Valida una tarea ya leída del JSON; devuelve la lista de errores (vacía si es válida).

    nombre es el nombre del archivo (p. ej. "03_slugify.json") y entra en cada mensaje.
    Esquema (todas las claves obligatorias salvo archivos_verificacion):
      id            ^[a-z0-9_]+$, igual al nombre del archivo sin .json
      titulo, prompt              str no vacíos
      categoria     bug | funcion | refactor | script | lectura | larga
      dificultad    facil | media | dificil
      archivos_iniciales / archivos_verificacion   dict ruta -> contenido (rutas
                    relativas con /, sin .. ni absolutas); iniciales puede ser {}
      criterio_exito  lista >= 1 de criterios (todos deben cumplirse)
      pasos_esperados lista >= 1 de {"descripcion": str, "criterio": criterio | null}
      tope_pasos, tope_tokens  int > 0; tope_pasos >= len(pasos_esperados)
      modos_aplicables  lista no vacía, sin repetidos, subconjunto de local/openrouter/directo
    Criterios: {"tipo": "pytest", "args": [...]}, {"tipo": "comando", "cmd": [...],
    "codigo": 0, "salida_contiene": "..."?} y {"tipo": "archivo_contiene", "ruta": "...",
    "texto" | "regex", "min_coincidencias"?}. Claves desconocidas son error.
    """
    if not isinstance(data, dict):
        return [f"{nombre}: debe ser un objeto JSON (vino {_corto(data)})"]
    errores = []
    for k in OBLIGATORIAS:
        if k not in data:
            errores.append(f"{nombre}: falta la clave {k!r}")
    for k in data:
        if k not in OBLIGATORIAS and k not in OPCIONALES:
            errores.append(f"{nombre}: clave desconocida {k!r}")

    if "id" in data:
        v = data["id"]
        esperado = nombre[:-5] if nombre.endswith(".json") else nombre
        if not isinstance(v, str) or not _RE_ID.match(v):
            errores.append(_err(nombre, "id", "debe cumplir ^[a-z0-9_]+$", v))
        elif v != esperado:
            errores.append(_err(nombre, "id", f"debe ser igual al nombre del archivo ({esperado})", v))
    for k in ("titulo", "prompt"):
        if k in data and (not isinstance(data[k], str) or not data[k].strip()):
            errores.append(_err(nombre, k, "debe ser un texto no vacío", data[k]))
    if "categoria" in data and data["categoria"] not in CATEGORIAS:
        errores.append(_err(nombre, "categoria", f"debe ser una de {', '.join(CATEGORIAS)}",
                            data["categoria"]))
    if "dificultad" in data and data["dificultad"] not in DIFICULTADES:
        errores.append(_err(nombre, "dificultad", f"debe ser una de {', '.join(DIFICULTADES)}",
                            data["dificultad"]))
    if "archivos_iniciales" in data:
        errores += _validar_archivos(nombre, "archivos_iniciales", data["archivos_iniciales"])
    if "archivos_verificacion" in data:
        errores += _validar_archivos(nombre, "archivos_verificacion", data["archivos_verificacion"])
    if "criterio_exito" in data:
        errores += _validar_criterios(nombre, "criterio_exito", data["criterio_exito"])

    n_pasos = None
    if "pasos_esperados" in data:
        pasos = data["pasos_esperados"]
        if not isinstance(pasos, list) or not pasos:
            errores.append(_err(nombre, "pasos_esperados",
                                "debe ser una lista con al menos un paso", pasos))
        else:
            n_pasos = len(pasos)
            for i, p in enumerate(pasos):
                ruta = f"pasos_esperados[{i}]"
                if not isinstance(p, dict):
                    errores.append(_err(nombre, ruta, "debe ser un objeto", p))
                    continue
                for k in p:
                    if k not in ("descripcion", "criterio"):
                        errores.append(f"{nombre}: {ruta}: clave desconocida {k!r}")
                d = p.get("descripcion")
                if not isinstance(d, str) or not d.strip():
                    errores.append(_err(nombre, f"{ruta}.descripcion",
                                        "debe ser un texto no vacío", d))
                if "criterio" not in p:
                    errores.append(_err(nombre, f"{ruta}.criterio", "falta el campo (puede ser null)"))
                elif p["criterio"] is not None:
                    errores += _validar_criterio(nombre, f"{ruta}.criterio", p["criterio"])

    for k in ("tope_pasos", "tope_tokens"):
        if k in data and (not _es_int(data[k]) or data[k] <= 0):
            errores.append(_err(nombre, k, "debe ser un entero > 0", data[k]))
    if (n_pasos and "tope_pasos" in data and _es_int(data["tope_pasos"])
            and 0 < data["tope_pasos"] < n_pasos):
        errores.append(_err(nombre, "tope_pasos", f"debe ser ≥ {n_pasos} (pasos_esperados)",
                            data["tope_pasos"]))

    if "modos_aplicables" in data:
        m = data["modos_aplicables"]
        if not isinstance(m, list) or not m:
            errores.append(_err(nombre, "modos_aplicables", "debe ser una lista no vacía", m))
        else:
            for i, x in enumerate(m):
                if x not in MODOS:
                    errores.append(_err(nombre, f"modos_aplicables[{i}]",
                                        f"debe ser uno de {', '.join(MODOS)}", x))
            if len(set(map(repr, m))) != len(m):
                errores.append(_err(nombre, "modos_aplicables", "no puede tener repetidos", m))
    return errores


def cargar_tareas(carpeta):
    """Lee y valida todos los *.json de la carpeta: devuelve (tareas, errores).

    Un JSON roto o un id repetido se informan como errores; las tareas con errores
    de validación no entran en la lista.
    """
    carpeta = Path(carpeta)
    tareas, errores, vistos = [], [], {}
    if not carpeta.is_dir():
        return [], [f"{carpeta}: la carpeta no existe"]
    for ruta in sorted(carpeta.glob("*.json")):
        try:
            data = json.loads(ruta.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            errores.append(f"{ruta.name}: JSON ilegible ({e})")
            continue
        errs = validar_tarea(data, ruta.name)
        if errs:
            errores += errs
            continue
        if data["id"] in vistos:
            errores.append(_err(ruta.name, "id", f"repetido (ya está en {vistos[data['id']]})",
                                data["id"]))
            continue
        vistos[data["id"]] = ruta.name
        tareas.append(data)
    return tareas, errores


# ---------------------------------------------------------------- verificación

TIEMPO_CRITERIO_S = 120


def materializar(archivos, carpeta):
    """Escribe {ruta: contenido} en carpeta (rutas ya validadas: relativas, sin ..)."""
    carpeta = Path(carpeta)
    for ruta, contenido in archivos.items():
        destino = carpeta / ruta
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(contenido, encoding="utf-8", newline="\n")


def _comando(cmd):
    """El intérprete de la sesión en lugar de "python" (el del .venv)."""
    return [sys.executable if i == 0 and c in ("python", "python3") else c for i, c in enumerate(cmd)]


def preguntar_consola():
    """ask para la terminal: Santiago responde cada pregunta a mano. Sin terminal (desatendido), None:
    lo que pregunta (las pruebas de M y los criterios que ejecutan su código) se niega."""
    if not getattr(sys.stdin, "isatty", lambda: False)():
        return None

    def ask(pregunta, detalle=""):
        print("\n" + pregunta + ("\n  " + detalle if detalle else ""))
        try:
            return input("sí / no > "), "texto"
        except EOFError:
            return None
    return ask


def _permiso_ejecutar(cmd, carpeta, ask):
    """B1.2: un criterio pytest o comando ejecuta el código que escribió M: pregunta cada vez (motor de
    permisos con origen M); sin ask, se niega. Devuelve "" si se permite o el motivo."""
    from core.permissions import PermissionEngine, Request

    engine = PermissionEngine(folders=[Path(carpeta)], attended=ask is not None, origin="M")
    texto = " ".join("python" if i == 0 and c == sys.executable else str(c) for i, c in enumerate(cmd))
    resultado = engine.authorize(Request("comando", "ejecutar", texto, origen="M",
                                         detalle=f"criterio de check_m: ejecuta el código que escribió M en {carpeta}"),
                                 ask)
    return "" if resultado.permitido else (resultado.mensaje or "negado")


def verificar_criterio(criterio, carpeta, ask=None):
    """(cumple, detalle) de un criterio en la carpeta. Sin modelo: lo decide el código. Los que ejecutan
    algo (pytest, comando) preguntan antes cada vez; sin ask, no corren y no se cumplen."""
    carpeta = Path(carpeta)
    tipo = criterio["tipo"]

    if tipo == "archivo_contiene":
        ruta = carpeta / criterio["ruta"]
        if not ruta.is_file():
            return False, f"no existe {criterio['ruta']}"
        texto = ruta.read_text(encoding="utf-8", errors="replace")
        if "texto" in criterio:
            n = texto.count(criterio["texto"])
        else:
            n = len(re.findall(criterio["regex"], texto, re.MULTILINE))
        minimo = criterio.get("min_coincidencias", 1)
        return n >= minimo, f"{n} coincidencias (mínimo {minimo}) en {criterio['ruta']}"

    if tipo == "pytest":
        cmd = [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", *criterio["args"]]
        esperado, contiene = 0, None
    else:
        cmd, esperado, contiene = _comando(criterio["cmd"]), criterio["codigo"], criterio.get("salida_contiene")

    negado = _permiso_ejecutar(cmd, carpeta, ask)
    if negado:
        return False, f"no se ejecutó (sin permiso: {negado})"
    try:
        r = subprocess.run(cmd, cwd=carpeta, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=TIEMPO_CRITERIO_S)
    except subprocess.TimeoutExpired:
        return False, f"pasó de {TIEMPO_CRITERIO_S} s"
    except OSError as e:
        return False, f"no se pudo correr ({e})"

    salida = (r.stdout or "") + (r.stderr or "")
    if r.returncode != esperado:
        ultima = [l for l in salida.splitlines() if l.strip()]
        return False, f"código {r.returncode} (esperado {esperado}): {ultima[-1][:150] if ultima else 'sin salida'}"
    if contiene is not None and contiene not in salida:
        return False, f"la salida no contiene {contiene!r}"
    return True, f"código {r.returncode}"


def verificar_exito(tarea, carpeta, ask=None):
    """(todos los criterios de criterio_exito se cumplen, detalles)."""
    detalles = [verificar_criterio(c, carpeta, ask) for c in tarea["criterio_exito"]]
    return all(ok for ok, _ in detalles), [d for _, d in detalles]


def hasta_donde_llego(tarea, carpeta, ask=None):
    """(pasos_ok, pasos_total, ultimo_ok): pasos seguidos desde el primero cuyo criterio se cumple;
    los pasos con criterio null cuentan si el siguiente con criterio se cumple."""
    pasos = tarea["pasos_esperados"]
    ok, sin_criterio, ultimo, fallo = 0, 0, None, False
    for paso in pasos:
        if paso["criterio"] is None:
            sin_criterio += 1
            continue
        cumple, _ = verificar_criterio(paso["criterio"], carpeta, ask)
        if not cumple:
            fallo = True
            break
        ok += sin_criterio + 1
        sin_criterio, ultimo = 0, paso["descripcion"]
    if not fallo and ok:
        ok += sin_criterio   # los pasos sin criterio del final cuentan si todo lo anterior se cumplió
    return ok, len(pasos), ultimo


def evaluar(tarea, carpeta, ask=None):
    """ResultadoTarea con éxito y "hasta dónde llegó" de lo que haya en carpeta (sin el consumo).
    Copia antes archivos_verificacion (los tests ocultos), como al final de una corrida."""
    ocultos = tarea.get("archivos_verificacion", {})
    previos = {r: (Path(carpeta) / r).read_text(encoding="utf-8") for r in ocultos if (Path(carpeta) / r).is_file()}
    materializar(ocultos, carpeta)
    try:
        exito, _ = verificar_exito(tarea, carpeta, ask)
        ok, total, ultimo = hasta_donde_llego(tarea, carpeta, ask)
    finally:
        # Los tests ocultos no se quedan en el sandbox: al retomar, el modelo no debe verlos.
        for ruta in ocultos:
            destino = Path(carpeta) / ruta
            if ruta in previos:
                destino.write_text(previos[ruta], encoding="utf-8", newline=chr(10))
            else:
                destino.unlink(missing_ok=True)
    if exito:
        ok = total   # si se cumplen todos los criterios de éxito, llegó al final
    return ResultadoTarea(id=tarea["id"], exito=exito, pasos_ok=ok, pasos_total=total,
                          fraccion=ok / total if total else 0.0, ultimo_ok=ultimo,
                          motivo_fin="exito" if exito else "error")


def correr_tarea(tarea, carpeta, builder, planner=None, plan_dado=False, splitter=None, log=print, ask=None):
    """Corre una tarea con M (core.maraton) en carpeta y la evalúa. builder/planner/splitter son las
    funciones de M (core.maraton.llm las arma sobre un modelo). Sin nadie presente: lo que M
    preguntaría (red, escribir fuera del sandbox, cada ejecución de pruebas) se niega."""
    import time

    from core.maraton import Marathon

    inicio = time.monotonic()
    pasos = [p["descripcion"] for p in tarea["pasos_esperados"]] if plan_dado else None
    m = Marathon(Path(carpeta), builder, planner=planner, splitter=splitter, planner_local=True,
                 max_builder_calls=tarea["tope_pasos"], log=log, ask=ask)
    corrida = m.run(tarea["titulo"], tarea["prompt"], pasos=pasos, files=tarea["archivos_iniciales"])
    resultado = evaluar(tarea, carpeta, ask)
    resultado.pasos_usados = corrida.pasos_usados
    resultado.tiempo_s = round(time.monotonic() - inicio, 1)
    if not resultado.exito:
        resultado.motivo_fin = corrida.motivo_fin if corrida.motivo_fin != "exito" else "error"
    return resultado


def chat_local(modelo=None):
    """El chat de M con el Ollama de esta máquina (core/maraton/modelo.py): se niega si ollama_host no es
    local (un Ollama en otra máquina cuenta como envío externo, fase G)."""
    from core.maraton.modelo import ChatLocal, ModeloNoLocal

    try:
        return ChatLocal(modelo=modelo)
    except ModeloNoLocal as error:
        raise SystemExit(str(error))


def resumen(resultados):
    n = len(resultados)
    return {"exitos": sum(r.exito for r in resultados), "de": n,
            "fraccion_media": round(sum(r.fraccion for r in resultados) / n, 2) if n else 0.0,
            "tokens": sum(r.tokens_entrada + r.tokens_salida for r in resultados), "usd": 0.0,
            "tiempo_s": round(sum(r.tiempo_s for r in resultados), 1)}


# ---------------------------------------------------------------- runner

def _listar(tareas):
    print(f"{'id':<24}{'categoria':<10}{'dificultad':<11}{'pasos':>5}{'tope':>6}  "
          f"{'modos':<26}titulo")
    for t in tareas:
        modos = ",".join(t["modos_aplicables"])
        print(f"{t['id']:<24}{t['categoria']:<10}{t['dificultad']:<11}"
              f"{len(t['pasos_esperados']):>5}{t['tope_pasos']:>6}  {modos:<26}{t['titulo']}")
    por_cat = Counter(t["categoria"] for t in tareas)
    resumen = ", ".join(f"{c}: {por_cat[c]}" for c in CATEGORIAS if por_cat[c])
    print(f"\n{len(tareas)} tareas ({resumen})")


def _correr(tareas, args, chat, ask=None):
    from core.maraton import llm
    from core.maraton.mediciones import contar_preguntas, guardar

    ask, preguntas = contar_preguntas(ask)
    trabajo = Path(args.trabajo or tempfile.mkdtemp(prefix="check_m_"))
    builder, planner, splitter = llm.builder(chat), llm.planner(chat), llm.splitter(chat)
    resultados = []
    for t in tareas:
        print(f"== {t['id']}: {t['titulo']}")
        uso = getattr(chat, "uso", None) or {}
        antes = (uso.get("tokens_in", 0), uso.get("tokens_out", 0))
        r = correr_tarea(t, trabajo / t["id"], builder, planner=None if args.plan_dado else planner,
                         plan_dado=args.plan_dado, splitter=splitter, log=lambda m: print("   " + m),
                         ask=ask)
        uso = getattr(chat, "uso", None) or {}
        r.tokens_entrada, r.tokens_salida = uso.get("tokens_in", 0) - antes[0], uso.get("tokens_out", 0) - antes[1]
        resultados.append(r)
        marca = "OK " if r.exito else "-- "
        print(f"{marca}{t['id']}: {r.pasos_ok}/{r.pasos_total} pasos ({r.fraccion:.0%}), "
              f"{r.pasos_usados} intentos, {r.tiempo_s} s, {r.motivo_fin}")
    res = resumen(resultados)
    print()
    print(f"{res['exitos']} de {res['de']} con éxito; hasta dónde llegó, en promedio: "
          f"{res['fraccion_media']:.0%}; carpetas en {trabajo}")
    from dataclasses import asdict

    ruta = guardar("check_m", {"modo": args.modo, "modelo": args.modelo or getattr(chat, "modelo", None),
                               "plan_dado": args.plan_dado, "preguntas_pytest": preguntas["pytest"],
                               "tareas": [asdict(r) for r in resultados], "resumen": res}, args.out)
    print(f"Resultado en {ruta}")
    return 0 if res["exitos"] == res["de"] else 1


_CONSOLA = object()


def main(argv=None, chat=None, ask=_CONSOLA):
    """`ask`: por defecto, la terminal (cada ejecución de pruebas se pregunta; sin terminal, se niega)."""
    parser = argparse.ArgumentParser(description="Tareas de prueba para M (el modo maratón de 2.0)")
    grupo = parser.add_mutually_exclusive_group()
    grupo.add_argument("--listar", action="store_true", help="tabla de tareas (por defecto)")
    grupo.add_argument("--validar", action="store_true", help="solo validar; código 1 si hay errores")
    grupo.add_argument("--modo", choices=MODOS, help="correr las tareas (hoy solo local)")
    parser.add_argument("--tarea", help="id de una sola tarea (con --modo)")
    parser.add_argument("--carpeta", default=str(CARPETA_TAREAS), help="carpeta con los .json")
    parser.add_argument("--modelo", help="modelo de Ollama (por defecto, ollama_model)")
    parser.add_argument("--plan-dado", action="store_true",
                        help="usar pasos_esperados como plan (mide solo al constructor)")
    parser.add_argument("--trabajo", help="carpeta donde se crean los sandboxes (por defecto, una temporal)")
    parser.add_argument("--out", help="el JSON del resultado (por defecto, en logs/checks/)")
    args = parser.parse_args(argv)

    tareas, errores = cargar_tareas(args.carpeta)
    if args.validar:
        for e in errores:
            print(e)
        if errores:
            return 1
        print(f"{len(tareas)} tareas válidas")
        return 0
    if errores:
        for e in errores:
            print(e)
        return 1
    if args.modo:
        if args.tarea and args.tarea not in {t["id"] for t in tareas}:
            print(f"no existe la tarea {args.tarea!r}")
            return 1
        if args.modo != "local":
            print(f"pendiente: el modo {args.modo} todavía no existe; queda para 2.x (solo local)")
            return 2
        seleccion = [t for t in tareas if args.modo in t["modos_aplicables"]
                     and (not args.tarea or t["id"] == args.tarea)]
        return _correr(seleccion, args, chat or chat_local(args.modelo),
                       preguntar_consola() if ask is _CONSOLA else ask)
    _listar(tareas)
    return 0


if __name__ == "__main__":
    sys.exit(main())

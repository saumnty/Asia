"""/m: el agente M desde Brain (B3 de 2.0, solo con el flag asia_2_0).

    /m plan <tarea>        propone los pasos (AgenteM: lee tu carpeta y no escribe nada en ella)
    /m hacer <tarea|id>    copia tu carpeta a un sandbox con git (Marathon), hace los pasos y te propone el diff
    /m retomar <id>        sigue una corrida desde el primer paso pendiente
    /m estado [id]         las corridas y planes recientes, o el detalle de uno

M nunca escribe en tu carpeta: lo que consigue queda como un parche que revisas y aplicas tú. Cada
ejecución de pytest se pregunta (B1.2) y un "no" para la corrida.

Lo de cada corrida vive en dos sitios:
- data/m/<id>/ (plan.json o maraton.json y cambios.patch), donde el código de M no puede escribir;
- el sandbox, en %LOCALAPPDATA%/Asia/m/<id>/. Va fuera del árbol de Asia a propósito: la guardia de las
  pruebas niega leer data/, y con el sandbox dentro tendría que quitar esa prohibición entera.
"""
import json
import re
import uuid
from datetime import datetime
from pathlib import Path

from core import paths
from core.atomic_write import write_json_atomic
from core.maraton import llm, trabajo
from core.maraton.agente import AgenteM, PlanM
from core.maraton.plan import PLAN_NAME, Plan, one_line
from core.maraton.runner import RESERVED_FILES, Marathon, StepFailed
from core.permissions.engine import se_ejecuta_solo

USO = ("Uso: /m plan <tarea> · /m hacer <tarea o id de un plan> · /m retomar <id> · /m estado [id]")
ID = re.compile(r"[0-9a-f]{12}")
META = "maraton.json"
PARCHE = "cambios.patch"
LINEAS_DIFF = 120
RECIENTES = 8
EXITO = "exito"
AVISO = "/m es experimental: revisa el diff antes de aplicar."


def manejar(texto: str, engine, carpeta, ask, settings, chat_factory=None, log=print) -> str:
    """La respuesta a "/m …". chat_factory() -> chat(prompt) crea el modelo solo si hace falta."""
    partes = (texto or "").strip().split(maxsplit=1)

    if not partes:
        return USO

    sub, resto = partes[0].lower(), partes[1].strip() if len(partes) > 1 else ""
    factory = chat_factory or _modelo_local(settings)
    # El aviso acompaña a toda respuesta de plan, hacer y retomar, también si fallan.
    avisar = sub in ("plan", "hacer", "retomar") and bool(resto)
    respuesta = _despachar(sub, resto, engine, carpeta, ask, settings, factory, log)
    return f"{respuesta}\n{AVISO}" if avisar else respuesta


def _despachar(sub, resto, engine, carpeta, ask, settings, factory, log) -> str:
    try:
        if sub == "plan" and resto:
            return planear(resto, engine, carpeta, ask, settings, factory)
        if sub == "hacer" and resto:
            return hacer(resto, engine, carpeta, ask, settings, factory, log)
        if sub == "retomar" and resto:
            return retomar(resto, engine, ask, factory, log)
        if sub == "estado":
            return estado(resto)
    except trabajo.CarpetaNoValida as error:
        return f"M: {error}."
    except StepFailed as error:
        return f"M se detuvo: {error}."
    except (OSError, ValueError, KeyError, RuntimeError) as error:
        return f"M no pudo seguir: {type(error).__name__}: {one_line(str(error))[:200]}"

    return USO


def _modelo_local(settings):
    def crear():
        from core.maraton.modelo import ChatLocal

        return ChatLocal(settings)

    return crear


# ------------------------------------------------------------ plan

def planear(tarea, engine, carpeta, ask, settings, factory) -> str:
    """Solo la lista de pasos (una llamada al modelo): nada se escribe en tu carpeta ni se ejecuta."""
    carpeta = trabajo.comprobar_carpeta(carpeta)
    agente = AgenteM(factory(), engine, carpeta, ask=ask, modo="plan", settings=settings)
    plan = agente.planear(tarea)
    lineas = [f"Plan {plan.id} ({len(plan.pasos)} pasos), sobre {carpeta.name}:"]
    lineas += [f"  {n}. {one_line(p.texto)}" for n, p in enumerate(plan.pasos, 1)]
    lineas.append(f"No he cambiado nada. Para hacerlo en un sandbox: /m hacer {plan.id}")
    lineas.append("Ojo: {0} es el id del plan. Al hacerlo, M crea una corrida con otro id (te lo digo entonces): "
                  "ese es el que va en /m retomar.".format(plan.id))
    return "\n".join(lineas)


# ------------------------------------------------------------ hacer y retomar

def carpeta_de(run_id: str) -> Path:
    return Path(paths.M_DIR) / run_id


def sandbox_de(run_id: str) -> Path:
    return Path(paths.M_WORK_DIR) / run_id


def _guardar_meta(meta: dict):
    ruta = carpeta_de(meta["id"]) / META
    ruta.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(ruta, meta, ensure_ascii=False, indent=2)


def _leer_meta(run_id: str) -> dict | None:
    ruta = carpeta_de(run_id) / META

    if not ruta.is_file():
        return None

    return json.loads(ruta.read_text(encoding="utf-8"))


def _plan_guardado(texto: str) -> PlanM | None:
    if not ID.fullmatch(texto) or not (carpeta_de(texto) / "plan.json").is_file():
        return None

    return PlanM.cargar(texto, paths.M_DIR)


def hacer(resto, engine, carpeta, ask, settings, factory, log) -> str:
    carpeta = trabajo.comprobar_carpeta(carpeta)
    plan = _plan_guardado(resto)

    if plan is None and not any(letra.isalpha() for letra in resto):
        return f"«{resto}» no describe una tarea. {USO}"

    if plan is None and ID.fullmatch(resto):
        return f"No tengo un plan {resto}. /m estado lista lo que hay."

    if plan is not None and Path(plan.carpeta) != carpeta:
        return f"El plan {resto} es de otra carpeta ({Path(plan.carpeta).name}): llama a Asia desde ella."

    tarea = plan.tarea if plan else resto
    pasos = [p.texto for p in plan.pasos] if plan else None
    # El modelo se crea antes de copiar: si no es local, no se toca nada.
    chat = factory()
    archivos, fuera = trabajo.copiar(engine, carpeta, settings, ask, reservados=RESERVED_FILES)
    run_id = uuid.uuid4().hex[:12]
    meta = {"id": run_id, "tarea": tarea, "carpeta": str(carpeta), "pasos": pasos, "base": None,
            "estado": "en curso", "pasos_ok": 0, "pasos_total": len(pasos or ()), "intentos": 0,
            "excluidos": fuera, "archivos": len(archivos), "plan": plan.id if plan else None,
            "creado": datetime.now().isoformat(timespec="seconds")}
    maraton = _maraton(run_id, engine, ask, chat, log)
    maraton.prepare(archivos)
    meta["base"] = maraton.head()
    _guardar_meta(meta)
    log(f"M {run_id}: copié {len(archivos)} archivos a su sandbox.")
    return _correr(maraton, meta)


def retomar(run_id, engine, ask, factory, log) -> str:
    meta = _leer_meta(run_id) if ID.fullmatch(run_id) else None

    if meta is None and _plan_guardado(run_id) is not None:
        return (f"{run_id} es el id de un plan, no de una corrida. Para hacerlo: /m hacer {run_id}; si esa corrida "
                "se cortó, /m retomar lleva el id de la corrida que te dijo /m hacer (/m estado las lista).")

    if meta is None:
        return f"No tengo una corrida {run_id}. /m estado lista lo que hay."

    if meta["estado"] == EXITO:
        return f"La corrida {run_id} ya terminó. El parche está en {carpeta_de(run_id) / PARCHE}"

    if not (sandbox_de(run_id) / ".git").is_dir():
        return f"El sandbox de {run_id} ya no está: vuelve a pedirlo con /m hacer."

    maraton = _maraton(run_id, engine, ask, factory(), log)
    meta["estado"] = "en curso"
    _guardar_meta(meta)
    return _correr(maraton, meta)


def _maraton(run_id, engine, ask, chat, log) -> Marathon:
    # planner_local: el mismo modelo local planea, construye y divide; no hay "modelo fuerte".
    return Marathon(sandbox_de(run_id), llm.builder(chat), engine=engine, ask=ask, planner=llm.planner(chat),
                    splitter=llm.splitter(chat), planner_local=True, log=log,
                    retomar_con=f"/m retomar {run_id}")


def _correr(maraton: Marathon, meta: dict) -> str:
    resultado = maraton.run(one_line(meta["tarea"])[:80], meta["tarea"], pasos=meta["pasos"])
    meta.update(estado=resultado.motivo_fin, pasos_ok=resultado.pasos_ok, pasos_total=resultado.pasos_total,
                intentos=meta["intentos"] + resultado.pasos_usados)
    _guardar_meta(meta)

    lineas = [resultado.reporte]
    lineas.append(f"Corrida {meta['id']}" + (" (hecha desde un plan; el id del plan no sirve para retomar)"
                                              if meta.get("plan") else "") + ".")

    if meta["excluidos"]:
        lineas.append(f"No copié {meta['excluidos']} archivo(s) (sin permiso, no eran texto o los usa M).")

    lineas.append(_propuesta(maraton, meta))

    if not resultado.exito:
        lineas.append(f"Para seguir donde quedó: /m retomar {meta['id']}")

    return "\n".join(lineas)


def _propuesta(maraton: Marathon, meta: dict) -> str:
    """El diff de lo que pasó las pruebas, guardado como parche. No se aplica."""
    diff = maraton.diff(meta["base"])
    destino = carpeta_de(meta["id"]) / PARCHE

    if not diff.strip():
        destino.unlink(missing_ok=True)
        return "No hay cambios que proponer: ningún paso pasó las pruebas con cambios."

    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(diff.encode("utf-8"))
    lineas = diff.splitlines()
    vista = lineas[:LINEAS_DIFF]

    if len(lineas) > LINEAS_DIFF:
        vista.append(f"… ({len(lineas) - LINEAS_DIFF} líneas más en el parche)")

    return "\n".join([
        "Cambios propuestos (solo lo que pasó las pruebas; no he tocado tu carpeta):",
        *_lista(maraton.changed(meta["base"])),
        "```diff", *vista, "```",
        f"Parche: {destino}",
        f'Para aplicarlo, revísalo y corre en {meta["carpeta"]}: git apply --ignore-whitespace "{destino}"',
    ])


def _lista(cambios) -> list:
    """Todos los archivos del parche, aunque la vista del diff se corte; se marca lo que se ejecuta solo."""
    nombres = {"A": "nuevo", "M": "cambia", "D": "se borra"}
    filas = []

    for estado_git, ruta in cambios:
        # Por su nombre (conftest.py, *.bat…) o por su carpeta (.vscode, .github, .claude…): la misma regla del motor.
        aviso = " ⚠ se ejecuta solo: revísalo con cuidado" if se_ejecuta_solo(ruta) else ""
        filas.append(f"  - {ruta} ({nombres.get(estado_git, estado_git)}){aviso}")

    return filas


# ------------------------------------------------------------ estado

def estado(run_id: str = "") -> str:
    if run_id:
        return _detalle(run_id)

    base = Path(paths.M_DIR)
    filas = []

    for carpeta in base.iterdir() if base.is_dir() else ():
        if not ID.fullmatch(carpeta.name):
            continue

        try:
            meta = _leer_meta(carpeta.name)

            if meta is not None:
                filas.append((meta["creado"], f"  {meta['id']} · hacer · {meta['estado']} · "
                                              f"{meta['pasos_ok']}/{meta['pasos_total']} pasos · "
                                              f"{one_line(meta['tarea'])[:60]}"))
                continue

            plan = _plan_guardado(carpeta.name)

            if plan is not None:
                filas.append((plan.creado, f"  {plan.id} · plan · {len(plan.pasos)} pasos · "
                                           f"{one_line(plan.tarea)[:60]}"))
        except (OSError, ValueError, KeyError, TypeError):
            filas.append(("", f"  {carpeta.name} · no pude leerlo"))

    if not filas:
        return "M no tiene planes ni corridas todavía."

    return "\n".join(["Lo último de M:", *[fila for _, fila in sorted(filas, reverse=True)[:RECIENTES]]])


def _detalle(run_id: str) -> str:
    meta = _leer_meta(run_id) if ID.fullmatch(run_id) else None

    if meta is None:
        plan = _plan_guardado(run_id)

        if plan is None:
            return f"No tengo nada con el id {run_id}."

        return "\n".join([f"Plan {plan.id} sobre {Path(plan.carpeta).name}: {one_line(plan.tarea)}",
                          *[f"  {n}. {one_line(p.texto)}" for n, p in enumerate(plan.pasos, 1)]])

    lineas = [f"Corrida {run_id} sobre {Path(meta['carpeta']).name}: {one_line(meta['tarea'])}",
              f"Estado: {meta['estado']} · {meta['intentos']} intentos"]
    sandbox = sandbox_de(run_id)

    # Mientras hay pasos pendientes, PLAN.md dice hasta dónde llegó.
    if (sandbox / PLAN_NAME).is_file():
        try:
            marcas = {"x": "hecho", "!": "parado", " ": "pendiente"}
            lineas += [f"  {n}. {one_line(p.texto)} — {marcas[p.estado]}"
                       for n, p in enumerate(Plan.load(sandbox).pasos, 1)]
        except (OSError, ValueError):
            lineas.append("  (no pude leer PLAN.md)")

    lineas.append(f"Sandbox: {sandbox}")

    if (carpeta_de(run_id) / PARCHE).is_file():
        lineas.append(f"Parche: {carpeta_de(run_id) / PARCHE}")

    return "\n".join(lineas)

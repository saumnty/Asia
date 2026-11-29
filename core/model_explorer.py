"""Explorador de modelos (solo lectura): qué modelos locales caben en este equipo.

No descarga nada, no toca la configuración y no llama a Ollama. Detecta el
hardware (RAM, GPU NVIDIA por nvidia-smi, memoria unificada de Jetson), aplica
una regla simple de "cabe" a un catálogo de orientación (config/defaults.json,
clave "model_catalog") y devuelve recomendaciones ordenadas. Los tamaños del
catálogo son aproximados: verifícalos en ollama.com antes de descargar.

Uso: .venv\\Scripts\\python.exe -m core.model_explorer [--uso code|chat|intent]
     [--ctx N] [--todos] [--json]
"""
import argparse
import json
import math
import os
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from core import programas

GIB = 1024 ** 3
_CUANT_ORDEN = {"Q8_0": 0, "Q5_K_M": 1, "Q4_K_M": 2}
_TECHO_CTX_MIN = 2048


@dataclass(frozen=True)
class Hardware:
    ram_total_gb: float
    ram_libre_gb: float | None
    vram_total_gb: float            # 0.0 sin GPU NVIDIA; en memoria unificada = ram_total_gb
    vram_libre_gb: float | None
    gpu_nombre: str | None
    nucleos_fisicos: int | None
    nucleos_logicos: int
    memoria_unificada: bool         # Jetson
    fuentes: dict                   # {"ram": "psutil|ctypes|proc|ninguna", "vram": "nvidia-smi|jetson|ninguna"}


@dataclass(frozen=True)
class Recommendation:
    modelo: str
    cuantizacion: str
    uso: tuple
    modo: str           # "gpu_completa" | "parcial" | "cpu" | "no_cabe"
    capas_gpu: int
    capas_total: int
    num_ctx: int
    kv_gb: float
    vram_gb: float
    ram_gb: float
    margen_gb: float    # lo que sobra en el recurso que limita (negativo si no cabe)
    lento: bool         # parcial con capas_gpu/capas_total < fraccion_gpu_minima
    nota: str


# ---------------------------------------------------------------- detección

def parse_nvidia_smi(texto):
    """Primera línea 'nombre, total MiB, libre MiB' -> (nombre, total_gb, libre_gb) o None."""
    try:
        for linea in (texto or "").splitlines():
            if not linea.strip():
                continue
            partes = linea.rsplit(",", 2)
            if len(partes) != 3 or not partes[0].strip():
                return None
            total = float(partes[1].strip()) / 1024
            libre = float(partes[2].strip()) / 1024
            return partes[0].strip(), round(total, 2), round(libre, 2)
    except (ValueError, TypeError):
        return None
    return None


def es_jetson(model_text, tegra_existe):
    """Pura: Jetson si existe /etc/nv_tegra_release o el modelo del device-tree lo dice."""
    if tegra_existe:
        return True
    return "jetson" in (model_text or "").lower()


def _ram_gb():
    """(total, libre, fuente) en GB; (0.0, None, 'ninguna') si nada funciona."""
    try:
        import psutil
        vm = psutil.virtual_memory()
        return vm.total / GIB, vm.available / GIB, "psutil"
    except Exception:
        pass
    try:
        if sys.platform == "win32":
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]
            st = MEMORYSTATUSEX()
            st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                return st.ullTotalPhys / GIB, st.ullAvailPhys / GIB, "ctypes"
        else:
            datos = {}
            for linea in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
                clave, _, valor = linea.partition(":")
                datos[clave] = float(valor.split()[0]) / (1024 ** 2)   # kB -> GB
            return datos["MemTotal"], datos.get("MemAvailable"), "proc"
    except Exception:
        pass
    return 0.0, None, "ninguna"


def _nucleos():
    logicos = os.cpu_count() or 1
    fisicos = None
    try:
        import psutil
        fisicos = psutil.cpu_count(logical=False)
    except Exception:
        pass
    return fisicos, logicos


def _jetson():
    try:
        tegra = Path("/etc/nv_tegra_release").exists()
    except Exception:
        tegra = False
    texto = None
    try:
        texto = Path("/proc/device-tree/model").read_text(encoding="utf-8", errors="ignore")
    except Exception:
        pass
    return es_jetson(texto, tegra)


def _nvidia_smi():
    try:
        programa = programas.buscar("nvidia-smi.exe" if os.name == "nt" else "nvidia-smi")
        if not programa:
            return None
        r = subprocess.run(
            [programa, "--query-gpu=name,memory.total,memory.free",
             "--format=csv,noheader,nounits"],
            timeout=5, capture_output=True, text=True)
        return parse_nvidia_smi(r.stdout)
    except Exception:
        return None


def detect_hardware():
    """Detecta el equipo sin lanzar nunca: lo que falla queda en 0/None."""
    ram_total, ram_libre, fuente_ram = _ram_gb()
    fisicos, logicos = _nucleos()
    unificada = _jetson()
    vram_total, vram_libre, nombre, fuente_vram = 0.0, None, None, "ninguna"
    if unificada:
        vram_total, vram_libre, fuente_vram = ram_total, ram_libre, "jetson"
    else:
        smi = _nvidia_smi()
        if smi:
            nombre, vram_total, vram_libre = smi
            fuente_vram = "nvidia-smi"
    return Hardware(
        ram_total_gb=round(ram_total, 2),
        ram_libre_gb=None if ram_libre is None else round(ram_libre, 2),
        vram_total_gb=vram_total, vram_libre_gb=vram_libre, gpu_nombre=nombre,
        nucleos_fisicos=fisicos, nucleos_logicos=logicos, memoria_unificada=unificada,
        fuentes={"ram": fuente_ram, "vram": fuente_vram})


# ------------------------------------------------------------------ cálculo

def _ctx_efectivo(modelo, num_ctx):
    return max(1, min(int(num_ctx), int(modelo.get("ctx_max", num_ctx))))


def kv_gb(modelo, num_ctx, kv_type, params):
    """GB de caché KV: MiB por 1k en f16 x factor del tipo x contexto (recortado a ctx_max)."""
    ctx = _ctx_efectivo(modelo, num_ctx)
    factor = params["kv_factor"][kv_type]
    return modelo["kv_mib_por_1k_f16"] * factor * ctx / 1024 / 1024


def evaluar(hw, modelo, cuant, num_ctx, params):
    """Aplica la regla de "cabe" (todo en GB) a un modelo, cuantización y contexto."""
    ctx = _ctx_efectivo(modelo, num_ctx)
    kv = kv_gb(modelo, ctx, params.get("kv_cache_type", "q8_0"), params)
    peso = modelo["cuantizaciones"][cuant]
    total = peso + kv
    capas = int(modelo["capas"])
    gpu_overhead = params["gpu_overhead_gb"]
    cpu_overhead = params["cpu_overhead_gb"]
    ram_util = hw.ram_total_gb - params["ram_reserva_gb"]
    capas_gpu, vram, ram, lento = 0, 0.0, 0.0, False

    if hw.memoria_unificada:
        usable = hw.ram_total_gb - params["unificada_reserva_gb"]
        necesario = total + gpu_overhead
        margen = usable - necesario
        if margen >= 0:
            modo, capas_gpu, vram = "gpu_completa", capas, total
        else:
            modo = "no_cabe"
    elif hw.vram_total_gb > 0:
        vram_util = hw.vram_total_gb - params["vram_reserva_gb"] - gpu_overhead
        if total <= vram_util:
            modo, capas_gpu, vram, margen = "gpu_completa", capas, total, vram_util - total
        else:
            por_capa = total / capas
            capas_gpu = max(0, math.floor(vram_util / por_capa))
            vram = capas_gpu * por_capa
            ram = total - vram + cpu_overhead
            margen = ram_util - ram
            if margen >= 0:
                modo = "parcial"
                lento = capas_gpu / capas < params["fraccion_gpu_minima"]
            else:
                modo = "no_cabe"
    else:
        ram = total + cpu_overhead
        margen = ram_util - ram
        if margen >= 0:
            modo, lento = "cpu", True
        else:
            modo = "no_cabe"

    nota = ""
    if modo != "gpu_completa" and (hw.memoria_unificada or hw.vram_total_gb > 0):
        mx = max_ctx_que_cabe(hw, modelo, cuant, params, modelo.get("ctx_max", ctx))
        if mx is not None:
            nota = f"gpu_completa con num_ctx <= {mx}"
    return Recommendation(
        modelo=modelo["ollama"], cuantizacion=cuant, uso=tuple(modelo.get("uso", ())),
        modo=modo, capas_gpu=capas_gpu, capas_total=capas, num_ctx=ctx,
        kv_gb=round(kv, 2), vram_gb=round(vram, 2), ram_gb=round(ram, 2),
        margen_gb=round(margen, 2), lento=lento, nota=nota)


def max_ctx_que_cabe(hw, modelo, cuant, params, tope):
    """Mayor potencia de 2 (desde 2048 hasta tope) con la que sale gpu_completa, o None."""
    mejor, ctx = None, _TECHO_CTX_MIN
    while ctx <= tope:
        if evaluar_modo(hw, modelo, cuant, ctx, params) == "gpu_completa":
            mejor = ctx
        ctx *= 2
    return mejor


def evaluar_modo(hw, modelo, cuant, num_ctx, params):
    """Solo el modo, sin calcular la nota (evita recursión con max_ctx_que_cabe)."""
    kv = kv_gb(modelo, num_ctx, params.get("kv_cache_type", "q8_0"), params)
    total = modelo["cuantizaciones"][cuant] + kv
    if hw.memoria_unificada:
        ok = total + params["gpu_overhead_gb"] <= hw.ram_total_gb - params["unificada_reserva_gb"]
    elif hw.vram_total_gb > 0:
        ok = total <= hw.vram_total_gb - params["vram_reserva_gb"] - params["gpu_overhead_gb"]
    else:
        ok = False
    return "gpu_completa" if ok else "otro"


def _num_ctx_de(modelo, settings, forzado):
    if forzado:
        return _ctx_efectivo(modelo, forzado)
    opciones = (settings.get("ollama_model_options") or {}).get(modelo["ollama"], {})
    ctx = opciones.get("num_ctx", settings.get("ollama_num_ctx", 4096))
    return _ctx_efectivo(modelo, ctx)


def _rango_modo(r):
    if r.modo == "gpu_completa":
        return 0
    if r.modo == "parcial" and not r.lento:
        return 1
    if r.modo == "no_cabe":
        return 3
    return 2


def recommend(hw, catalog, *, settings, uso=None, incluir_no_caben=False, num_ctx=None):
    """Lista de Recommendation ordenada: modo, luego parámetros desc, luego cuantización."""
    params = dict(settings["model_explorer"])
    params["kv_cache_type"] = os.environ.get("OLLAMA_KV_CACHE_TYPE") or params["kv_cache_type"]
    salida = []
    for modelo in catalog.get("modelos", []):
        if uso and uso not in modelo.get("uso", ()):
            continue
        ctx = _num_ctx_de(modelo, settings, num_ctx)
        for cuant in modelo["cuantizaciones"]:
            r = evaluar(hw, modelo, cuant, ctx, params)
            if r.modo == "no_cabe" and not incluir_no_caben:
                continue
            salida.append((r, modelo["params_b"]))
    salida.sort(key=lambda x: (_rango_modo(x[0]), -x[1], _CUANT_ORDEN.get(x[0].cuantizacion, 9)))
    return [r for r, _ in salida]


# --------------------------------------------------------------------- CLI

def _cargar_settings():
    """defaults.json con settings.json encima (solo lectura)."""
    from core.paths import DEFAULTS_FILE, SETTINGS_FILE
    datos = json.loads(Path(DEFAULTS_FILE).read_text(encoding="utf-8"))
    try:
        datos.update(json.loads(Path(SETTINGS_FILE).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return datos


def main(argv=None):
    ap = argparse.ArgumentParser(description="Qué modelos locales caben en este equipo (solo lectura).")
    ap.add_argument("--uso", choices=["code", "chat", "intent"])
    ap.add_argument("--ctx", type=int, help="fuerza un num_ctx (no cambia la configuración)")
    ap.add_argument("--todos", action="store_true", help="incluye los que no caben")
    ap.add_argument("--json", action="store_true", help="vuelca la lista como JSON")
    args = ap.parse_args(argv)

    settings = _cargar_settings()
    hw = detect_hardware()
    recs = recommend(hw, settings["model_catalog"], settings=settings, uso=args.uso,
                     incluir_no_caben=args.todos, num_ctx=args.ctx)
    if args.json:
        print(json.dumps({"hardware": asdict(hw), "recomendaciones": [asdict(r) for r in recs]},
                         ensure_ascii=False, indent=2))
        return 0

    kv_type = os.environ.get("OLLAMA_KV_CACHE_TYPE") or settings["model_explorer"]["kv_cache_type"]
    print(f"RAM {hw.ram_total_gb} GB ({hw.fuentes['ram']}); VRAM {hw.vram_total_gb} GB "
          f"({hw.fuentes['vram']}); GPU {hw.gpu_nombre or '-'}; núcleos {hw.nucleos_fisicos}/{hw.nucleos_logicos}"
          f"{'; memoria unificada' if hw.memoria_unificada else ''}")
    print(f"num_ctx: {args.ctx or 'el de la configuración'}; kv_type: {kv_type}")
    actuales = {settings.get("ollama_model"): "(actual)", settings.get("intent_model"): "(actual)"}
    print(f"{'modelo':34} {'cuant':7} {'modo':13} {'capas':7} {'kv':>5} {'vram':>5} {'ram':>5} {'margen':>6}  nota")
    for r in recs:
        etiqueta = f"{r.modelo} {actuales.get(r.modelo, '')}".strip()
        print(f"{etiqueta:34} {r.cuantizacion:7} {r.modo:13} {r.capas_gpu}/{r.capas_total:<5} "
              f"{r.kv_gb:5.2f} {r.vram_gb:5.2f} {r.ram_gb:5.2f} {r.margen_gb:6.2f}  "
              f"{'LENTO ' if r.lento else ''}{r.nota}")
    print("Datos de orientación; verificar antes de descargar. No se descargó nada.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

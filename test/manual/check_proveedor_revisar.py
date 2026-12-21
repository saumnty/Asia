"""A mano: con TU settings.json real (solo lectura, solo asia_2_x y proveedores_2x) ¿/laboratorio revisar acepta a Claude?
No envía nada. Uso: .venv/Scripts/python.exe test/manual/check_proveedor_revisar.py"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

# La consola de Windows (cp1252) no tiene emojis ni "≤": que imprimirlos no tumbe el check.
for _flujo in (sys.stdout, sys.stderr):
    if hasattr(_flujo, "reconfigure"):
        _flujo.reconfigure(encoding="utf-8", errors="replace")

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

from core.x2.lab import revisar  # noqa: E402

real = json.loads((RAIZ / "config" / "settings.json").read_text(encoding="utf-8"))
brain = SimpleNamespace(settings={"asia_2_x": real.get("asia_2_x"), "proveedores_2x": real.get("proveedores_2x")})
proveedor, aviso = revisar.proveedor_seguro(brain)
print("proveedor aceptado:", proveedor is not None)
print("falta:", revisar.diagnostico_proveedor(brain) or "nada")
print(aviso or "(sin aviso)")

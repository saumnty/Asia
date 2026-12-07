"""Crea un DXF a partir de un JSON de figuras. Solo lee `entrada` y solo escribe `salida`; sin red."""
import json
import sys


def main(entrada: str, salida: str) -> int:
    try:
        import ezdxf
    except ImportError:
        print("Falta ezdxf (no está instalado). No se creó nada; instalarlo es decisión del usuario.")
        return 2

    with open(entrada, encoding="utf-8") as f:
        figuras = json.load(f)

    doc = ezdxf.new("R2010")
    espacio = doc.modelspace()

    for x, y, ancho, alto in figuras.get("rectangulos", []):
        espacio.add_lwpolyline([(x, y), (x + ancho, y), (x + ancho, y + alto), (x, y + alto)], close=True)

    for x, y, radio in figuras.get("circulos", []):
        espacio.add_circle((x, y), radio)

    for x1, y1, x2, y2 in figuras.get("lineas", []):
        espacio.add_line((x1, y1), (x2, y2))

    doc.saveas(salida)
    print(f"DXF guardado en {salida}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("uso: crear_plano.py <entrada.json> <salida.dxf>")
        sys.exit(1)
    sys.exit(main(sys.argv[1], sys.argv[2]))

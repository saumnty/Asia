"""Placa rectangular con cuatro taladros, en un DXF. Uso: placa.py <salida.dxf> [ancho alto radio margen] (mm)."""
import sys

import ezdxf


def dibujar(salida, ancho=100.0, alto=60.0, radio=3.0, margen=8.0):
    if not (0 < radio < margen and 2 * margen < min(ancho, alto)):
        raise SystemExit("medidas imposibles: radio < margen y 2*margen < ancho y alto")

    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 4                                  # milímetros
    doc.layers.add("PLACA", color=7)
    doc.layers.add("TALADROS", color=1)
    espacio = doc.modelspace()
    espacio.add_lwpolyline([(0, 0), (ancho, 0), (ancho, alto), (0, alto)], close=True, dxfattribs={"layer": "PLACA"})

    for x in (margen, ancho - margen):
        for y in (margen, alto - margen):
            espacio.add_circle((x, y), radio, dxfattribs={"layer": "TALADROS"})

    doc.saveas(salida)
    print(f"plano de {ancho:g} x {alto:g} mm con 4 taladros de radio {radio:g}")


if __name__ == "__main__":
    dibujar(sys.argv[1], *(float(a) for a in sys.argv[2:6]))

---
name: planos
description: Crea planos 2D sencillos (líneas, rectángulos, círculos y cotas) en un archivo DXF para abrir en AutoCAD o LibreCAD.
allowed-tools: python, read, write
---

# Planos con ezdxf

Skill de ejemplo (piloto de 2.x). Sirve para comprobar que Asia carga, audita y aísla una skill; **ezdxf no está
instalado**, y instalarlo es una decisión tuya.

## Cuándo usarla

Cuando el usuario pida un plano 2D sencillo: una pieza rectangular con agujeros, una planta de una habitación, un
marco con medidas.

## Cómo

1. Pide las medidas en milímetros si no las dio. Nunca las inventes.
2. Describe el plano como una lista de figuras en un JSON: `{"rectangulos": [[x, y, ancho, alto]], "circulos": [[x, y, radio]], "lineas": [[x1, y1, x2, y2]]}`.
3. Llama a `scripts/crear_plano.py <entrada.json> <salida.dxf>`. El script corre en el sandbox, solo lee la entrada y
   solo escribe la salida.
4. Dile al usuario dónde quedó el DXF y qué medidas usaste.

## Límites

- Solo 2D. Sin bloques, capas complejas ni texto con fuentes.
- Si falta ezdxf, el script lo dice y no hace nada más: no instales nada sin preguntar.

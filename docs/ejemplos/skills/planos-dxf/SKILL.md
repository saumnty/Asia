---
name: planos-dxf
description: Dibuja el plano DXF de una placa rectangular con taladros en las esquinas (ezdxf).
allowed-tools: python
---
# Planos DXF (skill piloto)

Usa `scripts/placa.py <salida.dxf> [ancho] [alto] [radio_taladro] [margen]` (medidas en mm) para generar el plano de
una placa: contorno en la capa PLACA y cuatro taladros en la capa TALADROS.

Necesita `ezdxf` ya instalado (requirements-planos.txt). La skill no instala nada ni usa la red.

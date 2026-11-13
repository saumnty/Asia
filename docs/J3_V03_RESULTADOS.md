# J3 v0.3: resultados (2026-11-12) y plan de v0.4

Prueba en `C:\AsiaVoz\wake_v03\prueba_v03`: 20 intentos «Oye Asia», `falsas_01.wav` (30 min de música) y
`falsas_02.wav` (15 min de habla del usuario, con «oye Alicia», «hoy hacía», «oye así»). Detalle por umbral y
tiempos de cada falsa: `paso5.json` en esa carpeta. Con 15 min, una sola falsa ya son 4/h.

## Aciertos y falsas por hora, por archivo

Aciertos: los tres modelos dan 20/20 de 0,50 a 0,95 (el pico más bajo de v0.2 es 0,995; el de l32, 0,992).

| Umbral | v0.2 f01 | v0.2 f02 | l32 f01 | l32 f02 | l64 f01 | l64 f02 |
|---|---|---|---|---|---|---|
| 0,50 | 20 | 44 | 0 | 20 | 2 | 20 |
| 0,60 | 16 | 36 | 0 | 16 | 2 | 20 |
| 0,70 | 14 | 28 | 0 | 12 | 2 | 20 |
| 0,75 | 12 | 28 | 0 | 8 | 2 | 20 |
| 0,80 | 12 | 28 | 0 | 8 | 2 | 20 |
| 0,85 | 8 | 24 | 0 | 8 | 2 | 16 |
| 0,90 | 8 | 24 | 0 | 8 | 2 | 16 |
| 0,95 | 6 | 24 | 0 | 8 | 2 | 16 |

Ningún modelo cumple (≥ 80 % y < 1 falsa/h en los dos archivos). El mejor es l32. Umbral propuesto, sin instalar: 0,90
(de 0,75 a 0,95 las falsas no cambian y los aciertos siguen en 20/20).

## v0.4

Solo cambian tus negativos difíciles y se reentrena en Colab B; el dataset de Piper (`bloques/` de Drive) no se regenera.
1. Graba negativos (ver la lista del reporte) con `check_wake.py --negativos N --frase "..." --carpeta C:\AsiaVoz\wake_v03\grabaciones`.
2. Vuelve a empaquetar con `empaquetar_mi_voz.py` y sube `mi_voz.zip` y el `empaquetar_mi_voz.py` de Drive.
3. En `entrenar_oye_asia.ipynb`: `DATASET = "v0.4"`, `MINE_COPIES_NEGATIVE = 40` y `LAYER_SIZE = 32` (la etiqueta nueva
   no reutiliza las características de v0.3: vuelve a aumentar, ~30 min). Luego, si quieres, 64 con las mismas.
4. Se puntúa sobre el mismo `prueba_v03` (más un `falsas_03.wav` nuevo, que nunca se entrena).

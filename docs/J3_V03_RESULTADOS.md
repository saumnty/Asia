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

## v0.4 (ajustado tras escuchar los recortes)

Lo que dispara l32 es habla, no ruido ni juego: en `falsas_02`, «oye/hoy + vocal»; en `falsas_03`, plática casual rápida, tuya y de Discord. Así que hacen falta negativos de **habla continua**, no solo frases trampa. El dataset de Piper (`bloques/` de Drive) no se regenera.

1. Habla tuya continua, sin decir «Oye Asia» (ver los comandos en el reporte): `check_wake.py --hablar MIN` graba en `C:\AsiaVoz\wake_v03\grabaciones\crudo\habla_NN.wav` y `cortar_negativos.py` la corta en clips de 10 s en `negativos\habla_llamada\`.
2. Frases trampa con `check_wake.py --negativos N --frase "..."`.
3. Vuelve a empaquetar con `empaquetar_mi_voz.py` y sube `mi_voz.zip` y el `empaquetar_mi_voz.py` de Drive.
4. En `entrenar_oye_asia.ipynb`: `DATASET = "v0.4"`, `MINE_COPIES_NEGATIVE = 40` y `LAYER_SIZE = 32` (la etiqueta nueva no reutiliza las características de v0.3: vuelve a aumentar, ~30 min).
5. Se puntúa sobre `prueba_v03` (`falsas_01..03`, nunca entrenadas) y sobre un `falsas_04.wav` nuevo. Con `comparar_wake.py --audios ... --tramos 5` se mide con la regla de tramos seguidos.

### Regla de tramos seguidos (`voice.wake_min_chunks`)

`Activations(min_chunks=N)` y `WakeListener(min_chunks=N)`; en la configuración de voz, `wake_min_chunks` (por defecto 1: sin cambio). Para probar N=5 sin instalar nada: `comparar_wake.py --audios CARPETA --tramos 5`. No está en `config/defaults.json`.

## Falsas con habla general (falsas_03, 30 min de Discord con juego) y ventanas seguidas

`falsas_03.wav` es solo prueba: no entra al entrenamiento. Falsas por hora, mismo audio y mismo conteo (refractario de 2 s):

| Umbral | v0.2 f03 | l32 f02 | l32 f03 | l64 f02 | l64 f03 |
|---|---|---|---|---|---|
| 0,50 | 292 | 20 | 24 | 20 | 92 |
| 0,70 | 256 | 12 | 18 | 20 | 74 |
| 0,90 | 182 | 8 | 16 | 16 | 48 |
| 0,95 | 136 | 8 | 16 | 16 | 40 |

l32 sigue siendo el mejor; l64 es peor con habla general (92/h contra 24/h a 0,5). Los recortes de 3 s (2 s antes y 1 s después de cada activación de l32 a 0,5) están en `C:\AsiaVoz\wake_v03\revisar\` con un `indice.json`.

### Cuántos tramos seguidos pasan el umbral (l32, tramos de 80 ms)

| | Tramos seguidos ≥ 0,5 por evento |
|---|---|
| 20 aciertos | 5, 6, 8, 9, 11, 11, 12, 13, 14, 15 (x7), 16 (x3) |
| falsas_02 (5 eventos) | 1, 1, 1, 3, **12** |
| falsas_03 (12 eventos) | 1, 1, 1, 2, 2, 2, 2, 2, 3, 3, 4, **6** |

Los aciertos sostienen la puntuación 0,4–1,3 s; casi todas las falsas son picos de 1–4 tramos. Pedir N tramos seguidos (medido solo sobre estas pruebas, así que puede estar ajustado a ellas):

| N | Aciertos | Falsas en 45 min (f02+f03) |
|---|---|---|
| 1 (hoy) | 20/20 | 17 |
| 5 | 20/20 | 2 (la de 12 y la de 6) |
| 7 | 18/20 | 1 (la de 12) |
| 8 | 18/20 | 1 (la de 12) |

## Falsas_04 (30 min de habla normal, nunca vista) con l32 y tramos seguidos

Medida solo con `falsas_04.wav` y los 20 aciertos de siempre (no se entrenó con ella). Resultado completo: `comparacion_f04_t1.json` (N=1) y `comparacion_f04_t5.json` (N=5) en `C:\AsiaVoz\wake_v03\prueba_v03`. Con 30 min, una falsa son 2/h.

| Umbral | N=1 aciertos | N=1 falsas | N=1 /h | N=5 aciertos | N=5 falsas | N=5 /h |
|---|---|---|---|---|---|---|
| 0,50 | 20/20 | 5 | 10 | 20/20 | 0 | 0 |
| 0,60 | 20/20 | 5 | 10 | 20/20 | 0 | 0 |
| 0,65 | 20/20 | 5 | 10 | 20/20 | 0 | 0 |
| 0,70 | 20/20 | 4 | 8 | 19/20 | 0 | 0 |
| 0,75 | 20/20 | 3 | 6 | 19/20 | 0 | 0 |
| 0,80 | 20/20 | 3 | 6 | 19/20 | 0 | 0 |
| 0,85 | 20/20 | 3 | 6 | 19/20 | 0 | 0 |
| 0,90 | 20/20 | 3 | 6 | 18/20 | 0 | 0 |
| 0,95 | 20/20 | 3 | 6 | 18/20 | 0 | 0 |

Sin tramos seguidos ningún umbral cumple (3 falsas hasta a 0,95). Con N=5, de 0,50 a 0,95 hay 0 falsas.

### Conclusión

**l32 + `wake_min_chunks` 5 + umbral 0,75**: 19/20 aciertos y 0 falsas en `falsas_04`. 0,65 dio 20/20 pero 1 falsa en `falsas_01`–`03` (75 min), y 0,75 deja margen sobre las falsas de pico alto a cambio de un acierto. No está instalado (`config/defaults.json` sin tocar hasta el tag v1.0); los pasos están en `docs/J3_INSTALAR.md`. **v0.4 queda en pausa.** Cautela: son 105 min de falsas en total y 1 evento son 0,6/h, así que "0 falsas" no demuestra ≤ 0,5/h; conviene confirmarlo en vivo (`check_wake --falsas 60`).

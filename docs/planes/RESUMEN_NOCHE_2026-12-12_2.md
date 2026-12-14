# Resumen del segundo maratón del sábado 12-dic-2026

El anterior (mismo día): `RESUMEN_NOCHE_2026-12-12.md`. Sin push, nada instalado, sin red real ni puertos;
`config/settings.json`, `defaults.json` y `memory/` sin tocar. Sonnet 5.5 hace todo; Opus 5.5 solo la revisión de la fase D.

## Fase A · Estabilidad (hecha)

| # | Qué | Commit |
|---|---|---|
| 1 | `test_sandbox.py`: la prueba comparaba **todas** las `asia_sandbox_*` del temporal del sistema, así que cualquier otro proceso que usara el sandbox a la vez la rompía. `SandboxRunner` acepta una raíz temporal propia y la prueba mira solo la suya; dos pruebas nuevas | `e2d6425` |

Causa **deducida del código y reproducida con un proceso vecino simulado**; no pude saber cuál era el otro proceso esa noche.

## Fase B · Limpieza y documentos (hecha)

| # | Qué | Commit |
|---|---|---|
| 2 | `PLAN.md` borrado; referencias arregladas en B8_ORDEN, B8_ACTIVACION, scripts/b8/README, 2_0_PLAN, 2_0_FALTA, hoja de ruta y CONTEXTO. Los reportes históricos se dejan como estaban; el `PLAN.md` de `/m` es otra cosa | `097fd4c` |
| 3 | INSTALAR_2.0, README, ARQUITECTURA, CONTEXTO y ROADMAP: flags apagados, Shannon, Dispositivos | `252f71a` |
| 4 | Cuaderno de voz: los 8 arreglos, **sin ejecutar nada** (7 pruebas nuevas en `test_colab_voz_propia.py`) | `ef70672` |
| 5 | Cuaderno del sistema: 7 borradores nuevos, índice y mapa | `7aa4643` |
| 6 | PRUEBAS_SEMANA: R1–R6 y N1–N4 paso a paso para PowerShell 5 | `078def4` |

**Ojo con el punto 4:** la hoja de ruta solo nombraba los arreglos; no encontré escrito qué falló en Colab. Los hice según
lo que cada nombre implica en el código. Ver «Necesita tu sí».

## Necesita tu sí
1. Cuaderno de voz: comparar mis 8 arreglos con lo que hiciste en Colab y decir cuál no coincide.
   - checkpoint ald: un archivo a medias se borra y se baja otra vez; se lee desde el disco de Colab.
   - espeakbridge: se comprueba tras compilar y se recompila si falta.
   - max_time: al reanudar se suma el tiempo ya guardado en el checkpoint (si no, la sesión 2 pararía enseguida).
   - Drive durante el entrenamiento: copia en un hilo, aunque no haya salida.
   - «Ejecutar todas»: `DELETE_AUDIO = False` por defecto y el `git clone` no falla al repetir.
   - val_mos: `mejor.ckpt` en Drive (otros ~850 MB); supuse que más alto es mejor.
   - mezcla + A/B: sección 5b, mezcla 0,7 contra tu voz sola.
   - inferencia: 0,5 / 1,35 / 0,6 escritos en el `.onnx.json`.

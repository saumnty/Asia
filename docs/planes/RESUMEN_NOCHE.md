# Resumen del maratón del sábado 12-dic-2026

El anterior: `RESUMEN_NOCHE_2026-12-11.md`. Sin push, nada instalado, `config/settings.json`, `defaults.json` y `memory/` sin tocar.
Modelos: Sonnet 5.5 hace todo el código y los documentos; Opus 5.5 solo en las revisiones de las fases C y F (ver cada fase).
Todo lo 2.x va detrás de `asia_2_x` y con datos simulados.

## Fase A · Arreglos pendientes (hecha)

| # | Qué | Commit | Estado |
|---|---|---|---|
| 1 | Identidad femenina: el prompt de sistema dice «una asistente», «eres mujer» y pide el femenino; registrado como decisión 9 en `2_0_PLAN.md`; `test_identidad_femenina.py` (prompt fijo y cadenas fijas de Asia sin masculino) | `38f829e` | pytest; **instrucción al modelo, no garantía** (R4). No existen respuestas fijas de identidad en el código |
| 2a | Fila de tabla o de código larga (> 240) ya no se parte en el corte forzado de la voz: espera al salto de línea | `16c5d44` | pytest |
| 2b | Respuesta cortada por el tope de tokens a media frase (tras un corte forzado de 160) termina en «…» antes del aviso. Lo ya mostrado no se reescribe | `16c5d44` | pytest |
| 3 | `--timing` escribe `logs/voz_diagnostico.jsonl`: segundos de generación, troceo, síntesis y reproducción, hitos y conteos. **Sin texto** (ni el mensaje del error: solo la clase). Sin `--timing` no escribe nada | `b8e3f48` | pytest; el cuelgue de 5 min **sigue sin reproducirse** |
| 4 | `PRUEBAS_SEMANA.md`: R1–R6 ya estaban; añadidos cómo leer el diagnóstico en R3 y los 5 pasos si R2 vuelve a fallar | ver `git log` | doc |
| 5 | `launcher.py:961`: ya estaba resuelto el 8-dic (`getattr(brain, "settings")`, ver `RESUMEN_NOCHE_2026-12-08_4.md`). Hallazgos de `RESUMEN_VIERNES_11DIC.md`: ninguno es barato y seguro (ver abajo) | – | sin cambios |

**Punto 5, qué dejé sin arreglar y por qué.**
- `/skills`, lectura de auditoría de `ya_permitido` sin bitácora: arreglarlo arriesga dejar una pregunta pendiente en `engine.check` (permisos). Se queda.
- Z4: `place_below` ya reintenta el «no siempre encima»; si los dos intentos fallan, la ventana queda «siempre encima». No hay forma barata de restaurarla sin una API que no se ha medido. Se queda.

## Decisiones tomadas
- Identidad: no inventé respuestas fijas nuevas; solo prompt y prueba.
- El diagnóstico de voz se escribe dos veces como mucho por respuesta (momento «turno» si la lectura sigue, y «lectura» al terminar).

## Necesita tu sí
1. R1 a R6 (`PRUEBAS_SEMANA.md`); V1c y V2a ❌ siguen bloqueando `b8-flag`.
2. Push: tuyo.

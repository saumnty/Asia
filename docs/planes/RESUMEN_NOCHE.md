# Resumen del maratón (8-dic, cuarto)

El anterior: `RESUMEN_NOCHE_2026-12-08_4.md`. Sin push, sin instalar ni descargar, ningún flag encendido.

## Pytest (en `2fcdde5`)

| Corrida | Resultado |
|---|---|
| Completo sin flag | 7131 passed, 2 skipped, rc=0 |
| Completo con `--asia-2-0` | 7131 passed, 2 skipped, rc=0 |

Después solo cambiaron documentos. `logs/permisos.jsonl` sigue en 717 líneas.

## Qué se hizo

| Punto | Estado |
|---|---|
| 1 | Voz (`asia_2_x`): «5º», «Juan 3:16» y «MX$5», un commit cada uno |
| 2 | Cuaderno: `voz.md`, `memoria_rag.md`, `ventanas_z4.md` e índice |
| 3 | Pruebas nuevas: pronunciación, «revisa el proyecto» / «código muerto» y clases del `.gitignore` |
| 4 | `INSTALAR_2.0.md`: `pypdf` ya va en requirements, repo *bare*, límites de M y de la búsqueda web |

## Sin verificar

- La voz no se ha oído.
- El cuaderno sale de leer el código. El riesgo del hilo de «Oye Asia» (si falla el micrófono, el hilo terminaría) no
  está reproducido.
- `INSTALAR_2.0.md`: no se instaló desde cero.
- Los huecos se buscaron por nombre, no con cobertura (no hay `coverage`). Quedan funciones internas de `core/rag/` sin
  prueba directa.
- Sin revisión de Opus: no cambió nada de seguridad ni de permisos.

## Decisiones tomadas

- «º» se lee como grados solo con pistas (temperatura, ángulo, giro, negativo, «bajo cero»); si no, ordinal.
- Una cita bíblica se dice «Juan 3, 16»; con el versículo empezando en cero («Juan 3:05») sigue siendo una hora.

## Necesita tu decisión

1. «Estamos a 5º» se lee «5 grados». Recomendado: dejarlo.
2. ¿Atrapar el error en el hilo de «Oye Asia» y avisar? Recomendado: sí.
3. ¿Das por buena la corrida de Wikipedia del 8-dic (fila 6 de `PRUEBAS_SEMANA.md`)? Recomendado: repetirla tú.
4. Lo que sigue abierto del anterior: cablear pulsar-y-hablar, `$` como pesos y `DECISIONES_PENDIENTES.md`.

## Modelos

Sonnet 5.5: todo.

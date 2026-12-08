# Resumen del maratón (8-dic, tercero)

El anterior: `RESUMEN_NOCHE_2026-12-08_3.md`. Sin push, sin instalar ni descargar, ningún flag encendido.

## Lista elegida para el punto 3 (escrita antes de empezar)

| Pieza | Por qué se puede sin ti | Cómo queda |
|---|---|---|
| Normalización para la voz: %, °C, unidades, horas, dinero, ordinales | Es texto a texto: se prueba sin audio | Detrás de `asia_2_x`; lo ya resuelto (km/h, 3/4, 24/7, siglas del diccionario) no se toca |
| Pulsar-y-hablar | La tecla y el micrófono se inyectan | Módulo simulado, sin gancho de teclado |
| Conversación seguida (~8 s tras responder) | Reloj y escucha se inyectan | Módulo simulado, sin cablear |

Fuera de la lista: Z2, estado y onda en `/ventana` y resultado verificado de apps ya estaban hechos (6-dic); falta
tu prueba a mano. Lo demás de la hoja de ruta pide instalar, red, hardware, un modelo real o una decisión tuya.

## Pytest (en `8d5e100`)

| Corrida | Resultado |
|---|---|
| Completo sin flag | 7097 passed, 2 skipped, rc=0 |
| Completo con `--asia-2-0` | 7097 passed, 2 skipped, rc=0 |

Después solo cambiaron documentos. `logs/permisos.jsonl` sigue en 717 líneas antes y después de pytest.

## Qué se hizo

| Punto | Estado |
|---|---|
| 1 | `launcher.py:961` y `enganchar()` ya estaban resueltos (nada que cambiar). Menores arregladas: el hook del delegado fallaba abierto; sesión del delegado dentro de un repo *bare*; el primer `/saber` híbrido avisa |
| 2 | Z4: la que estaba arriba (o bajo una «siempre encima») ya no vuelve al fondo; una segunda pasada si Windows no hizo caso |
| 3a | Normalización para la voz (`asia_2_x`) |
| 3b | Pulsar-y-hablar y conversación seguida: **módulo simulado** (`core/x2/voz_manos.py`) |
| 4 | `PRUEBAS_SEMANA.md`, Parte 5 (filas 52 a 58) y Orden único |
| 5 | Revisión de Opus y pytest completo |

## Revisión de Opus

| Hallazgo | Qué se hizo |
|---|---|
| Media: un número muy largo congelaba la lectura en voz (10 000 cifras, 18 s) | Arreglado |
| La conversación seguida podía pasar un «sí» a una pregunta salida mientras escuchaba | Arreglado; `hay_pendiente` es obligatorio |
| El repaso de Z4 no volvía a mirar «siempre encima» | Arreglado |
| El hook leía cp1252 y negaba rutas con tildes | Arreglado |
| El hook no tiene tiempo límite propio; si Claude Code corta un hook lento, podría dejar pasar | Abierto: no se sabe qué hace Claude Code al cortar |
| Un error de sintaxis o import del hook saldría con 1 | Abierto (las pruebas lo importan y lo corren) |
| «5º» se lee «quinto», «Juan 3:16» como hora, «MX$5» mal | Abierto: ambiguo, con `asia_2_x` |

## Sin verificar

- Nada probado a mano. Z4 solo con ventanas falsas: no está confirmado que la causa que viste sea la arreglada.
- La voz normalizada no se ha oído; las filas 52 a 54, 56 y 57 no se han corrido.
- Pulsar-y-hablar y conversación seguida: sin tecla, sin micrófono, sin comando.

## Decisiones tomadas

- Los arreglos de Z4 y del hook van sin flag: corrigen lo que ya existía. Lo nuevo (3a, 3b) va detrás de `asia_2_x`.
- `$` sin país se lee «pesos».
- 3a no pasa por el motor de permisos: solo cambia el texto que se oye.
- 3b: el motor está en `activar()`; quien lo cablee tiene que llamarlo antes.

## Necesita tu decisión

1. Cablear 3b: ¿qué tecla para pulsar-y-hablar, y la conversación seguida activa por comando? Recomendado: probar antes
   la voz de J4 que ya tienes y dejarlo simulado.
2. `$` como pesos. Recomendado: sí.
3. Lo que ya estaba en `DECISIONES_PENDIENTES.md` (A3, A6, A7, A8, B, C1, C2).

## Modelos

Sonnet 5.5: código, pruebas y documentos. Opus 5.5: una revisión de seguridad de solo lectura.

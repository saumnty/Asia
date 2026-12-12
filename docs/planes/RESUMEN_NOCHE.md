# Resumen del maratón nocturno (11 al 12-dic-2026)

El anterior: `RESUMEN_NOCHE_2026-12-08_6.md`. Sin push, nada instalado, `config/settings.json`, `defaults.json` y `memory/` sin tocar.
Modelos: Sonnet 5.5 hizo todo el código y los documentos; **Opus 5.5** (subagente) hizo solo la revisión de seguridad/voz del final.

## Pytest (sobre el código final, después de los arreglos de Opus; solo cambiaron documentos después)

| Corrida | Resultado |
|---|---|
| Completo sin flag | 7323 pasan, 2 saltadas, rc=0 (34:42) |
| Completo con `--asia-2-0` | 7323 pasan, 2 saltadas, rc=0 (35:18) |

## Parte 1 · Arreglos de tus pruebas (un commit cada uno, con pruebas)

| # | Qué | Commit | Estado |
|---|---|---|---|
| 1 y 2 | «repite/di tal cual X» (y «di te amo», «di te quiero»…) devuelve **solo X**, sin modelo (`core/eco.py`); frases como «repite lo que dije tal cual» o «di tal cual qué piensas» siguen al modelo | `9ea0cb7`, arreglos de Opus en el último commit de código | pytest; sin probar por ti |
| 3 | «di Te amo lo más alargado posible»: ver abajo | `3741498` | **causa de los 5 min NO reproducida** |
| 4 | `%` se expande a «por ciento» antes de separar frases (`asia_2_x`) | `cb3c9fc` | pytest; sin oído |
| 5 | Identidad sin género en el prompt de sistema | `78f720d` | instrucción al modelo, no garantía (R4) |
| 6 | Resumen de escucha: solo lo que dice el texto, opinión atribuida, palabras sin sentido no se interpretan; «catarra» → «Catar» | `230b5da` | instrucción al modelo (R5) |
| extra | `data/avisos/` no estaba en `.gitignore` (datos personales de Duet) | `0d8fefc` | arreglado, con prueba |

**Punto 3, sin adornos.** Probé por separado con el modelo real: generación con tope (qwen3:4b 5,7 s; 7B 21 s con carga), el troceador, `to_speakable`,
las regex de la voz y Piper con texto alargado. **Todo salió en segundos; no vi ningún cuelgue de 5 minutos.** Lo que sí encontré y arreglé:
con tope de tokens el texto se retenía hasta un fin de frase, y el troceador de la voz esperaba un fin de frase sin límite: una respuesta sin puntos
no mostraba ni decía nada hasta el final. Ahora corta a los 160 y 240 caracteres. **No sé si era eso lo que viste.** Si R3 vuelve a tardar minutos,
corre `asia --voz --timing` y pásame la línea.

## Revisión de Opus 5.5 (commits de voz y seguridad)

| Gravedad | Hallazgo | Estado |
|---|---|---|
| Media | «escribe … tal cual» y «repite la palabra casa» se tomaban por eco | arreglado |
| Media | el eco no limpiaba `offered_search` («¿lo busco en Wikipedia?» → «sí» buscaba lo viejo) | arreglado |
| Baja | regex con espacios, `İ` desplaza posiciones | arreglado (espacios colapsados, se niega si cambia la longitud) |
| Baja | con tope de tokens, un trozo de frase a medias puede quedar al final | **no arreglado**: aceptado |
| Baja | el corte forzado de la voz parte una fila de tabla o de código de más de 240 caracteres | **no arreglado** |
| Baja | «catarra»→«Catar» también se ve en pantalla | aceptado |
| Baja | un bloque pegado de una sola línea puede activar el eco (solo repite) | aceptado |

Limpio según Opus: el eco no salta permisos, confirmaciones pendientes ni confidencialidad; el audio de reunión no llega a él; `%` solo toca el búfer de voz.

## Parte 2 y 3 (solo documentos)

- `2_0_FALTA.md`: lista corta de v2.0 con tus pruebas de hoy (V1c y V2a ❌; V1b, V2b, V3, V4 y Z4 5, 6 y 9 ✅). **V1c y V2a ❌ bloquean `b8-flag`** (tu decisión 5).
- `PRUEBAS_SEMANA.md`: resultados de V1 a V4 y la tabla **R1 a R6** para repetir mañana. Estaba sin guardar con el formato de tablas de tu editor y un `</id>` sobrante; lo incluí en el commit.
- `BORRADOR_VOLVER_ATRAS.md`: borrador sin ejecutar. Corregí en él que `data/config_buena/` **no** sirve para deshacer un valor malo.
- `2x_DISENO.md`, sección 15: 4 revisiones (`/imagen`, texto en vivo, Duet, Dispositivos). Lo más grave: descubrimiento mDNS/ARP en redes ajenas (14.A), MAC como identidad débil (14.B), servir imágenes por HTTP (14.C), alcance de Gmail (13.H), la huella de aprobación no cubre los topes (13.B), candado de Duet solo de un proceso (13.L).

## Decisiones tomadas

- Punto 5: **neutro** (sin género), registrado como decisión tuya (11-dic). Si prefieres que sea masculino o femenino, es una línea.
- «di X» sin marca solo cuenta como eco con una lista cerrada de frases afectivas; con marca («tal cual», «textualmente»…) vale cualquier frase.
- Subí a Opus solo la revisión final; la causa del punto 3 la busqué yo (Sonnet) sin llegar a una causa clara y lo digo arriba.

## Necesita tu sí

1. R1 a R6 mañana (`PRUEBAS_SEMANA.md`); sin ✅ en V1c y V2a no hay `b8-flag`.
2. ¿Neutro está bien para el punto 5?
3. ¿Arreglo también los dos «Baja» de Opus no resueltos (tabla y frase a medias)?
4. Decisiones abiertas de la sección 15 de `2x_DISENO.md`, cuando toquen.
5. Push: tuyo.

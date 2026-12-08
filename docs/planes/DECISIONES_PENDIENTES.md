# Decisiones pendientes (8-dic-2026)

Todas tus decisiones abiertas en un solo sitio. Puedes contestar con el número («A1 sí, A2 no»). Sin respuesta, **no se hace nada**: lo recomendado no se aplica solo.

No se repiten las ya resueltas por escrito: las 11 del 6-dic (`2_0_FALTA.md`) y las 7 del 30-nov (`2x_DISENO.md`, sección 3).

## A · De esta noche

**Resueltas:** A1 (fusionado; 12/12), A2 (ya no aplica), A4 y A5 (actualizadas; `AUDITORIA_DEPS_8DIC.md`). A6 sigue
abierta: no se desinstaló nada.

| # | Decisión | Recomendación | Si dices sí | Si dices no |
|---|---|---|---|---|
| A1 | ¿Fusionar `experimento/palabras-clave`? | Sí (10/12 → 12/12, trampas igual); ver `EXPERIMENTO_PALABRAS_CLAVE.md` | Cambia cómo `/buscar` pregunta a Wikipedia | La rama queda guardada; `main` sigue en 10/12 |
| A2 | ¿Aceptar 10/12 en `check_rag --wikipedia 0` mientras no se fusione? | Sí | Sin cambios | Hay que seguir buscando otro ajuste |
| A3 | ¿Conectar Obscura por `fetch` (un proceso por consulta, con proxy y `--obey-robots`)? | No todavía: no se pudo demostrar que DNS y UDP pasen por el proxy | Hay que programarlo y probarlo en local | Se queda descargado y sin usar (se puede borrar) |
| A4 | ¿Actualizar `certifi`, `urllib3`, `pip` y `soupsieve`? | Sí | Un commit y pytest completo; menos avisos | Siguen los avisos |
| A5 | ¿Actualizar `pillow`, `cryptography`, `pyasn1`, `anyio`, `httplib2`? | Después de A4, midiendo | Puede romper voz o Google; se mide antes y después | Siguen los avisos |
| A6 | ¿Desinstalar lo que no está en `requirements`? (revisado: `AUDITORIA_DEPS_8DIC.md`, «A6») | Solo `torch`, `sentence-transformers` y sus huérfanos, si no entrenas en local (~730 MB) | Quita avisos y disco; volver exige descargar | Ocupan disco y suman avisos |
| A7 | ¿Encender la búsqueda híbrida en `/saber`? (ya no baja ningún primer puesto: el de BM25 se queda; 4→6 de 14 en los 5, MRR 0,286→0,345) | Sí, a prueba: se midió con las mismas 14 preguntas con que se ajustó | `/saber` mezcla BM25 y embeddings | Sigue BM25 |
| A8 | ¿La precarga del 7B en `/buscar` por texto se queda (con `asia_2_x`)? | Sí (~4 s menos en frío) | Ya está | Se quita; si la biblioteca no tiene nada, el 7B no se carga en balde |

**Recomendación para lo que sigue abierto de A y C** (revisado de nuevo; nada aplicado):

- A3: no conectar Obscura hasta demostrar que DNS y UDP no se saltan el proxy.
- A6: desinstalar solo `torch`, `sentence-transformers` y huérfanos si no entrenas en local (`pypdf` y `pillow` ya están en `requirements.txt`).
- A7: encender la híbrida a prueba en tu `settings.json` (`asia_2_0`, `asia_2_x` y `"conocimiento_2x": {"hibrido": true}`) y quitarlas si no te convence.
- A8: dejar la precarga (~4 s menos en frío; cuando no hay nada que citar, el 7B se carga en balde).
- C1: hacer el «Orden único» de `PRUEBAS_SEMANA.md` y marcar cada fila; sin eso no se puede cerrar.
- C2: no tocar `config/defaults.json` hasta que C1 esté completo.

## B · Para encender 2.x

| # | Decisión | Recomendación | Si dices sí | Si dices no |
|---|---|---|---|---|
| B1 | ¿Encender `asia_2_x` en tu `settings.json`? | Sí, para probar (`PRUEBAS_SEMANA.md`, partes 2 a 4) | Aparecen los comandos nuevos | No se ve nada de 2.x |
| B2 | ¿Gemini de respaldo (`proveedores_2x`)? | No hasta confirmar el precio actual | Cuesta dinero (tope 5 USD/mes), pregunta cada envío | Solo modelo local |
| B3 | ¿Git real del vigía (`vigia.git_real`)? | Sí, con un repo al principio | Descarga de internet con tu «sí» cada vez | `/vigia` solo lista |
| B4 | ¿Brave en `/buscar --web`? | No hasta verificar clave y precio | Hay que programarlo | Siguen los otros motores |
| B5 | Claves por variable de entorno (Gemini, Brave) | Solo variables de entorno, nunca en `settings.json` | Las pones tú; Asia no las escribe ni las registra | Esas dos funciones no existen |

## C · De 2.0 (lo que falta para cerrar)

| # | Decisión | Recomendación | Si dices sí | Si dices no |
|---|---|---|---|---|
| C1 | Criterios de B8: cada uno «cumplido» o movido a 2.x, por escrito | Tras tus pruebas manuales (`B8_ORDEN.md`) | Se puede activar 2.0 | 2.0 sigue sin etiqueta |
| C2 | `"asia_2_0": true` en `config/defaults.json` | Sí, solo después de C1 | 2.0 queda activa por defecto | Se usa solo con tu `settings.json` |

**Resuelta C3:** las dos limitaciones de Z4 las aceptaste el 6-dic y ya están en «Límites conocidos» de
`INSTALAR_2.0.md`. No queda decisión; falta la prueba a mano (puntos 5, 6 y 9 de `Z4_PLAN.md`).

## D · Las 8 piezas diseñadas (`2x_DISENO.md`, Parte 2)

| # | Pieza | Recomendación | Si dices sí | Si dices no |
|---|---|---|---|---|
| D1 | ARTEX (pentesting) | No todavía | Docker/WSL2 o VM, y objetivos autorizados | No existe en Asia |
| D2 | Modelo sin censura para el Laboratorio | No todavía | Antes te digo cuál y cuánto pesa | Sigue el modelo normal |
| D3 | T, Cloudflare (acceso remoto) | No hasta cerrar 2.0 | Cuenta y `cloudflared`: algo tuyo queda accesible desde fuera | Todo sigue local |
| D4 | P, control del PC por MCP | Sí al diseño, solo lectura y en loopback | Se programa con un cliente de juguete | Nada cambia |
| D5 | Q, bolsa (solo asesora) | Más adelante | Proveedor de datos, clave y tope | No hay datos de mercado |
| D6 | Z5, traducción en vivo | Antes, probar Z3 en una reunión real | Modelo de traducción (pide descarga) | Solo transcripción |
| D7 | X, escritorio aislado | Primero responde E1 | Docker/WSL2 o Windows Sandbox | Sin sandbox: `/reversa` y las skills ajenas no ejecutan nada |
| D8 | O, servidor y control entre equipos | No hasta D3 | Un equipo queda de servidor | Un solo equipo |

## E · Datos que solo tú tienes

| # | Pregunta | Recomendación | Consecuencia |
|---|---|---|---|
| E1 | ¿Tu Windows es Home o Pro? | Es **Home** (lo informa el sistema: «Windows 11 Home Single Language»). Confírmalo | Home no trae Windows Sandbox: para aislar haría falta Docker/WSL2 o una VM |

## F · `NOCHE_PREGUNTAS.md` (11-nov; ya se aplicó lo recomendado)

| # | Decisión | Recomendación | Si dices sí | Si dices no |
|---|---|---|---|---|
| F1 | Quitar todos los negativos casi homófonos (J3) | Sí | Como está | Dejar ~2 % de «hoy hacia» |
| F2 | Descartar positivos que no caben en 3 s | Sí | Como está | Habría que cortarlos |
| F3 | La rama `noche-2026-11-11` | Ya está fusionada en `main`: se puede borrar | La borras tú | No pasa nada |
| F4 | Contrastar el catálogo de modelos con `ollama show` | Sí | `/modelos recomendar` más fiable | Sigue «sin verificar» |
| F5 | `psutil` opcional | Dejarlo opcional | Como está | Añadirlo a `requirements` |
| F6 | Reserva de 4 GB de RAM del explorador | Dejarla | Como está | Recomendaría modelos más grandes |
| F7 | Regenerar `sintetico.zip` | Solo si vas a reentrenar la palabra de activación | Tarda y se sube a Colab | La v0.3 actual sigue |
| F8 | `check_m` (10 tareas) | Ya superada por M; ignorar | — | — |

## G · S+ (`S_PLUS_REPLICA.md`)

| # | Decisión | Recomendación | Si dices sí | Si dices no |
|---|---|---|---|---|
| G1 | Instalar `rea-agents`, Ghidra, JDK o Frida | No hasta tener sandbox y un objetivo tuyo concreto | Antes te digo los tamaños | `/reversa` solo dice qué correría |
| G2 | Cargar `replica-skill` | No | — | — |

## Para decidir rápido (quinto maratón)

Solo lo que sigue abierto. Los costes en horas son estimaciones mías, sin medir. Nada de esto está aplicado.

| # | Punto | Qué haría yo | Qué costaría | Qué riesgo |
|---|---|---|---|---|
| A3 | Conectar Obscura | No todavía | 3–5 h programar y demostrar que DNS y UDP pasan por el proxy | Alto: tráfico que se salta el proxy |
| A6 | Desinstalar `torch` y compañía | Sí, si no entrenas en local | 15 min; libera ~730 MB | Medio: volver exige descargarlo |
| A7 | Búsqueda híbrida en `/saber` | Sí, a prueba | 2 min en tu `settings.json` | Bajo: medida con las mismas preguntas con que se ajustó |
| A8 | Precarga del 7B en `/buscar` | Dejarla | Nada | Bajo: a veces carga el 7B en balde |
| B1 | Encender `asia_2_x` | Sí, para probar | 2 min, más la Parte 4 (2–3 h) | Medio: piezas probadas solo con simulación; se apaga igual |
| B2 | Gemini de respaldo | No hasta ver el precio | 15 min; dinero, tope 5 USD/mes | Medio: salen datos a un tercero |
| B3 | Git real del vigía | Sí, con un repo | 10 min | Bajo–medio: red, pregunta cada vez |
| B4 | Brave | No | 1–2 h y clave | Bajo hoy; condiciones y precio sin revisar |
| B5 | Claves por variable de entorno | Sí | 5 min | Bajo |
| C1 | Cerrar criterios de B8 | Hacer el «Orden único» | Varias sesiones tuyas | Sin ello 2.0 no se puede etiquetar |
| C2 | `asia_2_0` en `defaults.json` | Solo tras C1 | 10 min | Alto si va antes de C1 |
| D1 | ARTEX | No | Docker o VM, RAM sin medir | Alto: herramienta ofensiva |
| D2 | Modelo sin censura | No | Descarga de varios GB | Medio |
| D3 | Acceso remoto (T) | No hasta cerrar 2.0 | Cuenta y `cloudflared` | Alto: algo tuyo expuesto |
| D4 | Control del PC por MCP (P) | Sí, solo lectura y loopback | 3–4 h | Medio |
| D5 | Bolsa (Q) | Más adelante | Proveedor y clave | Bajo |
| D6 | Traducción en vivo (Z5) | Antes, probar Z3 | 30 min tu prueba; luego un modelo | Bajo |
| D7 | Escritorio aislado (X) | Confirmar E1 primero | Docker/WSL2 o VM | Medio; sin él no se ejecutan skills ni `/cli` |
| D8 | Servidor (O) | No hasta D3 | Un equipo dedicado | Alto: servicio escuchando |
| E1 | ¿Windows Home? | Confirmarlo (el sistema dice Home) | 1 min | Ninguno |
| F3 | Borrar `noche-2026-11-11` | Borrarla tú | 1 min | Bajo: ya está fusionada |
| F4 | Contrastar el catálogo con `ollama show` | Sí | 30 min | Bajo |
| F7 | Regenerar `sintetico.zip` | Solo si reentrenas | Horas en Colab | Bajo |
| G1 | `rea-agents`, Ghidra, Frida | No sin sandbox | Descargas grandes | Alto |
| G2 | `replica-skill` | No | — | — |
| H1 | «Estamos a 5º» se lee «grados» | Dejarlo | Nada | Bajo |
| H2 | Corrida de Wikipedia (fila 6) | Repetirla tú | 10 min con red | Bajo |
| H3 | Cablear pulsar-y-hablar | Después de oír la voz (filas 55–57) | 2–3 h | Medio: micrófono abierto más tiempo |
| H4 | `$` como pesos | Dejar pesos | Nada | Bajo: un precio en dólares se oiría como pesos |

Lotes que propongo: **hoy, sin riesgo** (A7, A8, B5, E1, H1, H4); **con una sesión de pruebas** (B1, B3, A6, H2, luego C1);
**dejar en «no»** (A3, B2, B4, D1–D3, D8, G1, G2).

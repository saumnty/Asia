# Resumen de la noche · 6 al 7-dic-2026

Para ti, por la mañana. Reglas de la noche: sin push, sin instalar ni descargar, sin red real, sin tocar
`config/settings.json`, `data/voices` ni la clave de `config/defaults.json`; `asia_2_0`, `asia_2_x` y `aprendizaje.activo`
apagados en main; sin etiqueta `v2.0`; sin borrar `PLAN.md`; ningún bloque «Terminado». La noche anterior:
`RESUMEN_NOCHE_2026-12-06.md`.

Este archivo se va llenando **después de cada commit** (qué, hash, qué probar a mano). Las secciones de cierre
(qué quedó, qué falló, lo que necesita tu «sí», modelos usados) se escriben al final.

## Bloque 1 · B8 preparado (orden estricto)

| Paso | Resultado |
|---|---|
| 1. Partida | `git status` limpio en `6f9ab1f`; pytest completo: **6629 pasan, 3 saltadas, rc=0** (35 min). Salida: `logs/b8_pytest_partida_7dic.txt` |
| 2a. Rama `pre-2.0-flag` | creada (local) en `6f9ab1f`. `crear_rama_pre_flag.ps1` pide `Read-Host` y repite el pytest; hice sus mismos pasos a mano (respaldo de `settings.json` y `memory\*.json` fuera del repo, comprobación de `asia_2_0`) sin repetir el pytest |
| 2b. Batería | 17 check_* con modelos locales, uno a la vez, flag apagado. Salida completa: `logs/b8_noche_7dic.txt` |
| 3. `b8-flag` | **NO creada**: un check bajó (abajo) |

Tu `config/settings.json` **tiene** la clave `asia_2_0: false`; no la toqué. Tienes que quitarla tú antes de encender nada
(B8_ORDEN.md, A8).

### Batería frente a la línea base

| Check | Criterio | Salió | ¿Baja? |
|---|---|---|---|
| check_intents | 0 fallos | 49/49, 0,52 s ya cargado | no |
| check_chat | 20/21, 0 atribuciones, 0 fugas | 20/21, 0, 0 (falla «¿y cuánto se tarda en aprenderlo?», sin modelo) | no |
| check_rag | 12/20 → 14/20 → 20/20 | 12/20 → 14/20 → 20/20 | no |
| check_rag --calibrar | igual | igual (distancias ±0,2) | no |
| check_rag --punta-a-punta 1 | 20/24 | 20/24 | no |
| … --sin-glosario | 18/24 | 18/24 | no |
| **check_rag --wikipedia 0** | **11/12** | **10/12** (3 corridas, siempre igual: «capital de Australia» y «montaña más alta del mundo» no encuentran su artículo) | **SÍ, −1** |
| check_rag --preguntas 0 | igual | 4/6 (base 3) | no |
| check_confidencial | 6/6 | 6/6 | no |
| check_afecto | 26/28 | 26/28 | no |
| check_afecto --calibracion | 19/20 | 20/20 | no |
| check_reflexion | memoria igual, 0 borradas | igual, 0 | no |
| check_primer_audio | cumple | cumple (22,0 s, 26,6 s, aviso 0) | no |
| check_speed | ~10 t/s con el 7B | 9,7 t/s | no |
| check_voz --sin-microfono | rc=0 | rc=0 | no |
| check_aprender --simulado | 17/17, 0/0/0 | 17/17, 0/0/0 | no |
| **check_m_agente --simulado** | 3/3 | **0/3 «permiso negado»** | **no medible sin ti**: M pregunta cada vez antes de pytest (B1.2) y sin terminal la respuesta es «no». Hay que correrlo tú, delante |

Por qué no se creó `b8-flag`: la orden era hacerlo solo con todo verde y `check_rag --wikipedia 0` bajó de 11 a 10, de
forma reproducible (el flag está apagado: no es del flag). Pista: dos preguntas («capital de Australia», «montaña más
alta») terminan en artículos equivocados; el cambio es posterior a la medición del cierre de 1.0. **Causa (investigada
después, sin tocar prompts):** el modelo genera hoy otras palabras clave que en la línea base («Australia geografía» y
«Ciudades de Australia» en vez de «Australia capital»), y Camberra ya no entra en los 3 primeros resultados; es variación
del modelo y no del flag ni del código de búsqueda. Opciones para ti: aceptar 10/12 como informativo (2.x) o dejar que se
revise el prompt de palabras clave con una medición antes y después. `B8_ORDEN.md` incluye las órdenes para que **tú** crees `b8-flag` cuando
decidas que 10/12 es aceptable o se arregle.

## Commits de la noche

| Commit | Punto | Qué cambió | Qué probar a mano |
|---|---|---|---|
| `b416d32` | 1.4 | `docs/planes/B8_ORDEN.md`: tus pruebas manuales en orden, crear `b8-flag` (porque no existe), fusionar, borrar PLAN.md, etiquetar y volver atrás, con lo que debe salir en cada paso | Léelo entero y sigue la Parte A |
| `c0f3154` | 2.check_chat | Las preguntas de seguimiento («¿y cuánto se tarda en aprenderlo?», «y eso para qué sirve») van a la charla y no a «No lo sé, ¿lo busco en internet?». Era el fallo de check_chat (20/21) | Repetir `check_chat.py`: debe dar 21/21 (usa el 4B, 3 min) |
| `9571850` | 2.launcher | `open_window` lee `brain.settings` con getattr (la línea que quedaba sin guardia) | Nada a mano: es solo robustez |
| `1d261df` | 2.menores-hoja | «muéstrame un resumen» (el modelo daba read_file_preview con «.») ahora dice «Necesito la ruta del archivo…» en vez de dejar a la charla inventar. «proyecto activo» sin ruta ya respondía bien y «salior» ya pregunta «¿Quieres salir?»: quedan con pruebas, eran pendientes viejos | Escribe «muéstrame un resumen» y «proyecto activo» y «salior» en Asia |
| `5125582` | 2.aprender | Dos filtros en `verificacion.extraer`: «pariente» (sujeto de la afirmación es su padre, hijo, esposa… salvo que la consulta lo pida) y «orden_invertido» (la cita ordena con antes/después/tras/before/after y la afirmación lo pone al revés). Con pruebas simuladas; check_aprender --simulado sigue 17/17 | Con red y modelo: `check_aprender --real` con la pregunta de Hermite (sigue siendo tuyo, aprendizaje.activo apagado) |
| `5ae7a19` | 2.z4-doc | Sección 9 de `Z4_PLAN.md`: por cada punto de la prueba manual, qué debe pasar y por qué sigue pendiente (admin, maximizada, pila, siempre encima, /salir…) | Z4_PLAN.md, secciones 6 y 9 |
| `69423dc` | 2.pruebas | Tabla al final de `PRUEBAS_SEMANA.md`: una fila por criterio de cierre con casillas Cumplido / A 2.x / Arreglar antes, la prueba que lo decide y el número que anotar; incluye el 10/12 de check_rag | Al terminar tus pruebas, marca la tabla y pásamela |
| `3caacf8` | 2.opus | Los 4 hallazgos bajos de la revisión de Opus (el 5.º, más conectores, no se hace: es un extra sin riesgo). Sin hallazgos altos ni medios | Nada |
| `3d99161` | 3a | `core/x2/auditoria_cli.py` + `core/x2/comun.py` (puerta: flag asia_2_x, modo local, motor). Solo lee; estado «limpio» solo si se leyó todo; compara con tus MCP; el informe no lleva secretos. Sin cableado a un comando todavía | Nada (solo funciones, tras asia_2_x) |
| `e36b506` | 3b | `core/x2/skills.py`: lee skills/, las audita antes de aprobarlas (tu sí; el hash invalida si cambian), instrucciones como dato, scripts solo con runner de sandbox, tu sí y la herramienta declarada; skill larga → modelo grande o Claude con permiso (nunca en local). `skills/planos/` de ejemplo (ezdxf NO instalado) | Nada (sin comando todavía; sandbox real sin cablear) |
| `c9b8268` | 3c | `core/x2/obscura.py` probado con un MCP falso: orden fija, entorno mínimo, URL de tu máquina/red negadas, pregunta cada vez, prohibido en local y sin nadie, herramientas peligrosas fuera, líneas con órdenes quitadas. Además `validate_servers` ahora sí niega un servidor cuyo programa sea Obscura (el diseño lo decía y no estaba). Sin binario real: subcomando y herramientas de Obscura sin verificar | Nada (sin Obscura instalado) |
| `f471575` | 3d | `core/x2/reversa.py`: clasifica por contenido, solo objetivos tuyos o con permiso escrito (`reversa.objetivos`), un sí para lo estático y otro para lo dinámico (que ejecuta el objetivo), solo con un runner de sandbox sin red, informe redactado y por el motor. Sin Ghidra ni Frida reales | Nada (sin herramientas reales) |
| `42d9f67` | 3e | `core/x2/mcp_politica.py`: solo decide (AUTORIZADO / RECORDADO / PEDIR / NEGAR); en modo local, sin hash, con postinstall o editor parecido a uno oficial no se autoriza. No tiene código para instalar | Nada (solo política) |
| `4838e63` | 3f | `core/x2/vigia.py`: alta (lee la URL de la copia sin tocarla), revisar (fetch a `refs/vigia/<fecha>/` en `data/vigia/<id>.git`), resumen con cifras del código, auditoría de lo añadido, mensajes con órdenes marcados, propuesta de texto. `GitSeguro` niega pull, merge, checkout, submodule, worktree, gc, prune, push y opciones peligrosas, y no deja correr git en la copia de archivo. Nivel Red: pregunta, prohibido en local y sin nadie. No hay git real cableado ni `aplicar` | Nada (git simulado; el git real y /vigia quedan sin cablear) |
| `3c3a802` | 3g | core/x2/proveedores.py: Completador sobre la Capa, como_chat y enganchar | pytest test/test_x2_proveedores.py (14); a mano: con asia_2_x y un proveedor real, comprobar el tope |
| `62da073` | 3h | core/x2/busqueda_web.py sobre core/web/busqueda.py (ya traía Brave, SearXNG sin Google y permisos) | pytest test/test_x2_busqueda_web.py (12); a mano: con BRAVE_API_KEY real y asia_2_x, una búsqueda con 2 dominios |
| `ce6f2f0` | 3i | core/x2/pantalla_compartida.py: lista de apps/títulos conocidos, Vigilante, lector simulado | pytest test/test_x2_pantalla_compartida.py (12); a mano: abrir Zoom y ver que propone, no activa |
| `2dda437` | 4 | docs/planes/2x_DISENO.md: Parte 2, secciones 3-10 y resumen de pendientes del sí | leer la tabla final y decir sí/no por pieza |
| `2e72b62` | docs | CONTEXTO.md (fecha, Estado, 2.x, Pendientes) y 2_0_FALTA (menores) | leer el Estado de CONTEXTO.md |
| `f773091` | rev-Opus 2,5,7,10 | core/x2/vigia.py | pytest test_x2_vigia (29) |
| `91d5050` | rev-Opus 3 | core/x2/skills.py | pytest test_x2_skills (14) |
| `6043d66` | rev-Opus 1,4,11 | proveedores.py, mcp_politica.py, pantalla_compartida.py | pytest de los tres (49) |
| `d45fe2d` | rev-Opus 8,9,stderr | obscura.py y mcp/tools.py | pytest test_x2_obscura y test_mcp* (104) |
| `ab8f901` | rev-Opus 5b | core/x2/reversa.py | pytest test_x2_reversa (10) |
| `3ad5f4c` | rev-final | 9 hallazgos bajos/medios de la revisión final | pytest dirigido (230) |
| (este) | docs | HOJA_DE_RUTA.md con lo de la noche | leer ASIA 2.0 (B8) y ASIA 2.x |

## Cierre

### Qué quedó
- **B8 preparado, no ejecutado.** `b8-flag` no existe. `docs/planes/B8_ORDEN.md` dice cómo crearla, probarla y volver atrás.
- **Deuda pequeña** (Bloque 2): seguimiento sin ofrecer internet, «muéstrame un resumen» sin archivo, `launcher` con `getattr`, aprender (orden invertido y parientes), Z4 y PRUEBAS_SEMANA documentados.
- **2.x, todo simulado y detrás de `asia_2_x`** (a–i): auditoría de CLIs, skills SKILL.md, Obscura por MCP, ingeniería inversa, política de MCP, vigía de repos, proveedores (tope 5 USD/mes), búsqueda corroborada, propuesta de /silencio. Ninguno está cableado a Brain todavía salvo `enganchar()` de proveedores, que nadie llama.
- **Diseño** (Bloque 4) de ARTEX, modelo sin censura, T, P, Q, Z5, X y O en `2x_DISENO.md`, con la tabla de lo que pide tu «sí».
- **Revisiones de Opus 5.5**: Bloque 2 (4 bajos arreglados), Bloque 3 (11 hallazgos, todos arreglados salvo el 6 de abajo) y final (9 hallazgos, ninguno alto, arreglados).

### Qué falló o quedó abierto
| Cosa | Detalle |
|---|---|
| `check_rag --wikipedia 0` | 10/12 en 3 corridas (base 11): Camberra fuera del top 3 por las palabras clave del modelo. Por eso no se creó `b8-flag`. |
| `check_m_agente --simulado` | 0/3 por falta de TTY: no se puede medir sin ti. |
| Obscura (Opus, media) | `url_valida` solo mira la URL inicial: redirecciones, DNS rebinding y el JavaScript de la página podrían llegar a tu red. **No conectar Obscura hasta que su red pase por un proxy de Asia.** Hoy el módulo no está cableado. |
| Vigía | Solo corta por lentitud (`lowSpeed`), sin tope de bytes ni de tiempo total: falta ponerlo en el `git` real. |
| Bloqueo de Obscura en el hub | Mira el nombre del programa y sus argumentos; un binario renombrado lo evade (defensa en profundidad, documentado). |
| `enganchar()` | Escribe `brain.extraction_chat_factory` y `m_chat_factory`; falta decidir quién lo llama al arrancar con `asia_2_x`. |

### Pruebas
- check_chat con el 4B: **21/21**, 0 fugas, 174 s.
- pytest completo **sin flag**: 6807 passed, 2 skipped, rc=0. **Con `--asia-2-0`**: 6807 passed, 2 skipped, rc=0 (antes de los 9 arreglos finales; después se corrieron solo las pruebas dirigidas, 230 pasan).

### Lo que necesita tu «sí»
Ver la tabla final de `docs/planes/2x_DISENO.md` (ARTEX, modelo sin censura, T, P, Q, Z5, X, O). Aparte: crear `b8-flag` (tras decidir lo de `check_rag --wikipedia 0`), encender `asia_2_x`, cablear `enganchar()`, y cualquier instalación (ezdxf, herramientas de ingeniería inversa, Docker/WSL2).

### Qué probar a mano (resumen)
Una línea por punto en la tabla de arriba. Lo más importante: `docs/planes/B8_ORDEN.md` parte A; con `asia_2_x` encendido, `/silencio` propuesto en una reunión real; Brave con clave real (solo de entorno).

### Modelos usados
| Parte | Modelo |
|---|---|
| Todo el código, pruebas y documentos | Sonnet 5.5 |
| Revisión de seguridad del Bloque 2, del Bloque 3 y revisión final independiente | Opus 5.5 (subagentes, solo lectura) |
| Haiku | no se usó |

No se hizo push, no se instaló ni descargó nada, ni se tocó `config/`, `memory/*.json`, `data/voices`; ningún flag cambió en main. Sugerencia: `/compact` antes del siguiente prompt.

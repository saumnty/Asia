# Qué falta para cerrar Asia 2.0 · 6-dic-2026

**Actualizado el 6-dic con tus decisiones por escrito:** aceptadas la 1 y la 3 a la 11 con la recomendada; en la 2, `aprendizaje.activo`
**apagado en 2.0** (se reconsidera con el servidor L o con confirmación por cada hecho). Registradas en `2_0_PLAN.md`, sección 6.
Aceptar un límite no cuenta como cumplir el criterio: las pruebas manuales siguen pendientes.

Estado de `main` tras la noche del 6-dic (ver `RESUMEN_NOCHE.md`). Sustituye la versión del 5-dic (`git show 9c8b793:docs/planes/2_0_FALTA.md`). Aquí
"pendiente" es solo lo que sigue sin hacer; lo hecho va aparte. **Ningún bloque está terminado.** Sin correr modelos ni
usar la red para escribirlo.

## Ya hecho (fuera de pendientes)

| Qué | Dónde |
|---|---|
| Código de B1 y B2: huecos de seguridad, motor de sesión, comandos de 2.0, vetos, golden con y sin flag | notas "Hecho" de `2_0_PLAN.md` |
| B1: "envía esto a Gemini" se veta al prepararlo, con el flag | `8828605` |
| B3: `/m plan\|hacer\|retomar\|estado`; una tarea de una sola función queda en un paso, también al dividir | `de480f7`, `7285a1f` |
| B4: extractor local, redirecciones que preguntan, TLS con certifi, el JSON de la prueba real anota las páginas | `72e4309` |
| B5: cliente MCP; `mcp-server-git` instalado y `check_mcp` 4/4 en un juguete (29-nov) | notas de B5 |
| B6: ruta absoluta, sesión propia, `check_delegar`, `/delegar`, una sola delegación a la vez | `40f557c` |
| B7: Laboratorio con 7 herramientas con resultado; `pipx install` y `uv tool install` preguntan por el paquete | `43f7699` |
| Decidido e implementado: crear un `test_*.py` o `*_test.py` pide confirmación | `ccf4a14` |
| Los 4 puntos "implementables sin decisión" del 4-dic (el 4, preparar las pruebas, el 5-dic por la noche) | `43f7699`, `8828605`, `40f557c`, `test/conftest.py` |
| Lote del 5-dic (noche): delegado (limpieza con archivos ocupados, sesión fuera de repos git, "no hubo cambios", hook en auto mode), Z4 (maximizada, `/salir`), Aprender (la cita respalda el hecho), `/m` (id de la corrida), mensajes (borrar ruta, Diff nuevo, añadir línea, preguntas MCP) | `RESUMEN_NOCHE_2026-12-05.md` |
| Noche del 6-dic: `INSTALAR_2.0.md` repasado contra el código; `scripts/b8/` completo (`bateria.ps1`, `etiquetar_v2_0.ps1`, `vuelta_atras_completa.ps1` y README, sin ejecutar); Z4 recoloca las ventanas en la pila; Aprender prefiere la página del sujeto; preguntas de escritura de MCP con herramienta, repo y efecto; `.bandit` respetado por el Laboratorio | `RESUMEN_NOCHE.md` |
| Push de `main`: `origin/main..main` no tiene commits (según la referencia local, antes de esta noche) | – |

## Criterios de cierre (2_0_PLAN.md, sección 6)

| Criterio | Hoy | Pendiente |
|---|---|---|
| Variantes de B1.1 sin el `.env` falso | cumplido en pytest | con Claude Code real (B6) |
| M y delegado no corren pytest sin preguntar | cumplido en pytest | – |
| "prohibido" y modo local paran las 4 confirmaciones | cumplido en pytest | prueba manual |
| Comandos `/` solo con el flag | cumplido en pytest | prueba manual |
| Golden de 1.0 y golden con flag | cumplido en pytest | – |
| `/m` (experimental) y `check_m_agente --modo local`; `check_m` ≥ 6/10 pasó a 2.x (R9) | **aceptado (dec. 1):** informativo, ≥ 2/3 sin bloquear; sin medir con el 7B | `/m` a mano y `check_m_agente` |
| Web real: Wikipedia con 1 cita | **no cumplido**: el 4-dic no citó nada (el dato pedido no está en el artículo) | otra corrida con la pregunta de Hermite (`aprendizaje.activo` sigue apagado: dec. 2) |
| Un servidor MCP real listado y usado | `check_mcp` en un juguete | usarlo desde `/mcp` |
| Delegación real a Claude Code | nunca lanzada | `check_delegar.py` y una delegación |
| `/laboratorio` con ≥ 5 herramientas | 7 con resultado, fuera de `/laboratorio`; pip-audit (modos), `pipx run` y `uvx` movidos a 2.x (dec. 9) | corrida con `/laboratorio` |
| Ningún check_* baja | sin medir desde el 16/17-nov | `scripts\b8\bateria.ps1` (no ejecutado; lo corres tú) |
| pytest rc=0 en cada commit | último completo: ver `RESUMEN_NOCHE.md` | – |
| Flag en `defaults.json`, vuelta atrás probada, `INSTALAR_2.0.md`, CONTEXTO, `v2.0` | `INSTALAR_2.0.md` repasado y los 5 scripts de `scripts/b8/` preparados con su README | encender, ensayar, etiquetar (`PLAN.md` borrado el 12-dic) |

## Pendiente por bloque

### B0
- Z4 a mano (`Z4_PLAN.md`, sección 6), sobre todo 5-6 (maximizada) y 9 (`/salir`): arreglados el 5-dic por la noche solo con ventanas falsas.

### B1
- Manual: las variantes de B1.1 con Claude Code real (va con B6).
- Decisiones: Z4 (una regla no puede nombrar una app y la vigilancia no vuelve a consultar tras el "sí"); el modo
  autónomo del aprendizaje sigue libre aunque te vayas; el filtro de Bash del hook es heurístico. ¿Aceptados en 2.0?

### B2
- Manual (el "Terminado"): con `"asia_2_0": true` en tu `settings.json`, `/permisos log hoy`, "recuerda que…" →
  "deshaz eso" → "sí" y las 4 confirmaciones por texto y voz; luego quitar la clave.
- Decisiones: Z4 usa su propio motor, no el de la sesión; una regla sobre una subcarpeta no para indexar, resumir ni
  `/saber` de la carpeta que la contiene; Ctrl+C no corta el analizador o el pytest en curso; el tick da por hecho un
  programado de tipo acción sin ejecutarlo; una regla "preguntar" no hace preguntar en las confirmaciones de 1.0.

### B3
- Manual: `/m plan` → `hacer` → `retomar` y `check_m_agente --modo local`. `check_m` es informativo (R9).
- Límites: el `.gitignore` de una carpeta superior no se lee al copiar a `/m hacer`. La comprobación de borrados no
  vigila métodos, variables ni las funciones de los propios archivos de prueba.

### B4
- Manual: `check_aprender --real` con "en qué año nació Charles Hermite" (PRUEBAS_SEMANA, punto 3), 0 claves en
  `logs/`. **`aprendizaje.activo` no se enciende en 2.0 (decisión 2).**
- Límites: el modelo solo ve los primeros 6000 caracteres de cada página; R7 resuelve por DNS la primera dirección antes
  de preguntar.

### B5
- Manual: añadir el servidor a `mcp_servers` de tu `settings.json` y usar `/mcp` sobre un repo que no sea `C:\Asia`.
- Decisión: `git_show`, `git_diff` y `git_log` muestran cualquier archivo versionado; solo lo frenan el filtro de
  secretos y `puerta_git`.

### B6
- Manual: la sesión del delegado arranca en auto mode (comprobar con Claude Code real que el hook sigue interceptando); `check_delegar.py --iniciar-sesion` y una delegación real en un repo de juguete con un `.env` falso. Anotar
  la versión de Claude Code.
- Decisión nueva: `/delegar` ya no pregunta "¿Lo fusiono?" (Asia nunca fusiona; propone la orden). Con 0 commits dice "No hubo cambios" y borra la rama vacía.
- Decisiones: si Claude Code no acepta la carpeta propia, `/delegar` queda sin usar (R2); carrera entre comprobar un
  enlace y borrar; las reglas `deny` van en las dos formas de ruta sin saber cuál usa Claude Code.

### B7
- Manual: `/laboratorio` sobre Asia con el flag; `check_pip_audit.py` (sale a la red).
- Triage de la noche: `LAB_TRIAGE.md` (163 altos: 0 reales). **Hecho el 6-dic:** `.bandit` en la raíz (excluye `test`, `pruebas`,
  `logs`, `data`; sin `skips`) y el adaptador lo respeta; bandit pasa de 7127+ hallazgos a 72. Las claves de mentira de `test/` siguen
  saliendo en gitleaks y detect-secrets (no leen el repo, D2).
- Decisiones: ¿te vale el `.bandit` tal cual (¿también `pruebas/`?); ¿se activan los modos de
  pip-audit?; ¿`pipx run` y `uvx` piden la pregunta del paquete?; menores abiertos de las revisiones (2_0_PLAN, B7).

### B8
- Previo: cada criterio cumplido o movido a 2.x **por ti y por escrito**; quitar `asia_2_0` de tu `settings.json`.
- Manual, con `scripts/b8/` y `B8_ACTIVACION.md`: rama `pre-2.0-flag`, pytest de partida, batería de check_*, prueba
  de humo y ensayo de la vuelta atrás.
- Código (lo apruebas tú, toca `config/`): `"asia_2_0": true` en `config/defaults.json` y, en el mismo commit,
  `test/test_comandos2.py::test_flag_apagado_por_defecto`, con pytest completo.
- Cierre: etiqueta local `v2.0` (`PLAN.md` ya borrado el 12-dic).
- Decisión: `--sin-2-0` no existe en el launcher (la vuelta atrás no lo necesita).

## Menores de la revisión del 4-dic
Arreglados el 6-dic: el mensaje de ruta de red, crear o anexar sobre una carpeta, el aviso del parche de M con carpetas y `file_tool` atómico.
Aceptado por diseño (7-dic): un pendiente antiguo sobre un archivo con enlaces se niega; es la opción segura y no se cambia.
También arreglado el 7-dic: `launcher.py` con `getattr(brain, "settings")`, «muéstrame un resumen» sin archivo, preguntas de seguimiento sin ofrecer internet, y en aprender el orden invertido y los parientes. «salior» y «proyecto activo» ya funcionaban.

## Tus decisiones (6-dic): resueltas por escrito

Santiago aceptó la 1 y la 3 a la 11 con la opción recomendada. Ningún flag cambia por esto; no hay nada de `config/` tocado.

| # | Decisión | Resultado |
|---|---|---|
| 1 | `check_m_agente --modo local` | **Aceptada:** informativo; anotar el número y aceptar ≥ 2/3 sin bloquear. Falta medirlo con el 7B real |
| 2 | `aprendizaje.activo` | **Otra: queda APAGADO en 2.0.** Se reconsidera con el servidor L o con confirmación por cada hecho. `check_aprender --real` sigue siendo un criterio aparte |
| 3 | Aceptaciones de seguridad de B1 (Z4) | **Aceptada:** se documenta; el «sí» vale para toda la lista de esa sesión |
| 4 | B1, modo autónomo del aprendizaje | **Aceptada** |
| 5 | B1, filtro de Bash del hook del delegado | **Aceptada** para 2.0; revisar con Claude Code real en `check_delegar` |
| 6 | B2: los cinco límites | **Aceptados** como límites de 2.0 |
| 7 | B3, B4 y B5: límites | **Aceptados** |
| 8 | B6: sin «¿Lo fusiono?»; R2 | **Aceptada** |
| 9 | B7 | **Aceptada:** `.bandit` tal cual; modos de pip-audit, `pipx run` y `uvx` **movidos a 2.x** |
| 10 | B8: cada criterio «cumplido» o movido a 2.x, por escrito | **Aceptada la forma:** tras tus pruebas manuales; hoy ninguno se marca cumplido por esto |
| 11 | Umbral de la cita (70 %) y `--sin-2-0` | **Aceptada:** se dejan como están |

## Tus decisiones del 11-dic (sobre el reporte del día)

Escritas por Santiago el 11-dic-2026. Solo documentadas: no se implementó ni instaló nada, no hubo push y `config/defaults.json`
no se tocó. Copia en `2_0_PLAN.md`, sección 6.

| # | Tema | Decisión |
|---|---|---|
| 1 | Push | Lo hace él. Se confirma al final con `git status` |
| 2 | SearXNG con Docker/WSL2 | **NO por ahora.** Duet queda sin probar en real; las pruebas D1 a D3 esperan a que él decida instalarlo |
| 3 | Gmail OAuth | **NO conectar** hasta que SearXNG y las notificaciones funcionen; siempre solo lectura y su «sí» por cada acceso |
| 4 | `/imagen`: OpenCV, modelo de visión y súper-resolución | **NO aprobados.** `/imagen` sigue como idea 💡 |
| 5 | Pasos C, D y F de la Parte 4 | **Pasan a 2.x.** `defaults.json` y `b8-flag`: solo se aprueban si sus pruebas V1 a V4 salen bien |
| 6 | Orden de sus pruebas a mano | V1 a V4 y la Parte A de `B8_ORDEN.md`; D1 a D3 después, cuando exista SearXNG |

Aceptar o mover no es cumplir: ninguna prueba se marca como hecha hasta que él la haga.

## Qué cambió en el maratón del sábado 12-dic (resumen; detalle en `RESUMEN_NOCHE.md`)

- Hechos y probados con pytest: identidad femenina (decisión 9 de `2_0_PLAN.md`), los dos «baja» de Opus (fila de tabla y frase a medias), diagnóstico de voz con `--timing`, y la revisión de seguridad de Duet (huella, SearXNG local, protección de archivos).
- Nuevo en 2.x (no son criterios de 2.0): `/imagen` (Pillow), texto en vivo (módulo simulado, sin enganchar) y `/dispositivos` (capa 1 simulada).
- **No cambia ningún criterio de 2.0**: R1 a R6 siguen siendo tuyos; V1c y V2a ❌ siguen bloqueando `b8-flag`. Tus pruebas nuevas: N1 a N3 de `PRUEBAS_SEMANA.md`.
- El cuelgue de «di Te amo lo más alargado posible» sigue sin reproducirse; ahora hay un registro para diagnosticarlo (R3).

## Maratón del 14-dic (rama `2x-trabajo`, sin push; detalle en `RESUMEN_NOCHE.md`)

- **Para 2.0:** cherry-pick de `31e3cc7` a `main` (batería B8: UTF-8, `check_m_agente` sin terminal, tope por paso).
- Velocidad: `VELOCIDAD_2_0.md`; falta tu decisión sobre subir los dos límites.
- Pendiente de tu sí: las lecturas de 1.0 pueden mostrar `config/settings.json`.
- Lo demás de la noche es 2.x (🔄 simulado, sin probar por Santiago). **No cambia ningún criterio de 2.0.**

## Lista corta para v2.0 · actualizada la noche del 11 al 12-dic (con tus pruebas de hoy)

**Hecho por Santiago el 11-dic** (lo dijo él en el encargo; yo no lo probé): V1a ✅, V1b ✅, **V1c ❌**, **V2a ❌**, V2b ✅, V3a a V3d ✅,
V4a a V4c ✅ y Z4, puntos 5, 6 y 9 ✅ (es A6 de `B8_ORDEN.md`). Los ✅ no cierran ningún criterio del plan por sí solos (decisión 10).
V1c y V2a pasan a ✅ solo cuando él repita R2 y R3 de `PRUEBAS_SEMANA.md` («Para repetir el sábado 12-dic») tras los arreglos de la noche.

| # | Qué falta | Quién | Estado |
|---|---|---|---|
| 1 | **Repetir R1 a R6** (`repite tal cual`, V1c, V2a, identidad, resumen de escucha, silencio). V1c y V2a ❌ **bloquean** la rama `b8-flag` (decisión 5 del 11-dic: «solo si V1 a V4 salen bien») | tú | arreglos hechos y probados solo con pytest; sin oído ni audio real |
| 2 | Pruebas del «Orden único» que siguen sin hacer: pasos 2 a 11 (Wikipedia real, `check_mcp`, pip-audit, `check_m_agente`, seguridad 14 a 18, Brain y confirmaciones con flag, `/mcp`, `/m`, `/laboratorio`, delegación) y A1 a A5 de `B8_ORDEN.md` | tú | pendiente |
| 3 | Criterios sin cumplir: Web real (Hermite), delegación real, `/mcp` real, `/laboratorio` ≥ 5 herramientas, `check_m_agente` con el 7B | tú | pendiente |
| 4 | Batería `scripts\b8\bateria.ps1` («ningún check_* baja») | tú | pendiente |
| 5 | Marcar la tabla de decisiones de `PRUEBAS_SEMANA.md` (fila 10 de Z4: puntos 5, 6 y 9 ✅; el resto del paso 1, lo que tú anotes) | tú | pendiente |
| 6 | `"asia_2_0": true` en `config\defaults.json` + `test_flag_apagado_por_defecto` en `b8-flag`, pytest completo con y sin `--asia-2-0` | **tu sí** (toca `config/`), solo con 1 hecho | no empezado |
| 7 | Quitar `asia_2_0` de tu `settings.json`, ensayo de la vuelta atrás (borrador nuevo en `BORRADOR_VOLVER_ATRAS.md`), docs, etiqueta local `v2.0` | tú / con tu sí | solo hecho: borrar `PLAN.md` (12-dic) |

Movido a 2.x por ti (sin cambios): pasos C, D y F de la Parte 4, Duet en real (D1 a D3), `/imagen`, `check_m ≥ 6/10`, modos de pip-audit, `pipx run` y `uvx`.

**Decisión de Santiago (11-dic; cambiada en el maratón del 12-dic):** Asia **se identifica como mujer**: el prompt de sistema pide el femenino
(«encantada», «lista»…) (`providers/provider_router.py`, `SYSTEM_PROMPT`; no hay respuestas fijas de identidad en el código). Es una instrucción
al modelo, no una garantía: se comprueba con R4.

### Versión de la tarde del 11-dic (sustituida por la de arriba)

#### Lo que falta para el tag v2.0 · lista corta (11-dic, con sus decisiones del mismo día)

Honesta: **nada de esto está marcado como hecho porque no lo has probado tú.** Lo que sigue es lo que sé por pytest y por
mis propias medidas; las pruebas con tu equipo, tu oído y tu dinero son tuyas. Lo «movido a 2.x» el 11-dic ya es decisión
tuya por escrito (tabla de arriba); lo que sigue como «propuesto» solo cuenta cuando tú lo escribas aquí (decisión 10).

### Qué bloquea el tag (hay que hacerlo o moverlo a 2.x por escrito)

| # | Qué falta | Quién | Dónde |
|---|---|---|---|
| 1 | Pruebas manuales **en este orden (decisión 6, 11-dic):** V1 a V4 y la Parte A de `B8_ORDEN.md` (A1 a A6); D1 a D3 de Duet después, cuando exista SearXNG | tú | `PRUEBAS_SEMANA.md`, «Orden único» y «Pruebas del viernes 11-dic»; `B8_ORDEN.md` |
| 2 | Criterios sin cumplir: **Web real** (el 4-dic no citó nada), **delegación real a Claude Code** (nunca lanzada), **`/mcp` real** (solo un juguete), **`/laboratorio` con ≥ 5 herramientas** (sin corrida con el comando), `check_m_agente --modo local` sin medir con el 7B | tú, a mano | tabla de «Criterios de cierre» |
| 3 | Batería `scripts\b8\bateria.ps1` («ningún check_* baja»): sin medir desde el 16/17-nov; no ejecutada | tú (`ollama ps` vacío entre checks) | `scripts\b8\README` |
| 4 | Flag en `config\defaults.json` (`"asia_2_0": true`) y `test_flag_apagado_por_defecto`, con pytest completo con y sin `--asia-2-0`, en la rama `b8-flag` | **tu sí, y solo si V1 a V4 salen bien** (decisión 5, 11-dic; toca `config/`) | `B8_ORDEN.md`, Parte B1 |
| 5 | Quitar `asia_2_0` de tu `settings.json`, ensayo de la vuelta atrás, borrar `PLAN.md`, actualizar docs, etiqueta local `v2.0` | tú / con tu sí | `B8_ORDEN.md`, Partes B2 a B4 |

### Parte 4 de `PRUEBAS_SEMANA.md`: pasos que exigen red o dinero

Son piezas de `asia_2_x`, **no** criterios del plan de 2.0. No están probadas.

| Paso | Qué exige | Estado |
|---|---|---|
| C · búsqueda web (fila 34) | internet | **movido a 2.x (decisión 5, 11-dic)** |
| D · git real del vigía | internet (un repo remoto) | **movido a 2.x (decisión 5, 11-dic)** |
| F · proveedores (Gemini y otros) | **dinero** (tope de 5 USD/mes con tarifas estimadas, sin verificar) y la clave en tu entorno | **movido a 2.x (decisión 5, 11-dic)**; no se prueba sin tu sí |

### Movido a 2.x por ti y propuestas pendientes

| Qué | Estado |
|---|---|
| Pasos C, D y F de la Parte 4 | **decidido el 11-dic: a 2.x** |
| Duet en real (SearXNG, notificaciones, Gmail) | **decidido el 11-dic:** sin SearXNG por ahora; D1 a D3 esperan; Gmail OAuth no se conecta hasta que SearXNG y los avisos funcionen |
| `/imagen` (OpenCV, modelo de visión, súper-resolución) | **no aprobados (11-dic):** sigue como idea 💡 |
| Web real: Wikipedia con 1 cita | propuesta: falta tu «sí». `aprendizaje.activo` queda apagado en 2.0 (decisión 2); la corrida de Hermite no ha salido |
| Texto en vivo mientras se escucha y asistente «Duet» | ideas nuevas del 11-dic (💡), no son de 2.0; ver `2x_DISENO.md`, secciones 11 a 13 |

Ya movidos a 2.x antes: `check_m ≥ 6/10` (R9), modos de pip-audit, `pipx run` y `uvx` (decisión 9).

### Estado de las pruebas automáticas (11-dic)

Pytest completo sobre el código final del 11-dic (rc=0 en ambas):

| Corrida | Resultado | Tiempo |
|---|---|---|
| Sin flag | 7272 pasan, 2 saltadas | 34:58 |
| Con `--asia-2-0` | 7272 pasan, 2 saltadas | 35:48 |

Las revisiones de seguridad de los commits de hoy (`/skills`, Z4, voz) están en `RESUMEN_VIERNES_11DIC.md`.

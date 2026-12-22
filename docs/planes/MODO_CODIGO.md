# Modo código (diseño, sin implementar)

Estado: **implementado el 21-dic** (rama `x2-modo-codigo`, `core/x2/modo_codigo.py`, simulado con un Claude Code falso; falta tu prueba real: `scripts\x2\probar_modo_codigo_real.ps1`). Sección 13 = lo decidido y lo que se hizo distinto del diseño. Todo detrás de `asia_2_x`.
Asia es el asistente personal local de UNA persona, en Windows; no es un producto con usuarios.
Todo es general: vale para cualquier repo git local que tú elijas; nada depende de un proyecto concreto.

## 1. Qué es

Asia mantiene **una sesión persistente de Claude Code sobre un proyecto** (un repo git local) para trabajo de código
largo: la retoma entre encargos en vez de empezar de cero cada vez, como hace hoy `/delegar`.

- Corre en terminal o en segundo plano, **nunca como extensión de IDE** (el binario se busca igual que hoy:
  `delegar.claude_code_ruta` o el `claude.exe` de la extensión, nunca por el PATH; ver `delegar.ejecutable_de`).
- Primero intenta el modelo local; Claude solo cuando la dificultad lo pide y tú dices «sí».
- Claude escribe en un **worktree aparte**; a tu proyecto solo llega lo que apruebas viendo el diff, con `/deshacer`.

### 1.1 Lo que se verificó en el binario local (sin ejecutar nada más que `--help` y `--version`)

Binario de la extensión, `claude --version` = **2.1.353**. Opciones que existen según `--help`:

| Opción | Para qué sirve aquí | Estado |
|---|---|---|
| `-r, --resume <id>` | retomar la sesión del proyecto por su id | existe |
| `-c, --continue` | retomar la más reciente de la carpeta | existe; **no se usa** (ambigua) |
| `--session-id <uuid>` | Asia fija el id al crearla (no hay que leerlo de la salida) | existe |
| `--fork-session` | retomar creando id nuevo (probar sin tocar la original) | existe |
| `-p` + `--output-format json` | un turno, resultado único en JSON | existe; **campos de uso a verificar** |
| `--autocompact <auto\|tokens>` | ventana de autocompactado (mínimo 100k) | existe |
| `--bg` / `attach` / `logs` / `stop` | sesión en segundo plano | existe; **no se usa en fase 1** (ver riesgo R9) |
| `--max-budget-usd` | tope en dólares, solo con `-p` | existe; no aplica al plan Pro (a verificar) |
| `--no-session-persistence` | lo que usa hoy el modo solo-respuesta | existe; aquí es lo contrario |
| `/compact` dentro de `-p --resume` | compactar a demanda | **a verificar** (¿acepta la barra en modo `-p`?) |

## 2. Arquitectura

```
 Tú (chat, voz, app de escritorio)
   │  /codigo <proyecto> <tarea>   /codigo estado|cerrar|compactar   /deshacer
   ▼
 Brain ──► tareas.planear(tipo="codigo") ──► niveles.permitidos()  (techo 3, etiquetas)
   │
   ▼
 ModoCodigo (core/x2/modo_codigo.py, nuevo)
   ├─ Nivel 1: Ollama local ............ explica, revisa, propone diffs chicos
   ├─ Nivel 2: OpenRouter :free / Gemini  SOLO texto público (nunca código del repo)
   └─ Nivel 3: SesionCodigo ─────────────────────────────────────────────┐
         │ contador_claude.puede(tipo="codigo")  → tope / aviso          │
         │ engine.authorize(Request "claude-code")  → tu «sí»            │
         ▼                                                               │
   ┌─────────────────────────────── fuera del proyecto ──────────────┐   │
   │ casa de código (HOME propio, distinto del de /delegar)          │   │
   │   .claude/  credenciales + transcripciones de ESTA sesión       │   │
   │ contenedor/  worktree del proyecto (rama asia/codigo-<id>)      │◄──┘
   │   config/claude-settings.json (dontAsk, allow ./**, deny lista) │
   │   config/hook.jsonl  (hook PreToolUse de Asia: solo metadatos)  │
   └─────────────────────────────────────────────────────────────────┘
         │ salida JSON: uso (tokens) + texto
         ▼
 Medidor de contexto ──► seguir | /compact | sesión nueva con resumen
         ▼
 Revisión: git diff worktree vs. base ──► tú ves el diff ──► «sí» ──► aplicar en tu rama
         ▼                                                          (UndoJournal: /deshacer)
 Bitácora: logs/delegaciones.jsonl, logs/external_audit.jsonl (sin texto), contador (solo números)
```

Piezas que se **reutilizan** tal cual: `delegar.preparar` (worktree con lo protegido fuera vía sparse),
`config_claude_code` (permisos y hook), `ejecutor_real` (Job Object, tope de tiempo), `candado_de_sesion`,
`secretos_de`/`contiene_secreto`, `estado_limpio`, `_instantanea`/`_comparar_instantanea`, `contador_claude`,
`niveles`, `UndoJournal`.

Pieza que **cambia**: `limpiar_sesion` hoy borra todo salvo las credenciales (incluido el historial), lo que hace
imposible `--resume`. El modo código usa una **casa propia** (`paths.CODE_SESSION_DIR`, comprobada con
`carpeta_de_sesion`) donde `limpiar_sesion` gana una lista `CONSERVAR_CODIGO` = credenciales + la carpeta de
transcripciones **solo del id de la sesión activa**; ajustes, hooks, CLAUDE.md, agentes, MCP y demás se siguen
borrando al entrar y al salir. La casa de `/delegar` no cambia.

## 3. Jerarquía por dificultad

El tipo es siempre `codigo` (techo 3, `niveles.TAREAS`). El modelo nunca se autoclasifica.

| Qué | Nivel | Condición |
|---|---|---|
| Explicar un archivo, buscar dónde está algo, resumir un diff, mensaje de commit | 1 local | siempre primero |
| Arreglo de ≤1 archivo y ≤~40 líneas con prueba que pasa | 1 local | si pytest pasa, no sube |
| Pregunta general de programación **sin código del repo** (API de una librería, sintaxis) | 2 OpenRouter :free / Gemini | etiquetas ⊆ `{usuario, publica}`, tu «sí», tope de nivel 2 |
| Cualquier cosa que lleve código, rutas o nombres del repo | **nunca** 2 | etiqueta `proyecto`/`archivo` lo impide (`PUBLICAS`) |
| Cambio en varios archivos, refactor, fallo que el local no resolvió 2 veces (pytest rojo) | 3 Claude | tu «sí» por encargo + contador |
| Lo que tú pidas explícitamente (`/codigo claude …`) | 3 Claude | tu «sí» + contador |
| Proyecto marcado confidencial `local`, o texto con `emocional`/`cifrado`/`secreto` | 1 | nunca sube |

Señales de fallo medibles (como §17.3): error, vacío, tiempo agotado, pytest rojo, diff que no aplica. Se reintenta
una vez en el mismo nivel; luego Asia **propone** subir, no sube sola. Sin nadie presente no sube.

## 4. Medir el contexto y decidir compactar

Medir **sin leer el texto**: solo números.

1. Fuente principal: los campos de uso del JSON de `-p --output-format json` (tokens de entrada, de caché leída y
   creada, de salida). **Nombres exactos a verificar** con la primera llamada real; se guarda solo el número.
2. Respaldo si no vienen: tamaño en bytes de la transcripción de la sesión en la casa de código ÷ 3,5 ≈ tokens
   (estimación; nunca se abre el contenido).
3. Ventana de referencia `V` = 200k salvo que el modelo diga otra (ajuste `modo_codigo.ventana`).

| Contexto usado | Acción |
|---|---|
| < 80 % de V | seguir |
| 80–92 % | seguir; en el próximo encargo, `/compact` antes de mandar la tarea (si `/compact` en `-p` funciona; si no, `--autocompact` fijo a 0,6·V) |
| > 92 %, o 3 compactaciones seguidas, o 7 días sin uso | **sesión nueva con resumen** |
| La sesión dio error de contexto | sesión nueva con resumen, sin reintentar la vieja |

**Qué conserva el resumen** (lo escribe Asia, no Claude, a partir de datos propios; ≤ 1500 caracteres, pasa por
`secretos_de` y se te muestra):
- proyecto (nombre de carpeta, no la ruta), rama base y rama de trabajo, último commit aprobado;
- lista de encargos hechos (título que tú diste) y su resultado (aprobado / descartado / deshecho);
- archivos tocados (rutas relativas) y pruebas que fallaban al cerrar;
- decisiones que tú tomaste en la sesión (las de tus «sí/no», no lo que opinó Claude).

No conserva: texto de respuestas de Claude, contenido de archivos, nada de memoria ni de la charla.

## 5. Flujo de una tarea

1. `/codigo <proyecto> <tarea>`. Asia comprueba: flag, proyecto es repo git, `estado_limpio`, no es Asia ni la casa.
2. `tareas.planear(tipo="codigo", etiquetas={"usuario","proyecto"})` → niveles permitidos. `sensible.motivo(tarea)`
   emocional/cifrado → se queda en local.
3. Nivel 1 intenta. Si resuelve con prueba verde → paso 9 (diff y «sí»).
4. Si falla dos veces → propuesta: «¿Lo paso a Claude Code? Llevas N/M hoy». Vista previa de la tarea (≤1500 car.).
5. `contador_claude.puede(settings)` con tipo `codigo`: si tope → no llama y lo dice; si cerca → aviso en la pregunta.
6. `engine.authorize(Request claude-code)` → tu «sí» (una vez; nunca «siempre» para este tipo).
7. `candado_de_sesion` + `sesion_propia(casa_codigo)`; worktree preparado o reutilizado (misma rama si la sesión sigue).
8. Llamada: `claude -p --resume <uuid>` (o `--session-id <uuid>` la primera vez) `--permission-mode dontAsk
   --settings <contenedor>/config/claude-settings.json --setting-sources user --output-format json -- <tarea+reglas>`.
   `contador_claude.registrar("codigo")`. Ejecutor con Job Object y tope de tiempo.
9. Al volver: `_comparar_instantanea` (nada fuera del worktree), `contiene_secreto` sobre diff y commits, hook.jsonl
   revisado (llamadas negadas). Medidor de contexto (§4).
10. Asia te muestra: resumen en 3 líneas, archivos, `git diff --stat` y el diff (paginado en la app).
11. «sí» → aplica a tu rama (cherry-pick de los commits del worktree) registrando en `UndoJournal` cada archivo
    (copia previa). «no» → se descarta la rama; la sesión sigue para el siguiente intento si quieres.
12. `/deshacer` revierte lo aplicado (las entradas del journal, como hoy) o `/codigo deshacer` = `git revert` del
    cherry-pick si ya hubo commits encima (pregunta antes).

## 6. Permisos por fase

| Fase | Qué puede | Quién decide | Nunca |
|---|---|---|---|
| Abrir sesión / elegir proyecto | leer metadatos git del proyecto | tú (`/codigo`) | proyectos dentro de Asia o de la casa |
| Nivel 1 (local) | leer archivos del proyecto vía motor (`lectura_protegida`) | motor | `.env`, claves, `config/settings.json`, `config/apps.json`, `memory/` |
| Nivel 2 | enviar solo tu pregunta pública | tu «sí» + `niveles` | código, rutas, nombres del repo |
| Nivel 3 (Claude) | `Read/Edit/Write(./**)` dentro del worktree, comandos de `COMANDOS_PERMITIDOS` | `dontAsk` + deny + hook | red, `git push/remote/fetch/pull/clone`, pip/npm, rutas absolutas fuera, CLAUDE.md/AGENTS.md/.mcp.json |
| Revisión | ver diff | tú | — |
| Aplicar | escribir en tu rama, con copia previa | tu «sí» por diff | escribir sin diff mostrado |
| Deshacer | restaurar copias / revert | tú | — |

Lo protegido ni siquiera entra al worktree (`delegar._dejar_fuera`, sparse): `.env*`, `*.key`, `*.pem`, `id_rsa*`,
`config/settings.json`, `config/apps.json`, `memory/*.json` y el resto de `_protegidos_glob()`. Además van negados en
los ajustes y en el hook (tres capas).

## 7. Contador y tope (tipo nuevo `codigo`)

- `contador_claude.TIPOS` gana `"codigo"`; `NOMBRES["codigo"] = "modo código"`. Cuenta cada `-p` (un turno = una
  llamada), no cada herramienta interna.
- Tope propio opcional dentro de `claude_tope_2x`: `{"codigo_dia": N}` además del total; sin él, cuenta en el total.
- Aviso al 80 % (`aviso`) en la pregunta de «sí» y en `/proveedores`; con el tope alcanzado no llama.
- El plan Pro se comparte con tu uso normal: el contador de Asia **no ve** tu uso fuera de Asia. Por eso el tope por
  defecto del modo código es bajo (propuesta: 8/día) y se dice así en `/proveedores`.

## 8. Secretos y datos sensibles

- La tarea que escribes pasa por `secretos_de`, `sensible.motivo` y `niveles.permitidos`: emocional, cifrado,
  memoria, reunión → no sale nunca.
- El worktree no contiene lo protegido; el hook niega lecturas fuera; `--setting-sources user` impide que ajustes
  del repo amplíen permisos.
- Diff y commits que vuelven se revisan con `contiene_secreto` (credenciales de la casa incluidas). Si aparece un
  secreto: no se aplica, se descarta la rama y se avisa.
- Nunca se usa tu `~/.claude` ni `CLAUDE_CONFIG_DIR` (`carpeta_de_sesion`).

## 9. Bitácora (sin texto)

Por llamada en `logs/delegaciones.jsonl` y `logs/external_audit.jsonl` (`origen: claude-code:modo-codigo`):
fecha, id de sesión (uuid), proyecto (nombre de carpeta), nivel, tokens (números), duración, resultado
(aprobado/descartado/deshecho/error), nº de archivos y líneas del diff, nº de llamadas negadas por el hook,
compactación o sesión nueva. **Nunca** tarea, respuesta, diff, rutas absolutas ni nombres de archivo con contenido.

## 10. Riesgos

| # | Riesgo | Mitigación | Residual |
|---|---|---|---|
| R1 | Prompt injection desde archivos del repo (README, comentarios, issues pegados) que ordenan exfiltrar o tocar fuera | Sin red (WebFetch/curl negados), sin MCP, `dontAsk`, deny de rutas fuera, hook con raíz fija, todo pasa por tu diff antes de aplicar | Medio: puede meter código malicioso sutil en el diff; depende de que leas el diff |
| R2 | Exfiltración por la propia respuesta a Anthropic (el modelo ya ve el código) | Es inherente al nivel 3: solo con tu «sí»; lo protegido no está en el worktree; proyectos confidenciales `local` nunca suben | Bajo-medio: el código del proyecto sí sale; es la decisión que tomas al decir «sí» |
| R3 | Ediciones fuera del proyecto (rutas absolutas, `..`, enlaces, `cd`) | `_raices_negadas`, hook con raíz fija, `_instantanea` antes/después del proyecto original y de Asia | Bajo |
| R4 | Ejecución de código del repo (pytest, scripts de build) que hace algo dañino | `COMANDOS_PRUEBAS` negados como hoy; `/codigo` no ejecuta pruebas en el delegado, las corre Asia después con el motor | Bajo; a decidir si se permiten pruebas (pregunta 3) |
| R5 | Bucle de coste (reintentos, sesión que se relanza sola) | 1 reintento, sin subir sin «sí», contador con tope, nada desatendido, `--max-budget-usd` si llegara a usarse API | Bajo |
| R6 | Sesión compartida con tu uso normal del plan Pro: Asia agota tu cupo | Tope bajo por defecto, aviso, `/proveedores` lo muestra; Asia no ve tu uso fuera | Medio: el límite real del plan no es visible desde Asia |
| R7 | La transcripción persistente guarda código y respuestas en disco | Casa de código fuera de Asia y del proyecto; solo la sesión activa se conserva; `/codigo cerrar` la borra; olvidadas >7 días se borran | Bajo-medio: datos en disco local en claro |
| R8 | La transcripción retomada se vuelve vector de injection persistente (un archivo malicioso leído una vez sigue en el contexto) | Sesión nueva tras descartar un diff con hallazgo de secreto o llamadas negadas; `--fork-session` para pruebas | Medio |
| R9 | Segundo plano (`--bg`) deja un proceso fuera del Job Object y del tope de tiempo | Fase 1 sin `--bg`: cada turno es `-p` bajo `ejecutor_real`; "segundo plano" = hilo de Asia que espera | Bajo |
| R10 | Credenciales de la casa aparecen en diff/salida | `secretos_de` antes y después, descarte de la respuesta | Bajo |
| R11 | Ajustes del repo (`.claude/settings.json`, CLAUDE.md, `.mcp.json`) amplían permisos | `--setting-sources user`, `--strict-mcp-config`, deny Edit/Write de esos nombres | Bajo (a verificar si `CLAUDE.md` del repo se sigue leyendo como instrucción: lo hace; es R1) |
| R12 | Cambio de opciones entre versiones de Claude Code | Comprobar `--version` y las opciones usadas antes de cada sesión; si falta una, no corre | Bajo |
| R13 | Conflicto con tus cambios locales mientras la sesión dura días | `estado_limpio` al aplicar; si la base avanzó, rebase del worktree con tu «sí» o sesión nueva | Bajo |

## 11. Preguntas abiertas (para ti)

1. **¿Una sesión por proyecto o una sola a la vez?** Recomiendo **una sola activa** (un candado, menos disco, menos riesgo R7).
2. **Tope por defecto del modo código.** Recomiendo **8 llamadas/día dentro del total**, ajustable.
3. **¿Claude puede correr las pruebas del proyecto dentro del worktree?** Recomiendo **no** en fase 1: las corre Asia después (R4).
4. **Al aprobar: ¿cherry-pick de sus commits o un solo commit tuyo con el diff?** Recomiendo **un solo commit** con mensaje que propones tú (más fácil de deshacer).
5. **¿Nivel 2 para preguntas generales de programación?** Recomiendo **sí, con tu «sí»** y solo sin código del repo.
6. **Retención de la transcripción**: recomiendo borrarla al `/codigo cerrar` y a los 7 días sin uso.
7. **`--bg` real** (sesión que sigue sin Asia abierta): recomiendo **no** hasta tener fases 1–4 probadas.

## 12. Plan por fases (prompt 4)

| Fase | Entrega | Prueba que la cubre | Tiempo | Modelo |
|---|---|---|---|---|
| 0 | Verificación manual: `scripts\x2\probar_modo_codigo.ps1` (lo corres tú): crea sesión con `--session-id`, la retoma con `--resume`, guarda **solo** los nombres de campos de uso del JSON y si `/compact` funciona en `-p` | salida del script (sin texto) anotada en este doc | 20 min | Haiku (redacta el script) |
| 1 | `contador_claude`: tipo `codigo`, `codigo_dia`, nombre en `/proveedores` | pytest: cuenta, tope, aviso, tipo desconocido → nivel3 | 30 min | Sonnet |
| 2 | Casa de código: `paths.CODE_SESSION_DIR`, `CONSERVAR_CODIGO`, `limpiar_sesion` que conserva solo la transcripción de la sesión activa | pytest con carpetas temporales: borra ajustes/hooks/CLAUDE.md, conserva credenciales + sesión activa, borra otras sesiones, rechaza enlaces | 1 h | Sonnet; revisión Opus |
| 3 | `SesionCodigo`: crear/retomar, comando con `--session-id`/`--resume`, worktree reutilizable, candado, ejecutor falso | pytest con ejecutor falso: argumentos exactos, nunca `--continue`, nunca `--add-dir`, nunca tu `~/.claude` | 1,5 h | Sonnet |
| 4 | Medidor de contexto (§4) y resumen de sesión nueva | pytest: umbrales 80/92 %, respaldo por bytes sin abrir el archivo, resumen ≤1500 car. y sin secretos | 1 h | Sonnet |
| 5 | Jerarquía (§3) y flujo `/codigo` en Brain: local → propuesta → «sí» → nivel 3 | pytest: local resuelve no sube; 2 fallos → propone; confidencial/emocional nunca sube; nivel 2 rechaza etiqueta `proyecto` | 1,5 h | Sonnet |
| 6 | Revisión y aplicación: diff en la app, «sí», un commit, `UndoJournal`, `/codigo deshacer` | pytest: sin «sí» no escribe; con secreto en el diff no aplica; `/deshacer` restaura | 1,5 h | Sonnet |
| 7 | Bitácora sin texto y `/codigo estado|cerrar` | pytest: las líneas de bitácora no contienen tarea, diff ni rutas absolutas | 45 min | Sonnet |
| 8 | Revisión de seguridad de todo el diff (R1–R13) | informe; arreglos con prueba | 1 h | **Opus** |
| 9 | Primera sesión real sobre un repo de prueba vacío (lo corres tú) | `test\manual\check_modo_codigo.py` | 20 min | Haiku (resume salida) |

Total estimado: ~9 h de trabajo en varias sesiones. Orden obligatorio: 0 antes que 3 y 4 (dependen de lo verificado).

## 13. Lo decidido (Santiago, 21-dic) y lo implementado

Decisiones de Santiago: **8 llamadas a Claude al día** (dentro del contador existente, `claude_tope_2x.codigo_dia`), **una sola sesión activa**,
y **Claude no corre pruebas en la copia**: las corre Asia aparte (con tu «sí», sobre la copia) y le pasa el resultado en el siguiente pedido.

Qué hace cada pieza (todo con prueba en `test/test_x2_modo_codigo*.py`, Claude Code falso en `test/x2_claude_falso.py`):

| Pieza | Dónde |
|---|---|
| `/codigo iniciar <carpeta>` · `estado` · `pausar` · `reanudar` · `cerrar` · `claude <pedido>` | `modo_codigo.ModoCodigo.comando`, `cableado.OTROS` |
| Lenguaje normal dentro del modo (sin «/») | `cableado.codigo` ← `brain.py` |
| Jerarquía: reglas fijas sobre el texto (`clasificar`); lo fácil/pequeño al local, lo grande a Claude; el local que no puede propone Claude; avisa «[Usé: …]» | `modo_codigo.clasificar`, `_con_local`, `_con_claude` |
| Diff + «sí» antes de escribir en tu proyecto; copia previa en el diario; nunca `.env`, `config/settings.json`, `memory/`, `.claude/`, `CLAUDE.md` | `_proponer`, `_escribir`, `_segura` |
| `/deshacer` (el mismo del diario) | `Comandos2.deshacer` suma la carpeta del proyecto activo |
| Casa de código propia (`paths.CODE_SESSION_DIR`), conserva credenciales + SOLO la transcripción de la sesión activa | `delegar.limpiar_sesion(home, conservar_sesion)` |
| Contexto: JSON de uso → respaldo por bytes sin abrir el archivo; 80 % `/compact`, 92 % o 3 compactaciones o 7 días → sesión nueva con resumen (≤1500 car.); se evalúa al cerrar una tarea o cambiar de módulo y siempre pregunta antes | `decidir_contexto`, `resumen_de`, `_evaluar_contexto` |
| Bitácora sin texto | `logs/codigo.jsonl` (+ `external_audit.jsonl` con origen `claude-code:modo-codigo`) |

Decisiones tomadas al implementar (se pueden cambiar):
- **Sin commit en tu repo**: lo aprobado queda como cambios sin commit (el diario de `/deshacer` los revierte); el commit lo haces tú. Los archivos que Claude borra **no** se borran solos (se avisa).
- **«Segundo plano»** = Asia conserva la sesión entre turnos; cada turno es un `claude -p` bajo `ejecutor_real` (Job Object y tope de tiempo). No se usa `--bg` (R9).
- La copia de trabajo vive en `…\Asia\codigo\copia` (fuera de Asia: Claude Code leería los `CLAUDE.md` de las carpetas de arriba) y se **re-sincroniza con tu proyecto** antes de cada turno (lo no aprobado desaparece de la copia).
- Cada llamada a Claude pregunta («¿Se lo paso a Claude Code?») viendo lo que se envía; **compactar** también pregunta y cuenta como una de las 8. Nivel «red»: el modo confidencial local lo veta.
- Proyectos que no deben subir nunca: `settings.json` → `"modo_codigo": {"locales": ["nombre_de_carpeta"]}` (solo lees tú el archivo; Asia no lo escribe).
- Lo que sigue **a verificar con el binario real** (el script lo mide): nombres de los campos de uso del JSON, si `--resume` retoma la sesión en la casa de código y si `/compact` funciona dentro de `-p` (si no, se cae a sesión nueva con resumen).

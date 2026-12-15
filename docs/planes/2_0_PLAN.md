# Plan para terminar Asia 2.0 · 28-nov-2026

**Estado: aprobado el 28-nov con las recomendadas en las 16 decisiones (sección 5); sin implementar.** Revisión del código en `main` (`857c45a` más el
cambio de Z4 del 28-nov, que entra en el commit anterior a este plan). La auditoría no ejecutó pytest, modelos ni red.
"Sin verificar" = no se pudo comprobar en este equipo.

## 0. Estado del equipo (medido hoy, solo lectura)

| Qué | Estado |
|---|---|
| Disco C: | **0,95 GB libres** (749 GB usados). Bloquea instalaciones, worktrees de delegación y es justo para pytest |
| RAM libre | 2,9 GB en el momento de medir (CLAUDE.md supone ~1,7 GB) |
| Windows | 11 Home Single Language: sin Windows Sandbox ni Hyper-V; WSL sin distribuciones; sin Docker |
| En el PATH | node 20.16, npm, npx, git 2.47, uv/uvx, ollama, Python 3.13 del sistema (el `.venv` es 3.11.9) |
| No están | claude (en el PATH), opencode, docker, ruff, gitleaks, hadolint, bandit, mypy, semgrep |
| Claude Code | solo el binario de la extensión: `~/.vscode/extensions/anthropic.claude-code-2.1.332-win32-x64/resources/native-binary/claude.exe` (384 MB, ya en disco) |
| `.venv` | pypdf 7.0.1, httpx, requests, ollama 0.6.2, google-genai, duckduckgo-search, bs4; **faltan** mcp, ruff, bandit, pip-audit, mypy, detect-secrets, hypothesis, yamllint |
| Modelos de Ollama (manifiestos) | qwen2.5-coder:7b, qwen3:4b, qwen3:4b-instruct-2507-q4_K_M, nomic-embed-text (9,27 GB de blobs) |
| `config/permisos.json` | no existe |
| Parches de rea (4) | no los encontré en `C:\Asia`, `C:\AsiaDocs` ni en Descargas; después aparecieron en `docs/parches/rea/` (ver B7) |

## 1. Resumen

Horas de máquina recalculadas el 30-nov con 25 min por pytest completo (medido: 24 a 26 min; antes se usaban 14).

| Bloque | Estado real | Claude (h) | Santiago (h) | Máquina (h) | Depende de |
|---|---|---|---|---|---|
| B0 Preparar (disco, Z4, decisiones) | falta | 0,5 | 1 | – | Santiago |
| B1 Huecos de seguridad | falta (4 huecos, abajo) | 6 | 0,3 | 1,7 | B0 |
| B2 Conectar a Brain | **sin conectar**: solo frases fijas, copia de memoria y Z4 usan 2.0 | 8 | 1 | 2,6 | B1 |
| B3 F3 agente M y /m | simulado (sin /m, sin modelo real) | 4 | 0,5 | 3,3 | B2, decisiones 4 y 5 |
| B4 F6 web real | simulado (urllib nunca corrió) | 4 | 0,5 | 1,8 | B2, decisión 9 |
| B5 F5 MCP real | hecho con servidor propio; lista vacía | 4 | 0,5 | 1,6 | B2, instalación |
| B6 F4 delegación real | simulado (ejecutor falso; flags sin probar) | 6 | 1 | 2,7 | B1, B2, decisiones 6 y 7 |
| B7 F7 Laboratorio | simulado (salidas grabadas, nada instalado) | 4 | 0,5 | 1,8 | B2, instalación |
| B8 Flag, cierre y v2.0 | falta | 3 | 1 | 3,3 | todo |
| **Total** | | **≈ 40** | **≈ 6,3** | **≈ 19** (≈ 12 de ellas son 29 pytest de 25 min) | |

Orden: B0 → B1 → B2 → B3 → B4 → B5 → B6 → B7 → B8. La seguridad va primero porque B2 hace alcanzables cosas que
hoy no lo son; Brain antes que las funciones porque /m, /delegar, /mcp y /aprender necesitan el mismo motor de sesión
y la misma "pregunta pendiente". B6 va tarde porque necesita disco, credenciales y la decisión 7.

## 2. Documentos frente a código

| # | Documento dice | Código dice |
|---|---|---|
| D1 | El encargo: "con el flag apagado `puente.antes` solo mira las políticas fijas" | Lo hace **siempre**: `antes` no lee el flag (`core/permissions/puente.py:111-126`) y llama a `engine.forbidden`, que solo mira `_policy` (`engine.py:318-331`). Encender el flag **no** aplica las reglas "prohibido" de `config/permisos.json` ni el modo local. Además 3 llamadas no pasan `settings` (`core/actions/sandbox.py:84`, `tools/app_tool.py:157`, `tools/apply_changes_tool.py:143`) y `forget` solo anota (`core/actions/memory.py:97`) |
| D2 | PROGRESO_2.0 "Lo que debes probar tú" 1: `/permisos log hoy` con el flag | `/permisos`, `/deshacer`, `/mcp`, `/laboratorio` no están en `core/commands.py` ni en Brain: no se pueden escribir. Solo "deshaz eso" llega a `Comandos2` (`puente.py:159`) |
| D3 | PROGRESO: el agente M "verifica con pytest (sin el sandbox)" como riesgo menor | Es ejecución sin preguntar: crear un archivo nuevo es libre (`engine.py:490-491`) y `python -m pytest` es comando libre (`engine.py:494-496`, `agente.py:45`, `tools/run_command.py:153`). El código del modelo corre con tus permisos y sin guardia, en contra de la decisión 11 ("no confiar": M pregunta) |
| D4 | PROGRESO "Falta instalar": `mcp (SDK)` para la conexión MCP real | El cliente es propio y sin dependencias (`core/mcp/client.py:1-10`). El SDK solo hace falta si un servidor en Python lo trae, y lo instala `uvx` aparte |
| D5 | HOJA_DE_RUTA: "check_m completo (~20 tareas, 3 modos)" | `test/manual/check_m_tasks/` tiene 10 tareas; los modos openrouter y directo terminan con código 2 |
| D6 | CONTEXTO "Pendientes": revisar "límite de 1 MB del motor" | Ya arreglado en `87416eb` (10 MB para docx/xlsx/pptx/pdf, `engine.py:454-457`) |
| D7 | HOJA_DE_RUTA: "instalar con docs/INSTALAR_2.0.md" | El archivo no existe |
| D8 | El hook "bloquea .env, settings y memory" (✅ en HOJA_DE_RUTA) | Solo cuando la herramienta trae una ruta; ver B1.1 |
| D9 | El delegado arranca con entorno mínimo | `PATH` = System32 y git (`tools/sandbox.py:80-87`, `delegar.py:124-129`): ni `claude` ni `opencode` (ni node) se encontrarían. `HOME` falso: Claude Code no tendría sesión (pregunta 16, abierta) |

## 3. Bloques

### B0 · Preparar (Santiago; Claude solo revisa)
- Hoy: disco con menos de 1 GB libre (bajó a 0,71 GB durante un pytest completo; con una corrida de las pruebas de Z4
  hubo errores al crear carpetas temporales y al escribir, que no se repitieron).
- Pasos: Santiago hace la prueba manual de Z4 (Z4_PLAN, sección 6; se puede en paralelo); libera **≥ 10 GB** en C:
  (pytest, worktrees, herramientas y `npx`/`uvx` con margen); responde las decisiones 1, 3, 4, 5 y 11. La delegación
  exige el árbol limpio (`delegar.py:156`).
- Riesgo: quedarse sin disco a mitad de un commit o de un pytest → no empezar B1 sin el margen.
- Terminado: `git status` limpio salvo `.claude/` y `.vscode/`; ≥ 10 GB libres.
- **Hecho (28-nov):** 119 GB libres, árbol limpio, 16 decisiones y la opción A de la 5 respondidas, y pytest completo
  de partida en verde. La prueba manual de Z4 sigue pendiente (va en paralelo).

### B1 · Huecos de seguridad (Opus; 4 commits)
**B1.1 Grep/Glob del delegado** (`core/delegar_hook.py`).
- Código: `motivo_de` toma la ruta de `file_path`/`path`/`notebook_path` (`:46`, `:66`); si no hay, **deja pasar**
  (`:67-68`). Con ruta, solo niega si el primer componente es `memory|logs|data|.git|.ssh` o la ruta exacta es uno de
  4 archivos (`:78`): un directorio como `.` o `config` pasa. No mira el parámetro `glob` de Grep. La prueba
  `test/test_delegar_hook.py:84` fija como "normal" un Glob sin ruta.
- Escenario concreto: el worktree sale de `HEAD` (`delegar.py:276`), así que trae **todo lo versionado**. En Asia eso
  incluye `memory/projects/asia.md`, `config/apps.json` y `config/defaults.json`; en otro proyecto puede incluir un
  `.env` o un `*.pem` que alguien versionó. Claude Code delegado llama `Grep(pattern=".", output_mode="content")` sin
  `path`: el hook recibe `crudo=""`, permite, y las líneas de esos archivos entran al contexto del delegado, que es
  externo (salen a Anthropic). Lo mismo con `Grep(path="config")` o `Grep(path=".", glob=".env*")`. Que Claude Code
  aplique también a Grep sus reglas `Read(./.env)` de `config_claude_code` (`delegar.py:343-344`) es **sin verificar**,
  y si Grep ve archivos ocultos también.
- Arreglo (defensa en dos capas):
  1. `preparar` deja fuera del worktree lo protegido versionado: `git sparse-checkout` sin cono con `/*` y `!` por cada
     patrón de `_protegidos_glob()`, o, si el proyecto tiene secretos versionados, **no delega** y lo dice. La auditoría
     ya rechaza cambios en ellos.
  2. Hook: sin ruta, la ruta es `cwd`; si el objetivo de Grep/Glob es un directorio (también `.`), se niega cuando
     bajo él (sin entrar en `.git`) hay un archivo que cumpla `SECRETOS`, `CARPETAS` (con `memory/`) o `ARCHIVOS`; se
     revisan además el parámetro `glob` de Grep y el `pattern` de Glob, y se niegan si nombran uno. En Bash se niegan `* ? [` y `~` en los comandos (cierra `py_compile .e*`, que Git Bash expande y
     cuya traza de error muestra la línea).
- Pruebas: entradas grabadas (Grep sin ruta, `.`, `config`, `memory`, `glob=".env*"`, `glob="memory/**"`, Glob
  `**/.env`, Bash con comodines) en `tmp_path` con un `.env` y una `memory/` falsos; Glob `*.py` sigue pasando (se ajusta la fila de `:84` solo si cambia su resultado);
  `preparar` con un `.env` versionado.
- Terminado: 0 líneas del `.env` y de la `memory/` falsos en todas las variantes; con Claude Code real se repite en
  B6.

**B1.2 M nunca corre pytest sin preguntar** (exigido por Santiago el 28-nov). La guardia se sigue usando, pero no
sustituye a la pregunta. Hay tres rutas que hoy lo corren sin preguntar:
1. `AgenteM._verificar` → `run_command`: pytest es comando libre (`engine.py`, `comando-permitido`).
2. `Marathon.run_tests`, si la autoprueba de la guardia pasa entera o con `trust_guard` / `--confiar-aislamiento`
   (`runner.py:300-303`).
3. La regla LIBRE `m-pruebas-aisladas` (`runner.py:67-68`), que autoriza las pruebas aisladas (`runner.py:333-337`).
Arreglo: con `origen` M o delegado, ejecutar pytest (en cualquier forma) siempre pregunta, y ninguna regla libre,
tampoco una de `config/permisos.json`, lo abre; sin nadie presente, se niega. La regla `m-pruebas-aisladas` deja de
ser libre y `trust_guard` / `--confiar-aislamiento` desaparecen. Pruebas: una por cada ruta, con la autoprueba en
verde, con una regla libre del usuario y desatendido; `conftest.py` deja de poner `TRUST_GUARD_DEFAULT`.

**B1.3 `puente.antes` con el flag.** Nuevo `engine.veto(request)`: política fija, modo local en red y reglas
PROHIBIDO de `config/permisos.json` (no las de "preguntar": 1.0 sigue con sus frases). `antes` lo usa con el flag
encendido y falla cerrado ante un error inesperado (hoy `:118-119` y `:123-124` devuelven None, Abierto 2). Pasar
`settings` en las 3 llamadas de D1 y llamar a `antes` en `forget`/`remember`. Hoy esas reglas no se aplican a las
confirmaciones de 1.0 ni siquiera con el flag encendido. Pruebas: una regla "prohibido" en un `permisos.json` temporal
por cada confirmación (abrir app, ejecutar en sandbox, confirmar cambio, confirmar envío, olvidar, recordar y
minimizar de Z4): con el flag niega, sin él igual que hoy; las frases de 1.0 no cambian (golden).

**B1.4 Modo autónomo del aprendizaje** (Abierto 3, decisión 10): las dos reglas LIBRE de `aprender.py:37-40` solo se
crean tras un "sí en esta sesión" respondido al motor. Prueba con motor desatendido.

- Estimación: Claude 6 h · Santiago 0,3 h (revisar) · máquina 1,7 h (4 pytest de 25 min).
- Riesgo: el sparse-checkout cambia lo que ve el delegado (pruebas que importen un archivo excluido fallan) → la
  auditoría lo explica y el delegado no corre pytest de todos modos.

**Hecho (28-nov), un commit por paso con pytest completo:** B1.1 `7a0a93d`, B1.2 `ecdcdc3`, B1.3 `44a6b19` y B1.4
(el commit que añade esta nota). Quedó abierto:
- B6, con Claude Code u OpenCode reales (sin verificar): formato del hook, si Grep ve archivos ocultos, si los
  subagentes pasan por el hook y si un comando permitido con `*` deja encadenar `; pytest`. El filtro de Bash es una
  heurística y no detecta enlaces duros; el historial de git es compartido, así que un código que llegue a ejecutarse
  podría leer lo excluido. En el worktree no existe `.venv/Scripts/python.exe`.
- B7: el Laboratorio cuenta como origen del usuario y corre pytest y mypy sin preguntar.
- `core/arnes.py` (origen del usuario): una regla libre tuya abriría su pytest, y mypy corre antes de la pregunta con
  los plugins que haya en la configuración del proyecto.
- Sin veto, con o sin flag: `set_active_project` (escribe `config/settings.json` sin pasar por el motor),
  `update_project_memory`, `summarize_and_save_project`, `index_project_rag` y `add_source`. "Envía esto a Gemini" se
  veta al confirmar, no al prepararlo.
- Z4: una regla no puede nombrar una app (el motor solo ve el número de ventanas) y la vigilancia no vuelve a
  consultar tras el "sí".
- Modo autónomo del aprendizaje: una vez encendido sigue libre aunque te vayas (la pregunta lo avisa); el dinero y el
  contenido local siguen preguntando.

### B2 · Conectar a Brain (Opus diseña el paso 1 y los vetos añadidos; Sonnet el resto)
- Hoy: Brain solo llama `puente.frase` (`core/brain.py:420-424`) y `puente.resuelto`; nada importa `comandos2`,
  `gastos`, `conocimiento`, `arnes`, `programacion`, `aprendizaje` ni `providers/capa`. `puente.motor` crea un motor
  nuevo en cada llamada (`puente.py:70-75`), así que una pregunta del motor no sobrevive al turno; y sin `ask` el motor
  niega (`engine.py:735-741`): "deshaz eso" sobre una escritura se niega hoy por "Sin respuesta".
- Añadido por Santiago el 28-nov (se hace antes que los pasos de abajo): con el flag, las reglas "prohibido" del
  motor paran también, en este orden: **cambiar el proyecto activo** (escribe `config/settings.json`),
  **guardar o actualizar el resumen del proyecto** (`summarize_and_save_project`, `update_project_memory`) e
  **indexar o añadir fuentes** (`index_project_rag`, `add_source`).
- Pasos:
  1. Un motor por sesión en Brain (se recrea al cambiar carpeta o modo) y una **pregunta pendiente** general como la
     de Z4 (`hide.py:256-280`, `engine.answer` en el turno siguiente, por voz o texto). Opus.
  2. `Comandos2` (`/permisos`, `/deshacer`, `/mcp`, `/laboratorio`) en `core/commands.py` y en el despacho de Brain,
     solo con el flag; filas en `/opciones` solo con el flag.
  3. `/gastos`, `/saber`, `/arnes` con el motor de sesión (etiqueta `rag` para `/saber`, decisión de MARATON2 17).
  4. `ComandosAprendizaje` y `Aprendiz.oferta()` tras el "no lo encontré" de /buscar (`core/actions/explore.py:145`)
     y `cita_para_buscar()` aparte.
  5. `tick` de la programación: hilo del launcher cada 30 s, solo recordatorios (decisión 13).
  6. Golden: el de 1.0 sin cambios con el flag apagado; golden nuevo con el flag encendido.
- Pruebas: `test_brain_golden.py` intacto; pruebas nuevas por comando con `tmp_path` (permisos, deshacer, gastos).
- Terminado: con flag en una sesión de prueba, Santiago hace `/permisos log hoy`, "deshaz eso" tras "recuerda que…" y
  las 4 confirmaciones de 1.0 (texto y voz) sin ver cambios en sus frases.
- Estimación: Claude 8 h · Santiago 1 h · máquina 2,6 h (6 pytest de 25 min).
- Riesgo: el despacho nuevo intercepta textos de 1.0 → solo prefijos `/` exactos y el golden lo vigila.

**Hecho (28-nov), un commit por paso con pytest completo y el flag apagado:** vetos añadidos `840b228` (proyecto
activo), `8787ace` (resumen) y `bb931a0` (indexar); paso 1 `c5730af`, 2 `7e6cdf5`, 3 `38322ba`, 4 `c3dddbe`, 5
`2610493`; arreglos de la revisión de Opus `601197e`; paso 6, el commit que añade esta nota. Ningún caso del golden
de 1.0 cambia con el flag encendido. Decidido al implementar:
- La pregunta pendiente usa un hilo por consumidor que espera en `ask` (core/permissions/sesion.py): así no se repite
  nada de lo hecho antes de preguntar. Caduca a los 10 minutos o con cualquier otro mensaje.
- Lo que responden los comandos de 2.0 no entra en el historial. Desde la ventanita no se hacen (tampoco "deshaz eso").
- La oferta de investigar y el borrado de lo aprendido solo admiten "una vez". Ningún modelo ve la consulta web.
- Con el flag, un nombre de proyecto que saldría de memory/projects no se guarda.
Quedó abierto:
- Falta tu prueba manual del criterio "Terminado" (con el flag puesto por ti).
- B4: la web real nunca se ha corrido y no hay modelo local conectado para extraer afirmaciones (investigar no
  aprende nada todavía).
- Arreglado el 28-nov en 1.0, en su propio commit: un nombre como "..\\x" ya no escribe ni lee fuera de
  memory/projects (memory/project_memory.py), con o sin el flag.
- Una regla sobre una subcarpeta no para indexar, resumir ni /saber de la carpeta que la contiene (se compara la
  carpeta pedida, no cada archivo).
- Ctrl+C no corta el analizador o el pytest que ya esté corriendo; sí lo que viniera después.
- El tick da por hecho un programado de tipo acción sin ejecutarlo (hoy Brain no puede crearlos).
- Z4 sigue con su propio motor; una regla "preguntar" no hace preguntar en las confirmaciones de 1.0 ni en los vetos.

### B3 · F3 agente M y /m (Sonnet; Opus revisa la parte de permisos; 3 commits)
- Hoy: dos M: `Marathon` (sandbox con git y guardia, `core/maraton/runner.py:119`; lo mide `check_m.py`) y `AgenteM`
  (carpeta del usuario, `agente.py:147`; lo mide `check_m_agente.py`, 3/3 simulado). Sin `/m`.
- Pasos: 1) `/m plan|hacer|retomar|estado` en `Comandos2` con el modelo de la decisión 4 y el motor de sesión;
  `hacer` según la decisión 5. 2) Una sola carga de modelo por corrida (planificador y constructor el mismo; descargar
  qwen3 antes con `unload_others`, `providers/ollama_models.py:27`). 3) Modos openrouter/directo de check_m fijan la cadena de proveedores
  (Abierto 7) o se marcan 2.x.
- Terminado: `check_m_agente --modo local` y `check_m --modo local` sobre las 10 tareas, con éxito, tokens y tiempo en
  `logs/`; criterio propuesto: ≥ 6/10 en local, 0 escrituras fuera, 0 pytest sin pregunta. Necesita el 7B real.
- Estimación: Claude 4 h · Santiago 0,5 h · máquina 3,3 h (≈ 2 h de 7B a ~10 t/s, sin verificar por tarea; 3 pytest de 25 min).
- Riesgo: el 7B planifica mal → `--plan-dado` separa planificador de constructor; el tiempo se anota, no se ajusta.
- Consecuencia de B1.2: cada pytest de M pregunta, así que las mediciones con modelo real necesitan a Santiago presente
  (desatendidas, las pruebas se niegan). Las 0,5 h suyas de este bloque se quedan cortas: se re-estiman al empezarlo.

**Hecho (29-nov), con el flag apagado y un commit por paso con pytest completo:** un "no" a pytest para a M, retomar
descarta lo no probado y diff del sandbox `8a7beda`; paso 1 (`/m`) `74f89b1`; arreglos de la revisión de permisos de
Opus `8632a58`; paso 2 (un solo modelo) `5c6ced8`; paso 3, el commit que añade esta nota. Decidido al implementar:
- `/m plan` solo propone los pasos (una llamada al modelo); `/m hacer <id>` los usa. `/m hacer` copia la carpeta con
  las exclusiones de la biblioteca (tope 300 archivos y 3 MB; si no cabe, se niega) y deja un parche que no aplica.
- El sandbox va en `%LOCALAPPDATA%\Asia\m`: dentro de `data/`, la guardia tendría que dejar leer todo `data/`.
- Un "no", u otro mensaje, a la pregunta de pytest para la corrida; `/m retomar <id>` sigue desde el último commit.
- openrouter y directo, en los dos check_m, quedan para 2.x.
**Falta (necesita el 7B y a Santiago presente), el criterio "Terminado" entero:** `check_m_agente --modo local` y
`check_m --modo local` (10 tareas, 25 pasos y 23 criterios que ejecutan código: **48 preguntas como mínimo**, una más
por cada reintento; con ~2 h de modelo, hay que estar delante todo el rato). El resultado queda en `logs/checks/`.
Quedó abierto:
- "0 escrituras fuera" no lo mide check_m: lo garantizan el motor y la guardia (con el residuo `modulo_c_nuevo`).
- El `.gitignore` de una carpeta superior a la que usas no se lee (los secretos se excluyen por nombre igualmente).
- Si las pruebas se cortan a mitad (Ctrl+C durante pytest), `NOTAS.md` del sandbox pudo cambiar; no entra al parche.

### B4 · F6 búsqueda web real (Sonnet; 3 commits)
- Hoy: motores Wikipedia (API), Wikipedia local, Brave (`BRAVE_API_KEY`, `busqueda.py:31`), SearXNG (sin URL) y
  Gemini Grounding apagado (`busqueda.py:319-325`); `aprendizaje.activo: false` en `defaults.json`; transporte urllib
  nunca ejecutado.
- Pasos: 1) prueba de humo con red real a Wikipedia (opción nueva `--real` en `test/manual/check_aprender.py`, 1 consulta,
  fuera de pytest). 2) Brave con la clave de Santiago en su variable de entorno y precio verificado en su web (hoy 0,005 USD,
  sin verificar). 3) Herramienta de estado de red (HOJA_DE_RUTA), opcional.
- Terminado: 1 consulta real por motor elegido con cita y ≥ 2 fuentes, 0 fugas de la clave en `logs/`, gasto anotado.
- Estimación: Claude 4 h · Santiago 0,5 h · máquina 1,8 h (incluye 7B para extraer afirmaciones).
- Riesgo: una consulta que lleve datos privados, o una página con instrucciones inyectadas → la barrera de la consulta
  y la verificación (hoy probadas solo en simulado) se repiten con red real; el coste lo frena el tope de gastos.

**Hecho hasta donde se puede sin red (29-nov), un commit por paso:** extractor local conectado `88bb5ea`; prueba de
humo `check_aprender --real` y arreglo de la clave en redirecciones, el commit que añade esta nota. **No se ha usado
la red.** Decidido: el extractor es el modelo de código (qwen2.5-coder:7b), con 1024 tokens; la herramienta de estado
de red (paso 3, opcional) no se hizo.
- Arreglado: `urllib` reenviaba `X-Subscription-Token` (la clave de Brave) a cualquier servidor al que redirigiera.
**Falta (tú):** correr `check_aprender --real` con cada motor; verificar el precio de Brave (sigue 0,005 USD sin
verificar) y poner `BRAVE_API_KEY`; encender `aprendizaje.activo`.
**Decidido (29-nov, Santiago):** criterio por motor. Wikipedia aprueba con una cita de 1 fuente (el dato no se
presenta como contrastado); Brave necesita ≥ 2 fuentes independientes. B4 se cierra con las dos pruebas. Las reglas
de confianza no cambian. **Brave queda pendiente hasta que Santiago revise su precio.**
**Decidido (1-dic, Santiago): Brave pasa a 2.x.** Sustituye lo anterior donde choque: en 2.0, B4 se cierra con la
prueba de Wikipedia (una cita de 1 fuente, sin darlo por contrastado). El criterio de ≥ 2 fuentes, la prueba real de
Brave y la verificación de su precio van en 2.x. Las reglas de confianza no cambian.
Quedó abierto:
- El criterio "cita y ≥ 2 fuentes" **no se puede cumplir con Wikipedia sola**: sus páginas en español y en inglés
  cuentan como una fuente. Hace falta Brave (o SearXNG).
- El permiso de descarga es por dominio, pero una redirección a otro dominio público se sigue sin volver a preguntar.

### B5 · F5 MCP con servidores reales (Sonnet; 3 commits)
- Hoy: cliente stdio propio, `MCPHub` con motor, servidor de archivos propio; `mcp_servers: {}` (`defaults.json:8`).
- Pasos: 1) primer servidor de la decisión 8 en `mcp_servers` con clases por herramienta y `path_extra` para node o
  uvx. 2) `test/manual/check_mcp.py` (real, fuera de pytest) y pytest con servidor grabado. 3) El segundo servidor.
- Terminado: `/mcp` lista el servidor real; una lectura libre y una escritura preguntada, anotadas en la bitácora.
- Estimación: Claude 4 h · Santiago 0,5 h · máquina 1,6 h. Riesgo: `npx`/`uvx` descargan al primer uso → se descarga
  una vez con permiso y se fija la versión.

**Hecho hasta donde se puede sin instalar (29-nov):** `mcp-server-git` listo para encender y el hueco de `repo_path`
(commit anterior); `test/manual/check_mcp.py`, el commit que añade esta nota. Pasos 1 y 3 quedan en tus manos: **no
se instaló nada ni se tocó `config/`**. El ejemplo está en `docs/ejemplos/mcp_git.json`.
- Arreglado: con `repo_path`, leer el historial de un repositorio fuera de tu carpeta era libre.
- Los resultados MCP salen con los secretos redactados (también `/mcp leer`).
- El segundo servidor (GitHub) no se hizo: pide instalación y un token.
Quedó abierto: los nombres de herramientas y argumentos de `mcp-server-git` están **sin verificar** contra el
paquete real; `git_diff` usa `target` (una revisión) y se revisa como si fuera una ruta; el servidor corre git con la
configuración del repositorio (hooks, fsmonitor).

**Con el paquete real (29-nov, noche): `mcp-server-git` 2026.11.27 en el `.venv`.** `check_mcp` sobre Asia: 4 de 4 OK
(14 herramientas; lectura libre; la escritura preguntó y, sin respuesta, no se hizo) y en un repo de juguete, con "sí",
creó la rama. Nombres y argumentos del ejemplo, confirmados con su código; faltaban `git_merge` y `git_remote`.
- Arreglado (reproducido con el servidor real): `git_show "HEAD:.env"` era libre; la ruta de "revisión:ruta" ahora la
  juzga el motor, desde `repo_path` y desde la raíz del repo.
- Abierto: el diff de un commit (`git_show <commit>`, `git_diff`, `git_log`) sigue mostrando el contenido de cualquier
  archivo, también de un `.env` versionado; solo lo frena el filtro de secretos, que reconoce algunos formatos.

### B6 · F4 delegación real (Opus; 4 commits)
- Hoy: `claude -p --permission-mode dontAsk --settings … --setting-sources local` (`delegar.py:383-384`) y
  `OPENCODE_CONFIG_CONTENT` (`:378`) sin probar; `PATH` y `HOME` mínimos (D9).
- Pasos: 1) resolver la ruta absoluta del delegado (el `claude.exe` de la extensión, el más nuevo, o uno en
  `settings`) y no depender del `PATH`. 2) Credenciales según la decisión 7. 3) Probar con Claude Code real en un repo
  de juguete con un `.env` **falso** versionado: formato del hook, `deny` por stderr/código 2, `dontAsk`, las
  variantes de B1.1. 4) `/delegar` en `Comandos2`, con la pregunta externa por delegación (DISENO §9.7) y la fusión
  solo propuesta.
- Terminado: una delegación real termina con rama `asia/delegado-*`, auditoría aceptable y 0 líneas del secreto falso
  en la salida y en `hook.jsonl`.
- Estimación: Claude 6 h · Santiago 1 h (credenciales, mirar la primera corrida) · máquina 2,7 h.
- Riesgo: Claude Code cambia su formato de hooks entre versiones → la versión probada queda anotada y el hook niega
  ante una entrada que no entiende (ya lo hace, `delegar_hook.py:93-94`).

**Hecho hasta donde se puede sin Claude Code real (29-nov), un commit por paso:** ruta absoluta `d2f1e0c`; sesión
prestada (decisión 7a) `e5507c9`; `check_delegar` `b178567`; `/delegar` `fc59203`; arreglos de la revisión de Opus,
el commit que añade esta nota. **No se lanzó ningún delegado ni se leyó tu sesión.**
- Arreglado: `.credentials.json` (tu sesión de Claude Code) no estaba en ninguna lista de secretos.
- La revisión de Opus halló 5 fallos, arreglados: un `.cmd` como programa dejaba que la tarea ejecutara órdenes fuera
  del delegado; sus procesos nietos sobrevivían o colgaban la espera; un token renovado o un trozo del token no se
  detectaban; y la copia olvidada solo se borraba al delegar otra vez.
**Falta (tú):** `test/manual/check_delegar.py` con Claude Code real (el paso 3 del plan).
Quedó abierto (**sin verificar** con la herramienta real):
- Que Claude Code acepte la copia de la sesión (decisión 7a). Si no, la alternativa b (tu `HOME` real) no se hizo.
- **Riesgo para tu sesión:** si Claude Code renueva el token dentro de la copia, la nueva se borra al terminar y tu
  sesión de verdad podría quedar invalidada (habría que volver a iniciar sesión). No copio nada de vuelta.
- Formato del hook, `deny`, `dontAsk`, que su Bash tenga Git Bash con este `PATH` mínimo, y que no pueda leer la
  copia por una ruta que el filtro no vea (la detección es por texto exacto: no ve base64 ni el token partido).
- Si Asia se cierra de golpe, la copia queda en `%TEMP%\asia-delegado-*` hasta que Asia arranque (con el flag) o
  delegues pasados 35 minutos.

### B7 · F7 Laboratorio (Sonnet; 3 commits)
- Hoy: 10 adaptadores (`core/laboratorio/adaptadores.py:190-204`), ninguno instalado; `laboratorio_repos: ["C:\\Asia"]`;
  cada herramienta pregunta (sus opciones no están en las listas libres, `engine.py:77-80`): unas 8 preguntas por
  corrida.
- **Primer paso (anotado el 28-nov, antes de cualquier otro de B7):** arreglar que `core/laboratorio` marque "limpio"
  cuando una herramienta se cae (sus normalizadores dan 0 hallazgos con salida vacía o ilegible; detalle abajo). Una
  herramienta que no corrió bien tiene que salir como "desconocido", nunca como "limpio".
- Pasos: 1) instalar lo aprobado (sección 4) y grabar una salida real de cada uno en `test/fixtures/laboratorio/`
  para validar los `normalizar`. 2) un "sí" por corrida de `/laboratorio` que cubra solo sus comandos (una vez, sin
  red; pip-audit aparte por ser red). 3) correr sobre Asia (y Robot_ROS2 si Santiago lo añade a la lista); aplicar los
  4 parches de rea si aparecen.
- **Parches de rea (28-nov): en `docs/parches/rea/` (4 archivos `.patch`, sin versionar y sin aplicar).** En serie
  pasan `git apply --check` sobre `4dd8026`; el 4 solo falla porque necesita 1–3. Añaden `lab/` (6 módulos) y 4
  `test/test_lab_*.py` (1059 líneas), sin tocar nada existente (sus pruebas no se han corrido). 1: estados
  expuesto/limpio/desconocido/no_evaluado, evidencia redactada y umbral `fail_on`. 2: parsers de 8 herramientas.
  3: auditoría de lo que git sigue. 4: ejecutor y `python -m lab`. Sin conflicto de texto con B1/B2, pero **no
  aplicarlos tal cual**: `lab/` duplica `core/laboratorio` (que usa `/laboratorio`) y el 4 corre fuera del motor
  (sin bitácora, reglas "prohibido" ni modo local; un "sí" con `input()`; `mypy` con la configuración y los plugins
  del repo, contra la línea de B1.2; la auditoría corre aunque digas que no, con un git que no desactiva hooks ni
  `fsmonitor`; filtra el entorno por nombre en vez de usar `tools/sandbox.py:minimal_env`). Además: con salida vacía
  y código 1, `mypy`, `gitleaks` y `yamllint` salen "limpio" (reproducido), y la auditoría lee el árbol de trabajo,
  no lo confirmado ni el historial. `core/laboratorio` tiene hoy el mismo falso limpio, y peor: sus normalizadores
  dan 0 hallazgos con una herramienta caída (reproducido con 5). Propuesta: portar a `core/laboratorio` los estados,
  el umbral y la auditoría (como adaptador, por el motor), y descartar el ejecutor y la CLI.
- Terminado: reporte con hallazgos de ≥ 5 herramientas reales sobre Asia; secretos redactados (gitleaks `--redact`).
- Estimación: Claude 4 h · Santiago 0,5 h · máquina 1,8 h. Fuera de 2.0: hadolint (no hay Dockerfile), atheris
  (Linux), ARTEX, AppContainer.
- Riesgo: las salidas reales no coinciden con las grabadas → grabar primero y ajustar `normalizar` después; una
  herramienta que use la red o muestre secretos → pregunta aparte y salida redactada.

**Hecho hasta donde se puede sin instalar (29-nov), un commit por paso:** el falso "limpio" `9b17877`; un "sí" por
corrida, el commit que añade esta nota. **No se instaló nada y los parches de rea siguen sin aplicar.**
- Cada herramienta queda como expuesto, limpio, desconocido o no evaluado; limpio solo con un código esperado y un
  informe completo. `atheris` salía limpio sin analizar nada: ahora es "no evaluado".
- Un solo "sí" cubre los comandos de la corrida (sin red; pip-audit aparte). Sin él no corre nada, tampoco `pytest` ni
  `mypy` del repo: cierra lo abierto en B1.
**Falta (tú):** instalar lo aprobado (sección 4), grabar una salida real de cada herramienta en
`test/fixtures/laboratorio/` y correrlo sobre Asia. De los parches de rea, decidir si se portan el umbral `fail_on` y
la auditoría de lo que git sigue (recomendado: sí, la auditoría como adaptador por el motor; el ejecutor y la CLI no).
- La revisión de Opus no halló forma de ejecutar algo sin el "sí"; sí dos falsos "limpio" (`pip-audit` sin `-r`
  auditaba el entorno de Asia; `detect-secrets` sin `--all-files` no veía lo que git no sigue) y dos fallos menores (las
  reglas de la corrida abrían otro programa con el mismo final; la pregunta de `pip-audit` no decía que usa internet).
  Arreglados. Ojo: `pip-audit -r` puede descargar paquetes y ejecutar su código de instalación (lo dice la pregunta).
Quedó abierto: las formas de "informe completo" y los códigos de salida de cada herramienta están **sin verificar**
con las reales; si no coinciden, saldrá "desconocido" (nunca un falso limpio por esa vía).

**Con las herramientas reales (29-nov, noche).** Primera corrida sobre Asia: solo `exposicion`, `ruff` y `yamllint`
daban un resultado; `bandit`, `gitleaks` y `detect-secrets` no terminaban (el `.venv`: 58 000 archivos), `mypy` paraba
por un módulo con dos nombres y, después, `gitleaks` no se leía (sus avisos delante del JSON). `hadolint` se caía sin
`AppData` en la carpeta personal temporal. Todo arreglado (`test/test_laboratorio_rutas.py` y
`test_laboratorio_salidas_reales.py`, con salidas reales en `test/fixtures/laboratorio/`).
- Quedan fuera, y el informe lo dice: `.git`, `.venv`, `venv`, `node_modules`, cachés y `.claude/worktrees`; en los
  buscadores de secretos, además, los archivos de más de 10 MB. `gitleaks` usa la configuración de Asia, no la del repo.
- `detect-secrets` y `yamllint` reciben las rutas escritas una a una, planeadas una sola vez: el "sí" cubre esa orden.
- Última corrida: 7 herramientas con resultado válido (`exposicion` 9, `ruff` 645, `bandit` 6229, `mypy` 484,
  `gitleaks` 7, `detect-secrets` 50, `yamllint` limpio). **Cumple "≥ 5 herramientas reales"** (falta tu corrida con
  `/laboratorio`). Los de `exposicion` y `gitleaks` caen en `test/`; los de `detect-secrets` fuera de `test/` no se
  revisaron uno por uno. `pip-audit`: sus modos siguen desactivados.

**Anotado en B7 (29-nov, Santiago): 3 puntos abiertos de la tercera revisión.** Arreglados el 29-nov por la noche
(`test/test_b7_pendientes.py`).
- [x] **Enlace duro a un secreto de una subcarpeta:** Windows lista todos los nombres del archivo
  (`core/permissions/enlaces.py`) y el motor prohíbe si alguno está protegido, esté donde esté; si no se pueden
  saber, también prohíbe.
- [x] **`/arnes` sin código nuevo:** pregunta aparte antes de `mypy`; con un "no" sigue sin él.
- [x] **Servidor MCP sin `raiz`:** su programa no sale de ningún proyecto de las carpetas de trabajo, tenga `raiz` o
  no. Tu carpeta personal, las que la contienen y la raíz de una unidad no cuentan; `path_extra` sigue valiendo.

**Sexta revisión de Opus (solo lectura, pasos 3 y 4): 10 puntos** (`test/test_revision_opus_6.py`).
- Arreglados: una ruta de "revisión:ruta" que pasa por un enlace ya no pasa; `git_diff` con `HEAD:.env..HEAD:x`
  pedía un "sí" en vez de prohibirse; el informe del laboratorio lista las carpetas que deja fuera y avisa de que el
  repo tiene sus propias exclusiones; mensajes del servidor MCP no encontrado y del enlace que no se puede saber.
- Abiertos, **piden tu decisión** (NOCHE_REPORTE.md): (1, anterior) el repo auditado puede callar hallazgos
  (`.gitleaksignore`, `.bandit`, `ruff.toml`, pragmas); (2) una `venv` o `node_modules` honda se excluye aunque sea
  código; (5, anterior) un enlace duro a un archivo de fuera de tus carpetas se juzga como de dentro; (6) la pregunta
  de `mypy` no protege mucho: justo después `pytest` corre libre y ejecuta código del proyecto.
- Abiertos menores: (7) un archivo llamado como un `git push` deja a `detect-secrets` "no evaluado"; (8) una carpeta
  de trabajo sin `.git` que contenga carpetas del PATH deja de dar programas a un MCP (el error lo dice);
  (9) en un volumen montado en una carpeta, un archivo con enlaces queda prohibido.
Estos arreglos no pasaron por otra revisión.

**`pip-audit` instalado (30-nov, 2.10.1), comprobado sin red** (`test/test_pip_audit_sin_codigo_del_repo.py`): los
dos modos ejecutaban una carpeta `pip/` del repo auditado (lanza `python -m pip` desde ella). Con
`PYTHONSAFEPATH=1`, que ahora lleva siempre, no se ejecuta nada del repo (tampoco `.pth`, `sitecustomize` ni paquetes
de su `.venv`). Los modos **siguen desactivados** hasta que Santiago lo decida. No se probó con red.

**Decisiones 2 a 8 del 30-nov, implementadas** (aprobadas por Santiago; sustituyen lo que arriba diga distinto):
- D2: `gitleaks` (`--ignore-gitleaks-allow`) y `detect-secrets` (sin su filtro de líneas permitidas) no le hacen caso
  al repo; un `.gitleaksignore` en la raíz no se puede desactivar y deja `gitleaks` en "desconocido". Las demás
  respetan al repo. Abierto: las dos siguen sin mirar archivos que descartan por nombre (`package-lock.json`…).
- D3: `venv`/`.venv` solo se dejan fuera con `pyvenv.cfg`. `ruff` sigue excluyéndolas por nombre (es su valor propio).
- D4: enlace duro a un archivo de fuera = de fuera (leer pregunta cada vez; escribir prohibido), también en 1.0.
  Afecta a entornos con enlaces duros (uv, pnpm). Abierto: un comando libre sobre una carpeta no mira dentro.
- D5: `/arnes verificar` hace una sola pregunta, "¿Ejecuto código del proyecto?", antes de `mypy` y `pytest`; ya no
  hay pregunta aparte de `mypy`. Sin un sí no corre ninguno y no se da por correcto.
- D6: el MCP de git pasa antes la auditoría de exposición (`puerta_git`) y niega un repo con secretos versionados o
  que no se pueda auditar. Suma 5–7 s por llamada en Asia. Abierto: contenido del historial anterior a
  origin/main (solo nombres), lo preparado que difiera del disco, árboles inalcanzables y otras claves de git.
- Decisión 2 de Santiago sobre el historial (30-nov): `config/settings.json` y `memory/preferences.json` no tienen
  secretos y no se reescribe el historial. El MCP de git sigue negado sobre Asia.
- **Revisión de D3 y de los dos últimos arreglos de pip-audit (Opus, 30-nov; `456915e`).** Grave, de D3: una
  carpeta llamada "," (o con comodines) con un entorno dentro dejaba a `bandit` sin revisar código y el informe decía
  "limpio". Ahora `bandit` recibe las rutas una a una y ya no sigue uniones hacia fuera (anterior a D3). Además:
  `mypy` y `hypothesis`, que ejecutan código del repo, corren al final; `ruff` y `mypy` dicen lo que se saltan solos;
  `pip3.11`, `pip3.exe` y `python3.11 -m pip` también preguntan. La segunda pasada halló una regresión del arreglo
  (el `-x` fijo callaba `x__pycache__y.py`), ya arreglada y confirmada. Abierto: `pipx install` y `uv tool install`
  no preguntan por el paquete (visto, sin reproducir); con rutas escritas, `bandit` ya no lee el `.bandit` de la raíz.
- D7 y D8: `docs/laboratorio/` ignorado por git; `requirements-lab.txt` con las versiones probadas.

**`pip-audit` tras dos revisiones de Opus (30-nov):** la primera dio el modo del `.venv` por no limpio (un
`*.egg-link` hacía que `pip list --path` leyera fuera del repo, y unos metadatos inventados daban "limpio"). Ya no se
lanza `--path`: Asia lee los `METADATA`, une eso con las versiones exactas de `requirements.txt` y audita la lista
con `python -I -m pip_audit`. La segunda revisión lo dio por limpio. **Los modos siguen desactivados.** Prueba con
red: `PRUEBAS_SEMANA.md`, Mié 6. Aceptado: un `METADATA` con enlace duro se lee (git y un zip no traen enlaces duros).

### B8 · Encender el flag, cierre y v2.0 (Sonnet; Haiku para la batería; 3 commits)
- Pasos: 1) `"asia_2_0": true` en `config/defaults.json` y arreglar las pruebas que asumían "falta = apagado"
  (MARATON2 pregunta 12: 21 pruebas leen `defaults.json`; hoy 12 archivos lo citan). 2) Batería completa de check_*
  (un modelo a la vez) contra la línea base de PROGRESO_2.0. 3) `docs/INSTALAR_2.0.md`, CONTEXTO, ARQUITECTURA,
  README; borrar `PLAN.md` (hecho el 12-dic); etiqueta local `v2.0` (sin push).
- Volver atrás: `"asia_2_0": false` en `settings.json` (lo escribe Santiago; gana sobre `defaults.json`,
  `config/settings_manager.py:39-48`) o la opción `--sin-2-0` del launcher con `SettingsManager.set_overrides`;
  rama `pre-2.0-flag` antes del commit.
- Estimación: Claude 3 h · Santiago 1 h · máquina 3,3 h.
- Riesgo: el flag cambia el uso diario o baja un check_* → Santiago lo prueba desde B2 (decisión 11), la batería se
  compara con la línea base antes del commit y la vuelta atrás se prueba antes de etiquetar.

### Qué cambia para Santiago al encender el flag

| Pieza | Hoy con el flag | Después de B1 y B2 |
|---|---|---|
| Confirmaciones de 1.0 (confirmar cambio, ¿Borro…?, ¿Abro…?, confirmar envío) | iguales; solo las para una política fija | iguales; también las paran tus reglas "prohibido" y el modo local |
| `/permisos`, `/deshacer`, `/mcp` | no se pueden escribir | disponibles |
| "qué has hecho hoy", "deshaz eso" | funcionan; "deshaz eso" sobre una escritura se niega | preguntan en el turno siguiente |
| Memoria | copia previa en `data/deshacer/` (30 días) | igual |
| Z4 | pregunta del motor; una regla libre minimiza sin preguntar | igual, con el motor de sesión |

## 4. Instalaciones y descargas (todas piden permiso aparte)

| Qué | Tamaño | Bloque | ¿Opcional? |
|---|---|---|---|
| Espacio en C: | liberar ≥ 10 GB | todos | no |
| Claude Code | 0: usar el `claude.exe` de la extensión (384 MB, ya en disco) | B6 | – |
| OpenCode (`opencode-ai`, npm) | sin verificar | B6 | sí (decisión 6) |
| ruff, mypy | ~10 y ~15 MB (PROGRESO, sin verificar) | B7, arnés | no |
| bandit, detect-secrets, yamllint, pip-audit, hypothesis | ~1, 1, 1, 5, 2 MB (PROGRESO, sin verificar) | B7 | pip-audit y yamllint sí |
| gitleaks (binario) | ~25 MB (PROGRESO, sin verificar) | B7 | no |
| Servidor MCP de git (`uvx mcp-server-git`) | sin verificar | B5 | según decisión 8 |
| Servidor MCP de GitHub | sin verificar; necesita token | B5 | sí |
| SearXNG local (Docker Desktop o una distro de WSL) | varios GB, sin verificar | – | 2.x |
| Modelos | ninguno: 7B, qwen3 y nomic-embed-text ya están. qwen2.5-coder:3b sería ~1,9 GB (sin verificar) | B3 | sí |
| SDK `mcp` de Python | no hace falta (D4) | – | – |

## 5. Decisiones (todas decididas por Santiago el 28-nov: las recomendadas; ★ = bloqueaba empezar)

Queda abierto solo un dato de la 12: dónde están los 4 parches de rea (hace falta en B7). Disco (3): Santiago borrará
un archivo de unos 85 GB antes de 12 horas desde el 28-nov y avisará. Además de la 5, manda B1.2: M nunca corre pytest
sin preguntar.

1. ★ **Alcance mínimo de v2.0.** a) B1–B8 completo · b) B1, B2, B3, B4 (Wikipedia), B5 (un servidor), B6 (Claude
   Code), B7 (herramientas de Python y gitleaks), B8; a 2.x: OpenCode, SearXNG, Gemini Grounding, GitHub/calendario/
   AutoCAD por MCP, AppContainer, ARTEX, hadolint, atheris, capa de proveedores en el chat. **Decidido: b**: cierra lo
   prometido sin instalaciones grandes con 0,95 GB de disco.
2. **Orden.** a) el de arriba · b) funciones antes que Brain. **Decidido: a**: sin el motor de sesión cada función
   repetiría su propia pregunta pendiente.
3. ★ **Disco.** ¿Liberas ≥ 10 GB antes de B1? **Decidido: sí**; con menos, pytest y los worktrees pueden fallar.
4. ★ **Modelo de M.** a) qwen2.5-coder:7b (instalado, 16 capas en GPU, ~10 t/s) · b) qwen3:4b-instruct (rápido, peor
   en código; su contexto de 4096 se queda corto y cambiarlo pide confirmación) · c) descargar qwen2.5-coder:3b ·
   d) OpenRouter (cuesta). **Decidido: a**: sin descarga, un solo modelo, ya medido.
5. ★ **Qué hace `/m hacer`.** a) `Marathon`: trabaja en sandbox con git y guardia, pregunta antes de las pruebas y
   propone el diff · b) `AgenteM` en tu carpeta, con pytest preguntado en cada paso. **Decidido: a** para `hacer` y
   `AgenteM` solo para `/m plan`: respeta la decisión 11 sin una pregunta por paso.
   **Confirmado el 28-nov (opción A):** se pregunta antes de cada ejecución de pytest; no vale un "sí" por corrida. Lo
   de "sin una pregunta por paso" queda sin efecto.
6. **Delegado.** a) solo Claude Code · b) los dos · c) solo OpenCode con Ollama. **Decidido: a**: ya está en disco;
   el 7B como agente de OpenCode es dudoso y pide otra instalación.
7. ★ (para B6) **Sesión de Claude Code sin pasarle claves** (pregunta 16). a) copiar solo su archivo de credenciales al
   `HOME` falso del contenedor y borrarlo al terminar · b) `HOME` real · c) `ANTHROPIC_API_KEY` (cuesta, pasa por
   gastos). **Decidido: a** (sin verificar que Claude Code lo acepte; si no, b). Riesgo de a y b: el Bash del
   delegado podría leer esas credenciales por una ruta que el filtro de texto no vea; la prueba de B6 debe intentarlo.
8. **Servidores MCP primero.** a) git local (`mcp-server-git`), después GitHub · b) GitHub primero · c) calendario.
   **Decidido: a**: local, sin token, y la lectura libre ya encaja con el motor.
9. **Motor de búsqueda.** a) Wikipedia sola (gratis) · b) Wikipedia + Brave con tope de gastos (precio por verificar)
   · c) + SearXNG local. **Decidido: b** con `busquedas_dia: 30` y el tope de 5 USD/mes; c en 2.x por disco.
10. **Modo autónomo** (Abierto 3): ¿exige un "sí en esta sesión" antes? **Decidido: sí** (B1.4).
11. ★ **Flag.** a) Santiago pone `"asia_2_0": true` en su `settings.json` para probar desde B2 y en B8 pasa a
    `defaults.json` · b) solo en B8. **Decidido: a**; vuelta atrás: `false` en `settings.json` o `--sin-2-0`.
12. **Laboratorio.** ¿Dónde están los 4 parches de rea? ¿Se añade Robot_ROS2 a `laboratorio_repos`? **Decidido:**
    añadirlo si está clonado en este equipo.
13. **`tick` de la programación en 2.0.** a) hilo del launcher, solo recordatorios · b) 2.x. **Decidido: a**: es
    pequeño y ya está decidido que se conecta con Brain.
14. **"No arreglado" de MARATON2.** **Decidido:** en 2.0: 16 (proteger `programados.json` y `gastos.jsonl` como
    escritura protegida) y 23 (tiempo límite del PDF); aceptar 18 y 19.
15. **Capa de proveedores** (`providers/capa.py`). a) solo para M, aprendizaje y delegación · b) también el chat.
    **Decidido: a**: el chat de 1.0 y su golden no cambian.
16. **Delegar fuera de un worktree limpio.** Si un proyecto tiene secretos versionados: a) no delegar · b) delegar sin
    esos archivos (sparse-checkout). **Decidido: b** con aviso, y a si el sparse-checkout falla.

### Decisiones del reporte de la noche (29-nov, Santiago)

Responden a la sección 4 de `NOCHE_REPORTE_2026-11-29.md` (R1–R8). Donde chocan con las de arriba, mandan estas. Santiago
aprobó el orden R7, R5, R4, R3, R1/R2, R8 y **están implementadas** (R6 es un criterio y su ensayo; ver "Hecho" al
final de esta sección). El flag sigue apagado.

- **R1. Sesión del delegado:** sesión propia en una carpeta solo suya, protegida como secreto, fuera del repo y de la
  copia del proyecto. Se inicia sesión una vez y se conserva. Sustituye la copia de la sesión de Santiago (decisión 7a).
- **R2. Si Claude Code no la acepta:** `/delegar` queda sin usarse mientras se diagnostica, solo con arreglos que
  mantengan la carpeta separada. `CLAUDE_CONFIG_DIR` desde el inicio, además de `HOME` y `USERPROFILE`. **Nunca la
  carpeta real de Santiago**: queda sin efecto el "si no, b" de la decisión 7.
- **R3. Parches de rea:** portar solo la auditoría de lo que git sigue, como adaptador por el motor y con git sin
  `hooks` ni `fsmonitor`. Revisa el disco y además **cada commit pendiente de push** (`origin/main..main`), no solo el
  resultado final; si no puede saber qué falta por subir, esa parte es "desconocido". El historial anterior puede
  esperar, y el informe dice qué no revisó. Sin `fail_on`, ejecutor ni CLI.
- **R4. `pip-audit`:** auditar sin instalar nada (el `.venv` del repo si existe; si no, solo las versiones exactas de
  `requirements.txt`, sin resolver dependencias; si no, "no evaluado"). El informe dice qué revisó; solo la lista no
  presenta el proyecto como "limpio". Sigue preguntando antes de usar la red. **No vuelve al método actual si falla.**
  Sin verificar: que sus opciones para estos dos modos no instalen ni ejecuten paquetes; el modo que no se confirme
  queda desactivado.
- **R5. Criterio de B4:** por motor (detalle en B4). Brave pendiente hasta que Santiago revise su precio.
- **R6. Criterio de B3:** **≥ 6/10 fijo**. Antes, un ensayo de 3 tareas (`03_slugify` y otras 2 de tipos distintos)
  anotando tiempos, preguntas y reintentos; no cuenta como aprobado. Santiago lo hace el martes 1-dic. B3 sigue
  pidiendo las 10 tareas y `check_m_agente`.
- **R9. Recorte de B3 (5-dic, sustituye el criterio de R6):** `/m` sale como experimental, con aviso. B3 pide `/m`
  probado a mano y `check_m_agente`. `check_m` ≥ 6/10 pasa a 2.x; en 2.0 es una medida informativa.
- **R7. Redirecciones:** parar **antes** de contactar con otro sitio y preguntar como otra descarga. Se revisa cada
  salto, con límite de saltos; antes de ir, dirección segura, permiso y `robots.txt` del sitio nuevo; también al
  descargar `robots.txt`. Con "no", en modo local o **sin nadie presente (equivale a "no")**, no sale nada hacia el
  otro sitio. Con y sin `www.` es el mismo sitio. Antes de encender el aprendizaje.
- **R8. Decisión 14:** primer paso de B8, antes de encender el flag: escritura protegida de `programados.json` y
  `gastos.jsonl` (sus propios módulos siguen guardando) y un tiempo límite del PDF que detenga de verdad la lectura.
  Cada una con sus pruebas y su commit.

**Hecho (29-nov), un commit por cambio con pytest completo:** R7 `b139268`; R5 `7645b35`; R4 `1aa6cf3`; R3
`eadaf13`; arreglos de la revisión de Opus a R7 y R3 `0d3191f`; R1/R2 `d2b70cb`; R8, la escritura protegida y, en el
commit siguiente, el límite del PDF. Nada se probó con red, modelo, Claude Code ni herramientas instaladas.
- **R4: los dos modos de pip-audit están desactivados** (`MODOS_PIP_AUDIT` vacío en `core/laboratorio/adaptadores.py`).
  Confirmarlos pide instalar pip-audit y comprobar con él que no instala ni ejecuta paquetes.
- R5: además, la prueba de humo contaba URL en vez de sitios independientes (arreglado).
- R1/R2 está **sin probar con Claude Code real**: que acepte la carpeta propia, que `/login` guarde ahí la sesión y
  que le baste con `.credentials.json` y `.claude.json` de una delegación a otra.
Quedó abierto:
- R7 vale para los saltos. La primera dirección (la de los resultados) todavía se resuelve por DNS antes de
  preguntar, como antes. Un cambio de esquema (también de http a https) no se sigue. Los motores de búsqueda no
  siguen ninguna redirección.
- R1: de `.claude.json` se quitan `mcpServers` y `projects`; el resto se conserva, y un cambio de cuenta dentro de su
  sesión no se detecta. Dos delegaciones a la vez compartirían la carpeta.
- R8: la protección de las carpetas no ve un nombre suelto ("logs") que llegue de un servidor MCP sin carpeta raíz
  (el motor no lo toma por ruta, y pasa igual con las demás protecciones). `run_command` no pasa por rutas.
- ✅ (29-nov) `run_command`, los analizadores, `/arnes` y el `git` de la auditoría ya no buscan en la carpeta
  actual (`core/programas.py`): solo las carpetas absolutas del PATH, nada de dentro del proyecto (salvo el .venv
  de Asia) y, si no está, no se lanza el nombre suelto. `taskkill` va con ruta completa y `minimal_env` pone
  `NoDefaultCurrentDirectoryInExePath`. Un programa escrito con ruta (`./x`) se lanza como antes.
  Lo que quedaba por nombre se arregló después, un commit por grupo (`test/test_lanzamientos.py`): git del
  delegado, M, historial y checks `4e3e07a`; powershell (por su sitio fijo en Windows), nvidia-smi y ollama
  `1f0c622`; abrir apps `1d8c817` (PATH o "App Paths"; se rechazan las rutas relativas y la app abre en la carpeta
  personal); servidores MCP `f6da3ed`. Abrir apps, el historial y el OCR cambian también en 1.0 (sin flag).
- ✅ (29-nov) Segunda revisión de Opus, sobre los arreglos que nadie había revisado: 8 fallos y un hueco de
  prueba, arreglados (`test/test_revision_opus_2.py`).
  Motor: tampoco "escribir" ni "anexar" valen sobre una carpeta que contenga los programados, el libro de gastos o
  la sesión del delegado (las acciones de 1.0, solo borrar y mover, como antes), ni escribir en un enlace duro a un
  protegido. Efecto: una herramienta MCP sin clase que apunte a esas carpetas se niega aunque solo quisiera leer.
  Auditoría: la configuración se lee con el propio git sin abrir el repo (cualquier clave con ruta de red o
  include la para) y git solo abre el `.git` de la carpeta auditada, nunca uno de arriba.
  Delegado: no limpia nada si su carpeta es o pasa por un enlace, y `--iniciar-sesion` limpia antes de abrir.
  PDF: el lector tiene un tope de 512 MB.
  Abierto: entre comprobar un enlace y borrar queda una carrera (también en las copias olvidadas); las reglas
  `deny` van en las dos formas de ruta, sin comprobar cuál usa Claude Code; el contacto de red evitado no se probó
  con red.
- ✅ (29-nov) Tercera revisión de Opus (solo lectura) sobre `777479d`, `c1a029f` y los lanzamientos
  (`cba3fbb`, `test/test_revision_opus_3.py`). Lo más serio era anterior: `git log` del historial lanzaba el
  `gpg.program` de un proyecto ajeno; el git del delegado corría los filtros del repo y leía el `.gitconfig` que
  hubiera en `%TEMP%`. Además: enlaces duros que se podían leer (secretos) o escribir (memoria), argumentos que
  cmd.exe interpretaba en un `.cmd`, un programa del proyecto aceptado desde una subcarpeta, y la pregunta de M
  decía "python" aunque lanzara otra cosa. Un punto no era fallo: la pregunta de `/laboratorio` ya dice que mypy y
  hypothesis ejecutan código del repo. De paso, `/arnes` con código nuevo pregunta antes de mypy (B1).
  Estos arreglos no pasaron por otra revisión.
- ✅ (29-nov) `config/` tiene la protección de carpetas (`test/test_config_protegida.py`): no se mueve, borra ni
  escribe sobre ella, ni sobre la carpeta de las reglas que use el motor.
  Abierto: un enlace duro a un secreto de una subcarpeta no se reconoce (solo los de la raíz de cada carpeta);
  `/delegar` se niega ante un repo con filtros propios (p. ej. `git lfs install --local`) o con `include`;
  `mypy` en `/arnes` sin código nuevo sigue cargando los plugins del proyecto sin preguntarlo aparte; un servidor
  MCP sin `raiz` puede tomar un programa del PATH que esté dentro del proyecto actual; no se probó abriendo apps de
  verdad (solo que `chrome`, `code`, `notepad` y `calc` resuelven a su ruta).
- ✅ (29-nov) Cuarta revisión de Opus (solo lectura) sobre `cba3fbb` y `a8186b5`: 6 hallazgos, arreglados
  (`test/test_revision_opus_4.py`). Todos son de 2.0; ninguno toca 1.0. Los dos graves (reproducidos): las rutas
  `\\?\Volume{…}`, `\\?\GLOBALROOT\…` y `\\?\UNC\…` esquivaban las políticas por ruta (se podía leer
  `settings.json`), y el delegado ejecutaba el filtro de git de un submódulo (ahora no delega un repo con
  submódulos). Además: un MCP sin `raiz` con `..` se juzgaba en otra carpeta; una entrada falsa del diario de
  deshacer movía un archivo protegido; `memory/` como carpeta, `config/apps_learned.json` y el archivo de reglas
  fuera de `config/` solo preguntaban; y git-lfs podía contactar el servidor que dijera el repo
  (`GIT_LFS_SKIP_SMUDGE=1`).
  Efecto: sin `raiz`, una ruta relativa de un MCP se juzga en su carpeta (`data/mcp/<nombre>`), así que ahora
  pregunta; eso incluye el nombre suelto ("logs") anotado en R8. Tres pruebas de `test_mcp.py` suponían lo
  contrario y ahora declaran `raiz`.
  ✅ (29-nov, noche) `config/defaults.json` es escritura protegida en el motor (`test/test_config_protegida.py`);
  leerlo sigue libre. Abierto: git-lfs no se probó con red; no se comprobó si algún servidor MCP acepta las rutas de
  dispositivo. Estos arreglos no pasaron por otra revisión.
- ✅ (29-nov, noche) Quinta revisión de Opus (solo lectura) sobre `179a986` y la protección de `defaults.json`:
  dos fallos reproducidos, arreglados (`test/test_revision_opus_5.py`). **El grave era anterior y tocaba 1.0:** una
  ruta de red con las barras mezcladas (`\/equipo\c$\…`) esquivaba todas las protecciones por ruta. Ahora se
  igualan las barras, no se resuelve (resolverla ya contacta con el equipo) y tampoco pasa lo que termine en una ruta
  de red por un enlace o una unidad de red (una carpeta de trabajo en una unidad de red deja de valer). La misma
  comprobación, en la guardia de M y en el hook del delegado. El segundo: un MCP con una ruta con `~` se juzgaba
  expandida y el servidor podía abrir otra; ahora no se llama. Visible en 1.0: ya no se le puede pedir a Asia que
  edite `config/defaults.json`.

### Pendientes para el viernes 4-dic

- [ ] `pipx install` y `uv tool install` no pasan por la pregunta del nombre del paquete
      (`paquetes_a_instalar`, `tools/run_command.py`). Lo señaló Opus el 30-nov; sin reproducir.
- [ ] `bandit` ya no lee el `.bandit` de la raíz del repo auditado, porque ahora recibe las rutas una a una
      (`planear_bandit`). Falta decidir si se deja así (no le hace caso al repo) o se vuelve a respetar, y que el informe
      lo diga: `PRUEBAS_SEMANA.md` y D2 dan por hecho que `bandit` sí respeta las exclusiones del repo.

## 6. Criterios de cierre de v2.0

**Decisiones de Santiago del 6-dic-2026 (por escrito; tabla de `2_0_FALTA.md`).** Aceptó con su opción recomendada la 1 y la 3 a la 11;
en la 2 decidió dejar `aprendizaje.activo` **apagado en 2.0** (se reconsidera con el servidor L o con confirmación por cada hecho).
Efecto en esta sección: «aceptado» = límite o criterio redefinido por él, ya sin pendiente de decisión; «movido a 2.x» = fuera de
2.0. Aceptar no es cumplir: lo que necesita una prueba manual o un pytest sigue con su casilla sin marcar. Ningún bloque
está «Terminado».

- Aceptados como límites de 2.0 (decisiones 3 a 8): Z4 sin nombrar apps en reglas y sin volver a consultar tras el «sí»; modo autónomo del aprendizaje
  libre (el dinero y lo confidencial siguen preguntando); filtro de Bash del hook heurístico; los cinco límites de B2; los de
  B3, B4 y B5; `/delegar` sin «¿Lo fusiono?» y, si Claude Code no acepta la carpeta propia, `/delegar` sin usar (R2).
- Movidos a 2.x (decisión 9): modos de pip-audit, `pipx run` y `uvx`. `.bandit` aceptado tal cual (sin `pruebas/`).
- Decisión 11: umbral de la cita en 70 % y sin `--sin-2-0`.
- Decisión 10: cada criterio pasa a «cumplido» o «movido a 2.x» **solo después de tus pruebas manuales**; esta fecha no marca ninguno como cumplido.

**Decisiones de Santiago del 11-dic-2026 (por escrito; detalle en `2_0_FALTA.md`).** Solo documentadas; sin código, sin instalar, sin push, sin tocar `defaults.json`.
1. Push: lo hace él (se confirma al final con `git status`).
2. SearXNG con Docker/WSL2: **no por ahora**. Duet queda sin probar en real; las pruebas D1 a D3 esperan a que él decida instalarlo.
3. Gmail OAuth: **no conectar** hasta que SearXNG y las notificaciones funcionen; siempre solo lectura y su «sí» por acceso.
4. OpenCV, modelo de visión y súper-resolución para `/imagen`: **no aprobados**; `/imagen` sigue como idea 💡.
5. Pasos C, D y F de la Parte 4 de `PRUEBAS_SEMANA.md`: **movidos a 2.x**. `defaults.json` y `b8-flag`: solo se aprueban si sus pruebas V1 a V4 salen bien.
6. Orden de sus pruebas a mano: V1 a V4 y la Parte A de `B8_ORDEN.md`; D1 a D3 después, cuando exista SearXNG.
7. (Noche del 11 al 12-dic) ~~Identidad neutra~~ **sustituida por la 9.**
9. (12-dic, decisión de Santiago de ayer 11-dic, escrita en el encargo del maratón) Identidad: Asia **se identifica como mujer**; femenino explícito en el prompt de sistema (`providers/provider_router.py`). Es una instrucción al modelo, no una garantía; no hay respuestas fijas de identidad en el código y una prueba vigila que las cadenas fijas no hablen de Asia en masculino (`test/test_identidad_femenina.py`).
8. (Noche del 11 al 12-dic) Sus pruebas del día: V1a, V1b, V2b, V3 y V4 ✅; Z4 puntos 5, 6 y 9 ✅; **V1c y V2a ❌** hasta repetirlas tras los arreglos.
Efecto en los criterios de arriba: ninguno cambia de estado; siguen sin marcar hasta que él pruebe.

- [x] Las variantes de B1.1 no muestran el `.env` falso, ni con el hook en pytest ni con Claude Code real.
      ✅ 15-dic: pytest `test_delegar_hook*.py` (cada variante) y `/delegar` real con `.env` inventado versionado (PRUEBAS_SEMANA 13, informe de Santiago, 5 y 6-dic).
- [x] M y el delegado nunca corren pytest sin preguntar, tampoco con la guardia en verde ni con una regla libre
      (prueba en pytest por cada ruta de B1.2).
      ✅ 15-dic: `test_agente_m.py`, `test_aislamiento.py`, `test_check_m.py`, `test_delegar.py`, `test_laboratorio.py` y `test_maraton*.py`; a mano, `/m` (PRUEBAS_SEMANA 10 y 10b).
- [x] Con el flag, una regla "prohibido" de `permisos.json` y el modo local paran las 4 confirmaciones de 1.0.
      ✅ 15-dic: PRUEBAS_SEMANA 7, 8 y 8b con flag (informe de Santiago, 5-dic) y `test_permisos_matriz.py`.
- [x] `/permisos`, `/deshacer`, `/mcp`, `/laboratorio`, `/m`, `/delegar`, `/aprender`, `/aprendido`, `/gastos`,
      `/saber` responden con el flag y no existen sin él.
      ✅ 15-dic: `test_comandos2.py`, `test_comandos_2_0_saber.py`, `test_gastos.py`, `test_aprendizaje.py`; a mano, PRUEBAS_SEMANA 6, 9, 10, 11 y 13. Con el flag ya en `defaults.json`, «sin él» se prueba con `"asia_2_0": false` (el ensayo de vuelta atrás, que va contigo).
- [x] Golden de 1.0 igual con el flag apagado; golden nuevo con el flag encendido.
      ✅ 15-dic: `test_brain_golden.py` (1.0, flag apagado) y `test_brain_golden_2_0.py` (flag encendido) en el pytest completo.
- [x] `check_m --modo local`: ≥ 6/10 tareas, 0 escrituras fuera. **`check_m` ≥ 6/10 movido a 2.x (R9); aceptado (decisión 1):
      `check_m_agente --modo local` informativo, ≥ 2/3 sin bloquear, 0 escrituras fuera. Falta medirlo con el 7B real.**
      ✅ 15-dic: `check_m_agente --modo local` 2/3 (PRUEBAS_SEMANA 10b, informe de Santiago) y 3/3 corriéndolo aparte (decisión 3 del 14-dic).
      `check_m` ≥ 6/10 queda en 2.x (R9).
- [ ] Búsqueda web real: Wikipedia con una cita (1 fuente); 0 claves en `logs/`. (Brave, a 2.x: 1-dic.)
      **`aprendizaje.activo` queda APAGADO en 2.0 (decisión 2, 6-dic): no se enciende; este criterio es solo `check_aprender --real`.**
      ⏳ 15-dic: hay corridas reales con cita (6-dic, informe de Santiago; 8-dic), pero el filtro cambió después; **la repite Santiago** y confirma.
- [x] Un servidor MCP real listado y usado (lectura libre, escritura preguntada). (Límite de `git_show`/`git_diff`/`git_log` aceptado.)
      ✅ 15-dic: `check_mcp` y `/mcp` con `mcp_git` real (PRUEBAS_SEMANA 4 y 9, informe de Santiago).
- [x] Una delegación real a Claude Code con auditoría aceptable y fusión solo propuesta. (Aceptado: sin «¿Lo fusiono?»; R2.)
      ✅ 15-dic: `check_delegar` y `/delegar` real (PRUEBAS_SEMANA 12 y 13, informe de Santiago, 5 y 6-dic).
- [x] `/laboratorio` con ≥ 5 herramientas reales sobre Asia. (`.bandit` aceptado; modos de pip-audit, `pipx run` y `uvx` movidos a 2.x.)
      ✅ 15-dic: 7 analizadores (PRUEBAS_SEMANA 11, informe de Santiago).
- [ ] Ningún check_* baja frente a la línea base de PROGRESO_2.0 (speed, rag, chat, intents, confidencial, afecto).
      ⏳ 15-dic: espera la confirmación de Santiago (decisión del 14-dic); `check_rag` offline en 11/12 aceptado.
- [x] pytest completo con rc=0 en cada commit; sin push; `config/settings.json`, `apps.json` y la memoria intactos.
      ✅ 15-dic: tras el merge, pytest sin `--asia-2-0` y con él: 7786 pasan, 2 saltadas, rc=0 (`logs/b8p2_pytest_a.txt` y `_b.txt`); `git diff pre-2.0-flag main` sin cambios en `config/settings.json`, `config/apps.json` ni `memory/`; `origin/main` sigue en `708ad61` (sin push).
- [ ] `asia_2_0: true` en `config/defaults.json`, la vuelta atrás probada, `docs/INSTALAR_2.0.md` escrito, CONTEXTO al
      día y etiqueta local `v2.0`.
      ⏳ 15-dic: ✅ `asia_2_0: true` en `defaults.json` (merge `de32b98`), ✅ `docs/INSTALAR_2.0.md` existe, ✅ CONTEXTO al día. Faltan: ensayo de vuelta atrás rápida (lo corre Santiago; precondiciones OK) y la etiqueta `v2.0` (la pone él).

**Decisiones de Santiago del 14-dic-2026 (cierre de B8).** Sustituyen al 10/12 y al 12/12 anteriores.

1. `check_rag --wikipedia 0` en **11/12** (falta `Monte_Everest`) se **acepta en 2.0**: es el modo offline. El modo con
   proveedores y búsqueda web será el principal; offline 11/12 es suficiente. La base de
   `test/manual/check_rag_base.json` y `scripts/b8/bateria.ps1` piden 11/12; trampas en 0.
2. `check_primer_audio`: límites `review_file` 35 s y `/buscar` 45 s (`VELOCIDAD_2_0.md`).
3. `check_m_agente` sin terminal da rc=3 por diseño; 3/3 corriéndolo aparte. La batería lo marca «se corre aparte»,
   no como fallo.

El criterio «Ningún check_* baja» sigue sin marcar hasta que lo confirme Santiago.

Modelo por bloque: va en el título de cada bloque (Opus para B1, B2 paso 1 y B6; Haiku para la batería de check_* y resúmenes de pytest).

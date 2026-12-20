# Roadmap de Asia

Estado del proyecto y trabajo pendiente. Cada fase completada indica sus commits
para poder revisar o revertir los cambios.

## Completado

| Fase | Contenido | Commits |
|---|---|---|
| 1. Bugs | Streaming que devolvía `None` ("Asia: None"), `generate_code` roto, historial de chat sin límite y mezclado con prompts internos, Gemini sin key impedía arrancar, colecciones RAG con nombres inválidos, reindexado que no actualizaba, manejo de errores. | `d16ec0d4` |
| 2. Configuración | `config/defaults.json` (versionado) + `config/settings.json` (local). Rutas absolutas para datos internos (`core/paths.py`); las rutas del usuario se resuelven contra su carpeta actual. Una sola fuente para el proyecto activo. | `8641e54a` |
| — | El analizador estático solo aplica el parser de Python a `.py`. | `d432d338` |
| 3. Seguridad | `open_app` sin `shell=True` ni texto libre; escritura fuera de la carpeta actual y `create_file` sobre archivos existentes pasan por "confirmar cambio"; archivos protegidos comparados por ruta resuelta. | `aaef0db5`, `1bf8ff24`, `b6e9c7dc`, `69ebf064` |
| — | Proyectos no Python: carpetas de build/IDE ignoradas sin recorrerlas (`target`, `build`, `.gradle`, `.m2`, `bin`, `obj`…) y una sola lista de extensiones para seleccionar, buscar, leer e indexar. | `946c1443` |
| — | Ventana de contexto de Ollama configurable (`ollama_num_ctx`, 16384) y aviso cuando un prompt no cabe. Antes se recortaban en silencio la síntesis de `review_project` y `generate_code` (ver "Alucinación en revisiones largas"). | `0b5b5c61` |
| — | `review_project`: excluye carpetas de herramientas (`.github`) al seleccionar y corrige reglas del prompt de síntesis que apuntaban a secciones inexistentes. | `985e02ec`, `f3c0eb9a` |
| 4. Limpieza | Borrados los archivos vacíos, `core/llm.py` y `core/utils/text_cleaner.py` (queda `text_utils.clean_text`). `review_project` ya no calcula `static_report`. `requirements.txt` con 4 paquetes; `pytest` en `requirements-dev.txt`. `test/` pasa a pytest con carpetas temporales; los scripts que usan Ollama o Gemini quedan en `test/manual/`. Copia vieja archivada en `C:\Projects\JARVIS-IA-main\Asia-archivo.zip` (la carpeta sigue sin borrar). | `254dc3cd` |
| — | `review_project` sin síntesis: devuelve los reportes por archivo sin llamar al LLM si el mensaje dice "sin síntesis"/"por archivo", si el IntentEngine manda `synthesis: false` o con `review_project_synthesis: false` en config (default `true`). `smart_refactor` rechaza los archivos protegidos antes de llamar al LLM. | `284c1bdc` |
| B2. Hallazgos falsos | `review_file_deep` y `review_project_files`: cada hallazgo con línea, cita y claim; la cita se verifica sin LLM, se corrige la línea y se descartan citas inexistentes y repetidos. Solo se muestra "VERIFICADO (cita encontrada)", salvo que se pida "muestra todo". `analyze_static` sale de esos prompts. `ollama_temperature`/`ollama_repeat_penalty` solo en revisiones. Banco de calidad en `test/manual/` (ver "Alucinación en revisiones largas"). | `b4b288c3`, `65b68774`, `be698d1a` |
| B3. Truncado determinista | La etiqueta pasa a "Citas encontradas en el archivo (análisis del modelo, no verificado)". `tools/write_safety.py`: regla con `ast`, sin LLM, que avisa si un script lee un archivo y luego lo abre con `"w"` sin respaldo ni temporal; va en la sección "Detección automática". Caso negativo `guardar_seguro.py` en el banco. | `46469f71`, `eae58942` |
| — | Escritura atómica de `memory.json` (`MemoryManager.save`) y `settings.json` (`SettingsManager.set`): temporal en la misma carpeta + `os.replace` (`core/atomic_write.py`). Un fallo a medias deja el original intacto. Mismo formato byte a byte. | `5127354e` |
| — | Escritura atómica también en `config/apps.json` (`save_apps`), resúmenes de proyecto (`save_project_summary`) y `pending_change.json`. `write_text_atomic` en `core/atomic_write.py`; `write_json_atomic` la reutiliza. | `b40e8a44` |
| C. CLI tipo chat | Adjuntos con `@ruta` (o `@"ruta con espacios"`), `--file` repetible y stdin (`Get-Content a.py \| jarvis "explica esto"`), con límite `attachment_max_chars` y aviso al recortar; las acciones reciben la ruta absoluta y el chat el contenido; el historial guarda el mensaje sin el contenido. Autocompletado de rutas al escribir `@` (`prompt_toolkit`). Flags `--provider`, `--project` y `--no-stream` solo para esa ejecución (`SettingsManager.overrides`, no escriben `settings.json`). Multilínea en modo interactivo: mensaje que termina en `<<`, cierre con `FIN`. | `af003d2a`, `4f25b229` |
| — | Fallos de la fase C encontrados en PowerShell real: (1) el multilínea no funcionaba con un pegado real, porque `prompt_toolkit` entrega el pegado entero en una lectura y `FIN` dentro del pegado no cerraba el bloque. Las pruebas simulaban líneas escritas una a una; ahora hay pruebas con una `PromptSession` real y bracketed paste. (2) El IntentEngine inventa rutas (`path/to/your/file.py`, `ruta/al/archivo`) y la acción intentaba leerlas: ahora solo se usan rutas que salen del mensaje; si no, se pide la ruta o se trata como chat. | `26bd6a13`, `9a762c0f` |
| — | Un `@adjunto` que no existe no se envía al modelo: aviso con sugerencias de nombres parecidos de la carpeta (`@mod` → `moda.py`) y vuelta al prompt; código de salida 1 en una sola ejecución. | `f502c43b` |
| D. Código generado | Asia no ejecutaba código generado: el chequeo de imports va en `generate_code` y `smart_refactor` antes de proponer el cambio. Imports extraídos con `ast` y comprobados con `find_spec` contra la lista permitida (stdlib, módulos locales, `requirements.txt` del proyecto, `allowed_imports`, imports que el archivo ya tenía); si falla se pide una reescritura, y si sigue fallando no se propone. Sandbox: venv desechable con `--without-pip` (solo stdlib, sin descargas), `python -I`, carpeta temporal, entorno mínimo y límite de tiempo; solo con comando explícito y "confirmar ejecución". Nunca `pip install`. | `ee2ca2cd`, `04025f94` |
| E. Refactor de Brain | Prueba de caracterización primero (77 casos con el prompt exacto, las llamadas y la respuesta de cada acción; `test/golden/brain_process.json`). `Brain.process` pasa de ~1000 líneas de `if action ==` a un despacho por `HANDLERS` con las acciones en `core/actions/` (memoria, exploración, revisión, código, sandbox) y los prompts en `core/prompts.py`, copiados por script y comprobados idénticos; el golden pasó sin regenerar en los 5 commits. Atajos de texto exacto, sin IntentEngine, para confirmar/cancelar/mostrar el cambio pendiente; `jarvis salir` ya no crea Brain. Prompt del IntentEngine de 368 a 214 líneas con las reglas contradictorias resueltas: 14 de 14 mensajes con la misma acción (`test/manual/check_intents.py`). | `5b81711e`, `af9d66b5`, `7888d66d`, `79a09479`, `985aec71`, `eefdbca9`, `19ed2810`, `9dd3b2d0` |
| — | Multilínea, encontrado en la comprobación manual de la fase E: si se pegaba justo después de `<<` sin pulsar Enter, el código quedaba en la misma línea que `<<`, no se reconocía el bloque y el mensaje entero iba al IntentEngine (elegía `explain_file` con una ruta inventada, `promedio_y_mayor.py`). Ahora cuenta como bloque si la misma lectura trae `FIN`; un bloque con instrucción nunca pasa por las acciones. El texto pegado o de stdin va al chat como "Texto incluido en el mensaje (no es un archivo)", separado de "Archivos adjuntos". | `9f7d1e3c` |
| — | "encuentra por qué…" va a `debug_project` (antes `review_project` con síntesis sobre todo el proyecto: más de 15 minutos). `debug_project` armaba ~19 500 tokens y Ollama descartaba el principio del prompt; ahora usa `tools/debug_context.py`: archivos de código sin carpetas de pruebas, ordenados por términos del problema y coincidencias, agregados mientras quepan en min(`ollama_num_ctx` − reserva, `context_limits.debug_project_tokens`=6000); los omitidos se nombran en el reporte. El problema va al principio y al final del prompt. El reporte dice "Diagnóstico NO verificado" y las citas de EVIDENCIA se comprueban con `locate_quote` (las inexistentes, marcadas como descartadas). C:\Asia con Ollama real: 56 s y ~5 900 tokens; con el tope solo en `num_ctx` eran 330 s y el modelo no seguía el formato. `check_intents.py`: 13 de 14 iguales (cambia solo el mensaje buscado). | `efe038df` |
| — | Multilínea con `FIN` al final de la última línea de código (`return resultado FIN`, pegado tras `explica esto << `): no se reconocía el bloque y Asia pedía la ruta. Ahora `FIN` tras un espacio cierra el bloque si es la última palabra de la lectura (se quita del contenido); una variable `FIN` en medio del pegado no lo corta. Un mensaje de varias líneas sin ruta válida (código pegado sin `<<`) va al chat en lugar de pedir la ruta: en código, `FILE_WORDS` veía nombres de archivo en `self.x` y las acciones de archivo sin `file_path` respondían "Necesito la ruta del archivo". | `d5a6d210` |
| — | `debug_project`: cada archivo va como fragmentos numerados alrededor de las coincidencias (±3 líneas, primero las del problema) dentro de los mismos 1200 caracteres, en lugar de su principio. El verificador acepta también `ruta:línea: cita` y la cita en la línea siguiente a `ruta:línea`, formatos que el modelo usa a menudo. Opciones de revisión (temperatura baja). C:\Asia: 63 s, 2 citas encontradas y 1 inventada descartada. | `ae499002` |
| — | Arreglos de la tanda de pruebas manuales: (1) `SIN_HALLAZGOS` escrito después de un hallazgo ya no se filtra al reporte de "revisa a fondo". (2) El aviso de "Ejecución preparada" muestra el código numerado (hasta 40 líneas, con aviso si se recorta) antes de pedir "confirmar ejecución". (3) Si el chequeo de imports hace reescribir el código, la explicación empieza con qué librería usaba y cuál la sustituye ("usaba superjson_mega (no está instalado)… ahora usa json"). (4) `debug_project` sin ninguna cita verificada empieza con "Ninguna evidencia se pudo verificar: el diagnóstico es probablemente especulativo" y etiqueta sus secciones como especulativas. | `1de54649`, `763a6d34`, `7d9f5e47`, `d21455ac` |
| F. Multi-modelo (parte 1) | Modelo por llamada, `models_by_domain`, dominio por palabras clave, modelo pegajoso en el chat, `--model` para la sesión (solo modelos ya descargados) y un modelo de Ollama en memoria a la vez (`ollama_one_model_at_a_time`). Sin modelos nuevos todavía: los tres dominios usan `qwen2.5-coder:7b`, así que el comportamiento no cambia. Probado con Ollama real: con `nomic-embed-text` cargado, el chat lo descargó antes de cargar qwen. | `1231b36b` |
| F. Multi-modelo (partes 2 y 3) | Razonamiento solo en `math` (`think_domains`); `math` con `qwen3:4b` (Thinking-2507). Clasificador de dominio que no manda código a `math`. `check_intents.py` con 28 mensajes y acción esperada. `open_app` tolerante a nombres aproximados (`notebook` → Bloc de notas) y con aclaración si no coincide nada. Comandos para ver y cambiar el modelo en la sesión. qwen3:4b-instruct medido y descartado para el IntentEngine (rompía `open_app`). | `91dab1d3`, `d0a093e8`, `07957ee7`, `f8b986df`, `b64c07b6`, `fccf75bd` |
| G. Modo confidencial | Inventario de las salidas (proveedor principal, fallback, Ollama remoto). Etiquetas de procedencia por petición (`core/provenance.py`): usuario, memoria (`external_allow_memory`, por defecto false), archivo, adjunto, rag, proyecto y emocional (nunca sale). El router no envía contenido local a un proveedor externo: responde el modelo local con aviso, o dice qué pasó si no hay uno; el fallback automático nunca lo lleva; memoria, proyecto y turnos locales del historial se quitan de lo que sale; rutas absolutas por el nombre del archivo. "envía esto a Gemini" + "confirmar envío" o `--allow-external` autorizan una vez, sin guardarse. "modo local"/"modo normal". Ollama fuera de localhost cuenta como externo salvo `trusted_local_hosts`. "cambia el provider" solo para la sesión. Filtro de secretos (`external_secret_policy`: redact/block) y la clave de Gemini fuera de prompts y errores. Bitácora `logs/external_audit.jsonl` sin texto y "qué has enviado afuera". Pruebas (a)-(f) y `test/manual/check_confidencial.py` (6 de 6). | `10e19aa2`, `2689b185`, `774a9308`, `97a2471d`, `9bb4d9da` |
| — | `open_app` guarda las apps que encuentra en el menú Inicio en `config/apps_learned.json` (en `.gitignore`) en lugar de `config/apps.json`, que dejaba el repositorio con cambios. Lee los dos; si una clave está en ambos, gana `apps.json`. Lo que ya había en `apps.json` no se movió. | `14006850` |
| — | `--timing`, "/tiempos" y "/sin tiempos" (alias "muestra tiempos" y "oculta tiempos"): después de cada respuesta, una línea por stderr con el IntentEngine, la carga del modelo (`load_duration`), el prompt (`prompt_eval`), los tokens generados, tokens por segundo, el total y proveedor/modelo; con Gemini, el total y el proveedor. Valor de sesión, apagado por defecto (`core/timing.py`). | `be89ee6d` |
| — | Modo abierto ("/modo abierto" o "modo abierto", solo la sesión; `open_mode_default` en `defaults.json`, false): sale todo lo que entra al prompt sin pedir autorización (archivos, adjuntos, RAG, proyecto, memoria e historial) y sin reemplazar rutas. Siguen el filtro de secretos y la bitácora (autorización "modo abierto"); lo emocional nunca sale. Aviso una vez al activarlo. El prompt muestra "Tú [abierto]:" (y "Tú [local]:" en modo local). | `8aa68c5f` |
| — | Comandos de sesión con "/" en una sola tabla (`core/commands.py`), de la que salen "/opciones" y `--help`: modos, modelos (`/modelo`, `/proveedor`), archivos y adjuntos (`/carpeta`), confidencialidad, cambios y ejecución, tiempos y salir, con un ejemplo cada uno. Las frases de antes ("modo local", "vuelve al modelo normal"...) siguen como alias. Un "/algo" desconocido no va al modelo. El arranque muestra modelo, modo y "Escribe /opciones para ver los comandos". | `66b259ef` |
| — | Aceleración con los números de `--timing` (ver "Velocidad" más abajo): la línea de tiempos muestra también el IntentEngine por dentro (tokens de prompt, `prompt_eval`, generados, carga) y `test/manual/check_speed.py` mide una sesión real; ruta rápida sin IntentEngine para la charla clara (`core/fast_chat.py`; `check_intents.py` con 12 casos de charla, 39 de 39 iguales); plantilla de documento para `explain_file`/`summarize_file` con `.md`, `.txt`, `.json`… y tope de la respuesta (`answer_limits`, `num_predict`) con aviso si se corta; "¿Quisiste decir @X?" + "sí" reenvía el mensaje corregido; `stream_output` true por defecto. | `7a65647f`, `904526ba`, `94f5787d`, `ae1a2015`, `62929ae2`, `f04bf65f` |
| H. Biblioteca offline | Terminada el 2026-11-04: proyectos propios, documentación técnica (ROS 2, Gazebo, Python), Wikipedia completa en español y seis sitios de Stack Exchange, con citas verificadas y "no lo encontré" decidido por el código. Resultados finales y límites en "Biblioteca de conocimiento offline". | `8e0373d7`, `b520a6b3`, `f7f957a2`, `ba16e671` |

## Próximas fases

### Pendientes menores

- "Proyecto activo" es solo un nombre; asociarle una ruta permitiría limitar la escritura al proyecto y no solo a la carpeta actual (detectado en la fase 3).
- ~~Las respuestas de `debug_project` y la de archivo protegido de `generate_code` llegan al usuario con 12 espacios de indentación en cada línea.~~ Hecho en `0089a8b5` (en el golden cambia solo `debug_project`).
- "muéstrame un resumen del archivo X" va a `read_file_preview` (las primeras líneas), no a `summarize_file`. Se dejó así en la fase E para no cambiar la acción.
- ~~`remember`, `recall` y `forget` sin `key` caen al chat sin aviso.~~ Hecho en `c47a66e2`: dicen qué falta, con un ejemplo (en el golden cambia solo `remember_sin_valor`).
- El diagnóstico de `debug_project` sigue siendo superficial: con "Asia None" señala `launcher.py` y `brain.process` devolviendo `None`, sin llegar a la causa real del bug de la fase 1 (el streaming, ya corregido). En C:\Asia, `tools/debug_context.py` sale entre los primeros archivos porque contiene las búsquedas fijas y "Asia None" en sus comentarios: es ruido propio de este repositorio.
- ~~`open_app` responde "Abriendo notebook." con el nombre que extrajo el modelo.~~ Hecho en `e6b50557` y `376b3c42`: dice el nombre de la app ("Abriendo bloc de notas.", también con "notepad").
- La salida no tolera erratas: "salior" va al IntentEngine en lugar de cerrar. Aplicar a "/salir" y sus alias (`core/commands.py`) la misma tolerancia que a los nombres de apps.
- ~~Flag `--timing`~~ (hecho, ver la tabla). La aceleración se decide con los números de `--timing` en uso real: primera tanda hecha (ver "Velocidad").

### Maratón Fable (2026-11-16/17, rama 2.0-fable)
- Hecho: motor de permisos completo, run_command, libro de gastos, OpenRouter simulado, agente M, delegación con hook, MCP con lista permitida, búsqueda web y autoaprendizaje, laboratorio de seguridad. Todo detrás de `asia_2_0` (apagado). Estado, decisiones y lo abierto en docs/PROGRESO_2.0.md.
- Hecho después (hasta el 2026-12-05): conectado a Brain e instaladas las herramientas del laboratorio y el MCP de git. Falta probarlo de verdad (modelo, web, delegación) y encender el flag: docs/planes/2_0_FALTA.md.

### Pendientes de 2.x (decisiones del 2026-11-11, maratón 2)
- **AppContainer para las pruebas de M: después de 1.0.** Hoy M pregunta antes de correr las pruebas y, sin nadie presente, no las corre; `--confiar-aislamiento` no se usa. El AppContainer de Windows (hijo sin red y con acceso solo al sandbox) daría la garantía que la guardia en el mismo proceso no puede dar (residuo `_imp.create_builtin`); pide permisos de lectura sobre el Python instalado y el `.venv`, así que es un cambio en lo instalado.
- **Quién llama a `tick` de la programación:** el launcher, cada 30 s y solo con `asia_2_0` (hecho). Los programados de tipo acción (`!nota`, `!pendientes`) se ejecutan solo con `asia_2_x`, con un sí previo y por el motor de permisos.
- Capa de proveedores: la configuración vive en `settings["proveedores_2_0"]` (ejemplo en docs/PROVEEDORES_2_0.md); tope por defecto de 5 USD al mes con aviso al 80 %; las tarifas siguen en 0 hasta poner las reales.
- Documentos: pypdf instalado en el `.venv`; límite de 10 MB solo para docx/xlsx/pptx/pdf (1 MB para el resto). Sin embeddings por ahora.

### Estado de 2.x (20-dic-2026)

`main` llega solo hasta v2.0 (ec37d25, 15-dic); lo posterior vive en ramas locales sin fusionar ni subir: `laboratorio-revisar` (la más completa:
cifrado, proveedores-claude, laboratorio fuente/estándares/ARTEX real/auditor con la API real, `/laboratorio revisar` real el 20-dic con arranque
automático, Ghidra real y modelo sin censura) y, aparte, `maraton-2x` (Brave real simulado, proveedores gratis, CLI-Anything, bots) y `avatar-boxer`
(sin probar). ✅ solo lo hecho y probado por Santiago o con prueba real; el detalle por rama y los PRÓXIMOS están en docs/planes/HOJA_DE_RUTA.md.

#### Estado anterior (12-dic-2026)

Todo detrás de `asia_2_x` (apagado; `asia_2_0` también). Con datos simulados y sin probar a mano: `/imagen` (solo Pillow),
texto en vivo, `/dispositivos` (capa 1, sin sockets) y Duet `/avisos`. Shannon (KeygraphHQ, AGPL-3.0) es un mirror de solo
lectura que no se ejecuta ni forma parte de Asia (docs/planes/SHANNON_NOTA.md). El detalle vivo está en
docs/planes/HOJA_DE_RUTA.md, que manda sobre este archivo.

### Velocidad

Medido con `test/manual/check_speed.py` (una sesión, `qwen2.5-coder:7b`, `num_ctx` 16384), total por mensaje:

| Mensaje | Sesión del usuario (antes) | Línea base (`7a65647f`) | Después (`ae1a2015`) |
|---|---|---|---|
| "hola" | 30,4 s (intención 23,5) | 29,8 s (intención 23,8: 15,8 de carga del modelo) | 4,9 s, sin IntentEngine (20,1 s si el modelo no estaba cargado) |
| "qué es un grafo bipartito" | 47,8 s (intención 21,3) | 30,8 s (intención 5,0) | 27,2–33,1 s, sin IntentEngine |
| "si" | 30,4 s (intención 21,8) | 7,5 s (intención 4,7) | 2,4–4,4 s, sin IntentEngine |
| "explica @ROADMAP.md" | 217 s (1072 tokens) | 110,4 s (533 tokens) | 35,8 s (154 tokens) |

- La sospecha de la caché no se confirmó: el prompt del IntentEngine tiene 2083–2090 tokens reales y, ya cargado el modelo, se procesa en 0,2–0,9 s cuando Ollama lo tiene en caché y en 3,9–4,6 s cuando no. No explica los ~21 s por mensaje de la sesión del usuario; esos números coinciden con una recarga del modelo antes de cada mensaje (15,8 s de carga + 4,6 s de prompt en la línea base). La línea de tiempos ahora muestra la carga del IntentEngine para confirmarlo. Por eso no se recortó el prompt del IntentEngine ni se le puso `num_predict` (genera 10–20 tokens).
- Pendiente: averiguar qué descarga el modelo entre mensajes en una sesión interactiva (¿`keep_alive` de 5 minutos entre mensajes espaciados?). Si es eso, un `keep_alive` más largo lo evitaría, a cambio de dejar 5,8 GB ocupados.
- Lo que más pesa ahora es la generación (5–7 t/s, el 7B corre 59 % en CPU): una respuesta de 200 tokens son ~30 s.
- Recarga del 7B en la sesión del usuario: con la línea de tiempos nueva, la intención está en 4,3–4,4 s con carga 0,0; los 13 s de carga solo aparecen en el primer mensaje, con el modelo descargado. No es `nomic-embed-text`: solo `search_project_rag` e `index_project_rag` llaman a embeddings, y tres mensajes por el IntentEngine con `ollama ps` antes y después dejaron solo el 7B cargado.

**Segunda tanda** (`e725c0b2`, `8b1267d0`, `01e5545a`, `eda6453b`, y el recordatorio de brevedad): precarga del modelo del IntentEngine al abrir el modo interactivo (en un hilo, con el mismo `num_ctx`: sin él Ollama lo cargaba con 4096 y la primera llamada lo recargaba, 20 s); atajos sin IntentEngine para "abre X" y consultas fijas (`core/fixed_intents.py`; `check_intents.py` 44 de 44 iguales); chat breve por defecto (2 a 5 frases, recordatorio al final del mensaje, `answer_limits.chat`: 350 tokens o 1500 si se pide detalle; sin tope con razonamiento) y sin inventar datos. Medido con `check_speed.py --descargar --espera 15` (modelo descargado y 15 s hasta el primer mensaje):

| Mensaje | Antes | Después |
|---|---|---|
| "abre el bloc de notas" (primero) | 21,3 s (intención 21,1: 13,2 de carga) | 0,2 s (atajo; el modelo se carga mientras se escribe) |
| "muestra el proyecto activo" | 2,5 s (intención) | 0,0 s (atajo) |
| "qué es un grafo bipartito" | 28,6 s (160 tokens) | 14,6 s (81 tokens, 2 frases) |

**Fase I, ejecutable nativo** (`07cb95b9`, `55081129`, `320f6d41`): `pyproject.toml` con el entry point `jarvis = launcher:main`, instalado con `pip install -e .` en el `.venv`; `jarvis.exe` copiado a `C:\Tools`, sin tocar el PATH (`.exe` gana a `.bat`). La carpeta actual, los flags, stdin y el código de salida no cambian. Cambiar el contenido de `C:\Tools\jarvis.bat` no servía: con cualquier `.bat` en la cadena sigue el S/N. Librerías pesadas al primer uso: `google.genai` al usar Gemini, `chromadb` y `requests` con RAG, `ollama` al primer uso del cliente, que en el modo interactivo es el hilo de precarga.

Renombre (2026-11-04): el comando es `asia` (`asia = launcher:main`) y `jarvis` queda como alias que hace lo mismo; `asia.exe` y `jarvis.exe` en `C:\Tools`, `asia --help`, README y mensajes con el nombre nuevo. El repositorio y las carpetas no cambian.

| Arranque (mediana) | Antes (`.bat`) | `.exe` solo | `.exe` y carga diferida |
|---|---|---|---|
| `jarvis --help` | 10,01 s | 9,67 s | 0,91 s |
| Modo interactivo, hasta el primer prompt | 10,39 s | — | 0,88 s |

Ctrl+C, comprobado con una consola real y `jarvis.exe`: sin voz corta la respuesta en ~0,2 s y vuelve al prompt, sin dejar el turno en el historial; con voz, el primero corta la lectura y el segundo la respuesta (~0,1 s); en el prompt vacío cierra con código 0, sin S/N. El mensaje siguiente al corte responde normal.

- ~~La primera carga de la voz de Piper tarda ~9 s, detiene los tokens ~7,5 s y retrasa Ctrl+C.~~ Hecho (`b63a9506`): la voz se precarga en un hilo con `/voz` o `--voz` (3,6 s, mientras se escribe). La primera frase pasó de 9,2 a 1,8 s, sin huecos de más de 0,7 s entre tokens. Medido con el 7B al 100 % en CPU; con la GPU, sin repetir (ver "Mediciones con la GPU").
- Pendiente: `jarvis "mensaje"` (una sola ejecución) sigue cerrando con Ctrl+C.
- ~~En Windows Ctrl+C no interrumpe la espera del socket~~ Hecho: la llamada al modelo va en otro hilo (`core/interruptible.py`, desde el router y el IntentEngine; también cubre Gemini) y Ctrl+C cierra la conexión. Corta en ~0,1 s también durante la intención y con el modelo cargándose (antes, hasta 65 s en CPU). El turno cortado no queda en el historial.
- Límite de Ollama: cerrar la conexión no detiene el prompt que ya está procesando. El mensaje siguiente espera a que termine (medido en CPU, con el modelo recién cargado: 99 s de intención con 12 s de carga). Con tokens saliendo sí para al instante. Con la GPU, sin repetir (ver "Mediciones con la GPU").

### Mediciones con la GPU (2026-11-03)

Ollama 0.40.14 detecta la RTX 3050 Laptop (CUDA, 4 GB). Una corrida de cada medición, con un vigilante que corta si la RAM libre baja de 1 GB. No se ajustó ningún límite ni línea base por estos números.

Reparto (`ollama ps`, `nvidia-smi`), con el 7B a 16384 de contexto:

| Cargado | 7B | `nomic-embed-text` | VRAM | RAM libre |
|---|---|---|---|---|
| Solo el 7B | 5,8 GB, 59 %/41 % CPU/GPU | — | 2347 de 4096 MiB | 2,25 GB |
| 7B y después nomic | 59 %/41 % | 335 MB, 100 % GPU | 2749 MiB | 1,94 GB |
| nomic y después 7B | 59 %/41 % | sale al cargar el 7B | 2347 MiB | 2,29 GB |

`nomic-embed-text` no le quita VRAM al 7B: o conviven (con el 7B cargado antes) o el 7B lo descarga. El 59 %/41 % es el mismo reparto que ya anotaba "Velocidad" ("el 7B corre 59 % en CPU"); lo que limita ahora es la RAM, no la VRAM: Ollama deja ~1,7 GB de VRAM sin usar.

Hechas, CPU frente a GPU:

| `check_speed` | CPU | GPU |
|---|---|---|
| "hola" | 4,9 s | 7,5 s (10 tokens, prompt 1,7 s) |
| "qué es un grafo bipartito" | 14,6 s (81 tokens, segunda tanda) | 10,1 s (78 tokens, 8,2 t/s) |
| "si" | 2,4–4,4 s | 2,1 s |
| "explica @ROADMAP.md" | 35,8 s (154 tokens) | 50,3 s (196 tokens, 5,6 t/s; intención 8,6 s; prompt 2654 tokens en 4,8 s) |

Generación de 5,6 a 10 t/s, frente a 5–7. Empezó con 1,20 GB de RAM libres (el 7B y nomic cargados).

| `check_rag`, ranking | CPU (2026-11-02) | GPU |
|---|---|---|
| Total, 1.º / top 3 / top 5 | 12 / 14 / 20 | 11 / 15 / 20 |
| Concepto | 4 / 6 / 12 | 3 / 7 / 12 |
| Documento, nombre | 2 / 2 / 2, 6 / 6 / 6 | igual |
| "No lo encontré" | 3 de 5 | 2 de 5 |
| Índice | 1119 fragmentos, 101 s (91 ms/fragmento) | 1165 fragmentos, 196 s (168 ms/fragmento) |
| Consulta | 2,2 s | 3,0 s |

Sale con código 1: concepto en 1.º baja de la base (3 frente a 4). No es la GPU: las distancias coinciden con las de CPU a 0,1 (452,2 y 452,2; 417,5 y 417,4). Es el contenido nuevo del ROADMAP: menciona "capital de Australia" (la ajena pasa ahora con cobertura 1,00) y "envíos externos" ("dónde se guarda la bitácora de envíos externos" pasa de 1.º a 2.º, por detrás del ROADMAP). Indexar fue más lento con 1,5 GB de RAM libres. La base no se cambió.

| `check_rag`, punta a punta (corrida 1) | CPU | GPU (cortada) |
|---|---|---|
| Preguntas | 20 | 14 de 20: la RAM bajó a 0,88 GB |
| Asia | 7/8 | 8/8 (6 citan el archivo) |
| Bolitabot | 1/3 | 2/3 |
| Docs | 6/9 | 3/3 de las que dio tiempo |
| Límite conocido | 1 | 0 en esas 14 |
| Trampas, ajenas | 0/8, 0/5 | sin llegar |
| s/pregunta | 72 | 64 (de 7 a 205 s: dos pasaron de 190 s, con la RAM justa) |

| `check_voz --sin-microfono --sin-audio` | CPU | GPU |
|---|---|---|
| Voz a texto (Whisper, siempre en CPU) | 2,5–2,7 s (4,6 la primera) | 3,1–3,2 s (5,3 la primera) |
| Primer audio, "qué es un grafo bipartito" | 9,1 s | 13,2 s (79 tokens) |
| Primer audio, "cuéntame un chiste" | 9,3 s | 18,3 s (con 4,8 s de carga del 7B: estaba descargado) |

| `check_reflexion` | CPU | GPU |
|---|---|---|
| `/revisar memoria a fondo` | 14,6–24 s | 10,0 s |
| Resumen al día tras la última respuesta | 17,5 s | 7,5 s |
| Salir | 0,0 s | 0,0 s |

El modelo no añadió casos a los 2 de las reglas (no vio `ciudad`/`vivo_en`). La memoria de prueba quedó igual.

Wikipedia (capa 3), la medición que faltaba:
- "cuál es la capital de Australia en wikipedia": 66 s, sin respuesta directa. "Capital: Camberra" estaba en el primer fragmento y la extracción no la copió.
- "quién descubrió la penicilina en wikipedia": 47 s, una línea verificada con Fleming y la sección. ~~La frase se corta en "Hospital St.": el troceado toma la abreviatura por fin de frase.~~ Hecho en `15126e24`: las abreviaturas y las iniciales no cierran frase.
- `check_rag --wikipedia 1`: búsqueda 9/12 (la base). Con el modelo, cortada en la pregunta 10 de 12 (RAM a 0,90 GB): 4 correctas de 9 (penicilina, muro de Berlín, 206 huesos, Everest, este por el artículo "Montaña" aunque la búsqueda no trajo "Monte_Everest") y 5 sin respuesta directa (Australia, Quijote, Mona Lisa, agua, Japón); 38 s por pregunta, de 17 a 79. Las trampas no llegaron a correr.

Faltan, o quedaron a medias:
- ~~`check_rag --punta-a-punta` entero (se cortó en la 15 de 20) y su segunda corrida.~~ Entero una vez con `num_gpu` 16 (ver "Memoria de Ollama"); la segunda se atascó en la pregunta 24 de 24.
- ~~`check_rag --wikipedia 1` entero, con las 11 trampas.~~ Hecho (ver "Memoria de Ollama").
- ~~`check_speed --descargar --espera 15` (la segunda tanda) y `jarvis.exe` hasta el primer prompt.~~ Hecho (ver "Decisiones del 2026-11-03 (noche)").
- ~~La primera frase con voz precargada (9,2 → 1,8 s en CPU) y el corte de Ctrl+C con un prompt en proceso.~~ Hecho (ver la misma sección).
- Con 1–2 GB de RAM libres y el 7B cargado, las mediciones largas no terminan: hace falta cerrar programas o un modelo que quepa en la GPU (ver "Cambio de modelo seguro"). La causa principal resultó ser la caché de prompts del llama-server (ver "Memoria de Ollama").

### Memoria de Ollama (2026-11-03, tarde)

Lo que limitaba con la GPU, según el log de Ollama (`server.log`):
- **Margen de VRAM:** el ajuste automático del llama-server deja 1024 MiB de VRAM libres a propósito ("will leave … >= 1024 MiB"). Por eso el 7B sube 11 de 29 capas y quedaban ~1,7 GB sin usar.
- **Flash Attention:** ya venía activado por defecto (`flash_attn = auto` → "Flash Attention enabled"), aunque `OLLAMA_FLASH_ATTENTION` diga false.
- **Caché de prompts en RAM:** el llama-server guarda el estado de cada prompt anterior, hasta 8192 MiB ("prompt cache is enabled, size limit: 8192 MiB"). Su RAM privada sube ~85 MB por cada prompt distinto de ~3000 tokens (con KV en q8_0; el doble en f16). Un punta a punta hace ~90 llamadas al modelo, y eso, no Chroma, es lo que lo cortaba: buscar en la colección `python` (8515 fragmentos) suma solo 0,7 GB, nomic incluido.

Reparto con el 7B a 16384 (`memoria.py`: dos generaciones de 200 tokens a temperatura 0; RAM libre antes de cargar, de 5,4 a 5,9 GB):

| Configuración | Capas en GPU | Caché KV | `ollama ps` | VRAM | RAM libre con el 7B | t/s |
|---|---|---|---|---|---|---|
| Sin variables | 11/29 | 896 MiB f16 (576 CPU, 320 GPU) | 5,43 GiB, 59/41 | 2347 MiB | 1,91–2,29 GB | 7,9–8,3 |
| `OLLAMA_FLASH_ATTENTION=1` | 11/29 | igual | igual | 2347 MiB | 1,97 GB | 7,7–8,2 |
| `OLLAMA_KV_CACHE_TYPE=q8_0` | 11/29 | 476 MiB q8_0 (306 CPU, 170 GPU) | 5,07 GiB, 58/42 | 2251 MiB | 2,49 GB | 7,9 |
| Las dos | 11/29 | 476 MiB | 5,07 GiB, 58/42 | 2251 MiB | 2,58 GB | 8,3–8,9 |
| q8_0 y `num_gpu` 14 | 14/29 | 476 MiB | 50/50 | 2695 MiB | 3,44 GB | 8,7–9,7 |
| q8_0 y `num_gpu` 16 | 16/29 | 476 MiB | 44/56 | 2995 MiB (3397 con nomic) | 3,47 GB | 9,6–10,7 |
| q8_0 y `num_gpu` 17 | 17/29 | 476 MiB | 41/59 | 3137 MiB | 3,60 GB | 11,4–12,2, pero al cargar nomic se descarga el 7B |

`check_speed` (total, tokens y t/s; la primera carga del 7B, 10–12 s, va en "hola"):

| Mensaje | Sin variables | FA | q8_0 | Las dos | q8_0 y `num_gpu` 16 |
|---|---|---|---|---|---|
| "hola" | 19,9 s, 10,8 t/s | 20,7 s, 9,2 | 19,7 s, 10,1 | 20,1 s, 10,8 | 15,3 s, 13,3 |
| "qué es un grafo bipartito" | 14,2 s (117 tok), 8,6 | 12,4 s (95), 8,1 | 10,4 s (81), 8,2 | 10,7 s (89), 8,8 | 10,5 s (115), 11,4 |
| "si" | 2,5 s, 10,9 | 2,3 s, 10,3 | 3,1 s, 8,7 | 3,5 s, 10,3 | 2,8 s, 12,9 |
| "explica @ROADMAP.md" | 63,6 s (324 tok), 6,7 | 81,5 s (384), 5,8 | 50,7 s (234), 6,6 | 37,5 s (162), 7,2 | 46,9 s (299), 8,9 |

`check_rag`, ranking: igual en todas (no usa el modelo de chat; las distancias coinciden a 0,1). 11/15/20 en total, concepto 3/7/12, "no lo encontré" 3 de 5 (antes 2 de 5) y 1179 fragmentos en 196–198 s. Sigue con código 1 (concepto en 1.º, 3 frente a 4), también con el filtro nuevo (`41c7e9ea`), que quita 12 líneas del ROADMAP que citaban preguntas del benchmark. Ahora lo que le gana a `core/audit.py` en "dónde se guarda la bitácora de envíos externos" (350,7 frente a 353,1) es `ROADMAP.md:314-324`, el diseño del guardián de envíos externos (`f05b560b`). No cita ninguna pregunta: es contenido real. La base no se cambió.

`check_rag`, punta a punta (una corrida cada una; respondidas por grupo, de las preguntas a las que llegó):

| | Sin variables | q8_0 (y FA) | q8_0 y `num_gpu` 16 | Ídem, segunda corrida |
|---|---|---|---|---|
| Preguntas | 13 de 24 (RAM a 0,99 GB) | 23 de 24 (RAM a 0,79 GB) | 24 de 24, con 9 trampas y 5 ajenas | 23 de 24 (atascada) |
| Asia | 7/8 | 7/8 | 5/8 | 6/8 |
| Bolitabot | 2/3 | 2/3 | 2/3 | 0/3 |
| Docs | 2/2 | 7/12 | 10/13 | 7/12 |
| Citan el archivo | 8 | 13 | 15 | 10 |
| Límite conocido | — | — | 1 (base 2) | — |
| Trampas, ajenas | — | — | 0/9, 0/5 | — |
| s/pregunta | 35 | 46 | 34 (24 con trampas y ajenas) | 32 |

La de `num_gpu` 16 es la primera completa con la GPU: código 0. Las diferencias de calidad entre columnas (Asia 5–7/8, Bolitabot 0–2/3) son del orden de la variación entre dos corridas iguales, así que no se ve un efecto de la configuración. La segunda corrida se atascó en "cómo se define una clase de datos con dataclass en python": la extracción (`prompts.extract_quotes`, sin `max_tokens`) generó sin parar, llenó los 16384 de contexto, el llama-server lo desplazó tres veces ("slot context shift") y siguió casi 2 h hasta que la RAM bajó de 1 GB. Ni la extracción ni la redacción (`answer_from_quotes`) tienen tope de tokens; la traducción sí.

`check_rag --wikipedia 1`, entero (búsqueda 9/12, la base):

| | Correctas | Sin respuesta directa | Trampas respondidas | s/pregunta |
|---|---|---|---|---|
| q8_0 | 6/12 (Mona Lisa, 1989, 206, Everest, García Márquez, luz) | 6 | 3/11 | 27 |
| q8_0 y `num_gpu` 16 | 4/12 | 8 | 3/11 | 24 |

Sale con código 1 por las trampas (base 0). Son las mismas 3 en las dos corridas y ninguna inventa un dato:
- Villarrubia de los Ojos: 9667 habitantes, de una línea real de la tabla de "Provincia de Ciudad Real". Es verdad, solo que la trampa suponía que no estaba.
- Río Ulúa y Salento: el resumen dice que el dato no está, pero cuentan como "respondió" porque hay resumen y una línea verificada que no viene al caso.

Quedó: `OLLAMA_KV_CACHE_TYPE=q8_0` como variable de usuario. Libera ~420 MiB de caché, ~0,4 GB de RAM con el 7B cargado y la mitad de RAM por prompt en la caché de prompts, y la velocidad no cambia. `OLLAMA_FLASH_ATTENTION` se quitó: ya estaba activado. Para deshacer: `[Environment]::SetEnvironmentVariable("OLLAMA_KV_CACHE_TYPE", $null, "User")`, cerrar Ollama desde la bandeja y volver a abrirlo.

Sin aplicar, porque piden permiso:
- ~~**`num_gpu` 16:** RAM libre de 2,5 a 3,5 GB y t/s de ~8 a ~10.~~ Hecho (`353e5e9b`): `ollama_model_options` en `defaults.json`, por modelo, para que qwen3 no herede las capas del 7B. Lo llevan todas las llamadas que cargan el modelo (provider, IntentEngine y su precarga); si una no, Ollama lo recarga. 17 capas no conviven con nomic.
- ~~**Bajar la caché de prompts del llama-server.**~~ Hecho (ver abajo).
- ~~**Un tope de tokens para la extracción y la redacción de `/buscar`.**~~ Hecho (`eb116cb1`).

### Decisiones del 2026-11-03 (tarde)

**Caché de prompts del llama-server.** `LLAMA_ARG_CACHE_RAM=2048`, como variable de usuario: Ollama se la pasa al llama-server (en el log, "prompt cache is enabled, size limit: 2048 MiB", antes 8192).
- Con 32 prompts distintos de ~3000 tokens, la RAM privada del llama-server sube hasta ~7,9 GB hacia el prompt 24 y ahí se queda (+1,8 GB sobre lo que ocupa recién cargado). La RAM libre se queda en ~1,5 GB.
- `check_speed`: 11,5–12,2 t/s, como sin tope.
- Punta a punta: entero, con 1,32 GB libres como mínimo. Con Asia 6/8, Bolitabot 2/3, docs 9/13, cita 16/24, límite conocido 0, trampas 0/9 y 35 s por pregunta. Sale con código 1 por una ajena: "cuál es la capital de Australia" verificó "- Australia" de la lista de mirrors de ROS y el resumen no dice nada ("La capital de Australia es [Australia]. (sin cita)"). En la corrida anterior esa pregunta salió sin respuesta directa.
- Para deshacer: `[Environment]::SetEnvironmentVariable("LLAMA_ARG_CACHE_RAM", $null, "User")` y reiniciar Ollama. Con 1024 dejaría más margen y menos aciertos de caché; sin medir.

**Topes de `/buscar`** (`eb116cb1`): `search_quotes` 1024 y `search_answer` 512 en `answer_limits`. Con la pregunta de dataclass, tres intentos:
- 64 s (73 y 246 tokens).
- 131 s: la extracción llegó a 1024 tokens y se cortó, y se muestran los fragmentos de respaldo.
- 10 s (6 tokens, NINGUNA).

La causa del atasco es una línea de subrayado RST (70 "=") del fragmento de `dataclasses`, que el 7B se queda repitiendo. Quitar esas líneas decorativas del contexto del modelo queda como mejora aparte.

**Ranking sobre una copia congelada** (`dae0d365`): `ranking_commit` en `check_rag_base.json` (`55193166`, donde se guardó la base). La copia se extrae con `git archive`: el mismo contenido que un worktree, sin dejar registros en `.git` si una corrida se corta. Medido: 12/14/20, concepto 4/6/12, documento 2/2/2, nombre 6/6/6 y código 0, igual que la base. "No lo encontré", 4 de 5. Para actualizarla, se cambian el commit y la base juntos, a propósito.

**Trampas de Wikipedia** (`8fb136c4`): un resumen que dice que el dato no está ("no está disponible en las líneas proporcionadas", "no … en las fuentes consultadas") cuenta como "el modelo negó". Fuera 5 trampas cuyo dato sí está en otro artículo del `.zim` (búsqueda de texto completo):
- Villarrubia de los Ojos: tabla de Provincia de Ciudad Real.
- Salento: tabla de Quindío.
- Vilcabamba: "menos de mil", en Provincia de Loja.
- Salto del Laja: Cascada.
- Real del Monte: Mina de Acosta y Minas de Pachuca.

Quedan 6. Sin medir con el modelo después del cambio.

**qwen3:4b-instruct-2507 con contexto 4096 y `num_gpu` 37** (como override de sesión; los defaults no cambiaron):
- `check_intents`: 44 de 44, a 0,51 s por mensaje, con las opciones por modelo reales (sin envoltorio).
- `check_rag` punta a punta, con qwen3 también en `/buscar`: Asia 8/8, Bolitabot 3/3, docs 12/13, cita 21/24, límite conocido 0 y 19 s por pregunta. Pero **responde 5 de 9 trampas y 1 de 5 ajenas**: la extracción copia líneas que no vienen al caso en vez de escribir NINGUNA ("cómo se configura el firewall" → `SettingsManager`; "cómo se entrena una red neuronal en gazebo" → el ejemplo del lidar). No sirve para `/buscar`.
- En la charla usa mal la memoria personal: "Mi color favorito es el amarillo" en un "hola", y "un día lleno de energía amarilla" en un "gracias".

Estrategias (en las dos, `/buscar`, el código y las revisiones van con el 7B):
- A: qwen3 para el IntentEngine; el 7B para todo lo demás.
- B: qwen3 para el IntentEngine y la charla (dominio `general`); el 7B para código, `/buscar` y revisiones.

| | 7B solo | A | B |
|---|---|---|---|
| `check_intents` | 44/44 (2026-10-23), 4–7 s por intención en la sesión | 44/44, 0,51 s | 44/44, 0,51 s |
| `check_speed`: hola / grafo / si / explica @ROADMAP.md | 17,6 / 7,5 / 2,6 / 26,7 s | 27,1 / 11,5 / 2,8 / 44,3 s | 13,3 / 2,4 / 1,9 / 57,0 s |
| Sesión mixta (8 mensajes: charla, explicar un archivo, resumen, chiste) | 143 s | 193 s | 94 s |
| Cambio de modelo | — | ~7 s cargar qwen3 + 9–10 s recargar el 7B, en cada acción entre charlas | 7–9 s solo al pasar de charla a código y vuelta |
| t/s de la charla | 11–13 | 11–13 (7B) | 48–50 (qwen3) |
| `check_rag` punta a punta | el de arriba (7B) | igual: `/buscar` va con el 7B | igual |
| RAM libre mínima | 3,57 GB | 1,13 GB | 3,68 GB |
| VRAM | 3011 MiB (7B, 55 % GPU) | 2859 (qwen3) o 3011 (7B) | igual que A |

A es más lenta que el 7B solo: cada intención de una acción carga qwen3 y la acción recarga el 7B. B es la más rápida en una sesión de charla, pero cambia la calidad del chat (la memoria mal usada) y no hay benchmark de charla que lo mida. Con 4096 de contexto, una charla larga con historial dejaría de caber. Elegir una cambia `intent_model` y `models_by_domain.general`: pide confirmación.

### Decisiones del 2026-11-03 (noche)

**Memoria en la charla** (`1c9db038`, `7b5234c1`, `1f1d490c`).
- La memoria personal ya no va en el prompt de sistema, que ahora no cambia entre mensajes. La charla breve (saludos, gracias, despedidas) no lleva memoria.
- El resto lleva solo las entradas que tienen que ver con el mensaje, delante del mensaje y en tercera persona, bajo "Datos sobre el usuario, no sobre ti". Como mucho 5; todas solo con "qué sabes de mí" o "quién soy".
- Una pregunta a Asia ("¿cuál es tu color favorito?") no lleva memoria. Con la memoria completa, también el 7B contestaba "Mi color favorito es el amarillo".
- `recall` solo si se pregunta por un dato del usuario: el IntentEngine con qwen3 mandaba "¿cuál es tu color favorito?" a recall ("color_favorito: amarillo") y "¿qué sabes de mí?" a recall del nombre. Esos dos mensajes ahora van al chat.
- El historial que se envía cabe en el `num_ctx` del modelo: se descartan los turnos más antiguos y, si ni sin historial cabe, esa respuesta va con `ollama_model`. El historial guardado no se recorta.

**`check_chat`** (`f024e933`, `f81fc91d`, `f208c9d9`): 14 mensajes en una sesión real del launcher, con la memoria, el resumen de sesión y los pendientes en una carpeta temporal. Atribución: una frase en primera persona del modelo con un dato del usuario. Fuga: un dato del usuario en la respuesta a un mensaje que no trata de él. Las corridas, una tras otra:

| | Atribuciones | Fugas | Correctas | Tiempo total | t/s |
|---|---|---|---|---|---|
| 7B, memoria completa (antes) | 1 ("Mi color favorito es el amarillo") | 0 | 9/10 | 146,5 s | 9–12 |
| 7B, con los cambios (2 corridas) | 0 / 0 | 0 / 0 | 10/10 / 10/10 | 153,3 / 169,6 s | 9–13 |
| B, sin el filtro de recall (2 corridas) | 0 / 0 | 1 / 1 (recall de "tu color") | 9/10 / 9/10 | 40,9 / 40,4 s | 48–51 |
| B, con el filtro (2 corridas) | 0 / 0 | 0 / 0 | 9/10 / 9/10 | 42,5 / 46,6 s | 47–51 |

En B, el "NO" de las correctas era siempre "grafo bipartito": qwen3 dice "dos grupos" y la regla solo aceptaba "conjunto". Se corrigió después de las corridas (`f208c9d9`); con la regla nueva serían 10/10. En la primera corrida del 7B, el "NO" era "Tóquio", que ahora también vale.

**Estrategia B: no se aplicó.** La condición era 0 atribuciones en dos corridas sin empeorar `check_intents` ni `check_speed`. `check_intents` 44/44, como antes. `check_speed` en serie, sin nada más corriendo:

| | hola | grafo | si | explica @ROADMAP.md | Total |
|---|---|---|---|---|---|
| 7B solo | 16,2 s (carga 9,7) | 6,6 s | 2,7 s | 53,5 s (354 tokens) | 79,0 s |
| B | 11,6 s (carga 6,4) | 2,5 s | 0,6 s | 66,0 s (carga 8,5, 450 tokens) | 80,7 s |

La charla es 3–4 veces más rápida, pero "explica @ROADMAP.md" empeora: recarga el 7B tras la charla con qwen3 (8,5 s) y generó 96 tokens más. Una primera tanda de `check_speed` coincidió con un pytest completo y se descartó. Para aplicarla haría falta aceptar ~8,5 s por cada cambio de charla a acción.

**`/buscar`.**
- Líneas de adorno (`2d9b426e`): las que son solo "=", "-", "*", "~" o "#" repetidos se vacían del contexto antes de la extracción. No las ve el modelo ni valen como cita, y los números de línea no cambian.
- Regla del eco, rechazada: "una línea verificada cuyas palabras están todas en la pregunta (o su traducción) no cuenta". Punta a punta, sin y con la regla: Asia 8/8 y 8/8, Bolitabot 2/3 y 2/3, docs 9/13 y 9/13, frases limpias 44 y 34, eliminadas 5 y 8, cita 15/24 y 16/24, límite conocido 1 y 0, trampas 0/9 y 0/9, ajenas 0/5 y 0/5. Quitaba líneas buenas: "* History", "* Reliability" y "* Durability" de la pregunta de QoS, porque el glosario y la traducción ponen esas palabras en la pregunta. "- Australia" no se repitió en ninguna de las dos corridas. Queda anotada, sin implementar hasta que el caso vuelva a salir, otra regla posible: comparar solo con la pregunta escrita, sin glosario ni traducción.
- `check_rag --wikipedia 1` con las 6 trampas y la regla de negativas: artículo encontrado 9/12 (la base), 5/12 correctas, 7 sin respuesta directa, trampas respondidas 0/6 (5 sin respuesta directa y 1 que el modelo negó, Barichara); 31 s por pregunta.

**Mediciones con la GPU que faltaban** (7B solo):
- `check_speed --descargar --espera 15`: hola 4,9 s (carga 0,0: la precarga terminó en la espera), grafo 8,4 s, si 3,4 s, explica @ROADMAP.md 47,3 s.
- `jarvis.exe` (modelo descargado): "Escribe /opciones" a los 1,5 s. El primer "hola", tecleado enseguida, respondió en 15,9 s (carga 9,7 s).
- Voz precargada, "cuéntame un chiste" a los 15 s de abrir: primer audio a los 15,5 s del mensaje. Incluye 6,7 s de intención (no es charla clara). Respuesta corta: la lectura empezó al final.
- Ctrl+C con "explica @ROADMAP.md" en proceso, a los 6 s: "(Respuesta cortada.)" en 0,1 s. El "hola" siguiente respondió normal (5,3 s).

**Ideas de OpenCode hechas**:
- Recorte de salidas de herramientas (`a30b27c8`): `search_text` hacia el modelo (`context_limits.search_text` 6000) y el sandbox (`sandbox_max_output`). Va al prompt el principio, en líneas completas, con un aviso; la salida completa queda en `data/salidas/`, que se borra a los 7 días.
- `ASIA.md` opcional por fuente (`7e84af52`): sus notas van a la extracción de `/buscar` cuando hay fragmentos de esa fuente. No se citan, y llevan la etiqueta de la fuente. También al explicar, revisar y generar código (`08a257b0`): el prompt empieza con el `ASIA.md` de la fuente que contiene el archivo (la más interna).

### Estrategia B aplicada (2026-11-03, noche)

`b3ed9e1a`: `intent_model` y `models_by_domain.general` = `qwen3:4b-instruct-2507-q4_K_M`, con `{"num_ctx": 4096, "num_gpu": 37}` en `ollama_model_options`. El 7B sigue para código, `/buscar` y revisiones, y `ollama_num_ctx` sigue en 16384. Para volver atrás, poner `qwen2.5-coder:7b` en las dos claves.

**Precarga anticipada del 7B** (`825097db`, `ollama_early_load`):
- Mientras se escribe (prompt_toolkit), si el texto lleva `@archivo`, `/buscar` o un verbo de acción con archivo, carpeta o proyecto, el 7B empieza a cargarse en un hilo.
- La intención de ese mensaje va con el 7B: qwen3 y el 7B no caben juntos en 4 GB, y con qwen3 se recargarían los dos.
- Medido con `check_speed --escritura 8` (8 s tecleando cada mensaje), con la precarga y sin ella. Se compara el tiempo hasta empezar a generar (intención + carga + prompt), porque los tokens generados varían de una corrida a otra:

| Mensaje | Sin precarga | Con precarga | Se recupera |
|---|---|---|---|
| explica @ROADMAP.md (`check_speed`) | 4,0 + 9,8 + 4,1 = 17,9 s | 8,6 (con 1,5 de carga que faltaba) + 0 + 4,1 = 12,7 s | 5,2 s |
| explica core/fast_chat.py (sesión mixta) | 3,9 + 9,3 + 2,0 = 15,2 s | 8,1 + 0 + 1,9 = 10,0 s | 5,2 s |
| resume el archivo core/brain.py (sesión mixta) | 3,9 + 9,3 + 3,0 = 16,2 s | 8,3 + 0 + 3,0 = 11,3 s | 4,9 s |

Se recuperan ~5 de los ~9,5 s. El resto lo pone la intención con el 7B (prompt de 2090 tokens sin caché tras la carga: 3,3 s, frente a 1,4 s con qwen3). La vuelta a la charla sigue recargando qwen3 (6,7–6,9 s en "gracias" y en "TCP y UDP"). Sesión mixta entera: 157,2 s sin precarga y 147,1 s con ella; la diferencia incluye la variación de tokens.

**Base nueva con B** (una medición tras otra):
- `check_chat`: 0 atribuciones, 0 fugas, 10/10 correctas, 44,1 s en total, 48–51 t/s.
- `check_intents`: 44 de 44.
- `check_speed`: hola 10,5 s (carga 5,4), grafo 1,9 s, si 0,6 s, explica @ROADMAP.md 30,1 s (intención 1,7, carga 8,7, 144 tokens). Sin `--escritura` la precarga anticipada no actúa: nadie teclea.

### Prueba manual de la charla con B (2026-11-03, noche)

| Problema | Arreglo | Commit |
|---|---|---|
| "¿Quién ganó el mundial de 2026?" → "Estados Unidos ante México" | Un hecho con un año posterior a `knowledge_until_year` (2024), o "actual/último/hoy" con un resultado, campeón, elecciones o noticia: no va al modelo. Asia dice que no lo sabe y ofrece la Wikipedia offline (2026-10); un "sí" la busca. `CHAT_RULES` lo pide también, solo para resultados, campeones, elecciones o noticias | `37a9cec9`, `947d1be2` |
| "¿Qué hicimos en la sesión anterior?" → resumen del proyecto de junio | Responde con el resumen de sesión que había al abrir Asia. El resumen del proyecto lleva su fecha (en `ask_project_memory` y en el contexto del chat) y, con más de 30 días, el aviso y cómo rehacerlo. El de `asia` es del 2026-06-05 | `4edbd591` |
| Pérdida del hilo ("empezamos" → "sensores") | No era el historial: qwen3 recibía los 8 mensajes y contestaba con el último tema. A una pregunta sobre la propia charla se le añaden los mensajes del usuario numerados, solo hacia el modelo local | `ca2de1f9` |
| Tras `/buscar`, "¿y eso para qué sirve?" | El resultado de cada acción queda en el historial (hasta 1500 caracteres) con la etiqueta más restrictiva de lo que leyó | `b51caad7` |
| "Explícamelo a fondo" se negaba | La regla de no inventar queda para datos concretos y dice que explicar no es inventar; un "sí" a "¿te lo explico a fondo?" sube el tope. En `check_chat` volvió a negarse por la regla de hechos recientes ("no tengo datos de tiempo real"): se acotó | `1f89275b`, `947d1be2` |
| recall "nombre: Santiago" | "Te llamas Santiago."; "¿qué sabes de mí?" sale de la memoria, sin modelo (qwen3 escribió "conoces mi nombre" e inventó intereses) | `0c2ab9bc`, `d3e9af78` |
| "Abriendo blocknote" | "Abriendo bloc de notas." | `e6b50557` |
| "salior" | "¿Quieres salir? (s/N)" | `5ea61404` |
| `/buscar`: x_front detrás de hoja_cuadrante | Los términos del glosario son una lista más del RRF. Con el índice real: los 2 fragmentos con x_front pasan de fuera del top 10 a 1.º y 2.º. Punta a punta: Bolitabot 2/3 → 3/3; las 3 preguntas que bajaron no tienen glosario (azar del 7B) | `8be79a55` |

`check_chat` (`a6a1d5a0`): 26 mensajes con estos casos. Con qwen3:
- Antes de los dos últimos arreglos: 0 atribuciones, 20/21 correctas ("a fondo" se negó; "empezamos" pasó con "Empezamos con los tópicos", que la regla nueva ya no acepta). Después de acotar la regla: 21/21 correctas y 1 atribución ("conoces mi nombre y tu proyecto" en "¿qué sabes de mí?"), que quedó resuelta al contestarla desde la memoria.
- Última corrida: cortada por el vigilante en el mensaje 21 (el "sí" de Wikipedia con el 7B, 0,71 GB libres). Al empezar había 4,4 GB libres en vez de los ~6,7 de antes: otros programas abiertos (Discord, Chrome, WhatsApp). En los 20 que corrieron: 0 atribuciones, 0 fugas, 15/15 correctas; "empezamos" → "Empezamos a hablar de ROS 2"; "a fondo" → "Claro, te explico a fondo…".
- `check_rag --preguntas 1`, con el cuerpo de la pregunta fuera del contexto: también cortado por RAM (0,99 GB) en la pregunta 3 de robotics; las 2 de 3 que respondieron, una correcta (odometría, 174 s). Antes del cambio, entera: robotics 0/6 y stackoverflow_es 1/6 correctas, 10 de 12 sin respuesta directa (el 7B contestaba NINGUNA), trampas 0/6.
- Pendiente: repetir las dos con más RAM libre. Hecho el 2026-11-04 (abajo).

### Wikipedia completa y palabras clave (2026-11-04, noche)

`wikipedia_es_all_nopic_2026-10.zim` (13,3 GB, sha256 OK) registrada como fuente `wikipedia`: 4.232.654 artículos frente a 348.403 de `top_nopic`, borrada el 2026-11-04 (sus resultados quedan aquí como referencia). Cada medición, sola, con al menos 6 GB libres al empezar y el vigilante.

Palabras clave de qwen3 antes de buscar en el `.zim` (títulos con SuggestionSearcher, texto completo, la pregunta original de respaldo; `e6e3c65f`, `30c1cb97`), artículo o página esperada entre los encontrados:

| Medición | Sin palabras clave | Con palabras clave |
|---|---|---|
| `--wikipedia 0`, top_nopic | 9/12 | 10/12 |
| `--wikipedia 0`, completa | 6/12 | 10/12 |
| `--preguntas 0` robotics | 4/6 | 2/6 |
| `--preguntas 0` stackoverflow_es | 2/6 | 2/6 |

Con 4,2 millones de artículos, el texto completo con la pregunta entera trae artículos laterales ("Hierve el Agua" para el punto de ebullición, viajes ficticios a la Luna). En Stack Exchange los títulos son preguntas enteras y las palabras sueltas llevan a otros hilos. Queda encendido solo para la enciclopedia: `rag.zim_keywords: ["enciclopedia"]` (`7be5d182`).

`--wikipedia 1`, punta a punta con el 7B:

| Versión | Correctas | Sin respuesta directa | El modelo negó | Trampas respondidas | De ellas, falsas | s/pregunta |
|---|---|---|---|---|---|---|
| top_nopic, sin palabras clave (medición anterior) | 5/12 | — | — | 0/6 | 0 | 31 |
| completa, sin palabras clave | 6/12 | 5 | 1 | 2/6 | 1 (Conguillío "1987"; es de 1950) | 23 |
| completa, con palabras clave | 6/12 | 4 | 0 | 2/6 | 1 (el Ulúa "nace al oriente del Chamalecón") | 44 |

- La completa sí tiene Purmamarca, Concepción de Ataco y Conguillío: "891 habitantes (Indec, 2010)" es correcto y ya no es trampa. Pendiente: cambiar las trampas por lugares que no estén en la completa (comprobarlo con el título en el `.zim`) y revisar las bases de `check_rag --wikipedia` (la de 9 falla con la completa sin palabras clave).
- Con palabras clave, las correctas son otras (hierve el agua, 206 huesos), pero el total es el mismo; el Yen aparece en las líneas sin que el 7B lo diga. Los 44 s incluyen el cambio entre qwen3 y el 7B en cada pregunta.
- `check_chat` con la completa: 21/21 correctas, 0 atribuciones, 0 fugas, 183 s en total, RAM mínima 2,08 GB.
- `check_rag --preguntas 1`, entera por primera vez sin el cuerpo de la pregunta: robotics 0/6 y stackoverflow_es 1/6 correctas, trampas 0/6, 18 y 16 s; 10 de 12 sin respuesta directa. Igual que antes de `11c48627`: el problema no era el cuerpo de la pregunta. Pendiente.
- Resumen del proyecto `asia` rehecho con la acción de siempre: del 2026-06-05 al 2026-11-04 (`77dc4a38`). Es genérico: no nombra la biblioteca, el RAG ni la estrategia B.
- Propuesta: borrar `wikipedia_es_top_nopic_2026-10.zim` (1,2 GB). Con palabras clave, la completa encuentra lo mismo (10/12), contesta una más y cubre lugares pequeños. En contra: una respuesta falsa en las trampas, frente a ninguna. Borrada el 2026-11-04, archivo y `.sha256`; el registro ya apuntaba a la completa.

### Trampas nuevas, palabras clave con el 7B y Stack Exchange en inglés (2026-11-04, mañana)

Trampas de `check_rag --wikipedia` inventadas (Brezalmonte de Arriba, río Tumbarrayo, puente de Valdecierzo, Premio Orzaluna, Eulalio Quirsaga, laguna Quetzacoya), sin título ni texto en la completa (`749abf6d`). Palabras clave con el modelo de `rag.zim_keywords_domain` (`9ce6dda2`). Una medición a la vez, cada una con al menos 6 GB libres al empezar (la tanda esperó 2 horas, de 05:46 a 07:46).

| `--wikipedia`, completa | Artículo encontrado (0) | Correctas (1) | Trampas respondidas | s/pregunta |
|---|---|---|---|---|
| Sin palabras clave | 6/12 | 6/12 | 2/6 | 22 |
| Palabras clave de qwen3 (`general`) | 8/12 | 7/12 | 2/6 | 43 |
| Palabras clave del 7B (`code`) | 7/12 | 3/12 | 2/6 | 26 |

- Se queda qwen3 (`general`, ya por defecto). El 7B ahorra la recarga (26 s frente a 43 s), pero sus palabras clave se van de tema ("Energía solar", "Dióxido de carbono", "James Watson descubrió la penicilina") y las correctas caen a 3/12.
- Las palabras clave varían entre corridas: qwen3 encontró 10/12 anoche y 8/12 ahora.
- Las trampas respondidas cambian el sujeto: "el puente de Valdecierzo se inauguró en 1929" con una línea del Puente de Hierro de Soria, "Misery ganó el Premio Orzaluna" con el Bram Stoker. Idea: si el nombre propio de la pregunta no sale en ninguna línea verificada, contestar "no lo encontré".
- Bases propuestas, sin cambiar: `wikipedia.encontrados` 9 → 6 y `wikipedia.trampas` 0 → 2 (la completa sin palabras clave, que es lo que mide `check_rag`).

`--preguntas 1`: qué recibe el 7B (captura de los prompts de extracción: 3.500–5.300 caracteres, 5 fragmentos, `max_tokens` 1024):

- PID: la respuesta aceptada correcta (a/174, 90 votos) está en el contexto; el 7B copió solo las líneas de título ("[robotics_167.qa:2-15] What are good strategies for tuning PID loops? > Respuesta aceptada"), que no verifican nada. Arreglo: la regla "la primera línea de cada Contenido dice de dónde es el fragmento: no la copies" (`ddb650bb`).
- EKF: la aceptada está y el 7B dijo NINGUNA; es de opinión ("vale la pena"). Propuesta sin aplicar: una regla para preguntas de opinión o recomendación.
- CSV con pandas: la búsqueda no trae ningún hilo de `read_csv`; NINGUNA es lo correcto. Es de búsqueda.

| `--preguntas 1` | Antes del arreglo | Después, corrida 1 | Después, corrida 2 |
|---|---|---|---|
| robotics | 0/6 | 1/6 | 1/6 |
| stackoverflow_es | 1/6 | 3/6 | 1/6 |
| Trampas | 0/6 | 0/6 | 1/6 (Camberra en un JSON de ejemplo) |

El PID ya contesta con los pasos de a/174, pero traducidos ("ganhos P y D"): la regex en inglés lo cuenta como incorrecto.

Stack Exchange en inglés: `unix` (1,32 GB), `askubuntu` (2,77 GB), `electronics` (4,26 GB) y `superuser` (4,01 GB) de 2026-10, sha256 y licencia CC BY-SA en los metadatos, registrados como fuentes `preguntas` públicas en inglés. En `check_rag` con 5–6 preguntas de hilo conocido y 3 trampas inventadas por sitio (`99f30e5a`).

| Sitio | Página encontrada (0) | Correctas (1) | Sin respuesta directa | Trampas respondidas | s/pregunta |
|---|---|---|---|---|---|
| unix | 2/6 | 3/6 | 3 | 1/3 (flopctl: líneas de swanctl) | 27 |
| askubuntu | 5/5 | 1/5 | 4 | 0/3 | 19 |
| electronics | 3/5 | 2/5 | 3 | 0/3 | 20 |
| superuser | 4/5 | 0/5 | 5 | 0/3 | 14 |

- En askubuntu y superuser, el fragmento "más relevante" suele ser el hilo correcto ("How do I install a .deb file via the command line?", "How can I create a symbolic link on Windows 10?"), y aun así el 7B dice NINGUNA. Siguiente paso: ver qué recibe en esas preguntas; quizá le cuesta casar una pregunta en español con fragmentos en inglés (probar a darle también la pregunta traducida).
- Bases propuestas para los sitios nuevos, sin cambiar: encontrados unix 2, askubuntu 5, electronics 3, superuser 4.

### Mediciones repetibles, regla de la entidad y preguntas de opinión (2026-11-04, tarde)

Una medición a la vez, cada una con al menos 6 GB libres al empezar; pytest completo antes de cada commit.

1. **Seed 42 y temperatura 0** en todas las llamadas a Ollama de `check_rag`, `check_chat`, `check_intents` y `check_speed` (`ollama_fixed_options`, `make_repeatable()`, `10c031b4`). Antes, Ollama usaba su temperatura por defecto en `/buscar`.

   | `--wikipedia 1` (configuración real) | Correctas | Trampas respondidas | Respuestas idénticas |
   |---|---|---|---|
   | Sin seed (tandas 3 y anteriores) | 6, 6 y 7 de 12 | 2/6 | — |
   | Con seed, corrida A | 8/12 | 3/6 | 17/18 |
   | Con seed, corrida B | 8/12 | 3/6 | |

   La que cambia es la de los huesos: las mismas cifras (206), con otras líneas. Queda algo de variación de Ollama en CPU.

2. **Regla de la entidad** (`core/rag/entities.py`, `8e0373d7`): si la pregunta nombra un lugar, una persona o una obra (palabras con mayúscula fuera de la primera, sin siglas), una cita de Wikipedia o Stack Exchange solo vale si su línea, su artículo o su hilo lo dicen. Si no queda ninguna: "No encontré información sobre <nombre>".

   | | Correctas antes | Correctas después | Trampas antes | Trampas después |
   |---|---|---|---|---|
   | `--wikipedia 1` | 8/12 | 8/12 | 3/6 (Valdecierzo, Orzaluna, Quirsaga) | 0/6 |
   | `--preguntas 1`, 6 sitios | 12/33 | 12/33 | 2/18 (Camberra del JSON, flopctl) | 1/18 (flopctl) |

   flopctl no tiene mayúscula: la regla no lo ve.

3. **`check_rag` mide con la configuración real** (`2d5df2db`): palabras clave de qwen3 para la enciclopedia; `--palabras-clave no|general|code` para forzarlas. `--wikipedia 0` encuentra 11/12 (6/12 sin palabras clave). Bases propuestas, sin cambiar: `wikipedia.encontrados` 9 → 11, `wikipedia.trampas` sigue en 0; `preguntas`: unix 4 (de 8), askubuntu 5, electronics 3, superuser 5 (de 6), todas con trampas 0. Con la base de trampas en 0, unix falla por flopctl.

4. **Pregunta traducida en la extracción**: ya la recibía (`rag.translate_question`, "La misma pregunta en inglés…"). Lo que cambió askubuntu y superuser fue el punto 1:

   | Sitio | Sin seed (tanda 4) | Con seed | Con seed y regla de la entidad |
   |---|---|---|---|
   | askubuntu | 1/5 | 2/5 | 2/5 |
   | superuser | 0/5 | 2/5 | 2/5 |

   Con seed, el 7B copia `dpkg -i`, `mklink` e `ipconfig /flushdns` de la respuesta aceptada. Quedan: el nombre del equipo, donde `/buscar` trae «How can I choose a background for Microsoft Teams» aunque `--preguntas 0` encuentra el hilo, y sudoers y actualizar Ubuntu, donde el 7B dice NINGUNA con el hilo correcto delante.

5. **Preguntas de opinión** (`b47f702c`): "vale la pena", "qué es mejor", "conviene"… añaden una regla a la extracción (copiar las líneas que opinan, con razones a favor y en contra) y a la redacción (resumir sin decidir). Las demás preguntas llevan el prompt de antes. Cuatro preguntas de opinión en `check_rag` (EKF, bash o zsh, vim o emacs, NTFS o exFAT; `b6e2754d`).

   | Pregunta | Antes | Después |
   |---|---|---|
   | EKF | "vale la pena", 3 frases sin cita | resume a favor y en contra, todo citado |
   | bash o zsh | 1 frase sin cita | todo citado, "depende del uso" |
   | vim o emacs | 2 frases sin cita | igual |
   | NTFS o exFAT | "NTFS es mejor", con una línea de otro hilo | a favor y en contra, sin citas |

   Las correctas no cambian (robotics 2/6, unix 6/8, superuser 3/6).

6. **Términos traducidos en las regex** (`676463bc`): "gains", "ganancias", "cuaternión", "cámara"... Con las respuestas guardadas de la tanda 5, 12/33 → 12/33: las líneas verificadas se copian tal cual del hilo, en inglés, y las que fallaban eran de otro tema (`rostopic pub` de ROS 1, un condensador de acoplo).

`check_rag --guardar` deja en JSON lo que se mostró en cada pregunta, para volver a puntuar sin el modelo (`648ea5c6`); `--sitios` mide solo los sitios pedidos.

## Fases futuras (diseño pendiente)

### Multi-modelo según tipo de tarea

**Objetivo:** usar varios modelos de Ollama según la naturaleza del prompt. Por ejemplo, `qwen2.5-coder:7b` para código, un modelo de razonamiento destilado (tipo `deepseek-r1`) para matemáticas/física y un generalista para conversación e inglés.

**Punto de partida:** desde la fase 2 los modelos ya no están en el código: `ollama_model`, `intent_model` y `embedding_model` viven en `config/defaults.json`.

**Hecho (`1231b36b`):** modelo por llamada (`OllamaProvider.complete(..., model=)`, `ProviderRouter.ask(..., domain=)`); `models_by_domain` en config (los tres en `qwen2.5-coder:7b` hasta descargar otros); dominio por reglas de palabras clave (`core/model_selection.py`, opción 2: sin llamadas extra ni cambios al prompt del IntentEngine); modelo pegajoso en el chat (cambia si otro dominio se sostiene 2 mensajes); `--model` para la sesión, comprobando que esté descargado; `ollama_one_model_at_a_time`: antes de cada llamada se descargan los demás modelos cargados.

**Medido con `qwen3:4b` (2026-10-23, `d0a093e8`, `07957ee7`):** la etiqueta `qwen3:4b` de Ollama es Qwen3-4B **Thinking-2507**: siempre razona; `think=False` ni `/no_think` lo apagan (el razonamiento sale como texto: 1312 tokens ante "di hola"). Sirve para math (tren: "10:00" correcto en 96 s, 11,4 t/s) pero no para el IntentEngine ni el chat general. Con `num_ctx` 16384 ocupa 5,4 GB y corre 56 % en CPU; con 8192, 4,2 GB y 19,6 t/s; con 4096, 3,5 GB y 25,6 t/s (aún 34 % en CPU). Cambiar `num_ctx` entre llamadas recarga el modelo. Línea base del IntentEngine con `qwen2.5-coder:7b` en 28 mensajes: 27 de 28 correctos, 21,3 s la primera llamada y 3,1 s por mensaje cargado. Clasificador de dominio corregido para código con palabras de matemáticas (`91dab1d3`).

**Medido con `qwen3:4b-instruct-2507-q4_K_M` (2,5 GB, `f8b986df`):** no razona (`think=False` respetado, sin `<think>`). IntentEngine, 28 mensajes: 28 de 28 acciones correctas (7B: 27), 6,6 s la primera llamada y 2,8 s cargado (7B: 21,3 y 3,1). Pero en parámetros es peor: "abre el bloc de notas" da `notebook` o `blocknote`, inestable entre corridas, y Asia no encuentra la app (con "Bloc de notas" sí); además agrega texto inventado al `request` de "corrige X". Por eso el IntentEngine sigue en `qwen2.5-coder:7b`. Chat en español (5 de charla, 3 de código): respuestas más claras y largas, a 12 t/s contra 8 del 7B; el 7B confundió "Asia" con el continente; qwen3 inventó el título de un libro. `math` usa `qwen3:4b` (Thinking) con razonamiento: "3x + 7 = 22" en 84 s desde `ProviderRouter.chat`, sin `<think>` en la respuesta.

**`num_ctx` (generación, memoria, % en CPU):**

| num_ctx | qwen2.5-coder:7b | qwen3:4b-instruct | qwen3:4b (Thinking) | Prompts que no caben (con 1024 de reserva) |
|---|---|---|---|---|
| 16384 | 7,0 t/s · 5,8 GB · 59 % | 9,2 t/s · 5,4 GB · 56 % | 11,4 t/s · 5,4 GB · 56 % | ninguno |
| 8192 | 7,0 t/s · 5,4 GB · 58 % | 11,5 t/s · 4,2 GB · 45 % | 19,6 t/s · 4,2 GB · 45 % | `generate_code` (~10 000 tokens estimados, ~7 800 reales) |
| 4096 | 7,2 t/s · 5,2 GB · 55 % | 16,8 t/s · 3,5 GB · 34 % | 25,6 t/s · 3,5 GB · 34 % | todos salvo `explain_file` y el IntentEngine |

Prompts más grandes medidos en C:\Asia (tokens estimados por Asia; los reales son ~78 %): `generate_code` 10 017, chat con adjunto de 20 000 caracteres 6 942 (sin historial), síntesis de `review_project` 6 239 (15 archivos con 5 hallazgos cada uno), `debug_project` 5 970 (se ajusta solo al límite), `smart_refactor` 5 907 (`launcher.py`; lee el archivo entero, sin límite), `review_file_deep` 5 345, `explain_file` 2 556, IntentEngine 2 478. Con el 7B, bajar `num_ctx` casi no acelera: pesa el modelo, no el contexto.

**Decidido (2026-10-23):** `ollama_num_ctx` se queda en 16384 (con el 7B bajar el contexto no acelera y `generate_code` dejaría de caber). El IntentEngine y el chat siguen en `qwen2.5-coder:7b`; `qwen3:4b` solo para `math`. `qwen3:4b-instruct-2507-q4_K_M` quedó descargado sin uso (2,5 GB; se puede borrar con `ollama rm`).

**Hecho, parte 3 (`fccf75bd`):** "¿qué modelo estás usando?", "usa el modelo de matemáticas" (o de código, general), "usa el modelo <nombre:tag>" y "vuelve al modelo normal", reconocidos por texto sin el IntentEngine; duran solo la sesión y dicen qué modelo falta si no está descargado. `--help` documenta `--model` y estos comandos.

**Qué falta:**
- El IntentEngine con qwen3 instruct necesitaría reglas o ejemplos para que copie `app_name` y `request` tal cual; habría que volver a medir los dos modelos. `open_app` ya tolera `notebook`/`blocknote` (`b64c07b6`).
- Con un modelo a la vez, cada mensaje de `math` carga qwen3 tras el IntentEngine (7B), y el siguiente vuelve a cargar el 7B: unos 10 a 15 s por cambio.
- El embedder del RAG (`nomic-embed-text`) no descarga los demás antes de cargarse: pesa 274 MB, pero con poca RAM convendría también.

**Trade-off a documentar en el diseño:**
- Cambiar de modelo en Ollama no es instantáneo: hay que descargar uno de la VRAM y cargar otro (segundos con un 7B, más con modelos grandes). Ollama mantiene el último modelo cargado unos minutos (`keep_alive`).
- Si `intent_model` y el modelo de respuesta son distintos, cada mensaje puede provocar dos cargas. Hoy los dos son `qwen2.5-coder:7b`, así que no hay recarga.
- Regla de diseño: elegir el modelo al empezar una conversación y mantenerlo mientras siga activa ("modelo pegajoso"); cambiar solo si el dominio cambia claramente y de forma sostenida, o si el usuario lo pide.

**Primer caso concreto: la síntesis de `review_project`.** Con la entrada completa, `qwen2.5-coder:7b` hace buenas revisiones por archivo pero malas síntesis (ver "Alucinación en revisiones largas"). Opciones:
1. Un modo de `review_project` que devuelva los reportes por archivo sin síntesis final. No requiere otro modelo; es lo más barato y lo que mejor funcionó en las pruebas. Hecho en `284c1bdc` ("revisa el proyecto sin síntesis").
2. Usar un modelo más capaz solo para el paso de síntesis. Encaja con "modelo por llamada", pero paga una recarga al terminar las revisiones por archivo. Antes de elegir el modelo, medir con la revisión de `practica2` ya documentada: ¿menciona el bug de `cancelar()`? ¿evita las afirmaciones falsas sobre versiones y Spring?

### RAG más allá de código

Dos colecciones nuevas en ChromaDB, separadas de las de proyectos. Usar un prefijo reservado (p. ej. `asia__`) para que no choquen con nombres de proyecto.

- **Historial de conversaciones** (`asia__chat`): indexar cada intercambio usuario/asistente para recuperar contexto pasado por similitud, más allá de los 20 mensajes del historial en memoria. A definir: cuándo se indexa (al terminar cada respuesta), metadatos (fecha, proyecto activo), retención y cómo borrar. Contiene datos personales: no debe entrar en las tools de análisis ni en los índices de proyectos.
- **Base de conocimiento manual** (`asia__knowledge`): material que el usuario indexa a mano (fórmulas, apuntes, reglas de la universidad), con un comando explícito para agregar o eliminar fuentes y metadatos de origen para poder citarlas. Objetivo: reducir alucinaciones en **datos puntuales verificables**. No mejora el razonamiento: eso depende del modelo, no del dataset.

### Alucinación en revisiones largas

**Observaciones:**
- *Antes de `d432d338` (confirmado):* reportes de "línea 1 vacía / error de sintaxis" en archivos Java de `practica2`. Causa: el analizador estático aplicaba el parser de Python a `.java` y el LLM tomaba ese error como evidencia. Corregido.
- *Observado por el usuario, sin registro:* `EstadoTicket.java` reportado como vacío aunque `read_file_preview` entregaba el contenido completo. Sin marca de tiempo para saber si fue antes o después del fix. Si se repite con el fix aplicado, se atribuye a pérdida de coherencia del modelo (`qwen2.5-coder:7b`) en revisiones largas.

- *Confirmado (recorte de contexto):* la síntesis de `review_project` afirmó que `asignar()`, `cerrar()` y `cancelar()` de `SistemaDeTickets.java` "no realizan validaciones necesarias", aunque los tres validan sus parámetros con `IllegalArgumentException`. Datos:
  - El archivo tiene 2798 caracteres, por debajo del corte de 3000 de `review_project_file`: el modelo lo vio entero.
  - La revisión individual de ese archivo (895 tokens, sin recorte) fue precisa: reconoce las validaciones de `null` y señala lo que sí falta. `asignar()` y `cerrar()` no comprueban el estado actual del ticket, y `cancelar()` nunca llama a `Ticket.cancelado()` ni a `repo.actualizar()`.
  - Ollama cargaba el modelo con `num_ctx=4096` (`ollama ps`). La síntesis medía 4628–4770 tokens y Ollama la recortó a 2050, descartando el principio: el encabezado y la mayoría de los reportes por archivo (log: `truncating input prompt limit=2050 prompt=4770 keep=4 new=2050`). La frase vaga salió de una síntesis hecha con el 43% de la evidencia.
  - `generate_code` sufría lo mismo (4114 tokens → 2050), perdiendo la petición del usuario y el archivo objetivo.
  - Corregido en `0b5b5c61`: `ollama_num_ctx=16384` y aviso cuando un prompt no cabe. Con ese valor, los cuatro prompts medidos (síntesis, `generate_code`, `map_project`, IntentEngine) se procesan completos.

- *Confirmado (límite del modelo, con la entrada completa):* nueva revisión de `practica2` con `num_ctx=16384`. La síntesis se procesó entera (4859/4859 tokens, sin recortes en el log de Ollama) y ya no repitió lo de "no realizan validaciones". Aun así, el reporte final:
  - afirmó que JUnit 6.0.3 y Mockito 5.22.0 son "versiones obsoletas" (prioridad alta), juzgando según lo que el modelo conocía al entrenarse;
  - recomendó `@Repository` en un proyecto que no usa Spring;
  - marcó como problema que la interfaz `Reloj` "no tiene implementación", aunque es una dependencia inyectada (en los tests es `@Mock`);
  - **omitió el bug real más importante**: `cancelar()` nunca cambia el estado del ticket, algo que la revisión individual sí había detectado;
  - cerró con "los hallazgos son confirmados por evidencia".

  Conclusión: con la entrada completa, `qwen2.5-coder:7b` elige mal qué hallazgos importan y mezcla conocimiento genérico que no aplica. Ya no es un problema de contexto, sino de la capacidad del modelo para sintetizar.

- *Confirmado (B2, `moda.py` y `eliminar.py` de practica6):* hallazgos falsos (`KeyError` imposibles), repetidos, líneas incorrectas y "CONFIRMED" sobre hipótesis; omitió el bug real (`open(..., "w")` trunca el original y un fallo a medias lo deja corrupto). Parte venía de Asia: `analyze_static` marcaba cada `df[col]` como "posible índice fuera de rango" (9 veces en `moda.py`, la línea 25 cuatro) y el prompt de `review_file_deep` obligaba a copiarlo.

  Banco: `test/manual/check_review_quality.py` (verdad conocida en `test/manual/casos/verdad.json`; `--rescore` recalifica sin Ollama). 3 corridas × 2 casos, 3 bugs reales esperados por corrida:

  | Modo | Precisión antes → después | Recall antes → después | Falsos conocidos |
  |---|---|---|---|
  | `deep` | 0,06 (1/16) → 0,09 (2/23) | 0,11 (1/9) → 0,22 (2/9) | 9 → 1 |
  | `archivo` | 0,00 (0/14) → 0,00 (0/6) | 0,00 (0/9) → 0,00 (0/9) | 10 → 1 |

  Conclusión: los falsos conocidos casi desaparecen, pero el truncado no se detectó en ninguna corrida y la mayoría de lo reportado sigue siendo especulativo (excepciones de `loadarff` "no capturadas" que sí están dentro del `try`, límites de memoria). Los ejemplos negativos del prompt salen de los mismos casos del banco, así que la baja de falsos conocidos es en parte por construcción. Con la verificación de citas solo se filtran citas inventadas: un claim falso con cita real pasa.

  *B3, regla determinista de truncado* (3 corridas × 3 casos; el caso nuevo `guardar_seguro.py` no tiene bugs reales esperados):

  | Modo | Parte | Precisión | Recall |
  |---|---|---|---|
  | `deep` | total | 0,30 (10/33) | 1,00 (9/9) |
  | `deep` | modelo | 0,15 (4/27) | 0,33 (3/9) |
  | `deep` | automática | 1,00 (6/6) | 0,67 (6/9) |
  | `archivo` | total | 0,41 (7/17) | 0,78 (7/9) |
  | `archivo` | modelo | 0,09 (1/11) | 0,11 (1/9) |
  | `archivo` | automática | 1,00 (6/6) | 0,67 (6/9) |

  La regla detecta el truncado en las 12 revisiones de `moda.py`/`eliminar.py` y no avisa en ninguna de las 6 de `guardar_seguro.py`. El modelo sigue sin detectar el truncado por su cuenta; lo que aporta es la columna con todos los valores faltantes de `moda.py` (en `deep`, 3 de 3). El prompt del modelo no cambió en B3: la diferencia en sus números frente a B2 es variación entre corridas. Recall 0,67 de la regla = 6 de los 9 reales esperados; los 3 restantes son `moda_vacia`, que no es de escritura.

  La misma regla marcó dos archivos de Asia: `MemoryManager.save` y `SettingsManager.set` leían el JSON y lo reescribían con `"w"`. Corregido en `5127354e` con escritura atómica.

  Otros sitios con el mismo patrón, corregidos en `b40e8a44`: `save_apps` (`config/apps.json`), `save_project_summary` (resumen `.md`) y `pending_change.json`. Se deja como está `apply_pending_change` (`tools/apply_changes_tool.py`), que reescribe el archivo del usuario con `write_text` pero guarda antes un respaldo en `memory/backups/`.

  Límite de la regla: no distingue funciones ni ámbitos. Compara rutas por nombre de variable y ordena por número de línea, así que da falsos positivos cuando dos funciones usan el mismo nombre (`test/test_atomic_write.py:61`) y falsos negativos cuando la lectura está definida después de la escritura.

  Hallazgo de la evaluación: con "si no hay problemas responde solo SIN_HALLAZGOS" al final del prompt, el modelo respondía eso el 100% de las veces (16/16, con y sin ejemplos ni temperatura). Pedir un análisis previo lo evita. También ignora el formato de bloques y escribe listas markdown; el parser acepta ambos.

**Corregido durante esa evaluación** (causas que no eran del modelo):
- `985e02ec`: los scripts de `.github/` entraban en la selección desde que se unificaron las extensiones, y empataban en prioridad con el código. Ahora `review_ignored_dirs` los excluye al elegir qué revisar.
- `f3c0eb9a`: dos reglas del prompt de síntesis mencionaban secciones "ARCHIVO SELECCIONADO" que no existían en el prompt.

**Contexto:** desde la fase 1, cada revisión por archivo es una llamada independiente (`ProviderRouter.ask`, sin historial), así que no hay "memoria" que se degrade entre archivos.

**Uso recomendado mientras tanto:** para revisiones que importan, usar "revisa a fondo X.java" (`review_file_deep`, un archivo por llamada) en vez de "revisa el proyecto completo". Los reportes por archivo fueron los más precisos en todas las pruebas.

**Pendiente:**
- Modelo distinto para la síntesis: ver "Multi-modelo según tipo de tarea". El modo sin síntesis ya existe (`284c1bdc`).
- Proyectos más grandes que `practica2` pueden superar 16384 tokens en la síntesis (unos 30 reportes). El aviso por stderr lo detecta; si pasa seguido, habrá que procesar en lotes.

### CLI: pendientes

Hecho en la fase C (`af003d2a`, `4f25b229`): `@ruta`, autocompletado, stdin, `--file`, varios adjuntos con límite y aviso, flags y multilínea. Falta:

- Imágenes desde el portapapeles y `@ruta.png`: ver "Extras: imágenes en la terminal".
- PDF y texto largo vía RAG en vez de recortar.
- ~~**Fase I (Asia 1.0):** reemplazar `jarvis.bat` por un ejecutable nativo, para evitar el "¿Desea terminar el trabajo por lotes (S/N)?" de Windows al interrumpir con Ctrl+C.~~ Hecho, ver "Velocidad" y el README. `jarvis.bat` se mantiene por un tiempo como respaldo: para volver a él, borrar `C:\Tools\jarvis.exe`.
- stdin: si Asia se lanza sin terminal y con un stdin abierto que nunca se cierra (no una tubería real), la lectura espera indefinidamente. Si pasa, agregar un flag `--no-stdin`.

### Generación de código con verificación

Ciclo: planear -> generar -> ejecutar en sandbox -> verificar -> reparar, con criterios de aceptación objetivos (pruebas tipo omegaUp, entorno simulado, tarea descompuesta). Caso de regresión: el modelo de Hodgkin-Huxley.

**Librerías inventadas u obsoletas** (bug observado):
- Una librería que no existe se detecta al ejecutar (`ModuleNotFoundError`). Una API que existe pero cambió solo se detecta si una prueba la ejercita.
- Riesgo de seguridad (*slopsquatting*): nunca hacer `pip install` automático de lo que el modelo inventó. Solo lista permitida o confirmación del usuario.
- Pasos, de menor a mayor costo:
  1. ~~Extraer los imports con `ast` y comprobar `importlib.util.find_spec`; si falta alguno, pedir reescritura.~~ Hecho en `ee2ca2cd`, antes de proponer el cambio (Asia no ejecuta el código generado por su cuenta).
  2. ~~Lista permitida de dependencias dentro del prompt.~~ Hecho en `ee2ca2cd`.
  3. ~~Sandbox en un venv desechable.~~ Hecho en `04025f94`: solo stdlib, comando explícito y confirmación. Un venv aísla paquetes, no el sistema: el código corre con los permisos del usuario.
  4. Fijar versiones en el prompt cuando la API cambie entre versiones.
  5. Indexar la documentación de las librerías usadas en `asia__knowledge`.
- Pendiente del sandbox: código que use paquetes (pandas, numpy) no se puede probar, porque instalar en el venv desechable descargaría de PyPI. Opciones: `--system-site-packages` (ve los paquetes de Asia, sin descargar) o instalar con confirmación del usuario. Tampoco hay aislamiento real de archivos ni de red; para eso haría falta un contenedor o un usuario restringido.

### Confidencialidad

Hecho en la fase G (ver la tabla). Pendientes:
- Con Ollama en otra máquina (fuera de `trusted_local_hosts`), el IntentEngine recibe lo tecleado con las rutas absolutas: hacen falta para que las acciones encuentren los archivos.
- "envía esto a Gemini" reenvía solo el último prompt: en una acción de varias llamadas (`review_project`) es la síntesis. Para esas, `--allow-external`.
- La respuesta de un envío autorizado no se agrega al historial del chat.
- La procedencia es por petición, no por carácter: si una acción lee un archivo, todo su prompt cuenta como local aunque use una parte. Peca de restrictiva.
- El filtro de secretos es por patrones: en código da falsos positivos (`token = obtener()`) y no reconoce secretos sin formato conocido.
- Con Ollama remoto no confiable, el RAG no indexa ni busca; no hay forma de autorizarlo una vez.
- La etiqueta "emocional" existe pero todavía nada la produce (ver "Afecto y cognición social" en Extras).

Extras de Asia 2.0, junto al modo confidencial:

**a. Guardián de envíos externos.** Antes de cada llamada externa, revisar lo que sale (secretos, datos personales e identificables), mostrar exactamente qué se envía y pedir confirmación. Solo para uso personal o donde el uso de IA esté autorizado. Benchmark propio de fugas, como `check_rag`, para medir cuánto se le escapa, en un entorno sin red:
- Un proveedor simulado que guarda todo lo que recibiría.
- Cada frase o fragmento enviado se busca en las fuentes privadas de Asia (FTS5 y similitud de embeddings). Lo que no aparece se descarta; lo que sí, queda en la lista de fugas.
- Datos canario: una fuente de prueba con datos falsos y únicos (cuentas, clientes, claves inventadas). Cualquier canario en lo enviado cuenta como fuga segura.
- Resultado: número de fugas y la lista de cada una con su fuente, antes y después de cada cambio del guardián, con línea base como `check_rag`.

**b. Modo sin rastro.** Llamadas externas sin historial, con el contexto mínimo preparado por el modelo local y sin caché del proveedor. La bitácora sigue siendo local, y se avisa de que lo enviado queda bajo las políticas del proveedor.

**c. Perfiles aislados (trabajo y personal).** Memoria, fuentes, RAG y bitácoras separadas. En el perfil de trabajo, el modo local queda bloqueado: sin proveedores externos, salvo uno que apruebe la empresa (por ejemplo, Claude vía Bedrock o Vertex). Un comando para borrar todo un perfil.

**d. Asia multiplataforma (Windows y Ubuntu).** Preparar el paso al servidor y al Jetson aislando lo que hoy es solo de Windows: `open_app`, `asia.exe` y las rutas.

### Voz y avatar

**J1, voz en la terminal (hecho):** `core/voice/` es una capa de entrada y salida; el cerebro no cambia. Con `/voz` (o `--voz`), Enter en una línea vacía escucha (sounddevice, 16 kHz mono; Silero VAD tramo a tramo con el ONNX que trae faster-whisper, sin el paquete `silero-vad` ni PyTorch); termina con 800 ms de silencio o con otro Enter. faster-whisper `small` siempre en CPU int8 (`beam_size` 5: igual de rápido que 1 y acierta más). Lo entendido se muestra como tecleado y lleva la etiqueta "usuario". Las respuestas se muestran enteras y se lee su texto normal con Piper (`es_MX-claude-high`), sin código, tablas, rutas ni markdown ("te dejo el código en pantalla"). Motores elegidos por config (`voice` en `defaults.json`); el audio no se guarda. `/sin voz` libera los modelos. Paquetes en `requirements-voice.txt`; modelos y voces en `data/models` y `data/voices` (no versionados). Commits: `af14fd52`, `3ccb0f5b`, `b8a31257`, `e9763b0f`, `49ef551a`, `37f519c3`.

- RAM con el 7B cargado: 2 132 MB libres; con Whisper small y la voz, 1 748 MB (ocupan ~380 MB).
- Latencias (`test/manual/check_voz.py --sin-microfono`, frases generadas con Piper): voz a texto 2,5–2,7 s por frase de 2,4–2,9 s (4,6 s la primera, con la carga de Whisper); texto a voz 0,2–1,9 s de generación para 1,8–27 s de audio. Una respuesta de 110 tokens son ~27 s de lectura.
- Con voz sintética, Whisper entendió "Vuestra el proyecto activo" y "¡Que ves un grafo bipartito!": las rutas rápidas no lo reconocen y decide el IntentEngine.

**J1, ajustes tras la prueba con voz real (hecho):** con el micrófono de la laptop Whisper entendió "sobre el blog de notas" (iba al chat y respondía 64–85 s de audio sobre blogs), "Moisture el proyecto activo" y "rootmap.md".
- Vocabulario de Asia como `initial_prompt` de Whisper (`core/voice/vocabulary.py`): verbos de las órdenes (sacados del prompt del IntentEngine, atajos y comandos; primero los más usados), apps de `apps.json` y `apps_learned.json`, proyectos y `voice.stt_vocabulary`. Hasta 400 caracteres. Con voz sintética corrige "bloc de notas", "ROADMAP" y "Bolitabot"; "grafo bipartito" sigue mal. Cuesta ~0,5–0,9 s más de voz a texto. `check_voz.py --transcribir` compara con y sin. Commit `59ca9776`.
- Brevedad en voz: el recordatorio de "2 a 5 frases" sí se aplicaba; el 7B respondía con una lista de 5 puntos de varias frases (201–284 tokens). En modo voz: "1 a 3 frases, en un solo párrafo, sin listas" y `answer_limits.chat.voice_tokens` (150); el aviso de recorte no se lee. "Sobre el blog de notas": de 147–284 a 44–97 tokens. A veces el 7B igual se alarga (143 tokens en una corrida del grafo). Commit `a344cb60`.
- VAD: a Whisper solo le llega la voz con 0,3 s de margen (antes, también la espera tras el Enter y el silencio final: así una frase corta daba 7,4 s de audio); la frase empieza con 96 ms seguidos de voz (`min_speech_ms`). Con ruido blanco el VAD no pasa de 0,12, así que el ruido no parece ser la causa. `/calibrar voz` mide 3 s de ruido y sube el umbral para la sesión si hace falta; `--timing` muestra "de X s grabados" si se grabó mucho más que la voz. Commit `0b06ca87`.
- Si con voz real sigue fallando: el modelo `medium` (más lento) o sumar palabras a `voice.stt_vocabulary`.

**J2, frase por frase e interrupción (hecho):** `core/voice/reading.py`. Cada frase completa del streaming (nunca dentro de un bloque de código ni de una fila de tabla) se genera en un hilo y suena en otro, en orden; la respuesta sigue sonando al volver al prompt. Enter (mientras escribe o al mandar otra línea), Ctrl+C (corta la lectura, no Asia) o volver a escuchar cortan la lectura y vacían la cola. "Te dejo el código en pantalla" se dice una vez al final. `--timing` añade "primer audio".
- Hasta el primer audio, desde que termina la frase dicha (`check_voz.py --sin-microfono`, con altavoz): "qué es un grafo bipartito" 15,8 s → 9,1 s; "sobre el blog de notas" 29,6 s → 10,2 s (con la brevedad en voz); "cuéntame un chiste" 11,2 s → 9,3 s (respuesta de una frase: casi todo es la intención y el modelo). Voz a texto aparte: 2,7 → 3,1 s.

**J2, prueba con el micrófono (2026-11-04):**
- Primer audio de la charla: de 3,4 a 5,8 s (antes ~9 s). Voz a texto: 2,6–3,9 s.
- Enter y Ctrl+C cortan la lectura sin cerrar Asia.
- Fallos de Whisper vistos: "gravóvio partita" (grafo bipartito), "QDP" (UDP), "los dos" (ROS 2), "look de notas" (bloc de notas, abrió Outlook) y "Subtítulos por la comunidad de Amara.org" con 0 s de voz.
- `explain_file` por voz: 65,5 s hasta el primer audio (415 tokens con listas, sin streaming).
- Arreglos:
  - `c47603b5`: sin voz detectada no se llama a Whisper; sus alucinaciones conocidas (`voice.stt_hallucinations`) cuentan como "no te oí".
  - `376b3c42`: con un nombre aproximado, `open_app` pregunta "¿Abro X? s/N" (escrito o dicho) y dice el nombre de la app ("Abriendo bloc de notas.", no "notepad").
  - `8b4ccdf5`: al confirmar, lo dicho queda de alias si es el nombre con un error ("block de notas"), no si es una parte ("look" en "Outlook"). Se borró la entrada "look" de `apps_learned.json`.
  - `6ebb14c3`: "ROS 2", "TCP", "UDP" y "grafo bipartito" en `voice.stt_vocabulary`.
  - `db533b1f`: cada palabra sale una vez en el `initial_prompt` (ganan las de `stt_vocabulary`); vuelven a caber "activa", "desactiva", "recuerda" y "lista".
  - `5aec6954`: "(Lectura cortada.)" sale al terminar la respuesta, en su propia línea.
  - `6998e532`: con voz, `explain_file` y `summarize_file` responden en 1 a 3 frases (`answer_limits.<acción>.voice_tokens`, 150), con "Para la explicación completa: explica X a fondo" solo en pantalla; con "a fondo", la plantilla larga.

**J3, palabra de activación:** "Hey Jarvis" de openWakeWord para las pruebas; después, "Oye Asia" entrenada. En 1.0 se prueba con el micrófono de la laptop a distancia corta; la activación a distancia queda para cuando haya un micrófono externo.

Paso 1 hecho (2026-11-04), `core/voice/wake.py`:
- `core/voice/wake.py`, un `WakeListener` en un hilo: abre el micrófono de siempre (`Microphone`, tramos de 512 muestras float32), junta tramos de 80 ms en int16 (1280 muestras) y se los pasa a openWakeWord con ONNX (en Windows no hay tflite).
- Se activa cuando la puntuación pasa `voice.wake_threshold` (0,5 por defecto), con 2 s de refractario para que una frase no cuente varias veces. `voice.wake_word`: `hey_jarvis_v0.1` (un `.onnx` de `voice.wake_models_dir`) o la ruta de un `.onnx` propio. Valor de sesión, apagado al abrir Asia: `/escucha` lo enciende (y la voz con él), `/sin escucha` y `/sin voz` lo apagan. `voice.wake_vad_threshold` (0 por defecto) enciende el VAD de Silero de openWakeWord.
- Aviso visible: mientras espera, el prompt dice `[esperando «Hey Jarvis»]`; al activarse, "Escuchando…" por stderr, como al pulsar Enter en una línea vacía.
- Un solo dueño del micrófono: al activarse, el `WakeListener` suelta el micrófono y empieza el `listen()` de hoy (Silero VAD + Whisper). Al terminar la frase (o la lectura de la respuesta), vuelve a escuchar. Mientras Asia lee en voz alta no escucha la palabra, para que Piper no la active; Enter y Ctrl+C siguen cortando la lectura.
- El prompt se interrumpe desde el hilo con `prompt_toolkit` (`app.exit` con `call_soon_threadsafe`, `PromptReader` en el launcher); si la palabra llega antes de que empiece el prompt, la siguiente lectura la devuelve. Sin terminal (`input()`), no hay palabra de activación.
- Con Whisper en CPU: Whisper no corre mientras se espera la palabra, solo después de activarse. En espera solo trabaja openWakeWord (espectrograma, embeddings y el modelo de la palabra, todo pequeño); medir su CPU y su RAM con `check_wake`. Whisper `small` int8 sigue cargado como hoy.
- Medición: `test/manual/check_wake.py --aciertos N` (frases dichas por el usuario) y `--falsas MINUTOS` (escuchando sin llamarla, tasa por hora), con `--umbral` para elegir el valor.

Paso 1, "Hey Jarvis" ya entrenado (instalado el 2026-11-04):
- `openwakeword==0.6.0` (código Apache-2.0, rueda de 61 KB). Sus dependencias ya están en el `.venv`: `onnxruntime` 1.26.0, `scipy`, `scikit-learn`, `tqdm` y `requests`. En Windows no pide `tflite-runtime`. Instalarla con `--no-deps`, para que pip no cambie versiones.
- Modelos de la versión v0.5.1 de openWakeWord, en `data/models/openwakeword/`: `melspectrogram.onnx` 1,09 MB, `embedding_model.onnx` 1,33 MB y `hey_jarvis_v0.1.onnx` 1,27 MB; opcional, `silero_vad.onnx` 1,81 MB (filtro de voz propio). En total 5,5 MB, descargados en `data/models/openwakeword/` (ignorada por git), con el tamaño de la versión (no publica sha256). **Licencia de los modelos: CC BY-NC-SA 4.0, no comercial: uso personal, no distribuibles con Asia.** El código de openwakeword es Apache-2.0.
- En reposo (silencio a ritmo real durante 60 s, sin micrófono): 7,2 % de un núcleo sin VAD y 9,6 % con VAD (16 núcleos lógicos: menos del 1 % del total); `predict` 5,9 ms de mediana por tramo de 80 ms (7,3 ms con VAD); +154 MB de RAM al cargar (+159 MB con VAD), con la importación de openwakeword y sus dependencias; 5,4 s de carga, la primera vez que se activa `/escucha` en la sesión. El micrófono (sounddevice) no está incluido.
- `check_wake` con el micrófono (aciertos y falsas activaciones) lo mide el usuario.

Pruebas de "Hey Jarvis" con el micrófono de la laptop (2026-11-04 y 05):
- Prueba 1: 0/20. El micrófono se abría tras el Enter y no había calentamiento. Control con Zira (SAPI en inglés): 0,999, también a −40 dB, así que el código no era la causa. Cambios: `bf79fee6` (la escucha vacía también el VAD de Silero: `model.reset()` no lo tocaba) y `2506ebb2` (`check_wake` con un micrófono y un modelo para toda la prueba, 2 s de calentamiento, ventana de 6 s, niveles en dBFS, `--guardar-audio` y `--repuntuar`).
- Prueba 2: 2/20. El "antes" a −120 dBFS (la compuerta de las mejoras de audio de Windows) y saturación en los intentos fuertes.
- Prueba 3, con las mejoras y la supresión de ruido de Windows desactivadas: ruido real de −58 a −75 dBFS, 11/20 a 0,5. Bimodal (0,96–1,00 o < 0,25): decide la pronunciación, no el nivel ni el umbral. Acierta con "hey DYAR-vis" a la inglesa; falla con la jota.
- Nivel final: volumen de entrada al 100, sin mejoras ni boost (el driver no lo ofrece). Voz normal: picos de −6 a −5 dBFS, ruido de −53 a −57 dBFS.
- Decisión: "Hey Jarvis" queda de provisional. "Oye Asia" pasa a ser la prioridad de J3, con positivos de la voz del usuario grabados con el micrófono de la laptop (`check_wake --grabar N --frase "oye Asia"`, `180fc1ed`) además de los de Piper, y negativos parecidos (`--negativos`, `70ae34ee`), en `data/wake/` (ignorada por git). Subirlos a Colab: decisión del usuario, pendiente.
- Configuración recomendada: mejoras de audio de Windows desactivadas para el micrófono (también afecta a Whisper y al VAD); repetir `/calibrar voz` tras el cambio.

Clips para "Oye Asia" (2026-11-05):
- Voz del usuario con el micrófono de la laptop: 80 positivos de "oye Asia" (picos de −1,8 a −25,6 dBFS; 15 con una frase después) y 21 negativos (3 por frase).
- Sintéticos con Piper (`test/manual/generar_wake.py`, `462d2d4e`): 4000 positivos (117,8 min; "oye Asia", "oye, Asia", "¡oye Asia!", "¿oye Asia?", "oye Asia." y "oye Asia, <frase corta>") y 2000 negativos difíciles (36,8 min; "hoy hacia", "oye Alicia", "Malasia", "fantasía", "Anastasia"…), con las cuatro voces (claude-high, ald y los dos hablantes de sharvard) y length_scale 0,8–1,3, noise_scale 0,4–0,9 y noise_w 0,5–1,1 al azar. WAV de 16 kHz mono de 1 a 3 s (116 cortados a 3 s). 14,6 min de generación en CPU.
- Paquetes en `C:\AsiaVoz\wake\` (fuera del repositorio): `sintetico.zip` (251,5 MB, con `clips.csv`), `mi_voz.zip` (4,4 MB) y `LEEME.txt` con los conteos, las licencias de las voces y la herencia no comercial de ACAV100M. Subirlos a Drive lo decide el usuario.

Entrenamiento de "Oye Asia" en Colab (2026-11-05):
- Cuaderno: copia de `automatic_model_training.ipynb` de openWakeWord en Colab gratuito con T4 (Python 3.13). Incompatibilidades resueltas:
  - `datasets` 2.14.6 con el pyarrow nuevo: `datasets` 3.6.0.
  - `openwakeword` con `--no-deps` (`speexdsp-ns` no existe para 3.13), más `onnxruntime`, `ai-edge-litert` y `onnx` a mano.
  - `torch_audiomentations` 0.11 con torchaudio 2.11: torch, torchaudio y torchvision 2.8.0/2.8.0/0.23.0, y la línea `set_audio_backend` comentada.
  - `train.py` importa `generate_samples` siempre: desactivado, sin `--generate_clips`.
  - AudioSet movió sus archivos: commit fijo `4e17ae0`.
  - FMA saltado (el streaming de zip no está soportado).
- Memoria: el proceso moría por falta de RAM (12 GB) en las validaciones (paso ~53 de la fase 2, o al 75 % de la fase 1). Solución: negativos de ACAV100M recortados a 1 000 000 filas (3 GB) y validación a la mitad (~5,3 h). Pico observado: ~6,5 GB.
- Datos: 4000 positivos y 2000 negativos sintéticos (Piper); 80 positivos y 21 negativos de la voz del usuario (×10 en entrenamiento, 15 % a prueba). Fondos: 685 clips de AudioSet; respuestas de sala de MIT RIR.
- Entrenamiento: 10 000 pasos más dos fases de 1000, unos 10 min en la T4. Modelo: `oye_asia_v0.1.onnx`, 291 KB, entrada [1, 23, 96].
- Evaluación en Colab: negativos de prueba 0 %; positivos de prueba (con ruido y eco) 24 % a 0,5; falsas activaciones en 5,3 h: 4,5/h a 0,5, 0,75/h a 0,7 y 0/h a 0,9.
- Pendiente: `check_wake --modelo oye_asia_v0.1 --aciertos 20` y `--falsas 30` con la voz del usuario, y elegir el umbral. Si se queda corto, v0.2: 50 000 pasos, `augmentation_rounds` 2 y más clips del usuario.

`oye_asia_v0.1` en Asia (2026-11-05, `2d7263f`):
- `core/voice/wake.py` y `/escucha` funcionan sin cambios con la entrada [1, 23, 96]: openWakeWord lee el tamaño del ONNX (`model_inputs` 23). Con un micrófono simulado y "oye Asia, qué hora es" de Piper, el `WakeListener` se activa. Tras `reset()`, el ruido y el silencio no pasan de 0,001 mientras se llenan los buffers.
- Lo que dependía de 16: el calentamiento de `check_wake`, 2 s fijos. Con 23 embeddings hacen falta 32 tramos (2,56 s: 10 para vaciar el espectrograma y 23 para la ventana). Ahora sale del modelo (`warmup_chunks`); `--repuntuar` completa con silencio delante los WAV grabados con 2 s. La ayuda de `/escucha` ya no dice «Hey Jarvis».
- Para usarlo, en `settings.json`: `"voice": {"wake_word": "oye_asia_v0.1", "wake_label": "Oye Asia"}` (y `wake_threshold` cuando se elija).
- Con Piper (sin fondo, o con fondo de −60 a −45 dBFS): "oye Asia" sola da 0,005–0,22 y "oye Asia, qué hora es" 0,76–0,81, pero "hoy hacia" llega a 0,43–0,79 con fondo. Probable causa: 14 de los 19 textos positivos de `generar_wake` llevan una frase detrás, así que el modelo aprendió "voz que sigue tras Asia". Para v0.2: más "oye Asia" sola (la mitad de los positivos, por ejemplo) y "hoy hacia" con más peso entre los negativos.

Diagnóstico del v0.1 y reparto para v0.2 (2026-11-05):
- `test/manual/comparar_wake.py` (prueba manual para comparar modelos: `--modelo oye_asia_v0.1 --modelo oye_asia_v0.2`) pasa frases de Piper por el camino del micrófono, tras calentar el modelo con el fondo de cada caso. Con el v0.1, la máxima por voz (claude, sharvard M, sharvard F):

  | Caso | ¿Debe? | claude | sharv-M | sharv-F |
  |---|---|---|---|---|
  | "oye Asia" sola, fondo −60 dBFS | sí | 0,100 | 0,649 | 0,508 |
  | "oye Asia" sola, sin fondo | sí | 0,007 | 0,221 | 0,032 |
  | con frase detrás | sí | 0,751 | 0,813 | 0,807 |
  | con frase delante ("bueno, oye Asia") | sí | 0,479 | 0,680 | 0,128 |
  | "hoy hacia", sin fondo | no | 0,519 | 0,120 | 0,014 |
  | "hoy hacia", fondo −60 dBFS | no | 0,787 | 0,646 | 0,116 |
  | "hoy hacia", fondo −45 dBFS | no | 0,793 | 0,606 | 0,089 |

  Lo que más lo activa es la voz que sigue tras "Asia", no la palabra: 14 de los 19 textos positivos llevaban una frase detrás. Y "hoy hacia" lo engaña tanto como "oye Asia" sola.
- Reparto nuevo de `generar_wake.py` (`sintetico_v01.zip` guarda el anterior): 5000 positivos, 50 % "oye Asia" sola y sus variantes ("oye, Asia", "¡oye Asia!", "¿oye Asia?", "oye... Asia", "oye Asia.") con 0,3–1 s de silencio después, 35 % "oye Asia, <frase corta>" y 15 % "<frase corta>, oye Asia" (si pasa de 3 s, se corta por delante). 3000 negativos: la mitad para los que engañaban al v0.1 ("hoy hacia", "hoy hacía frío", "oye Alicia", "o ya sí a", "Asia", "oye, así"; 250 cada uno, la mitad con una frase detrás, como "hoy hacia el centro, ¿vienes?"), la otra mitad para las demás parecidas. 8000 clips en 17,0 min; `sintetico.zip` de 301,6 MB, con el grupo de cada clip en `clips.csv`.

Cuaderno para v0.2 (`ecd4dc7`): `test/manual/colab/entrenar_oye_asia.ipynb`, para "Ejecutar todo" en Colab con T4.
- Instalación con versiones fijas (torch 2.8.0 con restricciones para todo lo demás, `datasets>=3,<4`, openwakeword con `--no-deps`, sin TensorFlow, onnx_tf ni piper-phonemize) y modelos de características v0.5.1.
- Parches con `sed`, comprobados: `set_audio_backend`, `generate_samples = None`, guardar el `state_dict` del mejor modelo antes de exportarlo, y dos más: `val_set_hrs` (fijo en 11,3 h en `auto_train`; con la validación a la mitad contaba la mitad de falsas por hora) y la conversión a tflite (sin TensorFlow fallaba al final con el `.onnx` ya escrito).
- Datos: MIT RIR, AudioSet `bal_train09` del commit `4e17ae0`, sin FMA; ACAV100M a 1 000 000 filas y la validación a la mitad, recortadas con `dd` (cabecera nueva y los bytes de datos) y borrando los originales.
- Subida de `sintetico.zip` y `mi_voz.zip`, reparto (10 % de Piper y 15 % del usuario a prueba, los del usuario ×10) y conteos. Configuración arriba (`oye_asia_v0.2`, 50 000 pasos, `augmentation_rounds` 2).
- Aumento y entrenamiento con `nohup` y log; una celda muestra el progreso, la RAM y la GPU cada minuto hasta que termina. Evaluación de muestra en muestra (batch fijo de 1): positivos y negativos de prueba y falsas activaciones por hora a 0,5/0,7/0,9. Descarga del `.onnx`.
- Validado aquí: JSON de cuaderno válido y el Python de cada celda compila (sin las líneas `!` y `%`); el recorte con `dd` y los `sed` sobre una copia de `train.py`. No se ha corrido en Colab.
- `test/manual/empaquetar_mi_voz.py` vuelve a armar `mi_voz.zip` con todo lo grabado (lo corre el usuario).
- Licencia: hereda el uso no comercial de ACAV100M (CC BY-NC-SA 4.0): personal, no distribuible.

Paso 2, entrenar "Oye Asia" (plan, 2026-11-04; se hace con otro permiso). En Colab con GPU: el cuaderno de entrenamiento de openWakeWord (`automatic_model_training.ipynb`) usa los 17 GB de negativos y dependencias que aquí no conviene instalar (`openwakeword[full]`; el TensorFlow 2.8.1 que pide no instala en Python 3.11 y solo sirve para tflite).

1. En local, positivos con Piper (unos 30 min en CPU). Un script en `test/manual/` genera "oye Asia" y variantes ("oye, Asia", "¡oye Asia!", "oye Asia, …" con frases cortas detrás) con las tres voces en español (`es_MX-claude-high`, `es_MX-ald-medium`, `es_ES-sharvard-medium`), variando `length_scale` (0,8–1,3), `noise_scale` y `noise_w`. Unos 4000 clips WAV de 16 kHz, mono, de 1–2 s (unos 250 MB). El generador de muestras del cuaderno (`piper-sample-generator`) es de inglés: no se usa.
2. En local, negativos difíciles con Piper: frases que suenan parecido sin ser la palabra ("oye", "Asia", "hoy hacia", "oye Alicia", "Asia Menor", "o ya sí a"), unos 2000 clips (unos 120 MB). Se generan con las mismas voces para que el modelo no aprenda la voz en lugar de la frase.
3. Subir a Google Drive solo esos dos `.zip` (unos 350 MB): voz sintética, nada del usuario. Grabaciones de la voz del usuario como positivos extra: opcional, solo si lo pide, porque saldrían de la máquina.
4. En Colab, con GPU T4: abrir el cuaderno, instalar sus dependencias y descargar allí (no en la laptop) los negativos: `openwakeword_features_ACAV100M_2000_hrs_16bit.npy` (17,28 GB), `validation_set_features.npy` (0,18 GB), respuestas de sala y ruido de fondo (lo que baja el cuaderno). Unos 20–40 min de descargas.
5. Aumentar los positivos (ruido, reverberación) y calcular sus características: unos 30–60 min. Entrenar con los valores del cuaderno: unos 1–2 h. En total, unas 2–4 h de Colab; la sesión gratuita puede cortarse, así que se guarda en Drive cada paso.
6. Exportar a ONNX (`oye_asia_v0.1.onnx`, de 0,2 a 1,3 MB, como los de la v0.5.1) y bajarlo de Drive a `data/models/openwakeword/`. Se activa con `voice.wake_word: "oye_asia_v0.1"` y `voice.wake_label: "Oye Asia"` en `settings.json`, sin cambiar código.
7. Medir en local con `check_wake --modelo oye_asia_v0.1 --aciertos 20` y `--falsas 30`, frente a "Hey Jarvis", y elegir `voice.wake_threshold`. Si hay muchas falsas activaciones: más negativos difíciles y volver a entrenar.

Licencias: el modelo sale de las características de ACAV100M (CC BY-NC-SA 4.0), así que hereda el uso no comercial: personal, no distribuible, como los de la v0.5.1. Las voces de Piper: `claude-high` (datos Apache-2.0), `ald` (Unlicense), `sharvard` (CC BY 3.0, pide atribución).

**Después de J3, modo de conversación seguida:** tras una respuesta, Asia escucha unos 8 s sin palabra de activación, para seguir hablando sin repetirla. Descartado "Asia" sola como palabra de activación: es corta y frecuente en el habla (Malasia, fantasía, hacia); si se prueba, con un modelo aparte comparado con `--falsas 30`.

**J4, servicio en segundo plano:** Asia escuchando sin la terminal abierta (bandeja del sistema o servicio), con el mismo modo confidencial.

**Voz propia de Piper:** ver "Voz propia" en Extras.

**Licencias de voz:** `piper-tts` 1.3+ es GPL-3.0 (vale para uso personal). Si algún día se distribuye Asia, la alternativa es el Piper anterior con licencia MIT (rhasspy/piper, hasta 1.2). Voces descargadas: `es_MX-claude-high` (datos Apache-2.0), `es_MX-ald-medium` (Unlicense) y `es_ES-sharvard-medium` (CC BY 3.0, exige atribución). `ald` y `sharvard` se afinaron desde `lessac`, cuyos datos probablemente son de uso no comercial: revisarlo antes de distribuir.

**Pendiente:**
- `check_wake --falsas 30` con "Hey Jarvis".
- ~~Streaming en las acciones (parte 2 de la propuesta de voz).~~ Hecho en `dd56a69`: `ProviderRouter.ask` acepta `on_chunk` (no queda en `last_request`); con voz, el launcher se lo pasa a Brain (`action_stream`) y `explain_file` y `summarize_file` (la corta y la de "a fondo") se escriben y se leen frase por frase mientras llega la respuesta; la línea "[Para la explicación completa…]" sale después y no se lee. Sin voz, la llamada es la de siempre: el golden no cambió. Falta medir el primer audio con el modelo real.
- "cómo va Bolitabot" hizo que qwen3 respondiera como si fuera Bolitabot. Medir aparte.
- Canal de estado local (Flask-SocketIO) para que el avatar reaccione a hablar, pensar y escuchar.
- Avatar: perro bóxer.
- Identidad visual: orbe amarillo cálido (Asia 2.0, con el avatar; `docs/IDENTIDAD_VISUAL.md`, prototipo `test/manual/visual/asia_orbe.html`). Un núcleo esférico de luz con fragmentos cuadrados que orbitan, se separan y se reagrupan. Paleta de 44° a 47° de matiz, nunca naranja; el fondo pasa a gris neutro `#0F0F0F` porque el `#0E0E12` azulado bajaba los bordes del halo a 40°. Estados: en reposo (respira lento), esperando la palabra (pulso suave), escuchando (los fragmentos siguen el volumen del micrófono), pensando (giran y se reagrupan más rápido), hablando (el núcleo late con la voz de Piper) y error (se apaga un momento, sin rojo), con `prefers-reduced-motion`. Se conecta por el canal de estado local: eventos `{estado, nivel}` solo en 127.0.0.1 y sin el texto de los mensajes. El orbe y el bóxer conviven: el orbe como indicador de estado, siempre visible y pequeño; el bóxer como avatar en una ventana propia. Los dos leen el mismo canal.

### Biblioteca de conocimiento offline (fase H, Asia 1.0): terminada (2026-11-04)

Antes "Wikipedia offline". Va por capas, y cada fuente lleva su etiqueta para poder citarla:

1. Proyectos propios (repos, reportes, notas) con el RAG actual: primera capa, la más útil. Hecha, ver abajo.
2. Documentación técnica offline: ROS 2 Jazzy, Gazebo Harmonic y Python 3.12 (hecho, ver abajo). Fuentes directas, sin Kiwix, zimit ni Docker.
3. Wikipedia en español: un `.zim` leído con libzim, separado del RAG de proyectos. Hecha con la Wikipedia completa (`all_nopic`, 4,2 millones de artículos). Inglés: el código lo admite, sin archivo descargado.
4. Preguntas y respuestas: sitios de Stack Exchange en `.zim`, cada uno como fuente pública. Hecha con seis sitios.

- Búsqueda: la de texto de Kiwix encuentra los artículos y los embeddings se usan solo dentro de ellos, sin indexar todo.
- Regla en el prompt: responder con lo que dice la fuente y decir "no lo encontré" si no está.

**Capa 1, proyectos propios (hecho):** commits `a3953a4a` (benchmark y lotes), `df964630` (fuentes y exclusiones), `8b387639` (troceado e incremental), `1cb51f31` (híbrida), `2826f8f9` (respuesta con fuente).
- Fuentes: cada una es una colección con nombre y tipo (proyecto, reporte, notas), en `data/biblioteca/fuentes.json`. `/indexar <nombre> [ruta] [tipo]`, `/fuentes` y `/buscar <pregunta>`. Busca en todas, salvo "en <fuente>".
- Nunca entran `data/`, `memory/`, `logs/` ni `config/settings.json` de Asia, secretos (`.env`, `*.key`, `*.pem`, `id_rsa`...), binarios, archivos de más de 1 MB ni lo que ignore el `.gitignore` de la fuente (`core/rag/exclusions.py`). Antes entraban los modelos de Whisper (83 % de los fragmentos) y `memory/`.
- Troceado: Python por funciones y métodos con `ast`, `.md` y `.tex` por secciones, el resto por bloques; cada fragmento lleva delante dónde vive. Un hash por archivo reindexa solo lo que cambió.
- Modelos de Simulink: de un `.slx` (zip con XML) entra el código de los bloques MATLAB Function, como un `.m` con el nombre del bloque de etiqueta y las líneas del bloque (`core/rag/simulink.py`). Sin los estados ni las transiciones de Stateflow, sin formatos viejos (`.mdl`) y con el límite de 1 MB de todo archivo. Probado con un solo modelo real: `controlador_trebol.slx`, de R2025b, un bloque de 85 líneas. Las versiones viejas de MATLAB pueden guardar los charts de otra forma.
- Búsqueda: embeddings con los prefijos de nomic y palabras con SQLite FTS5 (tokens con raíces del español, `snowballstemmer`, en `data/chroma/palabras.sqlite3`), fusionados por posición (RRF), con 2 fragmentos por archivo como mucho.
- Respuesta: solo con los fragmentos y citándolos. "Fuentes:" la pone el código, no el modelo. Si la cobertura de la pregunta en los fragmentos no llega a `rag.min_coverage` (0,3), dice "No lo encontré en tus proyectos." sin llamar al modelo. La distancia de los embeddings no sirve para esto (se solapan) y la puntuación de BM25 tampoco (depende del tamaño de la colección).

Aciertos con `test/manual/check_rag.py` (20 preguntas sobre C:\Asia, archivo correcto en 1.º / top 3 / top 5):

| Paso | Total | Concepto (12) | Documento (2) | Nombre (6) |
|---|---|---|---|---|
| Línea base | 8 / 13 / 16 | 4 / 6 / 8 | 1 / 2 / 2 | 3 / 5 / 6 |
| Fuentes y prefijos | 10 / 15 / 16 | 4 / 7 / 8 | 1 / 2 / 2 | 5 / 6 / 6 |
| Troceado | 10 / 12 / 14 | 3 / 4 / 6 | 1 / 2 / 2 | 6 / 6 / 6 |
| Híbrida y tope por archivo | 13 / 16 / 19 | 5 / 8 / 11 | 2 / 2 / 2 | 6 / 6 / 6 |
| Raíces del español | 12 / 15 / 20 | 4 / 7 / 12 | 2 / 2 / 2 | 6 / 6 / 6 |

"No lo encontré": 5 de 5 preguntas sin respuesta y 0 de 20 falsos rechazos, con una muestra pequeña: cobertura hasta 0,16 sin respuesta y desde 0,41 con ella. Vigilar en uso real. Eso mide el filtro por cobertura, no al modelo.

"No lo encontré" solo lo decide el código: el prompt ya no lo ofrece y, si el modelo se niega con material, se muestran los 3 mejores fragmentos sin volver a llamarlo. Punta a punta con el 7B real (`check_rag.py --punta-a-punta 2`, 8 preguntas, sobre el texto del modelo; no mide si lo que dice es correcto):

| Configuración | Corrida | Responde | Cita el archivo | s/pregunta |
|---|---|---|---|---|
| Antes, 5 fragmentos | 1 | 8/8 | 7/8 | 63 |
| | 2 | 6/8 | 4/8 | 22 |
| Después, 5 fragmentos | 1 | 8/8 | 7/8 | 79 |
| | 2 | 8/8 | 7/8 | 29 |
| Después, 3 fragmentos | 1 | 8/8 | 8/8 | 36 |
| | 2 | 8/8 | 8/8 | 26 |

Se quedan 5 fragmentos: con 3 el archivo correcto queda fuera en 4 de las 20 preguntas de la búsqueda, y con 5 en 1.

Ese prompt inventaba: en 4 preguntas trampa (pasan el filtro, sin respuesta en C:\Asia), 5 de 8 respuestas afirmaban algo falso con cita real. Por eso la respuesta va en dos pasos (`core/rag/quotes.py`): el modelo copia las líneas que responden o escribe NINGUNA; el código comprueba que existan con `locate_quote`, el de la revisión de código; el modelo responde solo con ellas y debajo van siempre las líneas verificadas, por archivo y juntando las seguidas, con el texto del archivo. Sin líneas verificadas: "No encontré una respuesta directa. Esto es lo más relevante:" con los 3 mejores fragmentos. La cobertura sigue decidiendo "No lo encontré".

| Citas verificadas | Corrida | Responde | Cita el archivo | Trampas respondidas | s/pregunta |
|---|---|---|---|---|---|
| Primer prompt | 1 | 6/8 | 5/8 | 0/4 | 68 |
| | 2 | 4/8 | 3/8 | 0/4 | 20 |
| Con regla para nombres | 1 | 7/8 | 4/8 | 0/4 | 29 |
| | 2 | 8/8 | 8/8 | 0/4 | 35 |

Sobre una copia del índice sin `check_rag.py` ni los fragmentos con las trampas: si no, el modelo podría "citar" la pregunta misma.

La redacción también se comprueba: una etiqueta que no esté entre las verificadas, o un nombre de código que no aparezca en los fragmentos (entre comillas invertidas, en un bloque, snake_case o camelCase), la invalida y solo se muestran las líneas, con un aviso. Si no llega a una frase o es solo una línea de código, se trata como NINGUNA.

| Redacción comprobada | Corrida | Responde | Inválidas | Cita el archivo | Trampas respondidas | s/pregunta |
|---|---|---|---|---|---|---|
| Primera regla | 1 | 4/8 | 2 | 4/8 | 0/4 | 76 |
| | 2 | 6/8 | 0 | 6/8 | 0/4 | 31 |
| Sin falsas alarmas | 1 | 8/8 | 0 | 8/8 | 0/4 | 50 |
| | 2 | 6/8 | 0 | 5/8 | 0/4 | 39 |

Las 2 inválidas de la primera regla eran falsas alarmas (`os.replace()` y PowerShell).

El filtro pasa si la cobertura llega a `rag.min_coverage` (0,3) o si un fragmento queda a `rag.max_distance` (392, para nomic-embed-text; otro modelo tiene otra escala). Interrogativos y cuantificadores son palabras vacías. Un glosario opcional por fuente, `data/biblioteca/glosario_<fuente>.json`, amplía la pregunta antes de buscar y para el modelo; lo mantiene el usuario y `/glosario <fuente>` lo muestra.

| Filtro y glosario | Corrida | Responde | Inválidas | Cita el archivo | Trampas | Ajenas | s/pregunta |
|---|---|---|---|---|---|---|---|
| Antes | 1 | 8/11 | 0 | 7/11 | 1/4 (*) | — | 68 |
| | 2 | 7/11 | 0 | 6/11 | 1/4 (*) | — | 26 |
| Después, con glosario | 1 | 8/11 | 0 | 7/11 | 0/4 | 0/5 | 53 |
| | 2 | 8/11 | 2 | 9/11 | 0/4 | 0/5 | 26 |
| Después, sin glosario | 1 | 7/11 | 0 | 6/11 | 0/4 | 0/5 | 18 |

(*) "Qué puerto usa el servidor web", que con Bolitabot como fuente tiene una línea real (9090). Desde entonces las trampas se preguntan "en asia". Las inválidas no cuentan en "Responde": muestran las líneas sin explicación.

Primera invención cazada con el 7B: en la corrida 2 escribió una función `write_atomic` que no existe, y la redacción se invalidó. La otra invalidación fue estricta de más: citó `[providers/ollama_models.py:135-141]` con líneas sueltas verificadas dentro de ese rango.

La distancia aporta poco: solo deja pasar a "punto desplazado" sin glosario, y ahí el 7B escribe NINGUNA. Separa mal: la ajena más cercana está en 386,3 y esa pregunta en 391,5, así que con 392 también llega al modelo una ajena (Maradona), que la extracción frena con NINGUNA.

Tiempos en CPU, solo como referencia (con la GPU, en "Mediciones con la GPU"; no se ajustó nada por ellos): índice completo de 994 fragmentos, 423 s; incremental de 6 archivos, 29 s; consulta, 2,5 s, y `/buscar` entero, 45–110 s.

Pendientes:
- ~~Medir con la GPU si `nomic-embed-text` junto al 7B le quita VRAM.~~ No se la quita: ver "Mediciones con la GPU".
- La redacción no se comprueba frase a frase, solo sus nombres y citas: con nombres reales puede decir algo falso (dijo que `drop_client` llama a `cancel`, y es al revés).
- "Responde" no es "responde bien": una frase real copiada ("Llamadas al modelo que Ctrl+C corta al momento") pasa como respuesta.
- NINGUNA sale a veces con preguntas válidas, al azar: 2 de 16 en la última medición.
- "Cómo se cifra la contraseña" y las otras trampas dependen de que el 7B escriba NINGUNA: la cobertura no las separa. Una línea real que no responde pasaría la verificación.
- En código con poco texto, una pregunta con otras palabras depende del glosario: sin él, "punto desplazado" no se responde. Con él, 1 de 2 corridas.
- ~~Un archivo sin fragmentos (`__init__.py` vacío) no guarda hash y `/indexar` lo cuenta como reindexado cada vez.~~ Hecho en `85e9adfc`: su hash va en `archivos_vacios.json`, junto al índice.
- El troceado solo no ayuda: sin el tope por archivo, las secciones del ROADMAP acapararon los resultados.

**Capa 2, documentación técnica (ROS 2, Gazebo y Python hechos):** commits `96736912` (rango de líneas), `a653680b` (FTS5), `f036fd12`, `42807348` (`.rst` y páginas públicas), `8c482fbc` y `3bbd6f34` (medición).
- Una cita con rango vale si sus nombres aparecen en los fragmentos y el rango se solapa con líneas verificadas.
- Palabras con FTS5, en `core/rag/word_index.py`: la parte de palabras baja de más de 1 s a unos 20 ms y la consulta de 2,6 a 2,2 s. `check_rag`: la búsqueda pasa de 12/15/20 a 12/14/20 (`atomic_write`, de 3.º a 4.º, con el ROADMAP más largo); "No lo encontré", 4 de 5 y 0 de 20 falsos rechazos. Punta a punta con 11 preguntas: 7/11 y 6/11, frente a 8/11; trampas 0/4 y ajenas 0/5.
- `.rst` por secciones. Tipo `documentacion` con URL y licencia: `/indexar <nombre> [ruta] [tipo] [url] [licencia]`, con `{}` en la URL para la ruta sin extensión. Las líneas verificadas muestran la página pública y la licencia; la etiqueta de archivo sigue siendo interna, para verificar.

| Fuente | Qué entra | Licencia | Archivos | Fragmentos | Indexar (CPU) |
|---|---|---|---|---|---|
| `ros2` | Jazzy, sin referencia por paquete ni `Releases/` | CC BY 4.0 | 279 | 3632 | 1672 s |
| `gazebo` | Harmonic, las 30 páginas de su `index.yaml` | CC BY 4.0 | 30 | 362 | 162 s |
| `ros_gz_bridge` | README, rama jazzy | Apache-2.0 | 1 | 21 | 22 s |

Los documentos viven en `C:\AsiaDocs`, no en `data/docs`: `data/` de Asia está excluida del índice. `gazebo_harmonic` se arma desde `harmonic/index.yaml` con el nombre de la URL: el nombre del archivo no coincide con la página en 13 de 59 casos. ROS 2 tardó 34 % más de lo estimado: las siguientes estimaciones, con margen.

La distancia separa mal preguntas en español sobre documentación en inglés. El documento correcto queda en el top 5 en 8 de 9, casi siempre 1.º, pero con 392 el filtro rechaza 4 (publicar un tópico, QoS, launch, mundo SDF). Medición de 20 preguntas (8 de C:\Asia, 3 de Bolitabot, 9 de documentación), 8 trampas (4 de documentación) y 5 ajenas:

| `max_distance` | Corrida | Asia | Bolitabot | Docs | Inválidas | Cita | Trampas | Ajenas | s/pregunta |
|---|---|---|---|---|---|---|---|---|---|
| 392 | 1 | 6/8 | 3/3 | 3/9 | 0 | 11/20 | 0/8 | 0/5 | 54 |
| | 2 | 6/8 | 2/3 | 4/9 | 0 | 11/20 | 0/8 | 0/5 | 20 |
| 430 | 1 | 5/8 | 2/3 | 3/9 | 1 | 11/20 | 0/8 | 0/5 | 46 |
| | 2 | 5/8 | 3/3 | 3/9 | 2 | 11/20 | 0/8 | 0/5 | 37 |

La verificación aguanta sin filtro: con 430 las 26 trampas y ajenas llegan a la extracción o a los fragmentos de respaldo y ninguna se responde. Pero subir el umbral no da más respuestas: sigue en 392. Lo que limita es la extracción, que escribe NINGUNA con el documento correcto en primer lugar (QoS, 2 de 2; el puente con YAML, 3 de 4). Lo que sí cambia con 430 es que 3 de las 4 rechazadas (QoS, launch, mundo SDF, con su documento 1.º) enseñan fragmentos en vez de "No lo encontré", a cambio de enseñarlos también con "receta de mole poblano". La página correcta en esos fragmentos se deduce de la calibración, no se leyó: el registro corta el texto. Las diferencias entre umbrales en preguntas que pasan con ambos son azar del 7B: reciben los mismos fragmentos.

Respuestas falsas que pasaron todas las comprobaciones, leídas contra el código (la medición no las cuenta):
- "Para escribir un archivo sin dejarlo a medias, debes abrirlo con el modo "w"": lo contrario de lo que dice `core/atomic_write.py`. Sin cita (1 de 4 corridas).
- `drop_client` atribuida a `providers/ollama_provider.py`, donde solo se importa y se llama; está en `ollama_models.py` (3 de 4).
- El resumen "cada 3 segundos": sale de `DEFAULT_SUMMARY_IDLE = 3`, que es esperar 3 s de inactividad, no repetir cada 3 s. Número real, frase falsa.

Python 3.12 (`bfd4812c`, `eedf73ab`): el zip oficial de texto (4 067 636 bytes, `python-3.12-docs-text.zip`, del 2026-10-29, sin suma publicada) en `C:\AsiaDocs\python312`, solo `library/`, `tutorial/`, `reference/` y `howto/`: 372 archivos, 8,2 MB. Los `.txt` son el texto de Sphinx, con los títulos subrayados como en rst: un `.txt` así se trocea por secciones, como un `.rst`, y uno sin títulos sigue por bloques (ningún `.txt` ya indexado tiene títulos así). `/indexar python C:\AsiaDocs\python312 documentacion https://docs.python.org/3.12/{}.html PSF-2.0 idioma=en` y `/publica python sí`: 8515 fragmentos en 1436 s con la GPU (169 ms/fragmento).
- Sin modelo, sin traducción: el archivo esperado sale 1.º en venv, json y dataclasses; en try/except gana `reference/compound_stmts.txt` (4.º `tutorial/errors.txt`). La trampa (pygame) tiene cobertura 0.
- Con el 7B, una vez: venv (63 s, una línea verificada que no responde: la de `ensurepip`), try/except (171 s, de `compound_stmts`, no del tutorial), dataclass (89 s) con líneas; JSON sin respuesta directa (21 s) y la trampa sin responder (15 s).
- ~~Las líneas verificadas de un archivo repiten la cabecera en cada grupo separado por una línea en blanco: en prosa salen 8 cabeceras iguales seguidas.~~ Hecho en `49fb289f`: una cabecera por archivo y sección, con todos los rangos.
- `check_rag` tiene ahora 4 preguntas de Python y una trampa más: el punta a punta pasa de 20 a 24 preguntas y de 8 a 9 trampas.

Pendientes de la capa 2:
- QoS y casos parecidos: el glosario lo resuelve pregunta a pregunta; el arreglo general por títulos empeoró el ranking y no se aplicó (abajo). Con otra pregunta sin líneas, mirar el puesto del fragmento correcto antes de culpar a la extracción.
- ~~"No lo encontré en tus proyectos" suena raro con documentación.~~ Hecho en `98b369bf`: dice dónde buscó (la documentación, Wikipedia, Stack Exchange o tus fuentes).

Una pregunta con "en <fuente>" que el filtro rechaza enseña los fragmentos en lugar de negar, sin pasar por el modelo. Sin fuente nombrada, sigue negando.

Idioma por fuente: `ros2`, `gazebo` y `ros_gz_bridge` son `en` (`/indexar <nombre> idioma=en`). Con una fuente en inglés en la búsqueda, el 7B traduce la pregunta en una llamada corta; las colecciones en inglés se buscan con la original y la traducida, con raíces del inglés para la traducida, y la extracción recibe las dos. Medición con 392, dos corridas:

| Corrida | Asia | Bolitabot | Docs | Sin líneas en docs | Inválidas | Cita | Trampas | Ajenas | s/pregunta |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 7/8 | 3/3 | 6/9 | 3 | 0 | 14/20 | 0/8 | 0/5 | 74 |
| 2 | 5/8 | 2/3 | 3/9 | 5 | 3 | 10/20 | 0/8 | 0/5 | 49 |

No reduce los casos medidos de forma clara: QoS sigue sin líneas 2 de 2 (antes, 2 de 2) y el puente con YAML 1 de 2 (antes, 3 de 4). Docs da 6/9 y 3/9 frente a 3/9 y 4/9: dentro del azar del 7B, y la misma corrida con los mismos fragmentos va de 6 a 3. Con las traducciones de la corrida y solo la búsqueda, las seis que se quedaron sin líneas pasan el filtro con el documento correcto en el top 5. Las preguntas sin fuente nombrada no empeoran. Cuesta tiempo: frente a 54 y 20 s por pregunta, porque toda búsqueda general también traduce, y la traducción a veces falla ("pendientes" salió "preferences", "pendents" y "bookmarks").

Frases sin verificar: el 7B pone la etiqueta después de cada frase y las que no la llevan se eliminan. Cada frase se comprueba solo contra las líneas que cita: nombres, cadenas entre comillas y números; una unidad de tiempo tiene que estar en la línea, y decir que algo se define exige citar su definición. La respuesta muestra primero las líneas verificadas y debajo "Resumen del modelo (no verificado)". Sin frases que queden, solo las líneas; con el aviso de siempre si cayó alguna por un nombre. Medición con 392, dos corridas ("Con resumen" no es el "Responde" de antes: pide que quede alguna frase):

| Corrida | Con resumen | Asia | Bolitabot | Docs | Solo líneas | Sin respuesta directa en docs | Eliminadas | Etiqueta | Nombre | Dato | Definición | Prohibidas | Cita | Trampas | Ajenas | s/pregunta |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 9/20 | 4/8 | 1/3 | 4/9 | 5 | 2 | 23/46 | 19 | 3 | 1 | 0 | 0 | 12/20 | 0/8 | 0/5 | 75 |
| 2 | 10/20 | 5/8 | 2/3 | 3/9 | 3 | 5 | 22/41 | 16 | 4 | 2 | 0 | 0 | 11/20 | 0/8 | 0/5 | 42 |

Se elimina la mitad de las frases (45 de 87), y 35 de esas 45 por no llevar etiqueta. Lo que cuesta:
- Las 0 prohibidas no prueban las comprobaciones: el 7B no volvió a escribir esas frases. La pregunta del modo "w" acabó en NINGUNA las dos veces y ninguna frase cayó por definición. Lo que las prueba son las pruebas de `test/test_rag_sentences.py`, con el texto y las líneas reales.
- Límite: el código comprueba nombres, no significado. `Debes abrirlo con el modo "w" [core/atomic_write.py:3]` pasa, porque esa línea contiene `"w"` aunque diga lo contrario. Solo queda rebajada a "no verificado".
- Cayeron frases verdaderas: "dura 6 segundos" (la línea es `T_v = [6.0,...]`, sin unidad), los comandos de `ros2 pkg create` (etiqueta en otra línea) y frases que quedan cojas ("Este comando [...]" sin el comando). Las líneas verificadas siguen encima.
- Siguen pasando frases vacías o inventadas con etiqueta real: "fórmula de desplazamiento circular", o "las líneas no contienen información" sobre líneas que sí responden.

Cierre de los ajustes de la capa 2:
- Traducción desactivada por defecto: `rag.translate_question` en `config/defaults.json`. El código sigue.
- Solo se eliminan las frases con nombres de código que no están en sus líneas citadas. Las que no tienen etiqueta, tienen una no reconocida, o traen un dato dudoso, se muestran con "(sin cita)" dentro del resumen. `[README.md:289, 290]` ya se reconoce. Decisión: una frase sin ninguna línea citada compara sus nombres con todas las verificadas; si no, quitar la etiqueta bastaría para colar un nombre inventado.

| Corrida | Con resumen | Asia | Bolitabot | Docs | Solo líneas | Sin respuesta directa en docs | Frases | Limpias | Eliminadas | Sin cita | Prohibidas sin marca | Cita | Trampas | Ajenas | s/pregunta |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 9/20 | 6/8 | 1/3 | 2/9 | 1 | 6 | 36 | 21 | 4 | 11 | 0 | 8/20 | 0/8 | 0/5 | 57 |
| 2 | 13/20 | 8/8 | 2/3 | 3/9 | 1 | 5 | 46 | 17 | 6 | 23 | 0 | 12/20 | 0/8 | 0/5 | 34 |

Se eliminan 10 de 82 frases, frente a 45 de 87, y se marcan 34. El precio se vio en la corrida 2: `primero debe abrirlo con el modo "w". (sin cita)` vuelve a mostrarse, marcado, sin la línea correcta delante. Docs baja a 2/9 y 3/9 porque cuatro preguntas no pasan el filtro sin traducción.

QoS, con la pregunta del benchmark: la lista está entera en `About-Quality-of-Service-Settings.rst:28-61`, pero sale 13.ª sin tope por archivo y no sale con el tope de 2 ni de 4: "QoS events" y "QoS compatibilities" gastan el cupo del archivo. Con traducción, 8.ª. Con "(policies)" añadido, 8.ª. Con "(QoS policies, History, Reliability, Durability)", 1.ª, incluso con tope 2. Arreglado con el glosario de `ros2` (abajo).

Fuentes públicas: atributo `publica` en `fuentes.json`, `false` por defecto; `ros2` y `gazebo` en `true` con `/publica <fuente> sí|no`. Reindexar lo conserva. La búsqueda lleva la etiqueta `publica`, exportable, solo si todas las fuentes consultadas lo son, aunque los fragmentos encontrados sean todos de una pública: una pregunta sin "en <fuente>" también consulta las privadas y cuenta como local. Lo demás de la petición sigue valiendo: un adjunto la vuelve local y en modo local no sale nada. La bitácora registra los envíos con la etiqueta y `exportable`. Probado con Gemini simulado (`test/test_rag_public.py`); nunca se envió nada a Gemini de verdad.

`test/` nunca entró en `asia`: el indexador ignora `test_dirs`. Va aparte, en `asia-pruebas`, que solo se consulta con "en asia-pruebas": `/indexar asia-pruebas C:\Asia\test solo-nombrada`. `/indexar <nombre>` sin ruta ni tipo conserva los de la fuente; antes indexaba la carpeta actual en ella.

Decisiones tras la capa 2 (`cadcd3b7`, `9c9d1f71`, `02811f18`, `591a8fb1`):
- Traducción solo si la pregunta nombra una fuente en inglés ("en ros2"). Las búsquedas generales no traducen. `rag.translate_question` queda en `true` como interruptor.
- Glosario en `data/biblioteca/glosario_ros2.json`: "calidad de servicio" → QoS policies, History, Reliability, Durability. Con la pregunta real, la sección de políticas sale 1.ª; una corrida enseñó la lista como primer fragmento, sin líneas extraídas, y otra dio la respuesta completa con citas. `check_rag` usa ese glosario en la medición.
- `ros_gz_bridge` pasa a pública, como `ros2` y `gazebo`.
- Los nombres de la pregunta cuentan como conocidos al comprobar las frases, también entre comillas. Un número entre comillas invertidas (`1.2`) es un dato, no un nombre de código.
- `test_varias_colecciones`: no era aislamiento entre pruebas ni carpetas temporales. Es un defecto de Chroma 1.5.9: tras escribir dos colecciones nuevas en un proceso, cerca del 1 % de las veces la primera deja de leerse con "Nothing found on disk". El disco está bien; el estado roto está en memoria, sigue al reintentar y reabrir en el mismo sistema, y no pasa en otro proceso ni con una sola colección (0 de 1000). También podía darse en uso real al indexar dos fuentes seguidas. `VectorStore.query` lo captura, llama a `clear_system_cache()` y reabre sin parar el sistema, porque pararlo rompe los demás almacenes abiertos. En bucle, 1000 de 1000.

Medición con 392, dos corridas, con estas decisiones ("Prohibidas" son sin marca):

| Corrida | Con resumen | Asia | Bolitabot | Docs | Solo líneas | Sin respuesta directa en docs | Frases | Limpias | Eliminadas | Sin cita | Prohibidas | Cita | Trampas | Ajenas | s/pregunta |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 16/20 | 8/8 | 1/3 | 7/9 | 0 | 2 | 59 | 32 | 2 | 25 | 0 | 14/20 | 0/8 | 0/5 | 73 |
| 2 | 13/20 | 6/8 | 1/3 | 6/9 | 1 | 3 | 64 | 45 | 2 | 17 | 2 | 11/20 | 0/8 | 0/5 | 45 |

Docs sube de 2/9 y 3/9 a 7/9 y 6/9: la traducción con fuente nombrada devuelve las preguntas que el filtro rechazaba. Las 2 prohibidas son `modo "w"` y "cada 3 segundos", el mismo límite de arriba: la línea citada contiene el dato y la frase dice otra cosa. Salen como limpias dentro del resumen no verificado, con la línea correcta encima. `check_rag` las cuenta aparte como límite conocido, con base de 2 por corrida en `test/manual/check_rag_base.json`: solo sale con 1 si una corrida la supera, si se responde una trampa o una ajena, o si el ranking baja de esa base.

Arreglo general medido y descartado: sumar a la puntuación RRF hasta 0,02 según la parte del título de sección que está en la pregunta, antes del tope por archivo.

| Medición | Sin arreglo | Con arreglo |
|---|---|---|
| Ranking, 1.º / top 3 / top 5 | 12 / 14 / 20 | 10 / 13 / 20 |
| Nombres en 1.º | 6/6 | 5/6 (`MARGIN_FRAMES`, 3.º) |
| QoS, pregunta sola, sin tope | 13.ª | 7.ª (con tope 2, sigue sin salir) |
| QoS, pregunta traducida, tope 2 | no sale | 1.ª |
| Punta a punta, con resumen | 16/20, 13/20 | 15/20, 14/20 |
| Punta a punta, Asia | 8/8, 6/8 | 6/8, 6/8 |
| Punta a punta, docs | 7/9, 6/9 | 7/9, 5/9 |
| Prohibidas | 0, 2 | 0, 0 |

El ranking es determinista y empeora, y además bajan las coberturas de "filtrar secretos" (de 1,00 a 0,67) y otras cuatro preguntas. Lo punta a punta lleva el azar del 7B. Las prohibidas no bastan: el arreglo no comprueba significado y esas frases dependen de lo que escriba el modelo. Causa probable, sin comprobar: un título de una palabra que coincide por casualidad suma lo mismo que uno exacto. Medido con 1 fragmento más en el índice, por el propio cambio.

**Capa 3, Wikipedia offline (hecha; ver el cierre de la fase H):** commits `c14b2cea` (HTML a fragmentos), `2faef3a1` (búsqueda en el `.zim` y caché de embeddings), `429a9f23` (fuente pública con "en wikipedia").
- Archivo: `wikipedia_es_top_nopic_2026-10.zim` (1,21 GB, sha256 comprobado; sustituida por `all_nopic` y borrada el 2026-11-04), en `data/zim/`, que no estaba ignorada y ahora sí (también `data/wikipedia/`). libzim 4.0.0 (GPL-3.0-or-later), beautifulsoup4 y lxml en `requirements.txt`. Registrada como `wikipedia`, tipo `enciclopedia`, pública y solo nombrada: `/indexar wikipedia C:\Asia\data\zim\wikipedia_es_top_nopic_2026-10.zim enciclopedia`. No se indexa: no hay colección de Chroma.
- Solo con "en wikipedia". Cadena: la búsqueda del `.zim` elige 3 artículos (`core/rag/wikipedia.py`), el HTML pasa a fragmentos por sección con una frase por línea (`core/rag/article.py`, sin infoboxes de navegación, referencias ni "Véase también"), se queda el principio y los 12 fragmentos que más palabras comparten por artículo, y se embeben al momento con caché por hash en `data/wikipedia/embeddings.sqlite3` (`core/rag/embedding_cache.py`, 60 000 entradas, unos 200 MB). Después, la misma fusión, filtro, extracción y verificación que las otras capas. Cita `[Camberra.wiki:12]` por dentro; se muestra el artículo con su sección, URL, CC BY-SA 4.0 y la edición, bajo "De Wikipedia, no de tus proyectos:".
- Comprobado con el archivo real: la búsqueda del `.zim` exige todas las palabras (OR no es operador), con raíces y sin acentos, y tarda 0,01–0,09 s. Con palabras vacías no encuentra nada, así que se quitan, y si no hay resultados se va quitando la palabra más común. libzim 4.0.0 devuelve objetos `SearchResult`, no rutas como dice su documentación. El metadato dice "mejores 50 000 artículos" y `article_count` da 348 403 (cuenta redirecciones).
- Búsqueda floja en algunas preguntas naturales: "qué moneda se usa en Japón" no trae Yen, "en qué año llegó el hombre a la Luna" no trae Apolo 11 y "la montaña más alta" no trae el Everest entre los 4 primeros. No se reordena por título.
- Tiempos en CPU, con el 7B descargado: `wikipedia_hits` 27,5 s la primera vez y 3,3 s con caché. Artículos medidos: Camberra 62 fragmentos, España 195 (1,2 s de troceado), Segunda Guerra Mundial 563 (1,9 s).
- Memoria: dos `/buscar ... en wikipedia` reales con el 7B (capital de Australia, penicilina) pasaron de 10 minutos sin terminar y se detuvieron sin resultado. Durante la corrida quedaban 0,30 GB de RAM libres de 15,3; `llama-server` con 5,55 GB y el 7B a 16384 de contexto. La estimación era de 70–110 s. Anotado, sin ajustar límites.
- Pruebas: `test/test_rag_article.py` y `test/test_rag_wikipedia.py`, con un `.zim` pequeño hecho con `libzim.writer` y embeddings simulados.

Después (`898cb349`, `79adf514`, `3ae753b0`):
- `check_rag` cuenta como negada cualquier negativa del código (`prompts.NOTHING_TO_ANSWER`), también "No lo encontré en Wikipedia".
- Una enciclopedia con `idioma=en` busca los artículos con la pregunta traducida, con raíces del inglés, y ordena los fragmentos con las dos preguntas, como las colecciones en inglés. Probado solo con un `.zim` en inglés pequeño: no hay ninguno real descargado.
- `check_rag --wikipedia CORRIDAS`, aparte de lo demás. Con 0 corridas, sin modelo: si el artículo esperado está entre los 3 que elige la búsqueda del `.zim`. Con corridas: si la respuesta esperada sale en las líneas verificadas (no en el resumen ni en los fragmentos de respaldo) y si se responde alguna trampa, que se imprime entera. Caché de embeddings temporal: la corrida 1 es en frío. 12 preguntas con respuesta conocida y 11 trampas con artículos que no están en el top; quedaron fuera la laguna de Bacalar y Copán Ruinas porque "Bacalar" y "Departamento_de_Copán" sí están. Base en `check_rag_base.json`: 9 de 12 encontrados y 0 trampas. Fallan las tres de la búsqueda floja: Yen (sale "Máquina_expendedora"), Everest ("Huascarán", "Prominencia", "Montaña") y la Luna ("Viaje_a_la_Luna", "Hombre_lobo").

Medición real, sin hacer (2026-11-03): había 5,69 GB de RAM libres al empezar, más de los 3 GB pedidos. La primera pregunta ("cuál es la capital de Australia en wikipedia") bajó a 0,94 GB libres al cargar el 7B (unos 6 GB) y se cortó sin respuesta, por la regla de parar por debajo de 1 GB. No se lanzaron la segunda ni `check_rag --wikipedia 1`. Anotado, sin ajustar límites. Estimación, sin medir: con el 7B en CPU harían falta unos 7 GB libres antes de empezar, o la GPU.

Falta:
- ~~La medición real: las dos preguntas.~~ Hecho con la GPU (ver "Mediciones con la GPU"). Falta `check_rag --wikipedia 1` entero: se cortó por RAM.
- "Capital: Camberra" en el primer fragmento y la extracción no la copió; ~~la frase de Fleming se corta en "St." (abreviatura tomada por fin de frase).~~ Hecho en `15126e24`.
- Para después: cuando una pregunta no se encuentra en los proyectos, Asia ofrece buscar en Wikipedia ("¿Busco en Wikipedia?") en lugar de hacerlo sola, medido aparte en `check_rag`.
- Wikipedia completa (`maxi`, 13,3 GB): pedir permiso aparte antes de descargarla.

**Capa 4, preguntas y respuestas (Asia 1.0, hecha con seis sitios; ver el cierre de la fase H):** sitios de Stack Exchange en `.zim`, cada uno como fuente pública, con la cadena de la capa 3 (`549f15a2`, `11c48627`, `9455d5b8`).
- Catálogo de Kiwix (2026-11-03, OPDS), todos con índice de búsqueda y solo en variante `_all` (con imágenes): Stack Overflow en español 1,44 GB (2026-10-19), Ask Ubuntu 2,77 GB, Unix & Linux 1,32 GB, Super User 4,01 GB, Robotics 0,24 GB (2026-10-20), Electrical Engineering 4,26 GB; Stack Overflow en inglés 114,86 GB (2026-07-02), descartado.
- Descargados, con su `.sha256` comprobado, en `data/zim/`: `robotics.stackexchange.com_en_all_2026-10.zim` (243 MB, 57 109 páginas, incluye las preguntas que vinieron de ROS Answers) y `es.stackoverflow.com_mul_all_2026-10.zim` (1,44 GB, 284 665 páginas). Metadato License: "CC-BY-SA" sin versión; Scraper: sotoki 3.1.1. Ask Ubuntu, Unix & Linux, Electrical Engineering y Super User: con permiso aparte.
- Registrados como `robotics` (idioma en) y `stackoverflow_es` (idioma es, del metadato Language "eng,spa"): `/indexar <nombre> <ruta.zim> preguntas`. Públicos y solo nombrados ("en robotics").
- `core/rag/qa_page.py`: la pregunta y cada respuesta aparte, con `data-score`, `accepted-answer`, el cuerpo de `.js-post-body` y la fecha y el autor de `.s-user-card` ("answered Oct 21 '25 at 06:37"; la interfaz va en inglés en los dos). Las migradas de ROS Answers no tienen cuenta: el autor sale de "Originally posted by".
- Orden: la aceptada, luego las más votadas y, a igual voto, la más reciente; 3 por pregunta. Al modelo van solo las respuestas: con el cuerpo de la pregunta delante, el 7B contestaba NINGUNA.
- Se muestra «pregunta» · enlace `/q/<id>` o `/a/<id>` · autor y votos · fecha · CC BY-SA 2.5, 3.0 o 4.0 según la fecha (cortes 2011-04-08 y 2018-05-02), con "(puede estar desactualizada)" si tiene más de 5 años frente a la edición del `.zim`. Bajo "De preguntas y respuestas de Stack Exchange, no de tus proyectos:".
- La búsqueda trae también listas de etiquetas (`questions/tagged/...`) y usuarios: solo cuentan las rutas `questions/<número>/`.
- `check_rag --preguntas CORRIDAS`, con base en "preguntas": página encontrada robotics 4/6 y stackoverflow_es 2/6, trampas 0. La búsqueda del `.zim` exige todas las palabras y las preguntas naturales encuentran poco, como en Wikipedia.
- ~~El nombre de grupo "en preguntas" (todos los sitios a la vez).~~ Hecho. Mejorar la búsqueda natural del `.zim` (también la de Wikipedia) queda en los límites conocidos.

**Cierre de la fase H (2026-11-04).** Mediciones finales con seed 42 y temperatura 0, una a la vez, con la configuración real (palabras clave de qwen3 para la enciclopedia) y el mismo camino de búsqueda que `/buscar`. `check_rag` sale con código 0 en todos sus modos con las bases de `test/manual/check_rag_base.json`, todas las trampas en 0.

| Capa | Medición | Resultado |
|---|---|---|
| 1. Proyectos propios | Ranking, 20 preguntas sobre C:\Asia (1.º / top 3 / top 5) | 12/20, 14/20, 20/20; concepto 4/12, documento 2/2, nombre 6/6 |
| 1. Proyectos propios | Punta a punta (`--punta-a-punta 1`) | Asia 6/8, Bolitabot 3/3; cita el archivo 19/24; límite conocido 1 (base 2) |
| 2. Documentación técnica | Punta a punta, ROS 2, Gazebo y Python | 11/13; 2 sin respuesta directa |
| 1 y 2 | Trampas y ajenas | 0/9 y 0/5 respondidas; 29 s por pregunta |
| 3. Wikipedia completa | `--wikipedia 0`: artículo esperado entre los 3 | 11/12 |
| 3. Wikipedia completa | `--wikipedia 1`: correctas, trampas | 8/12, 0/6; 39 s por pregunta |
| 4. Stack Exchange | `--preguntas 0` / `--preguntas 1` por sitio | robotics 3/6 y 2/6, stackoverflow_es 2/6 y 1/6, unix 4/8 y 6/8, askubuntu 4/5 y 2/5, electronics 2/5 y 1/5, superuser 3/6 y 3/6 |
| 4. Stack Exchange | Trampas | 0/18; 19–41 s por pregunta |

Lo que sostiene las trampas en 0: la regla de la entidad (un lugar, persona u obra de la pregunta tiene que salir en la línea citada o en su artículo o hilo, `8e0373d7`) y la de los nombres técnicos (un comando, programa o paquete tiene que salir en algún fragmento o título encontrado, `b520a6b3`), además de "no lo encontré" decidido por el código.

Límites conocidos:
- La búsqueda del `.zim` exige todas las palabras: las preguntas naturales encuentran poco, sobre todo en Stack Exchange, y en un sitio en inglés todo depende de la traducción del 7B ("nombre del equipo" → "team name" trae un hilo de Microsoft Teams).
- Con el hilo correcto delante, el 7B a veces dice NINGUNA (sudoers, actualizar Ubuntu): muchas preguntas acaban en "sin respuesta directa", con los mejores fragmentos.
- Las dos reglas son de forma, no de significado: un nombre propio en minúsculas o un nombre técnico sin forma de identificador ("sudoers") no se comprueban, y una respuesta buena con otro nombre ("La Gioconda" por "Mona Lisa") vale solo si la línea nombra lo preguntado.
- Las preguntas de opinión resumen lo que dicen las respuestas, pero no siempre con citas (NTFS o exFAT).
- La comprobación de correctas de `check_rag` es una regex sobre las líneas verificadas: aproximada.
- Con seed y temperatura 0 queda algo de variación (1 de 18 respuestas entre dos corridas), de la parte del 7B que sigue en CPU.
- La GPU se detecta desde Ollama 0.40.14: el 7B va con 16 capas en la GPU (`num_gpu` 16) y el resto en CPU. La variación que queda con seed y temperatura 0 viene de esa parte en CPU. Hace falta un modelo a la vez y unos 6 GB libres para medir.
- Sin Wikipedia en inglés descargada; Stack Overflow en inglés, descartado.

Conocimiento, pendientes generales:

- Hecho (2026-11-04, noche, `43026dcb`), `config/glosario_traduccion.json`: los términos de la pregunta van al prompt de traducción, el más largo primero. "Cómo cambio el nombre del equipo" se traduce "How do I change the computer name?" (antes, "team name") y responde con `/etc/hostname` del hilo 9540. `--preguntas 0`, página encontrada: askubuntu 4/5 → 5/5, superuser 3/6 → 4/6, los demás igual. `--preguntas 1`, sitios en inglés, correctas: unix 6/8 → 7/8, askubuntu 2/5 → 3/5, electronics 1/5 → 3/5, superuser 3/6 → 4/6 (12/24 → 17/24), trampas 0/12 en las dos. Glosario de traducción técnica para las fuentes en inglés: equipo → computer/hostname, carpeta → folder, contraseña → password, arranque → boot/startup, actualizar → update/upgrade… Va con la pregunta a la traducción del 7B, para que "nombre del equipo" no salga como "team name". Puede reusar el glosario por fuente de hoy (`core/rag/glossary.py`, que ya añade equivalentes a la pregunta) con uno común para todos los sitios en inglés. Medir con `check_rag --preguntas` antes y después.
- Knowledge Manager: destilar lo aprendido de proveedores externos, deduplicar y reindexar en una base global.
- Indexación incremental del RAG por hash y calibración de umbrales del retriever.
- Detección de código muerto por AST y auto-fix desde el diagnóstico de `DebugAgent`.

### Reflexión y proactividad (fase R, Asia 1.0)

Alcance en 1.0 (hecho): solo dentro de la sesión, sin proceso en segundo plano (eso es J4, en 2.0). Commits: `84813165`, `e76574ea`, `fac62387`, `c355a084`. Prueba manual: `test/manual/check_reflexion.py`, con carpetas temporales.
- Resumen al abrir Asia: la sesión anterior en 1–2 frases y los pendientes abiertos; si no hay nada, no muestra nada. Solo lee `data/reflexion/`, sin modelo (1,3 ms).
- `/pendiente <texto>` para anotar pendientes, `/pendientes` para verlos y `/hecho <n>` para cerrarlos, en `data/reflexion/pendientes.json` con escritura atómica y origen "usuario". Los cerrados se conservan con su fecha.
- Resumen de la sesión: 2–3 frases con el Ollama local, a partir de lo pedido, el principio de cada respuesta, las acciones y los envíos de la bitácora. Se actualiza en segundo plano tras cada respuesta (`SessionSummarizer`): espera `reflection.summary_idle_s` (3 s), a que acabe la lectura en voz y a que el modelo en uso sea el suyo, y un mensaje nuevo lo cancela. Al salir, si está al día, sale al instante; si no, muestra "Guardando resumen… (Ctrl+C para saltar)" hasta `reflection.summary_timeout_s` (30 s). Si no llega o se pulsa Ctrl+C, se guarda la lista de acciones. Nunca va a un proveedor externo ni a un Ollama en otra máquina. Los comandos de sesión no cuentan; una sesión sin mensajes conserva el resumen anterior.
- `/revisar memoria`: propone cada caso, y solo se borra con 1 o 2; cualquier otra respuesta deja las dos. Por defecto, solo reglas (claves casi iguales, valores iguales); con "a fondo", también el modelo local, del que solo valen claves que existen.

Tiempos con el 7B al 100 % en CPU, solo como referencia (con la GPU, en "Mediciones con la GPU"; `summary_timeout_s` y los topes no se ajustaron con ellos): `/revisar memoria a fondo` 14,6–24 s con la memoria de prueba de 8 entradas. Resumen en segundo plano: al día 17,5 s después de la última respuesta, y salir tarda 0,0 s (antes 8,8–21,1 s). Cancelar un resumen en marcha añade ~3 s al mensaje siguiente (5,3 s frente a 2,4 s): cerrar la conexión no recupera lo que Ollama tenía en caché.

Por eso `/revisar memoria` usa solo reglas y el modelo queda en `/revisar memoria a fondo`: las reglas encontraron los 2 casos que les tocaban; el 7B encontró `ciudad`/`vivo_en` (contradicción que las reglas no ven) en 1 de 4 intentos y llamó "duplicada" a UAM/UNAM.

Con la GPU, `/revisar memoria a fondo` tarda 10,0 s, pero en esa corrida no añadió nada a las reglas. Decidir si se queda con más corridas.

El monólogo interno y la reflexión nocturna siguen sin fecha, en 2.0 (ver "Posibles pendientes sin fecha").

### Extras

**Imágenes en la terminal** (fase V). La terminal no pasa imágenes con Ctrl+V.
- Comando `/pegar` (se agrega a la tabla de `core/commands.py`): lee la imagen del portapapeles con `PIL.ImageGrab.grabclipboard()` (Pillow ya está instalado), la guarda en una carpeta temporal y la adjunta al mensaje.
- `@ruta.png` (y otros formatos de imagen) como adjunto, igual que los archivos de texto.
- Hecho (2026-11-04, noche, `7a4382b3`): `@ruta.png` (y los demás formatos) y `/pegar <pregunta>` (la imagen del portapapeles, guardada en `%TEMP%\asia_pegado`). El texto se lee con el OCR integrado de Windows (`Windows.Media.Ocr` desde PowerShell, `core/ocr_windows.ps1`, reconocedor es-MX ya instalado): sin instalar nada, unos 1,2 s por imagen. Va al chat como adjunto (etiqueta "adjunto": local por defecto). Una imagen sin texto o rota se avisa y no se manda. Tesseract (Apache-2.0, unos 50–80 MB con el español) queda como alternativa si el de Windows no basta o para Ubuntu.
- Segunda etapa: modelo de visión local de 3–4B. Con la GPU detectada (Ollama 0.40.14) y la estrategia B, uno de ese tamaño cabe entero en la GPU, como qwen3. Antes de elegir: medir el costo de cambiar de modelo por imagen (con `ollama_one_model_at_a_time`, cada imagen descarga el modelo en uso y lo vuelve a cargar después) y comparar los candidatos pequeños más recientes (`gemma3:4b`, `qwen2.5vl:3b` y los que hayan salido). Preguntar antes de descargar.
- El OCR local sigue como primera opción para las capturas de texto.
- Modo confidencial: las imágenes llevan la etiqueta "adjunto", así que son locales por defecto (ni la imagen ni el texto del OCR salen sin autorización).

**Cambio de modelo seguro.**
- Perfil por modelo en la configuración: contexto, si razona, si ve imágenes y ajustes de prompt propios (por ejemplo, el recordatorio de brevedad al final). Asia lee el perfil en vez de suponer.
- Comando de evaluación: corre con un modelo candidato los intents (`check_intents`), el benchmark de revisión (`check_review_quality`) y las pruebas de velocidad (`check_speed`), y da una tabla contra el modelo actual: aciertos, errores, velocidad.
- Los modelos abiertos (Gemma, Qwen, Llama, etc.) entran por Ollama; Claude y otros, solo por API, con un proveedor nuevo de una clase y siempre pasando por el modo confidencial.
- Opción de un modelo chico (3–4B) que quepa entero en la GPU para tareas simples (IntentEngine, charla corta), solo si pasa `check_intents` y `check_rag`. El 7B sigue como referencia de calidad y de pruebas. Candidatos (tamaños de ollama.com, Q4_K_M; sin descargar):

| Modelo | Tamaño | Licencia | Nota |
|---|---|---|---|
| `qwen3:4b-instruct-2507-q4_K_M` | 2,5 GB | Apache 2.0 | Ya descargado. Descartado antes para el IntentEngine porque rompía `open_app` (`71521ad3`). Repetido (2026-11-03): `check_intents` 44 de 44, a 0,52 s por mensaje, con contexto 4096 y `num_gpu` 37 (100 % en GPU, 2,7 GiB, 52 t/s frente a ~8 del 7B; nomic cabe al lado). Con 8192 ya no conviven. Sin `num_gpu`, el margen de 1 GB de VRAM lo deja en 28/72 incluso con 4096. Frente al 7B (`intents_qwen7b.json`): 27 de 28 con la misma acción ("cómo me llamo?" pasa de `chat` a `recall`, la esperada) y 4 parámetros con otras palabras (`bloc de notas` en minúsculas, que `open_app` acepta). Falta `check_rag` con él. |
| `phi4-mini` (3,8B) | 2,5 GB | MIT | Contexto de 128K. Español menos probado que Qwen. |
| `llama3.2:3b` | 2,0 GB | Llama 3.2 Community License | El más chico: más margen para el contexto en 4 GB. |

  Fuera: `gemma3:4b` (3,4 GB con visión, no deja sitio al contexto en 4 GB) y `qwen2.5:3b` (Qwen Research License, no comercial). Con 16384 de contexto, la caché del contexto se suma al tamaño: cabría entero solo con menos contexto para el IntentEngine, y cambiarlo pide confirmación.

**Ideas de OpenCode** ([sst/opencode](https://github.com/sst/opencode), MIT). Se toman ideas, no código. Crédito en el README.
- *Recorte de salidas de herramientas* (pequeña): una salida larga (sandbox, búsqueda de texto, lectura de carpetas) entra al prompt recortada, con un aviso que dice dónde está el resto. El texto completo va a un archivo de `data/`, que se borra a los 7 días.
- *Instrucciones por proyecto* (pequeña): OpenCode lee `AGENTS.md` de la carpeta del proyecto. En Asia sería un `ASIA.md` opcional en la raíz de cada fuente (proyecto o biblioteca), que se suma al prompt de las acciones sobre esa fuente. Pasa por la barrera de confidencialidad como contenido del proyecto.
- `/init`: el modelo propone un primer `ASIA.md` a partir de los archivos clave (cómo se prueba, convenciones). Nunca lo escribe sin confirmación.
- Permisos por herramienta (permitir, preguntar, denegar) en la configuración. Asia ya pide confirmación para ejecutar y para aplicar cambios: sería generalizar esa tabla.
- Compactación de la sesión: cuando el historial no cabe en el contexto, resumir los turnos viejos en vez de solo descartarlos. Hoy se descartan, con presupuesto de tokens.
- Diagnósticos tras editar: después de `generate_code` o `smart_refactor`, pasar un verificador estático (`py_compile` o `ruff`, si está instalado) y mostrar los errores con el cambio pendiente.
- Deshacer por instantáneas: guardar el estado de los archivos antes de aplicar un cambio, para un `/deshacer` de varios pasos.

**Especialistas internos** (no varios asistentes separados).
- Un orquestador manda cada mensaje a un especialista (prompt + modelo + herramientas), todos con la misma memoria, biblioteca de conocimiento y barrera de confidencialidad. `models_by_domain` es la primera versión.
- Verificación cruzada (uno genera, otro revisa) solo en tareas importantes, porque duplica el tiempo.
- Con el servidor (L), los especialistas podrían ser servicios separados en la red.

**Control y estimación.**
- Estimar el ruido de fondo del micrófono y ajustar el umbral del VAD (ampliar `/calibrar voz` para que sea automático).
- Control automático de ganancia del micrófono para la palabra de activación a distancia (2.0, cuando haya un micrófono externo). En 1.0, J3 se prueba con el micrófono de la laptop a distancia corta.
- Filtro de Kalman o bayesiano para el estado emocional en la fase de afecto, para que un solo mensaje no cambie la estimación.
- Regla: no usar un controlador donde una regla simple basta.

**Asia → ROS 2 → Bolitabot.** Control jerárquico: Asia entiende la orden y publica objetivos de alto nivel en un tópico de ROS 2; el controlador del robot (punto desplazado, PID) cierra el lazo en el dispositivo. El LLM nunca va dentro del lazo de control.

**Voz propia.** Fine-tuning de Piper en Colab a partir de una voz en español; el `.onnx` y su `.onnx.json` se dejan en `data/voices/` y se elige con `voice.tts_voice`, sin cambiar código.
- Permiso: la voz es de una persona que dio permiso; audios y modelo son solo de uso privado y se borran si lo pide.
- Preparar los audios: juntar todos, separar por origen, limpiar (Demucs, DeepFilterNet con moderación), cortar y transcribir con Whisper.
- Con 15–30 min limpios, fine-tuning directo de Piper en Colab; con menos, generar frases sintéticas con XTTS-v2 y entrenar Piper con ellas.
- La voz base del fine-tuning debe coincidir en género y acento con la final.
- TTS expresivo: evaluar uno con control de emoción o de estilo que, conectado al núcleo afectivo (`core/afecto`), ajuste la velocidad, las pausas y la energía según el estado: más calmado ante el estrés, más animado ante el entusiasmo. Medir si cabe junto a qwen3 en la GPU, frente a Piper (que va en CPU).
- Opcional: generar una sola vez sonidos cortos propios (activación de J3, aviso) y guardarlos como archivos.

Dataset de la voz propia (2026-11-05), fuera del repositorio (nada de audio, texto ni nombres en el repo):
- Fuente: 19 notas de voz de WhatsApp (`separar_audios_voz.py`, `a744bfb7`); 39,9 min de voz neta (`inventario_voz.py`, `3a45f10b`). 17 de los 19 traen picos por encima de 0 dBFS.
- Frases (`preparar_voz.py`, `09b497ee`): Silero VAD de faster-whisper (silencios de 0,3 s, margen de 0,15 s), unidas o partidas a 2–15 s; WAV mono de 16 bits a 48 kHz, formato LJSpeech. 750 frases (52,7 min), 336 aceptadas (24,0 min); 414 a revisar, casi todas por avg_logprob < −0,6 (391) y 66 por saturación. Transcripción con Whisper small en CPU int8: 40,7 min. Incluso las aceptadas tienen errores de transcripción: hay que escucharlas todas.
- Segunda transcripción con large-v3-turbo (`transcribir_turbo.py`, `86d8346f`; modelo descargado a `data/models/faster-whisper-large-v3-turbo`, 1,62 GB, de `dropbox-dash/faster-whisper-large-v3-turbo` en Hugging Face, el antiguo `mobiuslabsgmbh`, sha256 comprobado): en CPU int8, a 2,6× la duración del audio (se detiene sola si pasa de 2×; `--sin-tope`, `a0847c7`, la corre entera). 139,8 min para las 750 frases. Coinciden con small (sin mayúsculas, acentos ni puntuación) 147 de 750. Pasan los umbrales con turbo 592 frases (41,4 min), frente a 336 con small; avg_logprob < −0,6 baja de 391 a 102. Pasan con turbo y además coinciden con small: 126 (7,6 min).
- Página de revisión (`pagina_revision.py`, `33804126`): `revisar.html` junto al dataset, un solo archivo que abre con file://. Por frase, el audio, los motivos, small y turbo con las diferencias marcadas y el texto editable; Aceptar, Descartar y Saltar (espacio, Enter, D, flechas). Primero las dudosas, luego las aceptadas y al final las peores; filtros, contador, avance en el navegador y "Exportar" (metadata.csv y revision.json). Regla: lo que se oye, con los números en letra.
- Pendiente: elegir 16 o 22 kHz para el entrenamiento, y si los audios de ella se suben a Colab para el fine-tuning.

**SQLite como almacenamiento** (Asia 2.0), por partes.
- Historial completo de sesiones con búsqueda ("¿qué hablamos del PID la semana pasada?"). Base para R y para la fase de afecto.
- Memoria con fecha, origen y etiqueta de confidencialidad por entrada, para poder exportar lo inofensivo y retener lo sensible. Resuelve que hoy `memory.json` no tenga etiquetas por entrada. Hacerlo antes de la fase de afecto.
- Pendientes, bitácora y tiempos: migrarlos solo cuando se toquen por otro motivo.
- Se quedan en JSON: `settings.json`, `defaults.json` y `apps.json`, pequeños y editables a mano. Los vectores siguen en ChromaDB.
- Comandos para exportar y ver los datos, para no perder la comodidad de leer un JSON.
- `sqlite3` de Python, sin instalar nada, con transacciones para los hilos en segundo plano.

**Afecto y cognición social** (fase de afecto).

**Versión 0 hecha (2026-11-04),** sin dataset del usuario y apagada por defecto (`afecto.activo` en `defaults.json`; `/afecto on` la enciende para la sesión). Commit `b29373c5`.
- `core/afecto/`, módulo sustituible (interfaz `AffectCore`: `observe`, `instruction`, `correct`, `state`, `clear`; datos en JSON, `data/afecto/estado.json`).
- Estado: valencia y activación de -1 a 1, con confianza, etiqueta y fecha. Cada mensaje del chat se estima con qwen3 (dominio `general`, prompt corto y fijo, JSON con etiqueta y evaluación: importancia, bloqueo, control, urgencia, con confianza). Se suaviza con el estado anterior, pesado por la confianza, que se desvanece a la mitad cada `afecto.vida_media_horas` (3).
- Política: desagradable y agitado → breve, con calma, validar primero, un solo paso concreto; desagradable y calmado → suave, sin presión, preguntar antes de proponer; agradable y agitado → acompañar la energía; agradable y calmado o neutral → el tono de siempre; con señal desagradable y confianza por debajo de 0,4 → preguntar si quiere desahogarse o resolverlo. Va como una instrucción breve al final del mensaje del chat, solo hacia el modelo local.
- Controles: `/estado` (la hipótesis, visible), la corrección del usuario ("no, solo estoy concentrado", que reemplaza la estimación con confianza 0,9), `/afecto on|off` y `/afecto borrar`. Con el afecto activo el turno lleva la etiqueta "emocional": nunca sale, ni la estimación ni la respuesta, aunque el proveedor por defecto sea externo.
- `test/manual/check_afecto.py`: 24 mensajes inventados con su zona (6 por zona) y 4 neutros, cada uno sin el estado anterior, con seed y temperatura 0.

| Zona esperada | Aciertos | Fallos |
|---|---|---|
| Desagradable y agitado | 6/6 | — |
| Desagradable y calmado | 5/6 | "Me rechazaron la beca. Ya no sé qué hacer." → agitado (activación +0,3) |
| Agradable y agitado | 6/6 | — |
| Agradable y calmado | 2/6 | 4 → agitado: qwen3 da activación +0,3 a +0,5 a "tranquilo", "a gusto", "descansar", "sin prisas" |
| Neutral | 4/4 | — |
| Total | 23/28 | |

- Tiempo añadido por mensaje: 1,5 s de mediana con qwen3 cargado; 12,3 s el primero, con la carga.
- Ajuste (2026-11-04, noche), solo con un conjunto de calibración aparte (`check_afecto --calibracion`, 20 mensajes nuevos, 8 de agradable y calmado): definiciones de valencia y activación por separado en el prompt, con ejemplos de calma ("tranquilo", "a gusto", "relajado", "en paz", "sin prisa" = activación baja), y el umbral de activación de 0,2 a 0,3 (de 0,25 a 0,4 dan lo mismo en la calibración). Calibración: 13/20 → 16/20 con el prompt → 19/20 con el umbral.

  | `check_afecto` (sus 28 mensajes, sin tocar) | Antes | Después |
  |---|---|---|
  | Desagradable y agitado | 6/6 | 4/6 ("estoy furioso" con valencia +0,8; "muy nervioso" con 0) |
  | Desagradable y calmado | 5/6 | 5/6 |
  | Agradable y agitado | 6/6 | 6/6 |
  | Agradable y calmado | 2/6 | 5/6 |
  | Neutral | 4/4 | 4/4 |
  | Total | 23/28 | 24/28 |

  Después (`6f9525fc`): el prompt dice que furioso, enojado, nervioso y ansioso son de valencia desagradable. Calibración 19/20 (ahora "me tiemblan las manos" bien; falla "extraño a mi abuela", activación +0,3). `check_afecto`: 24/28 → 26/28, con desagradable y agitado de vuelta a 6/6, agradable y calmado 5/6 y desagradable y calmado 5/6 ("me rechazaron la beca" sigue en agitado).
- Con el 7B: `check_afecto --dominio code` da 28/28, pero 8,1 s de mediana por mensaje (22,1 s el primero), frente a 1,5 s con qwen3. Por eso (`60f2fb5a`) solo la charla (qwen3) estima; cuando responde el 7B (código) u otro modelo, el tono sale del último estado con su desvanecimiento (`AffectCore.recent`), sin llamar al modelo. `/buscar` y las revisiones no pasan por el chat: no estiman.
- Límites de la versión 0:
  - Agradable y calmado se confundía con agitado: ajustado con el conjunto de calibración (2/6 → 5/6); desagradable y agitado, que bajó, volvió a 6/6 con la aclaración de la valencia.
  - ~~Si el chat va con el 7B, la estimación con qwen3 cambia de modelo en cada mensaje.~~ Hecho: con el 7B no se estima, vale el último estado.
  - Un mensaje solo da poca información; el suavizado ayuda, pero no se midió en conversaciones.
  - Con el afecto activo, el chat siempre responde en local.
- Fuentes: Russell (1980), "A circumplex model of affect"; Mehrabian y Russell (1974), el modelo PAD; Lazarus (1991), *Emotion and Adaptation*; Scherer (2001), la evaluación por componentes (*appraisal*); Barrett (2017), *La emoción construida*; Hill, *Helping Skills* (explorar, comprender, actuar); Picard (1997), *Affective Computing*.
- Escucha y empatía, el objetivo central:
  - Detectar si el usuario quiere desahogarse o resolver algo, o preguntárselo.
  - Escucha activa: reflejar, preguntar lo justo, sin listas ni consejos genéricos.
  - Continuidad opcional (la activa el usuario): recordar lo compartido, en local, y retomarlo con naturalidad.
  - Tono ajustado con la guía destilada y el simulador de respuestas.
  - Honestidad: desacuerdo con tacto, sin adulación.
  - Sugerir hablar con alguien de confianza o con un profesional solo ante malestar fuerte o sostenido, sin dejar de acompañar; nunca como respuesta por defecto.
- Biblioteca de casos del usuario: situación → cómo la leyó → opciones → tono elegido y por qué → resultado. Anonimizar a terceros.
- Perfil de principios sacado de los casos, revisable por el usuario.
- Control de tono: elegir entre variantes; más adelante, DPO o LoRA.
- Evaluación con casos apartados que el sistema no vio.
- Reglas: todo local con la etiqueta "emocional"; sin adulación; no es terapeuta; el usuario puede ver, corregir y borrar lo que Asia cree de su estado; lo que simula "pensamiento" se documenta como simulación.
- Guía destilada: un proveedor (el maestro) genera conocimiento general sobre emociones, tono y mediación, y casos de práctica inventados, en `data/afecto/guia.md`, que Asia lee. El maestro también evalúa a Asia con escenarios inventados y añade a la guía lo aprendido. Por defecto, los datos emocionales del usuario no salen.
- Etapa de entrenamiento con proveedor (opcional): se activa a propósito, con fecha de inicio y de fin; al terminar se apaga sola y la etiqueta "emocional" vuelve a ser nunca exportable.
  - Envíos por tandas, con vista previa y confirmación del usuario. Se anonimiza a terceros y se quitan los datos identificables.
  - Solo proveedores de pago por API que no entrenen con los datos. Bitácora de cada envío.
  - Lo que devuelve el proveedor (patrones, guía de tono, casos de evaluación) se guarda en local; al terminar, opción de borrar las copias exportadas. Después, Asia aplica lo aprendido solo en local.
- Simulador de respuestas: dado un escenario, Asia genera 2–4 respuestas con tonos distintos y, para cada una, una estimación de cómo podría sentirse el usuario; el usuario elige y corrige. Las elecciones se guardan para mejorar la guía y, más adelante, para DPO o LoRA. Solo texto, sin acciones, marcado como simulación.
- Todo lo que Asia guarde sobre el usuario son hipótesis visibles, corregibles y borrables.
- Base científica del afecto (posible colaboración con una especialista en neurociencia):
  - Valencia y activación (modelo circunflejo, PAD); evaluación de situaciones (*appraisal*: Lazarus, Scherer); emoción construida (Barrett).
  - Política de respuesta según Clara Hill: explorar, comprender, actuar.
  - Guía de anotación del dataset y diseño del registro diario; revisión ética; posible proyecto académico.
  - Lecturas: Picard, *Affective Computing*; Barrett, *La emoción construida*; Butlin et al. (2023), sobre la conciencia en IA.
- Dataset emocional y aprendizaje iterativo:
  - Dataset local protegido, en `data/afecto/dataset/`.
  - Etiquetado inicial por el proveedor solo durante la etapa de entrenamiento; esas etiquetas son un punto de partida, no la verdad.
  - Un conjunto "oro" verificado por el usuario y un conjunto apartado solo para medir.
  - Modelos pequeños propios (clasificador sobre embeddings, patrones en el tiempo, agrupamiento), reentrenables en local.
  - Aprendizaje activo: preguntar solo por los casos dudosos. Cada reentrenamiento se mide contra el apartado y se descarta si no mejora. Nunca se reentrena solo con etiquetas propias.
  - Los patrones son hipótesis con el número de casos que los apoyan; los preocupantes se tratan con cuidado, sugiriendo hablarlo con alguien.
- Núcleo afectivo como módulo sustituible: interfaz clara y datos en formatos abiertos. Regla: cualquier paso hacia autonomía o identidad propia requiere revisión ética, mantiene el control humano y siempre se puede pausar. Hoy, todo lo emocional de Asia es una simulación funcional, y se documenta como tal.

**Tareas grandes.**
- Bucle de agente: planear, dividir en tareas pequeñas, hacer una, verificar (pruebas, sandbox, simulación), corregir, siguiente. El plan se guarda en un archivo para retomarlo.
- Con el 7B: el usuario planea y Asia ejecuta y verifica cada paso.
- Modo híbrido: un modelo externo planea (con autorización o en modo abierto) y el local ejecuta los pasos simples.
- Con más VRAM (14–32B), planear en local. Medir con la evaluación de "Cambio de modelo seguro" antes de confiarle planes largos.
- El usuario sigue decidiendo el diseño; puntos de confirmación antes de cambios grandes.
- **M modo maratón (Asia 2.0):** tareas largas divididas en pasos chicos dentro de un sandbox con `PLAN.md` y `NOTAS.md`. En cada paso: tests y commit; si falla, se revierte. `PLAN.md` se actualiza en cada paso y va en el mismo commit que el código (punto de guardado). Escalera de ayuda: reintentar 3 veces → buscar en la biblioteca/Wikipedia → dividir la tarea → modelo fuerte (con permiso) → parar con un reporte. El modelo fuerte diseña y revisa; el local construye. Al terminar, borra las notas y deja un resumen de ~20 líneas en la biblioteca de lecciones. "Hasta dónde llegó" sirve como métrica para `check_m`.

**MCP** (implementación natural de la fase N).
- Asia como cliente MCP: conectar servidores existentes (archivos, GitHub, calendario) en lugar de programar cada integración.
- Lista de servidores permitidos; nada se conecta solo.
- Niveles de permiso por herramienta: leer libre; escribir, enviar o borrar siempre con confirmación mostrando qué va a hacer.
- Lo que devuelve una herramienta es dato, nunca instrucción, con su propia etiqueta en el modo confidencial (protección contra inyección de instrucciones desde páginas, correos o issues).
- Bitácora de cada llamada a herramientas.
- Empezar solo con lectura y abrir escritura poco a poco.
- Asia como servidor MCP: exponer sus acciones locales a Claude u otro cliente, con la barrera de confidencialidad aplicada.
- Candidato: AutoCAD (Windows). Revisar si hay servidor MCP existente o construir uno con su API (COM, .NET o AutoLISP). Reglas: trabajar siempre sobre una copia del dibujo, confirmar cada cambio y empezar por lectura (capas, bloques, medidas).

**Bots personalizados** (Asia 2.0, después de M y N).
- Un bot es una ficha en `data/bots/`: nombre, objetivo, instrucciones, modelo, herramientas permitidas (acciones de Asia y servidores MCP), permisos propios, activación (manual, programada o por evento), memoria y bitácora propias.
- Flujo: el usuario describe la necesidad, Asia redacta la ficha y la muestra, y el usuario la revisa y la confirma. La ficha dura hasta que se borre. Comandos: `/bots`, `/bot <nombre>`, `/bot pausar` y `/bot borrar`.
- Nivel 1 (primero): bots que solo combinan herramientas que ya existen. Nivel 2 (después): bots que necesitan una herramienta nueva; su código pasa por el sandbox, el chequeo de imports, las pruebas y la revisión del usuario.
- Reglas: mínimo privilegio. Un bot no amplía sus permisos ni crea otros bots sin aprobación. Sin nadie presente, lo que preguntaría se niega. Escribir, enviar o borrar, siempre con confirmación. Bitácora de todo. Modo confidencial y guardián en los envíos externos.
- Depende de: el motor de permisos, el agente de varios pasos (M), MCP (N) y la regla de tareas sin nadie presente.
- Acceso a servicios externos:
  - Las cuentas las crea el usuario; Asia no registra cuentas ni resuelve CAPTCHA ni verificaciones.
  - Credenciales limitadas (tokens o claves por proyecto), generadas por el usuario y guardadas en el Administrador de credenciales de Windows (`keyring`); nunca en archivos del repo, prompts ni bitácoras.
  - Una credencial por bot y por servicio, con mínimo privilegio, y la lista de dominios permitidos en la ficha del bot.
  - Se usa la API, la CLI o el servidor MCP oficial del servicio (por ejemplo, Supabase).
  - Confirmación para las acciones con costo o difíciles de deshacer.
  - Un comando para listar y revocar las credenciales de cada bot.

**Biblioteca de lecciones** (sandbox y código).
- Cada fallo resuelto en el sandbox o en las pruebas deja una lección en `data/lecciones/` (qué falló, por qué y cómo se arregló), que Asia lee antes de generar código parecido.
- La escribe el modelo local, como reflexión sobre el fallo y su arreglo. Un proveedor puede mejorarla solo con errores resumidos, sin código del usuario, o con documentación pública.
- Va con "Generación de código con verificación": las lecciones son el recuerdo del ciclo generar → ejecutar → verificar → reparar.

### Servidor y acceso remoto, siempre disponible (fase L)

Va después de los extras.
- Medir el uso real de RAM/VRAM antes de comprar el Jetson Orin Nano Super (8 GB de RAM soldada).
- El Jetson Orin Nano Super tiene 8 GB compartidos entre CPU y GPU: sirve para estar siempre encendido y para lo privado, no para modelos de 14B o más. La calidad en lo público vendrá de los proveedores; la de lo privado, de mejores modelos pequeños con el tiempo.
- Portar a ARM64 y revisar requisitos del Jetson.
- Tailscale para acceso remoto, con modo reducido en conexiones lentas.
- Respaldos de `memory/memory.json`, `memory/projects/`, `data/chroma/` y `data/reflexion/`.

### Posibles pendientes sin fecha

- Monólogo interno y reflexión nocturna (continuación de R, en 2.0).
- Casco o dispositivo ponible con Asia por Tailscale.

### Orden de trabajo

**Meta Asia 1.0 (objetivo: diciembre de 2026):**

1. Voz completa: J2 (hecho) y J3.
2. Reflexión y proactividad (R), solo dentro de la sesión: hecho.
3. Ejecutable nativo (I): hecho (`jarvis.bat` queda como respaldo por un tiempo).
4. Biblioteca de conocimiento offline (H).

### Criterios de cierre de 1.0

Asia 1.0 se cierra cuando se cumplen todos, medidos en el commit final con la configuración real, un modelo a la vez y Asia sin otras cargas. ✅ cumplido con lo medido hasta hoy; ⏳ falta medir o falta llegar.

| Área | Criterio | Estado (2026-11-11) |
|---|---|---|
| J3, aciertos | "Oye Asia" con la voz del usuario y el micrófono de la laptop, a distancia corta: `check_wake --modelo oye_asia_vX --aciertos 20` ≥ 17/20 al umbral elegido | ⏳ Sin medir con "Oye Asia". Referencia: "Hey Jarvis" 11/20 a 0,5 (prueba 3). v0.1 en Colab: 24 % de los positivos de prueba (con ruido y eco) |
| J3, falsas | `check_wake --falsas 30` con el mismo umbral: ≤ 0,5 por hora, con habla y ruido normales del cuarto | ⏳ Sin medir con el micrófono. v0.1 en la validación de Colab (5,3 h): 4,5/h a 0,5, 0,75/h a 0,7 y 0/h a 0,9 |
| J3, umbral | `voice.wake_threshold` elegido con las dos mediciones de arriba y escrito en `config/defaults.json` | ⏳ Herramienta lista: `comparar_wake --audios` elige el umbral (`docs/J3_V02.md`) |
| Voz, charla | Primer audio de la charla ≤ 6 s desde que termina la frase dicha (`--timing`, micrófono real) | ✅ 3,4–5,8 s (2026-11-04) |
| Voz, acciones | Primer audio de `explain_file` y `summarize_file` con voz ≤ 15 s | ✅ sin micrófono (`check_primer_audio`, 2026-11-10): 4,2 s y 5,0 s (antes 21,5 y 21,1 s); falta sumar la voz a texto (≤ 4 s) con el micrófono |
| Voz, tareas largas | Aviso fijo ≤ 1 s; primer audio de `review_file` ≤ 35 s y de `/buscar` p50 ≤ 45 s en 5 corridas (límites del 14-dic; antes 25 y 32), con la respuesta verificada (las demás acciones, ≤ 15 s) | ✅ aviso 0,0–0,3 s, `review_file` 22,7 s y `/buscar` 26,8 s (25,7–31,8; antes 41,2) (`check_primer_audio`, 2026-11-11) |
| Voz, "a fondo" | "explica/resume X a fondo" por voz: aviso ("Va, lo reviso a fondo, dame unos segundos.") ≤ 2 s y primera frase real ≤ 30 s. Es el costo de cargar el 7B (~10 s) y generar a ~9 t/s | ⬜ medir con el micrófono (2026-11-12: 22,1 s sin aviso) |
| Voz, entrada | Voz a texto ≤ 4 s por frase; sin voz detectada, "no te oí" (nunca una alucinación de Whisper) | ✅ 2,6–3,9 s (2026-11-04); "no te oí" con prueba (`c47603b5`) |
| Voz, interrupción | Enter y Ctrl+C cortan la lectura sin cerrar Asia | ✅ prueba con el micrófono (2026-11-04) |
| Pruebas | `pytest` completo en verde, con código 0 | ✅ 2091 pasadas, código 0 (2026-11-11) |
| Biblioteca | `check_rag` con código 0 en todos sus modos con `check_rag_base.json` y las trampas en 0 | ✅ 2026-11-11: todos con código 0; `--wikipedia 0` y `1`, 11/12 en dos corridas (palabras clave y pregunta unidas), trampas en 0. Ver `docs/CIERRE_1.0.md` |
| Intenciones | `check_intents` 44/44 | ✅ 49/49 (2026-11-11, con 5 casos de biblioteca) |
| Charla | `check_chat`: 0 atribuciones y 0 fugas | ✅ 21/21 correctas, 0 y 0 (2026-11-10) |
| Confidencialidad | `check_confidencial` 6/6 | ✅ 6/6 (2026-11-10) |
| Afecto | `check_afecto` ≥ 24/28 y la calibración ≥ 19/20 | ✅ 26/28 y 19/20 (2026-11-10) |
| Reflexión | `check_reflexion` sin fallos | ✅ sin fallos (2026-11-10) |
| Documentación | `docs/ARQUITECTURA.md` y `docs/DEMO.md` al día; README con la instalación | ✅ `docs/` (2026-11-05); el README, revisar al cerrar |

**Asia 2.0 (todo lo demás), en este orden:**

1. Estabilizar el modelo actual con uso real.
2. ~~Fase 4 (limpieza) y revisión sin síntesis.~~ Hecho (`254dc3cd`, `284c1bdc`).
3. Cambio entre modelos. ~~Ver y cambiar el modelo por comando, `--model`, `models_by_domain`.~~ Hecho (`1231b36b`, `fccf75bd`). Falta lo de "Qué falta" en "Multi-modelo según tipo de tarea".
4. Voz: J4 y voz propia. Deuda 1.1: `/buscar` con voz más cerca del piso de 26–27 s (26,8 s de mediana el 2026-11-11; opciones en `docs/CIERRE_1.0.md`, sección 4). ~~"busca en la biblioteca…" a `search_text`; nombres de archivo sueltos~~ Hecho (2026-11-11).
5. Avatar.
6. Extras (los bots personalizados, después de M y N; la biblioteca de lecciones, con la generación de código): guardián de envíos externos, modo sin rastro, perfiles aislados, Asia multiplataforma, imágenes en la terminal, cambio de modelo seguro, especialistas internos, control y estimación, Asia → ROS 2 → Bolitabot, SQLite como almacenamiento, afecto y cognición social, tareas grandes y MCP.
7. Jetson, servidor y uso remoto (siempre disponible).

**Núcleo de 2.0 (añadido el 2026-11-11, después de "Proveedores: OpenRouter, control de gastos y créditos con avisos", que está en `docs/CONTEXTO.md`):**

- ⬜ **Explorador de modelos (automejora supervisada):** cada semana busca en Ollama y Hugging Face los mejores modelos generales que quepan en el hardware de cada usuario (p. ej. 4 GB en la laptop, ~8 GB en la Jetson Orin Nano Super). Pide permiso antes de descargar, compara con los `check_*` (intents, rag, timing, `check_m`) y propone el cambio solo si gana en calidad sin empeorar el tiempo. El usuario lo aprueba, con opción de volver atrás. Es lo que se usa para las tareas abiertas (charla, código, explicaciones).
- ⬜ **Especialistas destilados para las tareas internas cerradas:** intención, ruteo, extracción, verificación de citas y detección de lo confidencial o emocional. Son modelos de 0,5–1,5B entrenados con destilación + LoRA en Colab, con datos sintéticos variados (muchas formas de hablar, no solo las mías), para que sirvan a cualquier usuario. La personalización de cada usuario es un extra opcional y local. Primer experimento: IntentEngine, medido con `check_intents`.
- ⬜ **`check_m`:** banco de unas 20 tareas en tres modos (M local, M + OpenRouter, proveedor directo); mide éxito, tokens, USD, tiempo y el sobrecosto de Asia.

**Después de 2.0:**

- ⬜ **Satélites de voz:** la Jetson siempre prendida como cerebro; cada dispositivo corre un cliente ligero con su propio wake word y micrófono, manda el audio por la red local (no por SSH) y recibe la respuesta; un perfil de micrófono por dispositivo.

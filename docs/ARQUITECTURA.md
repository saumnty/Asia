# Arquitectura de Asia

Asia es un asistente de terminal que corre en la laptop con modelos locales de Ollama. Esta página cuenta, sin entrar en el código, por dónde pasa un mensaje, cómo funciona la voz, cómo busca en la biblioteca y dónde guarda cada cosa.

## El camino de un mensaje

```mermaid
flowchart TD
    U["Tú: tecleas o hablas"] --> L["launcher.py<br/>prompt, adjuntos @ruta, Ctrl+C"]
    V["Voz: palabra de activación,<br/>VAD y Whisper"] --> L
    L --> A{"Atajos sin modelo<br/>comandos /, abre X, confirmar,<br/>charla clara, hechos recientes"}
    A -- "sí" --> B
    A -- "no" --> I["IntentEngine<br/>qwen3 4B elige la acción<br/>y sus parámetros"]
    I --> B["Brain.process<br/>HANDLERS: acción → método"]
    B --> AC["Acciones (core/actions)<br/>leer, explicar, revisar, generar código,<br/>memoria, /buscar, apps…"]
    B -- "chat" --> R
    AC --> T["Herramientas (tools/)<br/>archivos, apps, sandbox, RAG"]
    AC --> R["ProviderRouter"]
    R --> C{"Barrera de confidencialidad<br/>¿el contenido es local?"}
    C -- "local o modo local" --> O["Ollama en esta máquina<br/>qwen3 4B (charla) · qwen2.5-coder 7B (código, /buscar)"]
    C -- "solo lo exportable y autorizado" --> G["Proveedor externo (Gemini)"]
    O --> P["Respuesta: en pantalla<br/>y, con voz, leída frase por frase"]
    G --> P
```

1. **launcher.py** recibe lo que escribes (o lo que dijiste, ya pasado a texto), resuelve `@ruta` y los adjuntos, y muestra la respuesta a medida que llega. Ctrl+C corta la respuesta o la lectura sin cerrar Asia.
2. **Atajos.** Muchas órdenes no necesitan un modelo: los comandos con `/`, "abre X", "confirmar cambio", el saludo y la charla clara, las preguntas por la sesión anterior o un hecho posterior a lo que sabe el modelo (ofrece buscarlo en Wikipedia). Ahorran los segundos del IntentEngine.
3. **IntentEngine.** Si ningún atajo aplica, un modelo pequeño (qwen3 4B) decide qué acción es ("explicar archivo", "buscar en la documentación", "chat"…) y extrae sus parámetros. Las rutas que se inventa se descartan.
4. **Brain** tiene una tabla, `HANDLERS`, de acción a método. Cada familia vive en `core/actions/`: exploración, revisión, código, memoria, sandbox, voz, biblioteca, afecto. Si la acción es "chat", va directo a la conversación.
5. **Las acciones** usan herramientas (`tools/`): leer archivos, abrir apps, proponer un cambio que solo se aplica tras "confirmar cambio", correr código en un sandbox, buscar en la biblioteca.
6. **ProviderRouter** arma el prompt y elige el modelo según el dominio: código y búsquedas con qwen2.5-coder 7B, charla con qwen3 4B, matemáticas con razonamiento.
7. **La barrera de confidencialidad.** Cada trozo del prompt lleva su procedencia: lo que tecleaste, la memoria, un archivo, un adjunto, la biblioteca, un proyecto. Hacia un proveedor externo solo sale lo exportable. Lo local se queda, salvo una autorización de una sola vez, y lo "emocional" no sale nunca. Hay un filtro de secretos, y una bitácora de envíos que no guarda el texto. En modo local no sale nada.

## Voz

- **Escuchar.** Con `/voz`, un Enter en una línea vacía abre el micrófono. Silero VAD decide, tramo a tramo, cuándo empieza y termina la frase. Whisper `small`, en la CPU, la pasa a texto con el vocabulario de Asia como pista ("bloc de notas", "ROADMAP"…). Si no hubo voz, o si Whisper "oye" sus frases típicas del silencio, responde "no te oí".
- **Palabra de activación.** Con `/escucha`, openWakeWord escucha en segundo plano. Al oír la palabra suelta el micrófono para Whisper. Por ahora usa "Hey Jarvis" y está en pruebas "Oye Asia", entrenada en Colab.
- **Hablar.** Piper lee la respuesta frase por frase mientras se escribe: la primera frase suena en unos segundos. No lee código, tablas ni rutas. Enter o Ctrl+C cortan la lectura. Con voz, las respuestas son cortas, y "a fondo" pide la versión larga: la hace el 7B, que tarda en cargar (~10 s) y genera a ~9 t/s, así que Asia dice primero "Va, lo reviso a fondo, dame unos segundos." y la primera frase real llega en ≤ 30 s. Es el costo de usar el modelo más grande, no un error. Al terminar de escribir, el 7B se descarga y qwen3 se recarga en segundo plano mientras Piper sigue leyendo (nunca hay dos cargados); si el siguiente mensaje llega antes, espera lo que falte.

## Biblioteca (RAG)

- **Fuentes.** Proyectos propios, documentación técnica y archivos `.zim` sin conexión (Wikipedia y sitios de Stack Exchange), dadas de alta con `/indexar` y listadas con `/fuentes`. Se excluyen secretos, binarios, archivos grandes y lo que diga el `.gitignore`.
- **Buscar.** `/buscar` combina embeddings (`nomic-embed-text` en ChromaDB) y palabras; en los `.zim` busca el artículo o el hilo.
- **Citas verificadas.** El modelo primero copia las líneas que responden, o dice NINGUNA. El código comprueba que esas líneas existen en la fuente y solo entonces se redacta la respuesta, con las líneas verificadas debajo. Si nada se verifica, dice "no lo encontré" en vez de inventar.

## Dónde vive cada dato

| Qué | Dónde | ¿En git? |
|---|---|---|
| Configuración por defecto | `config/defaults.json` | sí |
| Tus ajustes (proveedor, voz, proyecto activo) | `config/settings.json` | no |
| Apps conocidas / aprendidas del menú Inicio | `config/apps.json` / `config/apps_learned.json` | sí / no |
| Memoria personal y resúmenes de proyectos | `memory/memory.json`, `memory/projects/` | no |
| Cambio y ejecución pendientes de confirmar | `memory/pending_change.json`, `memory/pending_run.json` | no |
| Índice de la biblioteca y sus fuentes | `data/chroma/`, `data/biblioteca/` | no |
| Wikipedia y Stack Exchange sin conexión, caché | `data/zim/`, `data/wikipedia/` | no |
| Modelos de voz (Whisper, openWakeWord) y voces de Piper | `data/models/`, `data/voices/` | no |
| Resumen de la última sesión y pendientes | `data/reflexion/` | no |
| Grabaciones para entrenar la palabra | `data/wake/` | no |
| Bitácora de envíos externos (sin el texto) | `logs/external_audit.jsonl` | no |
| 2.0: permisos, deshacer, planes de M, programados, conocimiento | `logs/permisos.jsonl`, `data/deshacer/`, `data/m/`, `data/programacion/`, `data/conocimiento/`, `data/aprendizaje/` | no |
| 2.0: sandbox de M y sesión del delegado | `%LOCALAPPDATA%\Asia\` | fuera del repo |

Todo lo personal se queda en la máquina; lo que está en git es código, configuración por defecto y pruebas. Las pruebas (`pytest`) usan carpetas temporales, y las mediciones con modelos reales están en `test/manual/check_*.py`.

## Asia 2.0 (en `main`, detrás de `asia_2_0`, apagado)

El flag apagado deja 1.0 como estaba para casi todo. Las excepciones son protecciones que valen siempre: el puente de permisos (anota en la bitácora y aplica las políticas fijas), las rutas protegidas, las preguntas antes de crear archivos que se ejecutan solos y el no tomar programas de la carpeta actual.

Con el flag, Brain usa un motor por sesión: una pregunta del motor queda pendiente y se responde en el mensaje siguiente, por texto o voz (`core/permissions/sesion.py`). Los comandos de 2.0 solo existen con el flag (`COMMANDS_2_0` en `core/commands.py`). Instalación en [INSTALAR_2.0.md](INSTALAR_2.0.md).

```mermaid
flowchart LR
    X["Asia, M, delegado, MCP,<br/>web, laboratorio"] -->|"Request(herramienta, acción, objetivo, etiquetas)"| E{"Motor de permisos<br/>core/permissions"}
    E -- "libre" --> H["Se hace"]
    E -- "preguntar" --> Q["«¿…? Sí o no»<br/>(solo tu voz o texto)"]
    E -- "prohibido" --> N["Se niega"]
    E --> B["logs/permisos.jsonl<br/>(sin contenido, enlazada por sha256<br/>con external_audit.jsonl)"]
    H --> D["data/deshacer/<br/>/deshacer, «deshaz eso»"]
    H --> G["Libro de gastos<br/>core/gastos (topes día/mes)"]
```

| Pieza | Dónde | Qué hace |
|---|---|---|
| Motor de permisos | `core/permissions/` | Niveles leer, escribir, ejecutar, red y dinero. Gana prohibido sobre preguntar y preguntar sobre libre. Lo protegido no lo abre ninguna regla. En modo local, nada de red. Sin nadie presente, lo que preguntaría se niega. Bitácora y deshacer. |
| Puente 1.0 → motor | `core/permissions/puente.py` | Las confirmaciones de 1.0 ("confirmar cambio", "¿Borro…?", "¿Abro…?", envío externo) pasan por las políticas fijas y quedan en la bitácora, sin cambiar lo que ves |
| Procedencia | `core/provenance.py` | Etiquetas nuevas `web` y `herramienta`. `como_dato` delimita lo que llega de fuera como dato, nunca como instrucción |
| Comandos | `tools/run_command.py` | Sin shell, con entorno sin claves, timeout que mata el árbol y salida recortada y filtrada (el resto, en `data/comandos/`). Libres: pytest, ruff check, py_compile y mypy dentro del proyecto. `pip install` pregunta siempre. **En Windows no aísla archivos ni red.** |
| Gastos y proveedores | `core/gastos/`, `providers/capa.py`, `providers/openrouter_provider.py` | Topes por día, por mes y de búsquedas, con aviso al 80 %. Sin presupuesto, se niega. OpenRouter pasa por el motor, el filtro de secretos, la bitácora y el libro. |
| Agente M | `core/maraton/` | `/m plan` propone los pasos (`data/m/<id>/plan.json`). `/m hacer` trabaja en un sandbox fuera del repo, pregunta antes de cada pytest y deja un parche que no aplica. Los archivos son datos. |
| Delegación | `core/delegar.py`, `core/delegar_hook.py` | Rama propia, entorno sin claves, sesión propia del delegado, una delegación a la vez y hook PreToolUse que niega y registra. Claude Code cuenta como envío externo. |
| MCP | `core/mcp/` | Cliente propio; solo los servidores de la lista (vacía por defecto). Leer es libre; escribir pregunta. Lo que vuelve es `herramienta`. |
| Web y aprendizaje | `core/web/`, `core/aprendizaje/` | Wikipedia, Brave y SearXNG sin Google, detrás del motor y del libro. Barrera de la consulta y verificación con citas literales y varias fuentes. Lo aprendido va a `data/aprendizaje/conocimiento.db`, aparte de la biblioteca. Diseño en `docs/DISENO_APRENDIZAJE.md`. |
| Laboratorio | `core/laboratorio/` | ruff, bandit, pip-audit, mypy, detect-secrets/gitleaks, yamllint, hadolint y hypothesis. Lo que no está instalado se salta. El reporte va a `docs/laboratorio/` y nunca incluye el valor de un secreto. |

## Asia 2.x (detrás de `asia_2_x`, apagado)

Módulos en `core/x2/`; sus comandos entran por `core/x2/cableado.py` y solo existen con el flag. Casi todo está probado
con datos simulados y sin usar a mano.

| Pieza | Dónde | Estado |
|---|---|---|
| Skills, CLIs, ingeniería inversa | `skills.py`, `cli_anything.py`, `auditoria_cli.py`, `reversa.py` | auditan y preguntan; sin sandbox real no ejecutan nada |
| Vigía de repos | `vigia.py`, `git_real.py`, `copia_archivo.py` | git real con topes, probado sin red |
| Búsqueda | `busqueda_web.py`, `hibrido.py`, `obscura.py`, `proxy_obscura.py` | corroboración; Obscura sin conectar |
| Duet (`/avisos`) | `avisos.py`, `avisos_correo.py` | sin SearXNG ni Gmail |
| Imágenes (`/imagen`) | `imagen.py` | solo Pillow; escribe copias en `data/imagenes/` |
| Texto en vivo | `core/voice/vivo.py` | simulado, sin enganchar al launcher |
| Dispositivos (`/dispositivos`) | `dispositivos.py` | solo datos grabados, sin sockets; autorizados en `%LOCALAPPDATA%\Asia\` |
| Programados de acción | `programados_accion.py` | `!nota` y `!pendientes`; el tick, solo por el motor y con un sí previo |
| Escritores | `escritores.py` | texto, JSON, CSV y DXF mínimo; sin comando; no pisan sin sha256 y confirmación |
| Debate de perspectivas | `debate.py` | simulado, sin comando ([2x_DISENO.md](planes/2x_DISENO.md), 16) |
| Servidor O1 y voz sin manos | `servidor.py`, `voz_manos.py` | módulos sin comando |

Shannon (pentester de apps web, AGPL-3.0) **no forma parte de Asia**: mirror de solo lectura fuera del repo, sin
ejecutar ([SHANNON_NOTA.md](planes/SHANNON_NOTA.md)). Diseños sin código en [2x_DISENO.md](planes/2x_DISENO.md).

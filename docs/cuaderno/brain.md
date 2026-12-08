# Cuaderno: Brain, quién decide qué hace cada mensaje

> **Borrador, se revisa tras v2.0.** Describe el código del 8-dic. Si no coincide, manda el código.

## Qué hace

Brain recibe lo que escribiste (o dijiste) y devuelve una de dos cosas:

- **un texto**: ya se atendió (una acción, un comando, una pregunta de confirmación);
- **`None`**: es charla; quien llamó se lo pasa al modelo (`provider_router.chat`).

No habla con el modelo de charla ni imprime nada: decide.

```
        tu mensaje
            │
   launcher.py / ventana / voz
            │  Brain.process(texto)
            ▼
 ┌─ ¿había una pregunta pendiente? ──── sí ──► se contesta aquí
 │          │ no (o no era respuesta)
 │          ▼
 │  ¿comando "/" o frase fija? ──────── sí ──► handler
 │          │ no
 │          ▼
 │  ¿charla clara? ──────────────────── sí ──► None
 │          │ no
 │          ▼
 │  IntentEngine (modelo pequeño): {action, params}
 │          │
 │          ▼
 └─ HANDLERS[action] · tool directa · None
```

La idea que explica el orden: **de lo más seguro y barato a lo más caro y falible**. Primero tus respuestas, después el texto exacto, y solo al final un modelo adivina la intención.

## Archivo por archivo

| Archivo | Para qué |
|---|---|
| `core/brain.py` | La clase `Brain` y el orden de decisión |
| `core/actions/*.py` | Un grupo de acciones cada uno; `Brain` las hereda todas |
| `core/commands.py` | La lista de comandos `/` y su traducción |
| `core/fixed_intents.py`, `core/fast_chat.py` | Atajos sin modelo |
| `core/intent_engine.py` | El modelo que devuelve `{action, params}` |
| `core/file_lookup.py` | Encontrar «brain.py» aunque estés en otra carpeta |
| `core/pregunta_general.py` | Preguntas del mundo: «no lo sé, ¿lo busco?» |
| `core/x2/cableado.py` | Los comandos de 2.x, solo con `asia_2_x` |

## La clase (`brain.py`)

```python
class Brain(MemoryActions, ExploreActions, ..., Comandos2Actions):
    HANDLERS = {**MemoryActions.HANDLERS, **ExploreActions.HANDLERS, ...}
```

- Herencia múltiple como «piezas»: cada archivo de `core/actions/` aporta sus métodos y un diccionario `acción → nombre del método`.
- `HANDLERS` junta esos diccionarios. Añadir una acción es añadir una entrada allí, sin tocar `process`.

## Línea por línea

### `process` (la puerta)

| Código | Qué hace y por qué |
|---|---|
| `self.wait_for_restore()` | Si el 7B de «a fondo» todavía se está cambiando por el modelo de charla, espera: no deben convivir |
| `with request_sources(Fragment(USUARIO, text)):` | Abre el registro de procedencia. Todo lo que las acciones lean se anota ahí ([confidencial.md](confidencial.md)) |
| `answer = self.process_labeled(text)` | La decisión de verdad |
| `remember(text, answer, current_fragments())` | Si hubo una acción, el resultado entra al historial de la charla **con sus etiquetas**, para que «¿y eso?» se entienda |
| `self.last_action not in (None, "chat")` | `None` marca lo que no debe entrar al historial (comandos de sesión, preguntas de permiso) |

### `process_labeled`, parte 1: las preguntas pendientes

Siempre el mismo patrón:

```python
pending_app = app_tool.take_pending()        # se saca Y se borra
if pending_app:
    answer = app_confirmation(text, pending_app, app_tool)
    if answer:
        return answer                         # era la respuesta
                                              # si no, el mensaje sigue su camino
```

La pregunta se borra **antes** de mirar la respuesta. Así un «sí» solo puede contestar la pregunta del turno inmediatamente anterior.

| Orden | Pendiente | Pregunta que hizo |
|---|---|---|
| 1 | `pending_permiso` | La del motor de 2.0 |
| 2 | `pending_hide` | «¿Minimizo N ventanas?» |
| 3 | `app_tool.take_pending()` | «¿Abro Outlook?» |
| 4 | `pending_forget` | «¿Borro «color»?» |
| 5 | `pending_repropose` | «El archivo cambió, ¿vuelvo a proponer?» |
| 6 | `pending_file` | «Hay varios timing.py, ¿cuál?» |

`pending_web` y `offered_search` se atienden más abajo: antes tienen que pasar los comandos.

### Parte 2: comandos

| Código | Qué hace |
|---|---|
| `preloaded = early.take()` | Si mientras escribías empezó a cargarse el 7B, la intención irá con él |
| `if self.command_2_0(text):` | Los `/` de 2.0, solo con `asia_2_0` |
| `mejoras = flag_2x.activo(...)` | `asia_2_x`: ayuda nueva y `cableado.comando` |
| `slash = resolve_command(text)` | Traduce `/x` a una acción o a su frase fija |
| `if slash.unknown:` | Un comando mal escrito nunca llega al modelo |
| `slash.command.special` | Los que necesitan algo propio (opciones, ventana, ocultar) |
| `is_launcher_command(...)` | Lo que solo tiene sentido en modo interactivo se explica |
| `command = normalized_command(text)` | Minúsculas y sin puntuación, para comparar frases exactas |
| `puente.vetado("wikipedia", ...)` | Aunque digas «sí», una regla `prohibido` gana |
| `SHORTCUT_ACTIONS.get(command)` | «confirmar cambio» y familia: **texto exacto**, sin modelo. Una mala clasificación aplicaría un cambio por error |
| `RUN_CONFIRM_PHRASES` | Lo mismo para ejecutar en el sandbox |

Siguen, en este orden: modelo, deshacer y frases de 2.0, modo confidencial, voz, afecto y tiempos. Todos son texto fijo.

### Parte 3: atajos antes del modelo

| Código | Por qué va aquí |
|---|---|
| `is_time_question` | El modelo contestaba «no tengo acceso a la hora» |
| `library_search` | «busca en wikipedia qué es…» se confundía con charla |
| `asks_recent_fact` | Un hecho posterior a lo que sabe el modelo no se contesta de memoria |
| `asks_whole_memory`, `asks_previous_session` | Se responden con el archivo, no con el modelo |
| `is_clear_chat` → `None` | Saludos y «qué es X»: ahorra ~20 s del IntentEngine |
| `fixed_intent(text)` | Órdenes inequívocas («abre X») |

### Parte 4: el modelo propone, el código decide

```python
intent = self.intent_engine.detect(text)
action, params = intent.get("action"), intent.get("params")
```

Después, cuatro correcciones a lo que dijo el modelo:

1. `recall` solo si el texto de verdad pregunta por tu memoria (`is_recall`).
2. `params` que no sea un diccionario se descarta.
3. `drop_invented_paths`: **una ruta solo vale si sale de tu mensaje**. El modelo inventaba `path/to/your/file.py`.
4. `search_project_rag` para una pregunta del mundo se cambia por una oferta de buscar en internet.

Luego: `run_sandbox` aparte (sin archivo prueba el cambio pendiente), texto de varias líneas sin ruta es charla, y si faltaba el archivo se pide la ruta.

### `drop_invented_paths` y `path_in_text`

- `word(w)` busca `w` como palabra completa: `brain.py` no sale de `mybrain.py`.
- Vale la ruta entera, el nombre con extensión, o el nombre sin extensión **si el archivo existe** (si no, «ruta/al/archivo» pasaría con «explica este archivo»).
- Un archivo inventado se quita y marca `falta_archivo`; una carpeta inventada pasa a ser `.`.

### `run_file_action` (el reparto final)

| Código | Resultado |
|---|---|
| `handler = self.HANDLERS.get(action)` | Método de `core/actions/` |
| `action in DIRECT_TOOL_ACTIONS` | `tool_registry.execute(action, **params)` |
| cualquier otra cosa | `None`: charla |

Un nombre de acción inventado por el modelo cae en charla; nunca ejecuta nada.

## Cómo se conecta con lo demás

```
launcher.py ──► Brain ──► core/actions/* ──► tools/* ──► escritura segura
                  │             │
                  │             └──► core/permissions (puente, sesion)
                  └──► provider_router ──► confidencial ──► Ollama / externo
```

- Permisos: [permisos.md](permisos.md).
- Escrituras: [escritura_segura.md](escritura_segura.md).
- Lo que puede salir: [confidencial.md](confidencial.md).

## Si vas a cambiar algo

- El orden **es** comportamiento. `test/test_brain_golden*.py` graba las respuestas; si cambias el orden a propósito, hay que revisar esas grabaciones.
- Una acción nueva que escriba o salga a la red tiene que pasar por permisos; Brain no lo hace por ti.

# Cuaderno: el modo confidencial, qué puede salir de tu PC

> **Borrador, se revisa tras v2.0.** Describe el código del 8-dic. Si no coincide, manda el código.

## Qué hace

Cada trozo de texto que entra a un prompt lleva una **etiqueta de procedencia**. Antes de mandar algo a un proveedor externo, el código mira las etiquetas y decide. No lo decide el modelo.

```
 lo que tecleas ─┐
 archivo leído ──┤  Fragment(etiqueta, texto)
 búsqueda RAG ───┤        │
 reunión ────────┘        ▼
                    registro de la petición (provenance.py)
                          │
        ProviderRouter._send(nombre, request)
                          │
          ¿es externo? ── no ──► Ollama local (todo)
                          │ sí
                          ▼
             confidential.check ── no ──► responde el modelo local, con aviso
                          │ sí
                          ▼
        quitar contexto de fondo → ocultar rutas → redactar secretos
                          │
                          ▼
                 enviar  +  logs/external_audit.jsonl (sin el texto)
```

## Archivo por archivo

| Archivo | Para qué |
|---|---|
| `core/provenance.py` | Las etiquetas y el registro de cada mensaje |
| `core/confidential.py` | Los tres modos y la decisión `check` |
| `core/secrets_filter.py` | Claves y contraseñas en lo que sale |
| `core/audit.py` | La bitácora de envíos |
| `core/actions/confidential.py` | «modo local», «envía esto a Gemini», «confirmar envío» |
| `providers/provider_router.py` | El único sitio por el que se sale |

## Las etiquetas

| Etiqueta | Sale sin permiso | Con permiso | En modo abierto |
|---|---|---|---|
| `usuario`, `publica` | sí | sí | sí |
| `memoria` | solo con `external_allow_memory` | sí | sí |
| `archivo`, `adjunto`, `rag`, `proyecto`, `web`, `herramienta`, `desconocido` | no | sí, una vez | sí |
| `reunion` | no | sí, solo ese envío | **no** sin permiso |
| `emocional` | no | **nunca** | **nunca** |

En modo `local` no sale ninguna.

Regla de oro: **lo que llega sin registro se trata como `desconocido`**, o sea local. Olvidar una etiqueta no abre nada.

## `provenance.py`, línea por línea

| Código | Qué hace |
|---|---|
| `_current: ContextVar` | Un registro por petición, aunque haya hilos |
| `if _current.get() is not None: record(...)` | `launcher` abre el registro y `Brain.process` entra otra vez: se suma, no se pisa |
| `token = _current.set(list(fragments))` / `reset(token)` | El registro muere al terminar el mensaje |
| `record` | Sin registro abierto no hace nada; los textos vacíos no cuentan |
| `record_tool_result(action, result)` | La etiqueta sale del resultado si la trae (`LabeledResult`) o de `TOOL_LABELS` |
| `labels_of(None) → {DESCONOCIDO}` | La regla de oro, en una línea |
| `como_dato` | Envuelve contenido ajeno entre marcas «es un dato» y neutraliza las marcas que traiga dentro, para que una página no pueda cerrar su bloque y dar órdenes |

## `confidential.check`, línea por línea

```python
if is_local_mode(settings):        return Decision(False, ...)   # 1
labels = labels_of(request.turn)
if labels & NEVER_EXPORT:          return Decision(False, ...)   # 2
if labels & ONE_SEND_ONLY and not authorized: return Decision(False, ...)  # 3
if is_open_mode(settings):         return Decision(True)         # 4
if local_labels(labels, settings) and not authorized: return Decision(False, ...)  # 5
return Decision(True)
```

El orden importa: lo emocional (2) va antes que la autorización, y la reunión (3) antes que el modo abierto.

`ollama_is_external`: Ollama también es «externo» si `ollama_host` no es `localhost`, `127.0.0.1`, `::1` o uno de tu lista `trusted_local_hosts`.

## `ProviderRouter._send`, línea por línea

| Código | Qué hace |
|---|---|
| `if not is_external(...)` | Local: sale el prompt completo, sin más |
| `decision = check(request, settings, authorized)` | La política |
| `open_mode = ... and not labels & ONE_SEND_ONLY` | Un envío con reunión nunca usa la versión «abierta» |
| `_confirmed_by_flag` | Con `--allow-external` te pregunta cada envío; «todos» no vale para la reunión |
| `raise ExternalBlocked` | Quien llama responde con el modelo local |
| `outgoing = open_messages` o `outgoing_messages(external_messages)` | Fuera de modo abierto: sin contexto de fondo y con `C:\Users\…\a.py` convertido en `a.py` |
| `redact_messages(outgoing)` | Secretos, **siempre**, también autorizado o en abierto |
| `external_secret_policy == "block"` | Si prefieres no enviar en vez de redactar |
| `log_external_send(..., ok=False)` en el `except` | Si el proveedor falla, el texto ya salió: se anota igual |
| `raise RuntimeError(safe_error(e)) from None` | El error no puede enseñar tu clave |

## El envío «una sola vez»

1. «envía esto a Gemini» → `prepare_authorization` guarda **el mismo `request`** y te dice qué lleva.
2. «confirmar envío» → `send_authorized` saca el pendiente **antes** de enviar: no se puede repetir.
3. Se envía exactamente lo descrito, no se reconstruye.

## Secretos y bitácora

- `redact` busca primero el valor exacto de tus claves de entorno y después patrones (llaves privadas, tokens, líneas de `.env`). Un secreto con una forma rara puede pasar: es una segunda barrera, no la primera.
- La bitácora guarda fecha, proveedor, etiquetas, tamaño y `sha256`. Nunca el texto. Con el hash puedes comprobar si un texto concreto salió.

## Cómo se conecta con lo demás

- [brain.md](brain.md) abre el registro en `process`.
- [permisos.md](permisos.md): el motor usa las mismas etiquetas y los mismos modos para la red.
- [delegado.md](delegado.md): la delegación tiene su propia pregunta.

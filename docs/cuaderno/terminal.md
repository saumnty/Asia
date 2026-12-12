# Cuaderno: la terminal y la intención (launcher, comandos, IntentEngine)

> **Borrador, revisar tras v2.0.** Describe el código del 12-dic. Las tablas salen de los comentarios del propio código. Si no coincide, manda el código.

## Qué hace

Lee lo que tecleas o dices, resuelve adjuntos (`@ruta`), aplica los atajos que no necesitan modelo, pide al IntentEngine la acción cuando hace falta y muestra la respuesta a trozos, con voz si está activa.

## Archivo por archivo

| Archivo | Para qué |
|---|---|
| `launcher.py` | Punto de entrada: argumentos, bucle de la sesión, respuesta a trozos, Ctrl+C, tick de programados y voz |
| `core/commands.py` | Comandos de sesión: una sola tabla para "/opciones", --help y el despacho. |
| `core/intent_engine.py` | Pide al modelo pequeño la acción y sus parámetros |
| `core/fixed_intents.py` | Órdenes inequívocas que no necesitan el IntentEngine (~4 s por mensaje). |
| `core/fast_chat.py` | Ruta rápida: mensajes que claramente son charla van al chat sin el IntentEngine. |

## Funciones clave

- **`launcher.process_streaming`** (`launcher.py:289`): Pasa el mensaje por Brain y va entregando los trozos de la respuesta.
- **`launcher.PromptReader`** (`launcher.py:421`): La entrada por teclado de la sesión, con autocompletado de rutas y comandos.
- **`commands.resolve`** (`core/commands.py:254`): Decide qué comando `/` es lo escrito, según la única tabla de comandos.
- **`intent_engine.IntentEngine`** (`core/intent_engine.py:242`): Arma el prompt de intención y devuelve `{action, params}`.

## Cómo se conecta

El launcher llama a `Brain.process`. Los comandos `/` se resuelven sin modelo; los de 2.0 y 2.x solo existen con su interruptor. Ver [brain.md](brain.md) y [voz.md](voz.md).

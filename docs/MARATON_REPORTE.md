# Reporte del maratón (2026-11-11, rama 2.0-permisos)

La rama `2.0-permisos` sale de `noche-2026-11-11`. No toqué `main`, no hice push y no instalé nada. No toqué el wake, `config/settings.json`, `config/apps.json` ni la memoria real. Las preguntas están en [MARATON_PREGUNTAS.md](MARATON_PREGUNTAS.md), cada una con la opción conservadora que usé.

## Qué hice

| # | Parte | Dónde | Estado |
|---|---|---|---|
| 1 | Motor de permisos | `core/permissions/` | Hecho; revisado por Fable (15 hallazgos arreglados) |
| 2 | M, el modo maratón | `core/maraton/` | Hecho; revisado por Fable (12 hallazgos arreglados) |
| 3a | check_m: verificador y `--modo local` | `test/manual/check_m.py`, `core/maraton/llm.py` | Hecho; sin correr con un modelo real |
| 3b | N sin hardware: cliente MCP | `core/mcp/` | Hecho; probado con un servidor falso |

### 1. Motor de permisos
- Tiene tres efectos: libre, preguntar y prohibido. Usa cinco niveles: leer, escribir, ejecutar, red y dinero.
- Las reglas van por herramienta, acción y objetivo. Precedencia: prohibido, luego preguntar, luego libre.
- **Políticas fijas.** Ninguna regla ni ningún sí las abre:
  - `.env` y archivos de claves.
  - Archivos protegidos, incluidos `config/permisos.json` y las bitácoras.
  - `memory/*.json` y `.git`.
  - Rutas UNC, flujos `::$DATA` y enlaces que escapan de la carpeta.
  - `git push` en cualquier forma.
  - Lo emocional hacia fuera.
- **Respuestas.** Sí o no, por voz o por texto, con las frases de 1.0 como sinónimos. Se puede dar el sí en esta sesión, a todo en una carpeta o para siempre:
  - "Siempre" solo vale por texto y para leer o escribir.
  - Pagar exige el sí por escrito.
  - Una pregunta sin responder caduca como un no.
- **Sin nadie presente**, lo que preguntaría se niega.
- **Modo local**: cualquier salida a la red se niega, sea URL, comando de red o delegado externo.
- **Bitácora** en `logs/permisos.jsonl`. No guarda contenido: de las rutas, solo la relativa o el nombre; de las URL, el dominio. Pasa por el filtro de secretos.

### 2. M, el modo maratón
- Trabaja en un sandbox con su propio git. En cada paso:
  - El constructor propone archivos.
  - El motor los autoriza.
  - Corre pytest: si pasa, hace commit del código con PLAN.md; si falla, revierte y anota el error en NOTAS.md.
- **Escalera de ayuda**: tres reintentos, luego la biblioteca, luego dividir el paso (una sola vez), luego el modelo fuerte (con permiso) y, si nada sirve, para con `REPORTE_M.md`.
- **Retomar**: sigue desde PLAN.md. Al terminar borra PLAN.md y NOTAS.md y deja una lección de 20 líneas o menos en `data/lecciones/`.
- **Límites**:
  - M nunca escribe fuera del sandbox, aunque el usuario diga que sí.
  - git no sube a otro repositorio ni corre hooks.
  - M usa un motor propio que hereda el modo y las reglas de Asia, pero no los permisos ya dados.

### 3a. check_m
- `verificar_criterio` comprueba pytest, comandos (solo `python`) y `archivo_contiene` sin usar el modelo.
- `hasta_donde_llego` mide cuántos pasos se cumplen. `evaluar` copia los tests ocultos y los quita al terminar.
- `--modo local` corre M con el Ollama de esta máquina y se niega si el host no es local o el modelo es "cloud".
- Opciones: `--plan-dado`, `--trabajo` y `--out`. Los modos openrouter y directo siguen pendientes (código 2).
- Las 10 tareas fallan con sus archivos iniciales, así que ninguna es trivial. Las tareas 01 a 03 llegan al 100 % con su solución.

### 3b. N (MCP)
- **Cliente** JSON-RPC por stdio (`initialize`, `tools/list` con páginas, `tools/call`):
  - El servidor arranca con el entorno mínimo del sandbox, sin claves.
  - Rechaza lo que el servidor pida al cliente, como sampling.
- **`MCPHub`**:
  - Solo usa servidores de la lista (hoy vacía) y herramientas que el servidor anuncia.
  - Cada herramienta tiene su nivel; una sin clase cuenta como red y pregunta.
  - Las rutas de los argumentos pasan por las políticas del motor.
  - El resultado va marcado como dato, con la etiqueta `desconocido`.
  - Registra cada llamada en `logs/mcp.jsonl`, sin valores de argumentos ni el resultado.

## Commits

| Commit | Qué |
|---|---|
| `d4212d3` | Motor de permisos, con los arreglos de la revisión |
| `8e38aeb` | M modo maratón |
| `70bce22` | check_m: verificador, hasta dónde llegó y `--modo local` |
| `aa496af` | N: cliente MCP y herramientas con permisos |
| `b7830d9` | M y check_m: arreglos de la revisión (12) |
| (último) | Este reporte, PLAN.md y CONTEXTO.md |

## Pruebas

Corrí pytest completo antes de cada commit; el código de salida fue 0 en todos.

| Antes de | Resultado |
|---|---|
| Primera prueba del motor | 2302 pasan, 1 saltada, rc=0 |
| `d4212d3` y `8e38aeb` | 2390 pasan, 1 saltada, rc=0 |
| `70bce22` | 2415 pasan, 1 saltada, rc=0 |
| `aa496af` | 2434 pasan, 1 saltada, rc=0 |
| `b7830d9` | 2466 pasan, 1 saltada, rc=0 |

Salida de la última corrida:

```
2466 passed, 1 skipped, 1 warning in 392.17s (0:06:32)
rc=0
```

La prueba saltada es la del enlace simbólico que escapa (`test_permissions.py`): en Windows, crear un enlace pide permisos de administrador. Una sola corrida cubrió dos commits: `d4212d3` y `8e38aeb` (el árbol probado incluía los dos).

Pruebas nuevas:
- `test_permissions.py`: 74.
- `test_permissions_bypass.py`: 64.
- `test_maraton.py`: 22.
- `test_maraton_llm.py`: 7.
- `test_maraton_revision.py`: 23.
- `test_mcp.py`: 19.
- `test_check_m.py`: de 27 a 54.

## Qué falta
- **Conectar el motor a Brain.** Las confirmaciones de 1.0 siguen igual (pregunta 1).
- **Comandos.** No hay `/permisos`, `/permisos log`, `/deshacer` ni `/mcp`.
- **Deshacer** (sección 6 del diseño). La bitácora tiene el campo `deshacer`, pero siempre en `null`.
- **Delegar a OpenCode o Claude Code** (sección 7 del diseño).
- **Correr `check_m --modo local` con un modelo real.** No lo hice para no cargar el 7B; los modos openrouter y directo tampoco existen. Tokens y USD siguen en 0.
- **Servidores MCP reales** y la lista `mcp_servers`. Necesitan tu decisión, y quizá instalar algo (preguntas 7 y 8).
- **El límite que no se puede quitar sin otro aislamiento:** el código que corre en las pruebas de M tiene tus permisos (pregunta 6).

## Preguntas
Son 10, en [MARATON_PREGUNTAS.md](MARATON_PREGUNTAS.md). Las que más importan: la 1 (conectar a Brain), la 6 (M corre pruebas sin preguntar dentro del sandbox) y la 7 (servidores MCP reales).

## Quién hizo cada parte
- **Opus (yo, sesión principal):** diseño e implementación del motor, de M, de check_m y del cliente MCP; pruebas, pytest y commits.
- **Fable 5.2:** dos revisiones críticas, de solo lectura, con experimentos en temporales: el motor (15 hallazgos) y M con check_m (12 hallazgos).
- **Sin Sonnet ni Haiku.** Las partes estaban muy ligadas entre sí, y pasarlas a otro modelo costaba más que hacerlas.

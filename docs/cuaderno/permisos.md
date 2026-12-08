# Cuaderno: el motor de permisos (F1)

> **Borrador, se revisa tras v2.0.** Describe el código del 8-dic. Si no coincide, manda el código.

## Qué hace

Antes de leer, escribir, ejecutar, salir a la red o pagar, Asia describe la acción en una `Request` y el motor responde una de tres cosas: **libre**, **preguntar** o **prohibido**. Solo tu respuesta, escrita o dicha, convierte un «preguntar» en un sí.

## Archivo por archivo (`core/permissions/`)

| Archivo | Para qué |
|---|---|
| `rules.py` | Los niveles (leer, escribir, ejecutar, red, dinero), `Request`, `Rule` y cómo casa una regla |
| `engine.py` | La decisión, las prohibiciones fijas, los permisos concedidos y la pregunta |
| `answers.py` | Entender «sí», «no», «sí en esta sesión», «sí en la carpeta», «siempre» |
| `sesion.py` | Un motor por sesión y la pregunta que se contesta en el mensaje siguiente |
| `puente.py` | Lo que conecta las acciones de Asia 1.0 con el motor, solo con `asia_2_0` |
| `audit.py` | La bitácora `logs/permisos.jsonl` |
| `enlaces.py` | Los otros nombres de un archivo con enlaces duros |
| `undo.py` | La copia previa de cada escritura reversible y `/deshacer` |

## Funciones clave

### El nivel de una acción (`rules.level_of`)

```python
if level: ... return level
if tool == "asia" and action in ASIA_ACTION_LEVELS: return ASIA_ACTION_LEVELS[action]
if action in GENERIC_ACTION_LEVELS: return GENERIC_ACTION_LEVELS[action]
if (tool.split(":", 1)[0], action) in (("skill", "aprobar"), ("mcp", "autorizar")): return EJECUTAR
return RED
```

1. Si quien pide ya dice el nivel, se usa (uno inventado es un error).
2. Las acciones propias de Asia tienen su tabla.
3. Las genéricas («leer», «listar», «buscar»…) tienen otra.
4. Aprobar una skill o autorizar un servidor MCP cuenta como ejecutar: permite correr código después.
5. **Lo desconocido es red**, lo más delicado que no cuesta dinero. Un olvido no abre nada.

`Request.level` además sube a red todo lo que lleve una URL, una herramienta web o delegue fuera. Se puede subir un nivel, nunca bajarlo.

### La puerta (`engine.authorize`)

```python
decision = self.check(request)
if decision.efecto != PREGUNTAR:
    return Result(decision.efecto == LIBRE, decision.motivo, decision=decision)
while True:
    reply = None
    if ask:
        token = ASKING.set((self, decision))
        try:     reply = ask(decision.pregunta, request.detalle)
        finally: ASKING.reset(token)
    if reply is None: ...  return Result(False, "Sin respuesta: no lo hago.")
    result = self.answer(*reply)
    if result is None:  return Result(False, "Sin respuesta: no lo hago.")
    if result.permitido is not None: return result
```

- `check` decide sin preguntar. Si no hace falta preguntar, se devuelve ya.
- `ASKING` anota qué motor y qué decisión están preguntando, para que la sesión enlace la respuesta con esa pregunta y no con otra.
- Sin nadie que conteste (`ask=None` o respuesta vacía), la respuesta es no.
- El bucle solo se repite en un caso: un pago contestado por voz, que pide el sí por escrito.

### Decidir sin preguntar (`engine.check`)

1. `guard()` corta si la corrida se canceló.
2. `expire_pending()`: una pregunta anterior sin contestar cuenta como no.
3. `_decide` da el efecto.
4. Preguntar sin nadie presente se convierte en prohibido y queda anotado.
5. Si pregunta, redacta el texto y la deja como pendiente. Si no, anota la decisión.

### El orden de las reglas (`engine._decide`)

El orden **es** la política:

1. `_policy`: prohibiciones fijas. Nada las levanta.
2. Modo local: nada que salga a la red.
3. Reglas (las de fábrica, las de tu archivo y las de la sesión). Gana la más fuerte: prohibido > preguntar > libre. Un archivo con otro nombre fuera de tus carpetas no aprovecha las reglas libres.
4. Ejecutar código escrito por un agente pregunta **cada vez**.
5. Delegar a un modelo externo pregunta cada vez.
6. Una regla libre no puede sacar contenido tuyo ni pagar: vuelve a preguntar.
7. Si una regla dice preguntar, solo la salta un permiso exacto (no uno de «toda la carpeta»).
8. Excepción de Wikipedia (es, en, por https), solo si la activaste y ninguna regla tuya habla.
9. Si nadie habló, `_default` según el nivel.

### Las prohibiciones fijas (`engine._policy`)

Devuelve `(id, motivo)` o `None`. En orden:

- `git push`: lo haces tú.
- Lo emocional nunca sale (ni red, ni MCP, ni delegado).
- Un pago sin importe no se aprueba.
- Si el objetivo no es una ruta, aquí termina.
- Rutas raras: de dispositivo, de red (UNC, también tras seguir enlaces) y flujos NTFS (`archivo:flujo`).
- Nombres de secretos (`.env`, `*.key`, `.ssh`…) y la sesión del delegado.
- Archivos protegidos: no se escriben, ni se mueve o borra una carpeta que los contenga, ni se llega a ellos por un enlace duro.
- La memoria solo se cambia con sus acciones, y `.git` no se toca.
- Una ruta que sale de tu carpeta por un enlace no se escribe.
- Leer más de 1 MB (10 MB en documentos) no.

### Cuando ninguna regla habla (`engine._default`)

| Nivel | Libre | Pregunta |
|---|---|---|
| Leer | dentro de tus carpetas, o una lectura de Asia | fuera, u otra herramienta |
| Escribir | acción reversible de Asia, o crear un archivo inofensivo nuevo dentro | lo demás |
| Ejecutar | `pytest`, `ruff check`, `py_compile`, o abrir una app por su nombre exacto | lo demás |
| Red | enviar solo lo que escribiste o es público | lo demás |
| Dinero | nunca | siempre |

### Tu respuesta (`engine.answer`)

1. Si no hay pregunta (o es de otra), `None`.
2. Solo valen tus vías (texto o voz). Un modelo o una herramienta que «diga que sí» cuenta como no.
3. Un pago por voz pide el sí escrito una vez; a la segunda, no.
4. Algo que no es sí ni no cuenta como no.
5. Un sí con alcance («en esta sesión», «siempre») guarda un `Grant`; «siempre» además lo escribe en tu archivo.

### La pregunta que espera (`sesion.py`)

La acción corre en un hilo aparte. Cuando necesita permiso:

- `Corrida.ask` publica la `Pregunta` (con una huella de lo que se va a hacer) y **se queda esperando**.
- El mensaje siguiente llega a `contestar`: si no es una respuesta, la pregunta queda en no y el mensaje sigue su camino normal.
- `_problema` comprueba que lo que se aprobó siga igual (huella y reglas). Si algo falla, no se hace.
- Si es válida, se despierta al hilo con tu respuesta y la acción continúa donde estaba.
- `correr` sin sesión interactiva pasa un `ask` que no contesta: todo lo que preguntaría se niega.

## El mapa en un dibujo

```
  Request(herramienta, accion, objetivo)
          │
          ▼
  _policy ── prohibición fija ─────────────► PROHIBIDO (nada lo levanta)
          │ ninguna
          ▼
  modo local y sale a la red ──────────────► PROHIBIDO
          │
          ▼
  reglas (fábrica + archivo + sesión) ─────► LIBRE / PREGUNTAR / PROHIBIDO
          │ ninguna habla
          ▼
  _default según el nivel ─────────────────► LIBRE / PREGUNTAR
                                                      │
                                    ¿ya hay un Grant? ┤ sí ──► LIBRE
                                                      │ no
                                                      ▼
                                     ask() ──► answer() ──► sí / no
```

## `_decide`, línea por línea

| Código | Qué hace y por qué |
|---|---|
| `level = request.level` | El nivel lo calcula la petición; el motor no lo baja |
| `target, key, inside = self._targets(request)` | `target`: texto con el que se comparan reglas; `key`: ruta canónica para los permisos dados; `inside`: si está en tus carpetas de trabajo |
| `fuera = inside and self._pide_enlazado_fuera(request)` | Está dentro, pero es otro nombre de un archivo de fuera: se trata como de fuera |
| `def make(...)` | Atajo para construir la `Decision` con todo lo anterior |
| `policy = self._policy(...)` | Primero lo que nada abre |
| `self.mode == "local" and (level == RED or request.network)` | En modo local no hay excepción posible |
| `rules = [r for r in ... if r.matches(...)]` | Todas las reglas que hablan de esto; las `LIBRE` se ignoran si está «fuera» |
| `effect = strongest(...)` | prohibido > preguntar > libre |
| `agent_runs_code` → `PREGUNTAR` | Código escrito por un agente: cada vez, aunque exista una regla libre |
| `herramienta == "delegado" and level == RED` | Sacar trabajo a un externo: cada vez |
| `level == DINERO or self._carries_local(...)` | Una regla libre no paga ni saca contenido tuyo |
| `if effect in (PROHIBIDO, LIBRE)` | Respuesta directa, con el `id` de la regla que decidió |
| `self._granted(..., exact_only=True)` | Una regla que pregunta solo se salta con un sí a **ese** objetivo, no a «toda la carpeta» |
| `_wikipedia_libre` | La única excepción de red, y solo si tus reglas no dicen nada |
| `self._default(...)` | Nadie habló: decide el nivel |

## `_granted`

1. `_once_only(request, level)`: hay cosas que nunca recuerdan el sí.
2. Recorre los permisos de la sesión y los permanentes.
3. Si casa, devuelve `LIBRE` con la regla `permiso:<alcance>`, para que la bitácora diga **por qué** fue libre.

## `_scope`: hasta dónde llega tu «sí»

| Pides | Se concede | Si no cumple |
|---|---|---|
| una vez | nada que guardar | |
| en la sesión | `Grant` para esa herramienta, acción y objetivo | |
| siempre | lo anterior, guardado en tu archivo | solo por texto y para leer o escribir; si no, queda en sesión |
| a todo / a la carpeta | `Grant` amplio | solo leer o escribir archivos, dentro de tu carpeta; si no, una vez |

La regla general: cuando algo no cuadra, el permiso se **encoge**, nunca crece.

## Qué se anota (`_log` y `_log_target`)

La bitácora guarda herramienta, acción, nivel, decisión y quién decidió. Del objetivo guarda la ruta relativa (o solo el nombre si está fuera), el dominio de una URL y **nada** de las acciones de memoria: ahí el objetivo sería el dato.

## Cómo se conecta con lo demás

- `core/brain.py` crea la `SesionPermisos` y llama a `correr_con_permisos`.
- `core/actions/*` de 1.0 pasan por `puente.py` (solo con `asia_2_0`).
- Delegado ([delegado.md](delegado.md)) y `/m` ([m.md](m.md)) construyen sus propias `Request`.
- Las piezas de 2.x entran por `core/x2/comun.puerta`, que además mira el flag y el modo local.
- Quién llama a quién: [brain.md](brain.md). Las escrituras: [escritura_segura.md](escritura_segura.md).

# Reporte del maratón 2 (2026-11-11, rama 2.0-maraton2)

La rama sale de `2.0-permisos`. No toqué `main` ni hice push. Tampoco instalé nada, cargué modelos ni toqué el wake, `config/settings.json`, `config/apps.json` o la memoria real.

Nada está conectado a Brain. Todo lo nuevo vive en módulos propios detrás del flag `asia_2_0`, que está apagado; los comandos no están en la tabla de `/opciones`.

## Decisiones del usuario (2026-11-11, después del maratón)

| Pregunta | Decisión | Hecho |
|---|---|---|
| 11 | No confiar: M pregunta y, sin nadie, no corre las pruebas; sin `--confiar-aislamiento`. AppContainer después de 1.0 | Nota en ROADMAP.md |
| 12, 13, 16 | Aceptadas tal como están | - |
| 14 | Configuración en `settings["proveedores_2_0"]` con ejemplo en docs; tope de 5 USD al mes con aviso al 80 %; tarifas en 0 | `providers/capa.py`, docs/PROVEEDORES_2_0.md |
| 15 | Nadie llama a `tick` todavía; se conecta en 2.0 con Brain | Pendiente en ROADMAP.md y CONTEXTO.md |
| 17 | `pypdf` 7.0.1 en el `.venv` (solo ese), PDF real probado y límite de 10 MB solo para docx/xlsx/pptx/pdf; sin embeddings | `core/formatos.py`, `core/conocimiento.py` |
| 2, 3, 4, 5, 8, 9, 10 | Aceptadas con la opción conservadora | - |

Nota: CLAUDE.md sigue diciendo "archivos de más de 1 MB" para la biblioteca; el límite de 10 MB para esos cuatro tipos es decisión tuya posterior y no toqué CLAUDE.md.

## Qué hice por bloque

| # | Bloque | Dónde | Modelo | Pruebas nuevas |
|---|---|---|---|---|
| 1 | Pruebas de M con guardia (decisión 6) | `core/maraton/aislamiento.py`, `_guardia.py`, `runner.py` | Opus, revisado por Fable | `test_aislamiento.py` |
| 2 | /permisos, /deshacer, /mcp y servidor MCP de solo lectura (decisión 7) | `core/comandos2.py`, `core/permissions/undo.py`, `core/mcp/servidor_archivos.py` | Opus, revisado por Fable | `test_comandos2.py` |
| 3 | Proveedores: capa común, selección, respaldo y gastos | `providers/capa.py` | Sonnet | `test_proveedores2.py` (20) |
| 4 | Programación y recordatorios persistentes | `core/programacion.py` | Sonnet | `test_programacion.py` (43) |
| 5 | Delegar a OpenCode o Claude Code (ejecutor falso) | `core/delegar.py` | Sonnet | `test_delegar.py` (34) |
| 6 | Formatos y Knowledge Manager (SQLite FTS5, sin embeddings) | `core/formatos.py`, `core/conocimiento.py` | Sonnet | `test_formatos.py` (19), `test_conocimiento.py` (18) |
| 7 | Arnés de ediciones buscar/reemplazar verificadas | `core/arnes.py` | Sonnet | `test_arnes.py` (50) |

### 1. Pruebas de M con guardia

**Cómo corren.**
- El hijo usa el intérprete base con `-I -S -B` y nace suspendido.
- Entra en un *job object* con un solo proceso, 1 GB de memoria, sin portapapeles y que se mata al vencer el timeout. Recién entonces arranca.
- Un audit hook niega:
  - red (en loopback solo deja los sockets propios);
  - procesos y subprocesos;
  - ctypes, winreg y enlaces;
  - bytecode hecho a mano;
  - handles nativos ya cargados;
  - escribir fuera del sandbox o en `.git`;
  - leer claves y datos de Asia.

**Autoprueba.** Una sonda intenta 18 escapes.

**Hallazgo de Fable.**
- `_winapi.CreateFile` más `msvcrt` escribían fuera y leían secretos sin disparar ningún evento.
- Lo cerré, pero `_imp.create_builtin` trae un `_winapi` nuevo, así que dentro del mismo proceso no hay garantía.
- Por eso la autoprueba da `ok=False` y M **pregunta** antes de correr las pruebas, como dice tu decisión 6. Con un sí, las corre igual con la guardia.

**Confiar en la guardia.**
- Si lo eliges (`trust_guard=True` o `check_m --confiar-aislamiento`), corren sin preguntar mientras solo escape ese residuo conocido.
- Las pruebas de Asia lo activan en `conftest.py`.
- Lo que daría la garantía real (AppContainer) está en la pregunta 11.

### 2. Comandos y deshacer

**`/permisos`**
- `/permisos` muestra el modo, las reglas y los permisos de la sesión y los de "siempre".
- `/permisos log [n]` muestra las últimas decisiones.
- `/permisos revocar <n>|sesion` quita permisos.

**`/deshacer [n]`**
- Revierte con la copia previa de cada escritura hecha con `write_file`, guardada en `data/deshacer/`.
- Revertir pasa por el motor, como cualquier escritura.
- Si el archivo cambió después de la acción, propone el diff en vez de revertir.
- Desconfía del diario: valida el id y que la ruta esté dentro de la carpeta de trabajo.
- La bitácora enlaza cada decisión con su copia (campo `deshacer`).

**`/mcp`, `/mcp listar` y `/mcp leer`**
- Usan un servidor MCP propio, sin dependencias, de solo lectura y limitado a una carpeta.
- Niega lo que sale de la carpeta, `.git`, claves, binarios, archivos de más de 1 MB, `memory/`, `logs/`, `apps.json` y los nombres de dispositivo.
- El motor revisa cada ruta antes de llamar al servidor.

### 3 a 7 (Sonnet)

**3. Proveedores**
- Adaptadores perezosos de Ollama y Gemini; OpenRouter es solo un esqueleto.
- Un externo pasa por el motor y, con costo, pregunta siempre.
- El respaldo salta al siguiente ante error, vacío o timeout.
- Presupuesto con aviso al 80 % y corte al 100 %; `logs/gastos.jsonl` va sin texto.

**4. Programación**
- Entiende frases en español ("en 10 minutos", "mañana a las 9", "cada lunes a las 8").
- Guarda en un JSON atómico; un archivo roto se aparta y no se pisa.
- Los repetidos que se perdieron cuentan una sola vez.
- Una acción se autoriza al crearla y otra vez al correr sin nadie presente; lo que preguntaría queda como "necesita tu sí".
- `/programar`, `/programados` y `/desprogramar`.

**5. Delegar**
- Exige un repo limpio y trabaja en la rama `asia/delegado-<fecha>`, en un worktree temporal. `main` queda intacto.
- Genera la configuración de permisos de OpenCode y de Claude Code, sin ejecutarlos.
- El delegado arranca con entorno mínimo.
- La auditoría rechaza archivos protegidos, enlaces, push y remotos nuevos.
- La fusión solo se propone, nunca se hace.

**6. Formatos y Knowledge Manager**
- Lee 15 formatos con la biblioteca estándar. El PDF queda "no disponible" porque no hay lector instalado.
- Defensas contra zip bombs y XML con entidades.
- La base usa FTS5 con BM25 y cita archivo y ubicación; reindexa solo lo que cambió.
- `/saber` para agregar, buscar, ver fuentes y quitar.

**7. Arnés**
- Aplica las ediciones todo o nada, con permiso y copia para deshacer.
- Verifica con py_compile, ruff, mypy y pytest. ruff y mypy no están instalados, así que se saltan con un aviso.
- Si la verificación falla, revierte y explica.
- `/arnes verificar`, `/arnes aplicar` y `/arnes contexto`.

## Revisión de Fable de los bloques 3 a 7

23 hallazgos: 3 altos, 11 medios, 9 bajos (informe completo en el scratchpad de la sesión). Todos se atendieron con una prueba cada uno, salvo lo marcado. Un subagente Sonnet por módulo, cada uno con su pytest completo.

| Módulo | Commit | Hallazgos | Qué cambió |
|---|---|---|---|
| `core/arnes.py` | `0d3b3f0` | 1, 8, 9, 15 | Ejecutar código nuevo (pytest sobre lo escrito) pregunta; revertir va por id y sin un sí nuevo (cubierto por la escritura); rutas con espacios ya no cuentan como verificadas; `contexto()` sin motor no lee. Tocó `core/permissions/undo.py` (`undo_ids(covered=True)`, respeta un PROHIBIDO) |
| `core/delegar.py` | `023c5b6` | 2, 3, 4, 20, 21 | La auditoría compara contra una foto (config de git, hooks, refs, ignorados) y no ejecuta lo plantado (fsmonitor, diff externo); "local" sale de una lista cerrada, no de quien llama; permisos de Claude Code acotados al worktree; `--` y modelo validado; sin `GIT_CONFIG_NOSYSTEM` |
| `providers/capa.py` | `176bcc8` | 5, 6, 7, 22 y NaN del 16 | Un externo sin tarifa pregunta siempre y se cuenta; `limites_uso` opcional (llamadas y tokens); `max_tokens` inválido se descarta; los fallos se registran; Ollama remoto es externo; NaN/inf/negativos en gastos se ignoran |
| `core/formatos.py`, `core/conocimiento.py`, `core/rag/exclusions.py` | `9a94057` | 10, 11, 12, 19 (parte), 23 (parte) | Topes de lectura (mimetype, `text:c`, xlsx, PDF a 500 páginas); la cita no lleva saltos ni `<<`/`>>`; todo `config/` es dato de Asia; enlaces no se siguen |
| `core/programacion.py` | `3e3af2c` | 13, 14, 16 (parte), 17, 18 | Candado y guardado por programado; el texto del recordatorio ya no es el objetivo del motor ni llega al log; la primera creación del almacén pasa por el motor; entradas inválidas se apartan sin romper `tick`; `tick` decide con una copia desatendida del motor |

**No arreglado (queda abierto):**
- 19: indexar se autoriza como "leer"; cambiarlo a otro nivel preguntaría también dentro de la carpeta de trabajo (regla del motor). ~~El límite de 1 MB del motor no coincidía con los 10 MB~~: arreglado en `87416eb`.
- 23: el PDF no tiene tiempo límite, solo tope de páginas y de texto.
- 16: `programados.json` y `gastos.jsonl` no quedan protegidos contra escritura por otras herramientas (es del motor).
- 4: ~~el `Bash(pytest)` permitido al delegado~~: arreglado en `664e5c1` (ahora pregunta; en Claude Code, que va en `dontAsk`, equivale a negado). `--setting-sources local` y `OPENCODE_CONFIG_CONTENT` siguen sin probarse con las herramientas reales (solo ejecutor falso).
- 18: la copia del motor hereda un `authorize` parcheado solo en la instancia.

**Cambia el comportamiento por defecto:** un proveedor externo siempre pregunta (sin `ask`, se niega); un encargo a delegar sin modelo `ollama/...` cuenta como externo.

## Después de la revisión (2026-11-12)

| Commit | Qué | Pytest |
|---|---|---|
| `664e5c1` | Delegar: pytest sale de lo permitido sin preguntar (también `python -m pytest` y `pytest` a secas quedan en "preguntar"); fila "Ejecutar" de docs/DISENO_PERMISOS.md al día | 2741 pasan, 1 saltada, rc=0 |
| `87416eb` | Motor: límite de lectura de 10 MB solo para docx, xlsx, pptx y pdf (por extensión, también en mayúsculas); el resto sigue en 1 MB; un docx suelto de 3 MB entra igual que por carpeta | 2758 pasan, 1 saltada, rc=0 |

Cambios de comportamiento:
- El delegado ya no puede correr pytest por su cuenta. En OpenCode no probé con el binario real qué hace `opencode run` ante un "preguntar"; si se quedara esperando, lo corta el timeout del encargo.
- Un .docx o .pdf disfrazado de hasta 10 MB ahora pasa el motor y lo frena `core/formatos.py` por el tipo real.
- El límite general del motor sigue en 1 000 000 bytes (no 1 MiB como en `core/formatos.py`).
- CLAUDE.md dice ahora "10 MB para docx, xlsx, pptx y pdf" en la regla de la biblioteca.

## Pendientes de 2.0
- Tiempo límite del PDF (hoy solo hay tope de 500 páginas y de texto).
- Proteger `programados.json` contra escritura por otras herramientas (hoy la primera creación pasa por el motor, pero después cualquiera con permiso de escribir lo puede cambiar).
- Probar delegar con OpenCode y Claude Code reales (banderas, `--setting-sources local`, `OPENCODE_CONFIG_CONTENT`, el "preguntar" de OpenCode y las credenciales de Claude Code con `HOME` falso).

## Commits

| Commit | Qué |
|---|---|
| `f5c014c` | Bloque 1: pruebas de M con guardia |
| `def3d97` | Bloque 2: /permisos, /deshacer, /mcp |
| `d0e2fde` | Arreglos de la revisión de Fable (bloques 1 y 2) |
| `2da4381` | Bloque 3: proveedores |
| `9fd0ded` | Bloque 4: programación |
| `b635bc2` | Bloque 5: delegar |
| `955c04f`, `43aa06f`, `d27bce4` | Bloque 6: formatos, Knowledge Manager y estado |
| `f4261ec` | Bloque 7: arnés |
| `67d8fdb` | Reporte del maratón, PLAN.md y CONTEXTO.md |
| `7a456ce` | Decisión 17: pypdf, PDF real y 10 MB para docx/xlsx/pptx/pdf |
| `d4dc412` | Decisión 14: tope de 5 USD al mes y docs/PROVEEDORES_2_0.md |
| `2d55302` | ROADMAP: AppContainer, `tick` y decisiones |
| `0d3b3f0`, `023c5b6`, `176bcc8`, `9a94057`, `3e3af2c` | Arreglos de la revisión de Fable: arnés, delegar, proveedores, formatos y conocimiento, programación |
| (último) | Decisiones y revisión al día en el reporte, preguntas, ESTADO y CONTEXTO |

## Pruebas

Corrí pytest completo antes de cada commit de código; el código de salida fue 0 en todos.

| Antes de | Resultado |
|---|---|
| `f5c014c` | 2478 pasan, 1 saltada |
| `def3d97` | 2501 pasan, 1 saltada |
| `d0e2fde` | 2508 pasan, 1 saltada |
| `2da4381` | 2528 pasan, 1 saltada |
| `9fd0ded` | 2571 pasan, 1 saltada |
| `b635bc2` | 2605 pasan, 1 saltada (lo verifiqué yo: el subagente había copiado la línea de una corrida anterior) |
| bloque 6 | 2642 pasan, 1 saltada |
| `f4261ec` | 2692 pasan, 1 saltada |
| `7a456ce`, `d4dc412`, `2d55302` (una corrida) | 2703 pasan, 1 saltada, rc=0 |
| `0d3b3f0` | 2708 pasan, 1 saltada, rc=0 |
| `023c5b6` | 2713 pasan, 1 saltada, rc=0 |
| `176bcc8` | 2723 pasan, 1 saltada, rc=0 |
| `9a94057` | 2731 pasan, 1 saltada, rc=0 |
| `3e3af2c` | 2740 pasan, 1 saltada, rc=0 |

La última corrida completa antes de este reporte:

```
2692 passed, 1 skipped, 1 warning in 617.56s (0:10:17)
rc=0
```

La saltada es la del enlace simbólico (`test_permissions.py`): en Windows, crear un enlace pide permisos de administrador.

## Hallazgos de Fable (bloques 1 y 2)

1. **Crítico, confirmado:** E/S por handle nativo (`_winapi.CreateFile` + `msvcrt.open_osfhandle` + `os.write`) escribía fuera del sandbox, sobrescribía `.git/config` y leía `.env` sin pasar por el hook.
   - Arreglo: esas funciones se reemplazan por una que niega.
   - Queda el residuo de `_imp.create_builtin`, así que M pregunta por defecto (pregunta 11).
2. **Crítico:** la autoprueba no lo detectaba y daba `ok=True`. Ahora prueba los handles nativos y el módulo C nuevo.
3. Reentrancia por `__fspath__`: no era vulnerable.
4. **Medio:** el servidor MCP no negaba `apps.json` ni `memory/`, ni los nombres de dispositivo. Arreglado.
5. **Medio:** `/deshacer` confiaba en los ids y las rutas del diario. Ahora los valida y solo deja rutas dentro de la carpeta de trabajo.

Los bloques 3 a 7 se revisaron después, a pedido tuyo (sección de arriba).

## Qué falta
- Conectar todo a Brain, módulo por módulo, y prender `asia_2_0`.
- Un aislamiento del sistema para M (AppContainer): después de 1.0, decidido.
- Probar la delegación con OpenCode y Claude Code reales. Las banderas son de memoria y falta resolver las credenciales de Claude Code con un `HOME` falso (pregunta 16).
- El cliente real de OpenRouter, las tarifas y el presupuesto (pregunta 14).
- Quién llama a `tick` de la programación: hoy nadie (pregunta 15).
- Un lector de PDF y el límite de 1 MB para documentos (pregunta 17).
- ruff y mypy reales para el arnés (no están instalados).
- Lo que quedó abierto de la revisión de Fable (arriba).
- Probar el lector de PDF con PDF reales y grandes, no solo el mínimo de la prueba.

## Preguntas

Están en [MARATON2_PREGUNTAS.md](MARATON2_PREGUNTAS.md), de la 11 a la 17. La más importante es la **11**: confiar o no en la guardia de M. Las del maratón 1 que no respondiste se quedan con la opción conservadora:
- **2:** las reglas viven en `config/permisos.json`, opcional.
- **3:** se puede leer `apps.json`, pero no escribirlo; `settings.json`, ni leer ni escribir.
- **4:** "sí a todo" vale solo dentro de la carpeta de trabajo.
- **5:** "sí a todo" y "siempre" valen solo para leer o escribir; lo sin regla pregunta antes de leer.
- **8:** en MCP, una herramienta sin clase cuenta como red y lo que devuelve lleva la etiqueta `desconocido`.
- **9:** check_m `--modo local` sin correr.
- **10:** un planificador externo pide permiso.

## Quién hizo cada parte
- **Opus (sesión principal):** bloques 1 y 2, arreglos de la revisión, verificación del bloque 5, este reporte, PLAN.md y CONTEXTO.md.
- **Fable 5.2:** dos revisiones de solo lectura, con experimentos en temporales: bloques 1 y 2, y bloques 3 a 7 (23 hallazgos).
- **Sonnet:** bloques 3 a 7, un subagente por bloque, cada uno con su pytest completo y su commit; después, las decisiones 14 y 17 (sesión) y los cinco arreglos de la revisión (un subagente por módulo).
- **Haiku:** no lo usé.

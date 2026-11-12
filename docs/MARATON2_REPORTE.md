# Reporte del maratón 2 (2026-11-11, rama 2.0-maraton2)

La rama sale de `2.0-permisos`. No toqué `main` ni hice push. Tampoco instalé nada, cargué modelos ni toqué el wake, `config/settings.json`, `config/apps.json` o la memoria real.

Nada está conectado a Brain. Todo lo nuevo vive en módulos propios detrás del flag `asia_2_0`, que está apagado; los comandos no están en la tabla de `/opciones`.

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
| (último) | Este reporte, PLAN.md y CONTEXTO.md |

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

Los bloques 3 a 7 no tuvieron revisión de Fable, como pediste para ahorrar uso.

## Qué falta
- Conectar todo a Brain, módulo por módulo, y prender `asia_2_0`.
- Un aislamiento del sistema para M (AppContainer) si quieres que corra desatendido con garantía (pregunta 11).
- Probar la delegación con OpenCode y Claude Code reales. Las banderas son de memoria y falta resolver las credenciales de Claude Code con un `HOME` falso (pregunta 16).
- El cliente real de OpenRouter, las tarifas y el presupuesto (pregunta 14).
- Quién llama a `tick` de la programación: hoy nadie (pregunta 15).
- Un lector de PDF y el límite de 1 MB para documentos (pregunta 17).
- ruff y mypy reales para el arnés (no están instalados).
- Revisión de Fable de los bloques 3 a 7.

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
- **Fable 5.2:** una revisión de solo lectura, con experimentos en temporales, de los bloques 1 y 2.
- **Sonnet:** bloques 3 a 7, un subagente por bloque, cada uno con su pytest completo y su commit.
- **Haiku:** no lo usé.

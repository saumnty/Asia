# Progreso de Asia 2.0 · maratón Fable (2026-11-16)

Rama `2.0-fable`, creada desde `2.0-maraton2` (`889ab1a`). Sin push, sin tags, sin merge a `main`.
Si la sesión se reinicia: leer este archivo y seguir desde **Siguiente paso**.

## Siguiente paso

1. Fase 0: cuando termine la línea base (subagente Haiku en `C:\Asia`, salidas en `logs/base_*.txt`), anotarla aquí y hacer el commit de este archivo y de `docs/DISENO_APRENDIZAJE.md`.
2. F1 corre en el worktree `C:\asia-f1` (rama `2.0-fable-f1`, subagente Fable) y F2 en `C:\asia-f2` (rama `2.0-fable-f2`, subagente Sonnet). Al terminar cada una: revisar el diff, traerla a `2.0-fable` (rebase + avance rápido, sin tocar `main`), pytest completo en `C:\Asia` y borrar el worktree.
3. Después, F6 según `docs/DISENO_APRENDIZAJE.md` (en dos partes: web y consulta; verificación, almacén, comandos y check_aprender).

Si se retoma sin los subagentes vivos: mirar `git log 2.0-fable..2.0-fable-f1` y `..2.0-fable-f2` para ver hasta dónde llegaron y continuar desde ahí con el mismo encargo (está en "Encargos" abajo).

## Fases

Orden de trabajo: F1 → F2 → F6 → F3 → F7 → F5 → F4 → F8 (el orden de valor del encargo; F3 a F7 solo dependen de F2).

| Fase | Qué | Estado | Commits | Pytest |
|---|---|---|---|---|
| F0 | Ubicarse y línea base | ✅ | (este) | 2758 pasan, 1 saltada, rc=0 |
| F1 | Motor de permisos: lo que falta | 🔄 | | |
| F2 | Ejecución segura y gastos | 🔄 | | |
| F6 | Búsqueda web y autoaprendizaje | ⬜ | | |
| F3 | Agente M + check_m simulado | ⬜ | | |
| F7 | Laboratorio de seguridad | ⬜ | | |
| F5 | MCP como cliente | ⬜ | | |
| F4 | Delegación | ⬜ | | |
| F8 | Cierre | ⬜ | | |

## Lo que ya existía en `2.0-maraton2` (no se repite, se adapta)

| Pieza | Dónde | Fase a la que sirve |
|---|---|---|
| Motor: libre/preguntar/prohibido, 5 niveles, políticas fijas, modo local, desatendido, permisos de sesión/carpeta/siempre, bitácora `logs/permisos.jsonl` | `core/permissions/` | F1 |
| `/permisos`, `/deshacer`, `/mcp` (flag `asia_2_0`) y deshacer con copias | `core/comandos2.py`, `core/permissions/undo.py` | F1 |
| Comandos permitidos (pytest, ruff check, py_compile) y guardia de pruebas | `core/permissions/engine.py`, `core/maraton/aislamiento.py` | F2 |
| Capa de proveedores con gastos, tope y aviso al 80 %; OpenRouter es esqueleto | `providers/capa.py` | F2 |
| M modo maratón (pasos, prueba, commit, revertir, lección) y check_m (10 tareas, modo local) | `core/maraton/`, `test/manual/check_m.py` | F3 |
| Delegar con ejecutor falso, rama propia y auditoría | `core/delegar.py` | F4 |
| Cliente MCP por stdio, hub con motor, servidor de archivos de solo lectura | `core/mcp/` | F5 |
| Knowledge Manager (SQLite FTS5) y lectores de formatos | `core/conocimiento.py`, `core/formatos.py` | F6 |
| Arnés de ediciones verificadas | `core/arnes.py` | F3 |

Nada de eso está conectado a Brain (flag `asia_2_0` apagado).

## Línea base (fase 0)

Medida el 2026-11-16 sobre `889ab1a` (subagente Haiku). Salidas completas en `logs/base_*.txt`. Todos terminaron con código 0. Los tiempos coincidieron con otros pytest: sirven de referencia gruesa.

| Prueba | Resultado |
|---|---|
| pytest completo | 2758 pasan, 1 saltada, rc=0 (882 s) |
| check_intents | sin fallos; 5,7 s la primera, 0,53 s de media ya cargado |
| check_chat | 0 atribuciones, 0 fugas, 20/21 correctas |
| check_rag (biblioteca) | total 12/20 → 14/20 → 20/20; "no lo encontré" 4/5 sin respuesta y 0/20 con respuesta |
| check_rag --punta | 20/24 (sin glosario 18/24) |
| check_rag wikipedia | artículo esperado 11/12 |
| check_rag preguntas | stackoverflow_es 2/6, unix 4/8, askubuntu 5/5, electronics 2/5, superuser 4/6 |
| check_confidencial | 6 de 6 |
| check_afecto | 26/28; calibración 19/20 |
| check_reflexion | memoria de prueba igual: sí; 0 entradas borradas |
| check_primer_audio | cumple el criterio (medianas de 3 corridas) |
| check_speed | 7B: 10,3 t/s, total 28,1 s; qwen3: ~51 t/s |
| check_voz --sin-microfono | termina con código 0 |

## Autorizaciones (sección 1 del encargo)

Ninguna casilla marcada: no se instala nada, no hay red real y no se descarga ningún modelo. Lo que falte se detecta, se salta con aviso y se prueba con simulaciones.

## Decisiones tomadas

1. El motor se queda en `core/permissions/` (ya existe, con 2700+ pruebas alrededor); no se renombra a `core/permisos/`.
2. Las 10 decisiones abiertas de `docs/DISENO_PERMISOS.md` §9: la recomendada en todas (ya aplicadas en el motor existente).
3. `.vscode/` sin seguir no cuenta como árbol sucio (la rama no lo sigue): se creó la rama con `git switch -c`, sin worktree.
4. Orden de fases por valor (F6 antes que F3) porque F3 a F7 solo dependen de F2.

5. F1 y F2 se trabajan en worktrees propios (`C:\asia-f1`, `C:\asia-f2`) para no contaminar la línea base que se mide en `C:\Asia`. Los tiempos de la línea base pueden salir algo altos porque coincidieron con esos pytest.
6. Etiquetas nuevas `web` y `herramienta`: las dos cuentan como locales (no salen a un externo sin autorización).
7. Lo aprendido de la web vive en su propio SQLite (`data/aprendizaje/conocimiento.db`), no en el índice de la biblioteca: `/buscar` lo cita aparte y check_rag no cambia.
8. Motor "vía Google" (Gemini con grounding): queda como adaptador apagado y "sin verificar" hasta comprobar límites y precio en la documentación oficial.

## Encargos (resumen, para retomar)

- **F1 (huecos del motor):** A) etiquetas `web`/`herramienta` y `como_dato` en `core/provenance.py`; B) bitácora: parámetros por `redact`, "qué has hecho hoy" y `/permisos log hoy`, enlace por sha256 con `external_audit.jsonl`; C) "deshaz eso", copia previa de los JSON de memoria, limpieza a 30 días; D) puente `core/permissions/puente.py` para que las confirmaciones de 1.0 pasen por el motor sin cambiar lo que se ve; E) `test/test_permisos_matriz.py` (matriz, el modelo no contesta permisos, lo protegido no se abre).
- **F2:** 1) `tools/run_command.py`; 2) `core/gastos/` (libro, `/gastos`) y `providers/capa.py` usándolo; 3) `providers/openrouter_provider.py` con transporte simulado.

## Bloqueos

- El aislamiento automático de subagentes falló y dejó un worktree vacío en `C:\Asia\.claude\worktrees\` (rama `worktree-agent-…`, bloqueado). No lo borré: se puede quitar con `git worktree remove --force`.

## Modelos

| Parte | Modelo |
|---|---|
| Fase 0 (lectura, rama, este archivo) | Sonnet 5.5 al empezar, Fable 5.2 después |
| Línea base | subagente Haiku |

# Progreso de Asia 2.0 · maratón Fable (2026-11-16)

Rama `2.0-fable`, creada desde `2.0-maraton2` (`889ab1a`). Sin push, sin tags, sin merge a `main`.
Si la sesión se reinicia: leer este archivo y seguir desde **Siguiente paso**.

## Siguiente paso

**Instrucción del usuario (2026-11-16, 23:50):** Fable implementa todas las fases lo más rápido posible, sin pytest ni pruebas largas (commits "[sin probar]"). Opus (u otros modelos) solo entra cuando Fable haya terminado todo, para corregir y probar.

1. Fable, en dos subagentes:
   - `C:sia-f1` (rama `2.0-fable-f1`): termina F1 y sigue con F3 → F7 → F5 → F4.
   - `C:sia-f6` (rama `2.0-fable-f6`): termina F6 entera (web, consulta, descarga, volcado, verificación, almacén, orquestador, comandos, check_aprender).
2. Cuando los dos terminen: Opus trae las ramas a `2.0-fable` (rebase + avance rápido), corre pytest completo, corrige, escribe las pruebas que falten, corre la batería de check_* sin micrófono y hace F8.

Si se retoma sin los subagentes vivos: `git log 2.0-fable..2.0-fable-f1` y `..2.0-fable-f6` muestran hasta dónde llegaron; lo pendiente está en "Encargos".

## Fases

Orden de trabajo: F1 → F2 → F6 → F3 → F7 → F5 → F4 → F8 (el orden de valor del encargo; F3 a F7 solo dependen de F2).

| Fase | Qué | Estado | Commits | Pytest |
|---|---|---|---|---|
| F0 | Ubicarse y línea base | ✅ | (este) | 2758 pasan, 1 saltada, rc=0 |
| F1 | Motor de permisos: lo que falta | 🔄 | en `2.0-fable-f1`: `3d0c3c7`, `5880681` (+ C, D, E sin probar) | |
| F2 | Ejecución segura y gastos | ✅ | `4e9612e`, `4719785`, `1129fef`, `c5b801b` | 2822 pasan, 1 saltada, rc=0 |
| F6 | Búsqueda web y autoaprendizaje | 🔄 implementada por Fable, falta probar y conectar | en `2.0-fable-f6`: `7bc71ca` … `b5f392e` (9; 8 "[sin probar]") | check_aprender --simulado 17/17, 0 falsas, 0 inyecciones, 0 fugas |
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

## Pendiente para Opus (F6, del reporte de Fable)

- Enganchar `Aprendiz.oferta()` y `cita_para_buscar()` en /buscar y el chat; registrar `ComandosAprendizaje` (brain, commands, comandos2 no se tocaron).
- Pruebas pytest de `core/aprendizaje/` y `check_aprender --simulado` dentro de pytest.
- Revisar: el modo autónomo son dos reglas LIBRE de sesión (web consultar/descargar); ¿exigir un «sí en esta sesión» previo?
- Precio de Brave (0,005 USD/consulta) sin verificar; el Transporte real (urllib) nunca se ejecutó; agrupar afirmaciones hoy es solo léxico.
- En el worktree falla `test_generar_wake.py::test_respalda_el_anterior_y_no_rehace_mi_voz` porque falta `data/voices/*.onnx` (no es de F6).

## Bloqueos

- Límite de uso: los subagentes se cortaron dos veces (reinicio a las 18:30 y a las 23:50); se reanudaron con su contexto.

- El aislamiento automático de subagentes falló y dejó un worktree vacío en `C:\Asia\.claude\worktrees\` (rama `worktree-agent-…`, bloqueado). No lo borré: se puede quitar con `git worktree remove --force`.

## Modelos

| Parte | Modelo |
|---|---|
| Fase 0 (lectura, rama, este archivo) | Sonnet 5.5 al empezar, Fable 5.2 después |
| Línea base | subagente Haiku |

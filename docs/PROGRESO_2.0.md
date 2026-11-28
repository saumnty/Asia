# Progreso de Asia 2.0 · maratón Fable (2026-11-16)

Rama `2.0-fable`, creada desde `2.0-maraton2` (`889ab1a`). Sin push, sin tags, sin merge a `main`.
Si la sesión se reinicia: leer este archivo y seguir desde **Siguiente paso**.

## Siguiente paso

Ninguno de mi parte: el maratón terminó. Te toca revisar "Abierto" y "Lo que debes probar tú", decidir las instalaciones de la sección 1 y fusionar `2.0-fable` cuando quieras (sin push de mi parte).

## Fases

| Fase | Estado | Commits | Pruebas |
|---|---|---|---|
| F0 Línea base | ✅ | `9d6f7f3` | 2758 pasan, 1 saltada, rc=0 |
| F1 Motor de permisos | ✅ | `03a9819`, `e138b44`, `9419fb4`, `6974d48`, `f9dda44`, `7d1b6fe`, `d58b75a` | matriz nivel × etiqueta × modo × presencia; puente con 7 pruebas más |
| F2 Ejecución segura y gastos | ✅ | `4e9612e`, `4719785`, `1129fef`, `c5b801b` | 2822 pasan, rc=0 |
| F6 Web y autoaprendizaje | ✅ (sin conectar a Brain) | `4445825` … `5705b33`, `326eb25`, `ae6ee7d` | 45 pruebas; check_aprender --simulado 17/17 |
| F3 Agente M | 🔄 (sin /m) | `2ea673e`, `e5c35e5`, `5f84341` | 20 pruebas; check_m_agente --simulado 3/3 |
| F7 Laboratorio | 🔄 (sin herramientas instaladas) | `91ec0f2`, `574f7df` | 26 pruebas con salidas grabadas |
| F5 MCP | 🔄 | `e0ffd35` | pruebas de test_mcp en verde |
| F4 Delegación | 🔄 (flags sin verificar) | `071fe3a`, `7a5c184` | 43 pruebas con delegado falso |
| F8 Cierre | ✅ | (este) | ver abajo |

Pytest final en `2.0-fable`: 4036 pasan, 2 saltadas, rc=0 (antes: 2758).

## check_* antes y después (salidas en `logs/base_*.txt` y `logs/f8_*.txt`)

| Prueba | Antes | Después |
|---|---|---|
| check_intents | 0 fallos; 1ª 5,7 s; 0,53 s | 0 fallos; 1ª 10,9 s (carga en frío); 0,51 s |
| check_chat | 20/21, 0 atribuciones, 0 fugas | igual |
| check_rag (todos los modos) | punta 20/24, sin glosario 18/24, wikipedia 11/12, preguntas iguales | igual |
| check_confidencial | 6 de 6 | 6 de 6 |
| check_afecto / --calibracion | 26/28 / 19/20 | igual |
| check_reflexion | memoria intacta | igual |
| check_primer_audio | cumple; /buscar 29,8 s | cumple; /buscar 24,7 s |
| check_speed | 28,1 s, 10,3 t/s | 28,5 s, 10,2 t/s |
| check_voz --sin-microfono | rc=0 | rc=0 |
| check_aprender --simulado | — | 17/17, 0 falsas, 0 inyecciones, 0 fugas, 0 USD |
| check_m_agente --simulado | — | 3/3 |

Ninguno bajó. La primera llamada de check_intents tardó más por la carga en frío del modelo (no es calidad).

## Qué modelo hizo cada parte

| Parte | Modelo |
|---|---|
| Fase 0, diseño de F6 (docs/DISENO_APRENDIZAJE.md), coordinación | Sonnet 5.5 y Fable 5.2 (sesión) |
| F1, F3, F4, F5, F7 (implementación) | subagente Fable 5.2 |
| F6 (implementación) | subagente Fable 5.2 |
| F2 | subagente Sonnet 5.5; filtro de secretos en run_command, Fable (sesión) |
| Integración, conflictos, arreglo de `id_rsa`, F8 | Opus 5.5 (sesión) |
| Pruebas de lo "[sin probar]" y sus arreglos | subagente Sonnet 5.5 |
| Línea base y batería de check_* | subagente Haiku 5.5 |

Por pedido tuyo (23:50), Fable implementó desde F1-D sin pruebas; Opus y Sonnet probaron y corrigieron después.

## Abierto (riesgos que no cambié)

> 28-nov: el 1 y el 3 se cerraron en B1 (docs/planes/2_0_PLAN.md, sección B1, que lista lo que queda).

1. Hook del delegado: Grep y Glob sin `path` no pasan por el filtro de rutas (podrían mostrar líneas de `.env`); el filtro de Bash es por texto (no ve `'.'+'env'`); su registro vive en la carpeta del delegado.
2. `puente.antes` falla abierto ante un error inesperado: 1.0 sigue con su propia confirmación, pero esa acción no se anota.
3. Modo autónomo del aprendizaje: son dos reglas libres de sesión (consultar y descargar web); no abren dinero ni el modo local. ¿Exigir antes un «sí en esta sesión»?
4. Precio de Brave (0,005 USD por consulta) sin verificar; el transporte real (urllib) nunca se ejecutó. Gemini con grounding queda apagado y sin verificar.
5. En modo abierto la memoria pregunta y lo local sale libre (excepción a la monotonía de etiquetas, a propósito). Un `pagar` puro en modo local pregunta en vez de negarse.
6. F5 hace libre la lectura con servidores MCP locales de la lista.
7. M: la verificación es solo pytest (sin el sandbox); los modos openrouter y directo no fijan la cadena de proveedores; no hay comando /m.
8. `test_propiedades.py` (hypothesis) no corre: hypothesis no está instalado.

## Falta instalar (sección 1, ninguna casilla marcada)

| Qué | Para | Tamaño aproximado |
|---|---|---|
| ruff | Laboratorio, arnés | ~10 MB |
| bandit | Laboratorio | ~1 MB (+ dependencias) |
| pip-audit | Laboratorio (consulta la red) | ~5 MB con dependencias |
| mypy | Laboratorio, arnés | ~15 MB |
| detect-secrets | Laboratorio | ~1 MB |
| hypothesis | Pruebas de propiedades | ~2 MB |
| yamllint | Laboratorio | ~1 MB |
| mcp (SDK) | Conexión MCP real | ~5 MB con dependencias |
| gitleaks, hadolint (binarios) | Laboratorio | ~25 MB y ~5 MB |

Tamaños de memoria, sin verificar: compruébalos antes de instalar.

## Lo que debes probar tú

1. `/permisos log hoy` y «qué has hecho hoy» con `asia_2_0` encendido en una sesión de prueba.
2. «deshaz eso» después de un «recuerda que…».
3. Las confirmaciones de 1.0 (confirmar cambio, ¿Borro…?, ¿Abro…?, confirmar envío): deben verse igual que antes.
4. Con tu clave en una variable de entorno y permiso de red: una búsqueda web real de humo (Wikipedia primero).
5. Revisar los "Abierto" 1 y 3.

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

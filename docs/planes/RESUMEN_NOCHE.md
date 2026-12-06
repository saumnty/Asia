# Resumen de la noche · 5-dic-2026

Para ti, por la mañana. Sin push, sin instalar ni descargar, sin red real, sin tocar `config/settings.json`,
`data/voices` ni la clave de `config/defaults.json`; ningún bloque marcado «Terminado»; `aprendizaje.activo` apagado.

## Commits (8, locales; ninguno hace push)

| Commit | Punto | Qué cambió |
|---|---|---|
| `7239e3c` | 1 | Delegado: reintenta 5 s los archivos ocupados (WinError 32) y avisa sin traceback; se niega si la carpeta de su sesión cae dentro de un repo git; con 0 cambios dice «No hubo cambios»; el hook niega igual en `auto` y `bypassPermissions` |
| `f056967` | 1 (revisión Opus) | Limpiar al salir no tira el informe ni la rama; un `.git` dentro de la sesión lo borra la limpieza; solo se reintenta 32/33 (no «acceso denegado»); la rama vacía se borra |
| `89ed68e` | 2 | Z4: la maximizada que Windows devuelve normal se maximiza otra vez y el foco vuelve; `/salir` avisa «No restauro» y ya no borra el estado al salir |
| `948c123` | 3 | Aprender: un hecho se descarta si ≥ 30 % de sus palabras no están en su cita. Con la salida real de Hermite caen «Sorbona», «matemático francés», «mentor», «Universidad de París»… y quedan nacimiento y lugar |
| `5113aa0` | 4 | `/m plan` avisa de que su id es del plan; `/m hacer` dice «Corrida <id>»; `/m retomar <id del plan>` da un mensaje claro |
| `452ebe5` | 5 | «borra <ruta>» → «Asia no borra archivos»; «Diff:» vacío → «(archivo nuevo)»; «añade una línea» sin texto pregunta cuál; MCP: «¿Creo la rama «X» en el repositorio «Y»?» |
| `eb60a27` | 6 | `docs/planes/LAB_TRIAGE.md` (sin tocar código) |
| `0fa0185` | revisión final (Opus) | La pregunta de rama de MCP solo vale para `create_branch`, solo para el repo y solo con nombres de rama válidos; el foco de Z4 se toma antes de restaurar; el modelo escribe la afirmación en el idioma de la cita; rutas con `\` |

Documentos: `PRUEBAS_SEMANA.md` y `2_0_FALTA.md` actualizados (sin marcar nada como hecho a mano). El primero ya traía
tus cambios de sangría sin commitear; van en el mismo commit de documentos.

## Pytest

| Corrida | Resultado |
|---|---|
| Flag apagado, completo (sobre `f056967`) | **6470 passed, 2 skipped, rc=0** (31 min 48 s) — `logs/noche_pytest_apagado.txt` |
| `--asia-2-0`, completo (sobre `0fa0185`, el último commit) | **6477 passed, 2 skipped, rc=0** (31 min 44 s) — `logs/noche_pytest_2_0.txt` |
| Nota | el completo con flag apagado es anterior a `0fa0185`; de ese commit solo corrí las pruebas dirigidas (374 passed, 1 skipped) y el completo con flag |

## Qué volver a probar a mano

- **Z4 5-6** (maximizada): ahora, si tras restaurar sigue normal, se maximiza con `SW_SHOWMAXIMIZED` y se devuelve el foco
  a la terminal. Solo probado con ventanas falsas: no sé la causa real en Windows. Si sigue fallando, dime app y
  mensaje (`Que no volvieron maximizadas: N`).
- **Z4 9** (`/salir`): `/silencio`, `s`, `/salir` debe decir «No restauro: dejo N…»; al reabrir, «¿Restauro?». El aviso
  ya no depende de que el silencio siga encendido ni borra `minimizadas.json`.
- **Delegado**: (1) si tu carpeta de usuario tiene un `.git`, `/delegar` y `--iniciar-sesion` se niegan: bórralo;
  (2) la sesión arranca en auto mode: con Claude Code real, comprueba en `hook.jsonl` que sigue viendo cada llamada;
  (3) con una delegación sin cambios debe decir «No hubo cambios»; con cambios, ya no pregunta «¿Lo fusiono?», solo da
  la orden.
- **Wikipedia** (punto 3 de la semana): repetir Hermite con red; ahora salen menos hechos.
- **MCP** (9): la escritura de rama pregunta con la redacción nueva.

## Decisiones que te quedan

1. **¿Lo fusiono?**: lo quité en vez de hacerlo contestable, porque Asia nunca fusiona (decisión de B6). ¿Prefieres una
   pregunta real «¿te doy la orden?», o dejarlo así?
2. **Umbral de la cita** (70 % de las palabras): estricto; descarta también cosas ciertas que la cita dice con otras
   palabras (p. ej. «nació en Zwolle» con una cita que solo da la fecha). ¿Más suave?
3. **`.bandit`**: no existe y el adaptador no lo pasa. ¿Se respeta (cambio de código) y se excluye `test/`? Ver `LAB_TRIAGE.md`.
4. **Excluir `test/` de los buscadores de secretos** o bajarlos a «baja»: hoy 39 de los 163 altos son claves falsas
   de las pruebas.
5. Dos líneas para mirar a ojo (no las abrí): `config/defaults.json:25` y `core/maraton/runner.py:58`.
6. Menores que Opus dejó sin arreglar: repos bare no se detectan como repos git; un hook que falla antes de entrar
   en su `try` falla abierto (Claude Code solo bloquea con código 2).
7. Mis dos revisiones de Opus encontraron fallos reales en mi propio código (un `.git` propio que bloqueaba para siempre
   y una pregunta MCP que podía mentir sobre `push_files`): conviene que el siguiente cambio de permisos también pase por Opus.

## Quién hizo qué

Sonnet 5.5: todo el código, pruebas y documentos. Opus 5.5: revisión de seguridad del punto 1 y revisión final de todo.
Haiku: no se usó. Una pregunta que quedó sin hacer: ninguna; las decisiones menores van arriba.

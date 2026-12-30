# Inventario de ramas

**No se borró nada.** Este inventario es solo lectura: no hubo fetch, push, borrado, fusión ni renombrado.
Fecha del inventario: 2026-12-30.

- Comparación contra `integracion-x2` (`3ff74d2`) y `arreglos-2-1` (`11888dc`).
- Excluidas: `noche/*` y `noche-30dic` (de esta maratón).
- "Sueltos" = commits alcanzables desde la rama que no están ni en `integracion-x2` ni en `arreglos-2-1`.
- "Equiv." = sueltos cuyo parche ya está aplicado en `arreglos-2-1` (`git cherry`, líneas «-»).
- Generado con un script de shell a partir de git (no a mano).

Resumen: A) 34 para borrar · B) 0 con commits sueltos · C) 5 no tocar · D) 18 remotas (origin/*).

## A) Se pueden borrar (contenidas en integracion-x2 o arreglos-2-1)

| Rama | Último commit | ¿En integracion-x2? | ¿En arreglos-2-1? | Origin | Comando |
|---|---|---|---|---|---|
| `2.0-fable` | 2026-11-17 | sí | sí | sin copia en origin | `git branch -d 2.0-fable` |
| `2.0-fable-f1` | 2026-11-16 | sí | sí | sin copia en origin | `git branch -d 2.0-fable-f1` |
| `2.0-fable-f2` | 2026-11-16 | sí | sí | sin copia en origin | `git branch -d 2.0-fable-f2` |
| `2.0-fable-f6` | 2026-11-16 | sí | sí | sin copia en origin | `git branch -d 2.0-fable-f6` |
| `2.0-fable-t` | 2026-11-17 | sí | sí | sin copia en origin | `git branch -d 2.0-fable-t` |
| `2.0-maraton2` | 2026-11-12 | sí | sí | sin copia en origin | `git branch -d 2.0-maraton2` |
| `2.0-permisos` | 2026-11-11 | sí | sí | sin copia en origin | `git branch -d 2.0-permisos` |
| `2x-maraton` | 2026-12-16 | sí | sí | igual a origin | `git branch -d 2x-maraton` |
| `2x-trabajo` | 2026-12-14 | sí | sí | sin copia en origin | `git branch -d 2x-trabajo` |
| `auditor-api-real` | 2026-12-19 | sí | sí | igual a origin | `git branch -d auditor-api-real` |
| `avatar-boxer` | 2026-12-19 | sí | sí | sin copia en origin | `git branch -d avatar-boxer` |
| `b8-flag` | 2026-12-14 | sí | sí | sin copia en origin | `git branch -d b8-flag` |
| `cifrado` | 2026-12-17 | sí | sí | igual a origin | `git branch -d cifrado` |
| `escritorio-app` | 2026-12-29 | sí | sí | igual a origin | `git branch -d escritorio-app` |
| `experimento/palabras-clave` | 2026-12-07 | sí | sí | sin copia en origin | `git branch -d experimento/palabras-clave` |
| `integracion-2-1` | 2026-12-22 | sí | sí | sin copia en origin | `git branch -d integracion-2-1` |
| `lab-artex-auditor` | 2026-12-18 | sí | sí | sin copia en origin | `git branch -d lab-artex-auditor` |
| `lab-artex-runbook` | 2026-12-18 | sí | sí | sin copia en origin | `git branch -d lab-artex-runbook` |
| `lab-estandares` | 2026-12-18 | sí | sí | sin copia en origin | `git branch -d lab-estandares` |
| `lab-fuente` | 2026-12-18 | sí | sí | igual a origin | `git branch -d lab-fuente` |
| `laboratorio-plus` | 2026-12-18 | sí | sí | igual a origin | `git branch -d laboratorio-plus` |
| `laboratorio-revisar` | 2026-12-20 | sí | sí | igual a origin | `git branch -d laboratorio-revisar` |
| `lote-b1` | 2026-12-25 | sí | sí | sin copia en origin | `git branch -d lote-b1` |
| `maraton-2x` | 2026-12-19 | sí | sí | sin copia en origin | `git branch -d maraton-2x` |
| `noche-17dic` | 2026-12-17 | sí | sí | igual a origin | `git branch -d noche-17dic` |
| `noche-2026-11-11` | 2026-11-11 | sí | sí | sin copia en origin | `git branch -d noche-2026-11-11` |
| `pre-2.0-flag` | 2026-12-06 | sí | sí | sin copia en origin | `git branch -d pre-2.0-flag` |
| `pre-merge-2.0` | 2026-11-27 | sí | sí | igual a origin | `git branch -d pre-merge-2.0` |
| `proveedores-claude` | 2026-12-17 | sí | sí | igual a origin | `git branch -d proveedores-claude` |
| `secretos-ou` | 2026-12-14 | sí | sí | sin copia en origin | `git branch -d secretos-ou` |
| `splus` | 2026-12-16 | sí | sí | igual a origin | `git branch -d splus` |
| `x2-conectar` | 2026-12-20 | sí | sí | igual a origin | `git branch -d x2-conectar` |
| `x2-escritorio` | 2026-12-21 | sí | sí | igual a origin | `git branch -d x2-escritorio` |
| `x2-modo-codigo` | 2026-12-22 | sí | sí | igual a origin | `git branch -d x2-modo-codigo` |

Nota: `git branch -d` solo borra si la rama está fusionada en la rama en la que se ejecuta. Si git la rechaza, comprobar a mano con `git merge-base --is-ancestor RAMA integracion-x2` antes de usar `-D`. Ninguno de estos comandos se ha ejecutado.

## B) Tienen commits sueltos (no borrar sin mirar)

| Rama | Último commit | Sueltos | Equiv. ya en arreglos-2-1 | Origin | Asuntos de los sueltos (máx. 5) |
|---|---|---|---|---|---|

## C) No tocar

| Rama | Último commit | Motivo | Origin |
|---|---|---|---|
| `arreglos-2-1` | 2026-12-29 | base de arreglos | igual a origin |
| `integracion-x2` | 2026-12-29 | rama de integracion | igual a origin |
| `main` | 2026-12-23 | rama principal | adelantada: local +1, origin al día |
| `wake-v03` | 2026-11-13 | worktree abierto: C:/asia-wake | sin copia en origin |
| `x2-puntos` | 2026-12-29 | worktree abierto: C:/asia-x2 | igual a origin |

## D) Remotas (origin/*)

| Rama remota | Último commit | ¿En integracion-x2? | ¿En arreglos-2-1? | Estado | Copia local |
|---|---|---|---|---|---|
| `origin/2x-maraton` | 2026-12-16 | sí | sí | contenida | local: mismo commit |
| `origin/arreglos-2-1` | 2026-12-29 | no | sí | contenida | local: mismo commit |
| `origin/auditor-api-real` | 2026-12-19 | sí | sí | contenida | local: mismo commit |
| `origin/cifrado` | 2026-12-17 | sí | sí | contenida | local: mismo commit |
| `origin/escritorio-app` | 2026-12-29 | sí | sí | contenida | local: mismo commit |
| `origin/integracion-x2` | 2026-12-29 | sí | sí | contenida | local: mismo commit |
| `origin/lab-fuente` | 2026-12-18 | sí | sí | contenida | local: mismo commit |
| `origin/laboratorio-plus` | 2026-12-18 | sí | sí | contenida | local: mismo commit |
| `origin/laboratorio-revisar` | 2026-12-20 | sí | sí | contenida | local: mismo commit |
| `origin/main` | 2026-12-23 | sí | sí | contenida | local: difiere |
| `origin/noche-17dic` | 2026-12-17 | sí | sí | contenida | local: mismo commit |
| `origin/pre-merge-2.0` | 2026-11-27 | sí | sí | contenida | local: mismo commit |
| `origin/proveedores-claude` | 2026-12-17 | sí | sí | contenida | local: mismo commit |
| `origin/splus` | 2026-12-16 | sí | sí | contenida | local: mismo commit |
| `origin/x2-conectar` | 2026-12-20 | sí | sí | contenida | local: mismo commit |
| `origin/x2-escritorio` | 2026-12-21 | sí | sí | contenida | local: mismo commit |
| `origin/x2-modo-codigo` | 2026-12-22 | sí | sí | contenida | local: mismo commit |
| `origin/x2-puntos` | 2026-12-29 | sí | sí | contenida | local: mismo commit |


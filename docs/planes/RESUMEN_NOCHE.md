# Resumen del maratón (8-dic, quinto)

El anterior: `RESUMEN_NOCHE_2026-12-08_5.md`. Sin push, sin instalar ni descargar, ningún flag encendido.

## Pytest (en `2f362cc`)

| Corrida | Resultado |
|---|---|
| Completo sin flag | 7161 passed, 2 skipped, rc=0 |
| Completo con `--asia-2-0` | 7161 passed, 2 skipped, rc=0 |

Después solo cambiaron documentos. `logs/permisos.jsonl` sigue en 717 líneas.

## Revisión de Opus (punto 1): 7 hallazgos, un commit cada uno

| Gravedad | Hallazgo | Arreglo |
|---|---|---|
| Alta | El delegado podía apagar su hook o darse permisos con `.claude/settings.local.json` | `--setting-sources user`, `disableAllHooks: false`; no escribe ni deja en su rama configuración de agentes o del editor |
| Media | Un flujo NTFS en una skill aprobada no cambiaba el hash | El nombre del script no admite «:» |
| Media | PowerShell salía con `\Users\…`, `HKCU:` o `Env:` | El hook lo niega |
| Baja | El hook dejaba pasar herramientas desconocidas | Lista cerrada |
| Baja | `/cli aprobar` entraba en junctions | El recorrido las poda |
| Baja | Lo que corría podía no ser lo aprobado | Al sandbox va una copia con el hash aprobado; los enlaces duros no pasan |
| Baja | Un token en la URL de una dependencia salía en la auditoría | Se quita |

Limpio según Opus: `comun.puerta`, los flags, el motor para `/cli` y `/skills`, `servidor.py` (O1), la normalización de
voz (sin regex lentas) y `voz_manos.py`.

## Otros puntos

- 2: si el micrófono falla o no entrega audio, «Oye Asia» avisa una vez y lo anota en la bitácora.
- 3: `coverage` no está instalado. Medí qué funciones se llaman durante las pruebas en una parte de `core/` (no toda).
  Sin red ni hardware solo quedaban dos sin ejecutar, ya con prueba. Quedan las llamadas Win32 de `hide_windows.py`.
- 4: tabla al final de `DECISIONES_PENDIENTES.md`.

## Sin verificar

- Nada con Claude Code real: ni `--setting-sources user`, ni `disableAllHooks`, ni las reglas deny nuevas.
- El micrófono, solo simulado: no se desconectó uno de verdad.
- El sandbox sigue sin existir: la copia aprobada solo se probó con uno falso.

## Decisiones tomadas

- El aviso del micrófono va **sin flag**: arregla un fallo de la voz que ya usas, no es una función nueva.
- El delegado puede leer `CLAUDE.md` y `.claude/`, pero no cambiarlos.
- El delegado sí puede seguir tocando `conftest.py` y `test_*.py`: bloquearlos impediría encargarle pruebas.
- Cambié una aserción de `test_x2_cmd_cli.py`: el sandbox ya no recibe la carpeta original.

## Necesita tu decisión

1. ¿Rechazar también `conftest.py`, `pyproject.toml` y demás autoejecutables en la rama del delegado? Recomendado: no
   rechazar; avisar en el informe (por programar). Revísalos antes de fusionar.
2. ¿Dejas el aviso del micrófono sin flag? Recomendado: sí.
3. Lo abierto de `DECISIONES_PENDIENTES.md`.

## Modelos

Opus 5.5: la revisión del punto 1. Sonnet 5.5: arreglos, pruebas y lo demás.

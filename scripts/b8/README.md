# scripts/b8 · pasos a mano para encender y cerrar 2.0

Lo corres tú, en PowerShell, desde `C:\Asia`. **Ningún script se ha ejecutado**: crean una rama, un commit de revert o una
etiqueta, y eso es tuyo. Ninguno hace push, usa `reset --hard` o escribe en `config\settings.json` ni `memory\`.
Contexto y criterios: [B8_ACTIVACION.md](../../docs/planes/B8_ACTIVACION.md).

Si PowerShell no deja correrlos: `powershell -ExecutionPolicy Bypass -File .\scripts\b8\<script>.ps1 ...` (solo para esa
llamada).

| Orden | Script | Qué hace | Cuándo |
|---|---|---|---|
| 1 | `crear_rama_pre_flag.ps1 -Respaldo D:\respaldo_asia` | respalda `settings.json` y `memory\*.json` fuera del repo, crea la rama `pre-2.0-flag`, corre pytest | Asia cerrada; antes de tocar `defaults.json` |
| 2 | (a mano) | `"asia_2_0": true` en `config/defaults.json` y `test_flag_apagado_por_defecto`, **un solo commit**; lo apruebas tú | tras el paso 1 y con los criterios cumplidos |
| 3 | `bateria.ps1` | 2 pytest completos y 17 check_* locales en `logs\b8_bateria.txt` (un solo archivo) | **antes** del commit del paso 2 (flag apagado) y **otra vez después** (flag encendido): los 3 pytest de B8 |
| 4 | `ensayar_vuelta_atras.ps1` | guía y comprueba la vuelta atrás rápida (`false` en `settings.json`, luego sin la clave) | tras el paso 2, antes de etiquetar |
| 5 | `etiquetar_v2_0.ps1` | crea la etiqueta local `v2.0` si todo cuadra (main limpio, sin `PLAN.md`, flag en defaults, sin la clave en tu settings) | al final |
| – | `vuelta_atras_completa.ps1 -Commit <hash>` | `git revert` del commit que encendió el flag, compara con `pre-2.0-flag` y corre pytest | solo si hay que deshacer, después de la vuelta rápida |

## Notas

- `bateria.ps1` no corre lo que sale a la red o gasta tu plan (`check_delegar`, `check_pip_audit`, `check_aprender --real`,
  `check_mcp`): van a mano, con PRUEBAS_SEMANA.md. Se niega a pisar un archivo de salida existente. Antes de cada
  check descarga con `ollama stop` lo que quede cargado y lo salta si `ollama ps` no se vacía en 60 s. Opciones: `-SoloChecks`, `-SoloPytest`, `-Salida`.
- El `rc` del resumen solo dice que el script terminó bien: el número de cada check (20/21, 12/20…) hay que compararlo con
  la columna "No puede bajar de" del paso 4 de B8_ACTIVACION.md.
- Si `check_rag` baja, repite esa orden con `"asia_2_0": false` en tu `settings.json` antes de culpar al flag.
- La etiqueta no se sube sola: `git push origin main` y `git push origin v2.0` los haces tú.
- Una cosa no la hace ningún script: quitar o poner la clave `asia_2_0` en tu `settings.json`. (`PLAN.md` ya se borró el 12-dic.)

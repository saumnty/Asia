# Resumen de la noche · 6-dic-2026

Para ti, por la mañana. Sin push, sin instalar ni descargar, sin red real, sin tocar `config/settings.json`, `data/voices` ni
la clave de `config/defaults.json`; ningún bloque marcado «Terminado»; `asia_2_0`, `asia_2_x` y `aprendizaje.activo` apagados;
ningún script de `scripts/b8/` ejecutado. La noche anterior: `RESUMEN_NOCHE_2026-12-05.md`.

## Qué modelo hizo qué

Sonnet 5.5: todo el código, pruebas y documentos. Opus 5.5: solo la revisión final independiente (solo lectura). Sin Haiku.
Decisiones sin preguntar (CLAUDE.md: la noche era desatendida): las recomendadas, anotadas abajo.

## Commits (locales; ninguno hace push)

| Commit | Punto | Qué cambió |
|---|---|---|
| `9ebbedc` | 1a | `INSTALAR_2.0.md` contra el código: pytest ~30 min (no 25), MCP de git y la auditoría de exposición, Brave y SearXNG sin probar, el delegado y un `.git` en tu carpeta, GB de modelos |
| `b9a643c` | 1b | `scripts/b8/bateria.ps1`: 2 pytest (flag según defaults, y `--asia-2-0`) y 17 check_* locales en un solo archivo `logs\b8_bateria.txt`; sin red ni plan; no pisa una salida existente. **No ejecutado** |
| `63700d9` | 1c | `etiquetar_v2_0.ps1` (etiqueta local con 7 condiciones), `vuelta_atras_completa.ps1` (git revert, aborta si hay conflicto), `scripts/b8/README.md` con los pasos. **No ejecutados** |
| `4a6c79b` | 1d | `2_0_FALTA.md` al día, con tabla de tus 11 decisiones |
| `0927503` | 2e | Z4: tras restaurar, cada ventana se recoloca bajo la que tenía encima (`SetWindowPos`, sin activar); límite documentado |
| `29f39ce` | 2f | Aprender: con la página del sujeto, solo cuentan los grupos que la tienen (adiós hechos de alumnos o supervisores). Orden invertido: **sin filtro**, límite documentado |
| `ba08a08` | 2g | MCP: «¿Ejecuto «git_reset» en el repositorio «x»? Puede borrar o descartar cambios.» en vez de «¿Creo repo?» / «¿Borro git_reset?»; también remotos y sin clasificar |
| `e467ae5` | 2h | `.bandit` (test, pruebas, logs, data; sin skips) y el adaptador lo lee: bandit pasa de 7127+ a 72 hallazgos; si excluye todo, queda «desconocido», no «limpio» |
| `e8c9536` | 3 | 2.x `asia_2_x`: estado y onda en `/ventana` |
| `d7cdf64`, `abeb5fa` | 3 | 2.x `asia_2_x`: al abrir una app dice si su ventana apareció (el 2.º arregla que el flag no se leía) |
| `8c1ee37` | 3 | 2.x `asia_2_x`: «¿Quisiste decir…?» y `/ayuda <comando>` |
| `b682482` | extra | Crear o anexar sobre una carpeta ya no lanza `PermissionError`; una ruta de red ya no es «archivo protegido de Asia» |
| `6e70007` | extra | `file_tool` crea y anexa con reemplazo atómico (anexar conserva los bytes de antes) |
| `0bf184d` | extra | El aviso «se ejecuta solo» del parche de `/m` mira también carpetas (`.vscode`, `.github`) |
| `0967098` | docs | Hoja de ruta al día |
| (cierre) | docs | este resumen, `CONTEXTO.md`, y lo que arregle la revisión final |

Diseños de 10 líneas (antes de implementar): `docs/planes/2x_ESTADO_VENTANA.md`, `2x_APPS_VERIFICADAS.md`, `2x_AYUDA.md`.
Rechazados de la parte 3 por no cumplir los criterios: ver «Qué no se hizo».

## Pytest

| Corrida | Resultado |
|---|---|
| Al empezar, flag apagado | 6493 passed, 2 skipped (rc=0, 32 min). Contaminada por ediciones durante la corrida |
| Final, flag apagado | 6635 passed, 2 skipped, **4 failed** (rc=1, 31 min 38 s) |
| Final, `--asia-2-0` | 6635 passed, 2 skipped, **4 failed** (rc=1, 33 min) |

Los 4 fallos eran el mismo: `test/test_scripts_b8.py` (de la noche anterior) listaba *todos* los `.ps1` de `scripts/b8/` y exigía
que fueran solo los dos de la rama pre-flag; mis tres scripts nuevos lo rompían (y escriben/etiquetan a propósito). Arreglado
limitando esa prueba a los dos de siempre (los nuevos tienen sus reglas en `test_b8_scripts.py`); 24 passed en esos dos archivos.
**No repetí los dos pytest completos después de ese arreglo** (solo cambia una prueba): repítelos si quieres el rc=0 completo.
Los arreglos de la revisión (abajo) sí estaban en la corrida final, salvo el último commit de prueba.

## Revisión final (Opus 5.5, solo lectura): 12 hallazgos, todos tratados

Sin hallazgos en: config/ (sin cambios), ningún flag encendido, scripts b8 sin push/rama, `/ayuda` y estado solo con flag.

| # | Qué | Arreglo |
|---|---|---|
| 1 | bandit `-x` compara por subcadena: `exclude = t` saltaba `./tools`, y todo excluido daba falso «limpio» | ningún nombre del repo va a `-x`; la excluida dentro de una carpeta la cambia por sus hijos |
| 2 | un `.bandit` anidado del repo auditado se aplicaba sin avisar (preexistente) | `--ini` a un archivo propio vacío |
| 3 | Z4 podía quitar «siempre encima» al recolocar | las topmost ni se recolocan ni son ancla |
| 4 | anexar a solo lectura dejaba un `.tmp` | se niega antes de crear el temporal; limpia también si falla |
| 5 | anexar por enlace simbólico lo convertía en archivo | escribe en el destino real |
| 6 | repo MCP con espacios/puntos metía texto libre en la pregunta | `[\w.-]{1,80}` |
| 7 | override de la pregunta MCP podía quitar la marca de «código de agente» | no se aplica con esa regla |
| 8 | la negativa por ruta de red ya no iba a la bitácora | se llama a `antes()` igual |
| 9 | franja vacía en la ventanita sin el flag | se muestra con el primer evento «estado» |
| 10 | «Pensando…» pegado si respondía fallaba | `try/finally` |
| 11 | «a la vista» podía ser mentira (minimizada) | «apareció su ventana» |
| 12 | comentario de bateria.ps1 | corregido; `launcher.py:961` (`brain.settings` sin getattr) queda anotado, sin tocar |

Límites que siguen: carrera entre leer y reemplazar al anexar (otro proceso que anexe en medio se pierde); anexar reemplaza el
archivo (pierde ACL/atributos y falla si otro proceso lo tiene abierto sin compartir).


## Qué falló o quedó a medias

- Nada falló dos veces. Un fallo propio atrapado por pruebas: en apps verificadas, un error al mirar las ventanas contaba
  como «No pude abrir» y ni lanzaba la app (corregido antes del commit) y el flag no se leía si Brain no pasaba sus ajustes
  (`abeb5fa`).
- La onda de `/ventana` usa una escala fija (RMS 0,1 = máximo), sin ajustar con tu micrófono ni el audio de la PC.
- El orden de la pila de Z4 es una aproximación sin medir en Windows real.

## Qué no se hizo (y por qué)

- Orden invertido en el filtro de aprender («X fue alumno de Y» al revés): no hay forma simple y fiable sin analizar la frase.
- Z4 «detectar que Zoom/Meet comparte pantalla», Z5, X, O, C, Brave/SearXNG, `check_chat 19/21`, «muéstrame un resumen» →
  `read_file_preview`: necesitan modelo real, red, Windows real o instalar algo, o cambian permisos. Quedan en la hoja de ruta.
- Gitleaks y detect-secrets siguen sin leer el repo (D2): las 39 claves de mentira de `test/` siguen saliendo en el informe.

## Decisiones que necesito de ti

1. Las 11 de `2_0_FALTA.md` (check_m_agente 2/3, `aprendizaje.activo`, aceptaciones de B1 a B4…).
2. `.bandit`: ¿también `pruebas/`? ¿Agrupar las claves falsas de `test/` en el informe?
3. `asia_2_x`: ¿lo pruebas y, si te gusta, pasa a `defaults.json`? (hoy solo en tu `settings.json`).
4. ¿Ejecuto yo `bateria.ps1` cuando quieras (cuesta ~1 h 15 min de máquina y el plan no se gasta)? Tú decides cuándo.

## Qué debo probar a mano

- `scripts\b8\README.md` entero (en orden; ningún script hace push).
- Con `"asia_2_x": true` en tu `settings.json` (luego quítalo): `/silencio`, `/ventana`, escribir algo y `/escucha` con un video
  (línea de estado y onda); «abre chrome / bloc de notas / spotify» (dice si vio la ventana); `/opcions`, `/ayuda /silencio`.
- Z4: ventanas solapadas antes de `/silencio`; tras `/mostrar` deben volver a su orden.
- Wikipedia/Hermite (`check_aprender --real`): ahora solo hechos de la página «Charles Hermite».
- MCP: la escritura pregunta con la redacción nueva (`PRUEBAS_SEMANA.md`, 9).
- `/laboratorio` sobre Asia: el informe debe decir «Respeté el .bandit del repo» y bajar el ruido de bandit.

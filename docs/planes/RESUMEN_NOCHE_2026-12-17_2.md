# Resumen · 17-dic-2026, 2.ª parte (rama `proveedores-claude`, desde `noche-17dic`, sin push)
El resumen anterior quedó en `RESUMEN_NOCHE_2026-12-17.md`.

## Qué hice
| Punto | Qué | Modelo |
|---|---|---|
| 1 | Cliente de Claude por el runner de `/delegar`, solo respuesta (`core/x2/claude_delegado.py`): sin herramientas, sin repo, carpeta vacía, tope 180 s, sin secretos/rutas/nombre, exclusiones, origen en bitácora | Sonnet |
| 2 | `Brain.llamar_manejador` → `cableado.por_niveles` → `tareas.py` en cada manejador; `check_niveles` recorre los 38 | Sonnet |
| 3 | Maestro-alumno: solo respuestas de Claude a lo no sensible (probado con el cliente real y ejecutor falso) | Sonnet |
| 4 | `scripts/x2/probar_claude_real.ps1` (una llamada real, inocua, con tu «si») | Sonnet |
| Revisión | Seguridad: 0 altas, 2 medias, 6 bajas; arregladas 7 (la 8.ª, hash sin sal, no: no lleva contenido) | Opus 5.5 (revisó) · Sonnet (arregló) |
| 5 | pytest completo con y sin `--asia-2-x` | Sonnet, en segundo plano |

## Pruebas
| Corrida | Resultado |
|---|---|
| pytest completo con `--asia-2-x` (`ollama ps` vacío antes) | 8406 pasan, 2 saltadas, rc=0 (51 min) |
| pytest completo sin flag | 8406 pasan, 2 saltadas, rc=0 (55 min) |

Las dos corridas empezaron antes de los commits posteriores (prompt «como Asia», bitácoras de `check_niveles`); esos se probaron aparte: 31 pasan en `test_x2_claude_delegado.py` y 7 en `test_x2_tareas.py`.

## Decisiones tomadas
- Fallo del local = cadena vacía; `None` es charla y no sube.
- Por los manejadores solo sale lo que tecleaste: archivos y proyecto nunca; cualquier fragmento ajeno de la petición (pegado, correo, web) o el modo silencio cortan la subida.
- Lo sensible que sube sin preguntar añade una línea de aviso en ese turno (sugerencia de Opus) y queda en la bitácora.
- Las carpetas temporales van junto a la sesión del delegado y no se envía si hay un `CLAUDE.md` arriba.
- Cliente solo con `"claude"` en `proveedores_2x.externos`; yo no toqué `settings.json`.

## Lo que te toca probar
1. `.venv\Scripts\python.exe test\manual\check_delegar.py --iniciar-sesion` (si aún no tienes la sesión propia).
2. `scripts\x2\probar_claude_real.ps1` (gasta una llamada de tu plan; debe decir `56` y `OK`). Sin verificar hasta entonces: `--tools ""`, `--output-format text` y `--append-system-prompt` con `-p`.
3. Añadir `"claude"` a `proveedores_2x.externos` y probar `/subir codigo …` y `/maestro ejemplos`.
4. Mirar `logs/delegaciones.jsonl` y `logs/external_audit.jsonl` (`origen: claude-code:solo-respuesta`, sin texto).
5. Sugerencia: `/compact` antes del siguiente prompt.

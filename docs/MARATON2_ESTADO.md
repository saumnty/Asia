# Estado del maratón 2 (rama 2.0-maraton2)

Para retomar si se corta. Se actualiza después de cada commit.

| Bloque | Qué | Estado |
|---|---|---|
| 1 | Pruebas de M con guardia (decisión 6) | hecho y revisado por Fable; por defecto pregunta (pregunta 11) |
| 2 | /permisos, /deshacer, /mcp y servidor MCP de solo lectura | hecho y revisado por Fable |
| 3 | Proveedores de modelos (`providers/capa.py`) | hecho (Sonnet), sin revisión de Fable |
| 4 | Programación / recordatorios (`core/programacion.py`) | hecho (Sonnet), sin revisión de Fable (pregunta 15) |
| 5 | Delegar a OpenCode / Claude Code (`core/delegar.py`) | hecho (Sonnet), solo con ejecutor falso, sin revisión de Fable (pregunta 16) |
| 6 | Formatos y Knowledge Manager (`core/formatos.py`, `core/conocimiento.py`) | hecho (Sonnet), sin revisión de Fable (pregunta 17) |
| 7 | Arnés de programación (`core/arnes.py`) | hecho (Sonnet), sin revisión de Fable |

**Commits:**
- `f5c014c`: bloque 1.
- `def3d97`: bloque 2.
- `d0e2fde`: los arreglos de la revisión de Fable (5 hallazgos).
- `2da4381`: bloque 3 (capa de proveedores, 20 pruebas en `test/test_proveedores2.py`).
- Bloque 4 (programación, 43 pruebas en `test/test_programacion.py`).
- El último: bloque 5 (delegar, 34 pruebas en `test/test_delegar.py`).

- Bloque 6: formatos (19 pruebas) y Knowledge Manager (18 pruebas), dos commits.

- Bloque 7: arnés de ediciones pequeñas verificadas (`core/arnes.py`, 50 pruebas en `test/test_arnes.py`). Por defecto, si la verificación falla se revierte y se explica. ruff y mypy no están en el `.venv`: esos pasos se saltan con aviso.

**Después del maratón (2026-11-11):** decisiones 11 a 17 aplicadas; Fable revisó los bloques 3 a 7 (23 hallazgos) y se arreglaron en cinco commits (`0d3b3f0`, `023c5b6`, `176bcc8`, `9a94057`, `3e3af2c`). Último pytest completo: 2740 pasan, 1 saltada, rc=0.

**Siguiente paso exacto:** ninguno de mi parte. Falta que tú revises docs/MARATON2_REPORTE.md (en especial "No arreglado"), fusiones la rama (y borres PLAN.md al fusionar) y hagas el push.

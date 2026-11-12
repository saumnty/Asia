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
| 7 | Resto de 2.x | pendiente (Sonnet) |

**Commits:**
- `f5c014c`: bloque 1.
- `def3d97`: bloque 2.
- `d0e2fde`: los arreglos de la revisión de Fable (5 hallazgos).
- `2da4381`: bloque 3 (capa de proveedores, 20 pruebas en `test/test_proveedores2.py`).
- Bloque 4 (programación, 43 pruebas en `test/test_programacion.py`).
- El último: bloque 5 (delegar, 34 pruebas en `test/test_delegar.py`).

- Bloque 6: formatos (19 pruebas) y Knowledge Manager (18 pruebas), dos commits.

**Siguiente paso exacto:** bloque 7, resto de 2.x sin hardware, con un subagente Sonnet: módulos nuevos detrás del flag `asia_2_0`, probados con tmp_path y sin red, todo por el motor de permisos. Después pytest completo, el commit y este archivo.

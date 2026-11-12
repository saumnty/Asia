# Estado del maratón 2 (rama 2.0-maraton2)

Para retomar si se corta. Se actualiza después de cada commit.

| Bloque | Qué | Estado |
|---|---|---|
| 1 | Pruebas de M con guardia (decisión 6) | hecho y revisado por Fable; por defecto pregunta (pregunta 11) |
| 2 | /permisos, /deshacer, /mcp y servidor MCP de solo lectura | hecho y revisado por Fable |
| 3 | Proveedores de modelos (`providers/capa.py`) | hecho (Sonnet), sin revisión de Fable |
| 4 | Programación / recordatorios | pendiente (Sonnet) |
| 5 | Delegar a OpenCode / Claude Code | pendiente (Sonnet) |
| 6 | Formatos y Knowledge Manager | pendiente (Sonnet) |
| 7 | Resto de 2.x | pendiente (Sonnet) |

**Commits:**
- `f5c014c`: bloque 1.
- `def3d97`: bloque 2.
- `d0e2fde`: los arreglos de la revisión de Fable (5 hallazgos).
- El último: bloque 3 (capa de proveedores, 20 pruebas en `test/test_proveedores2.py`).

**Siguiente paso exacto:** bloque 4 (programación / recordatorios) con un subagente Sonnet: módulos nuevos, detrás del flag `asia_2_0`, probados con tmp_path y reloj falso, acciones con efecto por el motor de permisos. Después pytest completo, el commit y este archivo.

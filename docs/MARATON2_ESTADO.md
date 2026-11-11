# Estado del maratón 2 (rama 2.0-maraton2)

Para retomar si se corta. Se actualiza después de cada commit.

| Bloque | Qué | Estado |
|---|---|---|
| 1 | Pruebas de M aisladas (decisión 6) | hecho; revisión de Fable pendiente |
| 2 | /permisos, /deshacer, /mcp (+ servidor MCP de solo lectura) | código y pruebas listos, sin commit |
| 3 | Proveedores de modelos | pendiente (Sonnet) |
| 4 | Programación / recordatorios | pendiente (Sonnet) |
| 5 | Delegar a OpenCode / Claude Code | pendiente (Sonnet) |
| 6 | Formatos y Knowledge Manager | pendiente (Sonnet) |
| 7 | Resto de 2.x | pendiente (Sonnet) |

**Último commit:** bloque 1 (aislamiento de las pruebas de M).

**Siguiente paso exacto:** pytest completo y commit del bloque 2 (`core/comandos2.py`, `core/permissions/undo.py`, `core/mcp/servidor_archivos.py`, `test/test_comandos2.py`); luego la revisión de Fable de los bloques 1 y 2.

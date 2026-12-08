# Cuaderno del sistema

> **Borrador, se revisa tras v2.0.** Solo los núcleos estables.

| Módulo | Archivo | Código |
|---|---|---|
| Brain | [brain.md](brain.md) | `core/brain.py`, `core/actions/` |
| Permisos (F1) | [permisos.md](permisos.md) | `core/permissions/` |
| Escritura segura | [escritura_segura.md](escritura_segura.md) | `core/atomic_write.py`, `tools/file_tool.py`, `tools/apply_changes_tool.py` |
| M, modo maratón (F3) | [m.md](m.md) | `core/maraton/` |
| Delegado (F4) | [delegado.md](delegado.md) | `core/delegar.py`, `core/delegar_hook.py` |

Léelos en ese orden: los otros dos se apoyan en permisos.

Las funciones clave se explican paso a paso, no cada línea del archivo.

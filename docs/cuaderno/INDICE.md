# Cuaderno del sistema

> **Borrador, se revisa tras v2.0.** Solo los núcleos estables.

| Módulo | Archivo | Código |
|---|---|---|
| Brain | [brain.md](brain.md) | `core/brain.py`, `core/actions/` |
| Permisos (F1) | [permisos.md](permisos.md) | `core/permissions/` |
| Escritura segura | [escritura_segura.md](escritura_segura.md) | `core/atomic_write.py`, `tools/file_tool.py`, `tools/apply_changes_tool.py` |
| Modo confidencial | [confidencial.md](confidencial.md) | `core/confidential.py`, `core/provenance.py`, `providers/provider_router.py` |
| M, modo maratón (F3) | [m.md](m.md) | `core/maraton/` |
| Delegado (F4) | [delegado.md](delegado.md) | `core/delegar.py`, `core/delegar_hook.py` |
| Voz (J1–J3, Z3) | [voz.md](voz.md) | `core/voice/`, `core/actions/voice.py` |
| Memoria y biblioteca (RAG) | [memoria_rag.md](memoria_rag.md) | `memory/`, `core/rag/`, `tools/rag_tool.py` |
| Ventanas (Z4) | [ventanas_z4.md](ventanas_z4.md) | `core/hide_windows.py`, `core/actions/hide.py` |

Léelos en ese orden: Brain da el mapa; permisos, escritura y confidencial son las tres barreras; M y delegado se apoyan en ellas. Voz, memoria y ventanas se leen sueltos.

```
 tú ──► launcher ──► Brain ──► acciones ──► herramientas
                       │           │             │
                       │           │             └─► escritura segura
                       │           └─► motor de permisos ◄── M, delegado, 2.x
                       └─► router ──► modo confidencial ──► local / externo
```

En los núcleos se explica línea por línea el camino principal de cada función clave, no cada línea del archivo.

# Cuaderno del sistema

> **Borrador, revisar tras v2.0.** Los núcleos están explicados a mano; las siete últimas filas (12-dic) salen de los comentarios del código.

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
| Terminal e intención | [terminal.md](terminal.md) | `launcher.py`, `core/commands.py`, `core/intent_engine.py` |
| Modelos y proveedores | [proveedores.md](proveedores.md) | `providers/`, `core/gastos/` |
| Herramientas | [herramientas.md](herramientas.md) | `tools/` |
| Web y autoaprendizaje (F6) | [web_aprendizaje.md](web_aprendizaje.md) | `core/web/`, `core/aprendizaje/` |
| Laboratorio y MCP | [laboratorio_mcp.md](laboratorio_mcp.md) | `core/laboratorio/`, `core/mcp/` |
| Recordatorios | [programacion.md](programacion.md) | `core/programacion.py` |
| Piezas de 2.x | [x2.md](x2.md) | `core/x2/` |

Léelos en ese orden: Brain da el mapa; permisos, escritura y confidencial son las tres barreras; M y delegado se apoyan en ellas. Voz, memoria y ventanas se leen sueltos.

```
 tú ──► launcher (terminal.md) ──► Brain ──► acciones ──► herramientas
            │                        │           │             │
            └─► voz                  │           │             ├─► escritura segura
                                     │           │             └─► biblioteca (RAG)
                                     │           └─► motor de permisos ◄── M, delegado, MCP, Laboratorio, web, 2.x
                                     │                        └─► recordatorios y gastos
                                     └─► router (proveedores.md) ──► modo confidencial ──► local / externo
```

En los núcleos se explica línea por línea el camino principal de cada función clave, no cada línea del archivo.

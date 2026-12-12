# Cuaderno: herramientas (`tools/`)

> **Borrador, revisar tras v2.0.** Describe el código del 12-dic. Las tablas salen de los comentarios del propio código. Si no coincide, manda el código.

## Qué hace

Lo que las acciones usan para tocar tu equipo: leer archivos, abrir apps, proponer cambios, correr código en un venv desechable, buscar en la biblioteca y revisar código con citas comprobables.

## Archivo por archivo

| Archivo | Para qué |
|---|---|
| `tools/tool_registry.py` | Crea y entrega cada herramienta una sola vez |
| `tools/file_tool.py` | Leer, listar, crear y anexar archivos con sus protecciones |
| `tools/apply_changes_tool.py` | El cambio pendiente: diff, confirmar y reemplazo atómico |
| `tools/app_tool.py` | Abrir apps conocidas y decir si apareció su ventana |
| `tools/app_resolver.py` | Traducir el nombre que dijiste a una app instalada |
| `tools/sandbox.py` | Ejecución de código en un venv desechable, solo con la biblioteca estándar. |
| `tools/run_command.py` | Ejecutar comandos del proyecto con permiso del motor (fase F2). |
| `tools/import_check.py` | Imports del código generado: que existan y estén permitidos (ast, sin LLM). |
| `tools/write_safety.py` | Regla determinista (ast, sin LLM): leer un archivo y reescribirlo con "w". |
| `tools/review_findings.py` | Hallazgos de revisión con cita verificable. |
| `tools/debug_context.py` | Contexto de debug_project con presupuesto de tokens, y citas comprobadas. |
| `tools/rag_tool.py` | `/buscar`: recuperar fragmentos y verificar las citas |

## Funciones clave

- **`sandbox.SandboxRunner.run`** (`tools/sandbox.py:124`): Crea un venv sin pip en una carpeta temporal, corre el script con límite de tiempo y la borra. No es un sandbox de seguridad.
- **`run_command.ejecutar`** (`tools/run_command.py:174`): nivel: para subirlo (lo que se sabe que usa la red); detalle: lo que acompaña a la pregunta; entorno: variables que se suman al entorno mínimo (las pone Asia, nunca el comando).
- **`write_safety.find_truncating_rewrites`** (`tools/write_safety.py:136`): Escrituras con "w" sobre un archivo que el script leyó antes.
- **`review_findings.verify_findings`** (`tools/review_findings.py:215`): Separa los hallazgos cuya cita existe en el archivo de los descartados.

## Cómo se conecta

Las acciones de `core/actions/` las piden al `ToolRegistry`. La escritura pasa por [escritura_segura.md](escritura_segura.md) y por [permisos.md](permisos.md).

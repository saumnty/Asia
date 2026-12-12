# Cuaderno: Laboratorio (F7) y cliente MCP (N)

> **Borrador, revisar tras v2.0.** Describe el código del 12-dic. Las tablas salen de los comentarios del propio código. Si no coincide, manda el código.

## Qué hace

El Laboratorio corre analizadores sobre un repo permitido y deja un informe priorizado, sin llamar «limpio» a lo que no revisó. El cliente MCP usa solo los servidores de tu lista; leer es libre y escribir pregunta.

## Archivo por archivo

| Archivo | Para qué |
|---|---|
| `core/laboratorio/reporte.py` | Reporte priorizado del laboratorio: docs/laboratorio/<repo>-<fecha>.md. |
| `core/laboratorio/adaptadores.py` | Adaptadores del laboratorio: una herramienta = detectar, comando, normalizar. |
| `core/laboratorio/exposicion.py` | Auditoría de lo que git sigue (decisión R3; idea y chequeos del parche 3 de rea). |
| `core/mcp/client.py` | Cliente MCP por stdio (fase N, sin dependencias): JSON-RPC 2.0, un mensaje JSON por línea. |
| `core/mcp/tools.py` | Herramientas MCP con el motor de permisos (fase N): lista de servidores permitidos, nivel por herramienta, bitácora de cada llamada y resultados tratados como dato, nunca como instrucción. |
| `core/mcp/servidor_archivos.py` | Servidor MCP de solo lectura de archivos, limitado a una carpeta (decisión 7 del maratón). |

## Funciones clave

- **`reporte.analizar`** (`core/laboratorio/reporte.py:139`): Corre los adaptadores instalados sobre un repo permitido y escribe el reporte (con permiso del motor).
- **`exposicion.puerta_git`** (`core/laboratorio/exposicion.py:426`): "" si el MCP de git puede trabajar sobre el repositorio de `carpeta` (git sube desde una subcarpeta hasta su raíz); si no, por qué: chequeo y archivo, nunca el valor, y qué hacer. Sin caché: cada llamada mira el repo como está (un git_add o un git_commit del propio MCP lo cambia).
- **`client.StdioClient`** (`core/mcp/client.py:47`): Habla JSON-RPC 2.0 con un servidor MCP por stdio, un mensaje por línea.
- **`tools.MCPHub`** (`core/mcp/tools.py:271`): Los servidores permitidos y sus herramientas: pide permiso según el nivel de cada una y marca el resultado como dato.

## Cómo se conecta

Se llaman con `/laboratorio` y `/mcp` (`core/comandos2.py`), detrás de `asia_2_0` y del motor de [permisos.md](permisos.md).

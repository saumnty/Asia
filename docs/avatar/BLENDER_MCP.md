# MCP de Blender (para trabajar el avatar)

Deja que Claude Code maneje tu Blender abierto. Es una herramienta de desarrollo: **Asia no la usa ni la necesita**.

## Qué es cada pieza

| Pieza | Qué es | Dónde queda |
|---|---|---|
| `mcp-for-blender` 2.7.1 | El servidor MCP. Es el proyecto `blender-mcp` de ahujasid con su nombre nuevo (el `blender-mcp` 2.0.0 de PyPI solo lo instala). 315 KB más dependencias. | Caché de `uv`, aislado de `.venv` |
| `addon.py` (494 KB) | El complemento de Blender. Idéntico al que trae el paquete 2.7.1. | `%APPDATA%\Blender Foundation\Blender\5.3\scripts\addons\blender_mcp.py` |

## Instalación (una vez)

Requisitos: Blender 5.3 y `uv`.

1. Descarga `https://raw.githubusercontent.com/ahujasid/blender-mcp/main/addon.py` y cópialo como `blender_mcp.py` en la
   carpeta de complementos de la tabla.
2. Registra el servidor en Claude Code, desde `c:\Asia` (queda solo para ti, en `~/.claude.json`):

   ```powershell
   claude mcp add blender -s local -e DISABLE_TELEMETRY=true -e BLENDERMCP_NO_UPDATE_CHECK=1 -- uvx mcp-for-blender==2.7.1
   ```

   Con la extensión de VS Code, `claude` no está en el PATH: es
   `~\.vscode\extensions\anthropic.claude-code-<versión>\resources\native-binary\claude.exe`.

## Cada vez que lo quieras usar

```powershell
$env:DISABLE_TELEMETRY="true"; $env:BLENDERMCP_NO_UPDATE_CHECK="1"
& "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" --python scripts\avatar\iniciar_blender_mcp.py
```

El script activa el complemento y enciende el servidor en `localhost:9876`. Después abre una conversación **nueva** de
Claude Code (las herramientas MCP se cargan al empezar) y comprueba con `/mcp` que `blender` aparece conectado. Al
cerrar Blender, el servidor se apaga.

## Seguridad y privacidad

- El servidor **ejecuta cualquier código Python** que le llegue por el puerto local, con tus permisos. Por eso el script
  apaga el arranque automático: solo está encendido cuando lo lanzas así.
- Telemetría apagada en las dos puntas (preferencia del complemento y `DISABLE_TELEMETRY`), igual que la búsqueda de
  actualizaciones.
- El complemento trae herramientas que salen a la red o cuestan dinero (generar 3D, imágenes o video, renderizar en la
  nube, buscar recursos en Poly Haven, Sketchfab…). Para este avatar solo se usó `execute_blender_code`.
- Si tenías otro Blender abierto mientras se instaló, al cerrarlo puede guardar sus preferencias encima y desactivar el
  complemento. El script lo vuelve a activar solo.

## Quitarlo

```powershell
claude mcp remove blender -s local
Remove-Item "$env:APPDATA\Blender Foundation\Blender\5.3\scripts\addons\blender_mcp.py"
```

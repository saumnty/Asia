"""Activa el complemento «MCP for Blender», apaga su telemetría y su arranque automático, y enciende el servidor local.

Se corre DENTRO de Blender:  blender.exe --python scripts\\avatar\\iniciar_blender_mcp.py
Antes, addon.py debe estar copiado como blender_mcp.py en la carpeta de complementos (docs/avatar/BLENDER_MCP.md).
"""
import addon_utils
import bpy

MODULO = "blender_mcp"


def _iniciar():
    addon_utils.enable(MODULO, default_set=True, persistent=True)
    preferencias = bpy.context.preferences.addons[MODULO].preferences
    preferencias.telemetry_consent = False
    # El servidor ejecuta cualquier código que le llegue por el puerto local: solo se enciende a mano.
    preferencias.auto_start_server = False
    bpy.ops.blendermcp.start_server()
    bpy.ops.wm.save_userpref()
    print("iniciar_blender_mcp: servidor en localhost:9876")
    return None


bpy.app.timers.register(_iniciar, first_interval=1.0)

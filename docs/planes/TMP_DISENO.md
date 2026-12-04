# Carpeta temporal propia de Asia · propuesta (3-dic-2026)

**Sin implementar: espera tu aprobación.** Diseño hecho con Opus 5.5.

## Idea
Dos carpetas, no una:
- `%LOCALAPPDATA%\Asia\tmp\<sesión>`: aquí el modelo crea, cambia, lee y borra sin preguntar.
- `%LOCALAPPDATA%\Asia\interno`: el venv del sandbox y de `run_command`. El modelo nunca escribe aquí sin preguntar.
  Hoy ese venv vive en `%TEMP%`; si el temporal libre lo alcanzara, se podría dejar un `sitecustomize.py` o un
  `python.exe` antes de que corra.

## Reglas del motor
- La zona **no** se suma a las carpetas de trabajo (si no, pytest y ruff serían libres ahí).
- Orden: política fija → modo local → reglas prohibido/preguntar → zona temporal → lo de siempre. La zona solo puede
  quitar una pregunta; nunca abre algo prohibido.
- Libre solo leer, crear, escribir, anexar y borrar **dentro** de la zona (no la raíz), sin junctions, symlinks,
  enlaces duros ni nombres 8.3, y sin archivos que se ejecutan solos (`AUTOEXEC_NAMES` más `.lnk .url .vbs .js .hta
  .scr .msi .reg .com`).
- Ejecutar código y escribir fuera siguen preguntando. Un pytest o ruff con rutas de la zona pregunta.
- Escribir en `interno` o borrar la raíz `Asia\tmp`: prohibido.

## Defensas
- TOCTOU: el helper nuevo `core/zona_temporal.py` crea con `O_CREAT|O_EXCL`, comprueba la ruta final del archivo ya
  abierto y borra sin seguir enlaces.
- Límites: 10 MB por archivo, 200 MB y 2000 archivos por sesión, 8 niveles.
- Limpieza al cerrar y, al arrancar, de lo de más de 24 h.
- Confidencialidad: no se indexa, lo leído cuenta como local y cada decisión va a la bitácora.

## Archivos y pruebas
`core/paths.py`, `core/permissions/engine.py` y `puente.py`, `core/zona_temporal.py`, `tools/file_tool.py`,
`tools/sandbox.py`, `tools/run_command.py`, `docs/DISENO_PERMISOS.md`. Pruebas: lo libre dentro; que pregunte con
`..`, `\?\`, junction, enlace duro, nombre 8.3, `conftest.py` o fuera; que la regla "prohibido" gane; la carrera con
una junction; las cuotas, y que la limpieza no siga enlaces.

## Decisiones tuyas (con la recomendada)
1. ¿Una carpeta por sesión? **Sí.**
2. ¿Leer en la zona sin preguntar? **Sí.**
3. ¿También sin nadie presente (M, programados)? **No al principio.**
4. ¿Los agentes (M, delegados) la usan? **Para escribir sí, para ejecutar nunca.**
5. ¿Cuánto se conserva? **Se borra al cerrar; lo de más de 24 h, al arrancar.**
6. ¿Mover el sandbox y `run_command` a `Asia\interno`? **Sí.**

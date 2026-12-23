# UNA llamada REAL a Claude por tu plan de Claude Code (modo solo respuesta). GASTA tu plan. La corres tú.
# Pregunta inocua y fija (7 por 8). Pide tu «si» escrito. No enciende ningún flag ni toca config\settings.json.
# Antes (una vez): .venv\Scripts\python.exe test\manual\check_delegar.py --iniciar-sesion
$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $raiz
& "$raiz\.venv\Scripts\python.exe" -I "$raiz\test\manual\probar_claude_real.py" @args
exit $LASTEXITCODE

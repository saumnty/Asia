# Z5 · traducción en vivo. Simulada por defecto; con --real --audio ruta.wav usa Whisper y qwen3 locales.
# Uso: scripts\x2\probar_traduccion_vivo.ps1 --timing   |   ... --real --audio C:\ruta\ingles.wav
$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $raiz
& "$raiz\.venv\Scripts\python.exe" -I "$raiz\test\manual\probar_traduccion_vivo.py" @args
exit $LASTEXITCODE

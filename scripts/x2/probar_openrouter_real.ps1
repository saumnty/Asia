# UNA pregunta REAL a OpenRouter con un modelo :free (sin gasto; 1 pedido del día). La corres tú. Pide tu «si» escrito.
# Antes: $env:OPENROUTER_API_KEY = "tu clave"   (solo en esta ventana; nunca en settings ni en logs)
$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $raiz
& "$raiz\.venv\Scripts\python.exe" -I "$raiz\test\manual\probar_openrouter_real.py" @args
exit $LASTEXITCODE

# UNA consulta REAL a Brave (1 de las 1000 gratis al mes). La corres tú. Pide tu «si» escrito.
# Antes: $env:BRAVE_API_KEY = "tu clave"   (solo en esta ventana; nunca en settings ni en logs)
$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $raiz
& "$raiz\.venv\Scripts\python.exe" -I "$raiz\test\manual\probar_brave_real.py" @args
exit $LASTEXITCODE

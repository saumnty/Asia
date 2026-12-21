# Opcional: envolver la app de Asia (core/x2/escritorio_web) en una ventana propia con pywebview.
# NO instala nada si no pasas -Si. Sin -Si solo dice qué haría y cuánto pesa.
#   .\scripts\x2\instalar_pywebview.ps1          -> informa
#   .\scripts\x2\instalar_pywebview.ps1 -Si      -> instala pywebview en .venv (pip, ~1-2 MB + dependencias de Windows: pythonnet/clr-loader, ~10 MB)
#   .\scripts\x2\instalar_pywebview.ps1 -Quitar  -> lo desinstala
# Después: .venv\Scripts\python.exe -m core.x2.escritorio_ventana   (con el servicio encendido: /servidor encender)
param([switch]$Si, [switch]$Quitar)
$ErrorActionPreference = "Stop"
$py = Join-Path $PSScriptRoot "..\..\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { Write-Host "No encuentro .venv\Scripts\python.exe"; exit 1 }
if ($Quitar) { & $py -m pip uninstall -y pywebview; exit $LASTEXITCODE }
if (-not $Si) {
    Write-Host "Instalaría pywebview con pip en el entorno de Asia (usa WebView2, que ya trae Windows 11)."
    Write-Host "Peso aproximado: pocos MB. Para seguir: .\scripts\x2\instalar_pywebview.ps1 -Si"
    exit 0
}
& $py -m pip install pywebview
if ($LASTEXITCODE -eq 0) { Write-Host "Listo. Abre la ventana con: .venv\Scripts\python.exe -m core.x2.escritorio_ventana" }
exit $LASTEXITCODE

# Examen local de Asia: 30 pedidos contra tu Ollama, sin efectos reales. Instrucciones: scripts\examen\LEEME.md
#   .\scripts\examen\examen_qwen.ps1                 todo el examen
#   .\scripts\examen\examen_qwen.ps1 -Solo codigo    una categoría
#   .\scripts\examen\examen_qwen.ps1 -Simulado       modelo falso: comprueba el script sin Ollama
param(
    [ValidateSet("charla", "fecha", "apps", "archivos", "buscar", "recordatorios", "codigo", "quien")]
    [string]$Solo,
    [switch]$Simulado
)

$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$py = Join-Path $raiz ".venv\Scripts\python.exe"

if (-not (Test-Path $py)) {
    Write-Host "No encuentro $py. Corre el examen desde la carpeta de Asia que tiene su .venv." -ForegroundColor Red
    exit 1
}

[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$argumentos = @((Join-Path $PSScriptRoot "examen.py"))
if ($Solo) { $argumentos += @("--solo", $Solo) }
if ($Simulado) { $argumentos += "--simulado" }

& $py -X utf8 @argumentos
exit $LASTEXITCODE

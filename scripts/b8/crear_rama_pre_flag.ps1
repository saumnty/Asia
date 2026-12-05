# B8, paso 1 (docs/planes/B8_ACTIVACION.md): respaldo de tus datos, rama pre-2.0-flag y pytest de partida.
# Lo corres tú, con Asia cerrada:   .\scripts\b8\crear_rama_pre_flag.ps1 -Respaldo D:\respaldo_asia
# No hace push, no cambia de rama y no escribe en config\ ni en memory\.
param([Parameter(Mandatory = $true)][string]$Respaldo)

$ErrorActionPreference = 'Stop'
$raiz = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Set-Location $raiz
$py = Join-Path $raiz '.venv\Scripts\python.exe'
$rama = 'pre-2.0-flag'

function Stop-Paso([string]$motivo) {
    Write-Host "NO SIGO: $motivo" -ForegroundColor Red
    exit 1
}

if ((Read-Host '¿Asia cerrada (ventanas y ventanita) y sin ventanas minimizadas por ella? (s/n)') -ne 's') {
    Stop-Paso 'ciérrala primero (/mostrar antes de salir).'
}

$modelos = @(& ollama ps)
if ($LASTEXITCODE -ne 0) { Stop-Paso '"ollama ps" falló.' }
if ($modelos.Count -gt 1) { Stop-Paso "hay modelos cargados:`n$($modelos -join "`n")" }

$sucio = @(& git status --porcelain | Where-Object { $_ -notmatch '(\.vscode|docs/parches)/' })
if ($LASTEXITCODE -ne 0) { Stop-Paso '"git status" falló.' }
if ($sucio.Count -gt 0) { Stop-Paso "hay cambios sin guardar:`n$($sucio -join "`n")" }

$actual = (& git rev-parse --abbrev-ref HEAD)
if ($actual -ne 'main') { Stop-Paso "estás en la rama «$actual», no en main." }

& git show-ref --verify --quiet "refs/heads/$rama"
if ($LASTEXITCODE -eq 0) { Stop-Paso "la rama $rama ya existe; no la muevo." }

$tiene = (& $py -c "from config.settings_manager import read_json; from core.paths import SETTINGS_FILE as F; print('asia_2_0' in read_json(F))")
if ($LASTEXITCODE -ne 0) { Stop-Paso 'no pude leer config\settings.json.' }
if ($tiene -ne 'False') { Stop-Paso 'quita tú la clave asia_2_0 de config\settings.json.' }

# Copia de tus datos, que git no guarda, fuera del repo y sin pisar una anterior.
$destino = [System.IO.Path]::GetFullPath($ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Respaldo))
if (($destino.TrimEnd('\') + '\').StartsWith($raiz.TrimEnd('\') + '\', [System.StringComparison]::OrdinalIgnoreCase)) {
    Stop-Paso 'el respaldo tiene que ir fuera del repo.'
}
$carpeta = Join-Path $destino ('b8_' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
New-Item -ItemType Directory -Force (Join-Path $carpeta 'memory') | Out-Null
if (Test-Path 'config\settings.json') { Copy-Item 'config\settings.json' $carpeta }
Copy-Item 'memory\*.json' (Join-Path $carpeta 'memory')
Write-Host "Respaldo en $carpeta"

$punto = (& git rev-parse --short HEAD)
& git branch $rama
if ($LASTEXITCODE -ne 0) { Stop-Paso "no pude crear la rama $rama." }
Write-Host "Punto de partida: $punto. Rama $rama creada."

Write-Host 'pytest completo (~25 min)...'
& $py -m pytest
$rc = $LASTEXITCODE
Write-Host "Anota en B8_ACTIVACION.md: punto $punto, rc=$rc (y las pasadas y saltadas de arriba)."
exit $rc

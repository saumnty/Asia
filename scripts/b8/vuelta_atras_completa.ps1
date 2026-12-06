# B8, "Vuelta atrás completa" (docs/planes/B8_ACTIVACION.md): deshace con git revert el commit que encendió asia_2_0.
# Lo corres tú, SOLO después de la vuelta rápida (asia_2_0 en false en tu settings.json):
#   .\scripts\b8\vuelta_atras_completa.ps1 -Commit <hash del commit que encendió el flag>
# Usa git revert (un commit nuevo): no reescribe la historia, no hace reset ni push, no toca config\settings.json ni
# memory\. Si hay conflicto, aborta el revert y te deja como estabas. Revierte UN commit; si hubo commits
# posteriores que dependen de él, revierte antes esos, del más nuevo al más viejo (el script no lo adivina).
param([Parameter(Mandatory = $true)][string]$Commit)

$ErrorActionPreference = 'Stop'
$raiz = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Set-Location $raiz
$py = Join-Path $raiz '.venv\Scripts\python.exe'

function Stop-Paso([string]$motivo) {
    Write-Host "NO SIGO: $motivo" -ForegroundColor Red
    exit 1
}

if ((& git rev-parse --abbrev-ref HEAD) -ne 'main') { Stop-Paso 'no estás en main.' }
$sucio = @(& git status --porcelain | Where-Object { $_ -notmatch '(\.vscode|docs/parches)/' })
if ($sucio.Count -gt 0) { Stop-Paso "hay cambios sin guardar:`n$($sucio -join "`n")" }

& git rev-parse --verify --quiet "$Commit^{commit}" | Out-Null
if ($LASTEXITCODE -ne 0) { Stop-Paso "$Commit no es un commit." }
& git show-ref --verify --quiet 'refs/heads/pre-2.0-flag'
if ($LASTEXITCODE -ne 0) { Stop-Paso 'no existe la rama pre-2.0-flag con la que comparar.' }

$flag = (& $py -c "from config.settings_manager import SettingsManager as S; print(S().get('asia_2_0', False))")
if ($flag -ne 'False') { Stop-Paso 'haz primero la vuelta rápida: con el flag aún encendido no se revierte.' }

$toca = @(& git show --name-only --format= $Commit)
Write-Host "El commit $Commit toca:`n  $($toca -join "`n  ")"
if ((Read-Host '¿Lo revierto con git revert? (s/n)') -ne 's') { Stop-Paso 'no confirmaste.' }

& git revert --no-edit $Commit
if ($LASTEXITCODE -ne 0) {
    & git revert --abort
    Stop-Paso 'git revert dio conflicto y lo aborté. Te quedas con la vuelta rápida; se resuelve con calma.'
}

& git diff --quiet pre-2.0-flag -- config/defaults.json
if ($LASTEXITCODE -ne 0) { Write-Host 'config/defaults.json todavía difiere de pre-2.0-flag: revisa si faltan commits por revertir.' -ForegroundColor Yellow }
else { Write-Host 'config/defaults.json igual que en pre-2.0-flag.' -ForegroundColor Green }

Write-Host 'pytest completo (~30 min)...'
& $py -m pytest
$rc = $LASTEXITCODE
Write-Host "pytest rc=$rc. Si dio 0, quita 'asia_2_0': false de tu settings.json (ya no hace falta) y, si creaste v2.0 sin subirla: git tag -d v2.0."
exit $rc

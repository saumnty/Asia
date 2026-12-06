# B8, paso 7 (docs/planes/B8_ACTIVACION.md): la etiqueta local v2.0, solo si todo lo previo está en orden.
# Lo corres tú, al final:   .\scripts\b8\etiquetar_v2_0.ps1
# Crea UNA etiqueta local y nada más. No hace push (la etiqueta se sube a mano) y no cambia
# ningún archivo. Se niega si algo no cuadra; no tiene opción para forzar.
$ErrorActionPreference = 'Stop'
$raiz = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Set-Location $raiz
$py = Join-Path $raiz '.venv\Scripts\python.exe'
$etiqueta = 'v2.0'

function Stop-Paso([string]$motivo) {
    Write-Host "NO SIGO: $motivo" -ForegroundColor Red
    exit 1
}

if ((& git rev-parse --abbrev-ref HEAD) -ne 'main') { Stop-Paso 'no estás en main.' }

$sucio = @(& git status --porcelain | Where-Object { $_ -notmatch '(\.vscode|docs/parches)/' })
if ($LASTEXITCODE -ne 0) { Stop-Paso '"git status" falló.' }
if ($sucio.Count -gt 0) { Stop-Paso "hay cambios sin guardar:`n$($sucio -join "`n")" }

& git show-ref --verify --quiet "refs/tags/$etiqueta"
if ($LASTEXITCODE -eq 0) { Stop-Paso "la etiqueta $etiqueta ya existe; no la muevo (si no se subió: git tag -d $etiqueta; si se subió, se publica v2.0.1)." }

& git show-ref --verify --quiet 'refs/heads/pre-2.0-flag'
if ($LASTEXITCODE -ne 0) { Stop-Paso 'no existe la rama pre-2.0-flag (paso 1): sin ella no hay vuelta atrás completa.' }

if (Test-Path (Join-Path $raiz 'PLAN.md')) { Stop-Paso 'PLAN.md sigue en la raíz: se borra antes de etiquetar (paso 7.1).' }

$enDefaults = (& $py -c "from config.settings_manager import read_json; from core.paths import DEFAULTS_FILE as F; print(read_json(F).get('asia_2_0') is True)")
if ($LASTEXITCODE -ne 0) { Stop-Paso 'no pude leer config\defaults.json.' }
if ($enDefaults -ne 'True') { Stop-Paso 'config\defaults.json no tiene "asia_2_0": true (paso 2).' }

$enSettings = (& $py -c "from config.settings_manager import read_json; from core.paths import SETTINGS_FILE as F; print('asia_2_0' in read_json(F))")
if ($LASTEXITCODE -ne 0) { Stop-Paso 'no pude leer config\settings.json.' }
if ($enSettings -ne 'False') { Stop-Paso 'tu config\settings.json todavía tiene la clave asia_2_0 (la quitas tú).' }

Write-Host 'Antes de etiquetar tienen que estar: B8_ACTIVACION.md pasos 1 a 6 hechos, pytest completo con rc=0 en este commit y'
Write-Host 'cada criterio de 2_0_PLAN.md (sección 6) cumplido o movido a 2.x por ti y por escrito.'
if ((Read-Host "¿Todo eso es cierto? Se etiqueta $(& git rev-parse --short HEAD) como $etiqueta (s/n)") -ne 's') { Stop-Paso 'no confirmaste.' }

& git tag -a $etiqueta -m 'Asia 2.0'
if ($LASTEXITCODE -ne 0) { Stop-Paso 'git tag falló.' }

$puntos = @(& git tag --points-at HEAD)
if ($puntos -notcontains $etiqueta) { Stop-Paso "la etiqueta no quedó en HEAD ($($puntos -join ', '))." }
Write-Host "Etiqueta $etiqueta creada en $(& git rev-parse --short HEAD). El push de main y de la etiqueta lo haces tú, a mano" -ForegroundColor Green
exit 0

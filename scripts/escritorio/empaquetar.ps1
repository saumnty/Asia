# Empaqueta la ventana de la boxer en dist\AsiaAvatar.exe (PyInstaller, ya instalado en .venv; nada se descarga).
#   .\scripts\escritorio\empaquetar.ps1            -> crea dist\AsiaAvatar.exe
#   .\scripts\escritorio\empaquetar.ps1 -Abrir     -> y lo abre
param([switch]$Abrir)
$ErrorActionPreference = "Stop"
$raiz = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$py = Join-Path $raiz ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { Write-Host "No encuentro .venv\Scripts\python.exe"; exit 1 }

$web = Join-Path $raiz "core\x2\escritorio_web"
foreach ($necesario in "modelo\boxer.glb", "vendor\three.module.js", "vendor\three.core.js", "vendor\GLTFLoader.js") {
    if (-not (Test-Path (Join-Path $web $necesario))) { Write-Host "Falta $necesario en core\x2\escritorio_web"; exit 1 }
}

$trabajo = Join-Path $raiz "build\avatar"
$dist = Join-Path $raiz "dist"
# PyInstaller escribe su progreso por stderr: sin esto, PowerShell 5.1 lo toma por error.
$ErrorActionPreference = "Continue"
& $py -m PyInstaller --noconfirm --clean --onefile --windowed --name AsiaAvatar --log-level WARN `
    --distpath $dist --workpath $trabajo --specpath $trabajo `
    --add-data "$web;web" --exclude-module numpy --exclude-module PIL --exclude-module tkinter `
    (Join-Path $raiz "core\x2\avatar_app.py")
if ($LASTEXITCODE -ne 0) { Write-Host "PyInstaller fallo (codigo $LASTEXITCODE)"; exit $LASTEXITCODE }

$exe = Join-Path $dist "AsiaAvatar.exe"
Write-Host ("Listo: {0} ({1:N1} MB)" -f $exe, ((Get-Item $exe).Length / 1MB))
if ($Abrir) { Start-Process $exe }

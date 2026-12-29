# Instala Gemini CLI (npm) y deja lista su sesión PROPIA para Asia. Lo corres TÚ: Asia no instala nada.
#  - Pide tu «si» escrito antes de `npm install -g @google/gemini-cli` (baja de internet; necesita Node.js 20 o más).
#  - Crea la carpeta de sesión de Asia (no tu carpeta personal) con la telemetría y las estadísticas de uso APAGADAS.
#  - Al final imprime las líneas que tú pones en config\settings.json (el script NO lo toca).
param([string]$Version = "")      # opcional: -Version 0.1.2 fija la versión que se instala (sin ella, la última)
$ErrorActionPreference = "Stop"
Write-Host "AVISO: Google ya no deja entrar en Gemini CLI con cuenta personal ni AI Pro; Asia lo tiene como no disponible (docs\GEMINI_CLI.md)."
$sesion = Join-Path $env:LOCALAPPDATA "Asia\delegado\gemini-sesion"

$node = (Get-Command node.exe -ErrorAction SilentlyContinue).Source
$npm = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
if (-not $node -or -not $npm) { Write-Host "Falta Node.js (con npm). Instálalo tú desde nodejs.org (versión 20 o más) y vuelve a correr."; exit 3 }
Write-Host "Node: $node  ($(& $node --version))"

$ya = (& $npm ls -g --depth=0 "@google/gemini-cli" 2>$null | Select-String "gemini-cli")
if ($ya) {
    Write-Host "Gemini CLI ya está instalado: $ya"
} else {
    Write-Host "Voy a correr: npm install -g @google/gemini-cli   (descarga de internet; deja el programa en la carpeta global de npm)"
    $r = Read-Host "Escribe «si» para instalarlo"
    if ($r.Trim().ToLower() -notin @("si", "sí")) { Write-Host "Cancelado: no se instaló nada."; exit 2 }
    $paqueteNpm = if ($Version) { "@google/gemini-cli@$Version" } else { "@google/gemini-cli" }
    & $npm install -g $paqueteNpm
    if ($LASTEXITCODE -ne 0) { Write-Host "npm falló (código $LASTEXITCODE): no sigo."; exit 1 }
}

# La ruta del programa en sí (un .js que se lanza con node.exe): Asia no usa el atajo .cmd porque cmd.exe interpretaría lo que escribas.
$global = (& $npm root -g).Trim()
$paquete = Join-Path $global "@google\gemini-cli"
$meta = Get-Content (Join-Path $paquete "package.json") -Raw | ConvertFrom-Json
$bin = if ($meta.bin -is [string]) { $meta.bin } else { $meta.bin.gemini }
$js = (Resolve-Path (Join-Path $paquete $bin)).Path

# Sesión propia de Asia: aquí viven su inicio de sesión y sus ajustes. Nunca tu carpeta personal (ni tu ~\.gemini).
New-Item -ItemType Directory -Force -Path (Join-Path $sesion ".gemini") | Out-Null
$ajustes = Join-Path $sesion ".gemini\settings.json"
if (-not (Test-Path $ajustes)) {
    $base = @{ privacy = @{ usageStatisticsEnabled = $false }; usageStatisticsEnabled = $false; telemetry = @{ enabled = $false }
               mcpServers = @{}; general = @{ disableAutoUpdate = $true; disableUpdateNag = $true } }
    # Windows PowerShell 5.1 pone BOM al escribir UTF8 con Set-Content y el CLI no lee el JSON: se escribe UTF-8 sin BOM.
    [System.IO.File]::WriteAllText($ajustes, ($base | ConvertTo-Json -Depth 6), (New-Object System.Text.UTF8Encoding $false))
}

Write-Host ""
Write-Host "Listo. Faltan dos pasos tuyos:"
Write-Host "  1) Inicia sesión con tu cuenta del plan Google AI Pro:  scripts\x2\iniciar_sesion_gemini_cli.ps1"
Write-Host "  2) Pon esto en config\settings.json (a mano; este script no lo toca):"
Write-Host ('     "gemini_cli_2x": { "ruta": "' + ($js -replace '\\', '\\') + '", "node": "' + ($node -replace '\\', '\\') + '" }')
Write-Host '     y en "proveedores_2x": { "externos": ["openrouter", "gemini-cli", "gemini"] }  (el orden de la cadena es siempre ese; pon solo los que quieras)'
Write-Host "Cómo apagar la telemetría y el uso de tus datos: docs\GEMINI_CLI.md"
exit 0

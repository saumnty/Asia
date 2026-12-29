# Inicia sesión en Gemini CLI con tu cuenta de Google (plan Google AI Pro) en la sesión PROPIA de Asia. La corres TÚ.
# Se abre el CLI interactivo con HOME apuntando a la carpeta de sesión de Asia: ahí queda el inicio de sesión (no en tu ~\.gemini).
# Elige «Login with Google», entra en el navegador, y cuando veas el CLI listo escribe /quit.
$ErrorActionPreference = "Stop"
$sesion = Join-Path $env:LOCALAPPDATA "Asia\delegado\gemini-sesion"
if (-not (Test-Path (Join-Path $sesion ".gemini\settings.json"))) { Write-Host "Primero corre scripts\x2\instalar_gemini_cli.ps1"; exit 3 }
Write-Host "AVISO: Google ya no deja entrar en Gemini CLI con cuenta personal ni AI Pro; Asia lo tiene como no disponible (docs\GEMINI_CLI.md)."
# El CLI no lee un settings.json con BOM (lo dejaban versiones anteriores de la instalación): se reescribe en UTF-8 sin BOM.
$ajustes = Join-Path $sesion ".gemini\settings.json"
[System.IO.File]::WriteAllText($ajustes, [System.IO.File]::ReadAllText($ajustes), (New-Object System.Text.UTF8Encoding $false))

$npm = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
$node = (Get-Command node.exe -ErrorAction SilentlyContinue).Source
$global = (& $npm root -g).Trim()
$paquete = Join-Path $global "@google\gemini-cli"
$meta = Get-Content (Join-Path $paquete "package.json") -Raw | ConvertFrom-Json
$bin = if ($meta.bin -is [string]) { $meta.bin } else { $meta.bin.gemini }

# Solo en ESTA ventana: la sesión de Asia como carpeta personal, y sin clave de API (con GEMINI_API_KEY el CLI no usaría tu plan).
$env:HOME = $sesion; $env:USERPROFILE = $sesion
$env:APPDATA = Join-Path $sesion "AppData\Roaming"; $env:LOCALAPPDATA = Join-Path $sesion "AppData\Local"
New-Item -ItemType Directory -Force -Path $env:APPDATA, $env:LOCALAPPDATA | Out-Null
Remove-Item Env:GEMINI_API_KEY, Env:GOOGLE_API_KEY -ErrorAction SilentlyContinue
$env:GEMINI_TELEMETRY_ENABLED = "false"

$vacia = Join-Path ([System.IO.Path]::GetTempPath()) ("asia-gemini-login-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $vacia | Out-Null
New-Item -ItemType Directory -Path (Join-Path $vacia ".gemini") | Out-Null
Set-Content -Path (Join-Path $vacia ".env") -Value "" ; Set-Content -Path (Join-Path $vacia ".gemini\.env") -Value ""     # corta la búsqueda de .env hacia arriba
$env:GEMINI_SYSTEM_MD = "false"
Set-Location $vacia
Write-Host "Se abre Gemini CLI en la sesión de Asia ($sesion). Entra con Google y escribe /quit al terminar."
& $node (Join-Path $paquete $bin)
Set-Location $env:TEMP
Remove-Item -Recurse -Force $vacia -ErrorAction SilentlyContinue
if (Test-Path (Join-Path $sesion ".gemini\oauth_creds.json")) { Write-Host "OK: la sesión quedó guardada." } else { Write-Host "No veo el inicio de sesión (oauth_creds.json): vuelve a intentarlo." }

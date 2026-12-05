# B8, paso 6 (docs/planes/B8_ACTIVACION.md): ensayo de la vuelta atrás rápida, con asia_2_0 ya en defaults.json.
# Lo corres tú:   .\scripts\b8\ensayar_vuelta_atras.ps1
# Solo lee: tú editas config\settings.json cuando lo pide y el script comprueba el resultado. No usa git para
# cambiar nada.
$ErrorActionPreference = 'Stop'
$raiz = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Set-Location $raiz
$py = Join-Path $raiz '.venv\Scripts\python.exe'
$fallos = @()

function Stop-Paso([string]$motivo) {
    Write-Host "NO SIGO: $motivo" -ForegroundColor Red
    exit 1
}

function Read-Flag {
    $valor = (& $py -c "from config.settings_manager import SettingsManager as S; print(S().get('asia_2_0', False))")
    if ($LASTEXITCODE -ne 0) { Stop-Paso 'no pude leer la configuración.' }
    return $valor
}

function Read-InSettings {
    $valor = (& $py -c "from config.settings_manager import read_json; from core.paths import SETTINGS_FILE as F; print('asia_2_0' in read_json(F))")
    if ($LASTEXITCODE -ne 0) { Stop-Paso 'config\settings.json no se puede leer: revísalo.' }
    return $valor
}

function Confirm-Manual([string]$pregunta) {
    if ((Read-Host "$pregunta (s/n)") -ne 's') { $script:fallos += $pregunta }
}

& git show-ref --verify --quiet 'refs/heads/pre-2.0-flag'
if ($LASTEXITCODE -ne 0) { Stop-Paso 'no existe la rama pre-2.0-flag (paso 1).' }

$enDefaults = (& $py -c "from config.settings_manager import read_json; from core.paths import DEFAULTS_FILE as F; print(read_json(F).get('asia_2_0') is True)")
if ($enDefaults -ne 'True') { Stop-Paso 'config\defaults.json no tiene "asia_2_0": true (paso 2): no hay nada que ensayar.' }
if ((Read-InSettings) -ne 'False') { Stop-Paso 'quita primero la clave asia_2_0 de config\settings.json.' }
if ((Read-Flag) -ne 'True') { Stop-Paso 'el flag no sale encendido antes de empezar.' }

Write-Host '1) Cierra Asia (si ocultaste ventanas, /mostrar antes).'
Write-Host '2) Añade tú "asia_2_0": false en config\settings.json y guarda.'
Read-Host 'Enter cuando esté' | Out-Null
if ((Read-Flag) -ne 'False') { Stop-Paso 'con false en settings.json el flag sigue encendido: la vuelta rápida NO funciona.' }
Write-Host 'Flag: False. Ahora abre Asia y comprueba:'
Confirm-Manual '¿Arranca sin errores?'
Confirm-Manual '¿/permisos es un comando desconocido?'
Confirm-Manual '¿Abrir una app pregunta igual que siempre?'
Confirm-Manual '¿"confirmar cambio" funciona igual?'
Confirm-Manual '¿"¿Borro...?" funciona igual?'
Confirm-Manual '¿Ejecutar en sandbox pide la misma confirmación?'

Write-Host '3) Cierra Asia y quita la clave asia_2_0 de config\settings.json.'
Read-Host 'Enter cuando esté' | Out-Null
if ((Read-InSettings) -ne 'False') { Stop-Paso 'la clave sigue en settings.json.' }
if ((Read-Flag) -ne 'True') { Stop-Paso 'sin la clave el flag no vuelve a True.' }

if ($fallos.Count -gt 0) {
    Write-Host "ENSAYO CON FALLOS:`n - $($fallos -join "`n - ")" -ForegroundColor Red
    Write-Host 'No etiquetes v2.0.'
    exit 1
}

Write-Host 'Ensayo correcto: la vuelta atrás rápida funciona y el flag quedó encendido.' -ForegroundColor Green
exit 0

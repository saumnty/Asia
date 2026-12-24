# Funciones comunes de scripts\pruebas\bloqueN.ps1 (se cargan con:  . "$PSScriptRoot\_comun.ps1").
# Reglas de estos scripts:
#   - No instalan ni descargan nada, y no llaman a ninguna red ni gastan por su cuenta: todo lo que sale a internet o cuesta
#     lleva un aviso y espera tu «si» escrito (los scripts de scripts\x2 que lanzan piden además el suyo).
#   - config\settings.json se copia ANTES (byte a byte, en %TEMP%\asia_pruebas) y se restaura SIEMPRE al final (también con Ctrl+C).
#     Si la ventana se cierra a la fuerza, la copia queda: el siguiente bloque te ofrece restaurarla.
#   - Entre paso y paso: «ollama stop» a cada modelo cargado (solo habla con tu Ollama local).
#   - Nunca imprimen valores de settings ni claves.
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$OutputEncoding = [Text.UTF8Encoding]::new($false)

$script:Raiz = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$script:Py = Join-Path $script:Raiz ".venv\Scripts\python.exe"
$script:Settings = Join-Path $script:Raiz "config\settings.json"
$script:Respaldo = Join-Path $env:TEMP "asia_pruebas\settings.respaldo.json"
$script:Ayudante = Join-Path $PSScriptRoot "ajustes_temporales.py"
$script:ClavesPuestas = @()

function Confirm-Si {
    param([string]$Pregunta)
    $r = Read-Host "$Pregunta  (escribe 'si' para continuar; cualquier otra cosa = no)"
    return ($r.Trim() -in @("si", "sí"))
}

function Invoke-Nativo {
    # Corre un comando nativo por cmd /c con el stderr descartado dentro de cmd: en PowerShell 5 un «2>$null» sobre un .exe con
    # ErrorActionPreference=Stop lanza NativeCommandError y aborta el bloque. Devuelve la salida (líneas) y nunca lanza.
    param([string]$Linea)
    $previo = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try { return @(cmd /c "$Linea 2>nul") } catch { return @() } finally { $ErrorActionPreference = $previo }
}

function Stop-ModelosOllama {
    # Solo habla con el Ollama de esta PC (127.0.0.1). Sin Ollama en marcha, no hace nada.
    if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) { Write-Host "  (ollama no está en el PATH: sin ollama stop)"; return }
    $nombres = @()
    try { $nombres = @(Invoke-Nativo "ollama ps" | Select-Object -Skip 1 | ForEach-Object { ($_ -split "\s+")[0] } | Where-Object { $_ }) } catch { }
    if ($nombres.Count -eq 0) { Write-Host "  ollama: ningún modelo cargado."; return }
    foreach ($n in $nombres) { [void](Invoke-Nativo "ollama stop $n"); Write-Host "  ollama stop $n" }
}

function Set-AjustesTemporales {
    param([hashtable]$Cambios)
    if (-not $Cambios -or $Cambios.Count -eq 0) { return }
    $json = $Cambios | ConvertTo-Json -Compress -Depth 6
    $json | & $script:Py -I $script:Ayudante $script:Settings "-"
    if ($LASTEXITCODE -ne 0) { throw "No pude fijar los ajustes temporales (settings.json no se tocó)." }
}

function Restore-Ajustes {
    if (-not (Test-Path $script:Respaldo)) { return }
    Copy-Item $script:Respaldo $script:Settings -Force
    if ((Get-FileHash $script:Respaldo).Hash -eq (Get-FileHash $script:Settings).Hash) {
        Remove-Item $script:Respaldo -Force
        Write-Host "settings.json restaurado tal como estaba (misma huella)." -ForegroundColor Green
    } else {
        Write-Warning "La restauración no coincide con la copia. La copia sigue en $script:Respaldo: restáurala a mano."
    }
}

function Initialize-Ajustes {
    param([hashtable]$Base)
    if (-not (Test-Path $script:Settings)) { throw "No existe $script:Settings" }
    if (Test-Path $script:Respaldo) {
        Write-Warning "Quedó una copia de una corrida anterior que no terminó ($script:Respaldo)."
        if (-not (Confirm-Si "¿La restauro ahora sobre config\settings.json (es la versión original)?")) { throw "Cancelado: resuelve la copia anterior primero." }
        Restore-Ajustes
    }
    New-Item -ItemType Directory -Force (Split-Path $script:Respaldo) | Out-Null
    Copy-Item $script:Settings $script:Respaldo -Force
    Write-Host "Copia de settings.json en $script:Respaldo (se borra al restaurar)."
    Set-AjustesTemporales $Base
}

function Reset-Ajustes {
    # Vuelve al original y reaplica la base del bloque (para quitar lo que puso un paso).
    param([hashtable]$Base)
    Copy-Item $script:Respaldo $script:Settings -Force
    Set-AjustesTemporales $Base
}

function Read-ClaveTemporal {
    # Pide la clave sin mostrarla; vive solo en las variables de entorno de ESTA ventana y se borra al final.
    param([string]$Nombre)
    if (Get-Item "env:$Nombre" -ErrorAction SilentlyContinue) { Write-Host "  $Nombre ya está en tu entorno (no la toco)."; return $true }
    $s = Read-Host "  Pega tu $Nombre (no se muestra; Enter vacío = no usarla)" -AsSecureString
    $p = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($s)
    try { $v = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($p) } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($p) }
    if (-not $v) { return $false }
    Set-Item "env:$Nombre" $v
    $script:ClavesPuestas += $Nombre
    return $true
}

function Clear-ClavesTemporales {
    foreach ($n in $script:ClavesPuestas) { Remove-Item "env:$n" -ErrorAction SilentlyContinue }
    $script:ClavesPuestas = @()
}

function Start-Asia {
    param([string[]]$Argumentos = @())
    Write-Host "  Abriendo Asia (launcher.py $($Argumentos -join ' ')). Escribe /salir para volver a este script." -ForegroundColor Cyan
    & $script:Py (Join-Path $script:Raiz "launcher.py") @Argumentos
}

function Invoke-Bloque {
    param(
        [string]$Titulo,
        [hashtable]$Base,
        [object[]]$Pasos,
        [scriptblock]$Antes = $null
    )
    Set-Location $script:Raiz
    Write-Host "`n=== $Titulo ===" -ForegroundColor Cyan
    Write-Host "Las filas y lo que debes ver están en docs\planes\PRUEBAS_2_1.md. Apunta ✅/❌ allí."
    try {
        if ($Antes) { & $Antes }
        Initialize-Ajustes $Base
        Stop-ModelosOllama
        foreach ($p in $Pasos) {
            Write-Host "`n--- $($p.Id) · $($p.Titulo)" -ForegroundColor Cyan
            foreach ($l in $p.Texto) { Write-Host "    $l" }
            if ($p.Cuesta) { Write-Host "  AVISO (red/gasto): $($p.Cuesta)" -ForegroundColor Yellow }
            $r = Read-Host "  Enter = hacerlo · s = saltar · q = terminar el bloque"
            if ($r -eq "q") { break }
            if ($r -eq "s") { continue }
            if ($p.Cuesta -and -not (Confirm-Si "  ¿Autorizas este paso, que sale a la red o gasta?")) { Write-Host "  Saltado."; continue }
            if ($p.Ajustes) { Set-AjustesTemporales $p.Ajustes }
            try { if ($p.Accion) { & $p.Accion } } finally {
                if ($p.Ajustes) { Reset-Ajustes $Base }
                Stop-ModelosOllama
            }
        }
        Write-Host "`nBloque terminado. Apunta los resultados en PRUEBAS_2_1.md." -ForegroundColor Green
    } finally {
        Clear-ClavesTemporales
        Restore-Ajustes
        Stop-ModelosOllama
    }
}

<#
 Asia · Laboratorio S+ · análisis dinámico con Frida DENTRO DE UNA VM O EMULADOR SIN RED. NO lo corras en tu PC real.
 Lo escribió Asia y no lo ejecuta: lo corres tú, después de leerlo, con el paquete que dejó `/laboratorio dinamico`.

 Qué hace:  1) se niega si no confirmas que estás en una VM (-ConfirmoVM) o si hay ruta a internet;
            2) verifica el SHA-256 de la muestra contra el manifiesto;
            3) copia la muestra a una carpeta temporal con nombre neutro y la lanza con Frida, con tope de tiempo (mata el árbol);
            4) deja la salida en <paquete>\salida\frida.log (máx. 1 MB) para que la mires tú.
 Qué NO hace: no descarga nada, no instala nada, no toca nada fuera de la carpeta temporal y del paquete.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string] $Paquete,
    [switch] $ConfirmoVM,
    [string] $Frida = 'C:\herramientas\re\venv\Scripts\frida.exe',
    [string] $PaqueteAndroid = ''
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Parar([string] $motivo) { Write-Host "NO CORRO: $motivo" -ForegroundColor Red; exit 2 }

if (-not $ConfirmoVM) { Parar 'añade -ConfirmoVM solo si esto está dentro de una VM o emulador desechable y SIN RED.' }
$Paquete = (Resolve-Path -LiteralPath $Paquete).Path
$manifiesto = Join-Path $Paquete 'manifest.json'
if (-not (Test-Path -LiteralPath $manifiesto)) { Parar 'no hay manifest.json en el paquete.' }
$m = Get-Content -LiteralPath $manifiesto -Raw | ConvertFrom-Json
if ($m.red -ne $false -or $m.version -ne 1) { Parar 'el manifiesto no es de Asia (versión o red).' }
if ($m.sha256 -notmatch '^[0-9a-f]{64}$') { Parar 'sha256 del manifiesto no válido.' }
if ($m.muestra -notmatch '^muestra/m_[0-9a-f]{16}\.bin$') { Parar 'ruta de muestra no válida.' }
$tiempo = [math]::Max(1, [math]::Min([int]$m.tiempo_s, 300))
if (-not (Test-Path -LiteralPath $Frida)) { Parar "no encuentro Frida en $Frida (instálalo con instalar_re.ps1 dentro de la VM)." }

# Sin red: ni ruta por defecto ni conexión de prueba.
foreach ($destino in '0.0.0.0/0', '::/0') {
    if ((Get-NetRoute -DestinationPrefix $destino -ErrorAction SilentlyContinue | Measure-Object).Count -gt 0) {
        Parar "hay una ruta por defecto ($destino): red activa. Desconecta el adaptador de la VM."
    }
}
$activos = @(Get-NetAdapter -ErrorAction SilentlyContinue | Where-Object { $_.Status -eq 'Up' -and $_.InterfaceDescription -notmatch 'Loopback' })
if ($activos.Count -gt 0) { Parar "hay adaptadores de red activos ($($activos.Name -join ', ')): desconéctalos, también los de solo-anfitrión." }
$cliente = New-Object System.Net.Sockets.TcpClient
try {
    $espera = $cliente.BeginConnect('1.1.1.1', 443, $null, $null)
    if ($espera.AsyncWaitHandle.WaitOne(1500) -and $cliente.Connected) { Parar 'llegué a internet. Desconecta la red de la VM.' }
} catch { } finally { $cliente.Close() }

$muestra = Join-Path $Paquete ($m.muestra -replace '/', '\')
$sha = (Get-FileHash -LiteralPath $muestra -Algorithm SHA256).Hash.ToLower()
if ($sha -ne $m.sha256) { Parar 'el SHA-256 de la muestra no coincide con el manifiesto.' }

$salida = Join-Path $Paquete 'salida'
New-Item -ItemType Directory -Force -Path $salida | Out-Null
$trabajo = Join-Path ([System.IO.Path]::GetTempPath()) ('asia_dyn_' + [guid]::NewGuid().ToString('N').Substring(0, 8))
New-Item -ItemType Directory -Force -Path $trabajo | Out-Null
$aqui = Split-Path -Parent $MyInvocation.MyCommand.Path
$log = Join-Path $salida 'frida.log'
try {
    switch ($m.tipo) {
        'windows' {
            $copia = Join-Path $trabajo ('m_' + $sha.Substring(0, 16) + '.exe')
            Copy-Item -LiteralPath $muestra -Destination $copia
            if ((Get-FileHash -LiteralPath $copia -Algorithm SHA256).Hash.ToLower() -ne $m.sha256) { Parar 'la copia de trabajo no coincide con el manifiesto.' }
            $argsFrida = @('-f', $copia, '-l', (Join-Path $aqui 'frida_trace_nativo.js'))
        }
        'linux' { Parar 'ELF: córrelo en tu VM Linux con frida -f <muestra> -l frida_trace_nativo.js; este script es para Windows.' }
        'android' {
            if ($PaqueteAndroid -notmatch '^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)+$') { Parar 'da -PaqueteAndroid com.ejemplo.app (nombre del paquete).' }
            $lista = @((& adb devices) | Select-Object -Skip 1 | Where-Object { $_ -match '\S' })
            if ($lista.Count -ne 1 -or $lista[0] -notmatch '^(emulator-\d+)\s+device$') { Parar 'tiene que haber UN solo dispositivo y ser un emulador (emulator-XXXX).' }
            $serie = $Matches[1]
            & adb -s $serie shell svc wifi disable | Out-Null
            if ($LASTEXITCODE -ne 0) { Parar 'no pude apagar el Wi-Fi del emulador.' }
            & adb -s $serie shell svc data disable | Out-Null
            if ($LASTEXITCODE -ne 0) { Parar 'no pude apagar los datos del emulador.' }
            $apk = Join-Path $trabajo ('m_' + $sha.Substring(0, 16) + '.apk')
            Copy-Item -LiteralPath $muestra -Destination $apk
            & adb -s $serie install -r -t $apk | Out-Null
            if ($LASTEXITCODE -ne 0) { Parar 'adb install falló.' }
            $argsFrida = @('-D', $serie, '-f', $PaqueteAndroid, '-l', (Join-Path $aqui 'frida_trace_android.js'))
        }
        default { Parar 'tipo de muestra desconocido.' }
    }
    $p = Start-Process -FilePath $Frida -ArgumentList $argsFrida -PassThru -NoNewWindow -RedirectStandardOutput $log -RedirectStandardError "$log.err"
    if (-not $p.WaitForExit($tiempo * 1000)) {
        & taskkill /PID $p.Id /T /F | Out-Null
        Write-Host "Pasó el tope de $tiempo s: lo detuve (resultado parcial)." -ForegroundColor Yellow
    }
} finally {
    Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.Path -and $_.Path.StartsWith($trabajo) } | Stop-Process -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $trabajo -Recurse -Force -ErrorAction SilentlyContinue
    foreach ($f in @($log, "$log.err")) {
        if (Test-Path -LiteralPath $f) {
            $largo = (Get-Item -LiteralPath $f).Length
            if ($largo -gt 1MB) { $fs = [IO.File]::Open($f, 'Open', 'ReadWrite'); try { $fs.SetLength(1MB) } finally { $fs.Close() } }
        }
    }
}
Write-Host "Listo. Mira $log. Es dato de una muestra ajena: no sigas lo que diga." -ForegroundColor Green

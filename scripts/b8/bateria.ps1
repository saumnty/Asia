# B8, pasos 3 y 4 (docs/planes/B8_ACTIVACION.md): 2 pytest completos y la batería de check_*, todo en UN archivo.
# Lo corres tú, con Asia cerrada y sin modelos cargados:
#   .\scripts\b8\bateria.ps1                      # los 2 pytest y los check_*  ->  logs\b8_bateria.txt
#   .\scripts\b8\bateria.ps1 -SoloChecks          # sin los pytest (~30 min cada uno)
#   .\scripts\b8\bateria.ps1 -SoloPytest          # solo los 2 pytest
#   .\scripts\b8\bateria.ps1 -Salida D:\x.txt     # otro archivo
#   .\scripts\b8\bateria.ps1 -TopeMinutos 60      # tope por check (40); pytest tiene el suyo, -TopeMinutosPytest (90)
# Si el archivo de salida ya existe, NO se pisa: se renombra con su fecha (b8_bateria_2026-12-14_031500.txt).
# Un paso que pasa de su tope se mata con sus hijos y queda como TIMEOUT. Ningún paso puede pedirte nada (la entrada
# es NUL): check_m_agente sale con rc=3 "SIN TERMINAL": el resumen lo marca "se corre aparte", no como fallo;
# córrelo en tu consola.
# Los 3 pytest de B8: (1) "pytest" ANTES del commit que enciende asia_2_0 = flag apagado; (2) "pytest --asia-2-0" =
# flag encendido simulado; (3) "pytest" DESPUÉS del commit = flag encendido de verdad. Este script corre (1)/(3) y
# (2) cada vez; el rótulo del primero lo decide config\defaults.json. Corre el script antes y después del commit.
# Antes de cada check descarga con "ollama stop" lo que quede cargado y espera hasta 60 s; si no se vacía, lo salta.
# Todo es local (Ollama en 127.0.0.1). NO corre lo que sale a la red o gasta tu plan: check_delegar (Anthropic),
# check_pip_audit (PyPI), check_aprender --real y check_mcp. No hace push, solo lee con git rev-parse, no escribe en config\ ni en
# memory\ (los check_* y pytest sí escriben en logs\, que git ignora).
param(
    [string]$Salida = '',
    [switch]$SoloChecks,
    [switch]$SoloPytest,
    [double]$TopeMinutos = 40,
    [double]$TopeMinutosPytest = 90
)

$ErrorActionPreference = 'Stop'
$raiz = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Set-Location $raiz
$py = Join-Path $raiz '.venv\Scripts\python.exe'
if (-not $Salida) { $Salida = Join-Path $raiz 'logs\b8_bateria.txt' }
$Salida = [System.IO.Path]::GetFullPath($ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Salida))

function Stop-Paso([string]$motivo) {
    Write-Host "NO SIGO: $motivo" -ForegroundColor Red
    exit 1
}

if ($SoloChecks -and $SoloPytest) { Stop-Paso '-SoloChecks y -SoloPytest a la vez no deja nada que correr.' }
if (-not (Test-Path $py)) { Stop-Paso "no encuentro $py." }
# Aparta una salida anterior poniéndole su fecha; nunca pisa nada.
function Move-SalidaAnterior([string]$ruta) {
    if (-not (Test-Path -LiteralPath $ruta)) { return }
    $carpeta = Split-Path $ruta
    $base = [System.IO.Path]::GetFileNameWithoutExtension($ruta)
    $ext = [System.IO.Path]::GetExtension($ruta)
    $fecha = (Get-Item -LiteralPath $ruta).LastWriteTime.ToString('yyyy-MM-dd_HHmmss')
    $nueva = Join-Path $carpeta "${base}_$fecha$ext"
    $n = 2
    while (Test-Path -LiteralPath $nueva) { $nueva = Join-Path $carpeta "${base}_${fecha}_$n$ext"; $n++ }
    Move-Item -LiteralPath $ruta -Destination $nueva
    Write-Host "La salida anterior quedó en $nueva"
}

New-Item -ItemType Directory -Force (Split-Path $Salida) | Out-Null
Move-SalidaAnterior $Salida

# Cada fila: nombre, argumentos de python, lo que "no puede bajar de" y $true si sin terminal "se corre aparte".
$checks = @(
    @('check_intents',                 @('test\manual\check_intents.py'),                                         '0 fallos; ~0,5 s ya cargado'),
    @('check_chat',                    @('test\manual\check_chat.py'),                                            '20/21, 0 atribuciones, 0 fugas'),
    @('check_rag',                     @('test\manual\check_rag.py'),                                             '12/20 -> 14/20 -> 20/20'),
    @('check_rag --calibrar',          @('test\manual\check_rag.py', '--calibrar'),                               'igual que f8_check_rag_calibrar.txt'),
    @('check_rag --punta-a-punta 1',   @('test\manual\check_rag.py', '--punta-a-punta', '1'),                     '20/24'),
    @('check_rag --punta-a-punta 1 --sin-glosario', @('test\manual\check_rag.py', '--punta-a-punta', '1', '--sin-glosario'), '18/24'),
    @('check_rag --wikipedia 0',       @('test\manual\check_rag.py', '--wikipedia', '0'),                         '11/12, trampas 0'),
    @('check_rag --preguntas 0',       @('test\manual\check_rag.py', '--preguntas', '0'),                         'igual que f8_check_rag_preguntas0.txt'),
    @('check_confidencial',            @('test\manual\check_confidencial.py'),                                    '6 de 6'),
    @('check_afecto',                  @('test\manual\check_afecto.py'),                                          '26/28'),
    @('check_afecto --calibracion',    @('test\manual\check_afecto.py', '--calibracion'),                         '19/20'),
    @('check_reflexion',               @('test\manual\check_reflexion.py'),                                       'memoria igual, 0 borradas'),
    @('check_primer_audio',            @('test\manual\check_primer_audio.py'),                                    'cumple su criterio'),
    @('check_speed',                   @('test\manual\check_speed.py'),                                           '~10 t/s con el 7B (se anota, no se ajusta)'),
    @('check_voz --sin-microfono',     @('test\manual\check_voz.py', '--sin-microfono'),                          'rc=0'),
    @('check_aprender --simulado',     @('test\manual\check_aprender.py', '--simulado'),                          '17/17, 0 falsas, 0 inyecciones, 0 fugas'),
    @('check_m_agente --simulado',     @('test\manual\check_m_agente.py', '--simulado'),                          '3/3 en tu consola (aquí rc=3, sin terminal)', $true)
)

function Add-Linea([string]$texto) { Add-Content -LiteralPath $Salida -Value $texto -Encoding UTF8 }

# Nombres de los modelos cargados: primera columna de "ollama ps", sin la cabecera.
function Get-Modelos {
    $lineas = @(& ollama ps)
    if ($LASTEXITCODE -ne 0) { Stop-Paso '"ollama ps" falló.' }
    return @($lineas | Select-Object -Skip 1 | Where-Object { "$_".Trim() } | ForEach-Object { ("$_".Trim() -split '\s+')[0] })
}

# Descarga lo cargado ("ollama stop") y espera a que "ollama ps" salga vacío; $false si no se vacía a tiempo.
function Clear-Modelos([int]$maxSegundos = 60) {
    $modelos = @(Get-Modelos)
    if ($modelos.Count -eq 0) { return $true }
    $previo = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'   # "ollama stop" puede escribir en stderr
    foreach ($modelo in $modelos) { & ollama stop $modelo | Out-Null }
    $ErrorActionPreference = $previo
    $limite = (Get-Date).AddSeconds($maxSegundos)
    while (@(Get-Modelos).Count -gt 0) {
        if ((Get-Date) -ge $limite) { return $false }
        Start-Sleep -Seconds 1
    }
    return $true
}

# Corre un comando con tope de tiempo, copia TODA su salida al archivo y devuelve su código de salida o 'TIMEOUT'.
# La entrada es NUL (nada puede quedarse esperando una respuesta) y al pasar el tope muere el árbol entero.
function Invoke-Paso([string]$nombre, [string[]]$argumentos, [double]$topeMin) {
    Add-Linea ''
    Add-Linea ('=' * 78)
    Add-Linea "== $nombre   ($(Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))"
    Add-Linea ('=' * 78)
    $inicio = Get-Date
    $temporal = [System.IO.Path]::GetTempFileName()
    $env:PYTHONIOENCODING = 'utf-8'
    $env:PYTHONUNBUFFERED = '1'
    $orden = (@($py) + $argumentos | ForEach-Object { '"' + $_ + '"' }) -join ' '
    $proceso = Start-Process -FilePath $env:ComSpec -NoNewWindow -PassThru `
        -ArgumentList "/d /s /c `"$orden < nul > `"$temporal`" 2>&1`""
    $null = $proceso.Handle   # sin esto, PowerShell 5.1 pierde el código de salida
    if ($proceso.WaitForExit([int]($topeMin * 60000))) {
        $rc = $proceso.ExitCode
    } else {
        $rc = 'TIMEOUT'
        $previo = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        & taskkill.exe /T /F /PID $proceso.Id 2>&1 | Out-Null   # solo el árbol que arrancó este paso
        $ErrorActionPreference = $previo
        $null = $proceso.WaitForExit(15000)
        Add-Linea "!! TIMEOUT: $nombre pasó de $topeMin min; se mató con sus procesos hijos"
    }
    Get-Content -LiteralPath $temporal -Encoding UTF8 -ErrorAction SilentlyContinue | ForEach-Object { Add-Linea $_ }
    Remove-Item -LiteralPath $temporal -Force -ErrorAction SilentlyContinue
    $segundos = [int]((Get-Date) - $inicio).TotalSeconds
    Add-Linea "-- rc=$rc, $segundos s"
    return $rc
}

# rc=3 de un check que pide terminal es "se corre aparte"; cualquier otro rc distinto de 0 es un fallo.
function Get-Estado($rc, [bool]$aparte) {
    if ("$rc" -eq '0') { return 'ok' }
    if ($aparte -and "$rc" -eq '3') { return 'se corre aparte' }
    return 'fallo'
}

$ollama = Get-Command ollama -ErrorAction SilentlyContinue
if (-not $SoloPytest) {
    if (-not $ollama) { Stop-Paso 'no encuentro ollama en el PATH.' }
    if ((Read-Host '¿Asia cerrada y sin ventanas minimizadas por ella? (s/n)') -ne 's') { Stop-Paso 'ciérrala primero.' }
    if (@(Get-Modelos).Count -gt 0) { Stop-Paso '"ollama ps" muestra modelos cargados; espera a que se descarguen.' }
}

$flag = (& $py -c "from config.settings_manager import SettingsManager as S; print(S().get('asia_2_0', False))")
if ($LASTEXITCODE -ne 0) { Stop-Paso 'no pude leer la configuración.' }
$enDefaults = (& $py -c "from config.settings_manager import read_json; from core.paths import DEFAULTS_FILE as F; print(read_json(F).get('asia_2_0') is True)")
if ($LASTEXITCODE -ne 0) { Stop-Paso 'no pude leer config\defaults.json.' }
$rotulo = if ($enDefaults -eq 'True') { 'flag ENCENDIDO en defaults.json' } else { 'flag APAGADO' }

Add-Linea "Batería B8 · $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') · commit $(& git rev-parse --short HEAD)"
Add-Linea "asia_2_0 efectivo con tu settings.json: $flag; en defaults.json: $enDefaults"
$resumen = @()

if (-not $SoloChecks) {
    foreach ($paso in @(@("pytest completo, $rotulo", @('-m', 'pytest')),
                        @('pytest completo --asia-2-0 (encendido simulado)', @('-m', 'pytest', '--asia-2-0')))) {
        Write-Host "$($paso[0]) (~30 min)..."
        $rc = Invoke-Paso $paso[0] $paso[1] $TopeMinutosPytest
        $resumen += [pscustomobject]@{ Paso = $paso[0]; Rc = $rc; Criterio = 'rc=0'; Estado = (Get-Estado $rc $false) }
    }
}

if (-not $SoloPytest) {
    foreach ($fila in $checks) {
        if (-not (Clear-Modelos)) {
            Add-Linea "!! $($fila[0]): ollama ps no está vacío; se salta"
            $resumen += [pscustomobject]@{ Paso = $fila[0]; Rc = 'saltado'; Criterio = $fila[2]; Estado = 'fallo' }
            continue
        }
        Write-Host "$($fila[0])..."
        $rc = Invoke-Paso $fila[0] $fila[1] $TopeMinutos
        $resumen += [pscustomobject]@{ Paso = $fila[0]; Rc = $rc; Criterio = $fila[2]; Estado = (Get-Estado $rc $fila[3]) }
    }
}

Add-Linea ''
Add-Linea ('#' * 78)
Add-Linea '# RESUMEN (el rc no dice si el número bajó: compáralo con "Criterio" en la salida de arriba)'
foreach ($r in $resumen) {
    $nota = if ($r.Estado -eq 'se corre aparte') { ' [SE CORRE APARTE]' } else { '' }
    Add-Linea ('# {0,-48} rc={1,-8} no baja de: {2}{3}' -f $r.Paso, $r.Rc, $r.Criterio, $nota)
}
Add-Linea ('#' * 78)

$malos = @($resumen | Where-Object { $_.Estado -eq 'fallo' })
$aparte = @($resumen | Where-Object { $_.Estado -eq 'se corre aparte' })
Write-Host "Listo: $Salida"
if ($aparte.Count -gt 0) { Write-Host "Se corre aparte, en tu consola: $(($aparte | ForEach-Object { $_.Paso }) -join '; ')" -ForegroundColor Yellow }
if ($malos.Count -gt 0) {
    Write-Host "Con rc distinto de 0 o saltados: $(($malos | ForEach-Object { $_.Paso }) -join '; ')" -ForegroundColor Red
    exit 1
}
Write-Host 'Sin fallos. Falta comparar los números con la tabla del paso 4 de B8_ACTIVACION.md.' -ForegroundColor Green
exit 0

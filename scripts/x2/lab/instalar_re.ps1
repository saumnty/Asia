<#
 Asia · Laboratorio S+ · instala Frida y frida-tools en un venv APARTE (C:\herramientas\re\venv). Lo escribió Asia; no lo ejecuta ella.
 Por defecto NO instala: muestra qué haría. Con -Aplicar descarga SOLO los paquetes a una carpeta de espera, te enseña tamaño y
 SHA-256 de cada uno y te pide escribir SI antes de instalar. Sin administrador. Sin tocar el PATH ni el .venv de Asia.

 Antes de usarlo: confirma en https://pypi.org/project/frida/ y /frida-tools/ la última versión y su licencia, y pásalas.
   .\instalar_re.ps1 -Version 17.26.0 -VersionTools 14.5.0            (ejemplo: los números los pones tú)
   .\instalar_re.ps1 -Version 17.26.0 -VersionTools 14.5.0 -Aplicar
 Esto es para la VM de análisis. En tu PC real solo si decides que el Laboratorio dinámico corra ahí (no recomendado).
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)] [ValidatePattern('^\d+\.\d+\.\d+$')] [string] $Version,
    [Parameter(Mandatory)] [ValidatePattern('^\d+\.\d+\.\d+$')] [string] $VersionTools,
    [string] $Destino = 'C:\herramientas\re',
    [switch] $Aplicar
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$python = (Get-Command python -ErrorAction SilentlyContinue)
if (-not $python) { Write-Host 'No encuentro python en el PATH.' -ForegroundColor Red; exit 2 }
$venv = Join-Path $Destino 'venv'
$espera = Join-Path $Destino '_descargas'
$paquetes = @("frida==$Version", "frida-tools==$VersionTools")

Write-Host "Voy a (solo con -Aplicar): crear $venv, bajar de PyPI $($paquetes -join ', ') a $espera, mostrarte hash y tamaño, e instalar tras tu SI."
Write-Host 'Peso aproximado: decenas de MB (sin verificar). Licencia de Frida: wxWindows Library Licence 3.1 (verifícala en PyPI).'
if (-not $Aplicar) { Write-Host 'Simulacro: no hice nada. Añade -Aplicar para seguir.' -ForegroundColor Yellow; exit 0 }

New-Item -ItemType Directory -Force -Path $Destino, $espera | Out-Null
if (-not (Test-Path -LiteralPath (Join-Path $venv 'Scripts\python.exe'))) { & $python.Source -m venv $venv }
$py = Join-Path $venv 'Scripts\python.exe'
& $py -m pip download --only-binary=:all: --dest $espera @paquetes
Get-ChildItem -LiteralPath $espera -File | ForEach-Object {
    '{0,10:N1} MB  {1}  {2}' -f ($_.Length / 1MB), (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLower(), $_.Name
}
Write-Host 'Compara esos SHA-256 con los de la página de PyPI de cada paquete.'
$resp = Read-Host 'Escribe SI para instalar'
if ($resp -cne 'SI') { Write-Host 'No instalé nada.'; exit 0 }
& $py -m pip install --no-index --find-links $espera @paquetes
Write-Host "Listo. Frida: $(Join-Path $venv 'Scripts\frida.exe'). Puedes borrar $espera."

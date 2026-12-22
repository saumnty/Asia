<#
 Asia · Cloudflare (T) · crea un túnel con nombre hacia la entrada remota de Asia. Lo escribió Asia; NO lo ejecuta ella.
 Por defecto NO hace nada: imprime los pasos y el config.yml. Con -Aplicar hace SOLO esto, pidiendo SI antes de cada paso que cambia algo:
   1) cloudflared tunnel login          (abre tu navegador: inicias sesión TÚ; Asia nunca ve la contraseña)
   2) cloudflared tunnel create <nombre>
   3) cloudflared tunnel route dns <nombre> <host>
   4) escribe config.yml en tu carpeta de usuario (.cloudflared), NO en C:\Asia
 El túnel llega a http://127.0.0.1:<puerto> (solo este equipo). No instala el servicio de Windows: lo lanzas a mano con -Ejecutar.
 Las credenciales las guarda cloudflared en %USERPROFILE%\.cloudflared; no se copian al repo ni se imprimen.
 Pendiente: la entrada remota de Asia (core/x2/cloudflare.py) todavía no escucha en ningún puerto; sin ella el túnel no tiene a dónde ir.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)] [ValidatePattern('^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$')] [string] $Host_,
    [ValidatePattern('^[a-z][a-z0-9-]{2,30}$')] [string] $Nombre = 'asia',
    [ValidateRange(1024, 65535)] [int] $Puerto = 8766,
    [switch] $Aplicar,
    [switch] $Ejecutar
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$carpeta = Join-Path $env:USERPROFILE '.cloudflared'
$config = @"
tunnel: $Nombre
credentials-file: $carpeta\<ID-del-túnel>.json
ingress:
  - hostname: $Host_
    service: http://127.0.0.1:$Puerto
  - service: http_status:404
"@
Write-Host "Pasos (solo con -Aplicar):`n  1) cloudflared tunnel login`n  2) cloudflared tunnel create $Nombre`n  3) cloudflared tunnel route dns $Nombre $Host_`n  4) config.yml en $carpeta`n"
Write-Host $config
Write-Host "`nDespués, en el panel de Cloudflare Zero Trust: una aplicación de Access para $Host_ con tu correo y MFA (access_politica.ps1 imprime la política)." -ForegroundColor Cyan
if (-not $Aplicar) { Write-Host 'Simulacro: no hice nada. Añade -Aplicar para seguir.' -ForegroundColor Yellow; exit 0 }
if (-not (Get-Command cloudflared -ErrorAction SilentlyContinue)) { Write-Host 'Falta cloudflared (instalar_cloudflared.ps1).' -ForegroundColor Red; exit 2 }

function Confirmar([string] $texto) { if ((Read-Host "$texto Escribe SI") -cne 'SI') { Write-Host 'Paro aquí.'; exit 0 } }
Confirmar 'Voy a abrir tu navegador para iniciar sesión en Cloudflare.'
& cloudflared tunnel login
Confirmar "Voy a crear el túnel '$Nombre' en tu cuenta."
& cloudflared tunnel create $Nombre
Confirmar "Voy a apuntar el DNS de $Host_ al túnel (cambia tu zona de Cloudflare)."
& cloudflared tunnel route dns $Nombre $Host_
New-Item -ItemType Directory -Force -Path $carpeta | Out-Null
$destino = Join-Path $carpeta 'config.yml'
if (Test-Path -LiteralPath $destino) { Confirmar "Ya existe $destino y lo voy a reemplazar." }
Set-Content -LiteralPath $destino -Value $config -Encoding UTF8
Write-Host "Escribí $destino. Edita <ID-del-túnel> con el que imprimió 'tunnel create'."
if ($Ejecutar) { Confirmar "Voy a encender el túnel '$Nombre' (conexión saliente a Cloudflare)."; & cloudflared tunnel run $Nombre }

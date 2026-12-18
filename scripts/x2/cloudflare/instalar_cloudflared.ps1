<#
 Asia · Cloudflare (T) · instala `cloudflared` con winget. Lo escribió Asia; NO lo ejecuta ella.
 Por defecto NO instala: muestra qué haría. Con -Aplicar te pide escribir SI. Sin administrador si winget lo permite (sin verificar).
 Antes: confirma en https://github.com/cloudflare/cloudflared/releases la versión, su licencia (Apache-2.0 según su repo, sin verificar)
 y el tamaño (unas decenas de MB, sin verificar). Esto abre una conexión SALIENTE a Cloudflare cuando lo uses; no abre puertos.
#>
[CmdletBinding()]
param([switch] $Aplicar)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { Write-Host 'No encuentro winget.' -ForegroundColor Red; exit 2 }
Write-Host 'Voy a ejecutar (solo con -Aplicar): winget install --exact --id Cloudflare.cloudflared --source winget'
winget show --exact --id Cloudflare.cloudflared --source winget
if (-not $Aplicar) { Write-Host 'Simulacro: no instalé nada. Añade -Aplicar para seguir.' -ForegroundColor Yellow; exit 0 }
$resp = Read-Host 'Revisa versión, editor y tamaño de arriba. Escribe SI para instalar'
if ($resp -cne 'SI') { Write-Host 'No instalé nada.'; exit 0 }
winget install --exact --id Cloudflare.cloudflared --source winget
Write-Host 'Listo. Sigue con crear_tunel.ps1 (también en simulacro por defecto).'

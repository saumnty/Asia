<#
 Asia · Cloudflare (T) · IMPRIME la aplicación y la política de Cloudflare Access (solo tu correo, con MFA). Lo escribió Asia; NO lo ejecuta.
 Por defecto solo imprime el JSON, para que lo pegues o lo revises en el panel de Zero Trust. Con -Aplicar lo envía a la API de Cloudflare,
 con un token que ya está en la variable de entorno CLOUDFLARE_API_TOKEN (permiso: Access: Apps and Policies Edit) y CLOUDFLARE_ACCOUNT_ID.
 El token nunca se imprime ni se pasa como argumento. Los campos del JSON salen de la documentación de Cloudflare y NO se verificaron:
 compáralos en https://developers.cloudflare.com/cloudflare-one/ antes de aplicar.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)] [ValidatePattern('^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$')] [string] $Host_,
    [Parameter(Mandatory)] [ValidatePattern('^[^@\s]{1,64}@[^@\s]{1,255}$')] [string] $Correo,
    [ValidateRange(15, 480)] [int] $SesionMinutos = 60,
    [switch] $Aplicar
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$aplicacion = [ordered]@{
    name = 'Asia remoto'; domain = $Host_; type = 'self_hosted'; session_duration = "${SesionMinutos}m"
    app_launcher_visible = $false; auto_redirect_to_identity = $false
    policies = @([ordered]@{
        name = 'Solo yo, con MFA'; decision = 'allow'; precedence = 1
        include = @(@{ email = @{ email = $Correo } })
        require = @(@{ auth_method = @{ auth_method = 'mfa' } })
    })
}
$json = $aplicacion | ConvertTo-Json -Depth 8
Write-Host $json
if (-not $Aplicar) { Write-Host 'Simulacro: no envié nada. Añade -Aplicar para crearla en tu cuenta.' -ForegroundColor Yellow; exit 0 }
if (-not $env:CLOUDFLARE_API_TOKEN -or -not $env:CLOUDFLARE_ACCOUNT_ID) { Write-Host 'Faltan CLOUDFLARE_API_TOKEN o CLOUDFLARE_ACCOUNT_ID en el entorno.' -ForegroundColor Red; exit 2 }
if ($env:CLOUDFLARE_ACCOUNT_ID -notmatch '^[0-9a-f]{32}$') { Write-Host 'CLOUDFLARE_ACCOUNT_ID no tiene el formato esperado.' -ForegroundColor Red; exit 2 }
if ((Read-Host "Voy a crear la aplicación de Access para $Host_ en tu cuenta. Escribe SI") -cne 'SI') { Write-Host 'No envié nada.'; exit 0 }
$cabeceras = @{ Authorization = "Bearer $($env:CLOUDFLARE_API_TOKEN)"; 'Content-Type' = 'application/json' }
$r = Invoke-RestMethod -Method Post -Uri "https://api.cloudflare.com/client/v4/accounts/$($env:CLOUDFLARE_ACCOUNT_ID)/access/apps" -Headers $cabeceras -Body $json
Write-Host ("Respuesta: success={0}" -f $r.success)

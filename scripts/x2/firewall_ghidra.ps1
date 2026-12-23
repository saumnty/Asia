# Bloquea la SALIDA de red del java.exe de Ghidra con una regla de Windows Firewall (Ghidra no necesita internet para analizar).
# Hay que ejecutarlo como ADMINISTRADOR. Lo corres tú; Asia nunca lo lanza.
#   .\scripts\x2\firewall_ghidra.ps1                 -> crea la regla (si no existe)
#   .\scripts\x2\firewall_ghidra.ps1 -Estado         -> dice si está (no pide administrador)
#   .\scripts\x2\firewall_ghidra.ps1 -Quitar         -> la borra (deshace todo)
#   .\scripts\x2\firewall_ghidra.ps1 -Jdk D:\otro\jdk -> otra carpeta del JDK (por defecto C:\herramientas\jdk, como Asia)
# Solo afecta a ESE java.exe: tu otro Java y el resto de programas siguen igual. /laboratorio detecta la regla y lo dice en el informe.
param([switch]$Quitar, [switch]$Estado, [string]$Jdk = "C:\herramientas\jdk")
$ErrorActionPreference = "Stop"
$Nombre = "Asia - Ghidra java.exe sin salida de red"

function Buscar-Java([string]$base) {
    $directo = Join-Path $base "bin\java.exe"
    if (Test-Path -LiteralPath $directo) { return (Resolve-Path -LiteralPath $directo).Path }
    if (Test-Path -LiteralPath $base) {
        foreach ($hijo in Get-ChildItem -LiteralPath $base -Directory) {
            $c = Join-Path $hijo.FullName "bin\java.exe"
            if (Test-Path -LiteralPath $c) { return (Resolve-Path -LiteralPath $c).Path }
        }
    }
    return $null
}

$java = Buscar-Java $Jdk
$existe = $null -ne (Get-NetFirewallRule -DisplayName $Nombre -ErrorAction SilentlyContinue)

if ($Estado) {
    if ($existe) { Write-Host "Regla ACTIVA: '$Nombre' (Ghidra no tiene salida de red)." } else { Write-Host "No hay regla: Ghidra podría salir a la red." }
    exit 0
}

$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { Write-Host "Ejecútalo como administrador (clic derecho en PowerShell > Ejecutar como administrador)."; exit 1 }

if ($Quitar) {
    if ($existe) { Remove-NetFirewallRule -DisplayName $Nombre; Write-Host "Regla quitada." } else { Write-Host "No había regla que quitar." }
    exit 0
}

if (-not $java) { Write-Host "No encuentro java.exe en $Jdk. Usa -Jdk <carpeta del JDK de Ghidra>."; exit 1 }
if ($existe) { Write-Host "La regla ya existe. Para rehacerla: -Quitar y vuelve a correrlo."; exit 0 }

New-NetFirewallRule -DisplayName $Nombre -Description "Creada por Asia (scripts\x2\firewall_ghidra.ps1). Se quita con -Quitar." `
    -Direction Outbound -Action Block -Program $java -Profile Any | Out-Null
Write-Host "Listo: bloqueada la salida de red de $java. Para deshacerlo: .\scripts\x2\firewall_ghidra.ps1 -Quitar"

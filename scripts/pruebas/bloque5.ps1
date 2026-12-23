# Bloque 5 · DISPOSITIVOS DE CASA (red local; nada sale a internet). Este script no escanea la red: Asia lo hace con tu «sí»
# (arp -a, y mDNS solo si tienes zeroconf, que NO se instala aquí). Propone tu subred, la confirmas tú.
# Ajustes temporales: asia_2_x; dispositivos_2x {real, redes_casa=[tu subred], mdns=false}; sin envíos externos.
# servidor_2x.red_local se enciende SOLO en el paso 5.C. Se restaura settings.json al final.
# Uso:  .\scripts\pruebas\bloque5.ps1 [-Red "192.168.1.0/24"]
param([string]$Red = "")
. "$PSScriptRoot\_comun.ps1"

if (-not $Red) {
    try {
        $ip = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction Stop | Where-Object { $_.PrefixLength -ge 16 -and $_.IPAddress -match '^(192\.168|10\.|172\.(1[6-9]|2\d|3[01]))' } | Select-Object -First 1
        if ($ip) { $oct = $ip.IPAddress -split "\."; $Red = "{0}.{1}.{2}.0/24" -f $oct[0], $oct[1], $oct[2] }
    } catch { }
}
if (-not $Red) { throw "No pude deducir tu red de casa. Pásala tú: -Red 192.168.1.0/24" }
if (-not (Confirm-Si "¿$Red es tu red de casa (y solo esa se escaneará con arp -a, con tu «sí» en Asia)?")) { throw "Cancelado: vuelve a correrlo con -Red <tu subred>." }

$base = @{
    "asia_2_x" = $true
    "proveedores_2x.externos" = @()
    "dispositivos_2x.real" = $true
    "dispositivos_2x.redes_casa" = @($Red)
    "dispositivos_2x.mdns" = $false
    "servidor_2x.red_local" = $false
}
$abrir = { Start-Asia }
$pasos = @(
    @{ Id = "5.A"; Titulo = "Descubrir y autorizar (capa 1)"; Texto = @("Filas C01 a C03. Asia te pregunta antes de ejecutar arp -a.") ; Accion = $abrir }
    @{ Id = "5.B"; Titulo = "TV, transmitir y Wake-on-LAN (capas 2 a 4)"; Texto = @("Filas C04 a C07. Necesitas tu TCL Google TV encendida y tu PC secundaria con WOL activo.", "Si faltan pychromecast / androidtvremote2, Asia lo dirá: NO se instalan aquí.") ; Accion = $abrir }
    @{ Id = "5.C"; Titulo = "Servidor en red local y app desde el celular"
        Texto = @("Filas C08 a C11. Enciende servidor_2x.red_local SOLO en este paso (HTTP sin cifrar, solo en tu red).", "Ten el celular en el mismo Wi-Fi.")
        Ajustes = @{ "servidor_2x.red_local" = $true }; Accion = $abrir }
)
Invoke-Bloque -Titulo "Bloque 5 · dispositivos de casa" -Base $base -Pasos $pasos

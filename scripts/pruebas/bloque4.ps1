# Bloque 4 · DOCKER (ARTEX + Camelot, en C:\lab). Este script SOLO mira (docker version, carpetas, modelos de Ollama) y abre Asia.
# Docker, ARTEX y Camelot los arranca Asia con tu «sí» comando por comando (arrancador). OJO: «docker compose up --build» puede BAJAR
# imágenes base: el arrancador lo avisa y pide «sí» siempre. Este script no hace pull ni up por su cuenta.
# Ajustes temporales: asia_2_x y laboratorio_artex_2x.real = true; sin envíos externos (nada sensible a la nube). Se restaura al final.
# Uso:  .\scripts\pruebas\bloque4.ps1
. "$PSScriptRoot\_comun.ps1"

$base = @{ "asia_2_x" = $true; "laboratorio_artex_2x.real" = $true; "proveedores_2x.externos" = @() }
$antes = {
    Write-Host "Comprobaciones locales (sin red):"
    Write-Host ("  C:\lab: {0}" -f $(if (Test-Path "C:\lab") { "existe" } else { "NO existe: sin él no hay nada que probar" }))
    foreach ($c in @("C:\lab\camelot", "C:\lab\artex-src")) { Write-Host ("  {0}: {1}" -f $c, $(if (Test-Path $c) { "existe" } else { "NO existe" })) }
    if (Get-Command docker -ErrorAction SilentlyContinue) { Write-Host "  docker: $((Invoke-Nativo "docker --version") -join " ")" } else { Write-Host "  docker: no está en el PATH" -ForegroundColor Yellow }
    if (Get-Command ollama -ErrorAction SilentlyContinue) {
        $m = ((Invoke-Nativo "ollama list") -join "`n")
        Write-Host ("  modelo qwen3-ctx16k en Ollama: {0}" -f $(if ($m -match "qwen3-ctx16k") { "sí" } else { "NO (se crea con: ollama create qwen3-ctx16k -f C:\lab\Modelfile.qwen3-ctx16k; lo haces tú)" }))
    }
    Write-Host "En la IU de ARTEX deben existir el perfil de modelo «Asia» y la empresa «Camelot-lab» (Asia no los crea) antes de D03/D04." -ForegroundColor Yellow
    Write-Host "RAM: ARTEX + PostgreSQL + modelo local juntos (D10). Cierra lo pesado antes."
}
$abrir = { Start-Asia }
$pasos = @(
    @{ Id = "4.A"; Titulo = "Guía y preparar (sin crear tareas)"; Texto = @("Filas D01 a D03. Cada comando de Docker te pide «sí».") ; Accion = $abrir }
    @{ Id = "4.B"; Titulo = "Corrida nueva en ARTEX y revisar --nueva"; Texto = @("Filas D04 a D06. Gasta tu modelo local hasta 30 min (tope de espera).", "Mide la RAM de fondo (D10): Get-Process / Administrador de tareas.") ; Accion = $abrir }
    @{ Id = "4.C"; Titulo = "Aprobar, auditar, apagar"; Texto = @("Filas D07 a D10. Al final Asia pregunta si apaga lo que prendió.") ; Accion = $abrir }
    @{ Id = "4.D"; Titulo = "Fuente real (Vault / ghdora)"; Texto = @("Fila D11. Estático y local: no usa Docker.") ; Accion = $abrir }
    @{ Id = "4.E"; Titulo = "Revisar un proyecto móvil por tipo (Flutter + APK)"; Texto = @("Fila D12. Sin --nueva no usa Docker; Ghidra pide un «sí» por librería nativa.", "Ten a mano una carpeta Flutter tuya y su APK.") ; Accion = $abrir }
)
Invoke-Bloque -Titulo "Bloque 4 · Docker (ARTEX / Camelot)" -Base $base -Pasos $pasos -Antes $antes

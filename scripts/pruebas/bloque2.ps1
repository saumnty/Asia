# Bloque 2 · VOZ Y MICRÓFONO. Todo local (Whisper en CPU, Piper, qwen3 en Ollama); no sale a internet ni gasta.
# Ajustes temporales: asia_2_x, texto_en_vivo_2x y traduccion_en_vivo_2x (con timing) activos, sin envíos externos, y opcionalmente
# la tecla de hablar (-Tecla "ctrl+f8"). Se restaura settings.json al final. No descarga modelos.
# Antes: sube el volumen, ten el micrófono y la salida de audio elegidos, y un video en inglés ya descargado (o uno tuyo en el navegador).
# Uso:  .\scripts\pruebas\bloque2.ps1 [-Tecla "ctrl+f8"]
param([string]$Tecla = "")
. "$PSScriptRoot\_comun.ps1"

$base = @{
    "asia_2_x" = $true
    "proveedores_2x.externos" = @()
    "texto_en_vivo_2x" = $true
    "traduccion_en_vivo_2x" = $true
    "traduccion_2x.timing" = $true
}
if ($Tecla) { $base["tecla_hablar_2x"] = $Tecla }
$antes = {
    Write-Host "RAM: Whisper small (~0,5 GB) y qwen3 conviven en el paso 2.D; cierra lo pesado antes (navegador con muchas pestañas, juegos)." -ForegroundColor Yellow
    Write-Host "Modelos de voz esperados en data\models y data\voices (no se descarga nada):"
    foreach ($d in @("data\models", "data\voices")) { Write-Host ("  {0}: {1}" -f $d, $(if (Test-Path (Join-Path $script:Raiz $d)) { "existe" } else { "NO existe" })) }
}
$voz = { Start-Asia @("--voz") }
$pasos = @(
    @{ Id = "2.A"; Titulo = "Diagnóstico del micrófono y /pulsar"; Texto = @("Filas V01 a V04. Mantén Ctrl+Espacio (o tu -Tecla), habla y suelta; repite en silencio.", "Pega aquí la salida de /pulsar prueba si algo sale en 0 dBFS.") ; Accion = $voz }
    @{ Id = "2.B"; Titulo = "Conversación seguida"; Texto = @("Filas V05 y V06.") ; Accion = $voz }
    @{ Id = "2.C"; Titulo = "Recordatorios que suenan"; Texto = @("Filas V07 a V09.") ; Accion = $voz }
    @{ Id = "2.D"; Titulo = "Reunión: texto en vivo y traducción (Z3/Z5)"; Texto = @("Filas V10 a V15. Pon el video en inglés ANTES de /silencio.", "El script de simulación H1 es: scripts\x2\probar_traduccion_vivo.ps1 --timing (local).") ; Accion = $voz }
    @{ Id = "2.E"; Titulo = "Detección de pantalla compartida y «Oye Asia»"; Texto = @("Filas V16 y V17. Para V16 necesitas una videollamada tuya real (sale por tu cuenta, no por Asia).") ; Accion = $voz }
)
Invoke-Bloque -Titulo "Bloque 2 · voz y micrófono" -Base $base -Pasos $pasos -Antes $antes

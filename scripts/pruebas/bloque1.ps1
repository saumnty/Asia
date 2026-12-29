# Bloque 1 · LOCAL, SIN RED. Prepara el entorno y te abre Asia paso a paso; no sale a internet ni gasta.
# Ajustes temporales: asia_2_x activo, proveedores_2x.externos vacío (ningún envío externo), aprendizaje, servidor en red local,
# dispositivos reales, ARTEX real y traducción en vivo apagados. Al final se restaura settings.json tal cual.
# Uso:  .\scripts\pruebas\bloque1.ps1
. "$PSScriptRoot\_comun.ps1"

$base = @{
    "asia_2_x" = $true
    "proveedores_2x.externos" = @()
    "aprendizaje.activo" = $false
    "servidor_2x.red_local" = $false
    "dispositivos_2x.real" = $false
    "laboratorio_artex_2x.real" = $false
    "traduccion_en_vivo_2x" = $false
}
$abrir = { Start-Asia }
$pasos = @(
    @{ Id = "1.A"; Titulo = "Ayuda, ventanita y apps"; Texto = @("Filas L01 a L04.", "Cierra Asia con /salir al acabar.") ; Accion = $abrir }
    @{ Id = "1.B"; Titulo = "Debate, ánimo, maestro, modelos, contador"; Texto = @("Filas L05 a L09.") ; Accion = $abrir }
    @{ Id = "1.C"; Titulo = "Bots que conversan (solo tu modelo local)"; Texto = @("Filas L10 a L14.", "L14: después mira data\bots\investigador.jsonl (sin texto).") ; Accion = $abrir }
    @{ Id = "1.D"; Titulo = "Escritorio, forma y servidor (solo 127.0.0.1)"; Texto = @("Filas L15 a L18.") ; Accion = $abrir }
    @{ Id = "1.E"; Titulo = "Documentos, imagen y búsqueda híbrida"; Texto = @("Filas L19 a L22.", "L22 enciende conocimiento_2x.hibrido solo en este paso (nomic-embed-text puede convivir con el 7B).")
        Ajustes = @{ "conocimiento_2x.hibrido" = $true }; Accion = $abrir }
    @{ Id = "1.F"; Titulo = "Duet /avisos sin SearXNG (D1)"; Texto = @("Filas L23 a L25. L23 corre check_avisos (simulado, no toca data\ ni config\).")
        Accion = { & $script:Py -I (Join-Path $script:Raiz "test\manual\check_avisos.py"); Start-Asia } }
    @{ Id = "1.G"; Titulo = "Laboratorio estático sobre archivos tuyos"; Texto = @("Filas L26 y L27. Ghidra pide un «sí» por corrida.", "Ten a mano un .exe tuyo y, si tienes, un APK o un firmware. (L28 pasó al bloque 4, fila D12.)") ; Accion = $abrir }
    @{ Id = "1.H"; Titulo = "Recordatorio en texto y primera /buscar en frío"; Texto = @("Filas L29 y L30.", "L30: este paso ya paró Ollama; se abre con --timing.")
        Accion = { Start-Asia @("--timing") } }
)
Write-Host "Filas L31 a L33 son manuales (cortafuegos, papel, Blender): este script no las ejecuta."
Invoke-Bloque -Titulo "Bloque 1 · local sin red" -Base $base -Pasos $pasos

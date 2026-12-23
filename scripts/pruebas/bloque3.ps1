# Bloque 3 · RED CON TU «SÍ». Cada paso sale a internet y/o gasta; ninguno corre sin que escribas «si» DOS veces
# (el de este script y el del script o comando que lanza). No instala nada: instalar_gemini_cli.ps1 NO se lanza desde aquí.
# Las claves se piden sin mostrarlas y viven solo en el entorno de esta ventana (nunca en settings ni en logs); se borran al final.
# Ajustes temporales: asia_2_x y proveedores_2x.externos = claude + openrouter; cada paso añade solo lo suyo. Se restaura al final.
# Uso:  .\scripts\pruebas\bloque3.ps1
. "$PSScriptRoot\_comun.ps1"

$base = @{ "asia_2_x" = $true; "proveedores_2x.externos" = @("claude", "openrouter") }
$x2 = Join-Path $script:Raiz "scripts\x2"
$antes = {
    Write-Host "Esto NO toca nada en red por sí mismo. Gastos posibles de los pasos: 1 consulta Brave (de 1000 gratis/mes), 1 pedido OpenRouter :free (0 USD)," -ForegroundColor Yellow
    Write-Host "2 a 3 llamadas de tu plan de Claude Code (modo código) y 1 llamada /delegar. Pip-audit y las citas de Wikipedia salen a la red sin gasto." -ForegroundColor Yellow
}
$pasos = @(
    @{ Id = "3.A"; Titulo = "Brave real (E1 y E2)"; Cuesta = "1 consulta a Brave (gratis, tope 1000/mes) con tu BRAVE_API_KEY."
        Texto = @("Fila R01 (con clave) y R02 (sin clave: no sale a la red).")
        Accion = { Write-Host "  R02 primero, sin clave:"; & "$x2\probar_brave_real.ps1"
            if (Read-ClaveTemporal "BRAVE_API_KEY") { Write-Host "  R01, con clave (te pide su propio «si»):"; & "$x2\probar_brave_real.ps1" } } }
    @{ Id = "3.B"; Titulo = "OpenRouter real (F1 a F3)"; Cuesta = "1 pedido a un modelo :free de OpenRouter (0 USD; techo supuesto 50/día)."
        Texto = @("Filas R03 a R05.")
        Accion = { if (Read-ClaveTemporal "OPENROUTER_API_KEY") {
                Write-Host "  R03:"; & "$x2\probar_openrouter_real.ps1"
                Write-Host "  R05 (no :free, no debe enviar nada):"; & "$x2\probar_openrouter_real.ps1" --modelo openai/gpt-4o
                Write-Host "  R04 se hace dentro de Asia: /proveedores"; Start-Asia } } }
    @{ Id = "3.C"; Titulo = "Nivel 2 con tu nombre tapado (/preguntar y /subir)"; Cuesta = "Envía una pregunta pública a OpenRouter :free (y, con tu «sí» por proveedor, al siguiente)."
        Texto = @("Filas R06 y R07. Mira la vista previa: debe decir «el usuario», no tu nombre.")
        Accion = { if (Read-ClaveTemporal "OPENROUTER_API_KEY") { Start-Asia } } }
    @{ Id = "3.D"; Titulo = "Gemini CLI por tu plan (K3 a K5)"; Cuesta = "Pregunta pública por Gemini CLI (tu plan de Google AI Pro)."
        Texto = @("Filas R08 a R10. K1/K2 (instalar e iniciar sesión) los haces TÚ a mano: este script no instala nada.", "Si gemini_cli_2x no está en tu settings, sáltalo.")
        Ajustes = @{ "proveedores_2x.externos" = @("openrouter", "gemini-cli", "gemini") }; Accion = { Start-Asia } }
    @{ Id = "3.E"; Titulo = "Modo código con el Claude Code real (MC1 a MC10)"; Cuesta = "Gasta 2 llamadas de tu plan (3 con -Compact) y hasta 8 más si haces MC10. Crea C:\juguete\repo si no existe (te pregunta)."
        Texto = @("Filas R11 a R20. Antes, una sola vez: scripts\x2\probar_modo_codigo_real.ps1 -IniciarSesion (lo lanzas tú).")
        Accion = { & "$x2\probar_modo_codigo_real.ps1"; Start-Asia } }
    @{ Id = "3.F"; Titulo = "Bots con un bot en la nube"; Cuesta = "El resumen del debate (≤1500 caracteres) sale a OpenRouter :free."
        Texto = @("Fila R21.") ; Accion = { if (Read-ClaveTemporal "OPENROUTER_API_KEY") { Start-Asia } } }
    @{ Id = "3.G"; Titulo = "Autoaprendizaje con Wikipedia + Brave"; Cuesta = "Consultas reales a Wikipedia y 1 a Brave; el verificador usa OpenRouter :free."
        Texto = @("Filas R22 a R24. Se enciende aprendizaje.activo y aprendizaje_2x.confirmar solo en este paso.")
        Ajustes = @{ "aprendizaje.activo" = $true; "aprendizaje_2x.confirmar" = $true; "proveedores_2x.externos" = @("openrouter") }
        Accion = { [void](Read-ClaveTemporal "BRAVE_API_KEY"); [void](Read-ClaveTemporal "OPENROUTER_API_KEY"); Start-Asia
            Write-Host "  R24: check_aprender --real (pregunta todo antes de salir a la red):"; & $script:Py (Join-Path $script:Raiz "test\manual\check_aprender.py") --real } }
    @{ Id = "3.H"; Titulo = "Claude por /delegar y contador"; Cuesta = "1 llamada de tu plan de Claude (segunda opinión por /delegar)."
        Texto = @("Filas R25 y R26.") ; Accion = { & "$x2\probar_claude_real.ps1"; Start-Asia } }
    @{ Id = "3.I"; Titulo = "pip-audit y Wikipedia en la web"; Cuesta = "pip-audit consulta el índice de avisos de PyPI; check_wikipedia_local_web --real consulta Wikipedia."
        Texto = @("Filas R27 y R28 (en R28, dentro de Asia: «quién fue Marie Curie» con y sin internet).")
        Accion = { & $script:Py (Join-Path $script:Raiz "test\manual\check_pip_audit.py"); & $script:Py (Join-Path $script:Raiz "test\manual\check_wikipedia_local_web.py") --real; Start-Asia } }
    @{ Id = "3.J"; Titulo = "Espejos del examen de estándares (solo listar)"; Texto = @("Fila R29. SIN -Si: solo lista licencias y tamaños; no clona ni baja nada. Clonar es decisión tuya, a mano, con -Si.")
        Accion = { & "$x2\lab\clonar_espejos_examen.ps1" } }
)
Invoke-Bloque -Titulo "Bloque 3 · red con tu sí" -Base $base -Pasos $pasos -Antes $antes

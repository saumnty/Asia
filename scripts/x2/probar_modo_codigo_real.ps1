# El MODO CÓDIGO con Claude Code REAL sobre un repo de juguete. GASTA tu plan de Claude Code (2 llamadas; 3 con -Compact). La corres tú.
# Cada «sí» (abrir, enviar a Claude, pruebas, aplicar) lo escribes tú viendo lo que se muestra. No enciende ningún flag ni toca
# config\settings.json; no hace push ni commit en tu repo. Deja un resumen sin texto de Claude en logs\checks\probar_modo_codigo_real.txt.
#
#   Primera vez (inicia sesión en la casa de código, distinta de la de /delegar):  .\scripts\x2\probar_modo_codigo_real.ps1 -IniciarSesion
#   Después:                                                                        .\scripts\x2\probar_modo_codigo_real.ps1 [-Repo C:\juguete\repo] [-Compact]
param([switch]$IniciarSesion, [switch]$Compact, [string]$Repo = "C:\juguete\repo")
$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $raiz
$argumentos = @("--repo", $Repo)
if ($IniciarSesion) { $argumentos += "--iniciar-sesion" }
if ($Compact) { $argumentos += "--compact" }
& "$raiz\.venv\Scripts\python.exe" -I "$raiz\test\manual\probar_modo_codigo_real.py" @argumentos
exit $LASTEXITCODE

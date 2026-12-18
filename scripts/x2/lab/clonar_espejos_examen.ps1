<#
Copias (git clone --mirror) de apps hechas para ser VULNERABLES, para el examen de `/laboratorio fuente`.
Las copias van a C:\archivo_repos como las demás (owner__repo.git) y NO se ejecutan, instalan ni compilan nunca.

USO
  .\clonar_espejos_examen.ps1                       # solo MUESTRA la lista con licencia y tamaño; no clona nada
  .\clonar_espejos_examen.ps1 -Si                   # clona las de la lista que no superen -MaxMB
  .\clonar_espejos_examen.ps1 -Si -Solo juice-shop__juice-shop,OWASP__NodeGoat

DESPUÉS, el examen (lee las copias con `git ls-tree`/`cat-file`; no ejecuta nada de ellas):
  .venv\Scripts\python.exe -m core.x2.lab.examen C:\archivo_repos\OWASP__NodeGoat.git --verdad docs\examen\verdad.json --muestra 20
  .venv\Scripts\python.exe -m core.x2.lab.examen C:\archivo_repos\juice-shop__juice-shop.git --juice <challenges.yml extraído a mano>

La lista, licencias y tamaños se consultaron el 2026-12-18 con la API pública de GitHub (tamaño = lo que GitHub dice que pesa el repo, historial incluido;
la copia mirror puede pesar algo más). Los tamaños y licencias pueden haber cambiado: el script no los vuelve a consultar.
#>
param(
    [switch]$Si,
    [string]$Destino = "C:\archivo_repos",
    [int]$MaxMB = 400,
    [string[]]$Solo = @()
)
$ErrorActionPreference = "Stop"

# nombre de carpeta (sin .git) | URL | licencia (según GitHub) | tamaño KB | lenguajes que Asia lee | nota
$candidatos = @(
    @("juice-shop__juice-shop", "https://github.com/juice-shop/juice-shop", "MIT", 323027, "TypeScript/JS", "La app vulnerable más completa (retos documentados en data/static/challenges.yml). Pesada."),
    @("WebGoat__WebGoat", "https://github.com/WebGoat/WebGoat", "GitHub no la reconoce (NOASSERTION): REVISA su LICENSE a mano antes de usarla", 109816, "Java", "Lecciones guiadas de OWASP, Spring."),
    @("OWASP__NodeGoat", "https://github.com/OWASP/NodeGoat", "Apache-2.0", 9227, "JavaScript", "Express + MongoDB, sigue el Top 10. Sin cambios desde 2024."),
    @("dineshshetty__Android-InsecureBankv2", "https://github.com/dineshshetty/Android-InsecureBankv2", "MIT", 59998, "Java (Android)", "App Android vulnerable + servidor Python 2."),
    @("adeyosemanputra__pygoat", "https://github.com/adeyosemanputra/pygoat", "MIT", 19004, "Python (Django)", "Django vulnerable, del equipo de OWASP."),
    @("anxolerd__dvpwa", "https://github.com/anxolerd/dvpwa", "MIT", 1002, "Python (aiohttp)", "Pequeña: SQLi, XSS, CSRF, deserialización."),
    @("payatu__diva-android", "https://github.com/payatu/diva-android", "GPL-3.0", 123, "Java (Android)", "Diminuta: almacenamiento, logs, SQLi, WebView."),
    @("OWASP__MASTG-Hacking-Playground", "https://github.com/OWASP/MASTG-Hacking-Playground", "GPL-3.0", 78089, "Java/Kotlin (Android)", "Apps de ejemplo de la guía MASTG de OWASP.")
)
# Descartadas: DVWA (PHP: Asia no lo lee), we45/Vulnerable-Flask-App (sin licencia declarada).

Write-Host ""
Write-Host "Candidatas para el examen (tope por defecto $MaxMB MB; destino $Destino)" -ForegroundColor Cyan
Write-Host ("{0,-40} {1,9}  {2,-18} {3}" -f "Carpeta", "Tamaño", "Licencia", "Lenguajes")
foreach ($c in $candidatos) {
    $mb = [math]::Round($c[3] / 1024, 1)
    $lic = if ($c[2].Length -gt 18) { $c[2].Substring(0, 15) + "..." } else { $c[2] }
    $marca = if ($mb -gt $MaxMB) { "  (supera el tope)" } else { "" }
    Write-Host ("{0,-40} {1,6} MB  {2,-18} {3}{4}" -f ($c[0] + ".git"), $mb, $lic, $c[4], $marca)
}
if (-not $Si) {
    Write-Host ""
    Write-Host "No cloné nada. Para clonar: .\clonar_espejos_examen.ps1 -Si [-Solo nombre1,nombre2] [-MaxMB 400]" -ForegroundColor Yellow
    return
}

$base = [System.IO.Path]::GetFullPath($Destino)
if (-not (Test-Path -LiteralPath $base -PathType Container)) { throw "No existe la carpeta de destino: $base" }
$antesPrompt = $env:GIT_TERMINAL_PROMPT; $antesLfs = $env:GIT_LFS_SKIP_SMUDGE
$env:GIT_TERMINAL_PROMPT = "0"        # nunca preguntar usuario ni contraseña
$env:GIT_LFS_SKIP_SMUDGE = "1"        # no bajar archivos grandes de LFS
try {
foreach ($c in $candidatos) {
    if ($Solo.Count -gt 0 -and ($Solo -notcontains $c[0])) { continue }
    $mb = [math]::Round($c[3] / 1024, 1)
    if ($mb -gt $MaxMB) { Write-Host "Salto $($c[0]): pesa unos $mb MB (tope $MaxMB). Sube -MaxMB si la quieres." -ForegroundColor Yellow; continue }
    $dest = [System.IO.Path]::GetFullPath((Join-Path $base ($c[0] + ".git")))
    if (-not $dest.StartsWith($base, [System.StringComparison]::OrdinalIgnoreCase)) { throw "Ruta fuera del destino: $dest" }
    if (Test-Path -LiteralPath $dest) { Write-Host "Ya existe $($c[0]).git: no la toco." -ForegroundColor Yellow; continue }
    Write-Host "Clono $($c[1]) (≈ $mb MB)..." -ForegroundColor Cyan
    git clone --mirror --quiet $c[1] $dest
    if ($LASTEXITCODE -ne 0) { Write-Host "Falló el clon de $($c[0]); sigo con la siguiente." -ForegroundColor Red; continue }
    $head = (git --git-dir $dest rev-parse HEAD).Trim()
    $rama = (git --git-dir $dest symbolic-ref --short HEAD).Trim()
    $fecha = (git --git-dir $dest log -1 --format=%cs HEAD).Trim()
    Write-Host ("Lista. Fila para INDICE.md:`n| ``{0}.git`` | {1} | {2:yyyy-MM-dd} | ``{3}`` ({4}, {5}) | {6} | S+: examen de /laboratorio fuente. Sin ejecutar |" -f $c[0], $c[1], (Get-Date), $head, $rama, $fecha, $c[2])
}
} finally {
    $env:GIT_TERMINAL_PROMPT = $antesPrompt; $env:GIT_LFS_SKIP_SMUDGE = $antesLfs      # no dejar las variables puestas en tu sesión
}
Write-Host ""
Write-Host "Nada se ejecutó, instaló ni compiló. Apunta las filas en C:\archivo_repos\INDICE.md." -ForegroundColor Green

# Reporte de la noche · 29 al 30-nov-2026

Los 5 pasos que pediste. Todo en `main`, **sin push**, con `asia_2_0` **apagado**. El reporte de la noche anterior
está en `NOCHE_REPORTE_2026-11-29.md`.

**Respetado:** sin push, sin modelos (ni descargas ni corridas), sin Claude Code real, sin leer ni pedir la clave de
Brave, sin cambiar `config/` ni `memory/*.json`. La red solo se usó para las instalaciones (PyPI, winget y GitHub).
No abrí `config/settings.json`; el laboratorio sí lo recorrió, en local. En C: hubo 106 GB libres o más cada vez que
miré (antes de las instalaciones y de varios pytest, no de todas las corridas parciales). No hubo que revertir pasos.

## 1. Commits

| Commit | Paso | pytest completo |
|---|---|---|
| `e6ef5b2` | 1. `config/defaults.json` protegido | rc=0 · 5717 pasan, 2 saltadas |
| `5679880` | 2. Arreglos de la revisión de Opus | rc=0 · 5739 pasan, 2 saltadas |
| `9f3276d` | 3. Instalaciones, `check_mcp`, laboratorio y sus arreglos | 1.º rc=1 (1 falló) · 2.º rc=0 · 5784 pasan, 2 saltadas |
| `850fbc8` | 4. Los 3 puntos de B7 y la segunda revisión de Opus | rc=0 · 5824 pasan, 2 saltadas |
| (este) | 5. `pip-audit` sin código del repo y documentos | rc=0 · 5828 pasan, 2 saltadas |

El fallo del paso 3 era de una prueba que daba por hecho que `mypy` no estaba instalado.

## 2. Lo más importante que apareció

1. **Anterior y también en 1.0:** una ruta de red con las barras mezcladas (`\/equipo\c$\…`) esquivaba todas las
   protecciones por ruta. Arreglado.
2. **`mcp-server-git` real:** `git_show HEAD:.env` pasaba sin preguntar. Arreglado, junto con sus variantes.
3. **`pip-audit`:** sus dos modos ejecutaban una carpeta `pip/` del repo auditado, también el de "solo la lista".
   Estaban desactivados, así que nunca pasó. Con `PYTHONSAFEPATH=1` no se ejecuta nada del repo.
4. **El laboratorio no funcionaba con las herramientas reales:** en la primera corrida solo 3 daban resultado. Ninguna
   se dio por limpia sin serlo.
5. Otro de MCP: una ruta con `~` se juzgaba distinta de la que abría el servidor. Arreglado.

## 3. Instalado

| Qué | Versión | Origen | Peso instalado |
|---|---|---|---|
| mcp-server-git (Anthropic) | 2026.11.27 | PyPI, `.venv` | 0,4 MB (y su SDK `mcp` 2.3.0, 2,8 MB) |
| pip-audit | 2.10.1 | PyPI, `.venv` | 0,5 MB |
| ruff | 0.17.6 | PyPI, `.venv` | 27,4 MB |
| bandit | 1.9.4 | PyPI, `.venv` | 1,2 MB |
| mypy | 2.4.1 | PyPI, `.venv` | 42,9 MB |
| detect-secrets | 1.5.0 | PyPI, `.venv` | 0,9 MB |
| yamllint | 1.38.0 | PyPI, `.venv` | 0,5 MB |
| gitleaks | 8.30.1 | winget → GitHub oficial (hash verificado) | 21,6 MB |
| hadolint | 2.15.1 | winget → GitHub oficial (hash verificado) | 81,4 MB |

- Con dependencias, en el `.venv` son 38 paquetes y **97 MB**; solo ruedas binarias. Antes ocupaba 2568 MB.
- El único paquete que ya estaba y cambió: `idna` 3.16 → 3.20 (lo exige `mcp`).
- `pip check` sigue marcando `gtts` con `click` 8.5.0; ese aviso ya estaba.
- winget instaló para tu usuario, sin administrador, y **añadió `WinGet\Links` a tu PATH de usuario**: abre una
  terminal nueva para que `gitleaks` y `hadolint` aparezcan.
- No instalé `hypothesis` (no estaba en tu lista). No añadí nada a `requirements*.txt`.

## 4. `check_mcp` y `/laboratorio`

**`check_mcp` sobre Asia:** 4/4 OK. 14 herramientas, `git_status` libre y la escritura preguntó (sin terminal cuenta
como "no": no se creó la rama). En un repo de juguete, respondiendo "sí", sí la creó. Usé una copia del ejemplo en
mi carpeta temporal.

**Laboratorio sobre Asia** (última corrida; llamé a `analizar()` con el flag apagado y respondí "sí" a la corrida):

| Herramienta | Estado | Hallazgos | Tiempo |
|---|---|---|---|
| exposicion | expuesto | 9 | — |
| ruff | expuesto | 645 | 1 s |
| bandit | expuesto | 6229 | 28 s |
| mypy | expuesto | 484 | 10 s (91 s sin caché) |
| gitleaks | expuesto | 7 | 3 s |
| detect-secrets | expuesto | 50 | 65 s |
| yamllint | limpio | 0 | 1 s |
| pip-audit | no evaluado | — | modos desactivados |
| hadolint | no aplica | — | no hay Dockerfile |
| hypothesis, atheris | no evaluado | — | sin instalar; sin arnés |

- Total 7424: alta 137, media 503, baja 6784. No revisé la calidad de los hallazgos de ruff, bandit y mypy.
- `exposicion` y `gitleaks`: todo en `test/` (y una copia en `.claude/worktrees` en una corrida previa).
- `detect-secrets` fuera de `test/`: cadenas hexadecimales en `logs/`, `data/deshacer/` y `runner.py` (parecen
  hashes), la palabra "secret" en `defaults.json`, un documento y dos salidas del propio laboratorio, y una "Private
  Key" en un parche de rea sin versionar. **No los comprobé uno por uno.**
- El informe está en `docs/laboratorio/asia-2026-11-30.md`, **sin versionar** (lista rutas locales; el repo es
  público). Es anterior a los arreglos del paso 4: no trae la lista de carpetas excluidas.
- Estas corridas y `check_mcp` dejaron líneas en `logs/permisos.jsonl` y `logs/mcp.jsonl`, salidas en
  `data/comandos/` (se borran a los 7 días) y cachés de mypy y ruff.

**Qué cambié para que funcionaran:** fuera dependencias, cachés y copias (`.venv` eran 58 000 archivos); tope de
10 MB en los buscadores de secretos (hay un ZIM de 13 GB); `mypy --explicit-package-bases`; `gitleaks` sin avisos
mezclados con su JSON; `AppData` vacío en la carpeta temporal (para `hadolint`). Las salidas reales de las 7, sobre
proyectos de juguete, quedaron como muestras de prueba.

## 5. Cambios que vas a notar

- **También en 1.0:** ya no puedes pedirle a Asia que edite `config/defaults.json`; y una carpeta de trabajo en una
  unidad de red deja de valer.
- 2.0: un enlace duro a un secreto en cualquier carpeta no pasa; `/arnes verificar` pregunta antes de `mypy`; un
  servidor MCP no toma su programa de un proyecto en el que trabajas (usa `path_extra` si es tuyo).

## 6. Lo que quedó a medias

- **B5:** falta el segundo servidor (GitHub, pide token) y tu "Terminado". Sigue abierto que el diff de un commit
  (`git_show`, `git_diff`, `git_log`) enseña el contenido de cualquier archivo, también de un `.env` versionado.
- **B7:** cumple "≥ 5 herramientas reales" con mi llamada directa; falta tu `/laboratorio`.
- **B3, B4 y B6:** no avancé: lo que queda pide modelo, red o Claude Code.
- La revisión de Opus del paso 4 dejó abiertos sus puntos 1, 2, 5 y 6 (abajo) y tres menores (`2_0_PLAN.md`, B7).
- **Sin segunda revisión:** los arreglos de las dos revisiones de esta noche y el cambio de `pip-audit`.
- Con `pip-audit` no comprobé nada con red: solo lo que lanza antes de consultar PyPI.

## 7. Decisiones que necesito de ti

1. **¿Activar los modos de `pip-audit`?** Recomiendo activar los dos. Sin red comprobé que no ejecutan nada del repo,
   y el código del modo "lista" solo lee las versiones. Después, una corrida contigo con red.
2. **El repo auditado puede callar hallazgos** (`.gitleaksignore`, `.bandit`, `ruff.toml`, comentarios). Recomiendo
   ignorarlos en `gitleaks` y `detect-secrets` y respetarlos en las demás. Saldrán más falsos positivos en `test/`.
   El comentario `gitleaks:allow` no se puede ignorar: recomiendo marcar "desconocido" si aparece.
3. **`venv` o `node_modules` dentro de una subcarpeta** se excluyen aunque sean código. Recomiendo excluir una
   `venv` solo si tiene `pyvenv.cfg` y dejar `node_modules` como está.
4. **Enlace duro a un archivo de fuera de tus carpetas:** hoy se juzga como de dentro. Recomiendo tratarlo como de
   fuera: leer pregunta y escribir se prohíbe.
5. **`/arnes verificar`:** aunque digas "no" a `mypy`, `pytest` corre libre y ejecuta código del proyecto. Recomiendo
   una sola pregunta, "ejecutar código del proyecto", que cubra los dos.
6. **MCP de git y secretos versionados:** recomiendo no conectarlo a un repo sin pasarle antes `exposicion`, y no
   conectarlo si versiona secretos.
7. **`docs/laboratorio/`:** recomiendo añadirlo a `.gitignore`.
8. **Fijar las herramientas:** recomiendo un `requirements-lab.txt` con las versiones de arriba.

## 8. Decisiones que tomé sin preguntarte

- `defaults.json`: protegida la escritura; leerlo sigue libre (no lleva claves).
- Rutas de MCP que empiezan por `~`: se rechazan, en vez de juzgar las dos formas.
- Ejemplo de MCP: ejecutable del `.venv`, `path_extra` con git, `git_merge` como escribir y `git_remote` como leer.
- Laboratorio: las exclusiones y el tope de 10 MB; `gitleaks` usa la configuración de Asia, no la del repo.
- `pip-audit`: añadí `PYTHONSAFEPATH=1`, pero los modos siguen desactivados.
- Archivé el reporte anterior con su fecha en vez de añadir encima.

## 9. Pruebas nuevas para ti

Añadidas a `PRUEBAS_SEMANA.md`: laboratorio con las herramientas reales, MCP de git real, `/arnes verificar` y, sin
flag, el veto de `defaults.json`. `pip-audit` con red queda para cuando decidas.

## 10. Modelos

| Parte | Modelo |
|---|---|
| Implementación, instalaciones, diagnósticos, pruebas, pytest y documentos | Sonnet 5.5 |
| Revisión del paso 2 (`179a986` y paso 1), en solo lectura | Opus 5.5 (subagente) |
| Revisión de permisos de los pasos 3 y 4, en solo lectura | Opus 5.5 (subagente) |

No usé Haiku ni Fable. Dos desvíos de tus reglas: el cambio de permisos del paso 1 lo escribió Sonnet y lo revisó
Opus después; y el de `pip-audit` (paso 5) no tuvo revisión de Opus. pytest lo corrí yo en segundo plano.

## 11. Después de tus respuestas (30-nov)

Aprobaste las 8 decisiones, con la 1 solo si la revisión de Opus salía limpia. Sin push, flag apagado, sin
instalaciones, sin cambios en `config/` ni `memory/`.

| Commit | Qué | pytest completo (lo corrió Haiku) |
|---|---|---|
| `7f292b9` | D2: el repo no calla a los buscadores de secretos | rc=0 · 5855 pasan, 2 saltadas |
| `f6b820b` | D3: `venv` solo con `pyvenv.cfg` | rc=0 · 5865 |
| `7ff2161` | D4: enlace duro hacia fuera = de fuera | rc=0 · 5881 |
| `2c7902f` | D5: una sola pregunta en `/arnes verificar` | rc=0 · 5886 |
| `cafa3fa` | D6: auditoría antes del MCP de git | 1.º rc=1 (6 fallan) · 2.º rc=0 · 5927 |
| `1681da8` | D7: git ignora `docs/laboratorio/` | rc=0 · 5928 |
| `16e0cdf` | D8: `requirements-lab.txt` | rc=0 · 5937 |
| `8278027` | Arreglos de la revisión | rc=0 · 5947 |
| (este) | Dos arreglos menores, prueba de `pip-audit` y documentos | rc=0 · 5963 pasan, 2 saltadas |

**Revisión de Opus (solo lectura).**
- Arreglos posteriores a las dos revisiones de anoche: **limpio**.
- `pip-audit` (`765ea77`): **no limpio**. Modo "lista" bien; en el modo del `.venv`, un `*.egg-link` del repo hacía que
  `pip` leyera fuera de él (reproducido) y con una ruta de red contactaría ese servidor (deducido); además podía dar
  "limpio" con metadatos inventados. Menores: `pip-audit` tomado del PATH y `git_show` de un blob.
- Todo arreglado. La segunda revisión dio **limpio** sobre el código arreglado y dejó tres menores: dos arreglados
  (enlaces seguidos antes de comprobarlos; `python -I -m pip install` sin la pregunta del nombre del paquete, fallo
  anterior) y uno aceptado (un `METADATA` con enlace duro). **Esos dos últimos arreglos no pasaron por otra revisión.**

**`pip-audit`: no activé ningún modo.** La condición era que la revisión saliera limpia y no salió; además, el modo
del `.venv` arreglado ya no es el que aprobaste. Recomiendo correr la prueba 7 de `PRUEBAS_SEMANA.md` y, si sale
bien, activar los dos.

**Lo que vas a notar.**
- El MCP de git **ya no trabaja sobre Asia**: su historial tiene `config/settings.json` y `memory/preferences.json`, y
  cuatro pruebas tienen claves falsas sin marcar (con marca también contarían). Cada llamada tarda 5–7 s más allí.
- Un archivo enlazado con otro de fuera (entornos de `uv` o `pnpm`) pregunta al leerlo y no se puede escribir.
- `/arnes verificar` sin un sí ya no corre `pytest`.

**Decisiones que necesito de ti.**
1. **Activar `pip-audit`.** Recomiendo los dos modos, después de la prueba 7.
2. **Datos personales en el historial público.** Esos dos archivos ya no se siguen, pero están en commits que ya están
   en `origin/main`. No los abrí, así que no sé si llevan algo sensible. Recomiendo que los mires tú
   (`git log -p --all -- config/settings.json memory/preferences.json`). Si hay alguna clave, cámbiala primero.
   Reescribir el historial pide un push forzado y solo lo haría con tu orden.
3. **MCP de git sobre Asia.** Recomiendo dejarlo negado hasta resolver la 2, sin añadir excepciones.

**Decisiones que tomé.** `exposicion` no cambió en el laboratorio; en la puerta del MCP sus marcas de "permitido" no
cuentan. La puerta niega también datos personales y archivos de más de 1 MB, y pide permiso antes de auditar fuera de
tus carpetas. Un `.gitleaksignore` vacío también da "desconocido". Las pruebas corrieron con la carpeta de enlaces de
winget en el PATH para no saltarse las de `gitleaks`.

**Modelos.** Opus 5.5: implementó D2, D4, D5, D6 y los arreglos; dos revisiones en solo lectura, hechas por un Opus
que no había escrito ese código. Haiku 5.5: cada pytest completo. Sonnet 5.5: D3, D7, D8, la prueba manual de
`pip-audit`, documentos y commits. D3 cambia qué se excluye en el laboratorio y no tuvo revisión aparte, salvo la
mirada rápida de la primera revisión a los commits del día.


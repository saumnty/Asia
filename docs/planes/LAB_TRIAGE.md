# Triage del laboratorio · 5-dic-2026

Fuente: `docs/laboratorio/asia-2026-12-05.md` (21:06; **no se ha cambiado código** para esto). Total: 7982 hallazgos,
**163 altos**, 4 herramientas sin evaluar. Sin abrir valores de secretos: solo archivo, línea y tipo. Hecho por
Sonnet 5.5 (leer, contar, clasificar); sin red ni modelos.

## Los 163 altos

| Grupo | Nº | Qué es | Veredicto |
|---|---|---|---|
| detect-secrets en `logs/` | 50 | `permisos.jsonl` (40) y `mcp.jsonl` (10): ids y hashes en hexadecimal | **Ruido de datos.** Carpeta ignorada por git, sin archivos seguidos |
| detect-secrets en `data/` | 24 | `deshacer/diario.jsonl` (13), `m/*.json` (5), `comandos/*.txt` (4), `config_buena/defaults.json`, un `CACHEDIR.TAG` de un modelo | **Ruido de datos.** `data/` está ignorada entera |
| detect-secrets en `test/` | 22 | claves de mentira de las pruebas del filtro de secretos y fixtures | **Ruido de pruebas** (ya revisado: 1_1_ANALIZADORES) |
| exposicion en `test/` | 9 | los 9 de siempre: claves falsas en `test_secrets_filter.py`, `test_web_consulta.py`, `test_laboratorio.py`, `test_openrouter.py` | **Ya conocidos** (2_0_PLAN: «exposicion 9») |
| gitleaks en `test/` | 8 | `generic-api-key` y AWS de mentira en pruebas y un fixture | **Ruido de pruebas / ya conocidos** (antes eran 7) |
| detect-secrets fuera de `test/`, `logs/`, `data/` | 4 | `config/defaults.json:25` (es el *nombre* `external_secret_policy`, no un valor), `core/maraton/runner.py:58` (el hash del árbol vacío de git), `docs/planes/2_0_PLAN.md` ×2 (prosa que dice «SECRETOS») | **Falso positivo.** Pendiente solo mirarlo tú a ojo (ver abajo) |
| ruff F811 en `test/` | 30 | fixtures de pytest reimportadas (`repo`, `raiz`, `brain`, `casa`…) | **Ya conocido** (1_1: «F811 (29): fixtures reimportadas»); estilo, no bug |
| ruff FURB/FLY en `test/` y un notebook | 5 | `removesuffix`, `re.S`/`re.M`, concatenaciones | **Real pero menor**: estilo |
| ruff FURB/FLY en código | 11 | `removeprefix`/`removesuffix`, `re.I`, `Path.cwd()`; en `core/` y `tools/` | **Real pero menor**: estilo, sin riesgo. Opcional |
| **Reales de seguridad** | **0** | | Ninguno de los 163 es una clave real ni una vulnerabilidad |

Comprobación extra (sin imprimir nada): pasé el filtro de secretos de Asia (`core/secrets_filter.redact`) por las 74
líneas de `logs/` y `data/` que marca detect-secrets: **0** cambian, es decir, ninguna contiene algo que Asia reconozca
como clave. No es una prueba (el filtro no ve todo), pero apoya «hashes e ids».

Lo único que te toca mirar tú: `config/defaults.json:25` y `core/maraton/runner.py:58`, solo para confirmar a ojo que son
lo que digo (no los he abierto para volcarlos).

## Qué herramientas faltaron (4)

| Herramienta | Motivo | Qué haría falta |
|---|---|---|
| pip-audit | «modo del .venv desactivado» (R4): no se ha comprobado que sus opciones no instalen ni ejecuten paquetes | decidirlo tú (2_0_FALTA, B7); además sale a PyPI |
| atheris | no hay arnés de fuzzing | escribir un arnés; fuera de 2.0 |
| hadolint | no hay Dockerfile | nada: no aplica |
| hypothesis | no instalada | `pip install hypothesis` (pide tu permiso; no lo hago) |

Además, **bandit y mypy** salieron «expuesto» pero solo se *listan* 200 de bandit: el resto (7127) se recorta («… y 7127
más»), así que lo bajo no se puede triar desde el informe.

## Bandit: qué hacer con `.bandit` y qué excluir

Hechos: **no existe** `.bandit` en la raíz, y D2/PRUEBAS_SEMANA dan por hecho que se respeta. El adaptador
(`core/laboratorio/adaptadores.py:484`) lanza `bandit -f json -q -x '<>' -r <rutas escritas una a una>`, sin `--ini`
ni `-c`. Bandit solo busca un `.bandit` dentro de las rutas que recibe, y las que recibe son subcarpetas, no la raíz
(sin verificar contra el bandit instalado), así que **aunque lo creáramos, hoy no se leería**.

Propuesta (sin aplicar):

1. Decidir primero si de verdad se quiere respetar (D2). Si sí, o bien pasar `--ini <raíz>/.bandit` en `planear_bandit`
   cuando el archivo exista, o bien leer `[tool.bandit]` de `pyproject.toml` con `-c pyproject.toml`. Un cambio de código
   con su prueba; no hecho esta noche.
2. Contenido sugerido, para quitar el ruido sin esconder riesgos de verdad:
   ```
   [bandit]
   exclude = ./test,./pruebas,./scripts/b8
   skips = B101
   ```
   `B101` (assert) es lo que explica casi todo el volumen en `test/` (6766 hallazgos, ~163 de las 200 filas listadas).
   Mejor excluir `test/` entera que saltar B101 en `core/` (un assert ahí sí es una decisión de diseño que conviene ver).
3. **No** saltar B404/B603/B607/B606 (así lanza Asia sus programas): son «bajo», pero dicen dónde se ejecutan
   subprocesos, que es lo que un laboratorio de seguridad debe enseñar. Se quedan, ordenados al final.
4. B608 (SQL por texto, 10), B314/B405 (XML, 2+2) y B102 (`exec`, 4): ya revisados en 1_1_ANALIZADORES; documentarlos
   con `# nosec` y la razón en el sitio, para que no vuelvan a salir como «medio».

## Qué excluir para reducir ruido (detect-secrets y gitleaks)

- `logs/` y `data/`: ignoradas por git, sin nada seguido. Son los 74 de los 100 de detect-secrets. Hoy el laboratorio
  las escanea porque detect-secrets lee archivos que git no sigue (`--all-files`, a propósito: un secreto en un
  archivo ignorado igual se filtra al compartir carpeta). Propuesta: **no excluirlas**; en su lugar, agruparlas en
  el informe bajo «datos locales (ignorados)», fuera de «prioridad alta», porque no se pueden subir por accidente.
- `test/`: 39 de los hallazgos son claves de mentira a propósito. Propuesta: un `.secrets.baseline` / `.gitleaksignore`
  *respetado* (hoy el laboratorio los ignora por diseño, D2), o más simple, bajar a «baja» todo hallazgo de secretos
  dentro de `test/` cuyo archivo ya esté en una lista revisada a mano.
- `config/defaults.json:25` y `core/maraton/runner.py:58`: `# pragma: allowlist secret` en esa línea (la herramienta lo
  ignora hoy; sirve a quien use detect-secrets a mano).
- ruff F811 en `test/`: `per-file-ignores = {"test/*" = ["F811"]}` en `pyproject.toml` (ruff sí respeta su configuración).

Resultado esperado si se aplicara todo: de 163 altos a ~4-15 (los de fuera de `test/`, `logs/` y `data/`).

## Decisión del 6-dic: `.bandit` (aplicada)

- Se creó `.bandit` en la raíz con `exclude = ./test,./pruebas,./logs,./data` y **sin** `skips`: B404, B603, B606 y B607
  siguen a la vista. `test/` y `pruebas/` son pruebas y muestras con errores a propósito; `logs/` y `data/` son datos
  locales ignorados por git.
- El adaptador (`planear_bandit`) lee ese archivo (`config_bandit`) y pasa a bandit las exclusiones en `-x` (bandit ignora
  el `exclude` del .ini cuando la orden ya lleva un `-x`) y los `skips` en `-s`. Solo se aceptan rutas relativas sencillas
  y códigos `B###`; lo demás se ignora y el informe lo cuenta. El informe dice «Respeté el .bandit del repo: sin revisar …».
  Si el `.bandit` excluye todo el código Python, la herramienta queda **desconocida**, nunca «limpia».
- Medido con el bandit instalado, sin red: de 7127+ hallazgos a **72** (`core` 52, `tools` 16, `providers` 3, `launcher.py` 1).
- Lo que **no** cambia: gitleaks y detect-secrets no leen el repo (decisión D2): las claves de mentira de `test/` (39 de los
  163 altos) siguen saliendo. Para ellas queda la opción de agruparlas en el informe como «pruebas»; no se hizo.

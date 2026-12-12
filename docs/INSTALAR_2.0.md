# Instalar Asia 2.0 (Windows)

**Estado: 2.0 todavía no está publicada.** El código está en `main`, detrás del interruptor `asia_2_0`, que viene
apagado; no existe la etiqueta `v2.0`. Esta guía sirve para instalarla y probarla así. Cómo se enciende para siempre y
cómo se vuelve atrás: [B8_ACTIVACION.md](planes/B8_ACTIVACION.md).

Todo se corre en PowerShell desde `C:\Asia`, con `$py = ".venv\Scripts\python.exe"`.

## 1. Base (igual que 1.0)

Hace falta Windows 10 u 11, Python 3.11, git y [Ollama](https://ollama.com) (con GPU, desde la 0.40.14; el 7B corre con 16 capas en GPU, `num_gpu` 16, ya puesto en `config/defaults.json`).

```powershell
cd C:\Asia
py -3.11 -m venv .venv
$py = ".venv\Scripts\python.exe"
& $py -m pip install -r requirements.txt
& $py -m pip install -e . --no-deps --no-build-isolation
Copy-Item .\.venv\Scripts\asia.exe C:\Tools\asia.exe      # C:\Tools tiene que estar en el PATH
```

Modelos de Ollama (los de `config/defaults.json`; unos 10 GB en total, sin verificar):

```powershell
ollama pull qwen2.5-coder:7b
ollama pull qwen3:4b
ollama pull qwen3:4b-instruct-2507-q4_K_M
ollama pull nomic-embed-text
```

La voz es opcional y está en el [README](../README.md#voz-opcional).

## 2. Piezas opcionales de 2.0

Asia arranca sin ellas. Cada función dice qué le falta. (Leer PDF ya no es aparte: `pypdf` va en `requirements.txt`.)

| Función | Qué instalar |
|---|---|
| Pruebas (`pytest`) | `& $py -m pip install -r requirements-dev.txt` |
| `/laboratorio` y MCP de git | `& $py -m pip install -r requirements-lab.txt` |
| `/laboratorio`: secretos y Dockerfiles | `winget install --id Gitleaks.Gitleaks --version 8.30.1` y `winget install --id hadolint.hadolint --version 2.15.1` |
| `/delegar` | Claude Code: la extensión de VS Code basta. Tu carpeta de usuario no puede estar dentro de un repo git (si tiene un `.git` o es un repo *bare*, Asia se niega a abrir la sesión del delegado) |

## 3. Encender el interruptor para probar

En **tu** `config\settings.json` (no está en git), añade:

```json
"asia_2_0": true
```

Comprueba (solo lee):

```powershell
& $py -c "from config.settings_manager import SettingsManager as S; print(S().get('asia_2_0', False))"
```

Debe decir `True`. `/opciones` muestra entonces `/permisos`, `/deshacer`, `/mcp`, `/laboratorio`, `/m`, `/delegar`,
`/gastos`, `/saber`, `/arnes`, `/aprender`, `/aprendido`, `/programar`, `/programados` y `/desprogramar`.

Para apagarlo, pon `false` o quita la clave.

## 4. Configurar cada función

Todo va en `config\settings.json`; los valores por defecto están en `config/defaults.json`.

- **MCP.** Copia la entrada `mcp_servers` de [mcp_git.json](ejemplos/mcp_git.json) y cambia `C:\ruta\al\repo`. No
  uses `C:\Asia`: el MCP de git solo llega a repos que pasan la auditoría de exposición de `/laboratorio`, y la
  historia de `C:\Asia` no la pasa (decisión del 30-nov, no se reescribe). Si el repo del ejemplo cae fuera de tus
  carpetas, la primera lectura pregunta.
- **Laboratorio.** `laboratorio_repos` lista los repos que se pueden auditar (por defecto, `C:\Asia`). Una sola
  pregunta por corrida; sin una herramienta instalada, el informe dice «no instalada», nunca «limpio».
- **Aprender de la web.** `"aprendizaje": {"activo": true}`. En 2.0 se usa Wikipedia. Brave (necesita `BRAVE_API_KEY`) y
  SearXNG tienen código pero no se han probado: son de 2.x, y sin clave o sin URL no se usan. Actívalo solo después
  de que la prueba real pase (`check_aprender.py --real`).
- **Wikipedia sin preguntar.** En modo normal, las consultas y descargas por https a `es.wikipedia.org` y
  `en.wikipedia.org` no preguntan y quedan en `logs/permisos.jsonl`. Cualquier otro sitio, `/modo local`,
  `/modo abierto`, sin nadie presente o con una regla tuya, como siempre. Se apaga con
  `"web": {"wikipedia_sin_preguntar": false}`. La oferta "¿Lo investigo?" o "¿Lo busco en internet?" sigue.
- **Delegar.** Inicia sesión una vez en la carpeta propia del delegado y prueba:

  ```powershell
  & $py test\manual\check_delegar.py --iniciar-sesion     # /login y /exit
  & $py test\manual\check_delegar.py
  ```

  Sale a Anthropic y gasta de tu plan. Si algo sale MAL, no uses `/delegar`. Si Claude Code no está en la extensión de
  VS Code, pon la ruta absoluta de su `.exe` en `"delegar": {"claude_code_ruta": "…"}`.
- **Permisos.** `/permisos` muestra el modo y las reglas; `/permisos log hoy`, lo hecho hoy. El diseño está en
  [DISENO_PERMISOS.md](DISENO_PERMISOS.md).

## 5. Comprobar

```powershell
& $py -m pytest; echo "rc=$LASTEXITCODE"               # ~30 min; tiene que dar rc=0
& $py -m pytest --asia-2-0; echo "rc=$LASTEXITCODE"    # lo mismo (~30 min), como si el interruptor viniera encendido
asia                                                   # /opciones y /salir
```

Las pruebas usan carpetas temporales: no tocan tu `settings.json` ni tu memoria.

## 6. Volver a 1.0

Cierra Asia (si ocultaste ventanas, `/mostrar` antes) y pon `"asia_2_0": false` en `config\settings.json`. Gana sobre
`config/defaults.json`. La vuelta atrás completa, y lo que no deshace, en [B8_ACTIVACION.md](planes/B8_ACTIVACION.md).

## Lo que no es 2.0 (`asia_2_x`)

Hay código de 2.x detrás de un segundo interruptor, `asia_2_x`, **apagado** y sin clave en `config/defaults.json`: no hace
falta para instalar ni probar 2.0. Trae, entre otros, `/imagen` (solo Pillow), `/avisos` (Duet, búsqueda y correo
simulados mientras no haya SearXNG ni Gmail) y `/dispositivos` (solo datos grabados: no abre sockets ni escanea la red).
Nada de eso está probado por ti ([PRUEBAS_SEMANA.md](planes/PRUEBAS_SEMANA.md), N1 a N4). Shannon no forma parte de
Asia: es un mirror de solo lectura que no se instala ni se ejecuta ([SHANNON_NOTA.md](planes/SHANNON_NOTA.md)).

## Límites conocidos

- En Windows, los comandos que Asia ejecuta no quedan aislados en archivos ni en red: lo que protege es la pregunta.
- La delegación real y el agente M con el modelo real aún no han pasado sus pruebas (`/m` es experimental: revisa el
  diff antes de aplicar). El detalle está en [2_0_FALTA.md](planes/2_0_FALTA.md).
- Búsqueda web real: la corrida del 8-dic con Wikipedia dio el dato con cita, pero 4 de sus 5 hechos respaldados no
  respondían la pregunta. Que la cita exista no garantiza que sea pertinente; falta que la des por buena.
- Modo silencioso (`/ocultar`): una regla tuya no puede nombrar una app (el motor de permisos solo ve cuántas ventanas
  son), y tras tu «sí» la vigilancia de ventanas nuevas no vuelve a preguntar: vale para toda la lista mientras dure el
  silencio.

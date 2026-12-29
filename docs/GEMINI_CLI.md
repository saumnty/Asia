# Gemini CLI · escalón 2 de Asia (hoy NO disponible)

**Estado:** Google ya no deja entrar en Gemini CLI con una cuenta personal ni con Google AI Pro, así que Asia tiene este escalón como
**no disponible** (`ABIERTO = False` en `core/x2/gemini_cli.py`) y no lo lanza. El respaldo es la **API de AI Studio**: si tienes
`gemini-cli` o `gemini` en `proveedores_2x.externos`, va la API con la variable de entorno `GEMINI_API_KEY` (solo en el entorno, nunca en
settings, logs ni prompts), con tu «sí» antes de cada envío y **nunca nada sensible**. La capa gratis de AI Studio puede usar lo enviado para
mejorar sus productos (revisa las condiciones en tu cuenta). Lo que sigue describe el cliente por si vuelve a haber una forma de entrar; los
pasos de instalación e inicio de sesión hoy no sirven con una cuenta personal.

Gemini CLI entra como Claude por `/delegar`: **modo solo respuesta**, sin herramientas, sin repo, en una carpeta vacía y con su propia
sesión. Orden del escalón 2 (solo los que pongas en `proveedores_2x.externos`): **OpenRouter :free → Gemini CLI → Gemini API gratis**.
Cada uno pide su «sí» por el motor de permisos; si uno falla, se pasa al siguiente (con su propio «sí»).

## Qué hace Asia (y qué no afirma)
| Cosa | Cómo |
|---|---|
| Sin repo ni archivos | corre en una carpeta temporal nueva y vacía (se borra); si arriba hay un `.git` o un `GEMINI.md`, no envía |
| Sin tu configuración | HOME propio en `%LOCALAPPDATA%\Asia\delegado\gemini-sesion` (nunca tu `~\.gemini`, ni tu `GEMINI.md`, extensiones o MCP) |
| Sin herramientas | en cada corrida reescribe los ajustes de esa sesión con las herramientas conocidas excluidas, sin MCP, sin extensiones |
| Tiempo | tope de 120 s (`gemini_cli_2x.tope_s`, máx. 600); mata todo el árbol de procesos |
| Entorno | mínimo y sin claves: si tienes `GEMINI_API_KEY` en tu entorno, **no pasa** (con ella el CLI no usaría tu plan) |
| Antes de enviar | filtro de secretos, rutas absolutas fuera, tu nombre → «el usuario» |
| Nunca sale | lo sensible, emocional, confidencial, reuniones, memoria, el código de tus apps, archivos y proyectos, ni nada en modo local |
| Bitácora | `logs\delegaciones.jsonl` (origen `gemini-cli:solo-respuesta`) y `logs\external_audit.jsonl`: hash y largo, nunca el texto |

**Sin verificar contra tu versión:** los nombres de las herramientas y de las claves de configuración del CLI cambian entre versiones, así
que la exclusión de herramientas en los ajustes es un seguro extra. Las defensas que NO dependen de eso son la carpeta vacía, el HOME aparte,
el entorno mínimo y que Asia no le da ningún archivo.

## Instalar (lo corres tú; Asia no instala nada)
1. `scripts\x2\instalar_gemini_cli.ps1` — pide tu «si», hace `npm install -g @google/gemini-cli` (Node.js 20 o más), crea la sesión de Asia con
   telemetría y estadísticas apagadas, y te imprime las dos líneas para `config\settings.json` (a mano; el script no lo toca).
2. `scripts\x2\iniciar_sesion_gemini_cli.ps1` — abre el CLI con el HOME de Asia: elige «Login with Google» con la cuenta del plan, y `/quit`.
3. En `config\settings.json`: `"gemini_cli_2x": {"ruta": "<el .js>", "node": "<node.exe>"}` y `"proveedores_2x": {"externos": ["openrouter", "gemini-cli", "gemini"]}`.
   (Un `.cmd` o `.bat` no vale: lo ejecutaría `cmd.exe`, que interpreta lo que escribas.)

## Apagar la telemetría y el uso de tus datos
Son **dos cosas distintas** y las documentaciones de Google no coinciden del todo (revísalas tú: cambian):

1. **Telemetría y estadísticas de uso del CLI.** Por defecto la telemetría del CLI está apagada. Asia, en cada corrida, escribe en la sesión
   `privacy.usageStatisticsEnabled: false` (y la forma antigua `usageStatisticsEnabled: false`), `telemetry.enabled: false`, y pone
   `GEMINI_TELEMETRY_ENABLED=false` en el entorno del proceso. Para tu CLI de uso diario (no el de Asia): `~\.gemini\settings.json`
   con `{"privacy": {"usageStatisticsEnabled": false}, "telemetry": {"enabled": false}}`.
2. **Que Google use lo que envías para mejorar sus modelos.** Esto NO lo controla el archivo de ajustes del CLI:
   - Con el inicio de sesión de Google, lo que valga depende del aviso de privacidad de tu tipo de cuenta (Google AI Pro / Gemini Code Assist
     para individuos). La documentación oficial del CLI dice que para el inicio de sesión con Google rige ese aviso; el aviso de Code Assist
     para individuos ofrece una opción para **no** permitir el uso de tus datos para mejorar los modelos. Búscala y apágala en tu cuenta
     (cuenta de Google → actividad de Gemini / ajustes de Gemini Code Assist), y vuelve a mirarla de vez en cuando.
   - Las respuestas del CLI no pasan por la API de pago: no apliques lo que dicen las condiciones de la API (no entrenan) a este caso.
   - Mientras no lo hayas apagado y comprobado, trátalo como **nube gratis**: por eso a Gemini CLI solo va lo que tecleaste o es público.
3. Asia no puede comprobar tu cuenta: **no marca nada como ✅** hasta que lo pruebes tú (fila I de `docs/planes/PRUEBAS_SEMANA.md`).

Fuentes (léelas, no las tomes de mí): [ToS y privacidad de Gemini CLI](https://geminicli.com/docs/resources/tos-privacy) ·
[configuración y telemetría](https://geminicli.com/docs/get-started/configuration) · [modo headless](https://geminicli.com/docs/cli/headless/) ·
[aviso de privacidad de Gemini Code Assist para individuos](https://developers.google.com/gemini-code-assist/resources/privacy-notice-gemini-code-assist-individuals).

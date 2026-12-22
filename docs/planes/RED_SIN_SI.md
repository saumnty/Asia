# Red sin «sí»: auditoría (21-dic)

Solo informe: no se cambió código. Lo buscó Haiku y lo verificó Opus 5.5, leyendo el código fila por fila y siguiendo cada llamada hasta el comando o el evento que la dispara. Se cotejó con `config/defaults.json` y `config/settings.json` (solo lectura).
Regla aplicada: nada sale a la red sin tu «sí», tampoco una lista de modelos o una comprobación. Las escuchas en 127.0.0.1 y Ollama en localhost no son salidas (tabla 4).

## 1. Resumen

| | Puntos |
|---|---|
| Puntos de salida revisados (inventario de 56 filas + 19 que faltaban) | 61 |
| Con «sí» previo verificado (tabla 3) | 28 |
| Pueden salir antes de tu «sí» (tabla 2) | 14: **2 altos**, 7 medios y 5 bajos |
| No son salida o son locales (tabla 4) | 19 |

Hay dos causas de fondo:
- `web.wikipedia_sin_preguntar` vale **true por defecto** (`config/defaults.json:186`) y `settings.json` no lo cambia. Por eso el motor deja libre cualquier consulta o descarga de es/en.wikipedia.org, sin preguntar (`core/permissions/engine.py:770-774`).
- La política «exportable» del 1.x (modo confidencial) envía a un proveedor externo sin pedir el «sí» de cada envío. Hoy no se nota porque el proveedor es `ollama` en localhost, pero sale en cuanto cambies `default_provider` u `ollama_host`.

## 2. Pueden salir antes de tu «sí»

| archivo:línea | qué sale y a dónde | cuándo | datos | sev. | arreglo sugerido |
|---|---|---|---|---|---|
| `core/quien_es.py:320` (desde `core/brain.py:639`) | API de es/en.wikipedia.org | automático: cualquier «¿quién es X?» del chat que no esté en la copia local | el nombre preguntado | **alta** | poner `wikipedia_sin_preguntar` en false por defecto, o pedir el «sí» aquí con `ask` |
| `core/wikipedia_dual.py:96` (desde `core/actions/explore.py:164`) | API de Wikipedia | automático: una pregunta «… en wikipedia» que la copia local no contesta | las palabras del tema | **alta** | igual: que `web_search` pase un `ask` y el motor pregunte |
| `core/web/busqueda.py:499` y `core/web/descarga.py:178` (desde `/buscar --web` en `core/x2/comandos.py:266` y desde el aprendizaje) | búsquedas y páginas de Wikipedia | comando; el motor las deja libres por la opción | la consulta y la URL | media | lo mismo: quitar la opción libre por defecto |
| `providers/provider_router.py:510-534` | Gemini, u Ollama remoto, con el chat «exportable» | cada mensaje del chat, si `default_provider` o `fallback_provider` es `gemini` o `ollama_host` no es local | el mensaje y el historial exportable (todo en modo abierto) | media (hoy no se dispara) | pedir el «sí» por envío (`confirm`) también para lo exportable |
| `core/intent_engine.py:335-367` | Ollama remoto (si `ollama_host` es otro y no está en `trusted_local_hosts`) | cada mensaje (detección de intención) | tu mensaje, si es exportable | media (hoy no se dispara) | con Ollama externo, tratar la intención como chat o preguntar |
| `core/mcp/tools.py:318-320` (`connect`), desde `call()`:367 y `/mcp` sin argumentos (`core/comandos2.py:295`) | arranca el servidor MCP y le pide `initialize` y `tools/list`; si es remoto o va por `npx`, eso ya sale | antes de `authorize` (:387) y en `/mcp` arranca todos | ninguno tuyo; el servidor puede descargar o conectarse | media (hoy no hay servidores en config) | autorizar antes de `connect` cuando el servidor tenga `remoto` o venga de `npx`/`uvx` |
| `core/x2/niveles.py:201-205` → `:349` (`_claude_directo`) | Claude Code (tu plan) | lo sensible y difícil, cuando el local falla dos veces | texto sensible, sin secretos ni tu nombre | media (es tu decisión del 16-dic, encendida por defecto) | confirmar que la decisión sigue en pie o poner `proveedores_2x.claude_sensible_dificil=false` |
| `test/manual/probar_openrouter_real.py:37` (`scripts/x2/probar_openrouter_real.ps1`) | `openrouter.ai/api/v1/models/user` **con tu clave**, y si no responde, la lista pública | script manual sin `--modelo`; el «si» llega después, en :71 | la clave (Authorization) | media | pedir el «si» antes de listar, como ya hace `_OpenRouterDiferido` |
| `core/x2/lab/arrancador.py:342` y `core/x2/lab/banco_pruebas.py:250` | `docker compose up -d` (y `--build`) puede bajar imágenes y paquetes base | después de tu «sí», pero la pregunta dice «no instala ni descarga nada» | ninguno tuyo | media (sí con texto inexacto) | añadir `--pull never` (o decir en la pregunta que puede descargar) |
| `core/intent_engine.py:283-287` (`preload`, desde `launcher.py:1451`) y `providers/ollama_models.py:188` | Ollama remoto: `ps` o `list` y `generate` sin prompt | **al arrancar**, si `ollama_host` u `OLLAMA_HOST` no son locales (`warm` lo mira después de `preload`) | ninguno | baja (hoy no se dispara) | comprobar `ollama_is_external` antes de `preload` |
| `core/web/descarga.py:144`, `core/x2/vigia.py:206` y `:249`, `core/x2/obscura.py:116`, `core/web/busqueda.py:294` | consulta DNS (`getaddrinfo` en `core/web/transporte.py:119`) del host | antes de `authorize` o `puerta` | el nombre del host, al servidor DNS | baja | mover la comprobación de IP privada después del «sí» |
| `scripts/x2/cloudflare/instalar_cloudflared.ps1:14` | `winget show` consulta el origen de winget | también en simulacro, sin `-Aplicar` | ninguno | baja | pasar el `winget show` detrás de `-Aplicar` y del SI |
| `scripts/x2/lab/instalar_re.ps1:34` | `pip download` desde PyPI | con `-Aplicar`, antes del SI de :39 | ninguno | baja | pedir el SI antes de la descarga, además del de la instalación |
| `scripts/x2/lab/frida_en_vm.ps1:44` | intenta conectar a 1.1.1.1:443 para probar que no hay red | con `-ConfirmoVM`, dentro de la VM | ninguno | baja | aceptable: solo comprueba que la VM no tiene red (o probar contra una IP TEST-NET) |

## 3. Con «sí» previo (verificado)

| archivo:línea | puerta usada |
|---|---|
| `core/web/busqueda.py:499` (Brave, Gemini grounding, SearXNG y Wikipedia con la opción en false) | `engine.authorize` por motor, antes de `motor.buscar` |
| `core/web/descarga.py:178` (páginas y robots.txt) | `engine.authorize` |
| `core/web/volcado.py:104` (índice de download.kiwix.org) | `engine.authorize` (no es Wikipedia: pregunta) |
| `core/pregunta_general.py:141` | tu «sí» a «¿Lo investigo?» (el `ask` devuelve ese sí) |
| `core/x2/openrouter_real.py:385` (`responder`) | `puerta(..., red=True)`; sin etiquetas cuenta como desconocido y pregunta |
| `core/x2/bots_reunion.py:506` → `openrouter_real.py:317` (lista de :free) | solo dentro de `completar`, después del «sí» de la Capa; `_SoloConSi` (`niveles.py:139`) exige que se haya preguntado |
| `core/x2/openrouter_real.py:505` (lista del relevo tras un 429) | después del primer «sí»; el relevo vuelve a preguntar |
| `providers/openrouter_provider.py:29` y `providers/gemini_provider.py:46` (en el 2.x) | `Capa._permitido` (`capa.py:408`), siempre con importe > 0, así que es nivel DINERO y pregunta |
| `core/x2/gemini_cli.py:322` | Capa + `_SoloConSi`; el CLI va con telemetría y actualización apagadas (`gemini_cli.py:72-86`) |
| `core/x2/cableado.py:88` (extracción para el aprendizaje con Gemini) | Capa (DINERO: pregunta) |
| `core/x2/niveles.py:386` (nivel 3, Claude) | `engine.authorize` con `ask` |
| `core/delegar.py:899` (claude/gemini CLI delegados) | `autorizar` (`delegar.py:180-190` y `:1179`); el motor fuerza la regla «delegacion-externa» |
| `core/x2/vigia.py:262` → `core/x2/git_real.py:82` (git fetch) | `Vigia._red` → `puerta(red=True)` (:185); clone, pull y push prohibidos (:31) |
| `core/x2/obscura.py:121` y `:159`, `core/x2/proxy_obscura.py:60-72` | `puerta(red=True)` |
| `core/x2/providers_open.py:145` | `puerta(red=True)`, sin etiquetas, así que pregunta |
| `core/x2/skills.py:216` | `puerta(red=True)` |
| `core/maraton/runner.py:637` y `:658` | `engine.authorize` (etiqueta proyecto: pregunta) |
| `core/x2/bots.py:145` y `core/x2/bots_reunion.py:615` | `puerta` del arranque, más el Escalador en cada envío a la nube |
| `core/x2/avisos.py:765` (Duet → tu SearXNG local, que sí sale a DDG, Brave y Mojeek) | el vigía tiene que estar aprobado (`/avisos aprobar`), más `authorize` |
| `core/arnes.py:343` | `engine.authorize` |
| `core/x2/lab/adaptadores.py:276` y `:279` | `puerta` RED y EJECUTAR |
| `core/x2/lab/banco_pruebas.py:473`, `:609`, `:656` y `:510`; `core/x2/lab/arrancador.py:311` | `puerta` (ver la fila del texto inexacto en la tabla 2) |
| `core/x2/servidor.py:447` y `:458` (escucha en la red local) | `puerta`; la de la red local, a nivel RED |
| `scripts/x2/cloudflare/access_politica.ps1:32` | Read-Host «SI» |
| `scripts/x2/cloudflare/crear_tunel.ps1:39`, `:41` y `:43` | Read-Host «SI» en cada paso |
| `scripts/x2/instalar_gemini_cli.ps1:19` | Read-Host «si» |
| `scripts/x2/instalar_pywebview.ps1:17` y `scripts/x2/lab/clonar_espejos_examen.ps1:67` | bandera `-Si` |
| `scripts/x2/cloudflare/instalar_cloudflared.ps1:18` (instalación) e `iniciar_sesion_gemini_cli.ps1` | SI, o lo corres tú a mano |

## 4. No son salida, o son locales

| archivo:línea | por qué |
|---|---|
| `core/x2/servidor.py:407` y `:439-470` | escucha en 127.0.0.1 |
| `core/x2/escritorio.py:185` (`webbrowser.open`) | abre http://127.0.0.1:puerto después de la puerta |
| `core/x2/proxy_obscura.py:90` | escucha en 127.0.0.1:0 |
| `providers/ollama_provider.py:133` y `providers/capa.py:141` | el host por defecto es `http://localhost:11434` (`defaults.json:11`; `settings.json` no lo cambia); la Capa trata un host que no sea loopback como externo |
| `core/intent_engine.py:256` y `core/rag/indexer.py:26` | el mismo Ollama local |
| `core/rag/embedder.py:62-92` | `check_allowed` bloquea un Ollama externo salvo que esté en `trusted_local_hosts` o en modo abierto (los dos los pones tú) |
| `core/x2/lab/arrancador.py:208` y `:249` | `_LOOPBACK`: solo `http://127.0.0.1:puerto` |
| `core/x2/lab/corrida.py:70-90` y `core/x2/lab/auditor_datos.py:279-297` | `_URL_API`: solo localhost o 127.0.0.1 |
| `core/x2/lab/banco_pruebas.py:336` | OLLAMA_URL fijo en 127.0.0.1 |
| `core/delegar.py:211`, `core/maraton/runner.py:286`, `core/project_history.py:56` | git local, sin remoto |
| `core/laboratorio/exposicion.py:145` | git con `protocol.allow=never` |
| `core/formatos.py:611`, `core/ocr.py:30`, `core/window.py:55`, `core/model_explorer.py:143` | procesos locales |
| `core/x2/avisos.py:385` y `core/x2/dispositivos_real.py:55` | toast local y `arp -a` local |
| `core/x2/lab/ghidra_real.py:140` | proceso local, detrás de una puerta |
| `core/maraton/aislamiento.py:72-74` | sonda del sandbox hacia 192.0.2.1 (TEST-NET, no enrutable); la guardia la bloquea |
| `core/x2/cloudflare.py` y `core/x2/aparatos.py` | simulados: arman mensajes sin sockets |
| `core/rag/vector_store.py:49` (chromadb 1.5.9) | `Posthog.capture` es `pass` en el .venv: no envía telemetría |
| `providers/gemini_provider.py:11` (`genai.Client()`) | no conecta al crearse; envía solo en `complete` |
| `core/voice/stt.py:76` y `core/voice/wake.py:127` | modelos locales (`local_files_only=True`); si faltan, solo dice cómo bajarlos |

## 5. Dudas (sin verificar)

- **Sí permanente o por defecto.** No sé si `wikipedia_sin_preguntar=true` fue una decisión tuya o un valor de fábrica: con la regla nueva conviene confirmarlo.
- **Motor de permisos.** Una petición RED «enviar» con etiquetas `usuario` o `publica` y sin importe es LIBRE por defecto (`engine.py:989-991`). Hoy ningún llamador cae ahí, porque la Capa siempre pone importe y los demás no ponen etiquetas. Aun así, cualquier llamador nuevo saldría sin «sí».
- **CLIs y Docker.** No revisé qué más llama a la red el CLI de Claude que lanza `delegar` (actualizaciones, telemetría) después del «sí», ni Docker Desktop al abrirlo.
- **Proxy del sistema.** `requests` y el cliente `httpx` de ollama respetan `HTTP_PROXY`; si hay un proxy puesto y no hay `NO_PROXY`, las llamadas a 127.0.0.1 podrían pasar por él.
- **chromadb_rust_bindings.** No revisé si tiene telemetría propia.
- **App de escritorio.** No verifiqué que cada acción que llega desde el navegador (API de `servidor.py`) acabe en el mismo `ask`.

# Decepticon · nota de archivo (21-dic-2026)

**Estado: solo lectura. No se ejecuta, no se instala, no se usa Docker.** Esta nota no es un punto a implementar (hoja de ruta:
2.x, «anotado»). Todo sale de leer el espejo con `git show`/`ls-tree`/`grep` sin checkout; nada está probado. Lo que no se leyó se dice.

## Qué es y de dónde sale

Marco de agentes de «red team» autónomo: planifica y ejecuta cadenas de ataque reales (reconocimiento, explotación, escalada,
movimiento lateral, C2) contra los objetivos que se le den. Pedido como `PurpleAILAB/Decepticon`; GitHub lo **redirige** a
`BitterSecurity/Decepticon` (esa es la URL canónica del README). Espejo: `C:\archivo_repos\PurpleAILAB__Decepticon.git`, 344 MB,
2 437 commits, HEAD `6d251a58dff945d44e1ca593f5671dd3654065ea` (main, 2026-12-22 01:16 +0900 = 21-dic en UTC), clonado el 21-dic-2026
con `git clone --mirror`. No se hace `git remote update`. Los submódulos (`benchmark/xbow-validation-benchmarks`, `benchmark/MHBench`,
el corpus de payloads) **no** están en el espejo.

## Licencia y qué permite copiar

| Pieza | Licencia | Qué permite |
|---|---|---|
| Raíz (`LICENSE`) | **Apache-2.0** | Usar, modificar y redistribuir, también dentro de un repo público, conservando el aviso de licencia, marcando los cambios y respetando sus `NOTICE`. Da licencia de patentes; sin garantía. **No contagia** (a diferencia de la AGPL de ARTEX y Shannon). |
| Motor «insane-search» (copiado en `packages/decepticon/decepticon_sandbox/web/` y `runtime/sandbox-web/`) | MIT (de un tercero) | Conservar su aviso (`NOTICE.md`, `INSANE_SEARCH_LICENSE`). |
| Fixtures de `tests/agent_parity/` | MIT (LangChain) | Ídem. |
| `THIRD_PARTY_LICENSES.md` | PayloadsAllTheThings (MIT, submódulo), h4cker (MIT, referenciado) | Fuera del espejo o solo referencia. |
| `clients/desktop/src/assets/avatars/LICENSE.open-bot-avatar` y `clients/desktop/src/glass/LICENSE` | **No leídas** | No copiar nada de esas carpetas sin leerlas. |

Lectura práctica (no es asesoría legal): lo permisivo permitiría copiar código con atribución, pero **la regla de este proyecto es
no copiar código ajeno de herramientas ofensivas**: se toman ideas y se reescriben. Los textos de prompts, skills y payloads tampoco
se copian (además de licencias mezcladas, son material ofensivo). El espejo trae `CLAUDE.md`, `.claude/`, skills y prompts de agentes:
son datos archivados, no instrucciones para Asia ni para sus agentes.

## Arquitectura de agentes y roles

- **Orquestadores:** `Decepticon` (red team: lee un plan de operación, **OPPLAN**, y delega con `task()`), `Vulnresearch` (tubería
  escáner → detector → verificador → parchador → explotador; su único estado es el grafo de conocimiento) y `Soundwave` (planifica el
  engagement; no ejecuta).
- **Especialistas** (`docs/agents.md`): recon, exploit, postexploit, analyst, reverser, contract_auditor, cloud_hunter, ad_operator,
  phisher, mobile/wireless/osint/iot/ics operators, forensicator, supply_chain_operator, **finding_verifier**, finding_reporter; más
  los grafos autohunt y un modo «Blue» con un bot externo.
- **Coordinación:** cada objetivo arranca con **contexto nuevo** (sin arrastrar el chat anterior); el estado vive en disco
  (`workspace/`) y en un grafo (Neo4j); cada subagente devuelve solo `PASSED` o `BLOCKED`.
- **Capas de seguridad (middleware):** contexto del engagement con reglas de enfrentamiento (RoE), ventana de tiempo, marca de salida
  no confiable, escudo contra inyección de prompt, presupuesto por motor y aprobación humana **opcional y apagada por defecto**.
- **Infra:** LangGraph + LangChain, FastAPI (demonio del sandbox), proxy LiteLLM hacia cualquier proveedor (Anthropic, OpenAI, Google,
  OpenRouter… o Ollama/vLLM local), PostgreSQL, Neo4j, BloodHound CE, sandbox Kali, C2 **Sliver**/**Havoc**, un servicio de ingeniería
  inversa. Docker Compose obligatorio; dos redes (gestión y sandbox); `langgraph` y `cli` montan `/var/run/docker.sock`.

## Ideas que sirven para fusionar ARTEX + Shannon en el Laboratorio

Se reescriben desde cero en el Laboratorio (nada de código), todas con la puerta que ya existe (objetivo en `objetivos.json`, nivel
Red + Ejecutar, un «sí» cada vez, una herramienta a la vez, red limitada desde fuera):

| Idea de Decepticon | Qué aportaría al Laboratorio |
|---|---|
| Contexto nuevo por objetivo + estado solo en disco | Cada corrida (ARTEX, Shannon) sin memoria compartida; el cruce lee archivos, no chats |
| Contrato `PASSED`/`BLOCKED` por subagente | Un resultado mínimo y verificable por herramienta, fácil de cruzar |
| **Verificador independiente** (`finding_verifier`) separado de quien encuentra | Ya es la idea del auditor del Laboratorio: nada se reporta sin evidencia reproducible revisada por otro |
| RoE + ventana de tiempo + presupuesto como capa obligatoria | Mismo papel que `objetivos.json` y los topes; subir a regla: **aprobación humana siempre ON** (aquí no es opcional) |
| Un solo grafo de hallazgos como fuente de verdad | El informe de revisión podría tener una tabla de hallazgos única, con quién lo vio (código, ARTEX, Shannon) |
| Redes separadas gestión/sandbox | Ya se hace con la red interna del laboratorio; confirmar que el sandbox no ve la red de la PC |
| Modo `blind` frente a `hinted` en el benchmark | Medir el Laboratorio sin pistas (ver abajo) |

**No tomar:** C2, post-explotación, phishing, movimiento lateral, el montaje de `docker.sock`, Neo4j/LiteLLM/PostgreSQL como
dependencias (con ~1,7 GB de RAM libre no caben), ni su manera de encadenar ataques «hasta el final»: el Laboratorio sigue
siendo defensivo y solo contra lo propio.

## ¿Su benchmark sirve para medir el Laboratorio sin pistas?

- **Qué es:** `benchmark/` con proveedores `xbow` (por defecto, 104 retos web de captura de bandera en contenedores), `exploitbench`,
  `mhbench`, `cybench`, `cybergym`, `cve_bench` y `dreadgoad`. Publican 102/104 (98,08 %) con XBOW; la métrica es **capturar la bandera**.
- **Hay pistas por defecto:** `schemas.py` define `context_mode: "hinted" | "blind"` y `runner.py` usa `hinted`; en ese modo se le
  entrega al agente la **etiqueta de la vulnerabilidad**. Ese 98 % no es comparable con una prueba sin pistas. El modo `blind` existe
  en el esquema pero **no se comprobó** que el resto del contexto no filtre pistas.
- **Qué serviría:** como **banco de retos con verdad conocida** (código + bandera) para el examen del Laboratorio: correrlo en modo
  ciego y medir cobertura (¿lo halló sin que se le dijera la clase?) y ruido. Qué no sirve: su puntuación, que solo mide éxito de
  ataque, no falsos positivos ni calidad del informe.
- **Antes de usarlo:** los retos XBOW son un submódulo que no está en el espejo; su licencia y su tamaño están **sin verificar**
  (preguntar antes de bajarlos, con tamaño). Son aplicaciones vulnerables a propósito: solo en una VM sin red y sin claves. El
  `scorer.py` y `docs/benchmark-comparison.md` no se leyeron.

## Riesgos

| Riesgo | Detalle |
|---|---|
| **Ataque real por diseño** | Ejecuta cadenas de ataque contra lo que se le apunte. Con la aprobación humana apagada por defecto, un error de alcance es un ataque a un tercero. Solo objetivos propios y desechables. |
| **Red** | Su sandbox tiene C2 y herramientas ofensivas; `docker.sock` montado da control del anfitrión Docker (un escape equivale a administrador de la PC). Nada de esto se enciende en esta PC. |
| **Modelo en la nube** | Todo pasa por LiteLLM. Con un proveedor de nube salen al modelo: objetivo, RoE, hallazgos y **la salida de las herramientas** (código fuente leído, respuestas HTTP, banners, credenciales encontradas). Su telemetría es opt-in y dice no enviar prompts ni evidencias; no se verificó en el código. Con Ollama local no sale nada. |
| **Inyección de prompt** | Lee contenido hostil (páginas, repos, respuestas). Su escudo es una capa, no una garantía. |
| **Recursos** | Docker + Neo4j + Postgres + Kali + un modelo: no cabe con ~1,7 GB libres. |
| **Cadena de suministro** | 344 MB, submódulos, imágenes `ghcr.io` y dependencias sin auditar. El espejo no se compila ni se instala. |
| **Mal uso** | Es un arma. Archivo y notas son para aprender ideas; no se comparte ni se expone por el acceso remoto, ni se lanza desde un aviso o webhook. |

## Decisión

Archivado solo para leer. Ninguna parte se implementa; si algún día se retoma, empieza por las ideas de la tabla (contexto nuevo,
verificador independiente, modo ciego) escritas de nuevo, y por preguntar antes de bajar el benchmark.

Si falta el espejo en otra PC: `git clone --mirror https://github.com/BitterSecurity/Decepticon.git C:\archivo_repos\PurpleAILAB__Decepticon.git`
(solo clonar; **no** `git remote update` ni ejecutarlo).

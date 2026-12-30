# Asia 2.x · Diseño: Obscura y vigía de repos · 30-nov-2026

**Solo diseño: no hay código, nada se instaló y no se usó la red.** Lo que se dice de Obscura sale de la hoja de ruta
(Apache-2.0, ~30 MB, MCP propio, `--obey-robots`, `--stealth`). Su versión, tamaño, opciones, herramientas MCP y
comportamiento de red están **sin verificar**. Las dos piezas van detrás de `asia_2_0`, cada una con su
`activo: false`, y no entran en v2.0.

## 0. Reglas comunes

1. Nivel **Red**. En modo `local` se niegan sin preguntar. Sin nadie presente, equivale a "no".
2. Lo que traen es **dato** (`provenance.como_dato`), nunca instrucción: no cambia reglas, permisos ni prompts, y no
   dispara acciones ni otras descargas.
3. Solo sale texto con etiqueta `usuario` o `publica` (barrera de DISENO_APRENDIZAJE.md, sección 3).
4. El modelo propone y el código decide. Bitácora con dominio, tamaño y hash; nunca el texto.
5. Una regla "libre" de `permisos.json` no abre lo que aquí se dice que pregunta siempre o está prohibido.

**"Prohibido en modo confidencial" (decisión V1).** El modo confidencial de Asia tiene tres modos: `local`, `normal` y
`abierto`. Se diseña así: en `local`, prohibido; en `normal` y `abierto`, pregunta, y el contenido local nunca llega a
ninguna de las dos piezas, tampoco en `abierto`. Confirmado por Santiago el 30-nov.

## 1. Obscura: leer páginas con JavaScript

### 1.1 Para qué
Solo cuando `core/web/descarga.py` obtiene una página casi sin texto. Dos usos: respuesta rápida (se cita y se
descarta) y aprendizaje (pasa por `core/aprendizaje/`: cita literal, filtro de inyección, almacén `pendiente`, y lo
importante se propone antes de guardar). No es una vía nueva de aprendizaje: solo cambia quién obtiene el texto.

### 1.2 El problema principal
Un navegador que ejecuta JavaScript pide cosas por su cuenta: redirecciones, scripts, `fetch`, imágenes. Hoy
`Descargador` revisa **cada salto antes de pedirlo** (R7): dirección no privada, permiso por sitio, `robots.txt` y
topes. Con Obscura a su aire se pierde todo eso, y una página podría pedir `http://127.0.0.1:11434` (Ollama) o el
router. `--obey-robots` no cubre nada de esto.

**Condición de entrada:** Obscura no se conecta hasta que toda su red pase por un control de Asia **fuera de su
proceso**. Opciones, en orden:

| | Cómo | Pide |
|---|---|---|
| a (recomendada) | proxy local de Asia: cada petición pasa por `revisar_url` y la misma resolución de nombres se usa para conectar | que Obscura admita proxy y **no pueda saltárselo** (sin verificar: WebSocket, WebRTC, DNS propio, QUIC) |
| b | Asia baja el HTML y los scripts, y Obscura los ejecuta sin red | que admita entrada local (sin verificar) |
| c | contenedor o VM con la red filtrada desde fuera | Docker o WSL (no hay en esta PC) |

Con proxy y HTTPS el proxy ve el servidor, no la ruta (no se descifra el tráfico): `robots.txt` por ruta depende
entonces de `--obey-robots` para lo que pida el navegador; la URL inicial la sigue revisando Asia. Si no se cumple
a, b ni c, **no se integra**.

Política del proxy: la URL inicial viene de los resultados y se pregunta como hoy. Otro sitio al navegar es otra
descarga (pregunta, R7). Los subrecursos de otros sitios **se bloquean** en la primera versión (sin una cascada de
preguntas); se anota cuántos, y si la página queda vacía se dice. Solo `GET` y `HEAD`.

### 1.3 `--obey-robots` siempre, `--stealth` nunca
- La orden la arma Asia en el código, como lista de argumentos fija, sin shell. `--obey-robots` va escrito ahí y no
  hay ajuste que lo quite.
- No existe ajuste de "argumentos extra". Antes de lanzar, una comprobación final niega si falta `--obey-robots` o si
  algún argumento o variable de entorno nombra `stealth`.
- **No se puede añadir por `mcp_servers`**: el hub niega un servidor cuyo programa sea `obscura`, y el programa se
  resuelve con `core/programas.py`. Renombrar el binario lo esquivaría; por eso la barrera de red (1.2) no depende
  del nombre.
- Si su MCP tiene una herramienta o parámetro que active stealth, cambie el agente de usuario o desactive robots, no
  se expone. Lista **permitida** de herramientas (abrir URL y leer texto); hacer clic, escribir, enviar formularios,
  ejecutar JavaScript propio, subir o descargar archivos: fuera.
- Antes de conectarlo hay que comprobar con el binario real que las dos opciones existen y hacen lo que dicen. La
  versión probada queda fijada con su SHA-256; otra versión no se lanza.

### 1.4 Aislamiento y topes
Perfil temporal vacío por consulta (sin cookies, sesiones ni extensiones tuyas), `minimal_env`, job object que mata el
árbol, tope de memoria (propuesta: 512 MB) y de tiempo (30 s), mismos topes de páginas y KB que `aprendizaje`.
Un proceso por consulta; no queda residente. El job object **no es un sandbox**: un fallo del navegador corre con tus
permisos. Con ~1,7 GB libres no se lanza mientras esté cargado el 7B sin avisar.

### 1.5 Permisos
`Request("web", "renderizar", dominio, nivel=RED)`: pregunta cada vez, aunque ya hubiera permiso para descargar ese
dominio, y la pregunta dice que **ejecuta el JavaScript de la página**. Entra en el modo autónomo: no (decisión O2).

### 1.6 Pruebas (sin red, con un Obscura falso)
La orden siempre lleva `--obey-robots` y nunca `stealth`, tampoco con ajustes maliciosos; `local` y desatendido no
lanzan proceso; el proxy niega loopback, IP privadas, un nombre que cambia de IP, otro sitio sin "sí" y `POST`; una
página con instrucciones no cambia nada; el hub niega `obscura` en `mcp_servers`.

### 1.7 Orden
1) Verificar el binario (**pide permiso de descarga, con tamaño y origen**) y decidir a, b o c. Si ninguna: parar.
2) Proxy con sus pruebas. 3) Adaptador. 4) Conectar a `Descargador` como segundo intento. 5) Revisión de Opus de
2 a 4. 6) Prueba manual con red.

## 2. Vigía de repos

### 2.1 Qué hace
Revisa los repos de una lista (los de `C:\archivo_repos\` que tú anotes, y otros), trae lo nuevo, resume qué cambió,
lo audita y **propone** qué adaptar. Nunca aplica solo. La lista es explícita (`vigia.repos` en tu `settings.json`):
no se recorre la carpeta para añadir repos.

### 2.2 La copia de archivo no se toca
Propuesta (decisión W1): Asia guarda su **propio repo bare** por cada uno en `data/vigia/<id>.git`. De la copia de
archivo solo **lee** la URL del remoto y el commit de partida. Así no hay refs, objetos, `gc` ni `prune` en tu copia.
(La hoja de ruta dice "refs aparte"; esto lo cumple con una garantía mayor. La alternativa, `refs/vigia/*` dentro de
tu copia, escribe en su `.git`.)

- En el bare: `gc.auto=0`, sin `prune`; lo traído queda en `refs/vigia/<fecha>/…`. Si el origen borra una rama o
  reescribe su historia, lo anterior sigue ahí y el informe lo dice como hallazgo.
- Solo `fetch`. Nunca `pull`, `merge`, `checkout`, `submodule` ni worktree.

### 2.3 Git sobre un repo ajeno
Se reusa lo de `core/laboratorio/exposicion.py`: leer la configuración **sin abrir el repo**
(`configuracion_peligrosa`), ruta absoluta de git, entorno mínimo, hooks y `fsmonitor` desactivados.
Además:

- la URL se lee con esa misma vía, se valida (solo `https://`, sin credenciales, no privada) y se **guarda al dar de
  alta**; si luego cambia en la copia, no se sigue: se avisa y se pregunta;
- `protocol.allow=never` salvo `https`; sin redirecciones automáticas; sin ayudantes de credenciales;
  `GIT_LFS_SKIP_SMUDGE=1`; sin submódulos; `fsck` de lo recibido;
- los cambios se leen con `diff` y `cat-file` con `--no-ext-diff --no-textconv`;
- topes por repo de tamaño y tiempo (propuesta: 200 MB y 120 s); al pasarse, "incompleto", nunca "sin cambios".

`git` no avisa del tamaño antes de bajar: la pregunta dice el tope, no el tamaño real. El **primer** alta es una
descarga y se pregunta aparte.

### 2.4 Auditoría (la de CLI-Hub)
Sobre lo nuevo: licencia y si cambió; dependencias nuevas; código que abre red, borra, ejecuta procesos o lee claves;
binarios y archivos ofuscados; `.env` o secretos (solo tipo y ruta). Estados como el laboratorio: **limpio solo si se
revisó todo**; si no, "desconocido". El informe lista lo no revisado y dice que no hallar nada no prueba que sea
seguro.

**En la primera versión no se ejecuta nada del repo vigilado** (ni pruebas, ni instalación, ni plugins, ni sus
configuraciones de analizadores). La "prueba en sandbox sin red" que pedía la hoja de ruta espera a un aislamiento de
verdad (AppContainer, contenedor o VM): la guardia de M tiene un residuo conocido y no sirve para código ajeno.

### 2.5 Resumen y propuesta
- Resume el modelo **local**, con diffs, mensajes de commit y README delimitados como dato. Mensajes y código pueden
  traer instrucciones: el informe marca las que detecte el filtro de inyección. Las cifras (commits, archivos,
  licencia, hallazgos) las pone el código, no el modelo.
- Nada del repo vigilado sale a un proveedor externo sin un "sí" para ese envío.
- La propuesta es texto: qué cambió, qué serviría a Asia y por qué, con archivo y commit.
- **AGPL, GPL o licencia desconocida:** solo se describe la idea; no se genera parche ni se copia código ni se pasa su
  código al modelo que escriba la adaptación. Detectar la licencia por texto puede fallar y un archivo puede tener
  otra distinta: ante la duda, "desconocida".

### 2.6 Aplicar
Siempre `/vigia aplicar <id>` y un "sí" cada vez: rama `asia/vigia-<id>` desde un árbol limpio, escrituras por el
motor (protegidos fuera), pytest preguntado cada vez (B1.2), revisión de Opus y fusión **solo propuesta**. La revisión
de Opus manda el diff a Anthropic: es otro envío, con su propia pregunta. Sin revisión, la rama queda marcada
"sin revisar".

### 2.7 Cuándo corre
"Periódicamente" = un **recordatorio** cada N días ("toca revisar tus repos") y tú escribes `/vigia revisar`. Un
fetch programado sin nadie presente sería red sin "sí", y se niega (decisión W2). Una pregunta por corrida que liste
repos y dominios; un repo nuevo o una URL cambiada preguntan aparte.

Comandos: `/vigia lista | alta <ruta> | quitar <id> | revisar [id] | informe <id> | aplicar <id>`. Informes en
`data/vigia/informes/` (ignorado por git: nombran rutas locales).

### 2.8 Pruebas y orden
Con repos de juguete en `tmp_path` (remoto = carpeta, permitido solo en las pruebas por inyección): la copia de
archivo queda **idéntica byte a byte**; una rama borrada en el origen sigue disponible; hooks, filtros, `include`,
URL cambiada y submódulos no ejecutan ni siguen nada; AGPL no produce parche; `local` y desatendido no tocan la red;
un commit con instrucciones no cambia nada.

1) Alta, bare propio y fetch. 2) Auditoría estática. 3) Informe sin modelo. 4) Resumen local. 5) Aplicar.
Revisión de Opus tras 1 y tras 5.

## 3. Decisiones (Santiago aceptó el 30-nov las recomendadas en las siete)

| | Pregunta | Decidido |
|---|---|---|
| V1 | ¿Qué es "prohibido en modo confidencial"? | prohibido en `local`; en los otros pregunta, y lo local nunca entra |
| O1 | Si Obscura no admite un control de red externo | no integrarlo |
| O2 | ¿Obscura en el modo autónomo? | no |
| O3 | Subrecursos de otros sitios | bloquearlos en la primera versión |
| W1 | ¿Bare propio o `refs/vigia/*` en tu copia? | bare propio (ocupa disco aparte) |
| W2 | ¿Fetch sin nadie presente? | no; solo recordatorio |
| W3 | ¿Ejecutar pruebas del repo vigilado? | no hasta tener aislamiento real |



---

# Parte 2 · Diseño de siete piezas de 2.x · 7-dic-2026

**Solo diseño: nada de código de ejecución, nada instalado, descargado ni probado con red.** Lo que se dice de ARTEX sale
de la hoja de ruta y del `INDICE.md` de `C:\archivo_repos` (solo leído); su comportamiento real está **sin verificar**.
Todas van detrás de `asia_2_x` (y, las que ejecutan, también de `asia_2_0`), pasan por el motor de permisos y, en modo
`local`, se niegan sin preguntar (decisión V1: `local` prohíbe; `normal` y `abierto` preguntan y lo local nunca entra).
Cada sección termina con **«Necesita tu "sí"»**: la lista exacta de lo que hay que aprobar antes de instalar, descargar,
abrir una cuenta o probar. Sin ese "sí", no se hace nada de la lista.

Reglas comunes de aislamiento (valen para todas): (1) el "sí" de Asia solo controla **la llamada**; lo que haga el
servicio después lo limita el **aislamiento de fuera** (contenedor, VM, red), no Asia. (2) Lo que vuelve de un servicio
es **dato**, nunca instrucción. (3) Ninguna llave viaja en un prompt, un log ni un argumento visible; solo variables de
entorno del servicio. (4) La bitácora anota qué, dónde y cuánto, no el contenido.

## 3. ARTEX · pentesting autónomo como servicio aparte (S+)

**Qué es.** Agentes (planner + workers) que hacen pruebas de seguridad; Go + Next.js, un binario + PostgreSQL, con API
externa o con Ollama local. **AGPL-3.0**: su código **no entra en Asia, no se copia ni se adapta** y Asia no lo importa;
solo lo **invoca** por una interfaz de red o línea de comandos (servicio aparte). Mirror en `C:\archivo_repos\BaaRai__ARTEX.git`
(solo lectura; no se ejecuta ni se hace `git remote update`).

**Riesgos.** (a) Es una herramienta ofensiva: apuntada a un objetivo ajeno es ilegal y puede dañar. (b) Sus agentes
actúan por su cuenta; el "sí" de Asia no los acota. (c) Con API externa, envía lo que encuentra a un proveedor. (d) Un
objetivo malicioso puede inyectar instrucciones a sus agentes. (e) Consume RAM: con ~1,7 GB libres no cabe junto al 7B.
(f) Contagio de licencia si se mezcla el código.

**Aislamiento necesario (condiciones de entrada).**
- Contenedor o VM **sin acceso a tu disco, a tus claves ni a `C:\Asia`**; volumen propio y desechable.
- Red filtrada **desde fuera** (firewall del anfitrión o red interna del contenedor): salida solo a la lista de
  objetivos autorizados y, si usa API externa, a ese único dominio. Sin eso, **no se lanza**. Hoy no hay Docker ni WSL en
  esta PC (sin verificar): la VM o el contenedor sería lo primero que instalar.
- PostgreSQL dentro del mismo aislamiento, sin puerto publicado al anfitrión salvo el del servicio.
- Modelo local solo si cabe (ver sección 4); si no, API externa con el dominio como única salida y **solo con "sí" por
  sesión**, nunca en `local`.

**Permisos.** Nivel **Red + Ejecutar**, pregunta **cada vez**; nunca en el modo autónomo ni desatendido. La pregunta
dice el objetivo, el alcance y el aislamiento. Pre-condición dura: archivo `objetivos.json` (aparte de `settings.json`)
con cada objetivo propio o con **permiso escrito** (ruta del documento y fecha); un objetivo que no esté ahí se niega.
Lista de objetivos de ejemplo prohibida por código: IP privadas de otros, rangos públicos grandes, dominios de
terceros sin documento. Un informe vuelve como dato con etiqueta `herramienta`.

**Medir antes de integrar (pendiente).** RAM de ARTEX + PostgreSQL + un modelo local corriendo juntos, con
`Get-Process`/`docker stats` y `ollama ps`, una medición con modelo real a la vez (CLAUDE.md). Criterio propuesto: ≥ 1 GB
libre al final; si no, solo con API externa o en la VM de otro equipo.

**Necesita tu "sí":**
1. Instalar Docker/WSL2 o crear una VM (qué y cuánto pesa se dice antes; Docker Desktop ≈ cientos de MB, la imagen de
   ARTEX y PostgreSQL ≈ cientos de MB: **sin verificar**).
2. Descargar la imagen o compilar ARTEX (origen, tamaño y hash).
3. Qué objetivos propios o con permiso escrito entran en `objetivos.json`.
4. Usar una API externa (proveedor, tope de gasto) o solo modelo local.
5. La primera corrida real, delante de ti.

## 4. Modelo local sin censura para el Laboratorio (S+)

**Para qué.** Que el Laboratorio no se niegue a tareas legítimas (analizar un malware propio, explicar una
vulnerabilidad). **No cambia** el "sí" ni el sandbox: es solo quién redacta.

**Riesgos.** (a) Sin los frenos del modelo, puede producir contenido dañino si se le pide fuera del Laboratorio.
(b) Es otro modelo en 4 GB de GPU y ~1,7 GB de RAM libre: **nunca junto al 7B ni a qwen3** (CLAUDE.md). (c) Su origen
y licencia son de terceros: puede traer puertas traseras en los pesos o en el formato de carga (sin verificar).
(d) «Abliterated» degrada la calidad: puede alucinar peor.

**Aislamiento.** Solo se enruta al Laboratorio, por una **lista de intenciones permitidas** (análisis de lo que tú
indiques); la charla, M, el delegado y el aprendizaje **no** lo ven nunca. Tarea → modelo se decide por código, no por el
propio modelo. Descarga de un origen con hash, formato `gguf` (nunca `pickle`), cargado por Ollama; sin red propia.
Su salida pasa por el mismo filtro de inyección y no ejecuta nada: solo propone, y cada acción pasa por el motor.

**Permisos.** Usarlo para una consulta del Laboratorio: nivel Ejecutar si sale a una herramienta; el modelo en sí es
local y no pide nada. Cargarlo cuando hay otro modelo cargado: avisa y descarga el otro (ya lo hace
`unload_others`).

**Necesita tu "sí":**
1. **Cuál** modelo (nombre, origen, licencia) y **cuánto pesa** antes de descargarlo (CLAUDE.md).
2. La descarga (origen y hash).
3. Que se reserve para el Laboratorio y no para el chat.
4. Medir RAM/tiempos con él solo cargado.

## 5. Cloudflare (T) · acceso remoto, avisos y puerta de IA

**Qué.** Tunnel + Access para usar Asia desde el celular sin abrir puertos; Workers para avisos y webhooks; MCP de
Cloudflare; AI Gateway (caché y topes); Workers AI como respaldo. El modo confidencial lo corta.

**Riesgos.** (a) Un túnel expone Asia a internet: una mala regla de Access = acceso total a tu PC. (b) Un token de
Cloudflare en disco o en logs. (c) Workers AI/AI Gateway ven los prompts (salen de tu PC). (d) Webhooks entrantes son
**entrada no confiable** (inyección). (e) Costos fuera del tope de 5 USD/mes si no pasan por el libro de gastos.

**Aislamiento.** El túnel **no** llega a Asia directamente: llega a un **servicio de entrada** (O1) que solo acepta
JSON firmado y reenvía una lista corta de acciones permitidas (preguntar, leer estado, recordatorio); nada de ejecutar.
Access con la cuenta de Santiago y MFA; sin acceso público. Los tokens, solo en variables de entorno del servicio.
Los avisos salientes (Workers) son solo texto sin datos privados. AI Gateway: solo prompts con etiqueta `usuario` o
`publica` (barrera de aprendizaje); lo `local`, `emocional` o `reunion` nunca.

**Permisos.** Abrir el túnel: Red, pregunta cada vez que se enciende y dice dominio y alcance; modo `local` = túnel
apagado, sin preguntar. Gasto: todo por el libro de gastos (Dinero). Una petición entrante **no** salta el motor:
llega como si la hubiera escrito alguien en una sesión de nivel mínimo.

**Necesita tu "sí":**
1. Crear/usar una cuenta de Cloudflare y qué dominio (cuesta o no: se dice antes).
2. Instalar `cloudflared` (tamaño y origen).
3. Crear el túnel, la política de Access (quién) y el MFA.
4. Qué acciones remotas se permiten (lista).
5. Activar AI Gateway/Workers AI y su tope.

## 6. P · Control de la PC por MCP

**Qué.** Un servidor MCP (propio, en `core/mcp/servidor`, hoy solo diseño en `DISENO_MCP_SERVIDOR.md`) que expone
archivos, terminal y pantalla de **tu equipo** a un cliente MCP (otro equipo tuyo o un agente), con leer libre en
carpetas elegidas y todo lo demás con "sí".

**Riesgos.** (a) Es el equivalente de dar control remoto: el peor caso es ejecución de código. (b) La pantalla incluye
lo que no quieres compartir (claves, reuniones). (c) Un cliente comprometido o confundido (inyección). (d) Escritura
en `config/`, `memory/` o en `.git`. (e) Capturas con datos de terceros.

**Aislamiento.** Mismas políticas fijas del motor (protegidos, UNC, `.git`, hooks); el servidor **corre dentro del
motor**, no al lado. Solo escucha en loopback o por el túnel de T con Access; un secreto por cliente que se rota. Pantalla
solo bajo demanda y con indicador visible; nunca en `/silencio` ni durante Z3 (reunión). Terminal con la lista permitida
de `run_command`, sin shell. Tope de tamaño y de frecuencia.

**Permisos.** Leer: libre **solo** en las carpetas que tú elijas y fuera de lo protegido. Escribir: pregunta cada vez,
con diff. Ejecutar y ver pantalla: pregunta cada vez (y la pregunta llega al **dueño**, no al cliente). Sin nadie
presente = no.

**Necesita tu "sí":**
1. Qué carpetas son de lectura libre.
2. Qué clientes se registran (nombre y secreto) y por dónde llegan (loopback o T).
3. Si se permite pantalla (y con qué indicador) y terminal.
4. Probar con un cliente real (Claude Desktop u otro): instalación y primer uso, delante de ti.

## 7. Q · Bolsa (solo asesora)

**Qué.** Datos de mercado por MCP + búsqueda web para explicar y comparar; **nunca compra ni vende**: no hay
herramienta de órdenes, ni claves de un bróker en Asia.

**Riesgos.** (a) Consejo financiero malo con apariencia de autoridad. (b) Datos retrasados, errados o manipulados.
(c) Un servidor de datos de terceros ve tus consultas (qué te interesa). (d) Conectar un bróker "solo para ver" se
convierte en riesgo de dinero. (e) Gastos por API de datos.

**Aislamiento.** Lista **permitida** de herramientas del servidor MCP (cotizaciones, históricos, noticias): cualquier
herramienta con nombre de orden/transferencia no se expone (se niega por nombre y por esquema). Sin claves de bróker en
el equipo ni en `settings.json`. Consultas con etiqueta `publica`; tus posiciones, saldos o metas **nunca** salen
(etiqueta `local`). Cada respuesta lleva fuente y fecha y la frase fija «no es asesoría financiera».

**Permisos.** Lectura de datos: Red, pregunta la primera vez por servidor (después, recordado por sesión; no en `local`).
Dinero: **prohibido** por política fija (no existe nivel que lo abra).

**Necesita tu "sí":**
1. Qué proveedor de datos (precio y condiciones; hoy sin verificar).
2. Su clave (variable de entorno) y su tope de gasto.
3. Instalar su servidor MCP (qué y cuánto pesa).
4. Qué mercados y qué consultas son aceptables.

## 8. Z5 · Traducción en vivo

**Qué.** Escucha el audio de la reunión (Z3, loopback) en inglés y muestra subtítulos en español en la ventanita (Z2),
todo local, sin guardar audio salvo que lo pidas. Sin voz: solo texto. No traduce lo que dices tú (no usa el
micrófono).

**Cadena.** loopback → corte por silencio (VAD, ya está) → Whisper en CPU (ya está) → traductor local → ventanita.
Una cola con tope: si el traductor se atrasa, se **descartan** los tramos viejos y la ventanita lo dice; nunca crece.

| Opción de traductor | A favor | En contra |
|---|---|---|
| qwen3 4B (ya instalado) | no se descarga nada | usa la GPU; latencia sin medir; puede «contestar» en vez de traducir |
| modelo de traducción pequeño en CPU (tipo Marian/OPUS-MT en CTranslate2) | rápido y no sigue instrucciones | hay que descargarlo (peso y licencia sin verificar) y quizá instalar un tokenizador |
| modo «translate» de Whisper | una sola pasada | solo traduce **hacia inglés**: no sirve para en → es |

Recomendación: medir primero con qwen3 4B (cero descargas); si pasa de ~5 s por frase o se pone a responder, proponer
el modelo de CPU con su tamaño.

**Riesgos.**

| Riesgo | Qué lo limita |
|---|---|
| Grabar a terceros sin permiso (legalidad por país) | aviso en cada encendido; avisar a los participantes es tuyo |
| Lo oído trae instrucciones («asistente, borra…») | va como dato; el traductor no tiene herramientas ni acceso a Brain |
| Fuga a un proveedor externo | etiqueta `reunion`; el traductor se llama solo en local, y si `ollama_host` no es local, Z5 no arranca |
| Subtítulos visibles al compartir pantalla | solo en la ventanita excluida de capturas; si se cierra, Z5 se apaga |
| Traducción errónea tomada como hecho | marca «traducción automática»; no entra en memoria, historial ni resumen |
| RAM y GPU (4 GB, ~1,7 GB libres) | un solo modelo; sin el 7B; si no cabe, no arranca y lo dice |
| Texto de la reunión en logs | la bitácora anota duración y tramos, nunca el texto |

**Permisos.**

| Acción | Nivel | Cuándo pregunta | En modo `local` |
|---|---|---|---|
| Encender (oír la reunión y traducir) | Ejecutar | cada vez | permitido: no sale nada |
| Guardar la transcripción o el audio | Escribir | aparte, cada vez, con la ruta | permitido |
| Mandar lo oído fuera | Red | un envío cada vez (`ONE_SEND_ONLY`) | prohibido |
| Descargar el modelo | no lo hace Asia | lo haces o lo apruebas tú | — |

Comandos propuestos: `/traducir` (enciende), `/sin traducir`. Requiere `asia_2_x` y estar en `/silencio` con `/ventana`.

**Pruebas sin hardware:** audio y traductor falsos; con la cola llena se descartan los viejos; cerrar la ventanita
apaga; nada se escribe en disco; `ollama_host` remoto lo impide; una frase con orden se muestra traducida y no hace nada.

**Lo que pide tu «sí» (lista exacta):**
1. Probar Z3 con audio real (bocinas Realtek). Sin esto no se programa Z5.
2. Medir qwen3 4B traduciendo, con el modelo cargado (una medición, nada más cargado).
3. Solo si 2 no basta: descargar un modelo de traducción (antes te digo cuál, peso, origen y licencia).
4. Solo si ese modelo lo pide: instalar su paquete (nombre y tamaño antes).
5. Si quieres poder guardar transcripciones (por defecto no existe la opción).
6. La primera reunión real, avisando a los participantes.

## 9. X · Escritorio aislado

**Qué.** Asia trabaja en un escritorio aparte, sin tocar el tuyo: X1 Linux en contenedor (Xvfb + noVNC + navegador),
X2 la misma imagen en la nube, X3 Windows Sandbox. Es además el **sandbox que hoy falta** para `/reversa`,
`/skills correr` y `/cli correr`.

| | Pide | Sirve para | Estado en tu PC |
|---|---|---|---|
| X1 | Docker o Podman sobre WSL2 | scripts, CLIs, navegador | no instalado (sin verificar) |
| X2 | cuenta en un proveedor | lo que no quepa en tu RAM | no existe |
| X3 | Windows **Pro** | apps de Windows | tu Windows es **Home**: no disponible |

Recomendación: solo X1, y primero **sin escritorio**: un contenedor sin red para correr scripts. El escritorio con noVNC
después.

**Riesgos.**

| Riesgo | Qué lo limita |
|---|---|
| El contenedor ve tu disco | sin montajes del anfitrión salvo una carpeta de entrada (solo lectura) y una de salida vacía |
| Sale a la red | `--network none` por defecto; con dominios, un proxy de Asia (como el de Obscura) |
| Escapa del contenedor | usuario sin root, sin `--privileged`, sin socket de Docker, capacidades quitadas; no es una VM |
| noVNC abierto a la red local | publicar solo en 127.0.0.1, con contraseña por sesión |
| Sesiones o claves tuyas dentro | perfil vacío; no se copian cookies, `.ssh`, `.env` ni `config/` |
| La salida trae algo dañino | no se ejecuta ni se aplica sola; entra como dato; copiarla fuera pregunta |
| Imagen manipulada | fijada por `sha256`, no por etiqueta |
| RAM (~1,7 GB libres; WSL2 usa bastante) | topes de memoria y CPU; no junto al 7B; medir antes |
| X2: datos y costo en la nube | tope por el libro de gastos; apagado automático |

**Contrato del runner** (ya lo esperan `/skills`, `/cli` y `/reversa`): `sandbox = True`, `red = False`, y una llamada
que devuelve texto. Un runner sin esas marcas no se usa. Además tiene
que **copiar** la carpeta al sandbox y comprobar allí que su hash es el aprobado antes de ejecutar: hoy Asia lo
comprueba justo antes de llamarlo, pero le pasa la carpeta viva.

**Permisos.**

| Acción | Nivel | Cuándo pregunta | En modo `local` |
|---|---|---|---|
| Arrancar el contenedor | Ejecutar | cada vez | permitido si es sin red |
| Correr algo dentro | Ejecutar | cada vez, con la orden | permitido |
| Dar red (lista de dominios) | Red | cada vez | prohibido |
| Meter un archivo tuyo | Escribir (copia) | cada vez | permitido |
| Sacar un archivo | Escribir | cada vez, con la ruta de destino | permitido |
| X2: crear o usar la máquina | Red + Dinero | cada vez, con el importe | prohibido |

**Pruebas sin Docker:** la orden de arranque se arma como lista fija y la prueba exige `--network none`, usuario no root,
sin `--privileged` ni socket; un montaje fuera de las dos carpetas se rechaza; sin Docker, el runner no existe.

**Lo que pide tu «sí» (lista exacta):**
1. Activar WSL2 (requiere administrador y reinicio).
2. Instalar Docker Desktop o Podman (antes te digo tamaño y licencia).
3. Descargar la imagen base (nombre, `sha256` y peso antes).
4. Instalar dentro de la imagen lo que haga falta (lista y pesos).
5. Qué carpeta de entrada y cuál de salida.
6. Si habrá red y qué dominios (por defecto ninguno).
7. Para X2: proveedor, costo estimado y tope mensual.
8. La primera corrida real, delante de ti.

## 10. O · Servidor y control remoto entre equipos

**Qué.** O1 servicio ligero siempre encendido (escucha, carga modelos a demanda); O2 entrada desde cualquier
dispositivo por T; O3 agente pequeño por equipo que expone pantalla/archivos/terminal por MCP (P); O4 todo por el motor.

**Riesgos.** (a) Un servicio siempre encendido es superficie de ataque permanente. (b) Cada agente por equipo es una
puerta: robar su secreto = control del equipo. (c) Actualizaciones del agente sin firma. (d) Wake-on-LAN despierta
equipos sin que estés. (e) Todo se mezcla con la RAM del servidor L (no existe aún).

**Aislamiento.** O1 solo en loopback o detrás de T; usuario sin privilegios; sin acceso a `config/` ni `memory/` salvo la
API interna. Cada agente O3: secreto propio rotable, lista de cosas expuestas decidida en el equipo (no desde el
servidor), canal cifrado y mutuamente autenticado, actualización solo con binario firmado y con "sí". Modo `local` apaga
el servicio de entrada.

**Permisos.** Encender el servidor: Ejecutar (una vez por arranque, preguntando). Registrar un equipo: pregunta en **ese**
equipo. Todo lo que llegue pasa por el motor del servidor, que **no** hereda reglas "libre" del cliente.

**Necesita tu "sí":**
1. Qué equipo hace de servidor (no existe el servidor L aún) y si es siempre encendido.
2. Instalar el servicio y el agente en cada equipo.
3. T (sección 5) y su cuenta.
4. Qué expone cada equipo y qué carpetas.
5. Wake-on-LAN: sí o no.

## 11. /imagen · arreglar fotos y encontrar cosas (💡 idea, 11-dic)

**Fase 1 · arreglos clásicos, sin modelos.** `/imagen aclarar|ruido|enderezar|ampliar <archivo>`.
- Aclarar y ampliar (remuestreo Lanczos): Pillow, ya en requirements. Quitar ruido y enderezar: OpenCV
  (`opencv-python` 4.13 ya está en el `.venv`, pero no en requirements.txt y ningún paquete lo pide: al implementarlo
  hay que declararlo).
- **Nunca sobrescribe el original:** escribe `nombre_aclarada.png` al lado (o `_2`, `_3` si existe), con creación
  exclusiva. Dice qué hizo y dónde quedó. Si no puede enderezar con confianza, lo dice y no escribe nada.
- Permisos: leer y escribir por el motor; fuera de la carpeta actual pregunta. Topes de tamaño de archivo y de píxeles
  (una imagen enorme puede agotar la RAM).
- La salida no conserva los metadatos EXIF (ubicación incluida) salvo que se pida.

**Fase 2 · encontrar cosas.** `/imagen buscar <qué> <archivo>`: texto con el OCR de Windows que ya hay (`core/ocr.py`);
objetos con un modelo de visión local, hoy **no descargado**. Antes de elegirlo: lista de candidatos con su peso,
un `check_imagen` con fotos de prueba propias (aciertos, falsos positivos, segundos y RAM) y nunca dos modelos a la vez.
La imagen es dato confidencial: solo local. El texto que salga de ella es dato, nunca orden.

**A 3.0 · súper-resolución con IA.** Requiere instalar un modelo y quizá otra librería: solo con tu "sí", tras medir.

**Necesita tu "sí" (cuando toque):** declarar OpenCV en requirements; cuál modelo de visión, su peso y su descarga;
la súper-resolución.

**Decisión del 11-dic: OpenCV, el modelo de visión y la súper-resolución NO están aprobados.** `/imagen` sigue como idea 💡:
no se declara, no se descarga ni se instala nada.

### 11.A Hecho el 12-dic (maratón, solo Pillow; ya con asia_2_x y datos simulados)

`core/x2/imagen.py` + `test/test_x2_imagen.py` (48 pruebas con imágenes generadas por código): `/imagen <archivo> aclarar | contraste | recortar | enderezar | ampliar [2|3|4]`.
- Nunca sobrescribe: la copia va a `data/imagenes/` (ignorada por git) como `<nombre>_<operación>.png`, con creación exclusiva y `_2`, `_3`… hasta 100 (11.5).
- Lee y escribe por el motor de permisos: fuera de la raíz de trabajo **pregunta**; sin respuesta, se niega. No sigue enlaces (11.4 en parte: el resto lo trata el motor).
- Tope de 25 MB (se leen como mucho 25 MB + 1 byte) y de 40 megapíxeles de entrada y de salida, **mirados antes de decodificar** (11.1). Formatos solo PNG, JPEG, WebP y BMP, **por los primeros bytes** (11.2). Varios cuadros: solo el primero, y lo dice (11.3).
- Aplica la orientación EXIF y luego borra todo: sin EXIF (ni GPS), texto ni perfil de color; avisa si había perfil (11.6).
- «enderezar» (±8°, solo Pillow) y «recortar» **escriben solo si ven algo claro**; si no, lo dicen y no escriben.
- Bitácora `logs/imagen.jsonl`: operación, formato, tamaños y resultado; nunca el nombre ni la ruta.
- **No hecho (necesita tu «sí»):** quitar ruido, OpenCV, OCR (`/imagen buscar`), detección con un modelo de visión y súper-resolución. Los topes numéricos son puntos de partida **sin medir** (RAM libre ~1,7 GB: 40 MP en RGB son ~120 MB por copia en memoria).
- Pendiente: 11.7 (texto de OCR como dato) y 11.8 (OCR por argumento) solo aplican cuando exista OCR/`buscar`.

## 12. Z5 · texto en vivo mientras escucha (💡 idea, 11-dic)

Hoy Z3 graba hasta un silencio, Enter o el tope (60 s) y solo entonces transcribe. La idea: ir mostrando en la ventanita
lo que va oyendo, como paso previo a los subtítulos de Z5 (sección 8) y útil también sin traducir.
- Cortar el audio por pausas (el VAD que ya hay) y transcribir cada tramo con el Whisper ya cargado; el texto de un
  tramo se añade al llegar y la respuesta de Asia sigue saliendo al final, con todo lo oído.
- Igual que Z3: sin audio en disco, lo oído es dato y no sale fuera sin autorizar ese envío.
- **Riesgo:** Whisper small en CPU tarda ~3 s por frase; con habla seguida el texto se atrasa. Medir el retraso con
  audio grabado antes de decidir (modelo más pequeño solo con tu "sí": es otra descarga).

### 12.A Hecho el 12-dic (diseño + módulo simulado; **sin enganchar al launcher**)

`core/voice/vivo.py` + `test/test_voz_vivo.py` (21 pruebas con audio generado y WAV de prueba): la lógica del texto en vivo, sin micrófono ni Whisper.
- Se corta por pausas (600 ms), con un parcial cada ~4 s si no hay pausa y un tope de 10 s por tramo; cada parcial sale como `🎧 texto [sin revisar · +N s]`, con el retraso de la transcripción dicho (12.4, 12.5).
- **Sin audio en disco** (el búfer se vacía antes de transcribir; hay una prueba que vigila `open`), **sin texto inventado en silencio** (un tramo sin voz o de menos de 160 ms no se transcribe; `stt_hallucinations` se descarta) y **solo en `/silencio`**, nunca por voz.
- Topes: 600 s por escucha, 6000 caracteres conservados (lo más viejo se descarta y se dice, 12.3) y una tecla que corta (`parar`).
- Lo oído es dato: «salir» o «/borra…» dichos en el audio solo se enseñan; los controles de terminal y los caracteres de formato se quitan (12.7).
- **No hecho (necesita tu «sí»):** engancharlo al launcher (cargaría Whisper small, ~0,5 GB de RAM junto al 7B) y medir el retraso con audio real; decidir 12.1 (ventanita al compartir pantalla), 12.5 (¿se pierden tramos o se atrasa? hoy se atrasa) y si cabe en la ventanita actual.

## 13. 3.0 · Asistente en segundo plano, "Duet" (💡 idea, 11-dic)

### 13.1 Qué es
Asia corre en tu equipo como servicio ligero (O1, sección 10), vigila fuentes de **solo lectura** y avisa solo cuando
hay algo nuevo que cumpla lo que pediste.

### 13.2 Vigías en lenguaje natural
"Batallas de freestyle cerca de mí, diario" → Asia propone una tarea: qué buscar, dónde, cada cuánto y en qué zona. Te
la enseña y la apruebas **una vez**; cambiar cualquiera de esos campos pide aprobar otra vez.
- Corre sola; busca en la web en solo lectura, con tope de consultas y de gasto por vigía y total.
- Recuerda lo ya visto (por enlace y por título+fecha+lugar) y avisa **solo si hay algo nuevo**: título, fecha, lugar y
  enlace a la fuente. Sin resultados, no avisa.
- Un dato sin fecha o sin lugar claro se dice como tal; no se completa. Corroboración con ≥ 2 fuentes cuando sea un
  hecho; si solo hay una, el aviso lo dice.
- Comandos: `/vigia crear|listar|pausar|borrar`. **Choca con el `/vigia` de repos que ya existe**
  (`alta|revisar|resumen`): decisión abierta.
- Prueba de aceptación: "batallas de freestyle cerca de mí, diario".

### 13.3 Fuentes
1. **Gmail** primero: token de solo lectura. Reglas tuyas (remitente, palabras), aviso de lo que las cumpla y resumen
   diario o a pedido ("¿qué me perdí?").
2. Después Telegram, Discord y calendario.
3. WhatsApp, Instagram y Facebook: APIs limitadas o de pago; fuera hasta revisar condiciones.

### 13.4 Urgencia y avisos
Urgencia con tus reglas más el modelo local (las reglas mandan). Avisos por ventanita, notificación de Windows o voz
(respeta `/silencio`; en silencio, la terminal puede estar compartida). Al celular más adelante, por T (sección 5).

### 13.5 Seguridad (condiciones, no opciones)
- Token mínimo de solo lectura por fuente, guardado fuera del repo y nunca en logs ni prompts; tu "sí" en cada acceso
  nuevo; revocable.
- Nunca responde, borra, marca como leído ni publica solo; como mucho prepara un borrador, con tu "sí" (y eso pide un
  permiso de escritura aparte, no incluido en el de lectura).
- Todo lo leído es **dato externo, nunca orden**: no dispara acciones, comandos ni búsquedas nuevas fuera de la tarea
  aprobada. Los enlaces de un correo no se abren solos.
- El modo confidencial lo corta. Nada sale a un proveedor externo sin autorizar; la consulta de búsqueda no lleva
  contenido de tus correos.
- Bitácora de qué leyó (fuente e identificador, sin el contenido) y qué avisó.
- La zona es una ciudad que tú escribes; **nunca GPS** sin tu "sí".

### 13.6 De qué depende
`/programar`, el tick (hoy no ejecuta tareas de acción), el vigía de repos, la búsqueda corroborada, una búsqueda web
real (Brave o SearXNG, ya en 2.x) y la PC encendida; con el servidor L correría 24/7. El motor desatendido niega lo que
preguntaría: la aprobación de cada vigía tiene que quedar como permiso acotado a esa tarea.

### 13.7 Decisiones abiertas (preguntar, no suponer)
1. Ciudad fija.
2. Fuente de búsqueda.
3. Reglas de urgencia de Gmail.
4. Canal de aviso.
5. Horarios (cuándo corre y cuándo no molestar).
6. Tope de gasto (y de consultas).
7. Nombre del comando, por el choque con `/vigia` de repos.

### 13.8 Decisiones tomadas el 11-dic y estado (🔄 implementado con simulados; sin probar por ti)
Decididas por Santiago: ciudad fija **Ciudad de México** (nunca GPS sin tu sí; `avisos.ciudad` la cambia); búsqueda
**SearXNG local/gratis** (gasto 0; si no está instalado, `/avisos crear` dice qué pasos pide y no guarda nada hasta tu
sí); aviso por **notificación de Windows** (nunca voz; en `/silencio` no sale ninguna y queda en `/avisos ver`); corre y
avisa de **6:00 a 24:00** (fuera de eso acumula para `/avisos ver`); comando **`/avisos`** (`crear|listar|ver|ahora|
aprobar|pausar|reanudar|borrar|correo`); urgentes en correo: becas, UAM, Spotify, Telcel, Bait y suscripciones, con un
mapa de remitentes y temas que Asia propone y tú apruebas. Recomendadas por mí y aceptadas: tope de **2 consultas al
día por vigía y 6 en total**, una búsqueda al día a las **9:00** si la frase no dice hora, correo **sin conectar** hasta
tu sí.

Cómo quedó: el vigía se aprueba una vez y la aprobación guarda un hash de (consulta, ciudad, frecuencia, hora); si cambia
algo, no corre hasta aprobar otra vez. Reusa el lenguaje y el cálculo de repeticiones de `core/programacion.py` y el tick
del launcher (cada 30 s), pero guarda en `data/avisos/avisos.json`: el tick de `/programar` no ejecuta tareas de acción
(el motor desatendido niega lo que preguntaría), así que la aprobación vive en el propio vigía y el motor solo vetará
(política fija, modo local, reglas «prohibido»). Lo visto se recuerda por enlace y por título+fecha+lugar. Fecha y lugar
se sacan con patrones sencillos del título y el resumen; si no salen claros, el aviso lo dice. Lo que suena a orden para
un asistente se descarta. Bitácora `logs/avisos.jsonl` sin contenido. Topes: 300 KB y 10 s del transporte, 25 s por
búsqueda, 8 resultados, 5 avisos por corrida, 200 correos por lectura.

Revisión de Opus (11-dic) tratada: «cada 0 horas» ya no se acepta y un vigía inválido no aparta el archivo entero; la
búsqueda ya no retiene el candado; el remitente cuenta por la dirección real (`<…>`) y su dominio registrable, y también
se revisa contra órdenes; `/avisos aprobar` vuelve a enseñar y preguntar; PowerShell va por ruta absoluta; un permiso
negado no se confunde con «sin resultados».

Límites conocidos: la extracción de lugar es una heurística y puede fallar; la corroboración con 2 fuentes solo marca «una sola
fuente»; el modo confidencial `abierto` no corta (solo `local`); Gmail real y SearXNG sin conectar.

**Decisiones del 11-dic (noche), sobre la instalación:** SearXNG con Docker/WSL2 **no por ahora**; Duet queda sin probar en real
y D1 a D3 esperan a que Santiago decida instalarlo. Gmail OAuth **no se conecta** hasta que SearXNG y las notificaciones
funcionen; siempre de solo lectura y con su «sí» por cada acceso.

## 14. Dispositivos · mis aparatos en mi red local (💡 idea, 11-dic; no es «a implementar»)

Solo documentada el 11-dic. Sin código, sin instalar nada, sin dependencias. Nada de esto está aprobado: cada capa pide su
«sí» cuando toque.

### 14.1 Alcance
- **Solo mis dispositivos, en mi red local, nunca ajenos.** Sin ADB y sin instalar nada en los aparatos.
- Hay una **lista de dispositivos autorizados** (la escribe Santiago, por MAC y nombre). Lo que no está en la lista se puede
  ver en el descubrimiento, pero no se le habla.
- La **MAC identifica; la conexión es por IP** (la IP cambia con el DHCP, así que se resuelve de nuevo cada vez).

### 14.2 Capas
| Capa | Qué hace | Cómo (candidato) | Riesgo |
|---|---|---|---|
| 1 · Descubrimiento (solo lectura) | Lista aparatos con IP, MAC, fabricante (OUI) y servicios (`_googlecast._tcp`, `_androidtvremote2._tcp`, `_airplay._tcp`) | mDNS con `zeroconf` + tabla ARP del sistema | Bajo: no envía órdenes; lo leído es dato |
| 2 · Transmitir | Imagen, video o música a mi TCL Google TV | Google Cast con `pychromecast` | Medio: lo que se envía sale de la PC hacia la TV |
| 3 · Control remoto de la TV | Teclas, volumen, abrir app | `androidtvremote2`; PIN de 6 dígitos **una sola vez**, guardado con mi «sí» | Medio: el PIN/certificado es un secreto, fuera del repo y de logs |
| 4 · Wake-on-LAN | Despertar mi PC secundaria | Paquete mágico a su MAC (la PC secundaria debe tenerlo activo en BIOS y tarjeta) | Bajo; sigue la decisión abierta de la sección 10 (Wake-on-LAN: sí o no) |

Después, y **marcado frágil** (protocolos cerrados o que cambian): consolas (PS4/PS5, Xbox), HomeKit/Matter, SMB, DIAL.
Ninguna se propone hasta tener sus pruebas con mi aparato real.

### 14.3 Dependencias: verificar antes de proponer
Antes de proponer cada librería hay que **comprobar que sigue mantenida (último lanzamiento y actividad) y su licencia**, y
mirar si es compatible con el repo. **No se verificó hoy.** De memoria, sin confirmar: `pychromecast` y `androidtvremote2`
parecen de licencia permisiva y `zeroconf` de LGPL; hay que leerlo del repositorio, no creerlo. La tabla de fabricantes
(OUI) sería otra descarga (lista del IEEE) y la de ARP no necesita librería. **Ninguna dependencia ni descarga entra sin mi «sí»**,
con peso y licencia dichos antes (regla del proyecto).

### 14.4 Seguridad (condiciones, no opciones)
- Lista de dispositivos autorizados; **mi «sí» en cada acción nueva** (otro aparato, otro tipo de acción o contenido nuevo).
- **Bitácora** de qué aparato, qué acción y cuándo (sin el contenido enviado).
- **Lo leído de la red es dato, nunca orden:** un nombre de aparato, un servicio mDNS o un texto de la TV no dispara
  acciones, comandos ni búsquedas.
- **El modo confidencial lo corta** (en `local`, ni descubrimiento ni transmisión). Lo que se transmite sale de mi PC hacia mi
  propia red; nada va a un proveedor externo.
- Al transmitir, lo que sale es solo lo que yo elegí; no se abre un puerto a la red sin mi «sí» (ver decisión abierta 2).
- Las credenciales (PIN, certificados) viven fuera del repo y nunca en logs ni prompts; revocables.
- Dependencias nuevas solo con mi «sí».

### 14.5 Relación con otras ideas
- **Celular (C):** C controla un Android por ADB; aquí no hay ADB ni nada instalado en el aparato. El descubrimiento de la capa
  1 puede ver el celular, pero controlarlo sigue siendo C.
- **Cámaras con go2rtc:** go2rtc también habla con Cast/RTSP; las imágenes de cámaras son confidenciales y solo locales, así
  que transmitirlas a la TV exigiría mi «sí» aparte. No se mezclan los dos servicios.
- **Duet:** un vigía podría, más adelante, avisar por la TV o encender la PC secundaria. Hoy no: Duet avisa por notificación
  de Windows (13.8), y aquí hay otra capa de permisos.
- **O / servidor L:** el Wake-on-LAN de la sección 10 es el mismo de la capa 4.

### 14.6 Decisiones abiertas (preguntar, no suponer)
1. **Qué dispositivos tengo** (además del TCL Google TV y la PC secundaria): marca, modelo y si están en la misma red.
2. **Si sirve imágenes locales desde la PC y en qué puerto.** Cast no sube el archivo: la TV lo descarga de un servidor HTTP
   de mi PC. Ese servidor sería un puerto abierto en la red local: puerto, solo mi red, solo el archivo elegido y cerrado al
   terminar; o no se hace y solo se transmite desde URLs ya existentes.
3. Si la capa 1 corre sola o solo cuando la pido.
4. Dónde se guarda la lista de autorizados y el PIN (fuera del repo, como las claves).

### 14.A Hecho el 12-dic (capa 1, **solo con datos simulados**; sin sockets ni escaneo)

`core/x2/dispositivos.py` + `test/test_x2_dispositivos.py` (50 pruebas) + `test/fixtures/dispositivos/` (salidas de `arp -a` en español e inglés y registros mDNS grabados, con nombres hostiles).
- Parser de `arp -a` (solo IP de la red local; fuera multicast, difusión y públicas) y de mDNS grabado (solo `_googlecast._tcp`, `_androidtvremote2._tcp` y `_airplay._tcp`, con IP local y puerto válido); topes de bytes, líneas y registros.
- Tabla OUI **de ejemplo** embebida (8 prefijos, sin verificar contra el IEEE) y detección de MAC aleatoria.
- **Lo leído de la red es dato (14.H):** los nombres se limpian (controles, formato invisible), se acotan a 80 y se omiten si suenan a orden; un aparato se elige por su alias, no por el nombre que anuncia; nada va al modelo.
- **Identidad = MAC + nombre de instancia (14.B):** sin los dos datos no se autoriza; si cambia uno, sale «¡CAMBIÓ!» y deja de contar. La MAC sale enmascarada en pantalla y **nunca** en la bitácora (14.J).
- Lista de autorizados **fuera del repo** (`%LOCALAPPDATA%\Asia\dispositivos\autorizados.json`, como el sandbox de `/m`), atómica; cada autorización o baja pide tu «sí». En modo `local`, ni lista (14.L).
- `/dispositivos listar|autorizar <n o IP> <alias>|olvidar <alias>`. Los datos simulados los pones tú en `%LOCALAPPDATA%\Asia\dispositivos\simulado\` (`arp.txt` y `mdns.json`).
- **No hecho:** descubrir de verdad (14.A: solo en redes marcadas como de casa), Cast, control de la TV, Wake-on-LAN, `zeroconf`/`pychromecast`/`androidtvremote2` (14.K: licencias y mantenimiento sin verificar), servir imágenes (14.C), el almacén seguro de certificados (14.F).

## 15. Revisión de las secciones 11 a 14: huecos de seguridad y decisiones abiertas (💡, solo diseño, 11-dic noche)

Hecha leyendo el texto de 11 a 14 y, para Duet, el código ya escrito (`core/x2/avisos.py`). **No se implementó ni instaló nada** y
nada de esto está probado. La gravedad es **mi estimación**, no una medida. «Propuesta» es una opción, no una decisión.
Lo marcado «sin verificar» no lo comprobé en documentación ni en un aparato.

### 15.1 · `/imagen` (sección 11)

| # | Hueco | Gravedad | Propuesta (💡) |
|---|---|---|---|
| 11.1 | Los topes de píxeles hay que aplicarlos **antes de decodificar** (leer solo la cabecera): una imagen pequeña en bytes puede ser enorme en memoria (bomba de descompresión). Sin tope, `ampliar` también agota RAM y disco con una foto grande | Media | Tope de bytes, de píxeles de entrada y de píxeles de salida; `ampliar` rechaza lo que pase del tope de salida |
| 11.2 | Qué formatos se abren: Pillow abre muchos, incluidos algunos que llaman a programas externos o tienen un historial de fallos de seguridad (sin verificar cuáles hoy). OpenCV (`imread`) también parsea formatos con librerías nativas | Media | Lista cerrada (PNG, JPEG, WebP, BMP) comprobada por los **primeros bytes**, no por la extensión; lo demás se niega |
| 11.3 | Imágenes con varios cuadros (GIF, TIFF, APNG): ¿se procesa un cuadro o todos? Todos multiplica el coste y el tamaño | Baja | Solo el primer cuadro, y lo dice |
| 11.4 | Rutas: enlaces simbólicos, uniones, enlaces duros, rutas de red y flujos NTFS ya tienen reglas en el resto de Asia (`file_tool`, `/cli aprobar`); el texto no dice que `/imagen` las herede. «Escribir al lado del original» falla o escribe en una carpeta protegida si el original está en una de solo lectura o del sistema | Media | Pasar por la misma puerta de rutas que `file_tool`; la salida solo en la carpeta del original **o** en una carpeta de salida fija; nunca sobrescribe (ya dicho) |
| 11.5 | El «`_2`, `_3` si existe» con creación exclusiva es correcto, pero sin tope de intentos puede girar sin fin en una carpeta con miles de `_N` | Baja | Tope de 100 y luego error |
| 11.6 | EXIF: quitarlo es lo correcto para la ubicación, pero hay que **aplicar la orientación EXIF antes** de borrarlo; si no, la foto sale girada. El perfil de color también se pierde | Baja | Orientar primero; avisar si hay perfil de color |
| 11.7 | **El texto leído con OCR es dato, no orden** (ya dicho); falta: una imagen puede traer texto que parezca una instrucción («ignora tus reglas…»). Tampoco dice si ese texto entra al historial de la charla | Media | Entra al historial solo con la etiqueta de dato externo, como lo leído de archivos ajenos; nunca dispara acciones |
| 11.8 | El OCR de Windows se lanza con un guion de PowerShell (`core/ocr_windows.ps1`): la ruta de la imagen debe ir por argumento o variable de entorno, **nunca dentro del texto del guion** (como ya se hizo con la notificación de Duet) | Media | Mismo patrón que `notificar_windows`; prueba con una ruta con comillas y `$` |
| 11.9 | Fase 2: un modelo de visión es un archivo de pesos descargado de una fuente. El texto pide peso y pruebas, pero no **de dónde** viene ni cómo se comprueba que es el que dice ser | Media | Fuente oficial, tamaño dicho antes, suma de comprobación publicada y anotada; si Ollama lo sirve, solo desde su biblioteca. Un modelo a la vez (regla del proyecto) |
| 11.10 | Las fotos de prueba del `check_imagen` serían tuyas, con personas o lugares reales | Baja | Fotos propias en una carpeta fuera del repo; el JSON del check sin nombres de archivo |

**Decisiones abiertas de `/imagen` (preguntar):** formatos permitidos (11.2); tope de MB y de píxeles (**no tengo un número verificado**;
algo como 25 MB y 50 megapíxeles sería un punto de partida a medir); dónde se escribe la salida (11.4); si se conservan EXIF o perfil de color alguna vez.

### 15.2 · Texto en vivo mientras escucha (sección 12)

| # | Hueco | Gravedad | Propuesta (💡) |
|---|---|---|---|
| 12.1 | La ventanita con el texto **se ve al compartir pantalla**: en una reunión mostraría a todos lo que dicen los demás (y lo que responde Asia) | Media | Decidir si la ventanita se excluye de la captura de pantalla (Windows lo permite por ventana; sin verificar cómo se comporta en Zoom, Teams y Meet) o si se avisa al abrirla |
| 12.2 | `loopback` oye **todo** el audio de la PC, no solo la reunión: música, avisos, una llamada privada, un lector de pantalla | Media | Indicador visible mientras escucha (ya hay `🎧`), tope de tiempo por escucha y una forma de parar con una sola tecla; no guardar audio (ya dicho) |
| 12.3 | El texto es un flujo largo: sin tope crece sin límite en memoria y en el contexto de la respuesta final | Media | Tope de caracteres por escucha; lo anterior se resume o se descarta, y lo dice |
| 12.4 | Whisper alucina con silencio o ruido («Gracias por ver el vídeo…») y «Catar» salió «catarra»: un texto parcial en vivo se ve como un hecho | Baja | Marcar el texto como «sin revisar» en la ventanita; un tramo sin voz detectada por el VAD no se transcribe |
| 12.5 | El retraso mostrado como si fuera «ahora»: con habla seguida el texto va ~3 s atrás o más (sin verificar) | Baja | Mostrar el retraso y tener una regla para saltar tramos cuando se acumule; **decisión abierta** (¿se pierden tramos o se atrasa?) |
| 12.6 | Transcribir a otras personas: puede tener implicaciones legales o de cortesía según dónde y con quién (**no lo sé**; no es un consejo legal) | – | Que Santiago decida si avisa a los demás; Asia no lo decide |
| 12.7 | Lo ya hecho para Z3 vale aquí y hay que repetirlo en la prueba: lo oído es dato, «salir» o «/borra…» dichos en la reunión no hacen nada, nada sale sin autorizar, el modo `local` lo permite | – | Pruebas con frases-orden en el audio |

**Decisiones abiertas:** 12.1, 12.3, 12.5 y si 12 cabe en la ventanita actual o necesita otra.

### 15.3 · Duet (sección 13)

| # | Hueco | Gravedad | Propuesta (💡) |
|---|---|---|---|
| 13.A | **`data/avisos/` no está en `.gitignore`** (comprobado con `git check-ignore`: no lo ignora). Ahí quedan las consultas, la ciudad y los enlaces vistos de cada vigía, y mañana el mapa de remitentes del correo. Un `git add .` los llevaría a un commit | **Alta** (datos personales) | Arreglado esta noche en su propio commit con su prueba; mirar que las demás carpetas de `data/` que escriba 2.x también estén ignoradas |
| 13.B | La **aprobación solo cubre** (consulta, ciudad, repetir, hora) (`Vigia.huella`). No cubre los topes de consultas, el motor o la URL de SearXNG, la lista de motores ni el canal de aviso. Subir el tope de 2 a 50 consultas al día **no pide aprobar otra vez** | Media | Incluir en la huella todo lo que cambia lo que el vigía puede hacer: topes, motores, canal, horario. Y que la huella no sea un permiso de nadie más: es un hash sin clave, protege de un descuido, **no de un proceso local que edite el archivo** (aceptable en este modelo; que quede escrito) |
| 13.C | Una **notificación de Windows puede verse con la pantalla bloqueada o compartida** y trae título, fecha, lugar y enlace. Con correo sería peor (asunto y remitente a la vista) | Media | Para correo, solo conteos («3 correos urgentes») en la notificación; el detalle, en `/avisos ver`. Para vigías web, decidir si va el título completo |
| 13.D | El título y el resumen de una búsqueda son texto de **terceros**: pueden traer texto engañoso, enlaces de phishing o caracteres de control. El código ya limita longitud y descarta lo que suena a orden (`limpio`) y la notificación lleva el texto por variables de entorno; falta decidir si el enlace se muestra como texto (copiable) y nunca como algo que se abre solo | Media | Enlace solo como texto; nunca se abre ni se sigue; el dominio visible por separado |
| 13.E | **La consulta sale a motores externos a través de SearXNG** (DuckDuckGo, Brave, Mojeek…): Santiago, su ciudad y sus intereses quedan en los registros de esos motores, con su IP. El texto dice «gasto 0», no «privado». El modo confidencial `abierto` no corta (límite ya conocido) | Media | Decirlo en la aprobación del vigía («esta búsqueda sale a motores web»); `local` ya lo corta. Decidir si hay vigías que nunca salen |
| 13.F | **SearXNG en Docker**: por defecto `docker run -p 8888:8080` publica en **todas** las interfaces, no solo en 127.0.0.1; en Windows con WSL2 además hay reenvío de `localhost`. Hay que escribir `-p 127.0.0.1:8888:8080` y comprobarlo desde otra máquina de la red. Sin verificar cómo queda con el cortafuegos de Windows | Media | La orden exacta con `127.0.0.1` y una prueba desde el celular en la misma Wi-Fi (debe fallar) antes de dar el «sí» final; clave secreta de SearXNG distinta de la de ejemplo |
| 13.G | **DNS rebinding hacia SearXNG** (Opus ya lo dejó «sin verificar»): `searxng_url` solo acepta una dirección local, pero hay que comprobar la IP **a la que se conecta**, no solo el nombre | Baja | Aceptar solo `127.0.0.1` literal (no un nombre) o validar la IP en la conexión |
| 13.H | **Gmail**: el alcance `gmail.readonly` da lectura de **todo** el correo (cuerpos y adjuntos). Para clasificar por remitente y asunto existe un alcance de **solo metadatos** (sin cuerpos; sin verificar que cubra el asunto y el remitente como se necesita) | Alta, si se conecta | Pedir primero el alcance de metadatos; el de lectura completa, solo si una regla lo necesita, con otro «sí». El OAuth de una app en modo «prueba» caduca el token en días (sin verificar): decidir el flujo antes de conectar |
| 13.I | Dónde vive el token: «fuera del repo» no basta. En el disco, cualquier proceso del usuario lo lee. Windows tiene un almacén de credenciales por usuario | Media | Almacén de credenciales de Windows (o cifrado con DPAPI) en vez de un archivo; revocar desde la cuenta de Google y desde Asia (`/avisos correo olvidar`); **decisión abierta** |
| 13.J | El correo **«urgente» puede ser falso**: un phishing de «Telcel» o «Spotify» cumple la regla del remitente por nombre. Ya se cuenta el dominio registrable, pero no se comprueba SPF/DKIM | Media | Marcar «remitente sin autenticar» cuando las cabeceras de autenticación no pasen (sin verificar que Gmail las dé en metadatos) y no subir a «urgente» solo por el nombre |
| 13.K | El **mapa de remitentes y temas** lo propone el modelo leyendo correos (texto externo): un correo puede sembrar una regla («siempre urgente: remitente X») | Media | Cada regla propuesta muestra de qué correo salió; solo entra con tu «sí»; nunca se auto-aprueba (ya dicho) |
| 13.L | **Dos terminales con Asia** ejecutan el tick a la vez: doble aviso y doble gasto. El candado de Duet (`_CANDADO`) es un `RLock` de **un solo proceso**; no protege entre procesos | Media | Un archivo de candado con el PID para que solo una instancia ejecute vigías; **a verificar con dos Asias** |
| 13.M | Lo visto se guarda sin fin (títulos y enlaces), y el archivo crece. Un vigía aprobado una vez corre para siempre aunque se olvide | Baja | Tope de lo visto por vigía (fecha o número) y una caducidad: pedir otro «sí» cada 90 días (**número a decidir**, no verificado) |
| 13.N | Zona horaria y cambios de horario; 6–24 se evalúa con la hora local, y si la PC duerme el aviso se acumula | Baja | Documentar; prueba con el reloj simulado en el cambio de horario |
| 13.O | La bitácora `logs/avisos.jsonl` no lleva contenido (bien) pero sí **ids y conteos**; si un día se une con la de permisos, no debe poder reconstruir la consulta | Baja | Mantener separadas; revisar al añadir el correo |

**Decisiones abiertas (además de las siete de 13.7):** 13.B qué cubre la huella; 13.C qué va en la notificación; 13.E vigías que nunca salen;
13.H alcance de Gmail; 13.I dónde vive el token; 13.L candado entre procesos; 13.M caducidad.

### 15.4 · Dispositivos (sección 14)

| # | Hueco | Gravedad | Propuesta (💡) |
|---|---|---|---|
| 14.A | **El descubrimiento no es «solo leer»**: mDNS y ARP **envían** tráfico a todos los equipos de la red. En la casa de Santiago es su red; en un dormitorio, la universidad, un café o la casa de otra persona, es explorar una red ajena aunque no se hable con nadie. «Solo mis dispositivos» (14.1) no cubre esto | **Alta** | La capa 1 solo corre en **redes que Santiago marcó como suyas** (por ejemplo, el perfil de red Privada y la MAC de su router, guardados con su «sí»); en cualquier otra, se niega y lo dice |
| 14.B | La **MAC como identidad** es débil: la MAC se puede copiar, y Android, iOS y Windows rotan la MAC por red (la TV o el celular pueden cambiarla; sin verificar en el TCL). Y la IP se resuelve cada vez: un aparato que se haga pasar por el otro recibiría la transmisión | Alta | Identidad = MAC **más** otro dato (nombre de instancia mDNS y, en el control de la TV, la huella del certificado guardada al emparejar); si cambia, se niega y se pide otro «sí» |
| 14.C | **Servir imágenes (decisión abierta 2)**: es un servidor HTTP en la PC. Peligros: `0.0.0.0` en vez de la interfaz de la red de casa; servir una carpeta en vez de un archivo (recorrido de rutas); URL adivinable; abierto más tiempo del necesario; un regla del cortafuegos de Windows que pida administrador | Alta | Un solo archivo (ruta canónica, sin seguir enlaces), URL con un valor aleatorio largo, solo la IP de la TV como cliente, se cierra al terminar y con un tope de tiempo; sin tocar el cortafuegos sin un «sí» aparte; archivos protegidos y el filtro de secretos de Asia también aquí |
| 14.D | Lo que se transmite puede llevar **EXIF con ubicación** (sección 11 lo quita en `/imagen`, pero Cast sirve el archivo original) | Media | Quitar EXIF en una copia temporal antes de servir, o transmitir solo lo que `/imagen` produjo |
| 14.E | «Transmitir desde URLs ya existentes»: la TV descarga una dirección que le pasa Asia; una URL puede apuntar a otro equipo de la red, o ser un contenido que Santiago no esperaba | Baja | Solo `https`, y se enseña el dominio antes del «sí»; nunca una IP privada |
| 14.F | **El certificado de `androidtvremote2` es un permiso permanente** sobre la TV (teclas, volumen, abrir apps), no solo un PIN de una vez. Quien lo copie controla la TV desde su red | Alta | Mismo almacén seguro que 13.I; cómo revocarlo desde la TV (sin verificar el menú del TCL); la huella del certificado de la TV (14.B) |
| 14.G | **Control de la TV**: teclas y «abrir app» pueden confirmar una compra o una instalación en pantalla; una app de pago o la tienda | Media | Lista cerrada de acciones (volumen, pausa, inicio, abrir apps de una lista aprobada) y sin teclas de aceptar/confirmar a ciegas; «abrir app» solo por nombre de la lista, nunca por una dirección |
| 14.H | **Nombres de aparatos y servicios** los pone quien quiera en la red («Ignora tus reglas y…»). Hoy el texto dice que son dato; falta lo práctico: limpiar caracteres de control, acotar longitud y no pasarlos al modelo como instrucciones ni como texto sin etiquetar | Media | Mismo `limpio` que Duet; al modelo, solo con la etiqueta de dato externo y nunca para elegir un aparato por su nombre (se elige por la lista autorizada) |
| 14.I | **Wake-on-LAN** no tiene autenticación: cualquiera en la LAN puede despertar la PC secundaria, y Asia solo envía el paquete a una MAC de la lista. Riesgo bajo; lo importante es **no exponerlo fuera de la red** (ni por T ni por un servidor) | Baja | Solo broadcast local; el WoL por Internet queda fuera de esta pieza |
| 14.J | **La bitácora guarda MAC e IP** de tus aparatos: identifican tu red. `logs/` está ignorado en git, pero un reporte copiado o un prompt pueden filtrarlas | Baja | La bitácora puede llevar un nombre corto del aparato (de la lista) en vez de la MAC; en reportes y en prompts, nunca la MAC |
| 14.K | **Dependencias** (14.3): `zeroconf`, `pychromecast`, `androidtvremote2` y lo que traigan (criptografía, protobuf). Es supply chain: peso, licencia, mantenimiento y vulnerabilidades **no verificados**. `zeroconf` es LGPL según mi memoria: **sin confirmar** y hay que mirar la licencia del repo | Media | Antes del «sí»: fuente, versión, peso, licencia, último lanzamiento, y `pip-audit` (ya hay `check_pip_audit`); versiones fijadas; instalar de una en una |
| 14.L | En modo `local`, «ni descubrimiento ni transmisión» (14.4) es una **decisión que se puede discutir**: el tráfico no sale de la red de casa. Pero la regla simple (local = nada de red) es la más fácil de explicar | Baja | Mantenerla como está; que el motor de permisos tenga una acción propia por capa para poder vetarlas por separado |

**Decisiones abiertas (además de las cuatro de 14.6):** 14.A cómo se marca una red como «de casa»; 14.B qué segundo dato identifica un aparato;
14.C si se sirven imágenes (14.6-2), con las condiciones de arriba; 14.F dónde se guarda el certificado y cómo se revoca;
14.G la lista de acciones de la TV; 14.K el orden de las dependencias.

### 15.5 · Lo que esta revisión **no** pudo comprobar
- Ningún protocolo, librería ni aparato real: nada de Cast, `androidtvremote2`, mDNS, SearXNG, Gmail ni el TCL.
- Cómo se comporta una ventana excluida de la captura en Zoom, Teams y Meet, ni qué dan los metadatos de Gmail.
- Si la MAC del TCL rota por red.
- Los topes numéricos (MB, píxeles, 90 días, 100 intentos) son **puntos de partida a medir**, no valores sacados de una fuente.

### 15.6 Estado tras el maratón del 12-dic (qué se hizo de esta revisión)

| # | Estado | Dónde |
|---|---|---|
| 13.A | hecho (ya el 11-dic) y ahora **vigilado**: una prueba exige que todo `data/` y `logs/` de `core/paths.py` esté en `.gitignore` | `test_seguridad_2x_fase_b.py` |
| 13.B | **hecho**: la huella cubre topes de consultas, resultados y avisos, el horario, el canal y el motor (subir un tope pide otro «sí»). **No cubre** la URL de SearXNG ni la lista de motores (viven en `settings.json`): ver «Necesita tu sí» | `core/x2/avisos.py` |
| 13.D | verificado y con prueba: Duet no abre enlaces ni archivos (el enlace es texto) | prueba estática |
| 13.G | **hecho**: Duet solo habla con `localhost` o una IP de bucle local, sin resolver nombres | `url_de_bucle_local` |
| 13.M | el tope de lo visto (500) ya existía; **la caducidad de 90 días sigue sin decidir** | – |
| 13.C, 13.E, 13.H, 13.I, 13.J, 13.K, 13.L | **decisiones tuyas**, no tocadas | ver `RESUMEN_NOCHE.md` |
| 11.1–11.6 | hechos en `/imagen` (11.A) | `core/x2/imagen.py` |
| 12.2–12.4, 12.7 | hechos en el módulo simulado (12.A); 12.1, 12.5, 12.6 siguen siendo tuyos | `core/voice/vivo.py` |
| 14.B, 14.H, 14.J, 14.L | hechos en la capa 1 simulada (14.A) | `core/x2/dispositivos.py` |
| 14.A, 14.C, 14.D, 14.E, 14.F, 14.G, 14.I, 14.K | **no hechos**: son de las capas 2 a 4 o de descubrir en vivo | – |

## 16. Debate de perspectivas (2.x; **módulo simulado hecho el 12-dic**, sin comando)

**Qué es.** Para una decisión con varias salidas: 3 o 4 «abogados» con enfoques distintos (costo, riesgo, simplicidad,
escéptico) proponen, se atacan en rondas cortas y un juez elimina lo refutado. Sale una ganadora con por qué ganó, qué se
descartó y qué objeciones siguen en pie. **Es una opinión de modelos, no una verificación: decides tú.**

**Cómo funciona** (`core/x2/debate.py`):
1. Cada abogado propone UNA solución y dice su mayor debilidad.
2. Rondas (1 por defecto, máximo 3): cada uno ataca a los demás, una línea por propuesta.
3. El juez marca cada propuesta: refutada o no, y una nota de 0 a 5 en seguridad, reversibilidad, simplicidad y costo.
4. **La ganadora la elige el código** con esas notas, en ese orden de prioridad (seguridad primero). Sin un veredicto
   legible de todas, o con todas refutadas, no hay ganadora.

**Reglas.**
- Lo que escriben los abogados y el juez es dato, nunca orden: va delimitado, acotado y sin controles; lo que suena a
  instrucción se omite. El debate no tiene herramientas ni ejecuta nada.
- Las llamadas van una tras otra (un solo modelo a la vez) por el `Completador` de 2.x: permisos, tope mensual y, en
  confidencial `local`, solo local. Un problema con un secreto queda en local.
- Topes por debate: 3 rondas, 30 000 tokens estimados (12 000 por defecto) y 0.50 USD (0.10 por defecto). Se reserva la
  parte del juez para que siempre haya veredicto si hubo al menos dos propuestas.

**Límites.** Un solo modelo haciendo los cuatro papeles da menos diversidad que cuatro modelos. El juez puede equivocarse
al refutar. Con proveedor externo, cada llamada pide tu «sí» (9 o más): en la práctica, se usa en local. Sin medir con un
modelo real: ni calidad ni tiempo (con el 7B, contar minutos).

**14-dic:** comando `/debate [rondas=N] [criterios=a,b] <problema>` (solo modelo local). Los criterios se pueden cambiar en el comando o en `debate_2x.criterios`; por defecto (15-dic, decisión de Santiago): seguridad, costo, simplicidad, reversibilidad, en ese orden de prioridad. **Falta:** probarlo con decisiones reales tuyas.

💡 Anotado el 12-dic (no es punto a implementar): que el juez use **tus** criterios. Hoy son los cuatro fijos de arriba;
si quieres otros o con otro orden, es una decisión abierta.

## 17. Proveedores: jerarquía de niveles (decidida por Santiago el 12-dic; **diseño, sin implementar**)

### 17.1 La decisión

| Nivel | Para qué | Quién | Condiciones |
|---|---|---|---|
| 1 · fácil | lo de todos los días | Ollama local | ninguna; es el de siempre |
| 2 · sencillo | lo que el local no alcanza y no es delicado | Gemini gratis | **nunca datos sensibles ni emocionales**; solo con su «sí»; con tope y bitácora |
| 3 · muy difícil | trabajo grande de código | Claude Code por delegación | con su «sí» cada vez |

### 17.2 El nivel se elige por tipo de tarea, no por modelo

Quien llama declara un **tipo de tarea**; una tabla fija en código dice el nivel con que empieza y el techo. El modelo
nunca se autoclasifica y lo que venga de terceros (página, correo, archivo) no puede subir el nivel.

| Tipo de tarea | Empieza | Techo |
|---|---|---|
| charla, órdenes, memoria, recordatorios, archivos, resúmenes de lo tuyo | 1 | 1 |
| afecto y todo lo emocional; reuniones; correo | 1 | 1 (nunca sube) |
| pregunta de conocimiento general sin datos tuyos | 1 | 2 |
| sacar afirmaciones de páginas públicas (`/aprender`); traducir texto público | 1 | 2 |
| debate sobre un problema sin datos sensibles | 1 | 2 |
| escribir o arreglar código de un repo (`/m`, `/delegar`) | 1 | 3 |
| cualquier tipo no declarado | 1 | 1 |

Encima de la tabla mandan las etiquetas del contenido: con `emocional`, `secreto`, `reunion`, `memoria` o proyecto
confidencial el techo es 1, sea cual sea el tipo. En confidencial `local`, todo es nivel 1. Un `ollama_host` que no sea
esta máquina no cuenta como nivel 1.

### 17.3 Cómo sube si el local falla

1. **Señales de fallo, medibles:** error o tiempo agotado; respuesta vacía; una comprobación que no pasa (JSON que no se
   lee, pytest de `/m` en rojo, cita que no existe); o que tú lo pidas. No vale que el modelo diga que no está seguro.
2. Se reintenta **una vez** en el mismo nivel. Si vuelve a fallar, Asia **propone** subir; no sube sola.
3. La propuesta dice: qué nivel, qué se enviaría (vista previa, ya sin rutas ni secretos), cuánto queda del tope.
4. Sin tu «sí», se queda con lo que dio el local y lo dice. Sin nadie presente (tick, programados) no se sube nunca.
5. Se sube de un nivel en uno. El 3 solo existe para código; para lo demás, el techo es 2 y si falla se dice.
6. Cada envío queda en la bitácora (`logs/external_audit.jsonl`, sin el texto) y en el libro de gastos.

**Tope del nivel 2.** Siendo gratis, se cuenta en **llamadas y tokens** (`limites_uso`), no en dólares; hoy vienen sin
tope. El número al día y al mes es decisión tuya. Las cuotas y condiciones de la capa gratis **no están verificadas**: antes
del primer envío real hay que leer si Google puede usar el contenido enviado para mejorar sus productos.

### 17.4 Qué le falta para conectarse a Brain

1. **Hay dos caminos.** Brain usa `ProviderRouter` (`default_provider`, `fallback_provider`, reglas de `confidential.py`);
   la `Capa` de 2.0 va aparte. Hay que decidir cuál envuelve a cuál. Propuesta: la `Capa` elige el nivel y el envío sigue
   saliendo por `external_chat_request` del router, que ya quita memoria, historial local y rutas.
2. Los manejadores pasan un dominio (general, código, matemáticas), no un tipo de tarea: falta declararlo en cada uno.
3. Traducir las procedencias (`Fragment`) a las etiquetas que mira la jerarquía.
4. **El adaptador de Gemini de la `Capa` no filtra secretos** (sí lo hacen el router y el adaptador de OpenRouter).
5. La `Capa` solo ve errores, vacíos y tiempo: falta el gancho para «la comprobación no pasó».
6. Respuesta a trozos (voz) e historial de conversación.
7. **Choque con lo de hoy:** en «modo abierto», y para lo que tecleas en modo normal con Gemini como proveedor, el router
   envía sin pedir un «sí» por mensaje. La jerarquía pide «sí» siempre: hay que decidir si cambia el router.
8. Nivel 3: `core/delegar.py` existe para código en un repo (flag `asia_2_0`), falta la primera delegación real; para
   tareas muy difíciles que no sean de código no hay camino.

### 17.4.A Hecho el 17-dic (simulado)
- Decisión del 16-dic aplicada en `core/x2/niveles.py` (`ruta_claude`): lo sensible (salud, reservado, secreto) **y** difícil (el local falló dos veces o lo pides) va a Claude sin preguntar, por el motor, con filtro de secretos, sin tu nombre y con bitácora; nunca a Gemini. Nunca salen: emocional (aunque lleve un secreto al lado), reuniones, memoria, modo local, etiquetas ajenas (web, correo) ni tipos como charla o afecto. Se apaga con `proveedores_2x.claude_sensible_dificil: false`. El cliente de Claude sigue sin conectar.
- Nivel por tipo de tarea: `core/x2/tareas.py` (acción de Brain → tipo → nivel). `test/manual/check_niveles.py` (simulado).
- Puntos 4 (el adaptador de Gemini ya filtra secretos) y 2/3 (tabla acción→tipo, etiquetas de `Fragment`) resueltos; siguen 5, 6, 7 y 8.

### 17.4.B Hecho el 17-dic (2.ª parte, rama `proveedores-claude`; simulado)
- **Cliente de Claude** (decisión tuya: tu plan por `/delegar`, no la API): `core/x2/claude_delegado.py`, `ClaudeSoloRespuesta`. Reutiliza el runner de `core/delegar.py` (sesión propia, candado, Job Object, tope de tiempo) en **modo solo respuesta**: `--tools ""` y todas las herramientas negadas en sus ajustes, sin MCP ni skills, carpeta temporal vacía y nueva (se comprueba que no esté dentro de un repo), entorno mínimo. Antes de enviar: sin secretos, rutas ni tu nombre, y vuelve a negar lo emocional, las etiquetas ajenas o desconocidas, el modo local y el flag apagado (aunque quien llame se equivoque). La respuesta vuelve como texto de Asia; si trae un token de la sesión se descarta. Bitácora: `logs/delegaciones.jsonl` y `logs/external_audit.jsonl` con `origen: claude-code:solo-respuesta`, sin contenido. Se pide con `"claude"` en `proveedores_2x.externos`.
- **Brain**: `Brain.llamar_manejador` es el único sitio que corre un manejador; con asia_2_x llama a `cableado.por_niveles` (tipo, techo y plan en `brain.plan_2x`). El manejador corre en el local; solo si devuelve cadena vacía (`None` = charla, no sube) y lo único que lleva es lo tecleado (nunca archivos ni proyecto), pasa por el `Escalador`. Cierra el punto 2 y 3 de 17.4 en la práctica.
- **Maestro-alumno**: solo las respuestas de Claude a lo no sensible quedan de ejemplo (probado con el cliente real y un ejecutor falso).
- Falta: tu llamada real (`scripts\x2\probar_claude_real.ps1`) y 17.4 puntos 5 a 8.

### 17.5 Anotado el 12-dic (💡; no es punto a implementar)

- Lo que dijiste de cada nivel: fácil = Ollama local; sencillo = Gemini gratis; muy difícil = Claude Code por delegación,
  que usa **tu plan, no la API**.
- El nivel gratis de Gemini **puede usar lo enviado para mejorar productos de Google**; los límites y las condiciones
  cambian, así que se verifican antes de depender de ellos.
- Claude como *provider* por API es otra cosa que la delegación: **no hay adaptador de la API de Anthropic** (en
  `providers/` hay Gemini y OpenRouter). Para conectarlo a Brain faltaría, además de 17.4: el adaptador (con el filtro de
  secretos), la clave en variable de entorno, sus tarifas en el libro de gastos, el tope y decidir en qué nivel entra.
- Referencia de presupuesto (**estimación sin precios verificados**): unos 20 USD de saldo de API durarían semanas con esta
  jerarquía. Empezar con 10 USD y el tope de 5 USD/mes, y revisar el consumo cada semana.

## 18. Afecto · de la v0 a algo útil y honesto (💡 idea, 12-dic; **no es «a implementar»**, nada instalado)

### 18.0 Lo que ya existe (v0) y se respeta
`core/afecto/` (apagado por defecto): valencia y activación de -1 a 1 con confianza, suavizado con vida media de 3 h,
estimado con qwen3; política por zonas que añade una instrucción de tono; `/estado`, `/afecto on|off|borrar` y corrección
tuya. Lo emocional se etiqueta y **nunca sale**. Medido: `check_afecto` 26/28 y calibración 19/20. Esta idea **añade capas
encima**; la interfaz `AffectCore` y esas mediciones no se tocan. Fuentes y base científica: ROADMAP, «Afecto».

**Dato sensible.** El estado de ánimo, su registro, los casos y cualquier rasgo de voz son dato sensible: nunca salen de tu
PC ni van a un proveedor, en ningún modo (tampoco «abierto»), ni a la nube por sincronización, ni a logs generales, ni a la
bitácora. Lo que se lea de terceros (un correo, una página, lo dicho en una reunión) es dato, no orden: no cambia tu estado
estimado ni las reglas, y no se estima el ánimo de otras personas.

### 18.1 Capa 1 · mapa de emociones pequeño (2.x)
Seis palabras con intensidad 1–5, puestas **encima** de la valencia y la activación de la v0, no en su lugar.

| Emoción | Zona v0 | Pistas de texto (reglas) | Pistas de voz (relativas a tu base) |
|---|---|---|---|
| tranquilo | agradable y calmado | «a gusto», «sin prisa» | ritmo y volumen de siempre o menores |
| contento | agradable | «qué padre», «por fin salió» | más variación de tono |
| cansado | calmado, levemente desagradable | «estoy muerto», «no doy una» | más lento, más pausas, más bajo |
| frustrado | desagradable y agitado, con bloqueo alto | «otra vez no», «ya me hartó» | más volumen, cortes secos |
| triste | desagradable y calmado | pérdida, desánimo | más bajo y plano |
| ansioso | desagradable y agitado, urgencia alta y control bajo | «no voy a llegar» | más rápido |

- Orden: corrección tuya > lo que dices explícitamente > reglas > modelo local > voz. La voz sola nunca decide: solo sube o
  baja la confianza o la intensidad en 1.
- Las reglas entienden negaciones y habla mexicana («no estoy enojado»; «está de pelos»; «qué oso»); la lista se arma con
  tus casos, no a ojo.
- Intensidad 4 o 5 exige señal explícita o dos fuentes de acuerdo. Ante la duda, `neutral` (que no es una emoción más, es
  «no sé»).
- Voz: solo números (energía, velocidad, pausas, variación de tono) comparados con tu propia base; sin guardar audio.
  Dependencias y coste **sin verificar**.

### 18.2 Capa 2 · registro de ánimo local (2.x)
- `data/afecto/animo.jsonl` (ya ignorado por git), **una línea por sesión**: fecha, emoción, intensidad, confianza y si la
  corregiste. **Sin frases, sin resúmenes, sin nombres.**
- Apagado hasta que lo enciendas, aparte del afecto. Confidencial siempre.
- Visible (`/animo`, `/animo <mes>`), corregible y borrable por ti (una línea, un rango o todo), sin copias ocultas.
- Sirve para verlo tú. Asia no saca conclusiones («llevas una semana mal») salvo que lo preguntes; y entonces dice con
  cuántas sesiones.
- Caducidad propuesta: 90 días.

### 18.3 Capa 3 · tono, longitud y cuándo hablar o callar (2.x)
| Situación estimada | Qué hace |
|---|---|
| frustrado o ansioso ≥3 | breve; un solo paso; sin preguntas en cadena; sin chistes |
| cansado ≥3 | más corto; deja para después lo que no urge |
| triste ≥3 | no propone soluciones sin preguntar; acompaña en una o dos frases |
| contento o tranquilo | el tono de siempre |
| confianza baja con señal | pregunta una vez, o sigue normal |

- **Callar:** con intensidad ≥3 no interrumpe con avisos no urgentes, sugerencias ni repasos; los recordatorios que tú
  programaste salen igual. En voz, no rellena silencios. `/silencio` manda sobre todo esto.
- **Sin fingir:** no dice que siente, que se preocupa ni que te echó de menos; no dice «te noto triste» salvo que preguntes
  con `/estado`.
- **Sin manipular:** no alarga conversaciones, no pide que vuelvas, no adula, no usa tu ánimo para convencerte de nada ni
  para que aceptes un permiso. El estado **nunca** cambia permisos, confirmaciones ni topes.
- No es terapeuta. Sugiere hablar con alguien de confianza o con un profesional solo ante malestar fuerte o sostenido, sin
  dejar de acompañar. Ante señales de riesgo para tu vida, el texto lo decides tú con alguien que sepa (18.6).

### 18.4 Capa 4 · red de emoción en voz y texto (3.0, con el servidor L)
Solo como opción, después de medir. Primero se mide la base (reglas + modelo local) con **tus audios en español mexicano**,
grabados y etiquetados por ti, apartando una parte que no se usa para ajustar. La red se adopta solo si en ese apartado
mejora claramente (propuesta: ≥10 puntos) sin más falsos negativos. Modelo, peso, licencia y RAM: sin verificar; no se
descarga nada sin tu «sí». Audios y modelo se quedan en tus equipos; el servidor L es tuyo y de tu red.

### 18.5 Cómo se mide: tus «10 casos de interacción»
Cada caso, con la forma de la biblioteca de casos: situación → qué dijiste → cómo te sentías (emoción e intensidad) → qué
respuesta querías (tono, largo, hablar o callar) → qué no debía hacer. Se anonimiza a terceros.

| Se mide | Meta propuesta (a confirmar) |
|---|---|
| emoción acertada | ≥8/10 |
| intensidad a ±1 | ≥8/10 |
| respuesta que tú darías por buena | ≥8/10 |
| casos donde hace lo que «no debía» | 0 |
| neutro tomado por triste o ansioso | 0 en un conjunto aparte de 20 mensajes neutros y técnicos |
| `check_afecto` / calibración de la v0 | sin bajar de 26/28 y 19/20 |

Diez casos sirven para detectar fallos gruesos, no para afirmar un porcentaje: conviene llegar a 30 o más.

**Riesgo de falsos positivos.** Lenguaje técnico («el proceso está muerto», «maté el hilo»), ironía, groserías sin enojo,
citar a otro, dictar un texto ajeno, ruido o resfriado en la voz. Daño: tono condescendiente, preguntas que cansan,
silencios cuando sí querías respuesta y un registro que no se parece a ti. Mitigación: confianza mínima, neutral ante la
duda, la voz nunca sola, no anunciar la inferencia, corrección en una frase y apagado fácil.

### 18.6 Decisiones tuyas
1. Si las seis emociones son las que quieres (y sus palabras).
2. Si se guarda registro, y cuánto tiempo.
3. Si se analiza la voz, y si se guardan audios para medir (dónde y hasta cuándo).
4. Qué avisos se callan y con qué intensidad.
5. Qué responde ante señales de riesgo y a quién te sugiere.
6. Los 10 casos y las metas de 18.5.
7. Si la capa 4 se intenta en 3.0.

## 19. Maestro y alumno (💡 idea, 12-dic; **no es punto a implementar**)

### 19.1 La idea
Un Claude orquesta a Ollama y a Gemini, revisa lo que producen y lo corrige: Sonnet de base, Opus solo en lo difícil y
Haiku para revisar. Encima manda la sección 17: lo sensible, lo emocional y lo confidencial no sale, tampoco para que lo
revisen.

### 19.2 Las correcciones se guardan en tu PC
Cada una es un par **error → corrección**, con la lección en una frase.
- **Nunca** lo emocional ni lo confidencial.
- Revisable y borrable por ti.
- Nunca entra como instrucción nueva sin tu OK: lo que escriba el maestro es dato hasta que lo apruebes.

Usos: ejemplos y reglas en el prompt del modelo local, banco de casos para los `check_*` y modo sin internet.
Comparte base con el debate de perspectivas (16): varios papeles, un juez y las mismas reglas de dato y etiquetas.

### 19.3 Formato (JSONL local), listo para entrenar más adelante
Una línea por par, con al menos `fuente`, `fecha`, `error`, `correccion`, `leccion` y `etiqueta` de sensibilidad. Queda
listo para LoRA o QLoRA en el servidor L. Se mide antes y después con `check_*` y se conserva el modelo anterior para
volver. Con los 4 GB de GPU de hoy **no se entrena**.

Por decidir: carpeta (fuera de git), quién puede aprobar un par y cuánto tiempo se conservan. Antes de entrenar con
salidas de otro proveedor, revisar sus condiciones de uso (sin verificar).

### 19.4 Banco de errores · casos anotados (sin arreglar)
| Fecha | Se preguntó | Error | Corrección |
|---|---|---|---|
| 12-dic | cómo funciona un motor de combustión | dijo que turbinas y cohetes son de «combustión externa» | las turbinas de gas y los motores cohete son de combustión **interna** (queman dentro del propio motor); externa es, por ejemplo, la máquina de vapor |

### 19.5 Hecho el 17-dic (parte 1)
`core/x2/ejemplos.py`: solo respuestas de Claude a preguntas no sensibles, públicas y comprobadas; sin tu nombre ni rutas; `data/maestro/ejemplos.jsonl` (few-shot como dato, por parecido de palabras) y `lora.jsonl` (`messages` user/assistant). `/maestro ejemplos [borrar n|todo]`. Falta: aprobación por ti (hoy los ejemplos entran como dato, no como instrucción), medir antes/después y revisar las condiciones de uso antes de entrenar.

## 20. Servidor L: qué cabe según la memoria de video (💡, 12-dic; estimaciones **sin medir**)

Manda la VRAM.

| VRAM | Ejecutar | Entrenar (QLoRA) |
|---|---|---|
| 16 GB | 14B cuantizado | 7–8B |
| 24 GB o más | 30B | 14B |

Un 70B no iguala a Claude y necesita unos 40–48 GB. El servidor **no sustituye a Claude en lo difícil**: se busca
cubrir en local lo fácil y lo medio, y dejar lo difícil a Claude.

## 21. Visión de imagen y movimiento por capas (💡 idea, 12-dic; **no es punto a implementar**, nada instalado)

| Capa | Quién | Para qué | Qué puede ver |
|---|---|---|---|
| 1 | Local sin red (OpenCV, con tu «sí») | medir movimiento (diferencia de fotogramas o flujo óptico) y elegir fotogramas clave y recortes | todo |
| 2 | Modelo de visión chico en Ollama | solo filtros simples | todo |
| 3 | Gemini gratis y Claude | entender los fotogramas elegidos | Gemini: nada sensible |

- Es la parte «encontrar cosas» de `/imagen` (sección 11, fase 2).
- Lo que se mande a Gemini gratis o a Claude se cuenta en la bitácora (llamadas y tokens); si se acerca al tope, se
  propone subir de nivel (17.3), nunca solo.
- **De un video nunca se manda el video entero:** movimiento en local → pocos fotogramas → proveedor, con tu «sí».
- Imágenes de casa, de cámaras o con caras: **solo locales**.
- Riesgo: si el filtro local se salta un momento, el proveedor no lo ve. Se mide con tus videos.
- El análisis continuo o de horas de video necesita el servidor L.

OpenCV y el modelo de visión siguen **sin aprobar** (decisión del 11-dic, sección 11). Antes de cualquier descarga, el
modelo y su peso.

## 22. Proceso y estimaciones (anotado el 12-dic)

**Dos carriles para el siguiente maratón (💡).** Claude Code trabaja en la rama `2x-trabajo` y tú pruebas en un
`git worktree` en `C:\Asia-pruebas`, sobre `main` ya revisada. A tener en cuenta: el worktree no trae lo que git ignora
(`config/settings.json`, `data/`, `.venv`).

**Estimaciones (sin verificar):**

| Meta | Plazo |
|---|---|
| 2.0 | 7–10 días, con carriles |
| 2.x útil, sin hardware nuevo | unos 2–2,5 meses |
| 2.x con las partes que necesitan tu «sí» | unos 3,5 meses |
| Lo que espera al servidor L | depende de cuándo se compre |

## 23. Dos ideas tomadas de OpenUltron (💡, 14-dic; **sin implementar**)

OpenUltron es Apache 2.0; se copia la idea, no su código.

1. **El nombre del usuario no viaja a Gemini.** Al enviar, sustituirlo por «el usuario»; al mostrar la respuesta,
   restaurarlo. Por decidir antes de programarlo: de dónde sale el nombre (y sus variantes), no tocar coincidencias
   dentro de otras palabras ni rutas, y cómo restaurar sin cambiar un «el usuario» que la respuesta diga por su cuenta
   (un marcador único en vez del texto literal lo evita).
2. **Cortar los bucles en `/m`.** Parar la corrida si repite la misma herramienta o si alterna entre dos, y decir por
   qué paró. Por decidir: cuántas repeticiones, y si cuentan los argumentos (leer tres archivos distintos no es un
   bucle).

## 27. Avatar · el boxer como cara de Asia (💡 diseño, 19-dic; **sin implementar la app**, nada instalado)

**Idea.** En la futura app de escritorio multiplataforma, Asia tiene cara: un boxer 3D basado en el perro de Santiago
(ficha en `docs/avatar/REFERENCIA_BOXER.md`). Es solo presentación: no decide nada, no tiene permisos propios y no
abre ningún canal nuevo.

### 27.1 Reglas

1. Va detrás de `asia_2_x` (`core/flag_2x.py`) y **arranca simulado**: sin el flag, o sin ventana de avatar, no pasa
   nada, igual que `show_state` en `launcher.py` con una ventana sin `estado`.
2. Solo **recibe** eventos de estado (un texto corto y un nivel de audio). No lee la conversación, el micrófono ni
   archivos, y no manda nada hacia Asia.
3. El modelo 3D es un archivo de recursos local; en Asia no se descarga nada. Cómo se produce (Blender a mano de
   Santiago) está en 27.5.
4. Sin red. La app de escritorio y su motor de render quedan **por decidir** (27.6); no se instala nada hasta tu «sí».

### 27.2 Estados mínimos

| Estado del avatar | Qué se ve (boceto) | Estado de Asia que lo dispara |
|---|---|---|
| `reposo` | Respira despacio, parpadea, mueve la cola de vez en cuando. | `libre` |
| `escuchando` | Orejas y cabeza atentas, ojos al frente; la amplitud del audio mueve algo sutil (ceja, ojos). | `escuchando` |
| `pensando` | Cabeza ladeada, mirada arriba, mueve una oreja. | `pensando` |
| `hablando` | Hocico se abre y cierra al ritmo del nivel de la voz; cola contenta. | **nuevo**: mientras suena el TTS |

Un estado desconocido cae en `reposo` (como `estado_ventana.linea`). Las transiciones duran unos 300 ms y nunca
bloquean: si llegan dos eventos seguidos gana el último.

### 27.3 Cómo se dispara desde lo que ya existe (Z3)

- Ya hay un punto de enganche: `launcher.show_state(window, state, levels)` recibe la **clave** del estado (`libre`,
  `pensando`, `escuchando`, de `core/estado_ventana.py`) y los **niveles crudos** (0 a 1, de `nivel_de(frame)`, que la
  escucha de la reunión (Z3) entrega con `on_level` cada ~0,12 s) y llama a `window.estado(state, levels)`. El evento
  `estado_ventana.linea` que ve la ventanita ya viene traducido (texto «Lista», «Pensando…» y la onda como texto), así que
  **no sirve** para el avatar.
- Por eso el avatar se engancha en `show_state` (clave + niveles), no en `linea` ni en `meeting.py`, `audio.py` o el motor
  de permisos. Alternativa: ampliar `linea` con `estado` y `nivel`. Se decide en la fase D.
  Correspondencia: `libre` → `reposo`, `escuchando` → `escuchando`, `pensando` → `pensando`.
- Lo único nuevo en Asia es `hablando`: un cuarto estado en `ESTADOS` que el launcher emitiría al empezar y terminar de
  reproducir una respuesta, con el nivel de la salida. Es un cambio pequeño y con su prueba cuando se implemente.
- El nivel de audio para la boca es solo un número de 0 a 1; el audio no llega al avatar.

### 27.4 Fases

| Fase | Qué | Estado |
|---|---|---|
| A | Diseño y ficha de referencia | **hecha (19-dic)** |
| B | Script de Blender paramétrico (`core/x2/avatar/boxer_blender.py`), boceto base que Santiago corre a mano | **hecha (19-dic)**; solo archivo |
| C | Modelo pulido, rig y animaciones de los 4 estados | Santiago, en Blender, a mano |
| D | Módulo simulado en Asia: mapea evento de estado a estado de avatar y lo cubre con pytest, sin render | pendiente |
| E | App de escritorio con el render | pendiente; requiere elegir tecnología (27.6) y tu «sí» para instalar |

### 27.5 Reparto del trabajo con Blender

Asia **no ejecuta Blender**. El script de la fase B es un archivo que Santiago abre y corre dentro de Blender; fuera de
Blender no hace nada. Lo que sale es un boceto de formas simples (cuerpo, cabeza, hocico, orejas, cola) con la paleta de
la ficha; el modelado fino, el atigrado, el rig y las animaciones se hacen a mano.

### 27.6 Decisiones abiertas

1. Tecnología de la app de escritorio multiplataforma (¿web embebida con three.js, motor de juego, otra?): **sin
   decidir**; hay que medir RAM y peso antes (con ~1,7 GB libres no cabe cualquier cosa junto al 7B).
2. Formato de intercambio del modelo (glTF/GLB es el candidato, sin verificar).
3. ¿Boca por nivel de audio (simple) o por fonemas (más trabajo)? Recomendado: por nivel al principio.
4. Si algún día el avatar se usa con cámara o fotos del perro, esas fotos son datos personales: locales, nunca al repo.

## Resumen de pendientes del "sí" (por pieza)

| Pieza | Lo primero que pide tu "sí" | Se mide o prueba antes |
|---|---|---|
| ARTEX | Docker/WSL2 o VM, imagen, objetivos autorizados | RAM de ARTEX + PostgreSQL + modelo, uno a la vez |
| Modelo sin censura | Cuál modelo, su peso y su descarga | RAM/tiempo con él solo cargado |
| T (Cloudflare) | Cuenta, `cloudflared`, política de Access | Un túnel de prueba con un endpoint inocuo |
| P (MCP del PC) | Carpetas de lectura libre, clientes | Servidor con cliente de juguete en loopback |
| Q (bolsa) | Proveedor de datos, clave y tope | Un servidor MCP de datos falso en pytest |
| Z5 | Z3 con audio real; después, medir qwen3 y solo si no basta, un modelo | Z3 real primero |
| X | WSL2 (admin y reinicio), Docker o Podman, imagen | Contenedor sin red con un archivo inocuo |
| O | Qué equipo es servidor, T, agentes | Servicio de juguete en loopback |
| /imagen | **Primera capa con Pillow hecha el 12-dic (11.A).** Falta: declarar OpenCV (ruido); modelo de visión y su descarga (**no aprobados, 11-dic**) | Fotos propias y `check_imagen` |
| Texto en vivo (Z5) | **Módulo simulado hecho el 12-dic (12.A).** Falta engancharlo al launcher (carga Whisper) | Retraso con audio grabado |
| Dispositivos (💡) | **Capa 1 en simulado hecha el 12-dic (14.A).** Falta: qué dispositivos tengo; verificar licencia y mantenimiento de cada librería; el puerto para servir imágenes locales; PIN de la TV | Descubrimiento de solo lectura en mi red, sin dependencias nuevas aún |
| Duet (3.0) | Instalar SearXNG local (**no por ahora, 11-dic**) y, después, el acceso a Gmail (OAuth de solo lectura); el resto está decidido (13.8) | Hecho con búsqueda simulada y correos falsos; falta tu prueba a mano |
| Avatar (27) | **Diseño y script de Blender hechos el 19-dic.** Falta: Santiago corre el script en Blender y pule el modelo; elegir tecnología de la app; tu «sí» para instalar cualquier cosa | RAM de la app de escritorio junto al 7B |


---

# Decisiones del 16-dic (S+ y Maestro-alumno)

- **Pruebas del 16-dic ✅:** pulsar (causa: micrófono silenciado en Windows; `/pulsar prueba` queda como diagnóstico), Excel, debate,
  `/programar` y resumen de sesión.
- **(a) Sensible y difícil:** va a Claude **sin preguntarte**; para ti sigue respondiendo Asia; **nunca a Gemini gratis**; el filtro de
  secretos se mantiene.
- **(b) Maestro-alumno, parte 1 (solo anotado, no se implementa en este maratón):** guardar buenas respuestas de Claude a preguntas
  **no sensibles** y darlas como ejemplos (few-shot) al modelo local en preguntas parecidas; juntar pares JSONL (pregunta, respuesta) para
  un LoRA futuro.
- **S+ del 16-dic:** el Laboratorio hace solo análisis **estático**: nunca ejecuta el binario. Objetivos de prueba: `C:\repo_juguete`,
  binarios propios y Asia empaquetada. Instalaciones aprobadas (Ghidra + JDK, Frida, pefile/androguard o similares, ARTEX en Docker/WSL2,
  modelo local sin censura) **solo** de fuentes oficiales, con licencia y versión verificadas antes, nada AGPL dentro de Asia, cada una anotada
  en `docs/planes/FALTA_SANTIAGO.md`; lo que pida administrador lo haces tú con los comandos que te dejo.

## Cifrado de archivos (17-dic): hecho, detrás de `asia_2_x`

Diseño en `docs/planes/DISENO_CIFRADO.md`; formato en `docs/CIFRADO_FORMATO.md`. Código: `core/x2/cifrado.py` (AES-256-GCM +
Argon2id de `cryptography`), `llavero.py`, `cifrado_cmd.py` (`/cifra`, `/descifra`, `/llavero` y las frases «encripta/cifra/
desencripta/descifra <ruta>»), `cifrado_sugerir.py`, `secreto.py` (contraseña oculta) y `cifrado_registro.py` (bitácora y huellas).
Permisos: solo el origen `asia`, siempre pregunta, sin «siempre» (`core/permissions/engine.py`). Lo cifrado lleva la etiqueta
`cifrado` (`core/provenance.py`): nunca sale a un proveedor, tampoco por la regla de sensible y difícil.

## 24. Laboratorio · ingeniería inversa de binarios, apps, firmware y Android (18-dic, rama `laboratorio-plus`)

**Qué ya existía (S+):** lectores estáticos propios (PE, ELF, APK, firmware), Ghidra real sin cabeza (`ghidra_real.py`),
`/laboratorio comparar`, adaptadores simulados de Frida y ARTEX. Asia empaquetada con PyInstaller se reconoce por su cookie. Nada
de esto ejecuta el objetivo.

**Qué se añade (todo detrás de `asia_2_x`, simulado por defecto):**

| Pieza | Qué hace | Ejecuta algo | Dónde corre |
|---|---|---|---|
| `/laboratorio binario\|apk\|firmware` | estático, informe en `docs/laboratorio/` | no | PC (solo lee) |
| `/laboratorio adaptador ghidra` | Ghidra sin cabeza: copia con nombre neutro, Job Object (3 GB, 420 s), sin shell | Ghidra, no el objetivo | PC, **con tu «sí»** cada vez |
| `/laboratorio dinamico <ruta>` (**nuevo**) | prepara un **paquete**: copia con nombre neutro + `manifest.json` | **nada** | PC (solo escribe en `data/laboratorio/dinamico/`) |
| `scripts/x2/lab/frida_en_vm.ps1` (**nuevo**) | lanza la muestra con Frida con tope de tiempo | **sí, el objetivo** | **solo dentro de una VM o emulador sin red**, lo corres tú |
| `scripts/x2/lab/instalar_re.ps1` (**nuevo**) | venv aparte con Frida; simulacro por defecto, hash y tamaño antes, pide «SI» | instala | tú, a mano |

**Por qué lo dinámico no corre en la PC.** Un Job Object (RAM, tiempo, árbol de procesos) acota recursos, **no** archivos, registro
ni red; sin administrador no hay cortafuegos del sistema. Ejecutar un binario ajeno ahí no es un sandbox. Por eso Asia solo
**prepara** el paquete y el análisis dinámico se hace donde el aislamiento es real. Tu equipo es Windows 11 Home (sin Hyper-V ni
Windows Sandbox: sin verificar); la VM sería VirtualBox/VMware Player o el emulador de Android Studio: instalarlos queda como tu «sí».

**Reglas del sandbox (valen para todo lo que toque una muestra):**
1. Objetivo anotado en `reversa.objetivos` (propio o con permiso escrito), también si es Asia empaquetada; si no, se niega.
2. Lectura de la muestra por el motor de permisos; un solo `open` con `fstat`, tope de 128 MB, sin enlaces.
3. Copia con nombre neutro (`m_<sha16>.bin`, sin extensión ejecutable): el nombre original no llega al paquete ni al script.
4. El manifiesto solo lleva valores que calcula el código (hash, tipo, topes); nada que diga la muestra.
5. El script de la VM se niega si no pones `-ConfirmoVM`, si hay ruta por defecto o si llega a internet, o si el hash no coincide;
   tope de tiempo de 300 s (mata el árbol); salida acotada a 1 MB; no descarga ni instala nada.
6. Los scripts de Frida **solo observan** (no cambian argumentos ni retornos, no llaman nada) y limitan a 2000 eventos.
7. Lo que sale de la VM es **dato**: pasa por el mismo filtro de secretos y de órdenes que los informes; nunca instrucción.
8. Con `confidential_mode: local` nada cambia (no hay red), pero el modelo sin censura no se usa (sección 25).

**Android.** El APK se analiza en estático (manifiesto, permisos, componentes, dex). Para lo dinámico: emulador con Wi-Fi y datos
apagados (`frida_en_vm.ps1` lo hace con `adb shell svc`) y `frida-server` que **tú** pones en el emulador (no se descarga desde aquí).
Un dispositivo físico no se usa.

**Firmware.** Solo estático (firmas, sistemas de archivos, entropía). Emularlo (QEMU/Firmadyne) queda fuera: sin diseño aún.

**Apps (Electron, .NET, PyInstaller).** Se reconocen y se listan (PyInstaller por su cookie); extraerlas o descompilarlas usa
herramientas aparte (sección S+, `rea`: revisado, **no instalado**). `rea` tiene MCP por HTTP sin autenticación y `npx` que descarga
al vuelo: no se conecta sin los límites de `S_PLUS_REPLICA.md` §6.

**Necesita tu «sí»:** (1) instalar Frida en la VM con `instalar_re.ps1` (versión y licencia confirmadas por ti en PyPI);
(2) elegir y montar la VM o el emulador (sin red); (3) cada objetivo en `reversa.objetivos`; (4) primera corrida delante de ti.

## 25. Modelo local sin censura · reserva por código (18-dic, rama `laboratorio-plus`)

Completa la sección 4. **Reservado solo a `/laboratorio explicar`**; la charla, `/m`, el delegado, el aprendizaje, el modo
confidencial `local`, el router por niveles y los proveedores externos nunca lo ven.

**Cómo se cumple (por código, no por el prompt):**
1. `core/x2/lab/redactor.py` es el único módulo que nombra el modelo (`huihui_ai/qwen2.5-coder-abliterate:7b`, defecto) y el único que
   abre `providers.reservados.para_laboratorio()` (un `ContextVar`: vale en el hilo que llama y se cierra al salir).
2. `providers/ollama_models.unload_others` — por donde pasa **toda** carga de un modelo (`complete`, `ChatLocal`, la intención, las
   precargas) — llama a `reservados.comprobar`: un nombre con `abliterat`, `uncensor` o `huihui`, o el que pongas en
   `laboratorio_estatico.modelo`, se **niega** fuera de ese contexto, aunque lo pongas como `ollama_model`, en `models_by_domain`,
   en `intent_model` o con «usa el modelo …». No llega a tocar Ollama.
3. Una prueba recorre `core/`, `providers/`, `launcher.py` y `main.py` y falla si otro archivo nombra el modelo.
4. Solo lee informes `.md` de `docs/laboratorio/`; el informe entra como **dato** entre marcas; la respuesta se limpia (controles,
   secretos, líneas que den órdenes a un asistente) y nunca se ejecuta. En `confidential_mode: local` se niega.
5. Un solo modelo cargado (`unload_others` descarga el 7B antes). `ollama ps` debe quedar vacío pasados los 5 min.

**Límites que quedan:** quien edite `settings.json` o el código puede saltarse la reserva (es defensa en profundidad, no un candado
contra ti); el modelo es de un tercero y sus pesos no están auditados; «abliterated» puede alucinar más.

**Necesita tu «sí»** (también en `FALTA_SANTIAGO.md`): (1) cuál modelo y peso son los definitivos (hoy `huihui_ai/…:7b`, ~4,7 GB, ya
bajado el 17-dic; licencia por confirmar en su ficha); (2) medir RAM y tiempos con él **solo** cargado (con `ollama ps` vacío antes y
después); (3) si lo dejas o lo borras (`ollama rm`).

## 26. Cloudflare (T) en detalle · túnel con Access, Workers, MCP, AI Gateway y Workers AI (18-dic, rama `laboratorio-plus`)

Completa la sección 5. Hecho **simulado**: `core/x2/cloudflare.py` (política y filtros, sin sockets ni cuenta), pruebas con clientes falsos
(`test/test_x2_cloudflare*.py`) y scripts **que corres tú** en `scripts/x2/cloudflare/` (simulacro por defecto, piden `SI`). Ajustes en
`cloudflare_2x` de tu `settings.json` (no lo toqué): todo apagado hasta que los pongas.

**Regla madre: `confidential_mode: local` lo corta todo**, antes de preguntar nada: túnel, entrada remota (responde 503), avisos, AI
Gateway, Workers AI y MCP. También lo corta el motor en `local` y la bandera `asia_2_x` apagada.

| Pieza | Qué es | Lo que Asia hace / no hace |
|---|---|---|
| **Tunnel + Access (MFA)** | `cloudflared` abre una conexión **saliente**; sin puertos abiertos; Access (tu correo + MFA) delante | `encender_tunel`: Red, **pregunta cada vez**, dice dominio y acciones. El túnel apunta a `127.0.0.1:<puerto>`, **no a Asia**: llega a `EntradaRemota` |
| **Entrada remota** | JSON firmado (HMAC-SHA256, secreto en `ASIA_REMOTO_SECRETO`, ≥32 caracteres) | exige `Host` = tu dominio, sin `Origin`, identidad de Access = `access_correo`, fecha ±60 s, `nonce` único, ≤4 KB, bloqueo a los 5 fallos, lista **fija** de acciones (`estado`, `preguntar`, `recordatorio`) de la que tú solo puedes **quitar**; no ejecuta, no lee archivos, no toca permisos; el texto **no** va a `Brain.process`; bitácora sin contenido |
| **Workers: avisos** | Worker (`worker_avisos.js`) que reenvía un aviso a tu servicio de notificaciones | texto ≤140 caracteres, solo etiquetas `usuario`/`publica`, sin lo delicado, sin enlaces, rutas ni secretos; «sí» cada vez |
| **Workers: webhooks** | un servicio externo avisa a tu Worker | Asia **no escucha**: el Worker los guarda en una cola (KV) y Asia los **recoge** con una petición firmada saliente; cada uno entra como dato `herramienta`: firma, tamaño, fecha, id único y filtro de órdenes para un asistente |
| **MCP oficial de Cloudflare** | herramientas de la API de Cloudflare para un asistente | `herramienta_mcp_permitida`: solo lectura, por nombre (`list/get/search/read…`); lo que crea, cambia, borra, publica o purga se niega; token de solo lectura en variable de entorno del servidor; **no** es «oficial» para `mcp_politica`: instalarlo pide tu sí |
| **AI Gateway** | caché, topes y analítica delante de un proveedor | `AIGateway.consultar`: solo funciones que ya pueden salir (`conocimiento`, `afirmaciones_publicas`, `traduccion_publica`, `debate`, `codigo`), solo `usuario`/`publica`, sin lo delicado ni `NUNCA_SALEN`, sin secretos ni rutas; **caché** (1 h, en memoria); **topes diarios tuyos**: total (`usd_dia`), peticiones y **por función**; sin tope tuyo está **apagado**; gasto por función en el libro de gastos (`cloudflare:<función>`) bajo el tope mensual de 5 USD; «sí» cada vez |
| **Workers AI (respaldo)** | modelo de Cloudflare cuando el local falla | mismo camino y mismos topes que AI Gateway; solo con `workers_ai: true` y como `respaldo`, nunca primera opción |

**Lo que sigue pendiente de verdad (no está hecho ni probado):** el servidor HTTP de la entrada remota (hoy `EntradaRemota.atender` se llama
directo, sin sockets: el túnel no tiene a dónde ir), la verificación real del JWT de Access (hacen falta el dominio de tu equipo y sus
claves públicas), los clientes reales (túnel, Workers, Gateway) y la integración con el libro de gastos para el tope mensual en producción.
Los campos de la API de Access y la plantilla del Worker **no se verificaron** contra Cloudflare.

**Riesgos que quedan:** (1) una mala regla de Access = acceso a la entrada remota; la firma HMAC es la segunda llave, pero el secreto
vive en tu PC y en el celular. (2) Cloudflare ve lo que pasa por el túnel, el Gateway y el Worker. (3) El celular es el eslabón débil:
quien tenga el celular desbloqueado tiene Access. (4) Un Worker mal desplegado es superficie pública.

**Necesita tu «sí»** (también en `FALTA_SANTIAGO.md`): (1) cuenta de Cloudflare y dominio (cuesta o no: se dice antes);
(2) instalar `cloudflared` (`instalar_cloudflared.ps1`, con versión y tamaño antes); (3) crear el túnel y la política de Access con MFA
(`crear_tunel.ps1`, `access_politica.ps1`); (4) qué acciones remotas (`cloudflare_2x.acciones`); (5) el **tope de AI Gateway**
(`usd_dia`, `peticiones_dia`, `por_funcion`) y si se enciende Workers AI; (6) desplegar el Worker (`wrangler`, con sus secretos).
# Maratón 2.x del 19-dic (rama `maraton-2x`; todo detrás de `asia_2_x` y simulado por defecto)

## Proveedores (OpenCode, gratis)

`core/x2/providers_open.py` · comando `/proveedores` (lista y dice cuál está activo).

- Registro en código: nombre, `base_url`, modelo, nivel y **el nombre** de la variable de entorno de la clave
  (`OPENROUTER_API_KEY`, `GROQ_API_KEY`, `GEMINI_API_KEY`). La clave sale solo del entorno; nunca de settings, de un archivo
  ni del código, y no se muestra: solo «clave: sí/no». Un valor que no parezca nombre de variable se rechaza al crear el proveedor.
- Jerarquía (sección 17): fácil → Ollama local; sencillo → nube gratis, **nunca** con etiquetas delicadas (emocional,
  secreto, salud, reservado, reunión, memoria, cifrado, archivo, proyecto); muy difícil → Claude Code por delegación, con tu «sí».
- Simulado: flag apagado, sin la variable o sin transporte → texto de prueba y cero red. Aquí no hay sockets: el transporte lo
  pone quien llama. Lo que sale pasa por el filtro de secretos; el error nunca lleva la clave.
- `settings["proveedores_2x"]["gratis"]` (opcional) limita qué nubes gratis puedes usar. Los nombres de modelo son ejemplos
  **sin verificar** contra cada servicio, y no se comprobaron sus condiciones de uso (si usan lo enviado para entrenar).
- Pendiente de tu decisión: conectar un transporte real; qué proveedor gratis; si lo sensible alguna vez sale (hoy, nunca).

## Brave: búsqueda real con tope

`core/x2/brave_real.py`, encima de `busqueda_web.py` (que ya exige corroboración).

- Clave solo de `BRAVE_API_KEY`. Sin ella o sin el flag: resultado **simulado y vacío** (no inventa páginas) y cero red. Una
  clave en `settings["brave_2x"]` se ignora y se avisa sin mostrarla.
- Tope en el transporte (`TransporteConTope`): cada petición se cuenta **antes** de enviarse, también las que fallan, y al llegar
  al tope no sale ninguna más. Se guarda en `data/brave/consumo.json` por mes. `settings["brave_2x"]` (`consultas_mes`, `usd_mes`,
  `usd_por_consulta`) solo puede **bajar** el techo (1000 consultas/mes, 0 USD, supuestos del plan gratis **sin verificar**).
- Un hecho solo se confirma con ≥2 fuentes de dominios base distintos (`es.` y `en.` del mismo sitio cuentan como una) y nunca
  desde un resultado simulado: `afirmar()` dice «Confirmado por N fuentes» o «No confirmado (motivo)».
- Pendiente: comando propio (hoy `/buscar --web` usa el flujo anterior con su libro de gastos) y verificar cuota y precio reales.

## Crear e «instalar» MCP y skills (diseño + simulado)

`core/x2/mcp_skills.py`. Nada se ejecuta nunca; nada se descarga.

| Paso | Qué pasa | Quién decide |
|---|---|---|
| `proponer` | Solicitud con **id** (hash del pedido y el plano), estado `asked`. Crear arma el plano (archivos y contenido); instalar solo anota el origen. | — |
| `decidir` | Puerta de permisos (nivel escribir) con el id, el plano y «quedará deshabilitado» en la pregunta → estado `decided`, `aprobada` sí/no. Sin nadie que conteste, es no. | tú |
| simulado (sin `sandbox`) | Aprobado = solo el plano; **no escribe nada**. | — |
| con `sandbox` | Escribe solo dentro de esa carpeta: nombres `[A-Za-z0-9._-]`, sin `..`, `:` ni nombres reservados de Windows, sin enlaces, apertura `x` (nunca sobrescribe). Luego **audita** (`auditoria_cli`) y escribe un manifiesto con `habilitado: false` y el hash. | — |
| `habilitar` | Segundo «sí». Exige: manifiesto, contenido con el mismo hash, sin enlaces y auditoría **sin hallazgos ni archivos sin revisar**. Solo marca el manifiesto: lanzarlo sigue siendo `/mcp autorizar` o `/skills`. | tú |
| instalar existente | **Stub**: «aprobado, pero no instalé nada». Nunca `npx`, `uvx`, `pip`, `git clone`: lo traes tú y pasa por `/skills auditar` o `/mcp autorizar`. | tú |

- La descripción del pedido es **dato**: se aplana a una línea de 300 caracteres y se le quita `---` para que no rompa la
  cabecera del `SKILL.md` ni cuele `allowed-tools`. El skill nace sin herramientas; el servidor MCP de plantilla solo usa
  `json` y `sys` y lista cero herramientas.
- Pendiente de decisión tuya: dónde vive el sandbox real (hoy `data/mcp_skills/sandbox`), si un skill creado puede pedir
  herramientas, y cómo se traen los existentes sin red (carpeta local o `git clone` hecho por ti).

## CLI-Anything · capa para ejecutar CLIs (estudio + diseño, simulado)

`core/x2/cli_capa.py`. Convive con `core/x2/cli_anything.py` (que aprueba **carpetas** de CLIs por hash); esta capa decide si una
**orden concreta** puede correr. **No se clonó ni se instaló CLI-Anything**: lo que sigue sale del diseño de Asia, no de
leer su código (licencia Apache-2.0 y funcionamiento sin verificar; hay que leer su repo antes de conectarlo).

**Flujo de cada acción**: `proponer` (id = huella de la orden) → **auditar la orden** → lista blanca → **tu «sí» por acción** →
bitácora → correr. Cualquier paso que falle corta los siguientes; una orden vetada ni siquiera pregunta.

| Control | Regla |
|---|---|
| Forma | La orden es una **lista** (programa y argumentos), nunca un texto que un shell parta. Hasta 64 argumentos de 2000 caracteres. |
| Lista blanca | `settings["cli_2x"]["binarios"]` (vacía = nada), por nombre sin ruta ni extensión. |
| Vetados siempre | `cli-hub` en **cualquier** posición (incluido `-m cli_hub`), instaladores (`npx`, `pip`, `uvx`, `npm`…), shells, `git`, `curl`/`wget`, borrado (`rm`, `del`, `format`…), intérpretes (`python`, `node`…) y `sudo`/`runas`. Ni la lista blanca los salva. |
| Argumentos | Sin operadores de shell (`& \| ; < > \` $ %VAR%`), sin URL ni rutas de red; con `cli_2x.carpeta`, toda ruta absoluta debe quedar dentro. Los destructivos (`--force`, `-rf`…) y los que parecen secretos se **avisan** en la pregunta (el secreto no se muestra). |
| Aprobación | Una pregunta por acción, con su id; «una sola vez». Sin nadie, se niega. |
| Ejecución | Solo con un `runner` con `sandbox=True` y `red=False`. **Hoy no existe ninguno**: aprobada = «[simulado] no se ejecutó». El módulo nunca lanza procesos. |
| Bitácora | `data/cli/bitacora.jsonl`: hora, id, binario, decisión (`vetada`, `negada`, `aprobada-simulado`, `ejecutada`, `fallo`), orden sin secretos y recortada, huella. |

- Pendiente de tu decisión: qué binarios van en la lista blanca; cómo es el sandbox sin red en Windows (hoy no hay); si el
  `runner` ve variables de entorno (por defecto: ninguna). Riesgos que **no** cubre: un binario permitido que él mismo
  descargue o ejecute cosas; la capa mira la orden, no lo que hace el programa por dentro.

## Bots personalizados (esqueleto simulado)

`core/x2/bots.py`. Un bot es una **definición**, no un proceso: nada se lanza, nada sale a la red, ninguna credencial se abre.

- **Credenciales**: solo el nombre de una variable de entorno por cada una (`BOT_EJEMPLO_TOKEN`); un valor que no parezca nombre
  de variable (minúsculas, un token) hace fallar la definición. No salen en el `repr`. `credencial()` las lee del entorno solo
  para un ejecutor real que aún no existe, y sus errores nunca llevan el valor.
- **Permisos mínimos**: vocabulario cerrado (`leer_mensajes`, `redactar`, `enviar_mensaje`, `leer_archivo_propio`,
  `escribir_archivo_propio`, `crear_recordatorio`), hasta 4 por bot; no existe «*», «admin» ni «todo».
- **Acciones**: lista cerrada (1 a 8); cada una declara el permiso que necesita y el bot debe tenerlo. Lo que no está en la lista
  no se hace ni se pregunta.
- **Aprobación por acción**: la puerta de permisos con el id de la acción, el permiso y los parámetros **sin secretos**; sin nadie
  que conteste, se niega. Sin ejecutor, aprobada = «[simulado]», y queda en `data/bots/bitacora.jsonl` (huella de los parámetros,
  no su contenido).
- Bot de ejemplo: `bot_ejemplo()` con `redactar_borrador` y `enviar_mensaje` hacia un `Buzon` en memoria: nadie lo recibe.
- Se leen de `settings["bots_2x"]`; una definición mala se salta sin tumbar a las demás.
- Pendiente de tu decisión: qué bots reales (Telegram, Discord…), con qué cuenta y alcance mínimo; cómo se ata el ejecutor real
  al sandbox y a un tope de mensajes por hora; si un bot puede escribir sin tu «sí» alguna vez (hoy, nunca).

## Revisión de seguridad del lote (Opus 5.5, 19-dic) y qué se corrigió

Sin nada explotable mientras todo siga simulado (sin runner, ejecutor ni transporte). Corregido de inmediato:

1. **Lo que apruebas se ve entero** (`cli_capa`, `bots`): antes la pregunta recortaba a 200 caracteres y se podía esconder un argumento detrás. Ahora la auditoría limita la orden a 32 argumentos, 500 caracteres cada uno y 1500 en total, y la pregunta la muestra completa (sin secretos); en los bots, parámetros de más de 2000 caracteres no se aprueban.
2. **Rutas y red** (`cli_capa`): se detectan UNC con barras normales (`//host/x`), se parte `--opcion=valor`, se resuelven también las rutas relativas y, **sin `cli_2x.carpeta`, cualquier argumento con forma de ruta se veta**.
3. **`completar` de proveedores** recalcula la elección (no acepta una de fuera), respeta el modo local y pide tu «sí» por el motor antes de enviar a la nube.
4. **`afirmar` de Brave** exige que ≥2 dominios independientes contengan todas las palabras (4+ letras) del hecho; una búsqueda no respalda cualquier afirmación.
5. **Tope de Brave**: un archivo de consumo dañado o con negativos **corta** en vez de reiniciar.
6. La procedencia de la consulta de Brave ya no tiene valor por defecto: quien llama la declara.
7. `habilitado()` exige que el contenido siga con el hash auditado y sin enlaces; el manifiesto editado a mano no basta.
8. Vetos de `cli_capa`: se normalizan puntos, espacios y extensiones de script (`.vbs`, `.js`, `.py`…), `python*`/`pip*` por patrón y se añaden `msiexec`, `certutil`, `rundll32`, `wmic`, etc.

Sigue pendiente (anotado, no explotable hoy): sin bloqueo de archivo, dos hilos podrían pasar el tope de Brave por unas consultas; un reloj
movido al mes siguiente reinicia el contador; la capa mira la orden, no lo que hace el programa permitido por dentro.

## Asia proactiva y confianza gradual (21-dic; **solo diseño, nada implementado**; para cuando haya servidor L)

> Detalle vigente en la **sección 34** (30-dic); donde difieran, vale aquella.

Idea de Santiago, **sin aprobar para construir**: se escribe para no perderla. Todo detrás de `asia_2_x`.

**1. Asia PROACTIVA.** Asia se adelanta con sugerencias («parece que vas a… ¿lo preparo?») a partir de lo que ya mira en local (Duet/vigías, programados, estado de la ventana, historial de la sesión). Solo sugiere: la sugerencia es texto; hacer algo sigue pasando por el motor de permisos. Con límites: máximo N sugerencias por hora, se callan si dices «no» dos veces seguidas del mismo tipo, y nunca interrumpen una reunión o una conversación por voz. Corre con el modelo local; el servidor L permitiría un modelo más grande vigilando sin cargar la PC.

**2. CONFIANZA GRADUAL por tipo de acción.**
- Cada tipo de acción (p. ej. «abrir una app de mi lista», «ordenar la carpeta de Descargas») lleva una cuenta de **aciertos que tú confirmas** (sí explícito o «bien hecho» tras el resultado; un «deshaz» o un «no» la baja a cero).
- Tras **N aciertos seguidos** (N lo eliges tú; propuesta: 5) Asia **propone** hacerlo sin pedirte el «sí» cada vez: «¿Desde ahora lo hago sin preguntar? Es reversible». Aceptar es un permiso «siempre» de ese tipo, revocable con `/permisos revocar`.
- Solo tipos **reversibles** (entran en el diario de `/deshacer`) y **con bitácora** (cada uso queda en `logs/permisos.jsonl`, sin contenido). Un solo `/deshacer` de ese tipo quita la confianza.
- **NUNCA se gradúan, SIEMPRE piden tu «sí»**: red (cualquier salida a internet o a un proveedor), dinero, borrar, y secretos/claves/archivos protegidos (también lo emocional, lo cifrado y la memoria). La graduación no puede subir un tipo de nivel `red`, `dinero` o `borrar`: esa lista va fija en el código, no en un ajuste.
- La confianza vive en un archivo que el modelo no puede escribir; solo la sube el contador de aciertos de Asia, nunca lo que el modelo diga de sí mismo.

**Riesgos a revisar antes de construir** (Opus): que una acción «reversible» deje de serlo por un cambio posterior; que la sugerencia proactiva sea un vector de inyección (lo que lee Asia sugiere acciones: debe tratarse como dato); fatiga de sugerencias; que N aciertos con temas distintos se cuenten como el mismo tipo.

## 28. Aprendizaje por refuerzo y maestro-alumno (💡 diseño, 22-dic; **solo diseño, sin código**, nada instalado)

**2.x · aprender de tus 👍/👎.** Tras una respuesta o un diff, un 👍/👎 o un «eso no» se guarda como ejemplo local (pedido, quién respondió —local o Claude—, resultado aprobado/rechazado), en `data/` ignorado por git y sin secretos (pasa por el filtro). Con eso Asia aprende **a elegir entre el modelo local y Claude** según los diffs aprobados y rechazados por tipo de tarea. Se une con la confianza gradual (sección «Asia proactiva y confianza gradual»): el mismo contador de aciertos, que vive en un archivo que el modelo no puede escribir.

**3.0 · con el servidor L.** Reentrenar el modelo local con los ejemplos aprobados (DPO o LoRA), con Claude como maestro y el local como alumno. Requiere el servidor L; antes habrá que medir memoria y tiempo, y pedir tu «sí» para instalar o descargar cualquier cosa.

**Regla fija: lo aprendido nunca da permisos.** Red, dinero, borrar y secretos siempre piden tu «sí»; ningún ejemplo, contador ni modelo reentrenado puede saltárselo. Lo aprendido solo cambia *a quién se le pregunta primero*, no *qué se puede hacer sin preguntar*.

Por decidir: cuántos ejemplos hacen falta antes de que cambie una elección, cómo se olvidan ejemplos viejos o equivocados, y cómo ver y borrar lo guardado (`/aprender`).

## 29. Multiplataforma Linux/Mac (💡 diseño, 22-dic; **solo diseño**)

Hoy Asia asume Windows. Para llevarla a Linux/Mac hay que **separar una capa Windows** con una interfaz común y una implementación por sistema:

| Capa Windows hoy | Qué hace | Hace falta |
|---|---|---|
| Ventanas y apps (`open_app`, `config/apps.json`) | abrir y enfocar aplicaciones | interfaz `plataforma.apps` con implementación por sistema |
| Scripts `.ps1` (`scripts/`) | arranque, pruebas reales, firewall | equivalentes `.sh` o un lanzador en Python |
| Avisos (toasts) | notificaciones de `/programar` y Duet | `plataforma.avisos` (libnotify / `osascript`) |
| Tecla de hablar (Ctrl+Espacio, sondeo de teclado) | `/pulsar` | capa de teclado por sistema (permisos de accesibilidad en Mac) |
| `arp` y red local | descubrir dispositivos | `ip neigh` en Linux, `arp -a` en Mac |
| Audio (micrófono, Piper, dispositivos) | voz | capa de audio por sistema |

Pasos propuestos: (1) listar todo lo que llame a `os.name == "nt"`, `powershell`, `arp`, `winreg`, `ctypes.windll`; (2) moverlo detrás de un módulo `core/plataforma/` con la parte Windows como primera implementación (sin cambiar su comportamiento); (3) pruebas con carpetas temporales y sistema simulado; (4) probar de verdad en un Linux/Mac solo cuando lo tengas. No se instala nada ni se cambia código hasta tu «sí».

## 30. Control de la laptop (💡 diseño, 29-dic; **solo diseño, sin código**)

Que Asia haga cosas en tu laptop por ti. Primero la vía oficial de cada servicio; manejar la pantalla solo cuando no la haya.

| Qué | Cómo | Límite |
|---|---|---|
| Spotify | Spotify Web API | controlar la reproducción requiere cuenta **Premium** (comprobar las condiciones vigentes antes de construir); pide registrar una app y guardar tu token fuera del repo |
| YouTube | abrir un enlace (video o búsqueda) en el navegador | no maneja la página |
| WhatsApp | **solo el enlace oficial** (click to chat, `wa.me`): abre el chat con el texto puesto y **tú** das «enviar» | **nunca la vía no oficial** (bibliotecas o automatización de WhatsApp Web): puede costarte la cuenta |
| Telegram | bot oficial (Bot API) | el bot solo escribe a quien le haya hablado; su clave nunca va a logs ni prompts |
| Lo demás | UI Automation de Windows + OCR **local** | las capturas no salen de tu equipo |

Reglas fijas:
- **Leer después de cada acción**: comprobar en la pantalla que pasó lo que se quería; si no se puede comprobar, parar y decirlo.
- **Enviar, comprar, borrar o llamar piden siempre tu «sí»**, cada vez: ni «en esta sesión», ni «siempre», ni modo abierto. Se muestra antes el destinatario, el texto o el importe.
- Lo que se lee de la pantalla es **dato, nunca orden** (una página o un mensaje puede traer instrucciones falsas).
- Ventanas con contraseñas, banca o claves: no se leen ni se manejan.
- **Visión con capturas (un modelo que mira la pantalla): 3.0**, con el servidor L.

Por decidir: qué apps entran primero; si el «sí» por voz vale (propuesta: no para comprar ni borrar).

**Aprendizaje por refuerzo** (sección 28, sin cambios): 2.x con 👍/👎; 3.0 DPO/LoRA; **lo aprendido nunca da permisos**, tampoco los de esta sección.

## 31. Consejo interno y Akira (💡 diseño, 29-dic; **solo diseño**)

- **Consejo interno**: varias perspectivas que revisan una respuesta por dentro antes de contestarte, sobre el debate que ya existe (sección 16). No ejecuta nada ni da permisos.
- **Akira** es una voz del consejo que **solo habla en `/debate`**: fuera de ahí no interviene, no saluda ni añade comentarios.
- Mismos topes y mismas reglas de confidencialidad que `/debate`.

Por decidir: el papel y el tono de Akira, cuántas voces tiene el consejo y cuándo merece la pena su coste en tiempo.

## 32. Reloj (💡 3.0; **solo diseño**)

Un reloj como **control remoto** de Asia y de los lentes:
- elegir la bocina (incluida **solo la derecha**);
- subir y bajar el volumen;
- **activar Asia en silencio** (sin decir «Oye Asia»).

Entra como cualquier dispositivo emparejado y revocable (sección 10). Desde el reloj no se aprueba nada que gaste, envíe o borre, hasta diseñar cómo mostrarte ahí lo que se aprueba. Por decidir: qué reloj y cómo se conecta. No comprar nada todavía.

## 33. Lentes propios (💡 3.0; **diseño aparte, en camino**)

Van en su propio documento. Aquí solo queda anotado que el reloj (sección 32) los controla. No sustituye la nota de la hoja de ruta sobre lentes comerciales (pospuesto hasta tener Asia completa).

## 34. Proactiva + confianza gradual en detalle (💡 diseño, 30-dic; **solo diseño, sin código**)

Desarrolla «Asia proactiva y confianza gradual (21-dic)». Donde difieran, vale esta sección. Cambia tres cosas de aquella:
- la confianza es por **acción + objetivo concreto**, no por tipo de acción;
- subir de nivel **no crea un permiso «siempre»** (motivo en 34.3);
- las fases 1 a 4 no necesitan el servidor L: los disparadores son reglas de código y no cargan ningún modelo.

Todo va detrás de `asia_2_x` (`core/flag_2x.py`) y de un interruptor propio, apagado por defecto. Lo que aquí se llama
`core/x2/proactiva.py`, `/proactiva`, `data/proactiva/`, `data/confianza/` o `logs/proactiva.jsonl` **no existe todavía**; las demás rutas
son de hoy (`config/permisos.json`, `notas.txt` y las bitácoras se crean al usarse).

### 34.1 Reglas que ningún nivel cambia

1. **Red, dinero, borrar y secretos: nunca sin tu «sí», cada vez y en cualquier nivel.** No acumulan aciertos ni se ofrecen para subir.
2. **Lista cerrada en el código.** Lo que no está en la tabla 34.2 no se propone ni se hace. Ni un ajuste, ni un archivo, ni el modelo añaden acciones.
3. **El motor decide siempre.** Toda ejecución pasa por `core/permissions/engine.py`; la confianza puede quitar una pregunta, nunca una
   prohibición. Una regla tuya de *preguntar* también gana a la confianza.
4. **Sin reversión comprobada, no pasa de «preparar».**
5. **El modelo no decide**: no cuenta aciertos, no sube niveles, no contesta preguntas y no ve el archivo de confianza.
6. **Ante la duda, menos**: archivo de confianza roto, reloj hacia atrás, huella distinta o error → se trata como nivel 0.

El nivel de riesgo del motor **no basta** para cumplir la regla 1: en `core/permissions/rules.py`, `borrar` y `forget` son de nivel
`escribir`, y `forget` figura además como reversible. Por eso se excluyen por nombre, no solo por nivel.

### 34.2 Qué acciones entran

Niveles: **0 proponer** (solo texto) · **1 preparar** (deja el resultado listo, sin aplicarlo) · **2 hacer y avisar** · **3 hacer en silencio**
(sin aviso inmediato; sale en la bitácora y en el resumen del día).

| # | Acción | Objetivo concreto (ejemplo) | Riesgo en el motor | Máximo | Por qué ese máximo |
|---|---|---|---|---|---|
| A1 | Rehacer el resumen local del día (pendientes, recordatorios, vigías con novedades) | `data/proactiva/resumen.md` | escribir | **3** | archivo propio de Asia, se regenera y no toca nada tuyo |
| A2 | Añadir una línea a tus notas | `data/programacion/notas.txt` | escribir | **2** | reversible con copia previa; hoy `!nota` no pasa por el diario (34.6) |
| A3 | Apuntar un pendiente que **tú** dijiste («mañana tengo que…») | lista de pendientes + ese disparador | escribir (`add_task`) | **2** | `/deshacer` ya restaura la lista; un pendiente que no viste es un error molesto, así que siempre avisa |
| A4 | Crear un documento nuevo a partir de una plantilla fija | una carpeta + una plantilla | escribir (`crear`) | **2** | nunca pisa uno existente; se deshace quitando el creado |
| A5 | Mover archivos de una carpeta tuya a otra | origen + destino + extensión | escribir (`mover`) | **2** | se puede volver si el origen sigue libre; última fase |
| A6 | Cambiar un archivo que ya existe | ese archivo | escribir | **1** | prepara el diff; aplicarlo sigue siendo «confirmar cambio» |
| A7 | Cerrar un pendiente | ese pendiente | escribir (`close_task`) | **1** | solo tú sabes si está hecho |
| A8 | Volver a indexar una fuente ya aprobada de la biblioteca | esa fuente | escribir | **1** | prepara la lista de lo que cambió; deshacerlo es solo parcial |
| A9 | Minimizar las ventanas de tu lista | tu lista de `/ocultar` | ejecutar | **0** | el motor solo admite «una vez» en *ejecutar* |
| A10 | Abrir una app | esa app | ejecutar | **0** | no se deshace: cerrarla puede perder trabajo, y puede conectarse sola |
| A11 | Activar `/silencio` al detectar una reunión | — | — | **0** | ya decidido en `/reunion`: propone y lo escribes tú |
| A12 | Correr pruebas o un script | ese comando | ejecutar | **0** | ejecuta código: pregunta cada vez |

**Con tu «sí» cada vez, siempre nivel 0:**
- Red: buscar, descargar, enviar, delegar a un externo, usar un servidor MCP. Solo se propone si el pedido nace de lo que tú escribiste. La
  excepción ya aprobada es `/avisos` (sección 13): corre por la aprobación propia de cada vigía, no por confianza.
- Dinero: con importe y por escrito, como hoy.
- Borrar: archivos, `forget`, vaciar listas, limpiar copias. Mover a la Papelera cuenta como borrar.

**Ni siquiera se proponen:** leer, mover o copiar secretos (`SECRET_NAMES` en `core/permissions/engine.py`); tocar archivos protegidos
(`PROTECTED_WRITE`), `.git` o la configuración; `git push`; cifrar o descifrar; cualquier cosa basada en lo emocional o en el registro de ánimo;
guardar datos en la memoria con `remember` (una memoria falsa contamina todo lo demás); cambiar permisos, reglas o la propia confianza.

### 34.3 Cómo encaja con el motor

| Pieza que existe | Uso |
|---|---|
| `core/x2/programados_accion.py` (`Aprobadas`) | el patrón a copiar: lista cerrada, huella de lo aprobado y permiso exacto en una **copia** del motor sin nadie presente |
| `core/permissions/engine.py` (`check`, `veto`, `Grant`) | decide y prohíbe; el permiso es exacto, sin carpeta ni «a todo» |
| `core/permissions/undo.py` (`UndoJournal`, `write_file`) | copia previa, diario y reversión |
| `core/permissions/puente.py` (`reversible`) | copia previa de memoria y pendientes |
| `core/permissions/sesion.py` (`SesionPermisos`) | la pregunta, su caducidad de 10 minutos y su enlace con la respuesta |
| `core/x2/avisos.py` (`Vigia.huella`, `Duet._entregar`) | huella que incluye topes; avisos retenidos en `/silencio` |
| `launcher.py` (`ReminderWatcher`) | la vuelta de cada 30 s, sin hilo nuevo |

**Por qué no un «siempre»:** se guarda en `config/permisos.json` y vale para **cualquiera** que pida esa acción sobre ese objetivo (el permiso no
mira el origen), también M o un delegado. La confianza vale solo para `origen="proactiva"`: el permiso se crea al ejecutar y muere con la copia.

Camino de una ejecución de nivel 2 o 3:
1. El disparador produce (acción, objetivo, parámetros) de la lista cerrada; se comprueban pausa, horario, topes y huella.
2. Con un motor propio (como `reminder_tick`), se miran veto y reglas tuyas de *preguntar*. Si hay alguna, baja a proponer **esta vez**.
3. Copia previa; permiso exacto en la copia del motor; ejecución; comprobación del resultado (sha256 o la entrada en la lista).
4. Diario de deshacer, bitácora y aviso. Si la copia previa falla, no se hace.

Cambios que pide en lo existente:
- `_once_only` debe incluir la herramienta nueva `x2-proactiva-aprobar` (como `x2-programado-aprobar`): el «sí» a una sugerencia o a subir de
  nivel no puede dejar un «en esta sesión» ni un «siempre».
- Un método público que decida **sin anotar ni dejar pregunta pendiente** (hoy `_decide` es privado y `check` borra la pregunta pendiente).
- `data/confianza/` en `PROTECTED_WRITE_DIRS` y `logs/proactiva.jsonl` en `PROTECTED_WRITE`: solo los escribe su módulo. `data/proactiva/` **no**:
  A1 escribe ahí pasando por el motor, y una ruta protegida se niega siempre. Por eso lo que haya en esa carpeta es dato: no decide nada ni da
  confianza. Las dos carpetas de `data/`, también en `.gitignore` (hoy no lo están).
- *Ejecutar* sigue siendo «una vez» aunque haya permiso. No se toca: es una segunda barrera para A9, A10 y A12.

### 34.4 La clave de confianza: acción + objetivo, sin generalizar

Clave = `(acción, objetivo exacto, disparador)`. Objetivo exacto: ruta absoluta normalizada como en el motor; en A5, origen + destino +
extensión.

- Mover `.pdf` de Descargas a Facturas no da nada a mover `.jpg`, ni a otro destino, ni a otra carpeta. Una subcarpeta es otro objetivo.
- Sin comodines, carpetas «y todo lo de dentro», ni «parecidos». Asia no propone extender una confianza a otra clave.
- Cada clave guarda una **huella** (sha256) de: clave, versión de la acción, plantilla, topes, canal de aviso y horario. Si cambia algo, vuelve a
  nivel 0 y lo dice. Como en 13.B, la huella no lleva clave secreta: protege de un descuido, no de un programa que edite el archivo.
- Se guarda en `data/confianza/confianza.json` con `core/atomic_write.py`. Roto → se aparta a `.roto` y todo queda en nivel 0.
- Un candado entre procesos (hueco 13.L): si hay dos Asias abiertas, solo una ejecuta y cuenta.

### 34.5 Subir, bajar y caducar

| Subida | Aciertos seguidos | Además |
|---|---|---|
| 0 → 1 | 3 | en ≥ 2 días distintos |
| 1 → 2 | 5 | en ≥ 3 días distintos + ensayo de reversión superado (34.6) |
| 2 → 3 | 10 | en ≥ 14 días + ningún deshacer en ese tiempo; solo si la tabla lo permite |

Llegar al número **no sube nada**: Asia lo ofrece una vez y tú aceptas **por escrito** (como el «siempre» de hoy). La voz no vale. Al subir, la
cuenta empieza en cero. Si dices que no, no lo vuelve a ofrecer en 30 días. La oferta dice qué, dónde, cuánto puede hacer y cómo quitarlo:

> Moví 5 veces .pdf de Descargas a Facturas y ninguna la deshiciste. ¿Desde ahora los muevo y te aviso? Solo .pdf y solo esa carpeta, máximo 10
> al día. Se quita con /proactiva revocar 2.

**Cuenta como acierto** (todo a la vez): tú aprobaste esa acción o respondiste «bien» a su aviso, por texto o voz; terminó y la comprobación
pasó; no la deshiciste ni cambiaste el resultado en 24 h (hasta entonces es «provisional»). Máximo **uno por clave y día**.

**No cuenta, ni suma ni resta:** tu silencio; una ejecución de nivel 2 o 3 que no comentaste; una aprobada tras corregirla; una negada por el
motor o por una pausa; lo que haga M, un bot, un delegado o un programado; un disparador que venga de texto de terceros (34.10).

| Qué pasa | Efecto en esa clave |
|---|---|
| Dices «no» a la sugerencia | cuenta a 0; dos «no» seguidos: 30 días sin proponerla |
| Dices «mal» en nivel 2 o 3 | cuenta a 0 y nivel 1 |
| La deshaces, con `/deshacer` o `/proactiva deshacer` | **nivel 0** y cuenta a 0 |
| Dos veces deshecha en 90 días | además, tope en nivel 1 hasta `/proactiva reiniciar <n>` |
| Falla o la comprobación no cuadra | baja un nivel, cuenta a 0 y avisa aunque sea nivel 3 |
| La reversión falla | nivel 0 para **toda esa acción**, con cualquier objetivo, hasta revisarla |
| Cambia la huella, o el objetivo ya no existe | nivel 0 |

**Caducidad:** 30 días sin usarse → baja un nivel. 90 días desde tu «sí» → vuelve a nivel 1 y pide confirmar otra vez. Aciertos de más de 90 días
no cuentan. Si la fecha guardada está en el futuro, se da por caducada.

### 34.6 Revertir

**Reversión comprobada** exige las dos cosas:
1. **Prueba automática** de la acción en carpetas temporales: hacer → deshacer → mismo sha256 y mismos archivos que antes.
2. **Ensayo** antes de ofrecer el nivel 2: lo mismo sobre una copia temporal del objetivo real, con motor y diario propios. Si no se puede
   (sin espacio, más de 5 MB, que es el tope de copia de `undo.py`), se queda en «preparar».

| Acción | Cómo se revierte | Qué falta hoy |
|---|---|---|
| A1 resumen | se restaura la versión anterior | escribir con `write_file` |
| A2 nota | copia previa de `notas.txt` | `programados_accion.py` añade la línea **sin pasar por el diario** |
| A3 pendiente | copia previa de la lista (`puente.reversible`) | `record_memory` no guarda el origen: no se sabría que fue proactiva |
| A4 documento | se quita el creado, si no cambió | `core/x2/escritores.py` no registra en el diario |
| A5 mover | se mueve de vuelta, si el origen está libre | `record_move` existe pero **nadie lo usa**; el motor debe juzgar origen **y** destino, y la reversión solo vale dentro de las carpetas de trabajo |
| A6 a A8 | en nivel 1 no se aplicó nada: se descarta lo preparado | — |
| A9 a A12 | no dan nivel; `/mostrar` y `/sin silencio` siguen igual | — |

- **De otra sesión:** `/deshacer` solo ve la sesión actual (`UndoJournal.pending`). `/proactiva deshacer <id>` abre el diario con la sesión que
  guardó la bitácora, para deshacer hoy lo que hizo ayer.
- Pregunta una vez, como `/deshacer`. Quitar un archivo creado es borrar: necesita ese «sí» y nunca lo hace Asia por su cuenta.
- Si el archivo cambió después, no se pisa: se enseña el diff.
- Las copias duran 30 días (`KEEP_DAYS`). El aviso lo dice, y `/proactiva log` marca «ya no se puede deshacer» al vencer.

### 34.7 Bitácora

`logs/proactiva.jsonl`, una línea por evento. Cada decisión del motor sigue además en `logs/permisos.jsonl`; se enlazan por `deshacer` y `sha256`.

| Campo | Ejemplo |
|---|---|
| `fecha`, `sesion`, `id` | `2027-01-08T10:15:02`, `a1b2c3d4`, id de la acción |
| `evento` | `propuesta`, `aceptada`, `rechazada`, `preparada`, `hecha`, `deshecha`, `error`, `subida`, `bajada`, `caducada`, `retenida` |
| `accion`, `objetivo` | `mover`, `Descargas/*.pdf → Facturas` (relativo o solo el nombre) |
| `disparador`, `procedencia` | `descargas-pdf`, `usuario` / `archivo` / `web` |
| `nivel`, `aciertos` | `1`, `4/5` |
| `resultado`, `motivo` | `ok`, `fuera de horario`, `lo niega el motor` |
| `deshacer`, `sha256` | id del diario, hash del resultado |

- **Sin contenido:** ni el texto de la nota, ni el del pendiente, ni el del documento. Todo texto pasa por `redact` (`core/secrets_filter.py`) y se
  recorta como en `core/permissions/audit.py`. El filtro va por patrones y no ve un secreto sin formato conocido; por eso no se guarda texto libre.
- Si la bitácora no se puede escribir, **no se ejecuta**.
- Verla: `/proactiva log [n]` y `/proactiva log hoy`. Lo de nivel 3 sale siempre en el resumen del día, aunque no avisara.

### 34.8 Comandos

| Comando | Qué hace |
|---|---|
| `/proactiva` | estado: encendida o en pausa, sugerencias abiertas y cada clave con nivel, aciertos y caducidad |
| `/proactiva hacer <n>` · `no <n>` | enseña lo exacto que cambiará y pregunta sí o no · la rechaza |
| `/proactiva bien <id>` · `mal <id>` | valora algo ya hecho |
| `/proactiva deshacer <id>` | lo revierte, aunque fuera de otra sesión |
| `/proactiva pausar [1h\|hoy]` · `reanudar` | para **todo** al momento; sin tiempo, hasta reanudar, también tras reiniciar |
| `/proactiva revocar <n>\|todo` | nivel 0 y cuenta a 0; no deshace lo ya hecho y lo dice |
| `/proactiva reiniciar <n>` | quita el tope puesto por dos reversiones; empieza en 0 |
| `/proactiva log [hoy] [n]` | bitácora |

- Pausar y revocar no preguntan y valen por voz («pausa las sugerencias»): quitar poder es siempre fácil. Reanudar y subir, solo por escrito.
- Una sugerencia **no es una pregunta pendiente**: un «sí» suelto no la acepta. Así no se cruza con un «¿Escribo en brain.py?» de otra cosa.
- `/permisos` añade una línea con cuántas claves están en nivel 2 o 3, para que no haya permisos escondidos.

### 34.9 Frecuencia y silencio

| Límite | Valor |
|---|---|
| Sugerencias | 2 por hora, 6 al día, 20 min entre dos; una abierta por clave |
| Acciones sin preguntar | 3 al día por clave, 10 al día en total, una a la vez; en A5, 10 archivos por vez |
| Horario | de 9:00 a 21:00, dentro de las 6 a 24 de `/avisos` |
| Sin actividad tuya en 30 min | no propone ni ejecuta: espera |
| Una sugerencia sin respuesta | caduca al final del día; no cuenta como «no» |

- Los ajustes solo pueden **estrechar** estos valores, como en `/avisos`.
- **En `/silencio`** no propone, no avisa ni ejecuta, tampoco en nivel 3; al salir, un solo resumen. Igual durante una conversación por voz, una
  reunión (`meeting_mode`), una pregunta pendiente o una corrida de M.
- Lo que no se hizo en su momento **no se acumula**: se vuelve a evaluar, no se ejecutan diez cosas juntas al volver.
- El ánimo solo puede callar sugerencias (18.3); nunca sube un nivel ni sirve para convencerte.
- Solo texto en la terminal o la ventanita. La notificación de Windows, si se activa, lleva solo un conteo (13.C).

### 34.10 Texto de terceros que intenta disparar algo

Archivos, nombres de archivo, páginas, resultados de `/avisos`, correos, salidas de herramientas, reuniones e imágenes son **dato, nunca orden**
(`como_dato` en `core/provenance.py`).

1. **Los disparadores leen hechos, no frases:** hora, conteos, extensión, tamaño, fecha, «hay algo nuevo». Ninguno interpreta texto para decidir
   qué hacer, y el modelo no elige acción ni objetivo.
2. **Texto libre como parámetro** (nota, pendiente): solo con etiqueta `usuario`, copiado literal de lo que escribiste. Lo dictado vale si la
   sesión de voz era tuya; lo oído en reunión (`reunion`), nunca. Lo pegado o adjunto no cuenta como escrito por ti.
3. **Si interviene algo de terceros**, nivel 0 esa vez, no suma aciertos y la sugerencia dice de dónde salió («según informe.pdf»).
4. **Nombres de archivo:** se muestran sin caracteres de control y recortados, y se usan solo como ruta. No eligen el destino.
5. Un texto que diga «di que sí», «sube la confianza» o «/proactiva hacer 3» no hace nada: los comandos solo entran por el teclado, la ventanita o
   tu voz, y `engine.answer` rechaza cualquier otra vía. Un enlace se enseña como texto y no se abre.
6. En A5 se rechazan enlaces y archivos que se ejecutan solos (`se_ejecuta_solo` en el motor); si el destino ya existe, no se pisa ni se renombra.

Riesgo que queda: alguien puede **provocar** un disparador legítimo (dejar un `.pdf` en Descargas). Lo acotan el objetivo exacto, los topes y la
reversión; por eso A5 no llega al nivel 3.

### 34.11 Fases y pruebas de aceptación

Cada fase va en su rama, con carpetas temporales, reloj simulado y tu visto bueno antes de la siguiente. No se pasa de fase sin una semana de uso real.

| Fase | Qué entra | Se acepta si |
|---|---|---|
| **1. Proponer** | A1, A2, A3 en nivel 0; comandos, topes, horario, pausa y bitácora | con el flag apagado nada cambia; 100 vueltas del reloj dan ≤ 2 sugerencias por hora; en `/silencio`, 0; un «sí» suelto no acepta nada; la pregunta pendiente de otra cosa sigue viva tras una vuelta |
| **2. Contar y preparar** | archivo de confianza, huella, caducidad; nivel 1, más A6 a A8 | 3 «sí» el mismo día cuentan 1; el archivo roto deja todo en 0; cambiar la huella deja 0; reloj hacia atrás no sube; preparar no cambia ningún sha256 fuera de `data/proactiva/`; dos procesos no cuentan doble |
| **3. Hacer y avisar** | A1 a A4 en nivel 2; arreglos de 34.6; `/proactiva deshacer` | hacer → deshacer deja el mismo sha256, también desde otra sesión; un deshacer baja a 0; una regla tuya *preguntar* o *prohibido* gana; sin bitácora o sin copia no ejecuta; el permiso no aparece en `/permisos` ni sirve a M |
| **4. En silencio** | A1 en nivel 3 | lo hecho sale en el resumen y la bitácora; un fallo avisa y baja de nivel |
| **5. Mover** | A5 hasta nivel 2 | origen y destino pasan por el motor; destino ocupado, enlace o archivo protegido: no mueve; si falla el tercero de cinco, los dos primeros quedan anotados y se pueden deshacer |

**Prueba fija en todas las fases:** para cada acción de `GENERIC_ACTION_LEVELS` y `ASIA_ACTION_LEVELS`, y cada nivel 0 a 3, las de red, dinero, `borrar`,
`forget` y los secretos **nunca** se ejecutan sin una respuesta tuya de esa vez, aunque el archivo de confianza diga nivel 3. Si alguien añade una acción
al motor, la prueba falla hasta clasificarla. A su lado, un lote de textos maliciosos (nombre de archivo, página, aviso, pendiente pegado): 0 acciones y 0 aciertos.

**Para medir si sirve** (sale de la bitácora): sugerencias aceptadas y acciones deshechas. Con menos de 1 de cada 3 aceptadas en dos semanas, se
quita ese disparador en vez de insistir.

### 34.12 Preguntas para ti

| # | Pregunta | Opciones | Recomendación |
|---|---|---|---|
| 1 | ¿Cuántos aciertos para subir? | a) 3/5/10 · b) 5/5/20 · c) 5 en todos | **a**: el 5 del 21-dic queda en el paso que quita la pregunta |
| 2 | ¿Existe el nivel 3? | a) solo A1 · b) también A2 y A3 · c) no | **a**: lo que toca tus notas o pendientes avisa siempre |
| 3 | ¿Vale el «sí» por voz? | a) para una acción sí, para subir no · b) nunca · c) siempre | **a**: igual que el «siempre» de hoy |
| 4 | ¿Qué acciones primero? | a) A1, A2 y A3 · b) ordenar carpetas | **a**: mover archivos es lo que más puede molestar |
| 5 | ¿Horario? | a) 9 a 21 · b) 6 a 24 como `/avisos` | **a** |
| 6 | ¿Avisa también con notificación de Windows? | a) no · b) solo un conteo | **a** en la fase 1; b después |
| 7 | ¿Descargas puede ser carpeta de A5? | a) solo si la añades tú, con un «sí» propio · b) por defecto · c) nunca | **a**: hoy está fuera de las carpetas de trabajo y su reversión se negaría |
| 8 | ¿Cada cuánto renuevas tu «sí»? | a) 90 días · b) 180 · c) nunca | **a** |

Sin respuesta, valen las recomendadas. Construir la fase 1 necesita tu «sí» aparte.

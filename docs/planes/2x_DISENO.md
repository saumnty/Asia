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

## 12. Z5 · texto en vivo mientras escucha (💡 idea, 11-dic)

Hoy Z3 graba hasta un silencio, Enter o el tope (60 s) y solo entonces transcribe. La idea: ir mostrando en la ventanita
lo que va oyendo, como paso previo a los subtítulos de Z5 (sección 8) y útil también sin traducir.
- Cortar el audio por pausas (el VAD que ya hay) y transcribir cada tramo con el Whisper ya cargado; el texto de un
  tramo se añade al llegar y la respuesta de Asia sigue saliendo al final, con todo lo oído.
- Igual que Z3: sin audio en disco, lo oído es dato y no sale fuera sin autorizar ese envío.
- **Riesgo:** Whisper small en CPU tarda ~3 s por frase; con habla seguida el texto se atrasa. Medir el retraso con
  audio grabado antes de decidir (modelo más pequeño solo con tu "sí": es otra descarga).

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
| /imagen | Declarar OpenCV; modelo de visión y su descarga (**no aprobados, 11-dic**) | Fotos propias y `check_imagen` |
| Texto en vivo (Z5) | Nada para medir; un modelo menor solo si no basta | Retraso con audio grabado |
| Dispositivos (💡) | Qué dispositivos tengo; verificar licencia y mantenimiento de cada librería; el puerto para servir imágenes locales; PIN de la TV | Descubrimiento de solo lectura en mi red, sin dependencias nuevas aún |
| Duet (3.0) | Instalar SearXNG local (**no por ahora, 11-dic**) y, después, el acceso a Gmail (OAuth de solo lectura); el resto está decidido (13.8) | Hecho con búsqueda simulada y correos falsos; falta tu prueba a mano |

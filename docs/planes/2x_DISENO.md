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
ninguna de las dos piezas, tampoco en `abierto`. Si querías "solo en `abierto`" o un modo por proyecto, cambia esto
antes de implementar.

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

## 3. Decisiones para ti (si no respondes, la recomendada)

| | Pregunta | Recomendada |
|---|---|---|
| V1 | ¿Qué es "prohibido en modo confidencial"? | prohibido en `local`; en los otros pregunta, y lo local nunca entra |
| O1 | Si Obscura no admite un control de red externo | no integrarlo |
| O2 | ¿Obscura en el modo autónomo? | no |
| O3 | Subrecursos de otros sitios | bloquearlos en la primera versión |
| W1 | ¿Bare propio o `refs/vigia/*` en tu copia? | bare propio (ocupa disco aparte) |
| W2 | ¿Fetch sin nadie presente? | no; solo recordatorio |
| W3 | ¿Ejecutar pruebas del repo vigilado? | no hasta tener aislamiento real |

# Falta de Santiago · maratón 2.x del 15-dic

Rama `2x-maraton` (sin push, sin etiquetas). Todo lo nuevo va detrás de `asia_2_x`.

## Instalar o activar (nada se instaló solo)

| Qué | Para qué | Estado |
|---|---|---|
| `zeroconf` | mDNS en `/dispositivos` (nombre de instancia: sin él no se puede autorizar un aparato) | no instalado; solo ARP |
| `openpyxl` 3.1.5 | escritor XLSX (`core/x2/escritores.py`) | instalado y fijado en requirements.txt |
| `python-docx` 1.2.0 | escritor DOCX | instalado y fijado en requirements.txt |
| clave de Gemini | nivel 2 de `/preguntar` y `/subir` | tú la pones; hoy el nivel 2 solo existe si pides `"proveedores_2x": {"externos": ["gemini"]}` |

## Activar a mano (settings.json; no lo toqué)

- Nivel 2: `"proveedores_2x": {"externos": ["gemini"], "nombres": ["Santy", "Saucedo"]}` (tu nombre de la memoria se tapa solo).
- Dispositivos reales: `"dispositivos_2x": {"real": true, "redes_casa": ["192.168.1.0/24"], "mdns": false}`.
- Híbrido del Knowledge Manager: `"conocimiento_2x": {"hibrido": true}`.
- Texto en vivo en la reunión: `"texto_en_vivo_2x": true` (con `/silencio` y la reunión activa).
- Pulsar-y-hablar: `/pulsar on` usa Ctrl+Espacio; cambia con `"tecla_hablar_2x": "ctrl+f8"` o `"F8"`.

## Pruebas a mano

1. `/preguntar` y `/subir` con una pregunta que mencione tu nombre: la vista previa debe decir «el usuario»; la respuesta, tu nombre.
2. `/m` con una tarea que falle: si repite la misma edición, corta al 2.º intento y divide.
3. `/debate` sin `criterios=`: orden seguridad, costo, simplicidad, reversibilidad.
4. `/pulsar on`, mantener Ctrl+Espacio con Asia delante; con otra ventana delante o con una confirmación pendiente no debe oír.
5. `/dispositivos listar` con `real: true`: te pregunta antes de ejecutar `arp -a`; solo salen aparatos de tus redes.
6. `/programar en 10 minutos: …` y comprobar que sale solo; en `/silencio` sale al salir.
7. `/imagen foto.png ruido`.
8. `/saber buscar …` con el híbrido encendido.

## Diagnóstico de `/pulsar` (16-dic)

`/voz`, luego `/pulsar prueba` (pide tu sí). Mantén Ctrl+Espacio, habla y suelta; repite en silencio. Cada pulsación imprime el
micrófono, su frecuencia, si la tecla se vio y en cuántos ms, cuántos ms grabó, el nivel máximo (dBFS) y por qué paró; no se
envía nada al asistente ni se guarda audio. `/pulsar prueba off` sale. Pásame esa salida tal cual.

## Volver a probar a mano (lote del 15-dic, noche)

1. `/voz`, `/pulsar on` (la pregunta ahora dice «¿Enciendo la tecla para hablar en esta sesión?»): mantén Ctrl+Espacio, habla, suelta.
   Debe transcribir; si no oye nada, ahora dice «(No te oí…)». Luego Enter en vacío: la voz con Enter debe seguir andando.
   Si falla, dime qué sale en pantalla (el error exacto) y si usas Windows Terminal o la terminal de VS Code.
2. `crea un Excel con 3 frutas y sus precios` y `crea un Word con una carta de aviso`: te pregunta «¿Creo …?», dices sí y el
   archivo queda en `data/documentos/`. Repite el pedido: no pisa, crea `_2`.
3. `/debate ¿cómo respaldo Asia?`: ningún abogado habla del continente; no debe salir `<solución>`.
4. `/programar en 1 minuto: probar` y quédate en el prompt: el aviso sale por encima y sigue en el historial tras Enter.
5. Cierra una sesión corta y mira el resumen de la siguiente: solo debe nombrar lo que hiciste (si el modelo inventa algo, queda
   el resumen simple «Sesión de N mensajes…»).

## Conocido y sin arreglar

- «Asia delante» ya compara el PID (Asia y la cadena de intérpretes y terminales que la lanzó) además de la ventana donde dijiste `/pulsar on`; en Windows Terminal sigue valiendo cualquier pestaña de esa ventana. Sin probar a mano.
- La alternancia A-B-A-B de la guardia de `/m` solo puede saltar con más de 3 intentos por paso (`reparaciones` ≥ 3).
- Nivel 3 (Claude Code) sigue por `/delegar`; `/preguntar` no lo conecta.


## S+ · Laboratorio estático (16-dic, rama `splus`)

**Instalaciones hechas esta noche: ninguna.** Los lectores PE, APK, ELF y firmware son propios (Python estándar), así que `pefile` y
`androguard` no hacen falta. Los adaptadores de Ghidra, Frida y ARTEX son **simulados**: no tienen runner real. Registro de lo que
verifiqué en tu PC (solo lectura): `java` 24 instalado, `wsl` presente pero **WSL 1 no es compatible** con tu equipo y sin distribuciones,
`docker` no está, `winget` sí, 143,7 GB libres, ~6,6 GB de RAM libre, `ollama ps` vacío. Tu sesión no es administrador.

Fuentes y versiones salen de una búsqueda web (páginas de terceros): **confirma cada una en la página oficial antes de bajar**.

| Qué | Versión/licencia (por confirmar) | Tamaño | Necesita admin | Estado |
|---|---|---|---|---|
| Ghidra | 12.2 (oct-2026), Apache-2.0; requiere **JDK 25 completo** (tu `java` 24 no sirve) | ~0,5 GB + JDK ~0,2 GB | no | sin instalar; falta tu sí a la descarga |
| Frida | `frida` 17.26.x en PyPI, wxWindows Library Licence 3.1 | decenas de MB | no | **no se instala**: ejecuta el objetivo y el Laboratorio es solo estático |
| pefile / androguard | — | — | no | **innecesarios** (parsers propios) |
| WSL2 + Docker | WSL 1 no es compatible: hay que pasar a WSL2 y bajar Docker Desktop | ~0,5 GB + distro ~1 GB | **sí** | lo haces tú (comandos abajo) |
| ARTEX | `BaaRai/ARTEX`, AGPL-3.0, mirror en `C:\archivo_repos\BaaRai__ARTEX.git` (b130cff6) | imagen: sin verificar | sí (Docker) | solo después de Docker y de medir RAM |
| Modelo local sin censura | `huihui_ai/qwen2.5-coder-abliterate:7b` (Ollama, Q4_K_M ≈ 4,5 GB) o `Josiefied-Qwen2.5-7B-Instruct-abliterated-v2` (Apache-2.0 según su ficha) | ≈ 4,5 GB | no | sin descargar; elige cuál y verifica licencia en su ficha |

### Comandos exactos para lo que pide administrador (PowerShell **como administrador**)

```powershell
# 1) Actualizar WSL y pasar a WSL2 (tu equipo dijo que WSL 1 no es compatible)
wsl --update
wsl --set-default-version 2
wsl --install -d Ubuntu-24.04     # reinicia si lo pide; luego crea tu usuario Linux
wsl -l -v                         # VERSION debe decir 2

# 2) Docker Desktop (fuente oficial: docker.com; tamaño ~0,5 GB; licencia: gratis para uso personal)
winget install -e --id Docker.DockerDesktop
# reinicia, abre Docker Desktop una vez y acepta sus términos; verifica:
docker version
```

Cuando lo hagas, avísame: lo siguiente (no lo hago sin tu sí) es `docker pull` de ARTEX con su tamaño y hash dichos antes, una red de
Docker interna con salida **solo** a tus objetivos, y la medición de RAM de ARTEX + PostgreSQL + un modelo, uno a la vez.

Para Ghidra (sin admin), cuando des el sí: descargar el zip y el JDK 25 de sus páginas oficiales de GitHub / del proveedor del JDK,
comprobar el hash de la página de versiones, descomprimir en `C:\herramientas\ghidra\` y apuntar un `runner_ghidra` (sandbox sin red).

### Cómo se usa lo que ya está

- `/laboratorio binario <ruta>` · `/laboratorio apk <ruta>` · `/laboratorio firmware <ruta>` · `/laboratorio comparar <A> <B>`: estático,
  informe en `docs/laboratorio/` (carpeta ignorada por git). Fuera de las carpetas permitidas pide tu sí.
- `/laboratorio adaptadores` lista Ghidra/Frida/ARTEX y su estado (simulados).
- Objetivos autorizados para ARTEX: crea `data/laboratorio/objetivos.json` (ignorado por git), p. ej.
  `{"objetivos": [{"objetivo": "127.0.0.1", "permiso": "propio"}]}`. Algo público exige `"permiso": "documento"` con `documento` (ruta que
  exista), `fecha` (AAAA-MM-DD) y, si quieres, `hasta`.
- Frida queda apagado por política; encenderlo (`laboratorio_estatico.dinamico`) sería otra decisión tuya.

### Para el runner real (de la revisión de seguridad de Opus, 16-dic)

- `aislado`, `volumenes` y `red_limitada_a` hoy los **declara** el runner: el real debe sacarlos de `docker inspect`/`wsl`, nunca de
  constantes, y fijar la IP del objetivo (sin rebinding de DNS).
- En Windows `analyzeHeadless` es un `.bat` (pasa por cmd.exe): el runner debe copiar el archivo a un temporal con nombre neutro
  (su sha256) antes de pasarlo a Ghidra.
- Pendiente menor: leer el archivo con un solo `open` y `fstat` sobre ese handle (hoy hay un hueco TOCTOU entre el motor y el lector).


## Noche del 17-dic (rama `noche-17dic`): lo instalado y lo que te toca

Instalado (fuentes oficiales, sin administrador, sin tocar el PATH global):

| Qué | Versión · licencia | Origen y hash (SHA-256) | Dónde |
|---|---|---|---|
| Ghidra | 12.2 (build 20261016) · Apache-2.0 | github.com/NationalSecurityAgency/ghidra, release `Ghidra_12.2_build`; 2c2cd776db3c1f6a097ba418922378ac3649cadd5e844a6f5f088ae628a7be67 (el de la página de la versión); 543 MB | `C:\herramientas\ghidra\ghidra_12.2_PUBLIC` |
| JDK 25 | Eclipse Temurin 25.0.5.1+2 LTS · GPLv2 + Classpath Exception | api.adoptium.net / github.com/adoptium; 849d380ab0a64d9098e7d3a2de28beb73841c3b255c8284f019ccd8748c5eb5b (el de Adoptium); 135 MB | `C:\herramientas\jdk\jdk-25.0.5.1+2` |
| `huihui_ai/qwen2.5-coder-abliterate:7b` | modelo de terceros en Ollama (licencia por confirmar en su ficha) · 4,7 GB | `ollama pull` (Ollama verifica su digest) | Ollama; **solo** `/laboratorio explicar` |
| PyInstaller | 6.22.3 · GPLv2+ con excepción para programas propios | PyPI, en el `.venv` | `.venv` (no está en requirements.txt) |

Los zips quedaron en `C:\herramientas\_descargas` (puedes borrarlos: ~0,7 GB). La propia página de Ghidra/Adoptium dio el hash; no lo cotejé con una segunda fuente.

Para que Asia use Ghidra no hay que configurar nada (defectos `C:\herramientas\ghidra` y `\jdk`; se pueden cambiar con `laboratorio_estatico.ghidra_dir` / `.jdk_dir` en tu settings).

Lo que te toca probar:
1. `/laboratorio binario <tu .exe>` y luego `/laboratorio adaptador ghidra <tu .exe>` (pide tu sí; tarda ~2 min; mira que no deje procesos `java` colgados).
2. `/laboratorio explicar <informe de docs/laboratorio/>` (carga el modelo sin censura: ~1 min la primera vez; `ollama ps` debe quedar vacío a los 5 min).
3. ~~Decisión del cliente real de Claude~~: decidida el 17-dic, es `/delegar` (tu plan, sin API ni claves). Ver la sección siguiente.
4. Aviso: Ghidra no tiene cortafuegos del sistema (hacerlo pide administrador); Asia dice esto en cada resultado.
5. Sigue pendiente (administrador): WSL2 + Docker + ARTEX.
6. Si el pull de `huihui_ai` no te gusta, `ollama rm huihui_ai/qwen2.5-coder-abliterate:7b`.

## Noche del 17-dic (2), rama `proveedores-claude`: el cliente de Claude por tu plan

Hecho (simulado): `core/x2/claude_delegado.py` conecta el nivel 3 y la ruta «sensible y difícil» al runner de `/delegar` en modo **solo respuesta** (sin herramientas, sin repo, carpeta temporal vacía, tope de 180 s, sin secretos, rutas ni tu nombre; lo emocional, reuniones, memoria, modo local y etiquetas ajenas nunca salen). Nada de esto se probó con Claude Code de verdad.

Lo que te toca, en orden:
1. **Sesión propia del delegado** (una vez; si ya la iniciaste para `/delegar`, ya está): `.venv\Scripts\python.exe test\manual\check_delegar.py --iniciar-sesion`.
2. **Una llamada real e inocua** (gasta una llamada de tu plan; pregunta fija «7 por 8»; te pide escribir «si»): `scripts\x2\probar_claude_real.ps1`. Debe imprimir `Respuesta: 56` y `OK`. Si falla, pásame el mensaje (nunca lleva contenido). Lo que no pude verificar sin gastar: que `--tools ""` llegue vacío a `claude.exe` en Windows, que `--output-format text` devuelva solo el texto y que `--append-system-prompt` se acepte con `-p`.
3. **Encenderlo** (yo no toco tu `settings.json`): en `proveedores_2x.externos` añade `"claude"` (junto a `"gemini"` si lo usas): `"proveedores_2x": {"externos": ["claude"]}`. Sin eso no hay cliente y no sale nada. `claude_sensible_dificil: false` quita la ruta sin preguntar.
4. Probar a mano: `/subir codigo escribe una función que ordene una lista` (te enseña la vista previa y espera tu «sí»; tras él, `/maestro ejemplos` debe mostrar el ejemplo) y, con una pregunta con «confidencial» que el local no pueda responder, que vaya a Claude sin preguntar y **no** quede de ejemplo. Mira `logs/delegaciones.jsonl` y `logs/external_audit.jsonl`: llevan `origen: claude-code:solo-respuesta` y nunca el texto.
5. Sigue sin conectar: la respuesta a trozos (voz), el historial, el «modo abierto» del router y un nivel 3 que no sea código (2x_DISENO.md, 17.4 puntos 5 a 8).
6. **`/subir` sin Gemini** (cambio del 17-dic): si no hay cliente de Gemini, el código no sensible y solo tuyo (`/subir codigo …`, etiqueta «usuario») cae a Claude con vista previa y tu «sí»; la respuesta queda de ejemplo en `/maestro ejemplos`. Con Gemini conectado el orden sigue igual (primero 2, luego 3). Probar: `/subir codigo explícame qué hace un decorador en python` y responder «sí».
7. **Línea falsa en tus logs (no la borré):** la línea de `logs/external_audit.jsonl` de las **2026-12-17T12:57:21** (`claude-code`, tipos `sensible`+`usuario`, 35 caracteres, sin `origen`) y su par en `logs/permisos.jsonl` fueron una **prueba manual mía** (`test/manual/check_niveles.py` corrido a mano) con un **cliente falso**: **no se envió nada** a Claude ni a ninguna red, y no hubo gasto de tu plan. El script ya no escribe en tus bitácoras reales (commit `bc0aa26`). La línea de las 14:22 con `origen: claude-code:solo-respuesta` es tu prueba real.

## Noche del 17-dic (3), rama `cifrado`: cifrar y descifrar archivos

**No se instaló nada.** Tu «sí» a PyPI (`cryptography` o `argon2-cffi`) no hizo falta: `cryptography` 50.0.0 ya estaba en el `.venv`
(llega con `google-auth`) y trae AES-GCM y Argon2id. Solo la fijé en `requirements.txt` (`cryptography==50.0.0`).

| Librería | Versión | Licencia (verificada en los metadatos instalados) | Estado |
|---|---|---|---|
| `cryptography` (PyCA) | 50.0.0 | Apache-2.0 **o** BSD-3-Clause (a tu elección; sirve para uso personal y para distribuir) | ya instalada; fijada |
| `argon2-cffi` | — | MIT | **no se usó ni se instaló** |

Lo que te toca (nada se activa solo; todo va detrás de `asia_2_x`):
1. Pruebas a mano: `docs/planes/PRUEBAS_SEMANA.md`, «Cifrado (17-dic)».
2. Escribir en papel la contraseña maestra del llavero cuando lo crees: si la pierdes, pierdes el llavero entero.
3. Decisiones del diseño que quedaron por la recomendada: librería `cryptography`, originales que se conservan (borrar pide otro
   «sí» y solo vale para archivos), llavero con maestra: sí, tope 200 MB, y las claves de `settings.json` se sacan a Windows
   (decisión 13.I; `/cifra sugerir` solo lo recomienda).
4. Formato y script para abrir sin Asia: `docs/CIFRADO_FORMATO.md`.


## Laboratorio+ (18-dic, rama `laboratorio-plus`): lo que te toca

Nada se instaló ni se descargó. Todo va detrás de `asia_2_x`, simulado por defecto, sin tocar `settings.json`.

### 1 · Ingeniería inversa (diseño: `2x_DISENO.md`, sección 24)
| Tu «sí» | Cómo |
|---|---|
| Instalar Frida (en la VM de análisis, no en tu PC) | `scripts\x2\lab\instalar_re.ps1 -Version <x.y.z> -VersionTools <x.y.z>`: simulacro por defecto; con `-Aplicar` baja a una carpeta de espera, te enseña tamaño y SHA-256 y pide escribir `SI`. Confirma antes versión y licencia en PyPI (wxWindows 3.1 según búsqueda de terceros). |
| Una VM o emulador **sin red** | tu Windows 11 Home no trae Hyper-V ni Windows Sandbox (sin verificar): VirtualBox, VMware Player o el emulador de Android Studio; instalarlos es tu decisión |
| Cada objetivo | anótalo en `reversa.objetivos` de tu settings (por ruta o `sha256`, `"permiso": "propio"` o `"documento"`) |
| Preparar el paquete | `/laboratorio dinamico C:\ruta\mi.exe` (o `.apk`): copia con nombre neutro + manifiesto en `data\laboratorio\dinamico\<sha8>\`; **no ejecuta nada** |
| Correrlo | dentro de la VM, tras leer el script: `frida_en_vm.ps1 -Paquete <carpeta> -ConfirmoVM` (APK: `-PaqueteAndroid com.x.app`; `frida-server` lo pones tú en el emulador) |

### 2 · Modelo sin censura (sección 25)
Reservado por código a `/laboratorio explicar`. Pendiente de tu «sí»: (a) **cuál y qué peso definitivos** (hoy `huihui_ai/qwen2.5-coder-abliterate:7b`,
~4,7 GB, que ya bajaste el 17-dic; licencia por confirmar en su ficha), (b) medir RAM y tiempos con él **solo** cargado (`ollama ps` vacío
antes y después; no lo medí), (c) dejarlo o `ollama rm huihui_ai/qwen2.5-coder-abliterate:7b`.

### 3 · Shannon (KeygraphHQ, AGPL-3.0)
Solo mirror de lectura en `C:\archivo_repos` (verificado el 18-dic: existe, `ccd96a2…`). No se ejecuta ni es punto a implementar.

### 4 · Cloudflare (sección 26) · todo simulado; nada tocado en tu cuenta
| Tu «sí» | Cómo |
|---|---|
| Cuenta de Cloudflare y dominio | tú; se dice antes si cuesta |
| Instalar `cloudflared` | `scripts\x2\cloudflare\instalar_cloudflared.ps1` (simulacro; `-Aplicar` pide `SI`; confirma versión y tamaño en su página de releases) |
| Túnel | `crear_tunel.ps1 -Host_ asia.tudominio.com` (simulacro; `-Aplicar` abre tu navegador para iniciar sesión **tú**) |
| Access con MFA | `access_politica.ps1 -Host_ … -Correo …` imprime la política; `-Aplicar` usa `CLOUDFLARE_API_TOKEN` y `CLOUDFLARE_ACCOUNT_ID` de tu entorno (nunca como argumento). Campos de la API **sin verificar** |
| Qué acciones remotas | `"cloudflare_2x": {"activo": true, "dominio": "…", "access_correo": "…", "acciones": ["estado"]}` (lista fija: `estado`, `preguntar`, `recordatorio`) |
| Tope de AI Gateway | `"ai_gateway": {"usd_dia": 0.5, "peticiones_dia": 20, "por_funcion": {"debate": 0.2}}`; sin esto no sale nada. Workers AI: `"workers_ai": true` |
| MCP de Cloudflare | `"mcp": true`; solo lectura; instalar el servidor pide tu sí aparte |
| Worker | `worker_avisos.js` + `wrangler.toml.ejemplo` (copia fuera del repo; secretos con `wrangler secret put`) |
| Secreto de la entrada remota | variable de entorno `ASIA_REMOTO_SECRETO` (≥ 32 caracteres), nunca en settings |
**No funciona todavía de punta a punta:** falta el servidor HTTP de la entrada remota y los clientes reales (ver sección 26).

## Laboratorio ARTEX + Camelot (18-dic, rama `lab-artex-runbook`): lo que te toca

Nada se instaló ni se descargó; `settings.json` sin tocar. Todo va tras `asia_2_x` y **simulado por defecto**. Los pasos viven en un solo
sitio: `docs\laboratorio\ARTEX_RUNBOOK.md` (si algo cambia, se edita ahí).

### Decisiones pendientes tuyas
| Decisión | Qué hay que saber |
|---|---|
| **Qué proveedor de cerebro usar en ARTEX** | Hoy: Ollama local con `qwen3-ctx16k` (4B, contexto 15 K en su perfil LLM). Con Gemini o Claude, el texto de la prueba (objetivo, páginas de Camelot, hallazgos) sale a ese proveedor: decide si te vale con un objetivo tuyo y aislado. La clave se pone **en la IU de ARTEX**, nunca en Asia ni en logs; Asia no la lee. Dime cuál y lo anoto aquí. |
| **¿Asia también lanza la tarea por la API de ARTEX, en vez de a mano?** | Hoy no: Asia solo enciende, verifica y apaga; la tarea la creas y lanzas tú en la IU (guía: `/laboratorio artex guia`). Lanzarla desde Asia exigiría hablar con la API de ARTEX (su token propio, un permiso nuevo de red local y un adaptador nuevo). Recomendado: seguir a mano hasta que el flujo te salga sin fallos dos veces. |

### Para que corra de verdad (lo pones tú)
1. En tu `config\settings.json`: `"laboratorio_artex_2x": {"real": true}` (con `asia_2_x` ya encendido). Sin eso, `/laboratorio artex preparar` y `apagar` solo imprimen lo que harían.
2. Una sola vez, el modelo con contexto (manual, en el runbook, «Antes de nada»): `ollama create qwen3-ctx16k -f C:\lab\Modelfile.qwen3-ctx16k`.
3. Si quieres no contestar «sí» a cada comando: `/laboratorio artex aprobar` (te enseña los comandos y pide un «sí»). Vale solo para los comandos **literales** del runbook en ese momento: si cambias un paso, vuelve a preguntar hasta que repitas `aprobar`. `/laboratorio artex revocar` lo quita. Nunca cubre: otros comandos o rutas, `config\settings.json`, push, instalar o descargar, ni red hacia fuera de la PC. Parar Ollama siempre pregunta.
4. Cada ejecución real queda en `logs\artex_lab.jsonl` (fecha, paso, comando, resultado, quién lo permitió) y, si fue por el permiso por adelantado, también en `logs\permisos.jsonl`.

### Cosas que conviene que sepas
- `docker compose … up -d --build` (ARTEX) puede **bajar imágenes base**: por eso `artex-up` lleva `auto=no` y SIEMPRE te pide «sí», aunque hayas hecho `aprobar` (decisión de la revisión Opus 5.5). La aprobación también cambia si editas `compose.yml`, `docker-compose*.yml` o el `.env` de esas carpetas.
- `OLLAMA_HOST=0.0.0.0` deja la API de Ollama sin contraseña visible en tu red local: limítalo con el firewall en redes ajenas.
- La comprobación de Camelot usa `docker run --pull=never … curlimages/curl`: si esa imagen no está en tu equipo, falla en vez de bajarla (`docker pull curlimages/curl` lo haces tú).
- Si Ollama ya estaba corriendo sin `OLLAMA_HOST=0.0.0.0`, Asia no lo reinicia: la comprobación 6 fallará y te lo dirá; ciérralo y repite.
- El runbook entra al repo (excepción en `.gitignore`): lleva `C:\lab`, nombres de contenedor y puertos locales, ninguna clave. Revísalo antes de un push.
- Pendiente de probar a mano con tu Docker real: nada de esto se corrió contra Docker/Ollama de verdad (solo pruebas con un ejecutor falso).

## Auditor del pentester (18-dic, rama `lab-artex-auditor`): lo que te toca

`/laboratorio artex auditar [carpeta|api]`: solo lectura, tras `asia_2_x`, simulado por defecto (mismo ajuste `"laboratorio_artex_2x": {"real": true}`).

### Decisiones pendientes tuyas
| Decisión | Qué hay que saber |
|---|---|
| **¿Tope de rondas local↔auditor antes de escalar?** | Hoy 3 (`"rondas_max"` en `laboratorio_artex_2x`, entre 1 y 10). Recomendado 2-3: más rondas con el modelo de 4 B rara vez cambian el resultado. Un informe SÓLIDO reinicia la cuenta (por `"proyecto"`, hoy «camelot»). |
| **¿Qué clases se permiten escalar a nube?** | Hoy **ninguna** (hasta que decidas; revisión Opus). Recomendado: SQLi, IDOR, XSS y config Spring; **auth/sesiones no** (su tráfico lleva credenciales y tokens). Se fija con `"escalar_clases": ["sqli", "idor", "xss", "spring"]`. Asia nunca cambia el cerebro del pentester: solo escribe «requiere cerebro de nube para X» y tú cambias el perfil LLM a mano. |

### Cosas que conviene que sepas
- **El formato de datos de ARTEX se supuso**: `C:\lab\artex-src\data` no existía al escribir esto (aún no corriste nada). El lector acepta informe `.md`, cobertura `*coverage*.json` y trazas en HAR / JSON / JSONL (petición+respuesta anidadas, planas o `req`/`resp` en texto crudo), y por la API `GET /api/tasks`, `/api/report?task=`, `/api/tasks/{id}/coverage` y `/api/traffic/export/har`. Si tu ARTEX deja otra forma, dime qué archivos hay y se ajusta.
- La API local pide sesión: pon tu token en la variable de entorno `ARTEX_API_TOKEN` (Asia no lo guarda ni lo anota). Cada lectura de la API te pregunta «sí» (es red, aunque sea tu máquina).
- Al delegado (Claude Code, tu plan) solo va un resumen estructurado, un solo llamado por auditoría y con tu «sí»: por clase, lo que el informe afirma, el nivel de evidencia y 2 renglones «método ruta → estado»; nunca cuerpos, cabeceras, cookies ni claves. Tope de su respuesta: `"tope_tokens"` (700 por defecto).
- El veredicto del código solo puede empeorar con el delegado, nunca mejorar; si el delegado no contesta, el veredicto sale marcado «provisional».
- Cruce con el código: `/laboratorio fuente <carpeta de Camelot>` primero; el informe `fuente-*camelot*.md` más nuevo se usa solo (o fija `"fuente"` / `"proyecto"`).
- Los informes `docs/laboratorio/auditoria-*.md` están protegidos: otras herramientas de Asia no los crean ni los pisan.
- Nada se probó contra un ARTEX real (solo pruebas con datos inventados).
- Revisión de seguridad (Opus 5.5): arreglados la redirección de la API (ya no se sigue; el token solo viaja al puerto 8787), credenciales en ejemplos, citas/pistas con órdenes o URLs, ReDoS de XSS, JSON profundo, junctions/enlaces duros, rondas por tarea nueva y escalación sin clases por defecto. **Queda sin arreglar** (baja): con un «sí» tuyo, otra herramienta podría mover la carpeta `docs/laboratorio` y reescribir un `auditoria-*.md`; mover o borrar esa carpeta no está protegido como config/ y memory/.

## Auditor con la API real (rama auditor-api-real): FALTA TU TOKEN
- **Bloquea el PUNTO 2 (fixtures reales)**: la API de ARTEX en http://127.0.0.1:8787 responde 401 sin token y `ARTEX_API_TOKEN` no está en el entorno. No hay token estático: es un **JWT** que da `POST /api/auth/login` con la contraseña de admin que pusiste al inicializar ARTEX (dura 7 días; ver `docs/laboratorio/ARTEX_API.md`).
- Cómo sacarlo sin pegarlo en ningún archivo ni en el chat (PowerShell): `$r = Invoke-RestMethod -Method Post http://127.0.0.1:8787/api/auth/login -ContentType application/json -Body (@{password = Read-Host 'Contraseña de ARTEX'} | ConvertTo-Json); $env:ARTEX_API_TOKEN = $r.token`. Si el login pide otro nombre de campo, míralo en `server/auth.go:652` de la fuente. Luego abre Claude Code desde esa misma ventana para que herede la variable.
- Con eso se capturan lista de tareas, informe, hallazgos, cobertura y trazas de la tarea de Camelot como fixtures redactados y se siguen los PUNTOS 3 y 4.


## 20-dic (rama `laboratorio-revisar`): lo que te toca

Nada se instaló; `settings.json` sin tocar. Todo tras `asia_2_x` y simulado salvo `"laboratorio_artex_2x": {"real": true}`.

| Qué | Cómo |
|---|---|
| Probar la corrida nueva | `/laboratorio artex correr app` (solo lanza una tarea nueva y espera) o `/laboratorio revisar C:\Projects\Camelot --nueva`. Antes, en la IU de ARTEX debe existir el perfil de modelo **«Asia»** y la empresa **«Camelot-lab»** (Asia no los crea). Te pide «sí» a abrir Docker, levantar Camelot y ARTEX, conectar la red, el login, **crear la tarea** y, al final, a apagar lo que prendió. Gasta tu modelo mientras corre (tope de espera 30 min). |
| Probar `/laboratorio artex preparar` | ahora acepta las carpetas del registro (`C:\lab\camelot`, `C:\lab\artex-src`). |
| Ver las 4 clases nuevas | una revisión sin evidencia de SSRF/path traversal, deserialización/RCE, carga de archivos y secretos en respuestas sale en PARCIAL; las pistas para ARTEX están en el informe. |
| Fusionar ramas | `main` sigue en v2.0 (ec37d25). Lo posterior vive en `laboratorio-revisar` (la más completa) y, aparte, `maraton-2x` y `avatar-boxer`. Nada se fusionó ni se subió: el push y la fusión los haces tú. |
| Avatar bóxer (rama `avatar-boxer`) | sin probar por ti. |
| Brave real (probado 20-dic; rama `x2-conectar`) | falta tu `BRAVE_API_KEY` (variable de entorno), precio y condiciones y la prueba: `scripts\x2\probar_brave_real.ps1` (1 consulta de las 1000 gratis). |
| OpenRouter real (probado 20-dic; rama `x2-conectar`) | tu `OPENROUTER_API_KEY` (variable de entorno) y tu «sí»: `scripts\x2\probar_openrouter_real.ps1` (solo `:free`, 0 USD; el techo de 50 pedidos al día es un supuesto: confírmalo en tu cuenta). |
| Gemini CLI por tu plan (rama `x2-conectar`) | corre `scripts\x2\instalar_gemini_cli.ps1` (instala por npm: tu «si») e `scripts\x2\iniciar_sesion_gemini_cli.ps1`, pon las líneas en `config\settings.json` a mano y apaga el uso de tus datos (`docs\GEMINI_CLI.md`); filas K de PRUEBAS_SEMANA |
| `/bots` (rama `x2-conectar`) | prueba las filas G de PRUEBAS_SEMANA: usa tu modelo local; si quieres un bot con credencial, se declara a mano en `bots_2x` (solo el nombre de la variable). |
| Z5 traducción en vivo (rama `x2-conectar`) | pon `"traduccion_en_vivo_2x": true` tú mismo, abre un video en inglés y `/silencio`; Whisper y qwen3 conviven en RAM (avisa antes). Filas H. |
| `/laboratorio revisar` por tipo | para un proyecto Flutter o Android: `/laboratorio revisar <carpeta> [--apk <archivo>]`; Ghidra pide un «sí» por cada librería nativa tuya. Frida sigue pendiente (emulador o VM). |
| Shannon | solo la fila deshabilitada y la lista de lo que falta (docs/laboratorio/REVISAR.md); no se conecta. |


## Escritorio, servidor, aprendizaje, contador, bots y cortafuegos (21-dic, rama `x2-escritorio`)

Nada se instaló, no hay push, `settings.json`, `defaults.json` y `config/apps.json` sin tocar. Todo detrás de `asia_2_x`.

| Qué | Cómo |
|---|---|
| Probar la app | `/escritorio` (te pide «sí» para encender el servicio en 127.0.0.1:8765, abre la app en su ventana y trae un código de un solo uso). `/forma boxer` y `/forma orbe`. |
| Avatar bóxer real | decides si pones `vendor/three.module.min.js`, `vendor/GLTFLoader.js` y `modelo/boxer.glb` en `core/x2/escritorio_web/` (LEEME.txt). Hoy sale un marcador que lo dice. La rama `avatar-boxer` (Blender) no está fusionada. |
| Ventana propia | `scripts\x2\instalar_pywebview.ps1` (sin `-Si` solo informa; con `-Si` instala pywebview con pip). Luego `.venv\Scripts\python.exe -m core.x2.escritorio_ventana`. |
| Red local | solo si pones `"servidor_2x": {"red_local": true}` (y, opcional, `"puerto"`); Asia pregunta un segundo «sí». Va sin cifrar (HTTP): solo en una red tuya. `/servidor dispositivos` y `/servidor revocar <id|todos>`. |
| Autoaprendizaje | sigue apagado: `"aprendizaje": {"activo": true}` lo enciendes tú. Opcional: `"aprendizaje_2x": {"confirmar": true, "min_fuentes": 2}`. El verificador necesita `openrouter` (o gemini-cli/gemini) en `proveedores_2x.externos`; sin él no se propone ningún hecho. |
| Tope de Claude | opcional: `"claude_tope_2x": {"dia": 20, "semana": 80, "aviso": 0.8}` (esos son los valores si no pones nada). Ve el conteo en `/proveedores`. No es el contador de tu plan: Claude Code y el chat de Claude gastan del mismo plan. |
| Bots con nube | `/bots nube critico on` (OpenRouter :free, temas no sensibles, con tu «sí»). |
| Cortafuegos de Ghidra | PowerShell **como administrador**: `.\scripts\x2\firewall_ghidra.ps1` (crea), `-Estado` (mira), `-Quitar` (deshace). |
| Decepticon | espejo archivado (344 MB), no se ejecuta. Si quieres su benchmark: pregúntame antes (tamaño y licencia sin verificar). |

# /laboratorio revisar — revisión a fondo con todo a la vez

`/laboratorio revisar <carpeta_codigo> [--objetivo URL]` (detrás de `asia_2_x`; simulado hasta que pongas `"laboratorio_artex_2x": {"real": true}`).
Código: `core/x2/lab/revisar.py`. No duplica nada: llama a lo que ya había.

| Paso | Reusa | Permiso |
|---|---|---|
| a. Código | `fuente_cmd.analizar_con_permiso` + `fuente_cmd.guardar` (= `/laboratorio fuente`) | leer carpeta, escribir `fuente-*.md` |
| b. ARTEX | `auditor.analizar_artex` (= `/laboratorio artex auditar`, API real, solo GET, token en `ARTEX_API_TOKEN`) | leer la API local |
| c. Cruce | `auditor_cruce.cruzar` / `hallazgos` / `clase_de` | — (usa el texto del paso a en memoria) |
| d. Segunda opinión | `auditor_delegado.pedir` con el proveedor seguro | enviar (un «sí») |
| e. Informe | `revisar.guardar` → `docs/laboratorio/revision-*.md` | escribir archivo nuevo |

## Veredicto: de dónde sale
El informe trae una tabla con la parte de **código**, la de **ARTEX** y la de la **segunda opinión**; el veredicto único es el peor de los tres.
- Código: HUECO si halló algo (alta/media) que ARTEX no vio (incluye lo que ARTEX reconoce no haber probado); PARCIAL si quedan clases sin evidencia en ninguno de los dos; si no, SÓLIDO.
- ARTEX: `auditor_informe.veredicto_codigo` (evidencia por clase en las trazas).
- Segunda opinión: solo puede **empeorar**; un riesgo que señale y que los otros pasaron baja SÓLIDO a PARCIAL como mínimo.
- Sin ARTEX nunca es SÓLIDO. Sin segunda opinión, queda «provisional».

## Qué sale hacia la segunda opinión (y qué no)
Solo el resumen estructurado: por clase, lo que ARTEX afirmó, el nivel de evidencia y un par de renglones «método ruta → estado», más título y gravedad de los hallazgos del código.
**Nunca**: tráfico crudo, el código ni rutas/líneas/fragmentos, tu nombre, el token de ARTEX, claves. Antes de salir pasa por el filtro de secretos, rutas absolutas, `sin_nombre` y un barrido del token/JWT.
**Proveedor**: solo Claude por `/delegar` (no entrena con los datos): el `cliente_nivel3` de `claude_delegado` (lista permitida: nombre «claude-code», no local; un callable cualquiera no vale) (hay que pedir `"claude"` en `proveedores_2x.externos`). Gemini (nivel 2) u otro que entrene **jamás**; sin proveedor seguro, el veredicto sale sin segunda opinión y el informe lo dice.

## Si falta algo
ARTEX apagado, sin token (`ARTEX_API_TOKEN`), sin permiso o sin informe: la parte de código sale igual y el informe lista en «Qué quedó sin cubrir» lo que faltó. No revienta.
**Si el arrancador no logra dejar ARTEX prendido** (Docker no abre, `up` falla, no responde): la revisión **no consulta la API**; lo dice una sola vez («Qué quedó sin cubrir») y sigue con el código.
**Sin ARTEX, la segunda opinión igual sale** (con tu «sí» y el aviso de que no lleva evidencia dinámica): solo título y gravedad de los hallazgos del código y la línea «ARTEX no se pudo consultar». El veredicto único queda en PARCIAL como máximo.
**Por qué la misma carpeta puede dar SÓLIDO en el código y PARCIAL antes** (Camelot, 19-dic vs 20-dic): el código era idéntico (mismo hash, 0 hallazgos graves). El 19-dic ARTEX sí dio datos y cinco clases (SQLi, IDOR, auth/sesiones, XSS, config Spring) quedaron sin evidencia en ambos lados → el código salió PARCIAL por ese cruce. El 20-dic ARTEX no respondió, no hubo cruce y el código solo (sin hallazgos graves) dio SÓLIDO; el veredicto único fue PARCIAL por el tope «sin ARTEX no es SÓLIDO». Ambos son correctos; ahora el informe lo explica en la fila del código.

## Ganchos (pendientes, ya con su sitio)
1. **Corrida fresca de ARTEX antes de auditar**: YA existe con `--nueva` (ver «Corrida nueva de ARTEX»). Sin `--nueva`, `revisar.corrida_fresca(brain, objetivo)` solo avisa que no lanza nada. Para enchufarla: pon `brain.corrida_fresca_artex = fn(objetivo) -> (bool, aviso)` (debe pedir su propio «sí» al motor, no tocar `config\settings.json` ni devolver tokens). El `--objetivo` ya se valida (http/https, sin usuario ni consulta) y se anota en el informe.
2. **Análisis de binario / apk / firmware según el tipo de objetivo**: `revisar.tipo_de_objetivo(ruta)` detecta el tipo por contenido y `revisar.ANALIZADORES` es la tabla tipo → función `fn(brain, ruta, engine, ask) -> (resultado, motivo)`. Hoy solo existe `"codigo"`; para otros tipos el comando te manda a `/laboratorio apk|binario|firmware`, que ya tienen sus lectores. Falta definir cómo se cruzan sus hallazgos con las clases de ARTEX.

## Arranque automático de herramientas (arrancador)

`core/x2/lab/arrancador.py` deja prendida la herramienta que la revisión necesita. **Con `asia_2_x` y `"laboratorio_artex_2x": {"real": true}`**; en simulación solo lo describe. Cada acción real lleva tu «sí» por el motor de permisos.

Flujo (ARTEX hoy):
1. Salud (`GET http://127.0.0.1:8787/api/health`). Si responde 2xx/3xx → no toca nada y no apagará nada al final.
2. Si no responde: ¿Docker responde (`docker info`, solo lectura)? Si no, **tu «sí»** y abre Docker Desktop (ver «Dónde busca Docker Desktop»); espera `docker info` hasta 180 s.
3. **Tu «sí»** → `docker compose -f docker-compose.yml -f docker-compose.desktop.yml up -d` en `C:\lab\artex-src`; espera la salud hasta 120 s (cada 5 s).
4. Si sigue vacío/000: **tu «sí»** y un solo `restart`; otra espera de 120 s. Si no responde, avisa y la revisión sigue solo con el código.
5. Token: si `ARTEX_API_TOKEN` falta o `GET /api/tasks` da 401/403 → **tu «sí»**, usuario y contraseña con **entrada oculta** (`core/x2/secreto.py`; sin terminal no se pide y se avisa), UN `POST /api/auth/login` a 127.0.0.1 (sin proxy ni redirecciones, un solo intento: respeta el límite de intentos de ARTEX) y el JWT queda solo en la variable `ARTEX_API_TOKEN` **de este proceso**: nunca en disco, bitácora, informe ni mensaje; los procesos que lanza Asia (docker) no lo heredan (`entorno_limpio`). Si la API lo rechaza, se quita.
6. Al terminar la revisión (aunque algo falle): se borra el token que Asia puso y se pregunta **«¿apago lo que prendí?»**: `docker compose stop` de la herramienta (solo si la levantó Asia) y, aparte, `docker desktop stop` (solo si Asia abrió Docker Desktop). Si dices que no, queda prendido.

### Dónde busca Docker Desktop
En este orden, y solo vale un archivo llamado `Docker Desktop.exe`: 1) la ruta que fijes en settings `"laboratorio_artex_2x": {"docker_desktop": "C:\\…\\Docker Desktop.exe"}` (opcional; el permiso te muestra la ruta usada); 2) el registro (solo `HKLM` `SOFTWARE\\Docker Inc.\\Docker\\1.0`); 3) `%ProgramFiles%\\Docker\\Docker`; 4) `%LOCALAPPDATA%\\Programs\\DockerDesktop`; 5) deducida de `docker` en el PATH subiendo de `resources\\bin`; 6) si no está, `docker desktop start` (CLI reciente).

Revisión de Opus 5.5 (arreglada): el arranque se registra antes de la primera acción (Ctrl+C o un error raro igual borran el token y ofrecen apagar); `ARTEX_BIND_ADDR=127.0.0.1` se fuerza en up/restart/stop (`Herramienta.bind_env`; el entorno gana al `.env` del compose); si el contenedor o Docker Desktop ya corrían (aunque no respondieran) no se ofrece apagarlos; el stderr de docker no entra al informe; la fila solo acepta `127.0.0.1` y carpetas dentro de `C:\lab` aun por enlaces; el token que ya tenías se te devuelve.

Seguridad: los comandos salen de la fila del registro, nunca de texto libre; la fila se valida (carpeta dentro de `C:\lab`, `.yml` sueltos sin rutas, salud solo `http://127.0.0.1|localhost:puerto`, login `/api/…`) y, si no vale, no arranca nada. Nada abre puertos ni sale de 127.0.0.1. Bitácora: `logs/arrancador_lab.jsonl` (fecha, acción, resultado; sin salidas, usuario, contraseña ni token).

### Sumar una herramienta (Shannon y las demás — sin conectar aún)

Una fila en `arrancador.REGISTRO` (o `arrancador.registrar(...)` desde su módulo), por ejemplo:

```python
arrancador.registrar(arrancador.Herramienta(
    nombre="shannon", carpeta="C:/lab/shannon", archivos=("docker-compose.yml",), contenedor="shannon-1",
    salud="http://127.0.0.1:PUERTO/ruta-de-salud", login=""))        # login="" = no necesita token
```
Luego llamar `arrancador.asegurar(brain, "shannon", engine, ask)` donde esa herramienta se use, y pasar el `Arranque` a `arrancador.cerrar(...)` (como hace `revisar`). De fábrica están **ARTEX y Camelot** (Shannon solo como fila deshabilitada, ver abajo); una prueba lo garantiza.

Pruebas: `test/test_lab_arrancador.py` (mundo falso: nunca toca Docker, red ni settings reales).

### Camelot en el registro (20-dic)
Fila `camelot`: carpeta `C:\lab\camelot`, archivo `compose.yml` (no `docker-compose.yml`), red interna `camelot_lab` (no sale a internet, no publica puertos). Como no tiene URL de salud, su salud es **«el contenedor `app` está arriba»** (`docker compose ps -q --status running app`). Al terminar, `arrancador.cerrar` te pregunta si apaga lo que Asia prendió (solo eso). La primera subida puede construir la imagen (hasta 15 min de tope para el `up`).

### Las carpetas del registro cuentan como permitidas (20-dic)
`core/laboratorio/reporte.repos_permitidos` suma, con `asia_2_x`, la carpeta de cada fila VÁLIDA del registro (hoy `C:\lab\artex-src` y `C:\lab\camelot`) a `laboratorio_repos` (solo C:\Asia). No abre rutas arbitrarias: una fila que no pasa `invalida` (carpeta fuera de `C:\lab`, etc.) no suma nada, y las subcarpetas y el padre `C:\lab` siguen sin valer.

### Corrida nueva de ARTEX (20-dic): `/laboratorio artex correr <objetivo> [<carpeta_codigo>]` y `/laboratorio revisar <carpeta> --nueva`
Módulo `core/x2/lab/corrida.py`. SIMULADO salvo `asia_2_x` + `"laboratorio_artex_2x": {"real": true}`.
1. **Solo objetivos de la lista autorizada** (`corrida.OBJETIVOS`): hoy solo `app` (`http://app:8080`, dentro de `camelot_lab`). Lo que escribas es una clave de esa lista (su nombre o su URL exacta); nada se convierte en host ni orden.
2. Arranca Camelot y ARTEX con el arrancador (tu «sí» en cada acción), conecta ARTEX a la red `camelot_lab` (`docker network connect`, con «sí») y busca por la API el perfil **«Asia»** y la empresa **«Camelot-lab»** (no los crea: si faltan, se detiene y lo dice).
3. **Tu «sí» antes de lanzar**: `POST /api/tasks` con cerco `Allow · Domain (exact)` = `app`, perfil y empresa. El endpoint está documentado en `ARTEX_API.md` («Crear una tarea»).
4. Espera a que la tarea termine (`GET /api/tasks/{id}`): tope de 30 min, sondeo cada 20 s. Si no termina o queda en pausa, lo dice, **no audita una tarea vieja en su lugar** y no ofrece apagar nada (apagar mataría la tarea).
5. Con carpeta de código (o con `revisar --nueva`) encadena la revisión normal sobre esa tarea (la última de ARTEX). `--objetivo` con `--nueva` solo acepta un objetivo autorizado.
Pruebas: `test/test_lab_corrida.py` (API y Docker falsos).

### Clases del cruce (20-dic): 9
SQLi, IDOR, auth/sesiones, XSS, config Spring y, nuevas, **SSRF/path traversal**, **deserialización/RCE**, **carga de archivos** y **secretos en respuestas** (los 4 riesgos que trajo la segunda opinión). Cada una tiene su evidencia en las trazas (`auditor_clases.PAYLOAD`), su tema para cruzar con `/laboratorio fuente` (`auditor_cruce.TEMAS`), su pista con cadenas inocuas para ARTEX (`auditor_informe.PISTA_BASE`) y reglas en `/laboratorio fuente` (SSRF, path traversal y deserialización ya existían; se sumaron las categorías `carga-archivos` y `secretos-respuesta`). Efecto esperado: una revisión sin evidencia de estas cuatro baja a PARCIAL aunque antes diera SÓLIDO.

### Shannon: fila deshabilitada (20-dic)
`arrancador.DESHABILITADAS["shannon"]`: NO está en el registro, no se puede arrancar y `asegurar` responde con lo que falta: su compose real revisado y fijado en `C:\lab\shannon`, el puerto/URL de salud en 127.0.0.1, su forma de login (si pide sesión), una red interna que no salga a internet y la revisión de seguridad de Opus 5.5 sobre esa fila. Sigue como mirror de solo lectura (AGPL-3.0; `docs/planes/SHANNON_NOTA.md`).

### Título de la terminal (20-dic)
Tras llamar a Claude Code (`/delegar` o segunda opinión) el título de la pestaña ya no queda en «claude»: `delegar.titulo_terminal` lo guarda antes y lo restaura al terminar, también si falla (Windows; sin consola no hace nada).

### Arreglos de la revisión de Opus 5.5 sobre la corrida nueva (20-dic)
- Con `--nueva` solo se audita la tarea que se lanzó: si la «última tarea» de ARTEX es otra, no se audita.
- Antes del `up`, el arrancador comprueba el compose de Camelot con `docker compose config --format json`: sin puertos publicados y con todas las redes `internal: true`; si no se puede comprobar, no lo levanta.
- El token de `corrida.Api` solo viaja al puerto 8787; un Ctrl+C durante la espera no ofrece apagar ARTEX con la tarea viva.
- El cerco «Allow · Domain (exact)» es una lista de permitidos en ARTEX (con reglas allow, los activos que no coinciden se rechazan: `db/asset_intercept_match.go`); no frena la red de los workers, que sigue siendo la del contenedor de ARTEX.
- Conocido y sin cambiar: los regex nuevos de evidencia pueden dar algún falso «probado» (p. ej. una IP tipo `10.5` en un cuerpo, o `access_token` en la respuesta de un login), y `repos_permitidos` permite `C:\lab\artex-src` entero (incluye su `data/`).

### Por tipo de proyecto (20-dic, rama `x2-conectar`)

`/laboratorio revisar <carpeta> [--apk <archivo.apk>]` mira la carpeta y decide (`core/x2/lab/revisar_tipo.py`):

| Tipo | Cómo se reconoce | Qué se revisa |
|---|---|---|
| web | `package.json` (sin react-native/expo), `index.html`, Flask/Django/FastAPI, Spring web, PHP/Rails/Go | código + ARTEX + Claude (como siempre) |
| Android | `com.android.application` en un `build.gradle`, `AndroidManifest.xml`, React Native/Expo/Capacitor | código + APK compilado + Ghidra en tus librerías nativas + Claude |
| Flutter | `pubspec.yaml` con `flutter:` (gana a Android y a web: Flutter trae carpetas `android/` y `web/`) | igual que Android, con el aviso de Dart AOT |
| no reconocido | ninguna señal | como hasta hoy (código + ARTEX + Claude): no se cambia lo que ya funcionaba |

- **ARTEX no se ofrece** en un proyecto móvil (es un pentester web): no se prende Docker, `--nueva` no lanza nada y el informe lo dice.
- **El APK**: el de `--apk <ruta>`, o el más reciente de release que haya en `build/app/outputs`, `app/build/outputs` o `android/app/build/outputs`. Se lee con el mismo lector y los mismos permisos que `/laboratorio apk`; no se instala ni se ejecuta.
- **Ghidra**: solo en librerías nativas que parezcan tuyas. `libflutter.so` (el motor), `libapp.so` (Dart AOT, casi no se lee), React Native, Unity y similares se saltan. Máximo 2; cada una pide su «sí»; se saca UNA copia a una carpeta temporal (con tope de tamaño y de compresión) que se borra al terminar. Sin Ghidra y JDK portables en `C:\herramientas`, solo avisa.
- **Frida**: «pendiente: requiere emulador o VM». No se ejecuta nada.
- **UN veredicto** (el peor de código, APK y Claude) y la tabla de fuentes. Sin evidencia dinámica no pasa de PARCIAL.
- A Claude solo va el resumen estructurado: títulos y gravedad del código y del APK, sin rutas, líneas ni fragmentos, ni tu nombre.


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
1. **Corrida fresca de ARTEX antes de auditar** (headless): `revisar.corrida_fresca(brain, objetivo)`. Hoy solo avisa que no lanza nada. Para enchufarla: pon `brain.corrida_fresca_artex = fn(objetivo) -> (bool, aviso)` (debe pedir su propio «sí» al motor, no tocar `config\settings.json` ni devolver tokens). El `--objetivo` ya se valida (http/https, sin usuario ni consulta) y se anota en el informe.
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
En este orden, y solo vale un archivo llamado `Docker Desktop.exe`: 1) la ruta que fijes en settings `"laboratorio_artex_2x": {"docker_desktop": "C:\\…\\Docker Desktop.exe"}` (opcional; el permiso te muestra la ruta usada); 2) el registro (`HKLM`/`HKCU` `SOFTWARE\\Docker Inc.\\Docker\\1.0`); 3) `%ProgramFiles%\\Docker\\Docker`; 4) `%LOCALAPPDATA%\\Programs\\DockerDesktop`; 5) deducida de `docker` en el PATH subiendo de `resources\\bin`; 6) si no está, `docker desktop start` (CLI reciente).

Revisión de Opus 5.5 (arreglada): el arranque se registra antes de la primera acción (Ctrl+C o un error raro igual borran el token y ofrecen apagar); `ARTEX_BIND_ADDR=127.0.0.1` se fuerza en up/restart/stop (`Herramienta.bind_env`; el entorno gana al `.env` del compose); si el contenedor o Docker Desktop ya corrían (aunque no respondieran) no se ofrece apagarlos; el stderr de docker no entra al informe; la fila solo acepta `127.0.0.1` y carpetas dentro de `C:\lab` aun por enlaces; el token que ya tenías se te devuelve.

Seguridad: los comandos salen de la fila del registro, nunca de texto libre; la fila se valida (carpeta dentro de `C:\lab`, `.yml` sueltos sin rutas, salud solo `http://127.0.0.1|localhost:puerto`, login `/api/…`) y, si no vale, no arranca nada. Nada abre puertos ni sale de 127.0.0.1. Bitácora: `logs/arrancador_lab.jsonl` (fecha, acción, resultado; sin salidas, usuario, contraseña ni token).

### Sumar una herramienta (Shannon y las demás — sin conectar aún)

Una fila en `arrancador.REGISTRO` (o `arrancador.registrar(...)` desde su módulo), por ejemplo:

```python
arrancador.registrar(arrancador.Herramienta(
    nombre="shannon", carpeta="C:/lab/shannon", archivos=("docker-compose.yml",), contenedor="shannon-1",
    salud="http://127.0.0.1:PUERTO/ruta-de-salud", login=""))        # login="" = no necesita token
```
Luego llamar `arrancador.asegurar(brain, "shannon", engine, ask)` donde esa herramienta se use, y pasar el `Arranque` a `arrancador.cerrar(...)` (como hace `revisar`). De fábrica **solo está ARTEX**; una prueba lo garantiza.

Pruebas: `test/test_lab_arrancador.py` (mundo falso: nunca toca Docker, red ni settings reales).

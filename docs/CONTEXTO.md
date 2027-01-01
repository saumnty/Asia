# Contexto de Asia · 1-ene-2027

Respóndeme en español.

## Quién soy
Santiago, estudiante de Ingeniería en Computación en la UAM
Cuajimalpa. Proyecto Terminal: Bolitabot (robot diferencial en
co-simulación Gazebo/ROS 2/Simulink, control de punto desplazado,
Hermite), repo github.com/saumnty/Robot_ROS2.

## El proyecto
Asia (A.S.I.A.): asistente de IA local en Python, en Windows.
Repo github.com/saumnty/Asia, en C:\Asia. Comando: asia (alias jarvis).

## Cómo trabajamos
- Claude Code (en VS Code) implementa; Claude (chat) revisa sus
  reportes, decide conmigo y me da el siguiente prompt, con un tiempo
  estimado.
- Reglas fijas en CLAUDE.md: un commit por paso, pytest completo por
  commit, sin push (yo lo hago), no tocar config/apps.json ni
  config/settings.json (lo nuevo va en config/defaults.json),
  preguntar antes de instalar o descargar, medir antes y después, una
  medición con modelo real a la vez, y la sección "Uso eficiente"
  (modelo según la dificultad, preguntas juntas, ahorro de tokens).
- Prefiero respuestas directas y técnicamente precisas, y entender el
  concepto antes de implementar.

## Mi equipo
Laptop HP Victus: Ryzen 7 5800H, RTX 3050 de 4 GB, 16 GB de RAM,
dual boot Windows + Ubuntu. Micrófono de la laptop con las mejoras de
audio de Windows desactivadas y volumen de entrada al 100. iPhone.

## Configuración actual de Asia
- Ollama 0.40.14 con GPU. OLLAMA_KV_CACHE_TYPE=q8_0 y
  LLAMA_ARG_CACHE_RAM=2048 (variables de usuario).
- Estrategia B: qwen3:4b-instruct-2507 (contexto 4096, todo en GPU)
  para intención y charla; qwen2.5-coder:7b (16 capas en GPU, contexto
  16384) para código, /buscar y revisiones; precarga anticipada.
- Modo confidencial (local, normal, abierto) con etiquetas de origen;
  "emocional" nunca sale.
- Voz: Whisper small en CPU, Piper (es_MX), lectura frase por frase,
  acciones por voz breves y con streaming. Palabra de activación:
  "Oye Asia" (oye_asia_v0.3_l32, umbral 0,75, 5 tramos seguidos);
  "Hey Jarvis" queda de repuesto (docs/J3_INSTALAR.md, paso 4).
- Biblioteca offline (fase H): proyectos, docs de ROS 2, Gazebo y
  Python 3.12, Wikipedia completa en español y 6 sitios de Stack
  Exchange, con citas verificadas.
- Afecto v0 (apagado por defecto), /pegar y @imagen con el OCR de
  Windows.
- Documentos: docs/ARQUITECTURA.md, docs/DEMO.md,
  docs/VOZ_PROPIA.md, docs/IDENTIDAD_VISUAL.md; criterios de cierre de
  1.0 en el ROADMAP.

## Estado
- 1-ene-2027, rama `avatar-realista` (desde `noche-30dic`), sin push: la bóxer en 3D según las fotos (modelo por código con esqueleto y cinco animaciones, glTF), en la app con three.js 0.188.0 local y en `dist\AsiaAvatar.exe`; la boca sigue el volumen de la voz de Piper; `listen` y `respond` publican escuchando/pensando. MCP de Blender instalado (solo desarrollo, `docs/avatar/BLENDER_MCP.md`) y pywebview. «qué es X» en Wikipedia enseña primero la definición (buscar-04). El nodo Principled ya se buscaba por tipo (3bf5cf5). Revisión Opus 5.6: 0 altas, 3 medias y 8 bajas; arregladas salvo puerto fijo y suplantación del 8765 (anotadas en `docs/avatar/APP.md`). pytest completo sin flag y con `--asia-2-x`: 10629 pasan, 3 saltadas, rc=0. Falta tu prueba con voz real.
- 31-dic (fallos del examen, 24/30), rama `noche-30dic`, sin push, sin instalar ni usar red, `settings.json` sin tocar: «recuérdame en N minutos / mañana a las H que X» programa un recordatorio con la confirmación de `/programar`; «cuántos días faltan / cuánto falta para <fecha>» se calcula en código; «busca en la biblioteca X» suma la enciclopedia si X no es de tus proyectos; «escribe una función…» sin archivo enseña el código en el chat; `/buscar` no dice «No encontré una respuesta directa» si los fragmentos traen lo buscado; el examen acepta cambia/guardar y un diff que compile. pytest completo: 10 603 pasan (3 saltadas) y sin capa Windows 10 528 (78 saltadas). El examen no se ha vuelto a correr con el modelo real.
- 30-dic (maratón nocturna), rama `noche-30dic` desde `arreglos-2-1`, sin push, `main`, `settings.json` y `defaults.json` sin tocar, nada instalado ni enviado: examen local de 30 pedidos (scripts/examen, sin correr contra Ollama), diagnóstico de L15, R16, R24, V05, V06 y L30 en `logs/diagnostico.jsonl`, capa `core/plataforma` (simulado sin Windows; Linux real sin probar), diseño de proactiva (2x_DISENO §34) e inventario de ramas. Ver docs/planes/RESUMEN_NOCHE_30dic.md.
- 29-dic (arreglos de pruebas 2.1), rama `arreglos-2-1` desde `integracion-x2`, sin push, `main`, `settings.json` y `defaults.json` sin tocar, nada instalado ni enviado: fallos de los bloques 1 a 3 y voz V01 a V09 arreglados (proveedores, aprender, bots, modo código, app, voz, laboratorio), más 13 hallazgos de la revisión Opus; pytest completo en ambos modos, 10 505 pasan. Sin probar en tu equipo (docs/planes/RESUMEN_NOCHE_arreglos.md).
- 29-dic (integración), rama `integracion-x2` desde `main`, sin push, `main`, `settings.json` y `defaults.json` sin tocar, nada instalado: fusionadas `escritorio-app` y `x2-puntos`; la app conecta Dispositivos (real) y Modelos y gasto (solo lectura); revocar y olvidar piden tu «sí» en dos pasos (`core/x2/confirmar_app.py`, herramienta `x2-app`, pregunta siempre); rutas `/agente/…` en el servicio. Revisión Opus atendida. Ninguno ✅: falta tu prueba. Ver docs/planes/RESUMEN_NOCHE.md.
- 28-dic (app de escritorio), rama `escritorio-app` desde `lote-b1`, sin push, `settings.json` sin tocar, nada instalado, tras `asia_2_x`: `/escritorio` abre ventana propia (`core/x2/ventana_app.py`); ocho pantallas; `GET/POST /panel/<pantalla>` (`core/x2/panel.py`) con datos de ejemplo en memoria, solo desde este equipo. Revisión Opus 5.6 atendida. Pendiente: conectar pantallas y dar nivel propio a sus POST.
- 28-dic (maratón 2.x), rama `x2-puntos` desde `lote-b1`, sin push, `main`, `settings.json` y `defaults.json` sin tocar, nada instalado ni enviado a la red: 10 puntos simulados tras `asia_2_x` (Cloudflare, `/pc`, `/bolsa`, `/catalogo`, `/cli generar`, `/skills usar`, `/aislado`, `/equipos`, visión, bots y `/fondo`) y 14 hallazgos de la revisión Opus corregidos. No se tocó `escritorio_web` ni `servidor.py`. Ninguno ✅: falta tu prueba. Ver docs/planes/RESUMEN_NOCHE_x2.md.
- 23-dic (lote de fallos del bloque 1), rama `lote-b1`, sin push, `settings.json` y `config/apps.json` sin tocar, nada instalado: (1) el crítico de `/bots` ya no se calla por «debes/permisos/claves/asistente» (`debate.suena_a_orden`, solo órdenes reales) y en sesión solo local no se nombra OpenRouter; (2) `/escritorio`: no reproduje el chat mudo (Edge headless + modelo real contestan); ahora `logs/servidor.jsonl` anota rechazo/veto/error/sin_texto y la app no se bloquea; (3) crear Excel/Word/Markdown/CSV/YAML pregunta «¿Creo…?» siempre y el YAML se crea; (4) `/debate`: sin falsos positivos, «Solución sugerida:» limpia, el código baja la seguridad de lo que usa la nube; (5) `/animo borrar` pregunta y «animo …» sin barra explica; (6) `/bots hablar` dice cómo seguir; (7) «abre la calculadora» verifica `CalculatorApp.exe`; (8) `/opciones` con 2.x, sugerencia en `/aprender`, resumen de sesión sin archivos inventados, `/laboratorio apk` con Flutter y `.so`, L28 pasó a D12. Revisión Opus: 1 media y 3 bajas, arregladas. Pruebas: `test/test_lote_b1_*.py`.
- 23-dic (pruebas de v2.1), sin push, `settings.json` y `config/apps.json` sin tocar, nada instalado: `docs/planes/PRUEBAS_2_1.md` NUEVO con solo lo 🔄 o sin tu prueba (filas L, V, R, D, C en 5 bloques: local sin red, voz, red con tu «sí», Docker, dispositivos de casa) y `scripts\pruebas\bloque1.ps1` a `bloque5.ps1` (+ `_comun.ps1`, `ajustes_temporales.py`): copian `settings.json` a `%TEMP%`, fijan claves temporales y lo restauran byte a byte al acabar (también con Ctrl+C), hacen `ollama stop` entre pasos y no ejecutan nada que salga a la red, gaste, instale o descargue sin tu «si». `PRUEBAS_SEMANA.md` pasó a `docs/planes/archivo/` (sin editar). Prueba: `test/test_pruebas_scripts.py`.
- 22-dic (revisión Opus de v2.1, hallazgos 1 a 3), rama `integracion-2-1`, sin push, tag ni merge: (1) lo oído en la conversación seguida no cuenta como «usuario» para envíos externos: pide tu sí por envío aunque esté «permitir envíos esta sesión» o el modo abierto (`core/confidential.py`); (2) la guarda de la seguida cubre «confirmar cambio», confirmar/cancelar ejecución, los «/» y «cifra…/descifra…» (`Brain.cambio_fijo_en_seguida`); (3) tras un 429 de OpenRouter se pregunta antes de pedir la lista de modelos a la red. Un commit con prueba cada uno (`test/test_x2_revision_90.py`).
- 22-dic (integración v2.1), rama `integracion-2-1` desde `main` (v2.0), sin push ni etiqueta, `settings.json` y `config/apps.json` sin tocar, nada instalado: fusionadas con `--no-ff` `x2-modo-codigo` (trae las otras 18 ramas 2.x) y `avatar-boxer` (conflictos solo de texto en `.gitignore`, CONTEXTO y 2x_DISENO; el avatar pasó a la sección 27). `asia_2_x` sigue fuera de `defaults.json` (apagado). `.gitignore` cubre las subcarpetas de `data/` y `p.out`. pytest completo sin flag y con `--asia-2-x`: 9915 pasan, 2 saltadas, rc=0. Nuevo `CHANGELOG.md`; diseños 28 (aprendizaje por refuerzo) y 29 (multiplataforma) solo anotados.
- 21-dic (modo código), rama `x2-modo-codigo` (desde `x2-escritorio`), sin push, `settings.json`, `defaults.json` y `config/apps.json` sin tocar, nada instalado: (0) `/bots`: la nube recibe un resumen corto (tema + último turno de cada bot) que cabe en 1500 caracteres, el investigador de la ronda 2 debe responder con argumento nuevo y el filtro de copia ya no calla respuestas válidas; (1) **modo código** (`core/x2/modo_codigo.py`, `docs/planes/MODO_CODIGO.md` §13): `/codigo iniciar|estado|pausar|reanudar|cerrar|claude`, lenguaje normal dentro del modo (local para lo fácil, Claude para lo difícil, siempre avisa cuál), diff + tu «sí» antes de escribir, `/deshacer`, tope de 8 llamadas al día dentro del contador, una sola sesión, las pruebas las corre Asia aparte con tu «sí», medidor de contexto con `/compact` o sesión nueva con resumen; probado con un Claude Code falso, **falta tu prueba real** (`scripts\x2\probar_modo_codigo_real.ps1`). Revisión de seguridad de Opus 5.5: 12 hallazgos, arreglados los principales (pruebas con el diff a la vista, nombres 8.3, diff largo no se aplica, se envía lo que viste, casa de código y `.git` negados a Claude, `cerrar` valida el estado); quedan anotados: modo «abierto» puede dejar la llamada sin preguntar y dos ventanas a la vez pueden pasar el tope en 1. Modelos: Sonnet 5.5 implementó y probó, Opus 5.5 revisó la seguridad. Ver cifras de pytest en el reporte.
- 21-dic (lote de pruebas manuales), rama `x2-escritorio`, sin push, `settings.json`, `defaults.json` y `config/apps.json` sin tocar, nada instalado: (1) `/bots nube` dice exactamente qué poner si falta `proveedores_2x.externos`, `OPENROUTER_API_KEY` o `openrouter_2x.modelo`, y si solo falta el modelo elige un :free DESPUÉS de tu «sí» (la lista no se pide antes); (2) el crítico debe nombrar un riesgo (si insiste en «no hay problemas» sale «crítico sin aporte»); (3) sin etiquetas `<dato>` en la salida y detección de copia entre bots; (4) recordatorio de «una sola persona» en cada prompt de bot; (5) la pregunta de `/escritorio` es «¿Abro la app de Asia en tu navegador (solo este equipo)?» y hay pruebas de que otro origen sin token no usa la API; (6) el marcador del bóxer ya no tapa los botones. Regla nueva: nada sale a la red sin tu «sí», aunque no lleve datos tuyos. Auditoría en `docs/planes/RED_SIN_SI.md`: 14 salidas pueden salir antes del «sí» (2 altas: `quien_es.py:320` y `wikipedia_dual.py:96` por `wikipedia_sin_preguntar`); sin arreglar. Revisión de Opus 5.5 aplicada. pytest completo 9726 pasados, 2 omitidos (corrido antes del último commit; los tests de bots y escritorio se repitieron después).
- 21-dic (x2-escritorio), rama `x2-escritorio` desde `x2-conectar`, sin push, `settings.json`, `defaults.json` y `config/apps.json` sin tocar, nada instalado, todo tras `asia_2_x`: (1) la casa de Asia: `/escritorio` abre en tu navegador una app local (`core/x2/escritorio_web`: chat, estado de la voz, avisos, orbe amarillo y marcador del bóxer; `/forma orbe|boxer`), sin CDN; ventana propia opcional con `scripts\x2\instalar_pywebview.ps1`; (2) O1 servidor real (`core/x2/servidor.py`, `emparejar.py`): 127.0.0.1, red local solo con opción en settings y un segundo «sí», código de un solo uso, token por dispositivo (solo hash en disco), `/servidor`, bitácora sin secretos, hueco para Cloudflare; (3) autoaprendizaje 2.x (`core/x2/aprender_2x.py`, `aprendizaje.activo` sigue apagado): Wikipedia + Brave juntas con ≥2 fuentes independientes, verificador de nivel 2 que solo puede vetar y modo con confirmación sí/no por hecho; (4) contador y tope de Claude (`core/x2/contador_claude.py`, en `/proveedores`); (5) bots: contexto de UNA persona en Windows, crítico que debe hallar un problema o justificar, `/bots nube`; (6) `scripts\x2\firewall_ghidra.ps1` (administrador, `-Quitar`) y `/laboratorio` detecta la regla; (7) diseño del modo código en `docs/planes/MODO_CODIGO.md` (sin implementar); extra: espejo de Decepticon en `C:\archivo_repos` y `DECEPTICON_NOTA.md` (solo lectura). Las pruebas ahora usan carpetas temporales para el contador y el servidor. Falta tu prueba de todo esto (FALTA_SANTIAGO, última sección).
- 20-dic (x2-conectar), rama `x2-conectar` desde `laboratorio-revisar` + `maraton-2x` fusionada (conflictos en cableado, CONTEXTO y 2x_DISENO resueltos), sin push, `settings.json` y `defaults.json` sin tocar, nada instalado, todo tras `asia_2_x` y simulado: (0) el auditor marca «débil» si duda (IP privada con sus 4 números; `access_token`/JWT de un login) y `data/` de `artex-src` no se lee como código; (1) `scripts\x2\probar_brave_real.ps1`; (2) `core/x2/openrouter_real.py` (solo `:free`, 0 USD, tope diario, 429 sin bucle, sin sensible ni nombre) y `/proveedores` muestra el modelo que respondió; (3) `/bots crear|listar|ver|hablar|reunion` (`core/x2/bots_reunion.py`); (4) Z5 traducción en vivo (`core/x2/traduccion_vivo.py`, `--timing`); (5) `/laboratorio revisar` por tipo (web, Android, Flutter). Lote tras tus pruebas reales: Brave usa el motor de permisos real; OpenRouter sin modelo fijo, 429 por modelo con relevo bajo tu «sí»; bots con contexto, frases completas y cierre; móvil sin textos de web; Gemini CLI como escalón 2 (`docs/GEMINI_CLI.md`). Pruebas reales tuyas en PRUEBAS_SEMANA, pasos E a H.
- 19-dic (Revisar), rama `laboratorio-revisar` desde `auditor-api-real`, sin push, `settings.json` y `defaults.json` sin tocar, nada instalado, tras `asia_2_x` y simulado por defecto: `/laboratorio revisar <carpeta_codigo> [--objetivo URL]` orquesta fuente + auditar + cruce + segunda opinión (solo Claude por `cliente_nivel3`, resumen sin tráfico/código/nombre/token; Gemini jamás) y deja UN `revision-*.md` con UN veredicto y la parte de cada fuente; sin ARTEX o sin token hace la parte de código y nunca da SÓLIDO. El cruce ahora también marca lo que ARTEX reconoce no haber probado. Ganchos documentados en `docs/laboratorio/REVISAR.md` (corrida fresca, binario/apk/firmware). Opus 5.5 revisó la seguridad y se arreglaron 4 puntos. Modelos: Sonnet 5.5 implementó y probó; Opus 5.5 revisó seguridad.
- 19-dic (Revisar 2): `revisar` acepta `"claude"` de `proveedores_2x.externos` (engancha el cliente si Asia lo tenía sin conectar) y el aviso dice exactamente qué falta; nuevo `core/x2/lab/arrancador.py` (registro por herramienta, solo ARTEX): prende Docker/ARTEX con tu «sí», espera la salud, un restart, saca el token con usuario/contraseña ocultos solo en memoria y al final pregunta si apaga lo que Asia prendió. Documentado en `docs/laboratorio/REVISAR.md`.
- 20-dic (Revisar 4, tras la prueba real OK: arranque de Docker + ARTEX, cruce, segunda opinión HUECO y cierre de Docker), rama `laboratorio-revisar`, sin push, `settings.json` sin tocar, nada instalado, todo tras `asia_2_x`: (1) el título de la terminal se guarda y se restaura tras llamar a Claude Code; (2) las carpetas del registro del arrancador (`C:\lab\…`) cuentan como permitidas; (3) Camelot entra al registro (`compose.yml`, red interna `camelot_lab`, salud = contenedor `app` arriba) y Shannon queda solo como fila deshabilitada con lo que falta; (4) `/laboratorio artex correr <objetivo>` y `/laboratorio revisar --nueva`: crean UNA tarea por `POST /api/tasks` (perfil «Asia», empresa «Camelot-lab», cerco Allow·Domain(exact)) solo para objetivos autorizados (hoy `app`), con tu «sí» antes de lanzar, espera con tope de 30 min y audita esa tarea (endpoint documentado en ARTEX_API.md); (5) 9 clases en el cruce (se suman SSRF/path traversal, deserialización/RCE, carga de archivos y secretos en respuestas) y dos categorías nuevas en `/laboratorio fuente`; (6) hoja de ruta al día (HOJA_DE_RUTA, ROADMAP, FALTA_SANTIAGO, PRUEBAS_SEMANA): `main` sigue en v2.0 y lo posterior vive en ramas (`laboratorio-revisar`, `maraton-2x`, `avatar-boxer`). Falta tu prueba de `correr`/`--nueva` (necesita el perfil «Asia» y la empresa «Camelot-lab» en la IU de ARTEX).
- 20-dic (Revisar 3, tras la prueba real): el arrancador encuentra Docker Desktop (settings `laboratorio_artex_2x.docker_desktop`, registro, Program Files, %LOCALAPPDATA%, deducida del PATH, o `docker desktop start`) y espera `docker info` hasta 180 s; si no deja ARTEX prendido, la revisión no consulta su API y lo dice una vez; sin ARTEX la segunda opinión igual sale (con tu «sí», solo resumen del código); el informe explica por qué el veredicto del código cambia con/sin ARTEX. Pendiente de Santiago: repetir `/laboratorio revisar C:\Projects\Camelot` con ARTEX apagado.
- 18-dic (Auditor del pentester), rama `lab-artex-auditor` desde `lab-artex-runbook`, sin push, `settings.json` sin tocar, nada instalado ni descargado, todo tras `asia_2_x` y simulado por defecto (mismo doble candado: `"laboratorio_artex_2x": {"real": true}`): `/laboratorio artex auditar [carpeta|api]` lee SOLO LECTURA el informe, la cobertura y las trazas de la última tarea (carpeta `C:\lab\artex-src\data` o API local `http://localhost:8787`, token solo por la variable `ARTEX_API_TOKEN`); el código decide la evidencia por clase (SQLi, IDOR, auth/sesiones, XSS, config Spring: payload + respuesta capturada), el modelo local (qwen3-ctx16k) solo puede dudar, y un solo llamado a `/delegar` con el resumen estructurado (nunca tráfico crudo ni cuerpos) da el juicio; salida SÓLIDO/HUECO/PARCIAL, huecos, pistas para pegar en ARTEX, informe `docs/laboratorio/auditoria-*.md` (protegido en `PROTECTED_WRITE_GLOBS`), cruce con `fuente-*.md` (prueba de informe hueco, arriba) y escalación tras N rondas ("requiere cerebro de nube para X"; tú cambias el perfil a mano). Pruebas: 62 del auditor, nada probado contra un ARTEX real (su formato de datos se supuso: ver FALTA_SANTIAGO).
- 18-dic (Laboratorio ARTEX), rama `lab-artex-runbook` desde `lab-estandares`, sin push, `settings.json` sin tocar, nada instalado ni descargado, tras `asia_2_x` y **simulado por defecto** (real solo con `"laboratorio_artex_2x": {"real": true}` que pones tú): (1) `docs/laboratorio/ARTEX_RUNBOOK.md` es la única fuente de los pasos (Camelot, ARTEX con overlay desktop, Ollama con `OLLAMA_HOST`, red `camelot_lab`, salud con `--pull=never`, apagar con `stop`) y de la guía manual de la IU de ARTEX (A–E); (2) `/laboratorio artex preparar` lee ese runbook, valida cada paso por forma (solo docker/ollama del lab, sin shell, `cwd` dentro de `C:\lab`), cada comando pasa por el motor de permisos, verifica la salud (2xx/3xx y modelos), para al primer fallo y termina con «ARTEX listo» + `http://localhost:8787` + la guía; `guia` la imprime sin levantar nada; (3) `/laboratorio artex apagar` hace `docker compose stop` (ARTEX y luego Camelot) y para Ollama solo si lo arrancó Asia (pid verificado, siempre pregunta); (4) permiso permanente acotado: `/laboratorio artex aprobar|revocar` guarda la huella del runbook, y solo sus comandos literales corren sin preguntar (modo real, alguien presente, veto del motor primero, `auto=no` excluye); su archivo, el estado y `logs/artex_lab.jsonl` quedan protegidos contra escritura de otras herramientas. Código en `core/x2/lab/banco_pruebas.py` (el nombre evita la prueba AGPL de imports); ARTEX sigue siendo servicio aparte. Claves de nube: las pone el usuario en la IU de ARTEX; a los hijos se les quitan las variables que suenan a clave. Nunca probado contra Docker/Ollama reales (ejecutor falso). Pruebas: `test_lab_artex_runbook.py`, `_preparar.py`, `_permiso.py`.
- 18-dic (Laboratorio fuente), rama `lab-fuente` desde `laboratorio-plus`, sin push, `settings.json` sin tocar, nada instalado, tras `asia_2_x`: `/laboratorio fuente <carpeta> [--delegar]` revisa código Dart/Kotlin/Java/Python como texto (`core/x2/lab/fuente.py`, `fuente_cmd.py`): KDF con costo estimado de probarlo todo offline, Keystore/StrongBox/Enclave, Random inseguro, secretos y archivos de llaves en git (nunca se abren), nonce/IV fijo, servidor sin token y comparación no constante, restaurar sin fecha ni versión. Informe en `docs/laboratorio/fuente-*.md` con archivo:línea, gravedad, dato vs inferencia. El modelo local solo explica (`/laboratorio explicar`). `--delegar` es opcional, con tu «sí», tope 3 (máx. 5) y fragmentos mínimos; necesita que Brain tenga `delegar_respuesta` (aún no existe, así que hoy responde «no hay delegado»). Examen tipo Vault (PIN 6, Argon2 19 MiB t=2 p=1, sin StrongBox) sale ALTA. Menos ruido (19-dic): archivos de prueba (test/, integration_test/, *_test.*, *Test.*) van aparte y no cuentan ni aportan evidencia; el KDF une constantes enteras de otros archivos con el largo/teclado del PIN en la interfaz en un solo hallazgo (con tiempo y atacante supuesto); las repeticiones de la misma causa se juntan; el informe siempre dice si la llave está atada a Keystore/StrongBox/Enclave. Ruido 2 (18-dic): «restaurar» exige que la función lea una copia (backup/snapshot/copia) y la escriba o instale, y junta la misma causa entre archivos; «nonce» no se marca si el nonce solo reserva espacio y un generador seguro de la misma función lo llena (un literal escrito sí se marca). Revisión Opus 5.5 (de la primera versión): 12 hallazgos, 9 arreglados; límites conocidos: `Random()` guardado en variable y `fromSecureRandom` cerca de un IV fijo. Ruido 3 (18-dic, commit 10): «restaurar» detecta también descargar copia/snapshot → abrir/instalar y solo se calla si COMPARA fecha/contador/generación y versión (mencionarlas o usar DateTime ya no basta); «nonce» no marca leer una envoltura (fromJson/decode/parse, claves «nonce» leídas) ni lo llenado por una auxiliar del proyecto con generador seguro, y la regla nueva «generador» marca (fuera de pruebas) pasar un generador no seguro a una auxiliar que acepta uno. Revisión Opus (commit 11): el IV solo se da por leído si es destino de la lectura, la auxiliar debe llenar ESE valor, «open…» que cifra no es lector, SecureRandom por defecto no «exige», y nulos/bucles/logs no cuentan como comparar.
- 18-dic (Laboratorio por estándares), rama `lab-estandares` desde `lab-fuente`, sin push, `settings.json` sin tocar, nada instalado, tras `asia_2_x`: `/laboratorio fuente` ahora lee también JS/TS y archivos de configuración (AndroidManifest, network_security_config, Info.plist, application.*, requirements, package.json, pom.xml, build.gradle, pubspec.lock) y cada hallazgo trae estándar (OWASP MASVS/ASVS/Top 10 y CWE), «qué podría hacer un atacante» (solo la idea), cómo arreglarlo y un enlace (estático, no se visita): `core/x2/lab/catalogo.py` (reglas, solo datos), `estandares.py` (motor, manifiestos, IDOR, pila, cobertura, amenazas), `dependencias.py` (tabla pequeña de fallos conocidos, sin red; escrita a mano: verifícala con pip-audit/npm audit), `examen.py`. 17 categorías: inyección SQL/comandos/plantillas, autenticación y sesiones, control de acceso (IDOR, CSRF, rutas sin login), XSS, deserialización, SSRF, configuración (debug, CORS, Spring), dependencias, registros sensibles, cripto, llaves y secretos, almacenamiento, transporte (TLS), plataforma móvil, rutas de archivos. El informe trae «Cobertura por categoría» (con hallazgos / revisado sin hallazgos / no revisado y lo que cada categoría NO ve) y «Modelo de amenazas» (teléfono, red, cuenta de nube, otro usuario, dependencias). Examen con apps vulnerables: `python -m core.x2.lab.examen <carpeta|espejo.git> --verdad v.json|--juice challenges.yml` mide cobertura de fallos documentados y ruido; `scripts\x2\lab\clonar_espejos_examen.ps1` lista candidatas con licencia y tamaño y solo clona con `-Si` (aún NO se clonó nada; mientras, fixtures inventados). `/laboratorio explicar` condensa el informe (cobertura y amenazas no se cortan); `--delegar` nunca manda gravedad baja. Revisión Opus 5.5 de la rama: 14 hallazgos (3 altos: `git archive` aplicaba filtros smudge → ahora `ls-tree`+`cat-file` sin filtros ni LFS; ReDoS en comentarios XML sin cerrar; `archivo_tiene` cuadrático), todos arreglados; los archivos de configuración nunca se delegan y los secretos van enmascarados.
- 18-dic, rama `laboratorio-plus` desde `cifrado`, sin push, `settings.json` sin tocar, nada instalado, todo tras `asia_2_x` y simulado: (1) `/laboratorio dinamico <ruta>` prepara un paquete para Frida y NO ejecuta nada; Frida corre solo en una VM/emulador sin red con `scripts/x2/lab/frida_en_vm.ps1` (`instalar_re.ps1` en simulacro); (2) el modelo sin censura queda reservado por código a `/laboratorio explicar` (`providers/reservados.py`, guardia en `unload_others`/`warm`/embedder); (3) Shannon verificado, solo mirror, con prueba de que nada suyo entra; (4) Cloudflare simulado (`core/x2/cloudflare.py`: entrada remota firmada, avisos, webhooks, AI Gateway con topes por función, Workers AI, MCP solo lectura; el modo local lo corta todo) y scripts en `scripts/x2/cloudflare/`; diseño en `2x_DISENO.md` §24–26. Revisión Opus 5.5: 0 altas, 5 medias, 9 bajas, arregladas. pytest completo con `--asia-2-x`: 8896 passed, rc=0, y sin la bandera igual. Cloudflare no funciona aún de punta a punta. Resumen: `docs/planes/RESUMEN_NOCHE.md`.
- 17-dic (3.ª parte), rama `cifrado` desde `proveedores-claude`, sin push, `settings.json` sin tocar, todo tras `asia_2_x`: `/cifra`, `/descifra`, `/llavero`, `/cifra sugerir` y frases «encripta/desencripta <ruta>» (AES-256-GCM + Argon2id con `cryptography` 50.0.0 ya instalada; formato en `docs/CIFRADO_FORMATO.md`). La contraseña no va a disco, logs, memoria ni proveedores; el original solo se borra con tu sí. Lo cifrado/descifrado es confidencial: etiqueta `cifrado` que nunca sale (ni a Gemini ni a Claude, ni por «sensible y difícil»; tampoco adjuntos ni Biblioteca). Revisión de seguridad Opus 5.5 aplicada. Base (0f9cc2a) pasa completo (8440, rc=0 con y sin bandera); `cifrado` 8757 con el arreglo de la matriz de permisos (13 etiquetas). Ajustes tras tus pruebas C1–C12: sin «no se puede deshacer» en cifrar/descifrar/llavero (solo al olvidar), aviso correcto con `--llavero`, `--recordar` cuenta solo no vacías, bitácora con `borrar_original` y tamaño en claro, motivo `clave_en_chat`, `/preguntar` sobre un `.asiacif` lo explica sin modelo, rutas sin comillas con espacios y `.bak` del llavero al olvidar. Detalle en RESUMEN_NOCHE.md.
- 17-dic (2.ª parte), rama `proveedores-claude` desde `noche-17dic`, sin push, `settings.json` sin tocar. Decisión tuya: Claude para lo sensible y difícil va por `/delegar` (tu plan, no la API). **Hecho (simulado):** `core/x2/claude_delegado.py` (solo respuesta: sin herramientas ni repo, carpeta vacía, tope 180 s, sin secretos/rutas/nombre, exclusiones, origen `claude-code:solo-respuesta` en bitácora; se pide con `"claude"` en `proveedores_2x.externos`); Brain elige el nivel con `tareas.py` en cada manejador (`llamar_manejador` → `cableado.por_niveles`); maestro-alumno solo con lo no sensible; `scripts/x2/probar_claude_real.ps1`. Revisión Opus 5.5: 0 altas, 2 medias, 6 bajas, arregladas. **Falta:** tu llamada real. Resumen: `docs/planes/RESUMEN_NOCHE.md`.
- 17-dic (maratón nocturno), rama `noche-17dic` desde `splus`, sin push, `settings.json` sin tocar, sin administrador. **S+ real:** Ghidra 12.2 + JDK 25 (Temurin) portables en `C:\herramientas`, runner real de Ghidra headless (`core/x2/lab/ghidra_real.py`: Job Object con tope de RAM 3 GB y 420 s, entorno mínimo, copia con nombre neutro, script propio de solo lectura con nonce); Asia empaquetada con PyInstaller 6.22 (carpeta `build/`, ignorada) analizada con `/laboratorio binario` (6 s) y Ghidra (113 s, pico 1,1 GB, 1013 funciones). Modelo sin censura `huihui_ai/qwen2.5-coder-abliterate:7b` reservado a `/laboratorio explicar` (89 s, 5,5 GB cargado 44 % CPU / 56 % GPU, RAM libre 1,6 GB). **Proveedores:** (a) lo sensible Y difícil va a Claude sin preguntar (nunca a Gemini; lo emocional, reuniones, memoria y modo local nunca salen; cliente de Claude aún simulado), (b) nivel por tipo de tarea (`core/x2/tareas.py`, `check_niveles` simulado), (c) maestro-alumno parte 1 (`core/x2/ejemplos.py`). Revisión Opus: 1 alta, 3 medias, 4 bajas, todas arregladas. Resumen: `docs/planes/RESUMEN_NOCHE.md`.
- 16-dic (S+, Laboratorio estático), rama `splus` desde `2x-maraton`, sin push, todo detrás de `asia_2_x`: `/laboratorio binario|apk|firmware <ruta>` (lectores propios en `core/x2/lab/`: PE con secciones, entropía, imports/exports, cadenas, firma presente-no-verificada y empaquetado probable; ELF; APK con AndroidManifest binario, permisos, componentes exportados y lista de .dex; firmware con firmas tipo binwalk y entropía por bloques, sin extraer nada), `/laboratorio comparar A B` y `/laboratorio adaptadores|adaptador ghidra|frida|artex` (**simulados**, por el motor de permisos: Ghidra y Frida «ejecutar», ARTEX «red»+«ejecutar» solo contra `data/laboratorio/objetivos.json`, con aislamiento declarado, nunca en local ni sin nadie presente; Frida apagado por política: ejecuta el objetivo). Informe en `docs/laboratorio/` (ignorado por git) con riesgos y «lo que NO se pudo ver»; lo leído es dato, nunca orden. **No se instaló nada**: falta tu sí para Ghidra (+JDK 25), el modelo sin censura y, con comandos de administrador, WSL2/Docker/ARTEX (ver `FALTA_SANTIAGO.md`). pytest completo 8262 ✅ (sin flag y con `--asia-2-x`); revisión Opus aplicada. Pendiente de prueba real: tu `/laboratorio binario` sobre un `.exe` tuyo. Resumen: `docs/planes/RESUMEN_NOCHE.md`.
- 16-dic (PASO 0 de S+), rama `splus` desde `2x-maraton`, sin push: tus pruebas del 16-dic ✅ pulsar (causa: micrófono silenciado en Windows; `/pulsar prueba` queda como diagnóstico), Excel, debate, `/programar` y resumen. Decisiones tuyas: (a) lo sensible **y** difícil va a Claude sin preguntarte; para ti sigue respondiendo Asia; nunca a Gemini gratis; el filtro de secretos se mantiene. (b) Maestro-alumno parte 1: guardar buenas respuestas de Claude a preguntas NO sensibles, darlas como ejemplos (few-shot) al modelo local en preguntas parecidas y juntar pares JSONL para un LoRA futuro; **solo anotado, sin implementar en este maratón**.
- 16-dic (tu `/pulsar prueba`: audio en 0, pero `/voz` te oye), rama `2x-maraton`, sin push: pulsar y Enter ya compartían camino (mismo `Microphone.open()`: dispositivo predeterminado, 16 kHz, blocksize 512, `session.listen`); el diagnóstico ahora imprime «Camino del micrófono» (modo, dispositivo, frecuencia, blocksize, latencia, cuándo se abre). Nuevo `/pulsar prueba nativo`: abre el micrófono a su frecuencia propia (44100 Hz) y remuestrea a 16 kHz (FIR + interpolación, con estado entre tramos), válido también para `/pulsar` en la sesión; `off` lo quita. Si el nivel sale 0, el informe lo sugiere. Sin probar con tu micrófono real.
- 16-dic (tus pruebas del lote 15-dic con asia_2_x: Excel, debate, /programar y resumen ✅), rama `2x-maraton`, sin push, tres arreglos: (1) «crea un Word…»: el nombre del archivo sale del pedido (`parrafo_sobre_asia.docx`), se quitan los encabezados de plantilla («Título») y el modelo recibe que Asia es tu asistente, no el continente. (2) `/debate`: se quitan rótulos de plantilla («**Propuesta de solución:**», «**Solución:**») al inicio de las propuestas. (3) `/pulsar prueba`: diagnóstico (micrófono de entrada, frecuencia, ms grabados, nivel máximo, tecla vista, ventana delante, por qué paró); **sin arreglo adivinado**: falta que lo corras en tu PC y me pases lo que muestre.
- 15-dic (lote de tus pruebas con asia_2_x, noche), rama `2x-maraton`, sin push: seis arreglos, uno por commit. (1) `/pulsar`:
  con consola real, VAD y Whisper reales y micrófono simulado el camino grababa bien; lo que fallaba en silencio era el primer
  sondeo de la tecla (devolvía None sin grabar), un hueco de un sondeo que cortaba la escucha y la repetición de Ctrl+Espacio
  acumulada en la consola; ahora hay gracia y debounce, se vacía el teclado y avisa «(No te oí…)». **La causa exacta en tu
  máquina no se reprodujo**: pruébalo a mano. (2) la pregunta de `/pulsar` y `/conversacion` es clara. (3) «crea un Excel/Word/
  CSV/Markdown con…» escribe en `data/documentos/` (core/x2/documentos.py), con permiso y sin pisar. (4) `/debate`: «Asia» es tu
  asistente y no el continente; una plantilla sin rellenar se repite o se descarta. (5) los avisos de `/programar` salen por
  encima del prompt y quedan en el historial. (6) el resumen de sesión se descarta si trae palabras que no salen de la sesión.
- 15-dic (maratón 2.x), rama `2x-maraton`, sin push: fusionados `main` y `secretos-ou`; nivel 2 de proveedores en Brain (nombre tapado), guardia de bucles en `/m`, criterios del debate, Ctrl+Espacio, dispositivos reales (ARP), recordatorios punta a punta, escritores XLSX/DOCX, Z5 en el launcher, Duet con SearXNG simulado, `/imagen ruido`. Pytest completo sin flag: 8063 pasan, rc=0 Cierre de la tarde (sin push): openpyxl 3.1.5 y python-docx 1.2.0 fijados, «Asia delante» por PID, hash de la bitácora tras tapar nombre y secretos, fugas del filtro, revisión Opus; pytest completo sin flag, `--asia-2-0` y `--asia-2-x`: 8093 pasan, 2 saltadas, rc=0 los tres. Detalle en docs/planes/RESUMEN_NOCHE.md; lo tuyo en FALTA_SANTIAGO.md.
- 15-dic (ASIA 2.0 ✅, etiqueta `v2.0` en `ec37d25`, push hecho): B4 ✅ (`check_aprender --real`: Hermite con cita, 0 fugas), B8 ✅, flag ✅ (`asia_2_0: true` en defaults, `de32b98`), ensayo de vuelta atrás ✅ (6 comprobaciones con `asia_2_0` false; settings.json limpio), V1c ✅ y V2a ✅ a oído (el cuelgue de «Te amo» ya no está abierto). `check_rag --wikipedia` 11/12 aceptado (modo offline); `check_m_agente` se corre aparte. `aprendizaje.activo` sigue APAGADO (decisión de Santiago). `2x-maraton` fusionó `main` (`fe00e14`).
- 19-dic (maratón 2.x, rama `maraton-2x` desde `main`, sin push): 5 módulos nuevos detrás de `asia_2_x`, todos simulados: `providers_open` (+`/proveedores`), `brave_real` (tope), `mcp_skills`, `cli_capa`, `bots`; diseño en 2x_DISENO.md («Maratón 2.x del 19-dic»). Revisión Opus 5.5: 8 hallazgos, todos corregidos. pytest completo (antes de los arreglos): 7876 pasan sin flag y 7900 con `--asia-2-x`, rc=0; tras los arreglos solo se repitieron las pruebas del lote y vecinas (185, ambos modos). Pendiente tuyo: decidir qué proveedores/bots/binarios reales, verificar cuota de Brave y fusionar la rama.
- 19-dic (avatar), sin push, rama `avatar-boxer` desde `main`: ficha del perro (docs/avatar/REFERENCIA_BOXER.md), sección 27 «Avatar» (antes 23; el 23 ya era OpenUltron) en 2x_DISENO.md (solo diseño) y core/x2/avatar/boxer_blender.py, script de Blender que corres tú a mano (sin bpy no hace nada; sin probar en Blender real). Revisión de Opus 5.5: 8 hallazgos tratados. pytest completo: 7789 pasan; los fallos eran míos y están corregidos (data/ entero no se ignora; bpy como excepción de requirements).
- 15-dic (cierre B8, parte 2), sin push: `b8-flag` fusionada en `main` (`de32b98`, `asia_2_0: true` en defaults); pytest completo sin flag y con `--asia-2-0`: 7786 pasan, 2 saltadas, rc=0. Sección 6 de 2_0_PLAN.md: 10 casillas cumplidas con evidencia; abiertas `check_aprender --real`, «ningún check baja», ensayo de vuelta atrás y etiqueta `v2.0` (de Santiago). Pendientes tuyos: V1c, V2a, ensayo de vuelta atrás (`ensayar_vuelta_atras.ps1`), `check_aprender --real`, `etiquetar_v2_0.ps1`.
- 14-dic (noche), rama `secretos-ou` sin push: el filtro de secretos tapa también códigos de verificación, PIN/CVV/NIP,
  tarjetas (Luhn), tokens de Telegram y NVIDIA y el valor de toda variable de entorno con KEY, TOKEN, SECRET o
  PASSWORD en el nombre. Ideas sin implementar en 2x_DISENO.md, sección 23. Fusionada en 2x-maraton (15-dic).
- 14-dic (cierre de B8), sin push: en `main`, límites de `check_primer_audio` en 35 s (`review_file`) y 45 s
  (`/buscar`); `check_rag --wikipedia 0` en 11/12 aceptado en 2.0 (modo offline; el principal será con proveedores y
  web); la batería marca `check_m_agente` sin terminal como «se corre aparte».
- 14-dic (cierre previo a 2.0), sin push: en `main`, la batería B8 arreglada y `config/settings.json` ya no se lee ni se
  muestra; `b8-flag` rebasada sobre `main` (sin probar después). En `2x-trabajo`: límites de `check_primer_audio` a 35 y
  45 s, revisión Opus de los bloques 8 y 9 arreglada, y ninguna prueba toca el Ollama real ni internet. pytest completo
  `rc=0` con y sin flag: `main` 7785 (ya con la guarda de red, `59f7eda`), `2x-trabajo` 7924; `b8-flag` 7785.
- 14-dic (noche), rama `2x-trabajo` sin push, sin instalar ni usar red: arreglos de la batería B8 (`31e3cc7`, a pasar a
  `main`), diagnóstico de velocidad (`docs/planes/VELOCIDAD_2_0.md`, sin cambiar límites) y, en 2.x, 🔄 simulado y sin
  probar por mí: `/preguntar`, `/subir`, `/debate`, `/maestro`, `/transmitir`, `/tv`, `/despertar`, `/animo`,
  `/conversacion`, `/pulsar` y escritores Markdown/YAML. Revisado por Opus (bloques 3 a 7). Detalle en
  `docs/planes/RESUMEN_NOCHE.md`.
- 12-dic (noche), sin push: `scripts/b8/bateria.ps1` descarga con `ollama stop` los modelos antes de cada check y espera
  hasta 60 s; solo salta el check si `ollama ps` no se vacía (probado con un `ollama` de mentira; la batería no se corrió).
- 12-dic (noche), sin push ni instalaciones, `config/` y `memory/` sin tocar: marcadas R1 a R6 y N1 a N4 en
  PRUEBAS_SEMANA.md; «repite lo que dije» repite tu mensaje anterior sin modelo; las instrucciones internas ya no salen en la
  respuesta; «mucho gusto» no se despide; «lo más alargado posible» se dice más despacio sin repetir letras; el resumen de
  escucha separa posturas (probado con qwen3 y texto inventado, no con audio); la etapa «intención» sale desglosada en
  `voz_diagnostico.jsonl`; **Wikipedia: primero la copia local, y la web es/en solo si la local no basta** (no en modo
  local ni confidencial).
  **«quién es X» y «quién fue X» consultan la copia local** (perdona una errata) y es./en.wikipedia.org solo si no lo
  tiene, con el nombre como se escribió y nunca si está en la memoria; la respuesta dice de dónde salió (no depende de
  la carpeta; la copia local tarda de 1 a 6 s).
  **Resumen de reunión:** con opiniones, cada postura es una cita textual sin modelo, las preguntas van aparte y se
  marcan los nombres que la Wikipedia local no conoce (probado con tu transcripción de «Ertoloca»).
  Una tanda de pytest llegó a consultar Wikipedia real con preguntas de ejemplo antes de bloquearlo en `test/conftest.py`.
- 12-dic (tarde), sin push ni instalaciones: un fallo al imprimir la línea de `--timing` (`OSError [WinError 1]`) ya no
  cierra Asia; «di X» y «repite X» con una frase corta que no pida nada contestan X sin modelo, y «di X lo más alargado
  posible» estira las vocales (core/eco.py). El cuelgue de 169 s en intención no se reprodujo y no se tocó: el diagnóstico
  sigue activo con `--timing` (no guarda subetapas de la intención).
- 12-dic, solo documentación: marqué en PRUEBAS_SEMANA.md tus pruebas del 5 al 12-dic. Con ellas quedan ✅ B2, B3, B5, B6,
  B7, F3, F4, F5, F7, Brain y A8. Siguen abiertos B4 (corrida con cita; `aprendizaje.activo` apagado), B8, flag, tag v2.0 y
  los programados a mano; V1c ⚠️ y V2a ❌. Ojo: `config/settings.json` aún tiene `asia_2_0` y `asia_2_x` en `false`.
  Ideas anotadas en 2x_DISENO.md (17.5 y 19 a 22).
- 12-dic (maratón del sábado, fases A a F), sin push, nada instalado, `config/` y `memory/` sin tocar, todo lo 2.x tras `asia_2_x` y con
  datos simulados: Asia se identifica como **mujer** (sustituye lo de «sin género»); fila de tabla larga sin partir y «…» al cortar por
  tope; diagnóstico de voz sin texto con `--timing`; topes y horario de Duet dentro de la aprobación; `/imagen` solo con Pillow; texto en
  vivo y dispositivos en simulado (sin micrófono ni red). Dos revisiones de Opus, arregladas. **El cuelgue de 5 min sigue sin
  reproducirse.** pytest: con `--asia-2-0` 7529 pasan, 2 saltadas (rc=0); sin flag 7529 pasan, 2 saltadas y 2 errores intermitentes de
  `test_sandbox.py` (rc=1). Detalle: docs/planes/RESUMEN_NOCHE_2026-12-12_2.md.
- 12-dic: Shannon archivado como mirror en `C:\archivo_repos\KeygraphHQ__shannon.git` (commit `ccd96a2`), sin ejecutar ni instalar
  nada; nota en docs/planes/SHANNON_NOTA.md.
- 12-dic (maratón nocturno), sin push, nada instalado ni encendido, `config/` y `memory/` sin tocar: «repite/di tal cual X» devuelve solo X sin
  modelo (core/eco.py); texto y voz salen a trozos aunque no haya fin de frase; `%` → «por ciento» antes de separar frases; identidad sin
  género (decisión tuya); resumen de escucha sin añadidos y «catarra» → «Catar»; `data/avisos/` al .gitignore. **El cuelgue de 5 min de
  «di Te amo lo más alargado posible» no se reprodujo.** Opus revisó: 2 medios arreglados. V1c y V2a ❌ (tuyos) bloquean `b8-flag`.
  pytest completo con y sin flag: 7323 pasan, 2 saltadas (rc=0). Detalle: docs/planes/RESUMEN_NOCHE_2026-12-12.md; revisión de 2x_DISENO 11 a 14: sección 15.
- 11-dic (noche), solo documentación, sin push, nada instalado ni encendido: tus decisiones sobre el reporte. Push lo haces tú;
  SearXNG con Docker/WSL2 no por ahora (D1 a D3 esperan); Gmail OAuth no hasta que SearXNG y los avisos funcionen (solo lectura,
  tu sí por acceso); OpenCV, visión y súper-resolución de /imagen no aprobados; pasos C, D y F de la Parte 4 a 2.x;
  `defaults.json` y `b8-flag` solo si V1 a V4 salen bien. Orden de pruebas: V1 a V4 y Parte A de B8_ORDEN.md, luego D1 a D3.
  Detalle en docs/planes/2_0_FALTA.md.
- 11-dic (tarde), sin push, nada instalado ni encendido: Duet 🔄 (core/x2/avisos.py y avisos_correo.py, `/avisos`, detrás de
  asia_2_x) hecho con búsqueda y correos simulados; SearXNG no está instalado y Gmail no está conectado (esperan tu sí).
  Opus revisó los commits de seguridad de la mañana (Z4: no toca ventanas con paleta «siempre encima»; voz: tope
  validado y corte sin partir palabras). Pasos a mano en PRUEBAS_SEMANA.md («Duet» y «Pruebas del viernes 11-dic»).
  pytest completo con y sin flag: 7272 pasan, 2 saltadas (rc=0). Revisiones en docs/planes/RESUMEN_VIERNES_11DIC.md.
- 11-dic (lote del viernes), sin push, nada instalado ni encendido: 10 arreglos (guía de planos, /skills, tres de voz,
  «¿Quisiste decir…?», qwen3:8b, resumen de sesión, escucha y Z4). Ideas sin implementar: /imagen, texto en vivo y
  «Duet» 3.0 (2x_DISENO.md, secciones 11 a 13). Falta probar a oído y Z4 con tus apps.
- 8-dic (quinto maratón), sin push, nada instalado ni encendido: Opus halló 7 fallos (el grave: el delegado podía
  apagar su hook), arreglados; «Oye Asia» avisa si falla el micrófono; tabla para decidir en DECISIONES_PENDIENTES.md.
  pytest completo con y sin flag: 7161 pasan, 2 saltadas. Sin probar con Claude Code ni micrófono reales.
- 8-dic (cuarto maratón), sin push, nada instalado ni encendido: la voz de 2.x lee bien «5º», las citas bíblicas y
  «MX$5»; cuaderno de voz, memoria/RAG y Z4; pruebas nuevas; INSTALAR_2.0 al día. pytest completo con y sin flag: 7131
  pasan, 2 saltadas.
- 8-dic (tercer maratón), sin push, nada instalado ni encendido: el hook del delegado ya no falla abierto y lee
  UTF-8; Z4 no deja al fondo la ventana de arriba (solo con ventanas falsas); normalización para la voz (`asia_2_x`);
  pulsar-y-hablar y conversación seguida simulados. pytest completo con y sin flag: 7097 pasan, 2 saltadas.
- 8-dic (segundo maratón), sin push, nada instalado ni encendido: pypdf y pillow en requirements; cuaderno de Brain,
  permisos, escritura segura y confidencial; Parte 4 de PRUEBAS_SEMANA para pegar; `/cli` y `/skills ver|correr`
  (`asia_2_x`, sin sandbox no ejecutan) y esqueleto de O1 (127.0.0.1 y token, sin comando); diseño de Z5 y X. Opus
  halló que las uniones pasaban en las skills con Python 3.11: arreglado. pytest completo con y sin flag: 7040 pasan.
- Después, sin push, nada instalado ni encendido: A6 revisada en solo lectura (69 paquetes fuera de requirements; pypdf y
  pillow se usan y faltan; AUDITORIA_DEPS_8DIC.md); la búsqueda híbrida deja primero el resultado de BM25 (4→6 de 14,
  sigue apagada); límites de Z4 en INSTALAR_2.0; recomendación por punto abierto en DECISIONES_PENDIENTES.md.
- Después de la noche del 8-dic, con mi sí, sin push: fusionado experimento/palabras-clave (check_rag --wikipedia 0
  12/12; base y batería en 12); dependencias actualizadas en 6 tandas (pip-audit: de 22 paquetes con avisos a 3:
  chromadb, setuptools y torch; docs/planes/AUDITORIA_DEPS_8DIC.md); PRUEBAS_SEMANA Parte 4 con orden de prueba.
  pytest completo con y sin flag: 6935 pasan. Ningún flag encendido.
- 8-dic (maratón largo), sin push: cableado a Brain detrás de `asia_2_x` (apagado) /skills, /mcp autorizar, /vigia, /buscar --web, /reversa y /modelos recomendar, y los proveedores al arrancar; instalados con mi sí ezdxf, fonttools y Obscura v0.2.8 (sin conectar; docs/planes/INSTALADO_8DIC.md); búsqueda híbrida medida y apagada; check_aprender --real con Wikipedia cumplido; pip-audit sin actualizar nada; «borra el archivo X», cambios vacíos, y primera /buscar en frío ~22→18 s con el flag. Experimento de palabras clave (Wikipedia 10/12→12/12), fusionado después. Cuaderno del sistema (borrador) en docs/cuaderno/. Detalle en docs/planes/RESUMEN_NOCHE.md.
- Con mi sí, clonado morluto/rea en C:\archivo_repos (554 MB) y auditado en solo lectura: sección 6 de
  docs/planes/S_PLUS_REPLICA.md. Nada instalado ni ejecutado; recomendación: no instalarlo todavía.
- Acepté 10/12 en check_rag --wikipedia 0 como informativo (modelo local, no el código): base y batería en 10.
- Después de la noche del 8-dic, sin push: B8_ORDEN y PRUEBAS_SEMANA sin contradicciones y con un «Orden único» de
  mis pruebas («abre look» es el ejemplo que pregunta; «abre outlok» no preguntaba); dos órdenes rotas de B8
  corregidas; informe de rea y replica-skill en docs/planes/S_PLUS_REPLICA.md. Nada probado a mano.
- 8-dic (maratón nocturno), sin push: check_rag --wikipedia 0 sigue en 10/12 (3 corridas iguales; no es regresión del código, causa probable la actualización de Ollama a 0.40.21, sin demostrar; propuesta de aceptarlo en B8_ORDEN.md, sin aplicar); vigía con git real y topes; proxy propio para Obscura (sigue sin conectar); cableado a Brain detrás de `asia_2_x` (apagado): respaldo de Gemini para aprender (solo si se pide, local primero, tope 5 USD), /reunion (propone /silencio) y /auditar; guion manual de B2 y 2.x en PRUEBAS_SEMANA.md. Revisión de Opus: 9 hallazgos tratados. Detalle en docs/planes/RESUMEN_NOCHE.md.
- 7-dic (noche larga), sin push: B8 preparado y NO ejecutado (la batería bajó check_rag --wikipedia 0 a 10/12; b8-flag no se creó, docs/planes/B8_ORDEN.md dice cómo); deuda pequeña (seguimiento sin internet, resumen sin archivo, aprender: orden invertido y parientes, Z4 y PRUEBAS_SEMANA con tabla de decisiones); 2.x detrás de `asia_2_x` (apagado), todo simulado y sin instalar: auditoría de CLIs, cargador de SKILL.md, Obscura por MCP, ingeniería inversa del Laboratorio, política de autoinstalación de MCP, vigía de repos, proveedores con tope de 5 USD/mes, búsqueda web corroborada y propuesta de /silencio en reuniones; diseño de ARTEX, modelo sin censura, T, P, Q, Z5, X y O en docs/planes/2x_DISENO.md (con lo que necesita mi «sí»). Detalle y pruebas manuales en docs/planes/RESUMEN_NOCHE.md.
- 6-dic: acepté por escrito las decisiones 1 y 3 a 11 de docs/planes/2_0_FALTA.md con la recomendada; `aprendizaje.activo` queda APAGADO en 2.0 (se reconsidera con el servidor L o con confirmación por cada hecho); modos de pip-audit, `pipx run` y `uvx` pasan a 2.x. Registrado en 2_0_PLAN.md (sección 6). Ningún criterio se marca cumplido: faltan mis pruebas manuales.
- 6-dic (noche), sin push: B8 cerrado en docs (INSTALAR_2.0, scripts/b8 listos sin ejecutar, 2_0_FALTA con mis 11 decisiones); Z4 recoloca la pila al restaurar; aprender prefiere la página del sujeto; preguntas de MCP mejor redactadas; `.bandit` con prueba y el laboratorio lo respeta; tres mejoras detrás del flag nuevo `asia_2_x` (apagado, no está en defaults.json): estado y onda en /ventana, apps verificadas, «¿Quisiste decir…?» y /ayuda; menores (carpeta vs archivo, escritura atómica, aviso «se ejecuta solo» con carpetas). Revisión final de Opus con 12 hallazgos, corregidos. Detalle en docs/planes/RESUMEN_NOCHE.md.
- 6-dic, sin push: el filtro de cita exige el sujeto de la consulta (nombres propios) en la cita o en el título/URL de la página, y si la página es de otro, junto a lo afirmado; arregla los hechos falsos de Petrović en Hermite. Revisado por Opus. Límites conocidos: consultas sin mayúsculas, siglas sin su forma expandida, páginas tipo «Alumnos de X».
- 6-dic, sin push: check_aprender --real ahora registra cuántos hechos propuso el modelo y cuántos descartó cada filtro
  (solo cuentas y motivos). El filtro de cita ya no tropieza con marcas de nota ([nota 1]) ni exige que la cita repita
  las palabras de la pregunta («nació»). Con pruebas simuladas de Curie y Hermite. Falta repetir el check real.
- 6-dic, sin push: /delegar con 0 cambios borra la rama (no queda rama basura; ya era así) y check_delegar.py deja de
  exigirla cuando el resultado dice "No hubo cambios"; con cambios sigue exigiendo asia/delegado-*. Con pruebas.
- 5-dic, sin push: ensayo de M 0/1 (03_slugify), por calidad del 7B (borró una función que ya estaba). M ahora
  rechaza ese intento si ninguna prueba cubre lo borrado, y el prompt pide conservarlo. B3 recortado (R9): /m
  experimental, con aviso en plan, hacer y retomar; check_m ≥ 6/10 pasa a 2.x como medida informativa.
- 5-dic, sin push: en modo normal, las consultas y descargas a es./en.wikipedia.org (https) ya no preguntan y quedan
  en la bitácora (web.wikipedia_sin_preguntar, por defecto true). Todo lo demás, igual. Revisado por Opus. Cambian
  las pruebas 3 y 8b de PRUEBAS_SEMANA.md.
- 5-dic (noche corta), sin push, sin red ni modelo ni instalaciones, flag apagado: 2_0_FALTA.md al estado real;
  docs/INSTALAR_2.0.md escrito; pytest puede correr con el flag encendido (--asia-2-0). PLAN.md sigue y no hay
  etiqueta. origin/main ya tenía todo lo anterior. scripts/b8/ listos sin ejecutar; pytest completo con el flag apagado en verde (6337, 2 saltadas); con el flag encendido dio 30 fallos de pruebas de 1.0, arreglados y probados por archivo. Detalle en docs/planes/RESUMEN_NOCHE_2026-12-05.md.
- 5-dic, sin push: lote de seguridad y búsqueda. Enlaces duros sin otros nombres se niegan y "confirmar cambio"
  reemplaza el archivo sin escribir a través del enlace; rutas de red o de dispositivo de un pendiente se niegan
  antes de tocarlas; las pruebas vigilan memory/*.json y apps.json; crear un test_*.py pide confirmación; una
  pregunta del mundo ya no va a la biblioteca: "No lo sé" y oferta de buscar en internet. Queda: file_tool aún
  escribe sin reemplazo atómico, y /buscar sigue enseñando fragmentos (es petición expresa).
- 5-dic, sin push: M reproducido con el plan real del ensayo y corregido (una función = un paso, también al dividir);
  el dato de la pregunta de Wikipedia no está en el artículo, hay pregunta nueva; data/salidas/ fuera de git.
- Noche del 4 al 5-dic, sin push: pruebas aisladas de settings.json; revisión Opus corregida; laboratorio sin
  repetidos; M junta pasos de una misma función; pipx/uv tool preguntan por el paquete; envío vetado al prepararlo;
  una delegación a la vez. pytest completo en verde (6246, 2 saltadas). Qué falta de 2.0: docs/planes/2_0_FALTA.md.
- 4-dic (tras la revisión Opus), sin push: los pendientes de memory/ no se crean con las herramientas; "confirmar
  cambio" muestra y revalida el destino real; las rutas UNC o de dispositivo cuentan como protegidas, y .pdbrc,
  *.vbs, *.psm1, pre-commit, .mcp.json, .gitattributes y CLAUDE.md piden confirmación.
- 4-dic, sin push: crear o anexar en archivos que se ejecutan solos pide confirmación y en .git o la memoria de
  Asia se niega, con o sin asia_2_0; el prefijo largo de Windows se quita al normalizar rutas; data/config_buena/
  no se puede escribir y data/m/ queda fuera de git. pytest completo en verde (6150, 2 saltadas).
- 3-dic (viernes de arreglos), sin push, sin instalar ni descargar: ninguna acción escribe config/defaults.json y un
  JSON de config roto ya no tumba Asia; TLS de la web con certifi; /m pide la prueba primero; "deshaz eso" ya no
  pierde la copia; BOM, aviso .env, check_mcp, cuenta de ventanas y paso 7 de Z4. Los dos archivos "con datos
  personales" del historial no los tienen (settings.json: 7 ajustes; preferences.json: vacío). Propuesta de carpeta
  temporal en docs/planes/TMP_DISENO.md, sin implementar.
- 1-dic, mi decisión: Brave pasa a 2.x; en 2.0, B4 se cierra con Wikipedia. Para el viernes 4-dic: pipx/uv tool
  install sin la pregunta del paquete y el .bandit de la raíz que bandit ya no lee. Solo documentación.
- 1-dic: idea nueva en la hoja de ruta (2.x): skills externas en formato SKILL.md. Solo documentación.
- 30-nov (tarde), sin push, flag apagado, sin red ni modelo ni instalaciones, un commit por paso con pytest completo en
  verde. Opus revisó D3 y los dos últimos arreglos de pip-audit: D3 dejaba un falso "limpio" en bandit (una carpeta
  llamada "," lo dejaba sin revisar código); arreglado y revisado otra vez. El launcher ya avisa cuando fallan los
  recordatorios. PRUEBAS_SEMANA.md, reordenado de martes a jueves con códigos (Mar 1, Mié 1…), y el plan de 2.0
  recalculado con 25 min por pytest completo.
- 30-nov, mis decisiones: acepto las recomendadas de V1, O1–O3 y W1–W3 de 2x_DISENO.md y las 3 que tomó Claude
  ("prohibido en modo confidencial" = prohibido en local; el vigía usa un repo propio; un tipo desconocido en
  programados.json sigue marcando todo el archivo como roto). Brave: sin decidir.
- 30-nov (analizadores y planes), sin push, flag apagado, sin red ni modelo ni instalaciones. B8 quedó listo para
  ejecutarse (docs/planes/B8_ACTIVACION.md: lista de encendido y vuelta atrás; nada ejecutado). 1.1: arreglados los
  hallazgos seguros de ruff, bandit y mypy en 6 commits con pytest completo en verde (dos fallos reales: la
  programación se caía con una entrada mal formada y un chart UTF-16 esquivaba el filtro XML); lo dudoso, en
  docs/planes/1_1_ANALIZADORES.md. Opus revisó en solo lectura. 2.x: diseño de Obscura y del vigía de repos
  (docs/planes/2x_DISENO.md), sin código.
- 30-nov, mi decisión 2: config/settings.json y memory/preferences.json no tienen secretos; no se reescribe el
  historial. El MCP de git sigue negado sobre C:\Asia.
- 30-nov (después, con mis respuestas): implementadas las decisiones 2 a 8, un commit cada una con pytest completo en
  verde, sin push. Opus revisó en solo lectura: los arreglos anteriores, limpios; pip-audit no (el modo del .venv
  leía fuera del repo). Arreglado y revisado otra vez: limpio. Sus modos siguen desactivados hasta que yo lo diga.
  El MCP de git ya no trabaja sobre Asia: su historial tiene config/settings.json y memory/preferences.json.
  Detalle: docs/planes/NOCHE_REPORTE.md, sección 11.
- 30-nov (noche sin mí): 5 pasos en main, sin push, flag apagado, un commit por paso con pytest completo en verde.
  `config/defaults.json` protegido; dos revisiones de Opus (la grave, anterior y también de 1.0: una ruta de red con
  barras mezcladas esquivaba las protecciones; arreglada); instaladas las herramientas de B5 y B7; `check_mcp` real
  4/4 y el laboratorio sobre Asia da resultado en 7 herramientas (tras arreglar que 4 no funcionaban); los 3 puntos
  de B7 cerrados; `pip-audit` ya no ejecuta código del repo, con sus modos aún desactivados. Nada probado con modelo,
  Claude Code ni web. Decisiones que me tocan y pruebas: docs/planes/NOCHE_REPORTE.md.
- 29-nov: cuarta revisión de Opus (solo lectura) sobre los dos últimos commits: 6 hallazgos de 2.0, arreglados en
  main, sin push. Los dos graves: unas rutas especiales de Windows esquivaban las políticas del motor (se podía
  leer settings.json) y el delegado ejecutaba el filtro de git de un submódulo (ahora no delega un repo con
  submódulos). Sin otra revisión. Los 3 puntos abiertos de la revisión anterior quedan anotados en B7, y
  PRUEBAS_SEMANA.md ya incluye abrir apps y /pegar.
- 29-nov: terminado en main, sin push: ningún lanzamiento toma ya programas de la carpeta actual (git, powershell,
  nvidia-smi, abrir apps y MCP) y config/ tiene la protección de carpetas. Opus hizo una tercera revisión en solo
  lectura; lo más serio (anterior): un proyecto ajeno podía hacer que git ejecutara un programa suyo al resumirlo
  o delegarlo. Arreglado; esos arreglos no pasaron por otra revisión. Abrir apps, el historial y el OCR cambian
  también en 1.0. pip-audit sigue sin instalar. Detalle y lo abierto en 2_0_PLAN.md.
- 29-nov: idea nueva en la hoja de ruta, dentro de "Automejora supervisada": vigía de repos. Solo documentación.
- 29-nov: segunda revisión de Opus (solo lectura) sobre los arreglos sin revisar: 8 fallos y un hueco de prueba,
  arreglados en main, sin push. Los tres más serios: "escribir" sobre una carpeta esquivaba la protección de R8; la
  comprobación de rutas de red de la auditoría se saltaba con barras mezcladas o desde una subcarpeta; y la
  limpieza de la sesión del delegado no volvía a mirar si había un enlace. Detalle y lo abierto en 2_0_PLAN.md.
- 29-nov: revisadas las 11 coincidencias de la auditoría: todas son claves falsas de prueba (ninguna coincide con
  las de esta PC). Arreglado en main, sin push: run_command, los analizadores y /arnes ya no toman programas de
  la carpeta actual (core/programas.py). Quedan otros lanzamientos por nombre (git de delegar y M, powershell,
  nvidia-smi, abrir apps, MCP; lista en 2_0_PLAN.md).
- 29-nov: R1–R8 implementadas en main, sin push, flag apagado, un commit por cambio (detalle y lo abierto en
  2_0_PLAN.md, "Decisiones del reporte de la noche"). Redirecciones que preguntan antes de salir; criterio de B4
  por motor; auditoría de lo que git sigue y de lo pendiente de push; sesión propia del delegado; programados y
  gastos protegidos; el PDF se lee en un proceso que se mata a los 30 s. Los dos modos de pip-audit quedan
  desactivados hasta comprobarlos con él instalado. Una revisión de Opus halló 8 puntos: arreglados 6 y parte de
  otro (el DNS, solo en los saltos); abierto lo que cambiaría qué se conserva de la sesión del delegado. Nada probado
  con red, modelo ni Claude Code. Mis pruebas del martes al jueves: docs/planes/PRUEBAS_SEMANA.md.
- 29-nov: decidí las 8 preguntas del reporte de la noche (2_0_PLAN.md, "Decisiones del reporte de la
  noche", R1–R8). Solo documentos: nada implementado todavía; falta que apruebe el orden. Brave queda
  pendiente hasta que revise su precio. El ensayo de 3 tareas de /m lo hago el martes 1-dic.
- 29-nov (cierre de la noche): B3–B7 avanzados en main, sin push, flag apagado; ninguno cumple aún
  su "Terminado" (piden modelo, red, instalaciones o que yo esté). Tres revisiones de Opus, con sus
  hallazgos arreglados. Reporte, decisiones mías y pruebas: docs/planes/NOCHE_REPORTE_2026-11-29.md. Sigue:
  mis pruebas manuales y luego B8.
- 29-nov: B7 de 2.0 hasta donde se puede sin instalar: una herramienta caída sale "desconocido",
  nunca "limpio" (atheris salía limpio sin analizar nada), y un solo "sí" por corrida; sin él no
  corre ni pytest ni mypy. Parches de rea sin aplicar.
- 29-nov: B6 de 2.0 hasta donde se puede sin Claude Code real: /delegar (pregunta cada vez, no
  fusiona), solo se presta una copia de mi sesión en un HOME aparte y check_delegar lo comprueba
  cuando yo lo corra. Arreglado: .credentials.json no estaba protegido. Opus halló 5 fallos más,
  arreglados. Abierto: renovar el token dentro de la copia podría cerrarme la sesión.
- 29-nov: B5 de 2.0 hasta donde se puede sin instalar: mcp-server-git queda de ejemplo en
  docs/ejemplos/mcp_git.json y check_mcp.py lo prueba cuando lo instale. Arreglado: leer un
  repositorio de fuera con repo_path no se preguntaba.
- 29-nov: B4 de 2.0 hasta donde se puede sin red: investigar ya extrae afirmaciones con el 7B local
  y hay una prueba de humo (check_aprender --real) que corro yo. Arreglado: la clave de Brave viajaba
  a cualquier servidor al que redirigiera. Con Wikipedia sola no se llega a 2 fuentes.
- 29-nov: B3 de 2.0 (agente M y /m) hecho en main, sin push, con el flag apagado. /m plan propone
  pasos; /m hacer copia la carpeta a un sandbox fuera del repo, pregunta antes de cada pytest y deja
  un parche que aplico yo; un "no" para la corrida y /m retomar la sigue. Opus revisó los permisos:
  3 fallos graves reproducidos (lo que las pruebas dejaban en el sandbox entraba al parche) y 5
  menores, arreglados. Sin medir con el 7B: son 48 preguntas como mínimo y tengo que estar.
- 28-nov: arreglado en 1.0 (sin flag) que un nombre de proyecto como "..\x" escribiera o leyera fuera
  de memory/projects: no se guarda como proyecto activo, no se resume ni se anota, y su resumen no se
  lee. Los 4 parches de rea están en docs/parches/rea/ (sin versionar ni aplicar): entran limpios en
  serie, pero duplican core/laboratorio y su ejecutor corre fuera del motor; detalle en 2_0_PLAN (B7).
- 28-nov: B2 de 2.0 (conectar a Brain) hecho en main, sin push, con el flag apagado; ningún caso del
  golden de 1.0 cambia al encenderlo. Con el flag: mis reglas "prohibido" paran también cambiar el
  proyecto activo, guardar el resumen e indexar; un motor por sesión que pregunta y recibe el sí en el
  mensaje siguiente (texto o voz); /permisos, /deshacer, /mcp, /laboratorio, /gastos, /saber, /arnes,
  /aprender, /aprendido y /programar (recordatorios cada 30 s). Opus revisó el diff: 6 hallazgos,
  arreglados. Falta mi prueba manual; investigar en la web no aprende nada hasta B4. Abierto en
  2_0_PLAN.md (B2). Sigue B3.
- 28-nov: la caída de espacio en disco no era de Asia: dos archivos grandes de ese día en Descargas y
  en %TEMP% (75 GB). Quedaban 54 GB libres. No se borró nada.
- 28-nov: B1 de 2.0 (huecos de seguridad) hecho en main, sin push, con
  el flag apagado. El delegado ya no ve lo protegido (queda fuera de su
  copia) y su hook revisa Grep/Glob; M y el delegado nunca corren pytest
  sin preguntarme (fuera trust_guard y --confiar-aislamiento; check_m
  necesita que yo esté presente); con asia_2_0, mis reglas "prohibido"
  paran las confirmaciones de 1.0; y el modo autónomo del aprendizaje
  exige "sí en esta sesión". Falta probar el delegado con Claude Code
  real (B6). Lo que quedó abierto está en 2_0_PLAN.md (B1). Sigue B2
  (Brain), cuando dé el ok.
- 28-nov: B0 de 2.0 hecho (119 GB libres, árbol limpio, pytest de
  partida en verde). Decisión 5: opción A, preguntar antes de cada
  ejecución de pytest.
- 28-nov: aprobé el plan de 2.0 con las recomendadas en las 16
  decisiones (anotadas en 2_0_PLAN.md). B1 exige además que M nunca
  corra pytest sin preguntarme (hay 3 rutas que hoy lo hacen). Ideas
  nuevas en la hoja de ruta: Obscura (F6) y CLI-Anything (2.x).
- 28-nov: plan para terminar 2.0 en docs/planes/2_0_PLAN.md (B0–B8,
  unas 40 h de Claude, 16 decisiones); sin implementar.
  Hallazgos a atender antes de encender asia_2_0: el Grep/Glob del
  delegado sin ruta; encender el flag no aplica las reglas "prohibido"
  en las confirmaciones de 1.0; y el agente M correría pytest de código
  suyo sin preguntar. C: tiene menos de 1 GB libre.
- 28-nov: Z4, cambio: si al entrar en /silencio no hay ventanas de mi
  lista a la vista, pregunta igualmente y, con el "sí", vigila las
  nuevas.
- 27-nov: Z4 (ocultar ventanas ajenas) implementado en main, pasos 1–5:
  /ocultar guarda la lista de apps; en /silencio pregunta si minimiza sus
  ventanas (y las nuevas, cada 2 s); /mostrar o /sin silencio restauran;
  /salir en silencio no restaura y al volver a abrir pregunta. Nivel
  Ejecutar (motor con asia_2_0, puente con él apagado). Una revisión de
  Opus halló 4 fallos de consentimiento, registro y privacidad, ya
  arreglados. Falta la prueba manual (Z4_PLAN.md, sección 6): programa de
  administrador sin comprobar; maximizada y foco medidos solo con
  ventanas propias.
- 27-nov: plan de Z4 aprobado con las decisiones recomendadas (A–E),
  en docs/planes/Z4_PLAN.md.
- 27-nov: decisiones de Z3 aplicadas. Lo oído en una reunión lleva la
  etiqueta propia "reunion": sale a un proveedor externo solo si se
  autoriza ese envío, también en modo abierto (un "todos" de
  --allow-external no vale); en el historial no vuelve a salir, ni lo
  que el modelo local responda viéndolo. En local la conversación sigue
  pudiendo referirse a lo oído. soundcard no se instala por ahora: se
  decide tras la prueba con audio real.
- 27-nov: Z3 hecho en main: en modo silencioso, "/escucha" activa la
  escucha de la reunión (no la palabra de activación) y Enter en una
  línea vacía (terminal o ventanita) oye el audio de la PC por loopback
  (core/voice/loopback.py), lo transcribe con Whisper y responde corto
  en texto con la marca 🎧 (core/voice/meeting.py); "/sin escucha" o
  "/sin silencio" la quitan. Lo oído va al chat como dato con etiqueta
  local, sin acciones ni comandos, y no entra al resumen de la sesión.
  El audio no se guarda en disco. Con la ventanita abierta, todo sale
  solo en ella, y al cerrarla la escucha se apaga; sin ventana, sale en
  la terminal. En esta PC usaría "Mezcla
  estéreo" (WDM-KS), que solo oye la salida Realtek; soundcard sigue sin
  instalar. Falta probarlo en una reunión real. Sigue Z4.
- 27-nov: Z2 (ventanita) hecho en main: en modo silencioso, /ventana
  abre una ventana siempre encima que no sale en capturas (Windows
  10 2004 o posterior; en Linux y Mac avisa y no la abre). Tiene su
  propia conversación y no guarda pendientes, memoria, cambios ni
  ejecuciones. Probado con captura de pantalla real; falta probarlo
  compartiendo en Zoom. Sigue Z3.
- 27-nov: Z1 (modo silencioso) hecho en main: /silencio o "modo
  silencioso" apaga voz y escucha y deja respuestas de 1 o 2 frases
  (tope 120 tokens; "a fondo" o "con detalle" amplían esa vez); /sin
  silencio deja la voz y la escucha como estaban. Sigue Z2. Falta
  probarlo con micrófono.
- 27-nov: Asia 1.0 etiquetada (v1.0) y 2.0 fusionada en main
  (2.0-maraton2 y después 2.0-fable, que incluyen 2.0-permisos y
  noche-2026-11-11). Sin push. Respaldo previo: rama pre-merge-2.0.
  pytest completo: 2981 pasan y 1 saltada tras la primera fusión;
  4259 y 2 tras la segunda (rc=0 las dos). El código de 2.0 sigue
  detrás de asia_2_0 (apagado). generar_wake.py: por defecto es el de
  v0.3 (mismo plan y audio); lo de la noche del 11-nov queda apagado
  como --sin-homofonos (quita "oye así", "hoy así", "hoy hacia"...) y
  --positivos-ajustados. Las notas "sin fusionar" de abajo son
  anteriores a esta fecha.
- J3, "Oye Asia":
  - v0.1 entrenado en Colab: 7/20 con mi voz; aprendió mal (necesita
    una frase detrás y "hoy hacia" lo activa).
  - v0.2 preparado: sintetico.zip rebalanceado (5000 positivos, la
    mitad "oye Asia" sola; 3000 negativos con más peso en los
    confundibles), cuaderno test/manual/colab/entrenar_oye_asia.ipynb
    (50 000 pasos, dos rondas de aumento) y empaquetar_mi_voz.py.
  - Herramientas listas: comparar_wake.py --audios elige modelo y
    umbral con mis grabaciones; secuencia en docs/J3_V02.md.
  - v0.2 medido: 62–66 % de aciertos y 42–88 falsas/h (no cumple).
  - v0.3 preparado (rama wake-v03): 48 000 clips de Piper con 6
    hablantes (es_MX, es_ES, es_AR), tono, distancia y 2 h de habla
    general, generados en Colab por bloques (generar_oye_asia.ipynb);
    mis grabaciones con 20 aumentos, y el conjunto de prueba bloqueado;
    layer_size 32 y 64 con el mismo dataset. Secuencia: docs/J3_V03.md.
  - v0.3 elegido e instalado en main (19-nov): l32, umbral 0,75,
    wake_min_chunks 5 (19/20, 0 falsas en 30 min). Rama wake-v03
    fusionada; modelo en data/models/openwakeword.
  - Hechas las pruebas en vivo con check_wake (--aciertos 20 y
    --falsas 60).
- Voz propia:
  - 19 audios de una persona que dio permiso (uso privado), 750
    frases transcritas con small y turbo; revisadas a mano: 747
    aceptadas y 3 descartadas. Exportado en
    C:\AsiaVoz\dataset\fa\exportado\.
  - Dataset final (11-nov-2026), a 22 050 Hz y fuera del repo, en
    C:\AsiaVoz\dataset\fa\: fa_normal y fa_atenuado (silencios
    internos -24 dB), cada una con 747 frases, 52,2 min y su zip
    (~108 MB). Validadas: mono, 22 050 Hz, metadata cuadra.
  - numeros_a_palabras.csv (32 frases con dígitos o %, columna
    "final" para corregir a mano; 5 con nota para escuchar el
    audio) en C:\AsiaVoz\dataset\fa\. dataset_final.py --reemplazos
    lo aplicó: variantes regeneradas con las 32 frases
    en palabras (las anteriores, en fa\sin_reemplazos\).
  - Cuaderno test/manual/colab/entrenar_voz_propia.ipynb (sin
    probar en Colab), con modo humo (SMOKE = True: 20 frases, ✅/❌
    de max_time, reanudar y exportar/sintetizar), y pasos en
    docs/VOZ_PROPIA.md, sección 6.
  - Decidido: 22 050 Hz; base es_MX/ald/medium, plan B sharvard F.
  - Falta: confirmarle a ella que sus audios irán a Colab,
    subir el zip a Drive, correr el modo humo, entrenar (3–12 h en 2–3 sesiones), probar la voz
    con voice.tts_voice y vaciar la Papelera de Drive.
- Cierre de 1.0 (docs/CIERRE_1.0.md, 2026-11-10):
  - Primer audio de las acciones: explain_file 4,2 s y
    summarize_file 5,0 s sin micrófono (antes 21,5 y 21,1), con
    qwen3 para la respuesta breve.
  - check_* sin micrófono: todos en verde (Wikipedia 11/12 con las
    palabras clave y la pregunta unidas; check_intents 49/49).
  - Tareas largas con voz: aviso fijo en 0–0,4 s, review_file 22,7 s
    (≤ 25) y /buscar 26,8 s de mediana (25,7–31,8; antes 41,2), que
    cumple el criterio nuevo: p50 ≤ 32 s en 5 corridas. Acercarlo al
    piso de 26–27 s queda como deuda 1.1 (docs/CIERRE_1.0.md, sec. 4).
  - Por voz, "busca en la biblioteca…" va a /buscar y "explica
    timing.py" busca el archivo (pregunta cuál si hay varios).
  - check_voz con el micrófono (12-nov): el primer turno de cada
    sesión tardaba 5,3–6,2 s en voz a texto (Whisper en frío; límite
    4 s). Ahora Whisper se calienta en segundo plano al arrancar con
    voz (5,8 s → 2,8 s en la medición); "explica ROADMAP" sin
    extensión prueba .md, .txt y .py (una coincidencia se usa, varias
    se preguntan); y una respuesta que llega a answer_limits termina
    en la última frase completa (en pantalla se muestra frase por
    frase). Segunda medición: "explica ROADMAP a fondo" iba a
    review_file_deep y mandaba ~56 000 tokens al 7B (228 s, reporte
    vacío); ahora "explica/resume X a fondo" va directo a
    explain_file/summarize_file, y review_file_deep parte en trozos
    (máx. 5) el archivo que no cabe. Además el modelo de intención se
    calienta al arrancar, con una intención de prueba (primera intención
    1,8 s → 0,5 s). Tercera medición (12-nov): "a fondo" respondió completo
    (36 s; primer audio 22,1 s por la carga del 7B); ahora avisa antes con
    "Va, lo reviso a fondo, dame unos segundos." (criterio propio: aviso ≤ 2 s,
    primera frase ≤ 30 s). "Qué hora es" da la hora local sin modelo. "Con texto"
    (Whisper) se resuelve a CONTEXTO.md por parecido, y "contexto" está en el
    vocabulario. Causa de la intención de 2,8 s: no es CPU; es la conexión nueva a
    "localhost" tras >5 s (2,05 s en client.ps()); aplicado el arreglo (127.0.0.1 en
    IntentEngine y OllamaProvider, test_host_directo.py). Falta repetir la
    medición final con el micrófono (el aviso de "a fondo" ya se oyó bien: primer audio
    15,7 s). Cuarta medición: la intención bajó a 0,7 s; el calentamiento de qwen3 ya usaba
    las mismas opciones que la charla (la carga de ~6 s es el arranque en frío: 7,4 s solo,
    10,2 s con Whisper y Piper); tras "a fondo" el 7B se descarga y qwen3 se recarga en
    segundo plano mientras Piper lee (7,1 s medidos, nunca dos modelos cargados).
    Quinta medición (micrófono): el log de Ollama mostró el 7B y qwen3 cargados a la vez y la
    descarga (keep_alive=0) responde en 27 ms sin confirmar; unload_others ahora espera hasta
    10 s a que ps confirme que se fue y repite la orden (test_descarga_confirmada.py).
    Sexta medición: `ollama ps` ya nunca mostró dos modelos; la intención seguía pagando 7,4 s porque
    el resumen de sesión (ollama_model = 7B) cargaba el 7B al quedar libre y lo cancelaba el siguiente
    mensaje; other_model_in_use ahora lo frena si hay otro modelo cargado o la recarga sigue.
    Con 9be9fca "Resume el archivo contexto" salió con intención 1,8 s, carga 0,0 s y primer audio 8,6 s.
    Whisper oyó "en Fondant"/"el actual ROADMAP": core/voice/corrections.py los corrige al final de la
    frase ("en fondo"/"en fondant" -> "a fondo") y al principio ("explica el actual X" -> "el archivo X").
    /buscar con voz: si el 7B se precargó (lo use o no: en check_voz el 7B respondió y la intención
    siguiente pagó 6,8 s), qwen3 vuelve en segundo plano al terminar (descargar 7B, cargar qwen3;
    test_recarga_tras_buscar.py). Segunda /buscar por voz: 19,7 s en total (la primera, 78,2 s). El "total" nunca incluyó la lectura
    (answered se marca antes de leer): los 78,2 s de la primera búsqueda por voz eran tiempo real.
  - docs/DEMO.md es la lista para grabar.
  - /buscar de la demo (27-nov): "en/in ROS 2" ya nombra la fuente
    ros2, y su glosario (copia en docs/ejemplos/glosario_ros2.json)
    traduce ES→EN solo si la pregunta dice ROS 2 y añade el comando
    "ros2 pkg create --node-name". La recuperación ya trae "Create a
    package" en los dos idiomas. El 7B sigue irregular: líneas
    verificadas en 3/6 (español) y 1/6 (inglés); trampa del firewall
    0/8. check_rag: ranking 20/20 en el top 5, punta a punta 20/24 y
    0/9 trampas. Descartado: opciones repetibles (siempre NINGUNA) y
    decidir fragmento por fragmento (citaba ufw de ROS 2 en la trampa
    del firewall, 2/5).
  - Seguridad (2 arreglos de docs/DISENO_PERMISOS.md, sin el motor):
    forget pregunta "¿Borro «X»? s/N" antes de borrar (lo que se
    borraría va en pantalla entre corchetes; la voz dice solo la
    pregunta), y "confirmar cambio" no escribe si el archivo cambió
    desde la propuesta (sha256) y ofrece volver a proponer. Siguen
    para 2.0 los demás huecos: deshacer, bitácora de decisiones y
    una sola frase de confirmación.
  - Para 1.0 solo quedan J3 (17/20 o más y 0,5 o menos falsas por
    hora), check_voz --timing con el micrófono y grabar la demo.

- Noche del 2026-11-11 (rama noche-2026-11-11, sin fusionar ni push;
  docs/NOCHE_REPORTE.md y docs/NOCHE_PREGUNTAS.md): generar_wake.py
  sin negativos casi homófonos y con positivos sin silencio largo ni
  cortados (hay que regenerar sintetico.zip); explorador de modelos
  de solo lectura (python -m core.model_explorer); esqueleto de
  check_m con 10 tareas (M aún no existe).

- Maratón del 2026-11-11 (rama 2.0-permisos, sale de
  noche-2026-11-11; sin fusionar ni push; docs/MARATON_REPORTE.md y
  docs/MARATON_PREGUNTAS.md): motor de permisos (core/permissions:
  libre/preguntar/prohibido, políticas fijas, bitácora
  logs/permisos.jsonl, sí/no por voz o texto); M modo maratón
  (core/maraton: sandbox con git, prueba y commit por paso, escalera
  de ayuda, lección); check_m con verificador y --modo local; N sin
  hardware (core/mcp: cliente MCP por stdio con permisos). Fable
  revisó el motor y M (27 hallazgos, todos arreglados). Nada
  conectado a Brain todavía.

- Maratón 2 (rama 2.0-maraton2, sale de 2.0-permisos; sin fusionar
  ni push; docs/MARATON2_REPORTE.md y docs/MARATON2_PREGUNTAS.md).
  Todo detrás del flag asia_2_0 (apagado) y sin conectar a Brain:
  - Pruebas de M con guardia (job object y audit hook). No es una
    garantía: hay un residuo conocido, así que por defecto pregunta.
  - /permisos, /deshacer (con copias) y /mcp con un servidor de solo
    lectura.
  - Capa de proveedores (providers/capa.py).
  - Programación y recordatorios (core/programacion.py).
  - Delegar a OpenCode o Claude Code, solo con un ejecutor falso
    (core/delegar.py).
  - Formatos y Knowledge Manager con FTS5 (core/formatos.py,
    core/conocimiento.py).
  - Arnés de ediciones verificadas (core/arnes.py).
  Fable revisó los bloques 1 y 2 (5 hallazgos, todos arreglados) y,
  después, los bloques 3 a 7 (23 hallazgos, arreglados con su prueba
  salvo lo que decide el motor; ver el reporte). Decisiones del
  usuario aplicadas: M no confía en la guardia (pregunta), tope de
  5 USD al mes en proveedores (tarifas en 0), pypdf instalado y 10 MB
  para docx/xlsx/pptx/pdf. 2740 pruebas pasan.
- Maratón Fable (16–17 nov, rama 2.0-fable sobre 2.0-maraton2, sin
  push ni merge): motor de permisos completo (etiquetas web y
  herramienta, puente de las confirmaciones de 1.0, «qué has hecho
  hoy», «deshaz eso»), run_command, libro de gastos y /gastos,
  OpenRouter simulado, agente M, delegación con hook, MCP con lista
  vacía, búsqueda web y autoaprendizaje (check_aprender --simulado
  17/17, 0 falsas, 0 inyecciones, 0 fugas) y laboratorio. Ningún
  check_* bajó. Detalle en docs/PROGRESO_2.0.md.

## Hoja de ruta
- 💡 11-dic: /imagen y texto en vivo (2.x); súper-resolución y asistente en segundo plano «Duet» (3.0).
- 💡 11-dic: «Dispositivos» (2.x, solo idea): descubrimiento de solo lectura (mDNS + ARP), transmitir a mi TCL con Cast, control
  de la TV, Wake-on-LAN; diseño en 2x_DISENO.md, sección 14. Sin código ni dependencias.

### HECHO
- 1-ene: 🔄 rama `avatar-realista`: bóxer realista animada, ventana propia (.exe) y definición primero en Wikipedia; falta tu prueba.
- 31-dic: 🔄 rama `noche-30dic`: los seis fallos del examen (recordatorios, días que faltan, biblioteca, código en el chat, fragmentos y criterios del examen).
- 30-dic: 🔄 rama `noche-30dic` (sin push): examen local, diagnóstico, capa de plataforma, diseño de proactiva y RAMAS.md.
- 29-dic: 🔄 rama `arreglos-2-1` (sin push): arreglos de tus pruebas 2.1; Ctrl+F8 para hablar; Gemini CLI fuera (Google ya no deja entrar) con respaldo a AI Studio.
- 29-dic: 🔄 rama `integracion-x2` (escritorio-app + x2-puntos, sin push): app conectada en Dispositivos y Modelos y gasto, «sí» desde la app para quitar acceso, rutas `/agente/…`; solo diseño: control de la laptop, consejo y Akira, reloj y lentes propios (2x_DISENO.md §30 a §33). Falta tu prueba.
- 28-dic: 🔄 rama `escritorio-app` (desde `lote-b1`, sin push): app de escritorio con ocho pantallas en ventana propia (modo app de Edge/Chrome), tras `asia_2_x`; chat, estado, avisos y forma son reales y lo demás dice «Datos de ejemplo» (`core/x2/panel.py`). Falta tu prueba. Ver docs/planes/RESUMEN_NOCHE.md.
- 25-dic: 🔄 fecha y hora: el chat recibe la del equipo en cada turno (hacia la nube, sin la zona) y «qué día es hoy», «fecha» y «con fecha» se contestan sin el modelo; falta probarlo tú con qwen3.
- 21-dic: rama `x2-escritorio`: 🔄 app de escritorio (orbe + marcador del bóxer), 🔄 O1 servidor real, 🔄 autoaprendizaje 2.x con verificador, 🔄 contador de Claude, 🔄 bots ajustados, 🔄 cortafuegos de Ghidra, 📄 diseño del modo código y 📄 Decepticon (2.x, solo anotado); ninguno ✅ hasta que lo pruebes tú. Ver docs/planes/HOJA_DE_RUTA.md.
- 20-dic: rama `x2-conectar`: ✅ Brave real y ✅ OpenRouter real (probados por ti el 20-dic); 🔄 `/bots` (reunión con lo dicho por los demás, cierre con acuerdos y desacuerdos), Z5 traducción en vivo, revisar por tipo (Ghidra salta librerías de terceros) y Gemini CLI por tu plan (escalón 2: OpenRouter :free → Gemini CLI → Gemini API); ✅ solo con tu prueba real (PRUEBAS_SEMANA, E a H y K).
- ✅ 20-dic: `/laboratorio revisar` real con arranque automático (Docker + ARTEX), cifrado C1–C12, Ghidra real, modelo sin censura y Claude por /delegar probados; ver docs/planes/HOJA_DE_RUTA.md («ESTADO REAL AL 20-dic»).
- ✅ 19-dic: `/laboratorio revisar` (código + ARTEX + segunda opinión, un veredicto); arranque automático de ARTEX (arrancador); falta tu corrida real sobre Camelot.
- ✅ 15-dic (noche): seis arreglos de tus pruebas con asia_2_x (pulsar, pregunta de permiso, documentos desde la charla, debate, aviso de /programar, resumen de sesión); falta tu prueba a mano.
- ✅ Cimientos, modelos por dominio, G (confidencialidad), velocidad,
  comandos con "/", I (asia.exe), R (pendientes y resúmenes), GPU y
  estrategia B, H (biblioteca offline), afecto v0, OCR.
- ✅ J1 y J2: voz probada con micrófono, arreglos de Whisper, open_app
  con confirmación, streaming en las acciones; primer audio ≤ 15 s.
- ✅ Wikipedia 11/12, documentos de cierre, identidad visual (orbe).

### Asia 1.0 ✅
- ✅ Etiquetada (v1.0), con "Oye Asia" v0.3 instalado. Cierre hecho el
  27-nov: check_voz, prueba de silencio, demo y README.

### ASIA 1.1 · deuda
- 🔄 Z (modo silencioso): ✅ Z1; ✅ Z2 (ventanita que no sale en
  capturas); ✅ Z3 (escuchar el audio de la reunión; falta probarlo en
  una reunión real); 🔄 Z4 (ocultar ventanas ajenas; falta la prueba
  manual).
- ⬜ /buscar por voz más cerca del piso de 26–27 s (docs/CIERRE_1.0.md,
  sección 4). 🔄 Primera /buscar en frío: por texto ~22 s (~18 s con `asia_2_x`); los 78 s no se reprodujeron
  (docs/planes/BUSCAR_FRIO_8DIC.md).

### VOZ PROPIA
- ✅ Terminada e instalada (23-nov): es_MX-propia-final.
- ✅ Pronunciación (4-dic): config/pronunciacion.json (siglas, palabras en inglés y abreviaturas), editable
  sin tocar el código.
- ✅ Rutas, símbolos y fracciones (4-dic): se leen o se resumen en vez de borrarse (core/voice/paths_speech.py).
- ⬜ Escuchar la segunda tanda de las 30 frases y marcar lo que siga fallando.
- ⬜ "rama" y "guarde" suenan mal en texto normal (frases 13 y 30 de la prueba): es la voz, no el texto;
  anotado, sin tocar.

### ASIA 2.0 ✅ (etiqueta v2.0, ec37d25, 15-dic; push hecho)
- ✅ 2.0-maraton2 y 2.0-fable fusionadas en main (27-nov).
- ✅ Motor de permisos (P): niveles, políticas fijas, modo local,
  desatendido, bitácora enlazada, deshacer, puente de 1.0.
- ✅ Ejecución segura y gastos: run_command, libro con topes, /gastos,
  OpenRouter con transporte simulado.
- 🔄 M (agente de varios pasos): bucle, plan retomable, check_m_agente
  --simulado 3/3. Falta /m, el sandbox en la verificación y correrlo
  con un modelo.
- 🔄 Delegación a OpenCode / Claude Code: hook PreToolUse y relanzar;
  flags sin verificar con las herramientas reales.
- 🔄 N (MCP) cliente: lista vacía, lectura libre, escritura preguntada; mcp-server-git real probado (30-nov).
  Asia como servidor: solo diseño (docs/DISENO_MCP_SERVIDOR.md).
- 🔄 Laboratorio de seguridad: herramientas instaladas y 7 con resultado real sobre Asia (30-nov); falta mi
  /laboratorio y confirmar pip-audit.
- 🔄 1.1: analizadores (6 commits); quedan los dudosos de docs/planes/1_1_ANALIZADORES.md.
- ✅ B3 recortado: /m experimental; probado a mano y check_m_agente 2/3 (mi informe). 2.x: check_m ≥ 6/10.
- ✅ Conectado a Brain (B2), probado a mano el 5-dic. ⬜ Encender asia_2_0 (B8, lista en docs/planes/B8_ACTIVACION.md).
- ✅ Decisiones del 29-nov (R1–R8 en 2_0_PLAN.md) implementadas, con la decisión 14 incluida. 🔄 Falta
  probarlas de verdad (PRUEBAS_SEMANA.md), y decidir pip-audit y las dos decisiones nuevas del 30-nov
- 📄 Instalación escrita (docs/INSTALAR_2.0.md). Qué falta por bloque: docs/planes/2_0_FALTA.md. Mis pruebas manuales
  y B8 ← estás aquí.
- ✅ Tick de la programación (el launcher, cada 30 s, con el flag). ⬜ AppContainer para M (después de 1.0).

- Carpeta temporal propia de Asia: propuesta en docs/planes/TMP_DISENO.md, sin aprobar.

### ASIA 2.x
- 🔄 21-dic (rama x2-modo-codigo, simulado): modo código con sesión persistente de Claude Code; falta la prueba real (`probar_modo_codigo_real.ps1`, PRUEBAS_SEMANA «Modo código»).
- 🔄 22-dic (x2-modo-codigo, sin push): prueba real hecha; arreglado el contexto medido (el JSON de `-p` suma la caché de cada vuelta: daba ~114k tras 2 líneas), aviso de /compact al 80 % (sesión nueva al 92 %), `/deshacer` un paso por archivo y la prueba real sin MAL falsos. Falta volver a medir el contexto con una llamada real.
- 💡 Magnitude (idea, **NO aprobada**): modelos grandes leyendo los pesos desde el SSD, para el servidor L; nada decidido ni hecho.
- 🔄 18-dic (rama lab-artex-auditor, simulado por defecto): `/laboratorio artex auditar` caza informes huecos del pentester (evidencia por clase, delegado una vez, cruce con el código, escalación a nube a mano); falta probarlo con un ARTEX real.
- 🔄 18-dic (rama lab-artex-runbook, simulado por defecto): `/laboratorio artex preparar|apagar|guia|aprobar|revocar` sobre `docs/laboratorio/ARTEX_RUNBOOK.md`; falta probarlo contra tu Docker/Ollama reales. 💡 Que Asia lance la tarea por la API de ARTEX: decisión tuya pendiente.
- 🔄 18-dic (rama laboratorio-plus, simulado): ingeniería inversa con paquete para VM (§24), modelo sin censura reservado (§25), Cloudflare (§26); Shannon solo mirror.
- 🔄 19-dic: avatar del boxer (secc. 27 de 2x_DISENO.md): diseño y boceto de Blender hechos; falta tu prueba en Blender, elegir tecnología de la app y el módulo simulado de estados.
- Todo detrás de `asia_2_x` (apagado). 🔄 12-dic: `/imagen` (solo Pillow), texto en vivo (simulado, sin enganchar),
  `/dispositivos` (capa 1 con datos grabados, sin red) y Duet `/avisos` (sin SearXNG ni Gmail).
- ✅ 8-dic: revisión de seguridad de /cli, /skills, O1, voz y hook del delegado. 🔄 Falta probar el delegado real.
- 🔄 8-dic: números y siglas para la voz (falta oírlos) y conversación seguida / pulsar-y-hablar como módulo simulado.
- 🔄 8-dic: módulos simulados nuevos: /cli, /skills ver|correr y el servicio local de O1 (sin comando). Z5 y X, diseño
  completo en docs/planes/2x_DISENO.md.
- 🔄 8-dic: cableado a Brain y esperando mi prueba (PRUEBAS_SEMANA.md, parte 4): proveedores, /skills, /mcp autorizar,
  /vigia, /buscar --web, /reversa (sin sandbox: no ejecuta) y /modelos recomendar.
- ✅ Hecho con simulación el 7-dic (core/x2/, detrás de `asia_2_x`; falta mi prueba real de cada uno): auditoría de CLIs,
  skills SKILL.md (planos sin ezdxf instalado), Obscura por MCP, ingeniería inversa, política de MCP, vigía de repos,
  proveedores (tope 5 USD/mes), búsqueda corroborada y detección de reuniones. Diseño sin código de ARTEX, T, P, Q, Z5, X y O.
- 💡 Skills externas (SKILL.md) desde skills/: instalar pide mi sí tras la auditoría del laboratorio; scripts en
  sandbox y solo con las herramientas declaradas; piloto, planos con ezdxf (detalle en docs/planes/HOJA_DE_RUTA.md).
- 📄 Obscura y vigía de repos: diseño en docs/planes/2x_DISENO.md (sin código; Obscura no se integra si no se puede
  controlar su red desde fuera).
- 🔄 N / Knowledge Manager: FTS5 y lectores de formatos.
  - 💡 Autoaprendizaje web: búsqueda (Wikipedia, Brave, SearXNG sin
    Google), barrera de la consulta, verificación con citas y varias
    fuentes, almacén aparte y /aprendido. Hecho con simulación;
    falta conectarlo a /buscar y una prueba real con red.
- 🔄 Explorador de modelos: /modelos recomendar (no descarga). ⬜ Especialistas destilados.
- 🔄 Laboratorio (S+, 16-dic): lectores estáticos hechos (PE, ELF, APK, firmware, comparar); adaptadores simulados; falta instalar y medir. 💡 ARTEX como servicio aparte (AGPL-3.0, sin
  mezclar su código; solo objetivos propios o con permiso escrito),
  aislado en contenedor o VM con la red limitada desde fuera (el "sí" de
  Asia solo controla la llamada); un modelo local sin censura solo para
  el Laboratorio; ingeniería inversa y análisis de binarios con el motor
  de permisos y sandbox. ⬜ Falta medir la RAM de ARTEX, PostgreSQL y un
  modelo local corriendo juntos.
- 📄 Shannon (pentester autónomo de apps web, AGPL-3.0): mirror de solo lectura, sin ejecutar; nota en
  docs/planes/SHANNON_NOTA.md. No es un punto a implementar.
- 🔄 14-dic (rama 2x-trabajo, simulado): conversación seguida y pulsar-y-hablar en el launcher, afecto capas 1 a 3,
  dispositivos capas 2 a 4, niveles de proveedores, debate y maestro.
- 🔄 28-dic (rama `x2-puntos`, simulado): J4 (`/fondo`), bots con credenciales limitadas, V (visión), Cloudflare, P, Q, autoinstalación de MCP, CLI-Anything, skills, X1 y O3/O4.
- ⬜ K (avatar bóxer), afecto completo, confidencialidad avanzada.
- ⬜ L: servidor (Jetson para el robot).
- ⬜ Automejora supervisada. 💡 Vigía de repos: resumen y auditoría de los cambios en C:\archivo_repos\ y otros
  que yo elija, sin sobrescribir la copia; aplicar siempre pide mi "sí"; nivel Red.
- 🔄 Cuaderno del sistema en borrador (Brain, permisos, escritura, confidencial, M, delegado, voz, memoria/RAG y Z4);
  se revisa tras v2.0.

## Pendientes míos
- 1-ene: probar `AsiaAvatar.exe` con Asia encendida y voz; mirar el modelo junto a la perrita y decir qué cambiar (`docs/avatar/APP.md`).
- 31-dic: volver a correr scripts\examen\examen_qwen.ps1 y comparar con 24/30; decidir si `/buscar X` (sin «en wikipedia») debe consultar también Wikipedia.
- 30-dic: correr scripts\examen\examen_qwen.ps1; pytest en Ubuntu (docs/MULTIPLATAFORMA.md); contestar las preguntas de 2x_DISENO §34.12; mirar docs/planes/RAMAS.md antes de borrar ramas.
- Repetir en `arreglos-2-1` las filas 🔁 de `docs/planes/PRUEBAS_2_1.md` y decidir si la fusionas.
- Probar `/escritorio` en `integracion-x2` (Dispositivos y Modelos y gasto) y decidir si la fusionas en `main` (docs/planes/RESUMEN_NOCHE.md).
- Probar `/escritorio` en `escritorio-app` (ventana propia y las ocho pantallas) y decidir qué pantalla conectar primero (docs/planes/RESUMEN_NOCHE_escritorio.md).
- Contestar «Necesita tu sí» de docs/planes/RESUMEN_NOCHE_x2.md (28-dic, rama `x2-puntos`), probar los comandos nuevos con `asia_2_x`, y decidir si lo emocional repetido en turnos posteriores debe quedar sin salir.
- Probar en el chat «qué día es hoy» y una pregunta que no sea atajo (p. ej. «cuántos días faltan para año nuevo») para ver que qwen3 usa la fecha del prompt.
- Hacer `docs/planes/PRUEBAS_2_1.md` con `scripts\pruebas\bloqueN.ps1` (1 local, 2 voz, 3 red con tu «sí», 4 Docker, 5 dispositivos); las pruebas viejas de `archivo/PRUEBAS_SEMANA.md` ya no se siguen salvo lo que ahí se cita como hecho.
- Repetir con `PRUEBAS_2_1.md` las filas que fallaron (L11 a L20, L05, L06, L13, L04) tras `lote-b1`; si el chat de `/escritorio` sigue mudo, mirar `logs\servidor.jsonl`.
- Lote siguiente: hallazgos 4 y 6 de la revisión Opus de v2.1 (anotados, sin tocar).
- Repetir la prueba real del modo código (gasta 2 llamadas) y anotar los tokens medidos: debería ser ~20–30k, no ~114k.
- Probar el modo código con el real: `scripts\x2\probar_modo_codigo_real.ps1 -IniciarSesion` (una vez) y luego sin parámetros (gasta 2 llamadas); pruebas MC1 a MC10 en PRUEBAS_SEMANA.md; anotar qué campos de uso trae el JSON y si `/compact` funciona en `-p`. Repetir `/bots reunion` con un bot en nube.
- `docs/planes/RED_SIN_SI.md` resuelto (21-dic, sin push): Wikipedia apagada por defecto (`/wikipedia sesion`), «enviar» sin importe pregunta, `docker compose up` avisa de la descarga, Claude pregunta también en lo sensible, lo exportable pide un «sí por sesión» (global al proceso; decidir si debe ser por conversación), MCP pregunta antes de arrancar (salvo el servidor de archivos de Asia), el script de OpenRouter pide «sí» antes de listar. Quedan las bajas (DNS, `preload` de Ollama remoto, 3 scripts de instalación, CLI de Claude en `/delegar`).
- Probar lo de `x2-escritorio` (FALTA_SANTIAGO, última sección): `/escritorio`, `/forma`, `/servidor`, `/aprender confirmar`, `/proveedores` (contador), `/bots nube`; correr `scripts\x2\firewall_ghidra.ps1` como administrador; decidir three.js + modelo glTF del bóxer y pywebview; leer `MODO_CODIGO.md` y `DECEPTICON_NOTA.md`.
- Pruebas reales de `x2-conectar` (PRUEBAS_SEMANA, pasos E a H): `scripts\x2\probar_brave_real.ps1` y `probar_openrouter_real.ps1` (cada una con su clave en el entorno), `/bots reunion`, Z5 con un video en inglés y `/laboratorio revisar` sobre un proyecto Flutter con su APK. Fusionar la rama y el push los haces tú.
- Fusionar y subir las ramas cuando quieras (el push y la fusión los haces tú): `main` sigue en v2.0; `laboratorio-revisar` es la más completa, y `maraton-2x` y `avatar-boxer` salen aparte. Probar el avatar bóxer y Brave real (con tu `BRAVE_API_KEY`).
- Probar la corrida nueva: `/laboratorio artex correr app` o `/laboratorio revisar C:\Projects\Camelot --nueva` (antes, en la IU de ARTEX: perfil de modelo «Asia» y empresa «Camelot-lab»; Asia no los crea). La revisión real sin `--nueva` ya está probada (20-dic).
- Auditor del pentester (`FALTA_SANTIAGO.md`, «Auditor»): decidir tope de rondas antes de escalar y qué clases pueden ir a la nube; probar `/laboratorio artex auditar` con datos reales de ARTEX.
- Laboratorio ARTEX (`FALTA_SANTIAGO.md`, «Laboratorio ARTEX + Camelot»): decidir proveedor de cerebro (Ollama local, Gemini o Claude) y si Asia lanza la tarea por la API de ARTEX; poner `"laboratorio_artex_2x": {"real": true}`, probar `/laboratorio artex preparar` y `apagar` con tu Docker, y decidir si usas `/laboratorio artex aprobar`.
- Probar `/laboratorio fuente` sobre tu código real (Vault/ghdora) y decir qué sobra o falta; decidir si conectamos `delegar_respuesta` a `/delegar` en solo-respuesta.
- Decir SÍ (o no) a clonar los espejos del examen de estándares: `scripts\x2\lab\clonar_espejos_examen.ps1` (sin `-Si` solo lista; recomendadas: NodeGoat 9 MB, pygoat 19 MB, dvpwa 1 MB, diva-android 0,1 MB, InsecureBankv2 59 MB; Juice Shop 315 MB y WebGoat 107 MB si quieres más). WebGoat: revisa su LICENSE (GitHub no la reconoce).
- Laboratorio+ y Cloudflare: tus «sí» están en `FALTA_SANTIAGO.md` («Laboratorio+»): Frida en una VM, VM/emulador, objetivos en `reversa.objetivos`, medir el modelo sin censura, y Cloudflare (cuenta, `cloudflared`, túnel, Access con MFA, acciones, tope de AI Gateway).
- Anota en papel tu contraseña maestra del llavero (las pruebas C1–C12 de «Cifrado» ya salieron bien); sin ella no hay recuperación.
- Opcional: `scripts\x2\probar_claude_real.ps1` (Claude por /delegar ya funcionó de verdad el 20-dic como segunda opinión) y confirmar `"claude"` en `proveedores_2x.externos`.
- Probar `/laboratorio binario C:\\ruta\\a\\un.exe` tuyo (y `apk`/`firmware` si tienes uno propio) y decir qué señales sobran o faltan; decidir las instalaciones de S+ de `FALTA_SANTIAGO.md` (Ghidra + JDK 25, modelo sin censura) y correr tú los comandos de administrador de WSL2/Docker.
- Correr `/pulsar prueba nativo` (mantener Ctrl+Espacio, hablar, soltar) y pasar el nivel máximo y el «Camino del micrófono»: dice si el remuestreo propio arregla el audio en 0.
- Correr `/voz`, `/pulsar prueba`, mantener Ctrl+Espacio, hablar y soltar (varias veces, también en silencio y sin hablar) y pasar lo que imprime: con eso se arregla `/pulsar` en PowerShell/Windows Terminal.
- Volver a probar a mano el lote del 15-dic (noche): `/pulsar`, «crea un Excel…», `/debate`, aviso de `/programar` y resumen de sesión (docs/planes/FALTA_SANTIAGO.md, «Volver a probar a mano»).
- Leer docs/planes/FALTA_SANTIAGO.md (qué instalar, ajustes y pruebas a mano del maratón 15-dic).
- Contestar «Necesita tu sí» de docs/planes/RESUMEN_NOCHE.md (14-dic): alcance de la
  conversación seguida, criterios del debate, tecla de hablar, texto de riesgo del afecto.
- Probar a mano lo del 14-dic con `asia_2_x` y correr la batería `scripts\b8\bateria.ps1`.
- Correr core/x2/avatar/boxer_blender.py en Blender (Scripting > Open > Alt+P), compararlo con las fotos y ajustar PARAMETROS y PALETA.
- Probar a mano lo del 12-dic (noche): «repite lo que dije», «mucho gusto», «di Te amo lo más alargado posible» con voz, el
  resumen de una reunión con dos posturas (ahora son citas textuales) y «busca en wikipedia …» con y sin internet
  (`test/manual/check_wikipedia_local_web.py --real` sale a la red).
- Probar «quién es Jeffry Epstein» y «quién fue Marie Curie», escrito y por voz, con y sin internet.
- (Hecho el 15-dic: B4 con cita, V1c y V2a.) Probar a mano un programado. Sin marcar en PRUEBAS_SEMANA.md: prueba 5
  (pip-audit), tabla de decisiones, guion del 7-dic (partes 1 a 3), pasos C, D y F, fila 44, R1 a R6, N1 a N4 y D1 a D3.
- Probar N1 a N4 de docs/planes/PRUEBAS_SEMANA.md y contestar «Necesita tu sí» de docs/planes/RESUMEN_NOCHE_2026-12-12_2.md (12-dic).
- Repetir R1 a R6 de PRUEBAS_SEMANA.md («Para repetir el sábado 12-dic»); sin V1c y V2a ✅ no hay b8-flag. Leer docs/planes/RESUMEN_NOCHE_2026-12-12_2.md (4 preguntas) y la sección 15 de 2x_DISENO.md.
- Probar a oído «por ciento» y el tope de lectura (`--voz`, «di te amo lo más alargado posible»), y Z4 con mis apps y la ventanita.
- Orden de tus pruebas (decisión 11-dic): V1 a V4 y la Parte A de docs/planes/B8_ORDEN.md; después, el flag en defaults.json solo si salen bien.
- Duet: SearXNG local no por ahora (pasos en PRUEBAS_SEMANA.md, «Duet», D2) y Gmail OAuth no hasta que SearXNG y los avisos
  funcionen; D1 a D3 a mano cuando exista SearXNG. Decisiones ya tomadas: 2x_DISENO.md, 13.8.
- Leer docs/planes/RESUMEN_NOCHE.md (8-dic, quinto maratón): 3 decisiones.
- Leer docs/planes/RESUMEN_NOCHE_2026-12-08_5.md (8-dic, cuarto maratón): 4 decisiones.
- Leer docs/planes/RESUMEN_NOCHE_2026-12-08_4.md (8-dic, tercer maratón) y probar PRUEBAS_SEMANA, filas 52 a 58.
- Leer docs/planes/RESUMEN_NOCHE.md (8-dic, segundo maratón): 4 decisiones; Parte 4 de PRUEBAS_SEMANA, filas 16 a 51.
- Contestar docs/planes/DECISIONES_PENDIENTES.md (quedan A3, A6, A7, A8, B, C1 y C2).
- Probar la parte 4 de docs/planes/PRUEBAS_SEMANA.md con `asia_2_x`.
- Seguir el «Orden único» de docs/planes/PRUEBAS_SEMANA.md y decidir la tabla de docs/planes/S_PLUS_REPLICA.md (sección 4).
- Leer docs/planes/RESUMEN_NOCHE.md (8-dic): seguir el guion del final de PRUEBAS_SEMANA.md (check_rag --wikipedia 0 ya en 12/12).
- Leer docs/planes/RESUMEN_NOCHE_2026-12-07.md y decir sí/no a la tabla final de docs/planes/2x_DISENO.md; probar a mano lo de cada punto.
- Los scripts de B8 (scripts/b8/) se corren cuando cada criterio esté cumplido o movido a 2.x por escrito.
- Probar a mano el lote del 5-dic: la pregunta de la PS5, crear un test_*.py y un enlace duro a un hook de .git.
- Leer docs/planes/RESUMEN_NOCHE.md (6-dic) y hacer las pruebas manuales que cierran los criterios de la sección 6 (2_0_FALTA.md); las decisiones ya están tomadas.
- Probar a mano los 4 arreglos de la revisión Opus del 4-dic (pendientes, destino real, unión y CLAUDE.md).
- Probar a mano que anexar a un conftest.py pregunta y que "confirmar cambio" lo aplica.
- Repetir "Volver a probar tras los arreglos del 3-dic" (PRUEBAS_SEMANA.md).
- Decidir las 6 preguntas de docs/planes/TMP_DISENO.md.
- Hacer docs/planes/PRUEBAS_SEMANA.md (7 al 11 de dic), empezando por el ensayo de M.
- Decidir qué hacer con .vscode/ y docs/parches/, que aún salen en git status (B8 lo pide limpio).
- Antes del push: correr la auditoría (miércoles, punto 1). El 30-nov salen 10, en los archivos de prueba ya revisados.
- Correr Mié 6 de PRUEBAS_SEMANA.md (pip-audit con red) y decidir si se activan sus modos.
- Viernes 4-dic: pipx install y uv tool install no preguntan por el nombre del paquete (sin reproducir), y decidir
  qué hacer con el .bandit de la raíz, que bandit ya no lee (docs/planes/2_0_PLAN.md).
- Mirar la tabla "Merece una decisión" de docs/planes/1_1_ANALIZADORES.md.
- Probar lo nuevo del 30-nov (PRUEBAS_SEMANA.md): laboratorio, MCP de git, /arnes verificar y el veto de
  defaults.json.
- Probar a mano que "abre chrome", "abre el bloc de notas", "abre vscode" y "abre spotify" siguen abriendo (cambió
  también en 1.0), y pegar una captura con /pegar (OCR): PRUEBAS_SEMANA.md, Mié 3.
- 2.x: revisar el precio y las condiciones de Brave antes de usarlo.
- Pruebas manuales de la noche (sección 6 del mismo reporte): check_aprender --real, check_mcp, check_delegar y /laboratorio.
- Revisar lo que quedó abierto de B1 y B2 (2_0_PLAN.md).
- Decidir qué hago con los dos archivos grandes de Descargas y %TEMP%.
- Revisar docs/PROGRESO_2.0.md ("Decisiones tomadas" y "Abierto"). De su sección 1 solo falta hypothesis.
- Revisar lo que quedó abierto de la revisión de Fable (sección "No
  arreglado" de docs/MARATON2_REPORTE.md: límite de 1 MB del motor,
  indexar como "leer", tiempo del PDF).
- PLAN.md de la raíz borrado el 12-dic.
- git push de lo posterior a 7f6a387.
- Si vuelves a generar clips de "Oye Asia", decidir si se usan
  --sin-homofonos y --positivos-ajustados.
- Probar Z4 a mano (docs/planes/Z4_PLAN.md, sección 6): Bloc de notas
  maximizado, WhatsApp y el Administrador de tareas.
- Probar Z3 con audio real (bocinas Realtek, no Bluetooth): /silencio,
  /ventana, /escucha, video en español, Enter en la ventana; luego en
  una reunión de prueba compartiendo pantalla.
- Con el micrófono, confirmar que la intención tras una pausa ya no paga ~2 s (127.0.0.1 aplicado).
- Deuda 1.1: la primera /buscar por voz tardó 78,2 s (7B cargando a la vez que la búsqueda en frío); medir con micrófono y, si se repite, ver qué espera.
- Con el micrófono, repetir "a fondo" y luego "Resume el archivo contexto": la intención ya no debe pagar ~7 s de carga (el resumen de sesión usaba el 7B en segundo plano y descargaba qwen3; ahora espera si hay otro modelo cargado o la recarga sigue).
- Decidir el alcance de 2.0 (solo el núcleo o la lista completa).
- Responder las decisiones abiertas de docs/DISENO_PERMISOS.md,
  sección 9 (si no, se usa la recomendada).
- Consentimiento escrito de quien prestó la voz.
- Revisar el orbe en el navegador y decir qué ajustar.
- Audios del JSON de Facebook (cuando lleguen).
- Elegir el acrónimo de A.S.I.A.
- 10 casos de interacción y registro de ánimo (fase de afecto).

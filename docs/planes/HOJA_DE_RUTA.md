# Asia · Hoja de ruta (22-dic-2026)

Base: la del 23-nov (prompts/PLAN_MES_ASIA.md). Cambios: módulo nuevo **Z
(modo silencioso)** en 1.1 (Z1–Z3) y 2.x (Z4, Z5, idea de detección),
módulos **X (escritorio aislado)** y **O (modo servidor y control
remoto)** en 2.x, y pendientes tuyos. Lo demás no cambió.

```
ASIA · 14-dic-2026

HECHO
 ✅ Cimientos: revisión con evidencia, escrituras seguras, CLI tipo chat,
    sandbox, chequeo de imports, Brain modular
 ✅ Modelos por dominio, /modelo, open_app tolerante
 ✅ G   Modo confidencial (local, normal, abierto), secretos, bitácora,
        etiquetas de origen; "emocional" nunca sale
 ✅ Velocidad: --timing, atajos, precarga, respuestas breves
 ✅ /opciones y comandos con "/"
 ✅ J1  Voz en la terminal (Whisper small en CPU + Piper es_MX)
 ✅ J2  Lectura frase por frase, interrupción, vocabulario, VAD
        ✅ primer audio de la charla 3–6 s, Whisper sin inventar en silencio
        ✅ acciones por voz breves y con streaming
 ✅ I   asia.exe: arranque de 10 s a 0,9 s
 ✅ R   Pendientes, resúmenes al abrir y al salir, /revisar memoria
 ✅ CLAUDE.md con las reglas fijas + "Uso eficiente"
 ✅ GPU, estrategia B (qwen3 4B charla, 7B código), KV q8_0, 127.0.0.1
 ✅ Charla: memoria en tercera persona, hilo, no inventar hechos
 ✅ H   Biblioteca offline completa (proyectos, ROS 2, Gazebo, Python 3.12,
        Wikipedia, Stack Exchange, glosario, trampas en 0)
 ✅ Comando "asia", afecto v0 (apagado), /pegar y @imagen con OCR
 ✅ Documentos de cierre (ARQUITECTURA, DEMO, VOZ_PROPIA, IDENTIDAD_VISUAL),
    orbe amarillo, docs/CONTEXTO.md
 ✅ Seguridad 1.0: forget con confirmación (ac3c340), escritura con sha256
    (4597b90)
 ✅ Noche 11-nov y maratones 1 y 2 (rama 2.0-maraton2, 2758 en verde,
    decisiones 1–17 respondidas)
 ✅ 12–13 nov, voz de cierre
        ✅ "a fondo": 228 s → 21 s, con aviso al instante (ec9dd58, e0167fd)
        ✅ intención caliente y 127.0.0.1: 2,8 s → 0,7 s (39315fa, b692aa8)
        ✅ qwen3 caliente y recarga tras el 7B y tras /buscar (13dc00d, e73b85f)
        ✅ nunca dos modelos cargados a la vez
 ✅ 14-nov: todos los check_* sin micrófono en verde (main, pytest 2284)
 ✅ 17-nov, maratón Fable 2.0 (rama 2.0-fable, pytest 4036, sin push)
        ✅ F1 motor de permisos  ✅ F2 ejecución segura y gastos
        ✅ F6 web y autoaprendizaje (simulado)  ✅ F8 documentos
        ✅ 3 fugas cerradas: id_rsa por MCP, "cat .env" en el delegado,
           hecho rechazado que volvía como pendiente
 ✅ 23-nov: VOZ PROPIA terminada e instalada
 ✅ Parches listos fuera del repo: diccionario de pronunciación (1) y
    Laboratorio + rea (4), en la carpeta del proyecto

ASIA 1.0 ✅ (etiqueta v1.0)
 ✅ Sale con "Oye Asia" v0.3 instalado (08e82e3); "Hey Jarvis" queda de
    repuesto
 ✅ Cierre
        ✅ check_voz: "a fondo" ✓ (aviso 0,0 s, audio 21 s), resumir ✓,
           /buscar 19,7 s, ollama ps ✓
        ✅ repetir "Busca cómo se dice X en la biblioteca" → "Explica el
           archivo ROADMAP" (esperado: intención ~1 s, carga 0,0 s)
        ✅ prueba de silencio ("no te oí")
        ✅ demo de 7 pasos grabada (docs/DEMO.md)
        ✅ README: corregir lo marcado "revisar al cerrar"
        ✅ etiqueta v1.0 y push de main

ASIA 1.1 · deuda y pulido
 🔄 J3  "Oye Asia" v0.3 (worktree C:\asia-wake, rama wake-v03, d47421b)
        ✅ v0.3: 48 000 clips, 6 voces + tu voz; l32 elegido, l64 fuera
        ✅ regla de 5 tramos seguidos: 19/20 a 0,75 y 0 falsas en falsas_04
        ✅ docs/J3_INSTALAR.md y check_wake --tramos
        🔄 en pruebas en el worktree (faltan ahí data\models\openwakeword
           y el l32; correr con C:\Asia\.venv\Scripts\python.exe)
        ✅ check_wake --aciertos 20 (≥ 17) y --falsas 60 (≤ 0,5/h)
        ✅ wake-v03 fusionada en main e instalada (3c72b48, 08e82e3)
        ⬜ unos días de uso real vigilando falsas
        💡 v0.4 solo si se dispara en uso real
 ✅ Fusionar 2.0-maraton2 y 2.0-fable a main (27-nov)
 ✅ Borrar PLAN.md (12-dic)
 🔄 Primera /buscar en frío: ~22 s por texto, ~18 s con asia_2_x (los 78 s
    no se reprodujeron; docs/planes/BUSCAR_FRIO_8DIC.md)
 ✅ 14-dic: límites de check_primer_audio = los reales de este equipo
    (review_file 35 s, /buscar 45 s; VELOCIDAD_2_0.md)
 💡 2.x: optimizar ese primer audio (traducción de /buscar con el 7B,
    midiendo check_rag antes y después)
 ✅ 14-dic: config/settings.json no se lee ni se muestra, también sin
    asia_2_0; las pruebas no tocan el Ollama real ni internet (2x-trabajo)
 ✅ 8-dic: 2.x cableado a Brain (apagado), /modelos recomendar y cuaderno
    del sistema en borrador; experimento de palabras clave sin fusionar
 ✅ 8-dic (otro maratón): pypdf y pillow en requirements; cuaderno de Brain,
    permisos, escritura segura y confidencial (borrador); Parte 4 de
    PRUEBAS_SEMANA lista para pegar; /cli y /skills ver|correr y el esqueleto
    de O1 como módulos simulados; diseño de Z5 y X; pytest 7040, 2 saltadas
 ✅ 7-dic: check_chat 21/21, 0 fugas (los seguimientos van a la charla)
 ✅ 7-dic: pendientes menores: "salior" pregunta si quieres salir, "muéstrame
    un resumen" pide la ruta, "proyecto activo" ya respondía
 ✅ Diccionario de pronunciación antes del TTS (config/pronunciacion.json)
 ⬜ Cuaderno de voz: 8 arreglos (checkpoint ald, espeakbridge, max_time,
    Drive durante el entrenamiento, "Ejecutar todas", copia con val_mos,
    mezcla + A/B, inferencia 0.5/1.35/0.6 por defecto)
 🔄 Z   Modo silencioso (para reuniones y pantalla compartida)
        ✅ Z1 /silencio y /sin silencio: sin voz ni escucha ("Oye Asia"
           apagado para que no se active con la reunión), sin avisos con
           voz, solo texto; al salir vuelve todo como estaba
        ✅ Z1 respuestas de 1 o 2 frases (tope ~120 tokens); "a fondo" o
           "con detalle" las amplía solo esa vez
        ✅ Z2 ventanita propia de Asia que tú ves y Zoom no (exclusión de
           captura de Windows, WDA_EXCLUDEFROMCAPTURE); la terminal normal
           no se puede excluir desde Asia, solo minimizar
        ✅ Z3 Enter = escucha la reunión: en silencio, "/escucha" y Enter
           (en la terminal o en la ventanita); Asia oye el audio de la PC
           (no tu micrófono) hasta 1,5 s de silencio, otro Enter o 60 s,
           lo transcribe y responde corto en texto (🎧), sin voz; "/sin
           escucha" la quita. Lo oído va como dato, nunca como orden. Sin
           audio en disco. Con la ventanita abierta, todo sale solo en
           ella, y al cerrarla la escucha se apaga. Loopback: sounddevice si ya ve "Mezcla estéreo" o
           "Loopback"; si no, soundcard (WASAPI en Windows, monitor en
           Linux); en Mac pide BlackHole
           ⬜ probarlo en una reunión real
           ✅ lo oído no sale a un proveedor externo sin autorizar ese
              envío, tampoco en modo abierto, y no se reenvía después
           ⬜ soundcard: sin instalar; se decide tras la prueba real

VOZ PROPIA (1.1) · ✅ TERMINADA (23-nov)
 ✅ dataset final: 747 frases, 52,2 min, 22 050 Hz (343987e)
 ✅ cuaderno de Colab, modo humo y varias sesiones de entrenamiento
 ✅ época 1000, val_mos 2,191
 ✅ A/B: ganó es_MX-propia-final sin mezclar
 ✅ instalada en C:\Asia\data\voices; noise_scale 0.5, length_scale 1.35,
    noise_w 0.6; probada con asia --voz
 ✅ checkpoints en Drive (asia_voz/checkpoints)
 ⬜ escuchar la segunda tanda de 30 frases y marcar lo que siga fallando
 💡 si quieres más claridad: Piper + RVC con los 747 audios

ASIA 2.0 ✅ (etiqueta v2.0, ec37d25, 15-dic; push hecho)
 📄 Plan: docs/planes/2_0_PLAN.md · qué falta: 2_0_FALTA.md · encender: B8_ACTIVACION.md
 ✅ 5-dic: B4 a B7 con el código hecho; pytest completo en 57c3fff: 6327
    pasan, 2 saltadas, rc=0
 ✅ B0: disco, decisiones y línea base de pytest (Z4 a mano sigue en tus pendientes)
 ✅ B1: huecos de seguridad (Grep/Glob del delegado, pytest de M siempre
        preguntado, reglas "prohibido" con el flag, modo autónomo)
 ✅ B2: conectado a Brain; prueba manual hecha (informe de Santiago, 5-dic)
 ✅ B3: /m experimental; /m a mano y check_m_agente 2/3 (informe de Santiago)
 ✅ B4: web real (Wikipedia); check_aprender --real 15-dic: Hermite con cita, 0 fugas
        (6-dic, informe de Santiago: 4 consultas reales OK y filtro corregido después)
 ✅ B5: MCP; mcp-server-git instalado y usado desde /mcp (informe de Santiago)
 ✅ B6: delegación real hecha (informe de Santiago, 5 y 6-dic)
 ✅ B7: Laboratorio; /laboratorio con 7 analizadores (informe de Santiago)
 ✅ B8: pruebas manuales, flag y v2.0 (15-dic)
        📄 orden de tus pasos: B8_ORDEN.md
        ✅ 7-dic: rama pre-2.0-flag creada; batería corrida con el flag apagado
        ✅ check_rag --wikipedia 0: 11/12 aceptado en 2.0 (14-dic; modo
           offline). Antes: 10/12 informativo (modelo
           local, no el código); base y batería en 10
        ✅ b8-flag fusionada en main (de32b98, 15-dic)
        ✅ check_m_agente se corre aparte (decisión 15-dic; sin TTY dio 0/3)
        ✅ ensayo de vuelta atrás 15-dic: 6 comprobaciones con asia_2_0 false; settings.json limpio después
        ✅ V1c y V2a (15-dic, a oído)
        ⬜ aprendizaje.activo sigue APAGADO (decisión de Santiago)
        ✅ A8 (limpieza de settings) hecha, según tu informe del 12-dic. Ojo: el
           12-dic config/settings.json aún tenía "asia_2_0": false y
           "asia_2_x": false; hay que borrar esas dos líneas antes de B8, porque
           un false tapa el encendido en defaults.json
 ✅ Fusionada en main (27-nov)
 ✅ F1  Motor de permisos: libre/preguntar/prohibido, bitácora, /permisos,
        /deshacer, puente desde las confirmaciones de 1.0
 ✅ F2  Ejecución segura y control de gastos (tope 5 USD/mes)
 ✅ F3  M  Agente de varios pasos (/m, experimental)               [2.0]
        ✅ modo maratón, guardia de pruebas, check_m_agente --simulado 3/3
        ✅ /m plan|hacer|retomar|estado (parche propuesto, nunca aplicado)
        ✅ una tarea de una sola función queda en un paso (sin medir con el 7B)
        ✅ rechaza el intento que borra una función o clase sin prueba que
           la cubra, y el prompt pide conservar lo existente
        ✅ aviso en /m: "experimental: revisa el diff antes de aplicar"
        ✅ /m a mano con suma (informe de Santiago, prueba 10)
        ✅ check_m_agente --modo local: 2/3, reparar falla (informe de Santiago, prueba 10b)
        → 2.x: check_m --modo local ≥ 6/10 (en 2.0 solo medida informativa,
           no bloquea; ensayo del 5-dic: 0/1 en 03_slugify, calidad del 7B)
        → 2.x: modos openrouter y directo; AppContainer
 ✅ F4  Delegación a Claude Code                                   [2.0]
        ✅ hook (.env, settings, memory, Grep/Glob), sesión propia, /delegar,
           check_delegar, una delegación a la vez
        ✅ check_delegar.py --iniciar-sesion y check_delegar.py (informe de Santiago, 5 y 6-dic)
        ✅ (informe de Santiago, 5 y 6-dic; la versión de Claude Code quedó sin anotar)
           una delegación real en un repo de juguete con un .env falso: rama
           asia/delegado-*, auditoría aceptable, 0 líneas del secreto en la
           salida y en hook.jsonl, fusión solo propuesta; anotar la versión
        → 2.x: OpenCode
 ✅ F5  N  MCP como cliente                                        [2.0]
        ✅ lectura libre, escritura preguntada, claves sin extensión bloqueadas
        ✅ mcp-server-git instalado; check_mcp 4/4 en un juguete (29-nov)
        ✅ añadido a mcp_servers de tu settings.json (informe de Santiago, pruebas 4 y 9)
        ✅ (informe de Santiago, pruebas 4 y 9) con el flag: /mcp listar, una lectura libre y una escritura
           preguntada sobre un repo que no sea C:\Asia; repetir check_mcp
        → 2.x: GitHub, calendario, AutoCAD
 🔄 F6  W  Búsqueda web y autoaprendizaje                          [2.0]
        ✅ check_aprender --simulado 17/17, 0 falsas, 0 inyecciones, 0 fugas
        ✅ apagado por defecto, pendiente hasta /aprendido, ≥ 2 fuentes,
           modo autónomo con "sí en esta sesión"
        ✅ conectado a Brain (/aprender, /aprendido, oferta tras /buscar)
        ✅ extractor local, redirecciones que preguntan, TLS con certifi
        ⬜ check_aprender --real con Wikipedia y 1 cita (4-dic: sin cita; usar
           la pregunta nueva, el año de nacimiento de Hermite; 6-dic: 4 consultas
           reales OK, la cita sigue sin anotar)
        ⬜ revisar 0 claves en logs/ y encender aprendizaje.activo (tú)
        → 2.x: SearXNG sin Google, Gemini Grounding (Custom Search se
           apaga 1-ene-2027), herramienta de estado de red (era opcional)
        💡 2.x: Obscura (Apache-2.0, ~30 MB, MCP propio) para leer páginas con
           JavaScript. Dos usos: respuestas rápidas y aprendizaje hacia el
           Knowledge Manager (guardar con fuente y fecha, pasar por el filtro
           de inyecciones, como dato y nunca como orden; lo importante se me
           propone antes de guardar). Siempre --obey-robots, nunca --stealth;
           nivel Red; prohibido en modo confidencial.
           📄 diseño: 2x_DISENO.md
 ✅ F7  S  Laboratorio de Seguridad                                [2.0]
        ✅ /laboratorio, un "sí" por corrida, sin falso "limpio"
        ✅ auditoría de exposición portada de rea (ejecutor y CLI descartados)
        ✅ herramientas instaladas; 7 con resultado sobre Asia, fuera de
           /laboratorio
        ✅ tu /laboratorio con el flag: 7 analizadores (informe de Santiago, prueba 11)
        ✅ 6-dic: .bandit de la raíz (test, pruebas, logs, data) y el adaptador lo respeta; el informe dice qué dejó fuera
        → 2.x (propuesto): modos de pip-audit (desactivados; prueba con red en
           PRUEBAS_SEMANA, Mié 6), Robot_ROS2, hadolint, atheris
 🔄 Proveedores: capa local/nube, respaldo, tope de gasto          [2.x]
        ✅ capa y OpenRouter con transporte simulado
        ✅ tope de 5 USD también sobre el libro de gastos
        ✅ 8-dic: respaldo de Gemini en la extracción de aprender (2.x)
        🔄 14-dic: niveles en Brain (/preguntar, /subir); simulado, sin probar por Santiago; sin cliente
           real. M, aprendizaje y delegación siguen sin usar la capa
        ✅ 20-dic, probado por ti, cliente real de OpenRouter (rama x2-conectar, `core/x2/openrouter_real.py`): solo modelos :free, 0 USD, tope de pedidos al día, 429 sin
           reintentos, nada sensible ni tu nombre, con tu «sí» y bitácora; /proveedores muestra qué modelo respondió. Probado por ti el 20-dic
           (`scripts\x2\probar_openrouter_real.ps1`); sin modelo fijo (se elige de la lista de :free), la espera por 429 es por modelo y se
           ofrece con tu «sí» el siguiente :free. Sin verificar: el techo de 50 pedidos al día (confírmalo en tu cuenta)
        🔄 20-dic, escalón 2 con Gemini CLI por tu plan de Google AI Pro (`core/x2/gemini_cli.py`, `docs/GEMINI_CLI.md`): solo respuesta, sin
           herramientas ni repo, carpeta vacía y HOME propio, tope de tiempo, secretos y nombre tapados, bitácora; nunca sensible, emocional,
           confidencial ni código de tus apps. Orden: OpenRouter :free → Gemini CLI → Gemini API gratis. Simulado; la instalación
           (`scripts\x2\instalar_gemini_cli.ps1`) y el inicio de sesión los haces tú: falta tu prueba (filas K de PRUEBAS_SEMANA)
        ✅ 12-dic, tu jerarquía: fácil = Ollama local; sencillo = Gemini gratis
           (nunca datos sensibles ni emocionales, solo con tu sí, con tope y
           bitácora); muy difícil = Claude Code por delegación con tu sí
           🔄 14-dic: simulado, sin probar por Santiago (2x_DISENO.md, sección 17)
        ✅ 17-dic: nivel por tipo de tarea desde CADA manejador de Brain
           (llamar_manejador → cableado.por_niveles → core/x2/tareas.py);
           sube solo si el manejador devuelve "" y lo tecleado es lo único
           que sale (nunca archivos ni proyecto); simulado, check_niveles
        ✅ 17-dic (rama proveedores-claude; real el 20-dic): cliente de Claude por el runner
           de /delegar en modo solo respuesta (core/x2/claude_delegado.py:
           sin herramientas, sin repo, carpeta vacía, tope de tiempo, filtro
           de secretos, origen en la bitácora); se pide con «claude» en
           proveedores_2x.externos. Probado de verdad: 20-dic, segunda opinión real
           de /laboratorio revisar por este cliente ✅ (scripts\x2\probar_claude_real.ps1 queda como prueba suelta)
        ⬜ lo que falta de 17.4: 5 (gancho «la comprobación no pasó»),
           6 (voz e historial), 7 (modo abierto del router), 8 (nivel 3 que
           no sea código)
 🔄 Recordatorios                                                  [2.0]
        ✅ /programar, /programados, /desprogramar; el launcher lanza el tick
           cada 30 s (solo con el flag); programados.json protegido
        ⬜ prueba a mano: uno a 2 minutos suena solo; en /silencio sale después
        ✅ 12-dic, 2.x: programados de tipo acción (!nota, !pendientes), con un
           sí previo y solo por el motor; sin probar a mano
 ✅ Brain                                                          [2.0]
        ✅ comandos de 2.0, motor de sesión, vetos y golden con y sin flag
        ✅ (informe de Santiago, 5-dic) prueba manual con "asia_2_0": true en tu settings.json:
           /permisos log hoy, "recuerda que…" → "deshaz eso" → "sí", las 4
           confirmaciones de 1.0 por texto y voz; luego quitar la clave
 ✅ Flag                                                           [2.0]
        ✅ criterios cumplidos (2_0_PLAN.md sección 6, 15-dic)
        ✅ 7-dic: rama pre-2.0-flag y pytest de partida (6629 pasan, rc=0)
        ✅ "asia_2_0": true en config/defaults.json (de32b98, 15-dic) y ajustar las pruebas que lo
           esperan apagado (un commit; lo apruebas tú)
        ✅ 6-dic: scripts/b8 listos y sin ejecutar (bateria.ps1, etiquetar_v2_0.ps1, vuelta_atras_completa.ps1, README)
        ✅ batería de check_* sin bajar (wikipedia 11/12 ya aceptado),
           prueba de humo y ensayo de la vuelta atrás (los corres tú)
        ⬜ 11-dic (tu orden): pruebas V1–V4 y Parte A de B8_ORDEN.md primero; el flag en
           defaults.json y b8-flag solo si V1–V4 salen bien (nada marcado como hecho sin tu prueba)
           12-dic (informe de Santiago): V1c ⚠️ (pausa tras «50» con %) y V2a ❌ (cuelgue);
           V1 texto, V1a, V1b, V3 y V4 ✅
 ✅ Tag v2.0                                                       [2.0]
        ✅ docs/INSTALAR_2.0.md, CONTEXTO, ARQUITECTURA, README, ROADMAP
           (estado con el flag apagado; repasarlos al encender)
        ✅ borrar PLAN.md (12-dic)
        ✅ etiqueta v2.0 puesta y push hecho (15-dic)

ESTADO REAL AL 20-dic-2026  (✅ = hecho Y probado por ti o con prueba real en tu PC; 🔄 = simulado o sin tu prueba)
 📍 DÓNDE VIVE: `main` llega solo hasta v2.0 (ec37d25, 15-dic). TODO lo de abajo está en ramas locales, SIN fusionar y SIN push:
    · laboratorio-revisar = la más completa: incluye cifrado, proveedores-claude, noche-17dic, splus, 2x-maraton, laboratorio-plus,
      lab-fuente, lab-estandares, lab-artex-runbook, lab-artex-auditor y auditor-api-real.
    · maraton-2x y avatar-boxer salen de main aparte (NO están en laboratorio-revisar): hay que fusionarlas por separado.
 ✅ Cifrado (rama cifrado, dentro de laboratorio-revisar): /cifra, /descifra, /llavero (AES-256-GCM + Argon2id); tus pruebas a mano C1–C12 ✅
 ✅ Laboratorio (rama laboratorio-revisar; todo tras asia_2_x):
        ✅ fuente (/laboratorio fuente: código Dart/Kotlin/Java/Python/JS como texto; informes reales de Camelot y vault en docs/laboratorio/)
        ✅ estándares (catálogo OWASP Top 10, ASVS, MASVS y CWE en cada hallazgo)
        ✅ ARTEX real (Docker + ARTEX + Ollama en C:\lab, probado en tu PC desde el 18-dic)
        ✅ auditor con la API real (/laboratorio artex auditar, con el JWT de ARTEX solo en memoria)
        ✅ /laboratorio revisar: prueba real del 20-dic con arranque automático de Docker + ARTEX, cruce, segunda opinión (HUECO) y
           cierre de Docker (arrancador: pide «sí» en cada acción y al final pregunta si apaga lo que Asia prendió)
        🔄 20-dic, sin tu prueba: /laboratorio artex correr <objetivo> y /laboratorio revisar --nueva (arranca Camelot y ARTEX, crea UNA
           tarea nueva por la API con perfil «Asia», empresa «Camelot-lab» y cerco Allow·Domain(exact), solo para objetivos autorizados:
           hoy `app` de camelot_lab); Camelot en el registro del arrancador (C:\lab\camelot, compose.yml, red interna camelot_lab);
           9 clases en el cruce (SQLi, IDOR, auth, XSS, config Spring + SSRF/path traversal, deserialización/RCE, carga de archivos,
           secretos en respuestas); /laboratorio artex preparar acepta las carpetas del registro; el título de la terminal se restaura
           tras llamar a Claude Code
        📄 Shannon: SOLO la fila «deshabilitada» del arrancador y la lista de lo que falta (docs/laboratorio/REVISAR.md); sigue como
           mirror de solo lectura, no se ejecuta
 ✅ Ghidra real (rama noche-17dic, dentro de laboratorio-revisar): Ghidra 12.2 + JDK 25 portables en C:\herramientas; medido en tu PC
    el 17-dic (/laboratorio binario 6 s; Ghidra 113 s, pico 1,1 GB)
 ✅ Modelo sin censura (huihui_ai/qwen2.5-coder-abliterate:7b): corrido de verdad el 17-dic (89 s con la carga) y reservado por código a
    /laboratorio explicar
 ✅ Claude como proveedor real por /delegar (rama proveedores-claude, dentro de laboratorio-revisar): usado de verdad como segunda
    opinión en /laboratorio revisar (20-dic); sin Gemini gratis para nada sensible
 🔄 Avatar bóxer (rama avatar-boxer, NO fusionada): ficha de referencia, diseño (2x_DISENO.md, sección 23) y script paramétrico de
    Blender (Asia no lo ejecuta); SIN probar por ti
 ✅ Brave real, probado por ti el 20-dic (fusionada en la rama x2-conectar, sin push): código con tope de consultas y de gasto, clave solo del entorno y ≥ 2 fuentes
    independientes; script `scripts\x2\probar_brave_real.ps1` (una consulta); probado el 20-dic con tu clave; falta confirmar el precio y las condiciones en tu cuenta
 🔄 20-dic, rama x2-conectar (sin push, sin tocar settings.json ni defaults.json, nada instalado; todo simulado salvo tu prueba): `/bots` con rol,
    instrucciones y herramientas limitadas (reunión de 2 o 3 bots por turnos, en vivo, lo dicho es dato) · Z5 traducción en vivo (Whisper en
    inglés → qwen3 local → subtítulos, con `--timing`) · `/laboratorio revisar` por tipo de proyecto (web, Android, Flutter con APK, Ghidra en
    libs tuyas y Frida pendiente) · el auditor marca «débil» si duda (IP con 4 números, access_token de un login) y no lee `data/` de artex-src
 🔄 Otros de maraton-2x (simulados, sin tu prueba): registro de proveedores gratis y /proveedores, capa CLI-Anything, crear/instalar
    MCP y skills solo con aprobación, esqueleto de bots personalizados

PRÓXIMOS (20-dic)
 ✅ Brave real, probado el 20-dic con BRAVE_API_KEY en el entorno y ≥ 2 fuentes independientes; falta confirmar precio y condiciones (código en x2-conectar:
    `scripts\x2\probar_brave_real.ps1`; el simulado de /buscar --web del 12-dic ya existe)
 🔄 Z5 traducción en vivo (código y prueba simulada en x2-conectar, `scripts\x2\probar_traduccion_vivo.ps1 --timing`; falta tu prueba con un video, filas H): escucha una conversación en inglés (audio de la reunión) y muestra subtítulos en español en la ventanita;
    todo local, sin guardar audio salvo que lo pidas. Con 4 GB de GPU y ~1,7 GB de RAM libre va con retraso de unos segundos;
    mejor con el servidor L. Pide tu «sí»: Z3 probado con audio real, medir qwen3 traduciendo y la prueba en una reunión
    📄 diseño: 2x_DISENO.md, sección 8
 🔄 Bots personalizados (x2-conectar): `/bots crear | listar | ver | hablar | reunion`, 2 bots de ejemplo inocuos; credenciales solo las que declara cada
    bot (nombre de variable); falta tu prueba (filas G). Sin credenciales reales ni herramientas con efecto
 🔄 App de escritorio (21-dic, rama `x2-escritorio`, sin probar por ti): `/escritorio` abre en tu navegador la casa de Asia
    (core/x2/escritorio_web: chat, estado de la voz, avisos y la forma); `/forma orbe|boxer` o el botón alternan. El ORBE es la forma
    base (el orbe amarillo, completo); el BÓXER es el avatar y hoy es un MARCADOR (falta three.js y el modelo glTF, que decides tú:
    LEEME.txt de la carpeta). Sigue a `show_state` y a los avisos de Duet. Ventana propia opcional: `scripts\x2\instalar_pywebview.ps1`
    (informa; solo instala con `-Si`).
    28-dic (rama `escritorio-app`, sin probar por ti): ya abre en ventana propia (modo app de Edge o Chrome, sin instalar
    nada) y tiene ocho pantallas; agenda, permisos, modo código, memoria, modelos, dispositivos y parte de ajustes son
    «Datos de ejemplo» (`core/x2/panel.py`). Qué falta para conectarlas: RESUMEN_NOCHE_escritorio.md.
 🔄 O1 servidor local REAL (21-dic, `core/x2/servidor.py` + `emparejar.py`; sin probar por ti): solo 127.0.0.1; red local solo con
    `servidor_2x.red_local` en tu settings Y un segundo «sí»; emparejado con código de un solo uso, token por dispositivo (en disco solo
    el hash), `/servidor dispositivos|revocar|codigo|apagar`, bitácora `logs/servidor.jsonl` sin tokens ni textos; cada petición pasa por
    el motor. La app es su primer cliente. Hueco para Cloudflare (`# CLOUDFLARE` en `encender`); nada de túneles todavía.
 🔄 Autoaprendizaje 2.x (21-dic; `aprendizaje.activo` sigue APAGADO): Wikipedia y Brave siempre juntas (≥2 fuentes independientes,
    Brave con su tope mensual); verificador de nivel 2 (OpenRouter :free → Gemini CLI → Gemini API, un «sí» por proveedor) que solo
    puede vetar (cita que no respalda, sujeto/objeto invertidos; si duda no se propone; nada sensible); modo con confirmación sí/no
    por hecho (`/aprender confirmar on|off`, por defecto encendido en 2.x). Nada usa a Claude.
 🔄 Contador y tope de Claude (21-dic, `core/x2/contador_claude.py`): llamadas por día y semana (delegar, segunda opinión, nivel 3),
    tope `claude_tope_2x` (20/día y 80/semana por defecto, aviso al 80 %), `/proveedores` lo muestra; en disco solo números.
 🔄 Bots (21-dic): contexto «asistente personal local de UNA persona, en Windows; no es un producto con usuarios», crítico que debe
    hallar un problema real o justificar que no hay, y `/bots nube <bot> on|off` (OpenRouter :free solo en temas no sensibles, con tu «sí»).
 🔄 Cortafuegos de Ghidra (21-dic): `scripts\x2\firewall_ghidra.ps1` (administrador, `-Quitar` lo deshace) y `/laboratorio` dice en el
    informe si la regla está. Lo corres tú.
 📄 Modo código (21-dic, SOLO DISEÑO): docs/planes/MODO_CODIGO.md (sesión persistente de Claude Code, jerarquía, contexto, riesgos y
    plan por fases para el prompt 4). Nada implementado.
 📄 Decepticon (2.x, solo anotado, 21-dic): espejo en C:\archivo_repos\PurpleAILAB__Decepticon.git (Apache-2.0, 344 MB), sin ejecutar ni
    instalar. Ideas para el Laboratorio, benchmark (`hinted` por defecto; `blind` para medir sin pistas) y riesgos: DECEPTICON_NOTA.md.

ASIA 2.x · después del núcleo
 🔄 Mejoras pequeñas detrás del flag asia_2_x (apagado, sin clave en defaults.json; 6-dic)
        ✅ estado y onda en la ventanita de /ventana (2x_ESTADO_VENTANA.md)
        ✅ al abrir una app, dice si su ventana apareció (2x_APPS_VERIFICADAS.md)
        ✅ «¿Quisiste decir…?» y /ayuda <comando> (2x_AYUDA.md)
        ⬜ probar los tres a mano con "asia_2_x": true y decidir si el flag pasa a defaults
 🔄 7-dic: módulos en core/x2/, solo con simulados y sin comando todavía
        ✅ auditoría de CLIs, skills SKILL.md, Obscura por MCP, ingeniería
           inversa, política de MCP, vigía de repos, proveedores (tope 5
           USD/mes), búsqueda corroborada, propuesta de /silencio
        ✅ pytest completo con y sin --asia-2-0: 6807 pasan, 2 saltadas
           (antes de los 9 arreglos finales; después solo dirigidas, 230)
        ✅ diseño de ARTEX, modelo sin censura, T, P, Q, Z5, X y O (2x_DISENO.md)
        ✅ 8-dic: cableados a Brain: respaldo de Gemini al aprender (opt-in,
           tope 5 USD con tarifa estimada), /reunion y /auditar
        ✅ 8-dic: cableados skills, ingeniería inversa, política de MCP, vigía
           y búsqueda corroborada (Obscura sigue sin conectar)
        ✅ 8-dic: proxy de Asia para Obscura (página, redirecciones y recursos)
        ⬜ no conectar Obscura hasta comprobar con el binario que no puede
           saltarse el proxy
        ✅ 8-dic: vigía: tope de bytes y de tiempo total en el git real
 🔄 S+  16-dic (rama splus): solo análisis ESTÁTICO, nunca se ejecuta el binario. Ver docs/planes/2x_DISENO.md, «Decisiones del 16-dic».
        ✅ 16-dic: /laboratorio binario|apk|firmware|comparar (core/x2/lab/, parsers propios), informe en docs/laboratorio/
        ✅ 16-dic: adaptadores de Frida (apagado) y ARTEX SIMULADOS, y el de Ghidra, por el motor de permisos
        ✅ pruebas tuyas del 16-dic: pulsar (fallaba por el micrófono silenciado en Windows), Excel, debate, /programar y resumen
        ✅ 17-dic (rama noche-17dic): Ghidra 12.2 + JDK 25 portables en C:\herramientas (sin admin, hash verificado) y runner REAL
           (core/x2/lab/ghidra_real.py): Job Object con tope de RAM/tiempo, copia con nombre neutro, script propio de solo lectura,
           nonce por corrida. Asia empaquetada con PyInstaller (build/, ignorada): /laboratorio binario 6 s; Ghidra 113 s, pico 1,1 GB
        ✅ 17-dic: modelo sin censura huihui_ai/qwen2.5-coder-abliterate:7b (4,7 GB) SOLO para /laboratorio explicar (89 s con la carga,
           RAM libre 1,6 GB); nunca charla, M, delegado ni confidencial local
        ✅ 17-dic: comprobación de archivo cambiado mientras se lee (TOCTOU)
        ✅ WSL2/Docker y ARTEX: ya corren en tu PC (C:\lab; ver ESTADO REAL AL 20-dic)
        🔄 18-dic (rama laboratorio-plus, simulado): Laboratorio, ingeniería inversa: .exe (incluida Asia empaquetada), apps, firmware,
           Android; Ghidra (real) y Frida; motor de permisos + sandbox. `/laboratorio dinamico <ruta>` PREPARA un paquete (copia con
           nombre neutro + manifiesto) y NO ejecuta nada; Frida corre solo en una VM/emulador sin red con
           scripts/x2/lab/frida_en_vm.ps1; instalar_re.ps1 (simulacro por defecto). 📄 2x_DISENO.md, sección 24
           ⬜ pide tu "sí": instalar Frida (en la VM), elegir la VM/emulador, anotar objetivos en reversa.objetivos
        💡 ARTEX: pentesting autónomo con agentes (planner + workers),
           https://github.com/BaaRai/ARTEX (Go + Next.js, un binario +
           PostgreSQL; con API de Anthropic/OpenAI, o con Ollama local sin
           clave). Servicio aparte que el Laboratorio invoca por el motor
           de permisos; su código no se mezcla en Asia porque es AGPL-3.0
           (contagiaría la licencia). Solo contra objetivos propios o con
           permiso escrito
           Nota de diseño: debe correr aislado (contenedor o VM), con la
           red limitada desde fuera a los objetivos autorizados, porque
           el "sí" de Asia solo controla la llamada y no lo que hagan
           sus agentes; si usa una API externa (Anthropic/OpenAI), la
           red debe permitir solo ese dominio además de los objetivos
           autorizados
           ⬜ pendiente medir la RAM con todo corriendo junto: ARTEX,
              PostgreSQL y un modelo local
           📄 diseño: 2x_DISENO.md
           pide tu "sí": Docker/WSL2 o VM, la imagen de ARTEX, los
           objetivos autorizados, API externa o solo local y la primera
           corrida
        📄 Shannon (KeygraphHQ, AGPL-3.0), pentester autónomo de apps web (verificado el 18-dic: mirror en ccd96a2, nada suyo en el repo,
           prueba que lo vigila):
           mirror de solo lectura; no se ejecuta. Requisitos, licencia y
           cómo convivir con ARTEX: SHANNON_NOTA.md. No es un punto a
           implementar
        🔄 18-dic: el modelo sin censura queda RESERVADO POR CÓDIGO a /laboratorio explicar (providers/reservados.py; guardia en
           unload_others; prueba de que ningún otro módulo lo nombra). 📄 2x_DISENO.md, sección 25
        💡 Modelo local sin censura (tipo abliterated) para el
           Laboratorio, para que no se niegue a tareas legítimas de
           seguridad; no cambia el "sí" ni el sandbox que protegen la PC
           📄 diseño: 2x_DISENO.md
           pide tu "sí": cuál modelo y su peso, la descarga, reservarlo
           para el Laboratorio y medir RAM y tiempos
        🔄 Ingeniería inversa y análisis de binarios (Ghidra, Frida…), por el motor de permisos y en sandbox
           📄 diseño: 2x_DISENO.md, sección 24 (18-dic)
           pide tu "sí": instalar Frida en la VM y elegir la VM o el emulador
        📄 rea y replica-skill (solo lectura): S_PLUS_REPLICA.md. No usar el
           fork Replica-Dev-1 (añade una app cripto); solo apps propias o
           con permiso. morluto/rea clonado y auditado (solo lectura); nada
           instalado
 🔄 T   18-dic (simulado, rama laboratorio-plus): core/x2/cloudflare.py (entrada remota firmada, avisos, webhooks recogidos, AI Gateway con
        topes por función, Workers AI de respaldo, MCP solo lectura; el modo local lo corta todo) y scripts/x2/cloudflare/ para que los
        corras tú. Falta: servidor HTTP de la entrada, JWT de Access real, clientes reales. 📄 2x_DISENO.md, sección 26
        🔄 28-dic, rama `x2-puntos`, SIMULADO, sin tu prueba: entrada HTTP sin abrir puertos, JWT de Access con llaves de prueba y clientes de AI Gateway y
           Workers AI con transporte falso (core/x2/cloudflare_red.py y cloudflare_access.py)
        Cloudflare: Tunnel + Access para usar Asia desde el celular o los
        lentes sin abrir puertos; Workers para avisos y webhooks; MCP oficial
        de Cloudflare; AI Gateway (caché, topes diarios, gasto por función);
        Workers AI como respaldo; el modo confidencial corta todo
        📄 diseño: 2x_DISENO.md
        pide tu "sí": cuenta y dominio de Cloudflare, instalar cloudflared,
        túnel con Access y MFA, qué acciones remotas, AI Gateway y su tope
 🔄 P   Control de la PC por MCP: archivos, terminal y pantalla (leer libre
        en carpetas elegidas; escribir, ejecutar y pantalla piden "sí")
        🔄 28-dic, rama `x2-puntos`, SIMULADO, sin tu prueba: solo archivos y terminal (/pc, core/x2/mcp_pc.py); la pantalla va con «Control de la laptop»
        📄 diseño: 2x_DISENO.md
        pide tu "sí": carpetas de lectura libre, qué clientes y por dónde,
        pantalla y terminal, y la prueba con un cliente real
 🔄 Q   Bolsa: MCP de datos de mercado + búsqueda web. Solo asesora, nunca
        compra ni vende
        🔄 28-dic, rama `x2-puntos`, SIMULADO, sin tu prueba: /bolsa con datos inventados, tope diario y aviso
        📄 diseño: 2x_DISENO.md
        pide tu "sí": proveedor de datos, su clave y tope, instalar su
        servidor MCP, qué mercados y consultas
 🔄 Autoinstalación de MCP: sola para oficiales/verificados en sandbox; el
    resto, un "sí" y luego recordado
    🔄 28-dic, rama `x2-puntos`, SIMULADO, sin tu prueba: /catalogo con instalador simulado; los de fuera del catálogo preguntan siempre (no se recuerdan)
 🔄 CLI-Anything (HKUDS, Apache-2.0): generar CLIs para apps sin MCP y
    llamarlos por F2 con "sí". Para CLIs de CLI-Hub, Asia hace una auditoría
    previa (licencia, actividad, dependencias, lectura del código buscando
    red/borrado/exfiltración, prueba en sandbox sin red, comparación con MCP
    u opción generada) y me da un informe; instalar siempre requiere mi
    "sí". Nunca cli-hub install automático.
    ✅ 8-dic: la auditoría está en Brain como /auditar (asia_2_x)
    ✅ módulo simulado: /cli aprobar|correr (asia_2_x); sin sandbox real no
       ejecuta nada
    🔄 28-dic, rama `x2-puntos`, SIMULADO, sin tu prueba: /cli generar|informe|registrar|ejecutar (plantilla de Asia, F2)
    ⬜ sandbox real (F2 no aísla el sistema)
 🔄 Skills externas: Asia puede cargar skills en formato SKILL.md (Claude y
    compatibles) desde una carpeta skills/. Instalar una skill requiere mi
    sí, después de que el laboratorio la audite (licencia, red, borrado o
    exfiltración). Sus scripts corren en el sandbox y solo con las
    herramientas que la skill declara. Las skills largas usan el modelo
    grande o Claude con permiso. Prueba piloto: una skill de planos con
    ezdxf.
    ✅ módulo simulado, cableado a Brain: /skills listar|auditar|aprobar|ver|
       correr (asia_2_x); sin sandbox real no corre scripts
    🔄 28-dic, rama `x2-puntos`, SIMULADO, sin tu prueba: /skills usar; modelo simulado (o local con skills_2x.modelo) y piloto de planos sin ezdxf
    ⬜ sandbox real (X)
 🔄 Formatos: 15 lectores + PDF (✅ tiempo límite del PDF: 30 s, con prueba)
    ✅ 12-dic, 2.x: escritores de texto, JSON, CSV y DXF mínimo; no pisan nada
       sin sha256 y confirmación; sin comando, DXF sin abrir en un CAD
    🔄 14-dic: Markdown, YAML y codificación en texto; simulado, sin probar por Santiago
    🔄 15-dic: XLSX y DOCX listos en código; openpyxl y python-docx no están instalados (se anotó en FALTA_SANTIAGO.md)
    (Minecraft → AutoCAD)
 🔄 Knowledge Manager BM25 con citas   ✅ embeddings (nomic-embed-text) en core/x2/hibrido.py, apagado (conocimiento_2x.hibrido);
    15-dic con tu nomic real (check_saber_hibrido): BM25 primero 4/14, en los 5 5/14, MRR 0,321 → híbrido 4/14, 7/14, 0,354
 ✅ Z4  ocultar ventanas ajenas en modo silencioso: /ocultar
        guarda la lista, /silencio pregunta si la minimiza, y /mostrar o
        /sin silencio restauran; /salir en silencio no restaura y al
        volver a abrir pregunta; motor de permisos (nivel Ejecutar)
        ✅ plan aprobado (decisiones A–E): docs/planes/Z4_PLAN.md
        ✅ pasos 1–5 y 4 arreglos de la revisión de permisos y privacidad
        ✅ 6-dic: al restaurar, cada ventana vuelve a su sitio en la pila (SetWindowPos; solo con ventanas falsas)
        ✅ 8-dic: la que estaba arriba ya no vuelve al fondo; se repasa la pila una vez (solo ventanas falsas;
           PRUEBAS_SEMANA, filas 52 a 54)
        ✅ prueba manual (Z4_PLAN, sección 6), ciclo completo con los puntos 5, 6, 7 y 9 (informe de Santiago, 12-dic)
 🔄 /imagen: aclarar, contraste, recortar, enderezar y ampliar YA con Pillow (12-dic);
    ✅ 15-dic: quitar ruido con la mediana de Pillow (sin OpenCV); nunca sobrescribe el original. Después, "encontrar cosas" (OCR y detección) con un
    modelo de visión local medido con check_*. 📄 diseño: 2x_DISENO.md, sección 11
 🔄 Z3 · texto en vivo mientras escucha (la parte «texto en vivo» de Z5): módulo simulado hecho el 12-dic; 15-dic enganchado a la reunión del
    launcher (asia_2_x, /silencio y opción texto_en_vivo_2x apagada); sin probar con micrófono (2x_DISENO.md, 12 y 12.A)
 🔄 Z   Detectar que Zoom/Meet comparte pantalla y proponer el modo
        silencioso solo
        ✅ propuesta de /silencio con ventanas simuladas
        ✅ 8-dic: /reunion (a petición; no hay detección automática)
        ⬜ prueba real
 🔄 X   Escritorio aislado: Asia trabaja en un escritorio aparte, sin
        tocar el tuyo ni verse en tu pantalla, con sus sandbox dentro
        🔄 X1 (28-dic, rama `x2-puntos`, SIMULADO, sin tu prueba: diseño en docs/planes/ESCRITORIO_AISLADO.md y /aislado sin Docker; falta la contraseña
           de VNC, así que un backend real no arranca) escritorio Linux en contenedor (Xvfb + noVNC + navegador):
           la misma imagen sirve en tu PC (Docker en Windows, Linux o Mac)
           y en la nube; tú lo miras o lo tomas por el navegador
        ⬜ X2 en la nube cuando no quepa en tu RAM (~1,7 GB libres): solo
           con tu "sí" (nivel Red, y Dinero si cuesta); el modo
           confidencial lo prohíbe
        ⬜ X3 apps de Windows: Windows Sandbox (desechable, viene con
           Windows Pro); carpetas solo de lectura y red apagada por defecto
        ⬜ al terminar: te muestra el resultado y los cambios, y nada sale
           del escritorio aislado sin "sí"
        💡 con el servidor L, el escritorio corre ahí siempre encendido
        📄 diseño completo: 2x_DISENO.md, sección 9 (tu Windows es Home: X3 no)
        pide tu "sí": WSL2 (administrador), Docker o Podman, la imagen,
        carpetas y dominios; en la nube, proveedor, coste y tope
 🔄 O   Modo servidor y control remoto entre tus equipos
        ⬜ O1 asia servidor: servicio ligero siempre encendido (solo
           escucha, unas decenas de MB); los modelos se cargan al llegar
           una petición y se descargan solos, como hoy con Ollama
           ✅ módulo simulado (core/x2/servidor.py): solo 127.0.0.1, token y
              permiso para encender; sin comando, nunca se ha abierto el puerto
           🔄 21-dic: ya es real (emparejado, token por dispositivo, red local opcional, `/servidor`); falta tu prueba
        ⬜ O2 entrada desde cualquier dispositivo (celular, laptop, lentes)
           por T (Cloudflare Tunnel + Access): sin abrir puertos, con tu
           cuenta
        🔄 O3 (28-dic, rama `x2-puntos`, SIMULADO, sin tu prueba: /equipos en memoria; falta que servidor.py pase /agente/…) agente pequeño en cada equipo (Windows, Linux, Mac), como la
           extensión de Chrome: se conecta él solo al servidor y expone
           pantalla, archivos y terminal como servidor MCP (P); Asia lo
           usa como cliente MCP (N)
        🔄 O4 (28-dic, rama `x2-puntos`, SIMULADO, sin tu prueba) todo pasa por el motor de permisos: ver es libre en lo que
           elijas, controlar pide "sí"; puede usar el escritorio X
        🔄 (/equipos despertar, reutiliza Dispositivos) Wake-on-LAN para despertar un equipo dormido al pedirle algo
        💡 con el servidor L, O1 vive ahí
        📄 diseño: 2x_DISENO.md
        pide tu "sí": qué equipo es el servidor, instalar servicio y
        agentes, T y su cuenta, qué expone cada equipo, Wake-on-LAN
 💡 C   Celular: "Asia, haz esto en mi celular". Android por ADB con
        mobilerun (antes droidrun, MIT, acepta Ollama) y scrcpy; sandbox en
        emulador o Waydroid. iPhone: el control de pantalla necesita
        WebDriverAgent firmado con Xcode (Mac; firma gratis caduca cada 7
        días); luego go-ios/pymobiledevice3 desde Linux. Sin Mac: Atajos
        disparados por T. Ver es libre; tocar pide "sí"; pagar, mensajes y
        borrar piden "sí" en cada acción; el modo confidencial lo corta.
        Depende de O, N y X.
 💡 Cámaras con go2rtc: Asia pide fotos o video a go2rtc (RTSP, ONVIF,
        WebRTC) y las analiza con el modelo de visión local. Fuentes:
        cámaras de casa, el celular (app tipo IP Webcam o navegador) y en
        el futuro los lentes, todas como una fuente más de go2rtc. go2rtc
        solo en 127.0.0.1 y con usuario y contraseña. Las imágenes son
        confidenciales: solo local, nunca a Claude. Por ahora fotos
        sueltas; análisis continuo cuando esté el servidor L. Instalarlo
        requiere mi sí; antes, copia en C:\archivo_repos\ sin ejecutar. Se
        conecta con Celular (C).
 🔄 Dispositivos (capas 1 a 4 en simulado, 14-dic; simulado, sin probar por Santiago): solo mis aparatos en mi red
        local, sin ADB ni instalar nada en ellos. Capa 1: descubrimiento de solo
        lectura (mDNS con zeroconf + tabla ARP: IP, MAC, fabricante y servicios).
        Capa 2: transmitir imagen, video o música a mi TCL Google TV (Cast,
        pychromecast). Capa 3: control remoto de la TV (androidtvremote2; PIN
        de 6 dígitos una sola vez, guardado con mi sí). Capa 4: Wake-on-LAN de
        mi PC secundaria. Después y frágil: consolas, HomeKit/Matter, SMB, DIAL.
        Antes de proponer cada librería: verificar mantenimiento y licencia.
        Lista de autorizados, mi sí en cada acción nueva, bitácora, lo leído es
        dato, el modo confidencial lo corta, dependencias solo con mi sí.
        Se relaciona con Celular (C), cámaras go2rtc y Duet.
        📄 diseño: 2x_DISENO.md, sección 14
        pide tus decisiones: qué dispositivos tengo, si sirve imágenes locales
        desde la PC y en qué puerto
 💡 Consolas: solo encender, apagar, abrir juego y multimedia (Home
        Assistant, chiaki-ng para PS); nunca jugar en línea por mí. El Steam
        Deck es un equipo Linux de O3.
 💡 G   Asia jugando conmigo: Minecraft Java con Mindcraft (MIT,
        Mineflayer, acepta Ollama); entra a mi mundo LAN/servidor local como
        jugador con la personalidad de Asia (chat, seguirme, construir). Su
        ejecución de código en modo restringido o sandbox y por el motor de
        permisos. Mejor con el servidor L.
 🔄 J4  Voz en segundo plano (28-dic, rama `x2-puntos`, SIMULADO, sin tu prueba: /fondo; nunca contesta un «sí»; falta el bucle con micrófono)
 🔄 Conversación seguida (escucha ~8 s tras responder) y pulsar-y-hablar
        ✅ módulo simulado (core/x2/voz_manos.py): flag y motor; sin comando ni tecla; no escucha con una
           confirmación pendiente
        🔄 14-dic: en el launcher (/conversacion, /pulsar); simulado, sin probar por Santiago
        ⬜ elegir la tecla y probar con micrófono
 🔄 Voz: números y siglas
        ✅ 8-dic: %, grados, unidades, horas, dinero, ordinales y siglas sin vocales (asia_2_x, sin oírlo)
        ✅ tu prueba de oído (PRUEBAS_SEMANA, filas 55 a 57) (informe de Santiago, 12-dic)
 🔄 Bots personalizados con credenciales limitadas (28-dic, rama `x2-puntos`, SIMULADO, sin tu prueba: caja por bot, tope por hora y revocar)
 🔄 V   Visión (28-dic, rama `x2-puntos`, SIMULADO, sin tu prueba: interfaz para un modelo local de Ollama y simulado; nada descargado; las imágenes nunca salen)
 🔄 K   Avatar bóxer (rama avatar-boxer, 19-dic: ficha, diseño y script de Blender; sin probar por ti) e identidad visual completa
 ⬜ Afecto completo
    🔄 14-dic: capas 1 a 3 (/animo), simulado, sin probar por Santiago; el tono no está conectado al chat
    💡 capas 1 a 3: mapa de emociones
       con intensidad, registro de ánimo local sin frases y ajuste de tono y
       de cuándo callar, sin fingir ni manipular. Dato sensible: nunca sale
       📄 diseño: 2x_DISENO.md, sección 18
 🔄 Debate de perspectivas: 3 o 4 «abogados» y un juez (seguridad primero)
    ✅ 12-dic: módulo simulado core/x2/debate.py con topes; sin comando
    🔄 14-dic: /debate en Brain; simulado, sin probar por Santiago
    ⬜ probarlo con decisiones reales
    📄 diseño: 2x_DISENO.md, sección 16
 ⬜ Confidencialidad avanzada: guardián con prueba de fugas, modo sin
    rastro, perfiles aislados
 ⬜ Automejora supervisada
        💡 Vigía de repos: revisa periódicamente los repos de
           C:\archivo_repos\ y otros que yo elija. Descarga los cambios en
           refs aparte (nunca sobrescribe la copia de archivo, para no
           perder lo que borren). Me da un resumen de qué cambió, con la
           auditoría de CLI-Anything (licencia, código de red, borrado o
           exfiltración, prueba en sandbox sin red). Propone qué adaptar a
           Asia. Aplicar siempre requiere mi sí, en una rama con pytest y
           revisión de Opus. Nunca copia código AGPL dentro de Asia. Nivel
           Red; prohibido en modo confidencial. 📄 diseño: 2x_DISENO.md
 🔄 Explorador de modelos según el hardware (tamaños sin verificar)
 ⬜ Especialistas destilados de 0,5–1,5B (primero el IntentEngine)
 💡 Lentes (pospuesto hasta tener Asia completa): Mentra Live + auricular
    de un lado; XREAL por cable para gráficas; falta el puente WebSocket
 ⬜ Extras: Asia → ROS 2 → Bolitabot, SQLite, multiplataforma, biblioteca
    de lecciones, voz expresiva, ganchos, reintentos
 ⬜ L   Servidor siempre activo: PC con RTX 5060 Ti 16 GB y fuente 850 W
        (tope 20 mil MXN); Jetson solo para el robot
 ⬜ Satélites de voz (Pi 4). No comprar todavía.
        💡 Muse gadget SDK (Apache 2.0) como base para el aparato de
           escritorio y los satélites ESP32/Pi, cambiando la conexión a
           Meta por Asia local
 🔄 8-dic: cuaderno en borrador de Brain, permisos, escritura segura, confidencial, M, delegado, voz,
    memoria/RAG y Z4 (se revisa tras v2.0)
 ⬜ Cuaderno del sistema: docs/cuaderno/ con un .md por módulo (qué hace,
    archivo por archivo, funciones clave explicadas, línea por línea en
    los núcleos como Brain, permisos, delegado y /m, cómo se conecta con
    los demás módulos) y un índice con el mapa general. Se hace después de
    v2.0 y de las 2.x que se conserven, un módulo cada vez.

ASIA 3.0 · ideas
 💡 Afecto, capa 4: red de emoción en voz y texto, solo como opción y con el
    servidor L; antes se mide con tus audios en español mexicano (2x_DISENO.md,
    18.4)
 💡 Súper-resolución de imágenes con IA (instalar solo con tu sí)
 💡 "Duet": asistente en segundo plano. Asia en tu equipo (servicio ligero O1)
    vigila fuentes de solo lectura (Gmail primero; luego Telegram/Discord y
    calendario; WhatsApp/Instagram/Facebook tienen APIs limitadas o de pago).
    Vigías pedidos en lenguaje natural: tarea con qué, dónde, cada cuánto y
    zona, que apruebas una vez; avisa solo si hay algo nuevo, con título,
    fecha, lugar y enlace. Urgencia con tus reglas y modelo local. Todo lo
    leído es dato, nunca orden; nunca responde, borra ni publica solo; el modo
    confidencial lo corta. Con el servidor L correría 24/7
    📄 diseño: 2x_DISENO.md, sección 13
    pide tus decisiones: ciudad, búsqueda, urgencia de Gmail, canal, horarios,
    tope de gasto y nombre del comando (/vigia ya es el de repos)
 🔄 Duet 11-dic: código en core/x2/avisos.py (vigías, /avisos, detrás de
    asia_2_x) y core/x2/avisos_correo.py (clasificador, solo con correos
    simulados); pytest y check_avisos con simulados. SIN PROBAR por ti, sin
    SearXNG (no está instalado) y con Gmail sin conectar. Decisiones tomadas
    el 11-dic en 2x_DISENO.md, 13.8. 11-dic (tu decisión): SearXNG con Docker/WSL2
    NO por ahora (D1–D3 esperan) y Gmail OAuth NO hasta que SearXNG y los avisos
    funcionen; siempre solo lectura y tu sí por acceso. Pasos a mano: PRUEBAS_SEMANA.md, «Duet»

IDEAS DEL 12-dic (💡 solo anotadas; no son puntos a implementar)
 💡 Jerarquía de proveedores: ya en «Proveedores»; presupuesto de referencia
    para la API de Claude (sin precios verificados) en 2x_DISENO.md, 17.5
 🔄 Maestro y alumno (17-dic: parte 1 hecha, simulada: buenas respuestas de Claude NO sensibles → ejemplos few-shot y pares JSONL para LoRA, /maestro ejemplos; sin entrenar) (/maestro, 14-dic, simulado, sin probar por Santiago): un Claude revisa a Ollama y Gemini; las correcciones se
    guardan en tu PC, sin lo emocional ni confidencial; comparte base con el
    debate de perspectivas (2x_DISENO.md, 19)
 💡 Pares de corrección en JSONL para LoRA/QLoRA en el servidor L (19.3)
 💡 Servidor L según la VRAM: 16 GB, 14B; 24 GB o más, 30B (2x_DISENO.md, 20)
 💡 Afecto por capas: 1 a 3 en 2.x y 4 en 3.0 (2x_DISENO.md, 18)
 💡 Debate con tus criterios de juez (2x_DISENO.md, 16)
 💡 Visión de imagen y movimiento por capas, local primero; nunca el video
    entero a un proveedor (2x_DISENO.md, 21)
 💡 Dos carriles: rama 2x-trabajo para Code y worktree C:\Asia-pruebas para ti
    (2x_DISENO.md, 22)
 💡 Estimaciones sin verificar: 2.0 en 7–10 días con carriles; 2.x útil en
    ~2–2,5 meses sin hardware; con lo que pide tu «sí», ~3,5 meses; el resto,
    según cuándo llegue el servidor L

IDEA DEL 15-dic (💡 solo anotada, 2.x; NO se implementa ahora)
 💡 Multiplataforma: Linux probado y Mac preparada, sin probar. Orden: primero
    MEDIR (pytest completo en Linux o WSL2, ver cuánto falla y por qué); luego
    separar la capa Windows en un solo lugar: ventanas (core/hide_windows.py,
    ctypes/user32), config/apps.json, scripts .ps1, avisos de escritorio,
    tecla de pulsar-y-hablar (GetAsyncKeyState), arp -a de /dispositivos y
    audio. Lo común (cerebro, permisos, RAG, filtro de secretos) no cambia.
    Mac queda solo preparada: sin equipo para probarla no se promete.
    pide tu «sí»: una máquina o WSL2 con Linux y qué sistemas te importan

LOTE DEL SÁBADO 12-dic (maratón; sin push, nada instalado, todo con datos simulados)
 ✅ identidad: Asia se identifica como mujer (prompt de sistema; decisión tuya
    del 11-dic). Instrucción al modelo, no garantía: R4 es tuya
 ✅ voz: la fila de tabla larga ya no se parte; una respuesta cortada por el
    tope de tokens a media frase acaba en «…»; con --timing, diagnóstico por
    etapa en logs/voz_diagnostico.jsonl (sin texto)
 ✅ el cuelgue de «di Te amo lo más alargado posible»: V2a ✅ a oído el 15-dic
 ✅ Duet: la aprobación de un vigía cubre topes, horario, canal y motor; los
    ajustes solo estrechan; SearXNG solo en bucle local y sin proxy
 ✅ permisos: lista de dispositivos autorizados y archivos de Duet protegidos
    contra escritura; una prueba exige que todo data/ y logs/ esté en .gitignore
 ✅ /imagen (2.x, solo Pillow): aclarar, contraste, recortar, enderezar y
    ampliar; copia PNG sin metadatos en data/imagenes, sin tocar el original;
    revisada por Opus. Con imágenes generadas, SIN probar con tus fotos (N2)
 🔄 Dispositivos capa 1: parsers de arp -a y mDNS grabado, /dispositivos listar|autorizar|olvidar. 15-dic: capa 1 real
    de solo lectura (core/x2/dispositivos_real.py: arp -a y mDNS opcional) en las redes de casa que marcas y con tu «sí»;
    sin zeroconf instalado, solo ARP (no se puede autorizar sin el nombre mDNS). Cast, TV y Wake-on-LAN siguen sin hacer
 🔄 15-dic, rama 2x-maraton (secretos-ou y main fusionadas; ver RESUMEN_NOCHE.md): nivel 2 conectado a Brain con tu nombre tapado,
    guardia de bucles en /m, criterios del debate por defecto, Ctrl+Espacio, dispositivos reales, recordatorios de punta a punta,
    XLSX/DOCX listos, texto en vivo enganchado, /imagen ruido, Duet con SearXNG simulado en HTTP local
 🔄 14-dic, rama 2x-trabajo (todo simulado, sin probar por Santiago): /preguntar y
    /subir, /debate, /maestro, /transmitir, /tv, /despertar, /animo, /conversacion,
    /pulsar y escritores Markdown y YAML. Detalle: RESUMEN_NOCHE.md
 ✅ 2.º maratón: sandbox sin choque entre pruebas; PLAN.md borrado; documentos
    y cuaderno del sistema al día; 8 arreglos del cuaderno de voz (sin
    ejecutar); huecos de Vigía, Dispositivos y Avisos cerrados
 ⬜ tus pruebas: R1 a R6 y N1 a N4 (PRUEBAS_SEMANA.md)
 ⬜ necesita tu sí: OpenCV (ruido), OCR y visión para /imagen; Whisper en vivo;
    descubrimiento real de dispositivos; decisiones 13.C a 13.M (RESUMEN_NOCHE.md)

LOTE DEL VIERNES 11-dic
 ✅ la guía y la ayuda nombran planos y crear_plano.py
 ✅ /skills auditar y aprobar preguntan la lectura una vez
 ✅ voz: "1,200" como cifra; "por ciento" de corrido (sin oírlo); tope de
    2000 caracteres leídos, con aviso, y sin cuelgue con rachas de puntos
 ✅ "¿Quisiste decir…?" no sugiere el mismo comando
 ✅ qwen3:8b fuera de la lista de código de /modelos
 ✅ el resumen de sesión no dice "respuesta cortada" si la hubo
 ✅ escucha: mismas palabras y opiniones atribuidas (6 de 6 con qwen3)
 ✅ Z4: las restauradas no se quedan al fondo (medido con ventanas propias)
 ⬜ tu prueba: oído (por ciento, tope), "di te amo lo más alargado posible"
    con --voz y Z4 con tus apps y la ventanita (Z4 ✅ (informe de Santiago, 12-dic))

PENDIENTES DEL VIERNES 4-dic
 ✅ pipx install y uv tool install preguntan por el nombre del paquete
    (43f7699)
 ✅ 6-dic: el Laboratorio lee el .bandit de la raíz (solo exclude y skips sencillos) y el informe lo dice

PENDIENTES TUYOS
 ✅ de 1.0: repetición de check_voz, silencio, demo, README (27-nov)
 ✅ git tag v1.0 y push de main
 ✅ push de main con la 2.0 (hasta 7f6a387, según origin/main local)
 ⬜ push de lo posterior y de las ramas (respaldo; lo haces tú, decisión del 11-dic)
 ✅ check_wake --aciertos 20 y --falsas 60 en C:\asia-wake
 ⬜ Probar Z3 con audio real (bocinas Realtek, no Bluetooth): /silencio,
    /ventana, /escucha, video en español, Enter en la ventana; luego en
    una reunión de prueba compartiendo pantalla
 ✅ Probar Z4 a mano (docs/planes/Z4_PLAN.md, sección 6): Bloc de notas
    maximizado, WhatsApp y un programa de administrador (informe de Santiago, 12-dic)
 ⬜ contestar docs/planes/DECISIONES_PENDIENTES.md (incluye las 8 de la
    Parte 2, las de NOCHE_PREGUNTAS y Windows Home o Pro)
 ✅ herramientas de B5 y B7 instaladas (29-nov)
 ⬜ poner las claves que quieras usar como variables de entorno
 ⬜ borrar asia_voz/entrada/fa_normal_22050.zip de Drive y vaciar la Papelera
 ⬜ responder las 8 preguntas de docs/NOCHE_PREGUNTAS.md
 ⬜ consentimiento escrito de quien prestó la voz
 ✅ 17-dic, 2.x (rama cifrado, dentro de laboratorio-revisar; sin push): /cifra, /descifra y /llavero (AES-256-GCM + Argon2id,
    contraseña oculta, llavero con maestra, original solo se borra con otro «sí»); lo cifrado es confidencial y nunca sale a Gemini
    ni a Claude. Tus pruebas a mano C1–C12 ✅ (PRUEBAS_SEMANA.md, «Cifrado»). Formato: docs/CIFRADO_FORMATO.md
 ⬜ revisar el orbe en el navegador
 ⬜ audios del JSON de Facebook (cuando lleguen)
 ⬜ elegir el acrónimo de A.S.I.A.
 ⬜ modo silencioso: responder las 5 preguntas del hilo (o quedan las
    recomendadas)
 ⬜ escritorio aislado: decir si tu Windows es Home o Pro (Windows Sandbox
    solo viene en Pro)
 ⬜ 10 casos de interacción y registro de ánimo
 💡 hardware dedicado (cuando quieras): PC con 5060 Ti 16 GB
```

- 15-dic: maratón 2.x cerrado en `2x-maraton` (sin push); pytest sin flag, `--asia-2-0` y `--asia-2-x`: 8093 pasan, 2 saltadas, rc=0 los tres. Ver RESUMEN_NOCHE.md.

## Modo código (21-dic, rama `x2-modo-codigo`; hecho con un Claude Code falso, **falta tu prueba real**)

Diseño y decisiones en `docs/planes/MODO_CODIGO.md` (sección 13). Pruebas a mano: `PRUEBAS_SEMANA.md`, «Modo código».

- ✅ `/codigo iniciar|estado|pausar|reanudar|cerrar|claude`, lenguaje normal dentro del modo, local para lo fácil y Claude para lo difícil, diff + «sí» antes de escribir, `/deshacer`, tope de 8 llamadas al día, una sola sesión, pruebas que corre Asia, medidor de contexto con `/compact` o sesión nueva con resumen.
- 🔄 Falta: `scripts\x2\probar_modo_codigo_real.ps1` sobre `C:\juguete\repo` (gasta 2 llamadas de tu plan).
- 💡 **Magnitude** (idea, **NO aprobada**; nada decidido ni escrito en código): correr modelos grandes leyendo los pesos desde el SSD en vez de la RAM, para el servidor **L** (Jetson). Habría que medir velocidad real y desgaste del SSD antes de pensar en ello; hoy no se toca.

## Asia proactiva + confianza gradual (21-dic; 💡 idea, **solo diseño, sin código**, para cuando haya servidor L)

Detalle en `docs/planes/2x_DISENO.md` («Asia proactiva y confianza gradual»).
- 💡 **Proactiva**: se adelanta con sugerencias (solo texto; hacerlas sigue pidiendo permiso), con tope por hora y callándose tras dos «no».
- 💡 **Confianza gradual por tipo de acción**: tras N aciertos que tú confirmes, propone hacerla sin tu «sí»; solo reversible y con bitácora; un `/deshacer` la quita. **Red, dinero, borrar y secretos SIEMPRE con tu «sí»** (fijo en el código).

## Integración v2.1 (22-dic, rama `integracion-2-1`, sin push ni etiqueta)

- ✅ Hecho en 2.x y unido (todo tras `asia_2_x`, apagado por defecto): modo código, escritorio/servidor, conexiones (proveedores, Brave, bots), Laboratorio (binario/apk/firmware, dinámico, fuente, estándares, ARTEX, auditor, revisar), cifrado y llavero, Claude por `/delegar`, maratón 2.x (pulsar, documentos, debate, programar), avatar del boxer (diseño y script de Blender).
- ✅ pytest completo sin flag y con `--asia-2-x`: 9915 pasan, 2 saltadas, rc=0 las dos.
- ✅ Revisión Opus de v2.1: hallazgos 1, 2 y 3 corregidos (seguida y envíos externos, guarda de frases fijas, 429 de OpenRouter). 🔄 Lote siguiente: hallazgos 4 y 6.
- 🔄 Falta tu prueba real de lo marcado 🔄: ahora está en `docs/planes/PRUEBAS_2_1.md` (5 bloques con `scripts\pruebas\bloqueN.ps1`; el viejo `PRUEBAS_SEMANA.md` está en `docs/planes/archivo/`).
- 🔄 `lote-b1` (arreglos de los fallos del bloque 1): hecho y probado en código; falta repetir tus filas L04 a L20 con el bloque 1.
- 💡 Solo diseño (2x_DISENO.md, secciones 28 y 29): aprendizaje por refuerzo (2.x: 👍/👎 → elegir local vs Claude; 3.0 con servidor L: DPO/LoRA maestro-alumno; lo aprendido nunca da permisos) y multiplataforma Linux/Mac (separar la capa Windows).

## Control de la laptop, aprendizaje, consejo, reloj y lentes (29-dic; 💡 **solo diseño, nada implementado ni instalado**)

Detalle en `docs/planes/2x_DISENO.md`, secciones 30 a 33.

- 💡 **Control de la laptop** (§30): Spotify por su API oficial (requiere Premium), YouTube por enlace, WhatsApp solo por el enlace oficial (**nunca la vía no oficial**), Telegram con bot, UI Automation + OCR local; Asia lee la pantalla después de cada acción. **Enviar, comprar, borrar o llamar piden siempre tu «sí».** Visión con capturas: 3.0.
- 💡 **Aprendizaje por refuerzo** (§28): 2.x 👍/👎; 3.0 DPO/LoRA; lo aprendido nunca da permisos.
- 💡 **Consejo interno + Akira** (§31): Akira solo habla en `/debate`.
- 💡 **Reloj, 3.0** (§32): control remoto de Asia y de los lentes (bocina derecha, volumen, activar Asia en silencio).
- 💡 **Lentes propios, 3.0** (§33): el diseño va aparte y está en camino.

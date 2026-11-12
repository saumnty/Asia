# Contexto de Asia · 11-nov-2026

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
  "Hey Jarvis" provisional (solo responde pronunciada en inglés).
- Biblioteca offline (fase H): proyectos, docs de ROS 2, Gazebo y
  Python 3.12, Wikipedia completa en español y 6 sitios de Stack
  Exchange, con citas verificadas.
- Afecto v0 (apagado por defecto), /pegar y @imagen con el OCR de
  Windows.
- Documentos: docs/ARQUITECTURA.md, docs/DEMO.md,
  docs/VOZ_PROPIA.md, docs/IDENTIDAD_VISUAL.md; criterios de cierre de
  1.0 en el ROADMAP.

## Estado
- J3, "Oye Asia":
  - v0.1 entrenado en Colab: 7/20 con mi voz; aprendió mal (necesita
    una frase detrás y "hoy hacia" lo activa).
  - v0.2 preparado: sintetico.zip rebalanceado (5000 positivos, la
    mitad "oye Asia" sola; 3000 negativos con más peso en los
    confundibles), cuaderno test/manual/colab/entrenar_oye_asia.ipynb
    (50 000 pasos, dos rondas de aumento) y empaquetar_mi_voz.py.
  - Herramientas listas: comparar_wake.py --audios elige modelo y
    umbral con mis grabaciones; secuencia en docs/J3_V02.md.
  - Falta: entrenar v0.2 y seguir docs/J3_V02.md (check_wake
    --aciertos 20 y --falsas 30, comparar, configurar el umbral).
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
  - docs/DEMO.md es la lista para grabar.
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

## Hoja de ruta

### Hecho
- Cimientos, modelos por dominio, G (confidencialidad), velocidad,
  comandos con "/", I (asia.exe), R (pendientes y resúmenes), GPU y
  estrategia B, H (biblioteca offline), afecto v0, OCR.
- J1 y J2: voz probada con micrófono (primer audio de la charla 3–6
  s), arreglos de Whisper, open_app con confirmación, streaming en las
  acciones.
- Primer audio de las acciones ≤ 15 s, check_* finales sin
  micrófono, comparar_wake --audios y la demo como lista.
- Segunda vuelta: Wikipedia 11/12, aviso fijo y criterio de tareas
  largas, biblioteca y nombres de archivo por voz.
- Documentos de cierre, identidad visual (orbe amarillo cálido,
  prototipo en test/manual/visual/asia_orbe.html).

### Asia 1.0 · casi lista
1. J3: "Oye Asia" v0.2 ← estás aquí
2. Voz propia (en paralelo; no bloquea 1.0)
3. Criterios de cierre en verde y demo grabada

### Asia 1.1 · deuda
- /buscar por voz más cerca del piso de 26–27 s (opciones en
  docs/CIERRE_1.0.md, sección 4).

### Asia 2.0 · 2027
- Motor de permisos y M (agente de varios pasos), delegando la
  programación grande a OpenCode o Claude Code. Diseño en
  docs/DISENO_PERMISOS.md. Primera versión en la rama 2.0-permisos
  (motor, M, check_m --modo local, cliente MCP) y, en 2.0-maraton2,
  deshacer, comandos, delegación con ejecutor falso, proveedores,
  programación, formatos, Knowledge Manager y arnés. Falta:
  - Conectarlo todo a Brain.
  - Un aislamiento del sistema para M (AppContainer): después de 1.0.
  - Conectar `tick` de la programación (nadie lo llama aún).
  - Probar la delegación con las herramientas reales.
  - Tiempo límite del PDF y proteger programados.json contra escritura.
  - Correr check_m con un modelo.
- Programación: check_code y ruteo a modelos fuertes (el arnés ya
  existe, sin ruff instalado).
- Proveedores: cliente real de OpenRouter y créditos (la capa y el
  control de gastos ya existen).
- ⬜ Explorador de modelos (automejora supervisada): cada semana
  busca en Ollama y Hugging Face los mejores modelos generales que
  quepan en el hardware de cada usuario (p. ej. 4 GB en la laptop,
  ~8 GB en la Jetson Orin Nano Super). Pide permiso antes de
  descargar, compara con los check_* (intents, rag, timing, check_m)
  y propone el cambio solo si gana en calidad sin empeorar el
  tiempo. El usuario lo aprueba, con opción de volver atrás. Es lo
  que se usa para las tareas abiertas (charla, código,
  explicaciones).
- ⬜ Especialistas destilados para las tareas internas cerradas:
  intención, ruteo, extracción, verificación de citas y detección de
  lo confidencial o emocional. Son modelos de 0,5–1,5B entrenados
  con destilación + LoRA en Colab, con datos sintéticos variados
  (muchas formas de hablar, no solo las mías), para que sirvan a
  cualquier usuario. La personalización de cada usuario es un extra
  opcional y local. Primer experimento: IntentEngine, medido con
  check_intents.
- ⬜ check_m: banco de unas 20 tareas en tres modos (M local, M +
  OpenRouter, proveedor directo); mide éxito, tokens, USD, tiempo y
  el sobrecosto de Asia.
- N (MCP), formatos (lectores y escritores; Minecraft → AutoCAD),
  Knowledge Manager, J4 (voz en segundo plano), conversación
  seguida, bots, V (visión), K (avatar bóxer) e identidad visual,
  afecto completo, confidencialidad avanzada, automejora supervisada.
- L: servidor (decidir hardware con check_code; Jetson para el robot).

## Pendientes míos
- Revisar lo que quedó abierto de la revisión de Fable (sección "No
  arreglado" de docs/MARATON2_REPORTE.md: límite de 1 MB del motor,
  indexar como "leer", tiempo del PDF) y fusionar la rama
  2.0-maraton2 (incluye 2.0-permisos y noche-2026-11-11); borrar
  PLAN.md al fusionar.
- git push.
- Entrenar "Oye Asia" v0.2 en Colab y probarlo con docs/J3_V02.md.
- check_voz.py --timing con "explica el archivo launcher.py" dicho.
- Grabar la demo (docs/DEMO.md).
- Decidir el alcance de 2.0 (solo el núcleo o la lista completa).
- Responder las decisiones abiertas de docs/DISENO_PERMISOS.md,
  sección 9 (si no, se usa la recomendada).
- Confirmarle a la persona de la voz que sus audios irán a Colab; luego
  seguir docs/VOZ_PROPIA.md, sección 6 (subir fa_normal_22050.zip a
  Drive, entrenar, copiar la voz a data/voices/ y poner voice.tts_voice
  en config/settings.json).
- Revisar el orbe en el navegador y decir qué ajustar.
- Audios del JSON de Facebook (cuando lleguen).
- Elegir el acrónimo de A.S.I.A.
- 10 casos de interacción y registro de ánimo (fase de afecto).

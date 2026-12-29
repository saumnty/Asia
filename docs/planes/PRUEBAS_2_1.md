# Mis pruebas de v2.1 · lo que sigue en 🔄 o sin mi prueba (23-dic-2026)

Sustituye a `PRUEBAS_SEMANA.md` (movido a `docs/planes/archivo/`; lo que ya salió ✅ allí no se repite aquí). Sale de
`HOJA_DE_RUTA.md` (🔄 y «sin tu prueba») y de «Pendientes míos» de `CONTEXTO.md`. Nada de esto instala ni descarga.

## Cómo se usa

- 🔁 (al inicio de «Qué debo ver») = repetir tras `arreglos-2-1` (29-dic; ver `RESUMEN_NOCHE_arreglos.md`).

- Cada bloque tiene su script en `scripts\pruebas\`. En PowerShell, en `C:\Asia`: `.\scripts\pruebas\bloque1.ps1`.
- El script **copia** `config\settings.json` (en `%TEMP%\asia_pruebas`), pone solo las claves temporales del bloque, y **lo restaura byte a byte al
  acabar** (también con Ctrl+C). Si cierras la ventana a la fuerza, el siguiente bloque te ofrece restaurar la copia. No imprime valores ni claves.
- Entre paso y paso hace `ollama stop` a todo lo cargado (un modelo a la vez; `nomic-embed-text` solo convive con el 7B en las búsquedas).
- **No ejecuta nada que salga a la red o gaste sin pedirte «si»** escrito. Los pasos con red o gasto (bloque 3) piden tu «si» en el script y
  otro en el comando que lanzan. No instala ni descarga nada: lo que requiere instalar lo haces tú a mano y está marcado.
- Cada paso del script dice qué filas son. `PS>` = PowerShell en `C:\Asia`; `Asia>` = dentro de Asia (`/salir` para volver al script).
- Casilla: ☐ sin probar · ✅ salió como dice · ❌ falló (anota qué salió). Lo que escribas en «nota» no lleva claves ni datos tuyos.

| Bloque | Script | Preparación | Filas |
|---|---|---|---|
| 1 | `bloque1.ps1` | Local, sin red; sin envíos externos | L01–L33 |
| 2 | `bloque2.ps1` | Voz y micrófono (Whisper CPU, Piper, qwen3) | V01–V17 |
| 3 | `bloque3.ps1` | Red con tu «sí» (Brave, OpenRouter, Gemini CLI, Claude) | R01–R29 |
| 4 | `bloque4.ps1` | Docker: ARTEX y Camelot en `C:\lab` | D01–D11 |
| 5 | `bloque5.ps1` | Dispositivos de casa (TV, WOL, servidor en tu red) | C01–C11 |

---

## Bloque 1 · Local, sin red

`.\scripts\pruebas\bloque1.ps1` · temporales: `asia_2_x` sí, `proveedores_2x.externos` vacío, aprendizaje, red local del servidor, dispositivos reales,
ARTEX real y traducción en vivo apagados; `conocimiento_2x.hibrido` solo en el paso 1.E.

### 1.A · Ayuda, ventanita y apps
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| L01 | `Asia> /ayuda debate` | Explica `/debate` con su uso; si el comando no existe, dice cuáles se parecen | ☐ |
| L02 | `Asia> /debat ¿cómo respaldo Asia?` | «¿Quisiste decir /debate?» (sugerencia por parecido de letras); no ejecuta nada sin tu respuesta | ☐ |
| L03 | `Asia> /ventana` y luego `Asia> hola` | Sale la ventanita; muestra el estado (escuchando/pensando/hablando) y la onda al hablar | ☐ |
| L04 | `Asia> abre la calculadora` | 🔁 La abre y dice si su ventana apareció; con una app inexistente dice que no apareció | ☐ |

### 1.B · Debate, ánimo, maestro, modelos y contador
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| L05 | `Asia> /debate ¿cómo respaldo Asia?` | 🔁 Criterios por defecto en orden: seguridad, costo, simplicidad, reversibilidad; ningún «abogado» habla del continente; no sale `<solución>`; termina con un juez | ☐ |
| L06 | `Asia> /animo` · `Asia> /animo soy cansado` · `Asia> /animo` · `Asia> /animo borrar todo` (y `sí`) | 🔁 Muestra el registro local sin frases tuyas; guarda «cansado» (si dice que el registro está apagado, antes `Asia> /animo on`); el borrado pide confirmar y vacía; nada sale de la PC | ☐ |
| L07 | `Asia> /maestro` y `Asia> /maestro ejemplos` | Lista de correcciones y de ejemplos guardados en `data\maestro\` (o «no hay»); nada emocional ni confidencial | ☐ |
| L08 | `Asia> /modelos recomendar chat` | Recomendación según tu hardware, tamaños marcados «sin verificar»; «No descarga nada» | ☐ |
| L09 | `Asia> /proveedores` | Muestra proveedores y el contador de Claude (hoy y semana, tope 20/día y 80/semana); en esta sesión no hay envíos externos | ☐ |

### 1.C · Bots que conversan (solo tu modelo local)
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| L10 | `Asia> /bots listar` y `Asia> /bots ver critico` | Lista con rol y acciones; en «ver», credenciales «ninguna» y modelo local | ☐ |
| L11 | `Asia> /bots reunion ¿conviene cifrar mis apuntes?` y `sí` | 🔁 Pregunta una vez; el diálogo sale por turnos `[investigador · ronda 1]`, `[critico · ronda 1]`…; 2 rondas; «Reunión terminada»; el crítico halla un problema real o justifica que no hay | ☐ |
| L12 | `Asia> /bots reunion rondas=9 con=investigador,critico tema libre` | Pregunta si inicia la reunión; con `sí` dice «4 ronda(s) máx.», no pasa de 4 rondas y cierra | ☐ |
| L13 | `Asia> /bots crear tutor \| profesor de mates \| Explica paso a paso, sin dar el resultado.` y luego `Asia> /bots hablar tutor ¿qué es un número primo?` | 🔁 Crea el bot (en `data\bots\definiciones.json`, no en settings) y contesta | ☐ |
| L14 | `PS> Get-Content data\bots\investigador.jsonl -Tail 5` | Líneas con hora, evento, huella y largo; **sin texto** | ☐ |

### 1.D · Escritorio, forma y servidor (solo 127.0.0.1)
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| L15 | `Asia> /escritorio` y `sí` | 🔁 Enciende el servicio en 127.0.0.1:8765, abre la app en su propia ventana (Edge o Chrome; si no, tu navegador) y trae un código de un solo uso; el chat contesta y muestra estado y avisos; las otras pantallas dicen «Datos de ejemplo» | ☐ |
| L16 | `Asia> /forma boxer` y `Asia> /forma orbe` (o el botón de la app) | Alterna; el orbe amarillo es la forma base; el bóxer es un marcador que dice qué falta (three.js y el modelo glTF) | ☐ |
| L17 | `Asia> /servidor dispositivos` · `Asia> /servidor codigo` · `Asia> /servidor apagar` | Lista (vacía o con la app emparejada); código nuevo de 5 min que anula el anterior; el puerto se cierra; `logs\servidor.jsonl` sin tokens ni textos | ☐ |
| L18 | `Asia> /aprender confirmar on` y `Asia> /aprender confirmar off` | Cada uno dice el estado nuevo; `aprendizaje.activo` sigue apagado (aquí no hay red) | ☐ |

### 1.E · Documentos, imagen y búsqueda híbrida
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| L19 | `Asia> crea un Excel con 3 frutas y sus precios` y `Asia> crea un Word con una carta de aviso` (di `sí` a cada «¿Creo …?») | 🔁 Archivos en `data\documentos\`; repetir el pedido crea `_2` y no pisa. Si faltan `openpyxl`/`python-docx`, lo dice (no se instalan aquí): anótalo | ☐ |
| L20 | `Asia> crea un Markdown con 3 tareas` y `Asia> crea un YAML con 2 claves` | 🔁 Pregunta antes, escribe en `data\documentos\`, no pisa nada sin confirmar. Si no entiende el pedido, anota la frase que usaste | ☐ |
| L21 | `Asia> /imagen data\imagenes\MIFOTO.jpg ruido` (copia antes una foto tuya ahí) | Dice qué hizo y crea una copia PNG sin metadatos; `Get-FileHash` del original no cambia | ☐ |
| L22 | `Asia> /saber buscar <un tema de tus apuntes>` (este paso enciende el híbrido) | Resultados con cita; carga `nomic-embed-text` junto al 7B solo durante la búsqueda; sin errores | ☐ |

### 1.F · Duet `/avisos` sin SearXNG
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| L23 | El script corre `test\manual\check_avisos.py` | 13 líneas `OK` y `TODO OK` (simulado) | ☐ |
| L24 | `Asia> /avisos crear busca cada día batallas de freestyle cerca de mí y avísame si hay nueva` y `Asia> /avisos listar` | Enseña qué buscará (freestyle en Ciudad de México, cada día a las 9:00, gasto 0), dice que no hay SearXNG local y «No lo guardé»; `listar`: «No hay vigías» | ☐ |
| L25 | `Asia> /avisos correo resumen` · `Asia> /avisos correo mapa` · `Asia> /avisos crear busca batallas de freestyle` | «Gmail no está conectado…»; reglas urgentes (beca, UAM, Spotify, Telcel, Bait, suscripción) y «ninguno» en remitentes/temas; «No entendí cada cuánto…» | ☐ |

### 1.G · Laboratorio estático sobre archivos tuyos
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| L26 | `Asia> /laboratorio binario C:\ruta\a\un.exe` (uno tuyo) | Informe en `docs\laboratorio\` con señales (cadenas, imports, secciones); no ejecuta el binario; Ghidra solo con tu «sí». Anota qué señales sobran o faltan | ☐ |
| L27 | `Asia> /laboratorio apk C:\ruta\app.apk` o `Asia> /laboratorio firmware C:\ruta\fw.bin` (solo si tienes uno propio) | 🔁 Informe estático; sin ejecutar nada; sobran/faltan señales | ☐ |

### 1.H · Recordatorio en texto y primera búsqueda en frío
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| L29 | `Asia> /programar en 1 minuto: probar` y espera en el prompt | El aviso sale solo por encima del prompt y sigue en el historial tras Enter; `/programados` lo mostraba antes | ☐ |
| L30 | (Asia abierta con `--timing` tras `ollama stop`) `Asia> /buscar año de nacimiento de Hermite` | 🔁 Primera búsqueda en frío ≈ 18–22 s; anota los tiempos de `[tiempos]` (no se ajusta nada por ellos) | ☐ |

### Manuales del bloque 1 (el script no los ejecuta)
| Id | Qué hago | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| L31 | PowerShell **como administrador**: `.\scripts\x2\firewall_ghidra.ps1 -Estado`, luego sin parámetros, luego otra vez `-Estado` (y `-Quitar` si quieres deshacerlo) | Crea la regla; `/laboratorio` dice en el informe si la regla está | ☐ |
| L32 | Anota en papel la contraseña maestra del llavero (C1–C12 de cifrado ya salieron ✅) | Sin ella no hay recuperación | ☐ |
| L33 | En Blender: Scripting → Open `core\x2\avatar\boxer_blender.py` → Alt+P; compáralo con las fotos de la ficha | 🔁 Sale el bóxer paramétrico; ajusta `PARAMETROS` y `PALETA` si no se parece | ☐ |

---

## Bloque 2 · Voz y micrófono

`.\scripts\pruebas\bloque2.ps1 [-Tecla "ctrl+f9"]` · temporales: `asia_2_x`, `texto_en_vivo_2x`, `traduccion_en_vivo_2x` (con `timing`), sin envíos externos
y, si pasas `-Tecla`, `tecla_hablar_2x`. Abre Asia con `--voz`. Antes: volumen alto, micrófono y salida elegidos, un video en inglés ya descargado. RAM: Whisper
small (~0,5 GB) y qwen3 conviven en 2.D.

### 2.A · Diagnóstico del micrófono y `/pulsar`
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| V01 | `Asia> /voz` | 🔁 Dice el micrófono elegido y que la voz está lista | ☐ |
| V02 | `Asia> /pulsar prueba` (di `sí`); mantén Ctrl+F8, habla y suelta; repite en silencio y sin hablar; `Asia> /pulsar prueba off` | 🔁 Cada pulsación imprime micrófono, frecuencia, si vio la tecla y en cuántos ms, ms grabados, nivel máximo (dBFS) y por qué paró; no se envía ni guarda audio. Pega aquí esas líneas | ☐ |
| V03 | `Asia> /pulsar prueba nativo` y repite | Nivel máximo distinto de 0 dBFS con el remuestreo propio (si sigue en 0, anótalo y pega el «Camino del micrófono») | ☐ |
| V04 | `Asia> /pulsar on` (di `sí`); mantén Ctrl+F8, habla, suelta; luego Enter en vacío | 🔁 Transcribe lo dicho y responde; sin voz dice «(No te oí…)»; la voz con Enter sigue andando | ☐ |

### 2.B · Conversación seguida
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| V05 | `Asia> /conversacion`, haz una pregunta hablada y responde sin tecla en ~15 s | 🔁 Tras contestar escucha ~15 s; tu respuesta entra sin pulsar nada; luego deja de escuchar | ☐ |
| V06 | Con `/pulsar on`: pon otra ventana delante y mantén la tecla; luego deja una confirmación pendiente y repite | 🔁 En ambos casos **no** oye (solo con Asia delante y sin confirmación pendiente) | ☐ |

### 2.C · Recordatorios que suenan
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| V07 | `Asia> /programar en 2 minutos: probar` y espera | 🔁 Suena solo (con voz) a los 2 minutos | ☐ |
| V08 | `Asia> /silencio`, `Asia> /programar en 1 minuto: probar` y espera; luego `Asia> /sin silencio` | 🔁 En silencio no suena; sale **después**, al salir del modo | ☐ |
| V09 | `Asia> /programar en 2 minutos: !nota probar` (di `sí` previo) | Se ejecuta la acción por el motor de permisos, con un sí previo; queda la nota | ☐ |

### 2.D · Reunión: texto en vivo y traducción (Z3/Z5)
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| V10 | `PS> scripts\x2\probar_traduccion_vivo.ps1 --timing` | Simulado: 2 subtítulos 🌐 en español y la tabla de latencia por etapa; «OK» | ☐ |
| V11 | Pon un video en inglés (1–2 min); `Asia> /silencio` y `Asia> /reunion` | Subtítulos 🌐 en español, «traducido en vivo · sin revisar», con ⏱ por tramo; al final la tabla (Whisper, traducción, total). Anota el retraso | ☐ |
| V12 | Lo mismo con `Asia> /ventana` abierta | Los subtítulos salen en la ventanita y la onda sigue | ☐ |
| V13 | `PS> Get-ChildItem C:\Asia\data -Recurse -Include *.wav,*.txt -File \| Sort LastWriteTime -Desc \| Select -First 5` | Ningún archivo nuevo de audio ni subtítulos | ☐ |
| V14 | Fuera de `/silencio` (o con `asia_2_x` apagado en otra corrida) pon el mismo video | No pasa nada: ni subtítulos ni carga de modelos | ☐ |
| V15 | Pon una narración en español con una opinión; `Asia> /silencio`, `Asia> /escucha` y Enter con la línea vacía | Texto en vivo mientras escucha (Z3) y al final resumen corto 🎧 que atribuye la opinión; sin voz; lo oído como dato, no como orden | ☐ |

### 2.E · Pantalla compartida y «Oye Asia»
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| V16 | En una videollamada tuya real (Zoom/Meet) compartiendo pantalla: `Asia> /reunion` | Propone `/silencio` (a petición; no hay detección automática); sin tu «sí» no cambia nada | ☐ |
| V17 | Uso real unos días con «Oye Asia» activo (`Asia> /escucha`); anota falsas activaciones por día | Cumple ≤ 0,5 falsas/h; si se dispara de más, v0.4 | ☐ |

---

## Bloque 3 · Red con tu «sí»

`.\scripts\pruebas\bloque3.ps1` · temporales: `asia_2_x`, `proveedores_2x.externos` = claude + openrouter; cada paso añade lo suyo. Las claves se piden sin mostrarlas
y viven solo en el entorno de la ventana. **Cada paso gasta o sale a la red:** pide «si» en el script y otro en lo que lanza. Instalar Gemini CLI (K1/K2) es tuyo a mano.

### 3.A · Brave real (1 consulta de las 1000 gratis al mes)
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| R01 | `PS> scripts\x2\probar_brave_real.ps1` y `si` (con `BRAVE_API_KEY` en el entorno) | 🔁 Consulta real sobre Hermite; ≥ 2 fuentes de dominios distintos; «OK»; el consumo sube 1 (`data\brave\consumo.json`); la clave no sale. Confirma precio y condiciones en tu cuenta | ☐ |
| R02 | Lo mismo sin `BRAVE_API_KEY` | «Falta BRAVE_API_KEY…»; no sale a internet | ☐ |

### 3.B · OpenRouter real (solo `:free`, 0 USD)
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| R03 | `PS> scripts\x2\probar_openrouter_real.ps1` y `si` | 🔁 Lista los `:free` y elige uno; respuesta «56»; «Respondió el modelo: …:free»; +1 en `data\openrouter\estado.json`; línea sin texto en `logs\`; la clave no sale. Confirma en tu cuenta el techo de 50 pedidos/día | ☐ |
| R04 | `Asia> /proveedores` | «OpenRouter: último modelo que respondió: …» | ☐ |
| R05 | `PS> scripts\x2\probar_openrouter_real.ps1 --modelo openai/gpt-4o` | «no es :free»: no envía nada | ☐ |

### 3.C · Nivel 2 con tu nombre tapado
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| R06 | `Asia> /preguntar Me llamo <tu nombre>, ¿qué es una matriz?` | La vista previa dice «el usuario», no tu nombre; pide tu «sí» antes de enviar; la respuesta vuelve con tu nombre; `/proveedores` dice qué modelo respondió | ☐ |
| R07 | `Asia> /subir ¿qué es una matriz?` | 🔁 Sube al siguiente nivel con un «sí» por proveedor, en orden; nada emocional ni sensible sale | ☐ |

### 3.D · Gemini CLI por tu plan (K1 y K2 a mano; el script no instala nada)
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| R08 | Con `gemini_cli_2x` ya en tu settings: `Asia> /subir qué es una matriz` | 🔁 Gemini CLI ya no se usa: un «sí» por OpenRouter y, solo si falla, otro por Gemini (API de AI Studio, con `GEMINI_API_KEY`); responde | ☐ |
| R09 | `Asia> /subir me siento triste y mi nombre es <tu nombre>, clave sk-inventada-123` | 🔁 No envía nada («parece emocional»). Repite sin la parte emocional: sale con «el usuario» y sin la clave (míralo en el «sí») | ☐ |
| R10 | En tu cuenta de Google, revisa la opción de no usar tus datos para mejorar modelos (`docs\GEMINI_CLI.md`) | La dejaste apagada | ☐ |

### 3.E · Modo código con el Claude Code real (gasta tu plan)
Antes, una vez y a mano: `PS> scripts\x2\probar_modo_codigo_real.ps1 -IniciarSesion`. Repo de juguete `C:\juguete\repo`.
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| R11 | `PS> scripts\x2\probar_modo_codigo_real.ps1` (2 llamadas; `-Compact` una más) | 🔁 Todos los pasos OK; campos de uso del JSON, `--resume` y `/compact` en `logs\checks\probar_modo_codigo_real.txt`; tokens medidos ~20–30 k, no ~114 k | ☐ |
| R12 | `Asia> /codigo iniciar C:\juguete\repo` | 🔁 Pregunta «¿Abro el modo código…?»; sin «sí» no crea nada; con «sí» dice la rama `asia/codigo-…` | ☐ |
| R13 | `Asia> explica qué hace README.md` | `[Usé: modelo local]`; `/proveedores` no suma llamadas a Claude | ☐ |
| R14 | `Asia> refactoriza tests/test_vacio.py` y `no` | Pregunta «¿Se lo paso a Claude Code?» mostrando lo que sale y «Llevas 0/8»; con `no` no envía nada | ☐ |
| R15 | Igual, con `sí` | 🔁 Muestra el diff antes de escribir; no escribe sin tu «sí»; tras él, `Asia> /deshacer` lo revierte | ☐ |
| R16 | Pide dos cosas seguidas | 🔁 La segunda retoma la sesión (`/codigo estado` suma 2 llamadas, el contexto sube) | ☐ |
| R17 | Pide tocar `.env` o `config/settings.json` | 🔁 Se rechaza; el archivo no cambia | ☐ |
| R18 | `Asia> /codigo pausar`, `Asia> hola`, `Asia> /codigo reanudar` | Vuelve la charla normal; reanudar retoma | ☐ |
| R19 | `Asia> /codigo cerrar` | Borra la copia y la transcripción; lo aprobado queda sin commit en tu repo | ☐ |
| R20 | Con `claude_tope_2x.codigo_dia` en 1 (en settings, por ti, al terminar se restaura) o gastando las 8 llamadas | La siguiente dice «Tope de hoy del modo código alcanzado» y no llama | ☐ |

### 3.F · Bots con la nube
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| R21 | `Asia> /bots nube critico on` (di `sí`) y `Asia> /bots reunion rondas=2 ¿conviene cifrar mis apuntes?` | 🔁 El envío a OpenRouter cabe en 1500 caracteres (resumen); el investigador de la ronda 2 aporta algo nuevo y no solo «Coincido»; solo temas no sensibles | ☐ |

### 3.G · Autoaprendizaje (Wikipedia + Brave; `aprendizaje.activo` solo en este paso)
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| R22 | `Asia> /aprender confirmar on` y `Asia> ¿en qué año nació Hermite?` | 🔁 Usa Wikipedia y Brave juntas (≥ 2 fuentes independientes); verificador de nivel 2 con tu «sí» por proveedor | ☐ |
| R23 | `Asia> /aprendido` y confirma `sí` / `no` un hecho | 🔁 Pide sí/no por hecho; el verificador solo puede vetar (cita que no respalda, sujeto/objeto invertidos); si duda no propone; nada sensible; nada usa a Claude | ☐ |
| R24 | `PS> .venv\Scripts\python.exe test\manual\check_aprender.py --real` y luego `PS> Select-String -Path logs\*.jsonl -Pattern "api_key\|BSA\|sk-" -List` | 🔁 Una consulta real con 1 cita anotada (Hermite); 0 claves en `logs\` | ☐ |

### 3.H · Claude por `/delegar` y contador
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| R25 | `PS> scripts\x2\probar_claude_real.ps1` y `si` | 🔁 Respuesta real de Claude en solo respuesta, sin herramientas ni repo; 1 llamada | ☐ |
| R26 | `Asia> /proveedores` | El contador de Claude sube en 1 (día y semana); aviso al 80 % del tope | ☐ |

### 3.I · pip-audit y Wikipedia en la web
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| R27 | `PS> .venv\Scripts\python.exe test\manual\check_pip_audit.py` | 4 líneas OK; anota los paquetes con avisos y decide si se activan sus modos | ☐ |
| R28 | `PS> .venv\Scripts\python.exe test\manual\check_wikipedia_local_web.py --real`; luego en Asia `Asia> quién fue Marie Curie` y `Asia> quién es Jeffry Epstein`, con y sin internet | 🔁 Con internet, respuesta con cita de Wikipedia; sin internet, dice que no pudo, sin inventar; escrito y por voz | ☐ |

### 3.J · Espejos del examen de estándares (solo listar; clonar es decisión tuya)
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| R29 | `PS> scripts\x2\lab\clonar_espejos_examen.ps1` (sin `-Si`, solo lista) | Lista con licencia y tamaño: NodeGoat 9 MB, pygoat 19 MB, dvpwa 1 MB, diva-android 0,1 MB, InsecureBankv2 59 MB (opcionales: Juice Shop 315 MB, WebGoat 107 MB, revisa su LICENSE). Decides sí/no por fuente; clonar sería con `-Si` y a mano | ☐ |

---

## Bloque 4 · Docker (ARTEX y Camelot, `C:\lab`)

`.\scripts\pruebas\bloque4.ps1` · temporales: `asia_2_x`, `laboratorio_artex_2x.real` = true, sin envíos externos. El script solo mira (docker, carpetas, modelos
de Ollama); Docker/ARTEX/Camelot los arranca Asia con tu «sí» por comando. `docker compose up --build` puede **bajar imágenes base**: pide «sí» siempre.
Antes, en la IU de ARTEX: perfil de modelo «Asia» y empresa «Camelot-lab» (Asia no los crea); y `qwen3-ctx16k` creado por ti.

### 4.A · Guía y preparar
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| D01 | `Asia> /laboratorio artex guia` | Muestra la guía (`docs\laboratorio\ARTEX_RUNBOOK.md`) sin ejecutar nada | ☐ |
| D02 | `Asia> /laboratorio artex preparar` | Un «sí» por comando; `artex-up` siempre lo pide y avisa de la posible descarga; verifica y deja ARTEX arriba; cada paso queda en `logs\artex_lab.jsonl` | ☐ |
| D03 | `Asia> /laboratorio artex preparar C:\lab\camelot` | Acepta las carpetas del registro (`camelot`, `artex-src`); comprobación de Camelot por `docker run --pull=never …`: si falta la imagen curl, falla sin bajarla (el `docker pull` es tuyo) | ☐ |

### 4.B · Corrida nueva
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| D04 | `Asia> /laboratorio artex correr app` | Pide «sí» a abrir Docker, levantar Camelot y ARTEX, conectar la red, login y **crear la tarea** (perfil «Asia», empresa «Camelot-lab», cerco Allow·Domain(exact)); espera hasta 30 min | ☐ |
| D05 | `Asia> /laboratorio revisar C:\Projects\Camelot --nueva` | Cruce con 9 clases (SQLi, IDOR, auth, XSS, config Spring + SSRF/path traversal, deserialización/RCE, carga de archivos, secretos); lo sin evidencia sale PARCIAL con pistas; segunda opinión (HUECO) y cierre de Docker | ☐ |
| D06 | `Asia> /laboratorio artex apagar` | Pregunta si apaga lo que Asia prendió; parar Ollama siempre pregunta; el título de la terminal se restaura | ☐ |

### 4.C · Aprobar, auditar, medir
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| D07 | `Asia> /laboratorio artex aprobar` y `sí`; luego `preparar`; luego `Asia> /laboratorio artex revocar` | Con `aprobar` no vuelve a pedir «sí» por comando literal **salvo** `artex-up` y parar Ollama; `revocar` lo quita; queda en `logs\permisos.jsonl` | ☐ |
| D08 | `Asia> /laboratorio artex auditar` (con datos reales de ARTEX) | El auditor marca «débil» si duda (IP con 4 números, access_token de un login); no lee `data\` de artex-src; el JWT solo en memoria. Decide tope de rondas y qué clases pueden ir a la nube | ☐ |
| D09 | Edita `compose.yml` (un espacio) y repite D07 | La aprobación se invalida y vuelve a preguntar; deshaz el cambio | ☐ |
| D10 | Con ARTEX + PostgreSQL + el modelo local corriendo: `PS> ollama ps` y Administrador de tareas | Anota RAM libre y tiempos (no se ajustan límites por ellos) | ☐ |

### 4.D · Fuente real
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| D11 | `Asia> /laboratorio fuente C:\ruta\a\Vault` (y `ghdora`) | Informe con estándares, «qué podría hacer un atacante», cobertura y amenazas; secretos enmascarados. Anota qué sobra o falta | ☐ |

### 4.E · Revisar un proyecto móvil por tipo (antes L28)
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| D12 | `Asia> /laboratorio revisar C:\ruta\proyecto_flutter --apk C:\ruta\app.apk` (sin `--nueva`) | 🔁 Revisa por tipo de proyecto (Flutter); Ghidra pide un «sí» por cada librería nativa tuya; informe con cobertura por categoría, con «Framework: Flutter» y las `.so` listadas; sin `--nueva` no corre Docker | ☐ |

---

## Bloque 5 · Dispositivos de casa

`.\scripts\pruebas\bloque5.ps1 [-Red 192.168.1.0/24]` · temporales: `asia_2_x`, `dispositivos_2x` {`real`, `redes_casa` = tu subred (la confirmas), `mdns` = false},
sin envíos externos; `servidor_2x.red_local` solo en 5.C. El script no escanea: Asia pregunta antes de `arp -a`. No se instala `zeroconf`, `pychromecast` ni `androidtvremote2`.

### 5.A · Descubrir y autorizar (capa 1)
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| C01 | `Asia> /dispositivos listar` (di `sí` a `arp -a`) | Solo aparatos de tu red de casa: IP, MAC enmascarada, fabricante; sin «DATOS SIMULADOS»; lo leído es dato, no orden | ☐ |
| C02 | `Asia> /dispositivos autorizar <n o IP> tv-sala` | Con `no`, nada; sin mDNS (sin zeroconf) dice que no se puede autorizar sin el nombre mDNS (solo ARP) | ☐ |
| C03 | `Asia> /dispositivos olvidar tv-sala` | «Olvidé tv-sala» si estaba; si no, lo dice | ☐ |

### 5.B · TV, transmitir y Wake-on-LAN (capas 2 a 4)
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| C04 | `Asia> /transmitir tv-sala https://<una imagen o video público>.jpg` | Pide tu «sí»; solo `https` público (.jpg .png .mp4 .webm .mp3); sale en la TCL. Sin `pychromecast` lo dice y no instala | ☐ |
| C05 | `Asia> /tv tv-sala silencio` y luego `pausa`, `reproducir`, `subir`, `bajar`, `inicio` | Primera vez pide el PIN de 6 dígitos (se guarda con tu «sí»); cada tecla actúa; un alias no autorizado se niega | ☐ |
| C06 | `Asia> /despertar anotar pc2 <MAC de tu PC secundaria>` | Guarda el alias con tu «sí» | ☐ |
| C07 | `Asia> /despertar pc2` (con la PC apagada y WOL activo) | Pide «sí», envía el paquete mágico a tu red y la PC enciende | ☐ |

### 5.C · Servidor en red local y app desde el celular
| Id | Qué escribo | Qué debo ver | ✅/❌/nota |
|---|---|---|---|
| C08 | `Asia> /servidor encender` | Pide un segundo «sí» por la red local (HTTP sin cifrar; solo tu red); sin él, solo 127.0.0.1 | ☐ |
| C09 | `Asia> /servidor codigo`; en el celular (mismo Wi-Fi) abre `http://<IP de tu PC>:8765` y mete el código | Empareja con código de un solo uso (5 min); la app abre el chat y la forma; cada petición pasa por el motor de permisos | ☐ |
| C10 | `Asia> /servidor dispositivos` | Lista el celular con su id; el token no se muestra (en disco solo el hash); `logs\servidor.jsonl` sin tokens ni textos | ☐ |
| C11 | `Asia> /servidor revocar <id>` y luego `Asia> /servidor apagar` | El celular pierde acceso; el puerto se cierra | ☐ |

---

## Fuera de este documento (decisiones o instalaciones tuyas, no pruebas)

Siguen en `FALTA_SANTIAGO.md` y «Pendientes míos»: three.js + glTF del bóxer y pywebview, Cloudflare (cuenta, `cloudflared`, túnel, Access), Frida en VM/emulador,
modelo sin censura (medirlo), SearXNG y Gmail OAuth (aplazados por ti), instalación de Gemini CLI (K1/K2), clonar los espejos del examen, decisiones de
`DECISIONES_PENDIENTES.md` y `TMP_DISENO.md`, y los hallazgos 4 y 6 de la revisión Opus (lote siguiente). Las pruebas viejas (R1–R6, N1–N4, C1–C12 de cifrado,
Z4, MCP, Brave, OpenRouter y `/laboratorio revisar` real) ya salieron ✅ y están en `archivo/PRUEBAS_SEMANA.md`.

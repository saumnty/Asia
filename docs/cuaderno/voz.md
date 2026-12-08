# Cuaderno: la voz (J1–J3 y Z3)

> **Borrador, se revisa tras v2.0.** Describe el código del 8-dic. Si no coincide, manda el código.

## Qué hace

Es una capa de entrada y salida: el micrófono acaba en texto y la respuesta del texto acaba en audio. Brain no cambia. Todo es local: Whisper en CPU, Piper en CPU, openWakeWord en CPU.

```
 micrófono ─► VAD ─► Whisper ─► correcciones ─► (como si lo hubieras escrito) ─► Brain
 Brain ─► texto en streaming ─► frases ─► texto decible ─► Piper ─► altavoz
```

## Archivo por archivo

| Archivo | Para qué |
|---|---|
| `core/voice/__init__.py` | Ajustes de voz y construcción de los motores (STT y TTS) |
| `core/voice/audio.py` | Micrófono (16 kHz, mono, tramos de 32 ms) y altavoz; el audio solo vive en memoria |
| `core/voice/vad.py` | Silero VAD y decisión de cuándo terminó la frase |
| `core/voice/stt.py` | faster-whisper, siempre en CPU int8, y filtro de frases inventadas |
| `core/voice/vocabulary.py` | `initial_prompt` con órdenes, proyectos y apps de Asia |
| `core/voice/corrections.py` | Arreglos acotados de lo que Whisper entiende mal («en fondant» → «a fondo») |
| `core/voice/session.py` | Une todo: escuchar una frase, leer una respuesta, calibrar |
| `core/voice/reading.py` | Lectura frase por frase mientras el modelo escribe |
| `core/voice/speakable.py` | Convierte la respuesta en lo que se lee (sin código, tablas ni URLs) |
| `core/voice/pronunciation.py` | Diccionario `config/pronunciacion.json` |
| `core/voice/paths_speech.py` | Rutas, nombres de archivo y fracciones |
| `core/voice/normalizar.py` | `asia_2_x`: porcentajes, grados, unidades, horas, dinero, ordinales, citas bíblicas y siglas |
| `core/voice/tts.py` | Piper con la voz de `voices_dir` |
| `core/voice/notices.py` | Avisos fijos presintetizados para tareas largas |
| `core/voice/wake.py` | Palabra de activación con openWakeWord |
| `core/voice/loopback.py` | Z3: el audio de la PC |
| `core/voice/meeting.py` | Z3: escuchar la reunión y responder en texto |
| `core/actions/voice.py` | `/voz`, `/escucha`, `/silencio` y sus contrarios (valores de sesión, no tocan `settings.json`) |
| `core/x2/voz_manos.py` | **Simulado y sin cablear**: pulsar-y-hablar y conversación seguida |

## Funciones clave

### `VoiceSession.listen`

1. `stop_speaking()`: antes de abrir el micrófono se corta la lectura, para que Asia no se oiga a sí misma.
2. Lee tramos y pasa cada uno por el VAD a `EndOfSpeech`; para con silencio, con Enter o con el tope.
3. Si no hubo voz, **no se llama a Whisper** (con silencio inventaba «Subtítulos por la comunidad de Amara.org»).
4. `speech_part` recorta a los tramos con voz y un margen.
5. `is_hallucination` descarta las frases de `voice.stt_hallucinations`.
6. `fix_commands` aplica las correcciones.

En `launcher.listen`, lo oído se muestra como si lo hubieras escrito y `launcher.respond` anota la vía (`puente.entrada("voz")`).

### `Reading`

Dos hilos y dos colas: uno sintetiza (`synthesize_all`) y otro reproduce (`play_all`), en orden.

- `feed` corta el streaming en frases completas (nunca dentro de un bloque de código o de una fila de tabla) y las pasa por `to_speakable`.
- En una revisión de código, lo anterior al primer hallazgo no se lee.
- `stop` vacía las colas y para el altavoz (Ctrl+C).
- `fail`: si Piper o el altavoz fallan, se avisa una vez; la respuesta ya está en pantalla.

### `to_speakable`

El orden importa: quita código, tablas y URLs; aplica expresiones («km/h», «3/4») antes de que parezcan rutas; luego `normalizar.medidas` (solo `asia_2_x`), rutas, abreviaturas, palabras y, al final, `normalizar.siglas`.

### `WakeListener`

Un hilo con el micrófono abierto mientras se espera un mensaje. `Activations` exige varios tramos seguidos sobre el umbral y deja un tiempo muerto entre activaciones. Se pausa mientras Asia habla. Al oír la palabra suelta el micrófono y avisa al launcher.

### Z3 (reunión)

- Solo en modo silencioso: `/escucha` y luego Enter en una línea vacía.
- Lo oído va con la etiqueta `reunion`, envuelto con `como_dato`, sin acciones ni comandos; nunca contesta un «sí».
- A un proveedor externo sale solo si autorizas ese envío, y no se reenvía después en el historial.

## Cómo se conecta con lo demás

- Procedencia y envíos: [confidencial.md](confidencial.md).
- La vía («voz» o «texto») queda en la bitácora de [permisos.md](permisos.md).
- `/silencio` dispara además Z4: [ventanas_z4.md](ventanas_z4.md).

## Riesgos conocidos

| Riesgo | Detalle |
|---|---|
| Whisper se equivoca | Lo entendido entra como si lo hubieras escrito, también un «sí» a una confirmación. Se ve en pantalla |
| Hilo de la palabra de activación | `WakeListener.run` no atrapa errores: si el micrófono falla a mitad, el hilo terminaría y la palabra dejaría de oírse hasta volver a esperar un mensaje (leído en el código, sin probar) |
| Loopback colgado | Si la captura no se cierra a tiempo, no se abre otra hasta que muera |
| `normalizar` es heurístico | «º» se lee como grados solo con pistas (temperatura, ángulo, negativo, «bajo cero»); sin ellas, como ordinal. La cita bíblica exige el nombre del libro justo antes |
| RAM | Whisper y Piper ocupan unos 380 MB; `/sin voz` los libera |
| Sin oír | La normalización de 2.x no se ha escuchado con la voz real |

## Cómo se prueba

Con pytest, sin micrófono ni altavoz (motores, VAD y dispositivos se inyectan): `test_voice_*.py`, `test_voz_normalizar.py`, `test_correcciones_voz.py`, `test_stt_warm.py`, `test_wake.py`, `test_z3_reunion.py`, `test_x2_voz_manos.py`.

A mano, con hardware: `test/manual/check_voz.py`, `test/manual/check_wake.py` y `docs/planes/PRUEBAS_SEMANA.md` (filas 55 a 57).

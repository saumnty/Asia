# Resumen del maratón del sábado 12-dic-2026

El anterior: `RESUMEN_NOCHE_2026-12-11.md`. Sin push, nada instalado, `config/settings.json`, `defaults.json` y `memory/` sin tocar.
Modelos: Sonnet 5.5 hace todo el código y los documentos; Opus 5.5 solo las dos revisiones (abajo).
Todo lo 2.x va detrás de `asia_2_x` y con datos simulados.

## Fase A · Arreglos pendientes (hecha)

| # | Qué | Commit | Estado |
|---|---|---|---|
| 1 | Identidad femenina: el prompt de sistema dice «una asistente», «eres mujer» y pide el femenino; registrado como decisión 9 en `2_0_PLAN.md`; `test_identidad_femenina.py` (prompt fijo y cadenas fijas de Asia sin masculino) | `38f829e` | pytest; **instrucción al modelo, no garantía** (R4). No existen respuestas fijas de identidad en el código |
| 2a | Fila de tabla o de código larga (> 240) ya no se parte en el corte forzado de la voz: espera al salto de línea | `16c5d44` | pytest |
| 2b | Respuesta cortada por el tope de tokens a media frase (tras un corte forzado de 160) termina en «…» antes del aviso. Lo ya mostrado no se reescribe | `16c5d44` | pytest |
| 3 | `--timing` escribe `logs/voz_diagnostico.jsonl`: segundos de generación, troceo, síntesis y reproducción, hitos y conteos. **Sin texto** (ni el mensaje del error: solo la clase). Sin `--timing` no escribe nada | `b8e3f48` | pytest; el cuelgue de 5 min **sigue sin reproducirse** |
| 4 | `PRUEBAS_SEMANA.md`: R1–R6 ya estaban; añadidos cómo leer el diagnóstico en R3 y los 5 pasos si R2 vuelve a fallar | ver `git log` | doc |
| 5 | `launcher.py:961`: ya estaba resuelto el 8-dic (`getattr(brain, "settings")`, ver `RESUMEN_NOCHE_2026-12-08_4.md`). Hallazgos de `RESUMEN_VIERNES_11DIC.md`: ninguno es barato y seguro (ver abajo) | – | sin cambios |

**Punto 5, qué dejé sin arreglar y por qué.**
- `/skills`, lectura de auditoría de `ya_permitido` sin bitácora: arreglarlo arriesga dejar una pregunta pendiente en `engine.check` (permisos). Se queda.
- Z4: `place_below` ya reintenta el «no siempre encima»; si los dos intentos fallan, la ventana queda «siempre encima». No hay forma barata de restaurarla sin una API que no se ha medido. Se queda.

## Fase B · Seguridad de lo 2.x (sección 15) · hecha

| Ítem (2x_DISENO.md, 15.3) | Qué | Commit | Estado |
|---|---|---|---|
| 13.B | La huella de aprobación de un vigía cubre ahora topes de consultas/resultados/avisos, el horario (6–24), el canal y el motor: **subir un tope pide otro «sí»**. Un vigía ya aprobado antes de este commit pedirá aprobarse otra vez (hoy no hay ninguno real: SearXNG no está instalado) | `f0a5533` | pytest (8 casos) |
| 13.G | `buscador_searxng` solo acepta `localhost` o una IP literal de bucle local (127.x, ::1); no resuelve nombres ni acepta una IP de la LAN | `f0a5533` | pytest |
| 13.A (general) | Una prueba exige que toda ruta de `core/paths.py` bajo `data/` o `logs/` esté en `.gitignore` (no solo `data/avisos/`) | `f0a5533` | pytest; detecta una carpeta nueva sin ignorar |
| 13.D, 13.O | Verificado con prueba estática: Duet no abre enlaces ni archivos; la bitácora de Duet ya no llevaba contenido (pruebas existentes) | `f0a5533` | pytest |
| Topes de bytes/tiempo | Ya existían (el transporte corta a 10 s y 300 KB; 500 vistos; 25 s por búsqueda). No añadí nada | – | – |

**Lo que NO toqué (decisiones tuyas, con mi recomendación):**

| Ítem | Recomiendo |
|---|---|
| 13.B resto | meter también `searxng_url` y `searxng_engines` en la huella (hoy viven en `settings.json`, que no toco): hay que pasar el contexto al `Vigia`; lo haré cuando me digas |
| 13.C notificación | con correo, solo conteos en la notificación y el detalle en `/avisos ver` |
| 13.E | decir «esta búsqueda sale a motores web» al aprobar cada vigía |
| 13.H, 13.I | Gmail: primero el alcance de solo metadatos; el token en el almacén de credenciales de Windows (DPAPI), no en un archivo |
| 13.L | candado entre procesos con un archivo con el PID (necesita probarse con dos Asias) |
| 13.M | caducidad de la aprobación a los 90 días (número tuyo) |

## Fase C · `/imagen`, primera capa solo con Pillow · hecha

| Qué | Commit | Estado |
|---|---|---|
| `/imagen <archivo> aclarar \| contraste \| recortar \| enderezar \| ampliar [2\|3\|4]` detrás de `asia_2_x`; 48 pruebas con imágenes generadas por código | `a847ce2` | pytest |
| Copia PNG sin metadatos (EXIF, GPS, texto, perfil de color) en `data/imagenes/` (nuevo en `.gitignore`), creación exclusiva con `_2`…`_100`; no sigue enlaces; lee y escribe por el motor (fuera de la raíz pregunta; sin respuesta, no) | `a847ce2` | pytest |
| Tope 25 MB (se leen como mucho 25 MB + 1) y 40 MP de entrada y de salida, antes de decodificar; solo PNG/JPEG/WebP/BMP por los primeros bytes; varios cuadros → el primero | `a847ce2` | pytest |
| «enderezar» (±8°) y «recortar» no escriben nada si no ven algo claro | `a847ce2` | pytest con imágenes inclinadas generadas; **sin probar con fotos reales** |
| Bitácora `logs/imagen.jsonl` sin nombres ni rutas | `a847ce2` | pytest |

**Anotado, sin implementar (necesita tu «sí»):** quitar ruido (OpenCV), OCR, detección con modelo de visión, súper-resolución. Los topes son puntos de partida sin medir.
Revisión de Opus 5.5 de B y C: abajo.

## Fase D · Z5 texto en vivo · módulo simulado hecho

`core/voice/vivo.py` (21 pruebas, commit `42cecfe`): parciales por pausa o cada ~4 s, marcados «sin revisar» con el retraso dicho; sin audio en disco (prueba sobre `open`), sin texto en silencio ni alucinaciones, topes de tiempo/caracteres, una tecla corta, órdenes dichas en el audio solo se enseñan, solo con el flag y en `/silencio`.
**No está enganchado al launcher** (cargaría Whisper): necesita tu «sí» y medir el retraso con audio real. Diseño en 2x_DISENO.md, 12.A.

## Fase E · Dispositivos, capa 1 en simulado · hecha

`core/x2/dispositivos.py` (50 pruebas, commit `d9cc996`) con fixtures en `test/fixtures/dispositivos/`: parser de `arp -a` (es/en) y de mDNS grabado, tabla OUI de ejemplo (8 prefijos sin verificar), identidad MAC + nombre de instancia, autorizados en `%LOCALAPPDATA%\Asia\dispositivos\` (fuera del repo), `/dispositivos listar|autorizar|olvidar` con tu «sí» cada vez, MAC enmascarada en pantalla y ausente de la bitácora. Una prueba vigila que el módulo no importe socket, subprocess, zeroconf ni pychromecast. Diseño en 2x_DISENO.md, 14.A.

## Revisiones de Opus 5.5

| Revisión | Qué encontró | Qué se hizo | Commit |
|---|---|---|---|
| B y C | los ajustes podían **subir** topes y horario de Duet; el SearXNG local pasaba por el proxy del sistema; el motor negaba leer fotos de más de 1 MB; rutas comparadas con mayúsculas; `/imagen` giraba antes de mirar el tope, gastaba memoria de más y dejaba copias a medias | arreglado | `ffaba61` |
| D, E y permisos | la barrera de 1.0 no protegía la lista de dispositivos; un JSON muy anidado o con BOM la rompía; aceptaba IP fuera de las tres redes privadas; MAC repetida o nombres ambiguos contaban como autorizados; el texto en vivo medía los topes mal y podía transcribir después de parar | arreglado | `8b8d94b` |
| Diagnóstico de voz | nada | – | – |

Encontrado al cerrar (Sonnet 5.5): un «sí, siempre» o «sí en esta sesión» dejaba autorizar u olvidar aparatos sin volver a preguntar. Ahora pide tu «sí» cada vez (`7ce9959`, con prueba).

## Fase F · cierre

- `2_0_FALTA.md`, `PRUEBAS_SEMANA.md` (N1–N4), `HOJA_DE_RUTA.md`, `2x_DISENO.md` y `CONTEXTO.md` al día.
- `test/manual/check_2x_sabado.py`: 14 OK.
- Pytest completo sobre `7ce9959`: 

| Corrida | Resultado | Código de salida |
|---|---|---|
| sin flag | 7529 pasan, 2 saltadas, **2 errores** al cerrar dos pruebas de `test_sandbox.py` | rc=1 |
| `--asia-2-0` | 7529 pasan, 2 saltadas | rc=0 |

Los 2 errores son intermitentes y en código que no toqué: la prueba compara **todas** las carpetas `asia_sandbox_*` del temporal antes y después. Ese archivo solo, después, falló dos veces (6 y 5 errores) y pasó tres seguidas (23/23). Lo más probable es que otro proceso usara el sandbox a la vez; **no lo confirmé**. Si te vuelve a salir sin nada más abierto, es un fallo real de la prueba y conviene que mire solo su propia carpeta.

## Qué está probado de verdad y qué no

- **Probado con pytest y datos reales de la máquina:** nada nuevo se ha usado a mano todavía (ni con voz, ni con fotos tuyas, ni en tu red). Pendiente: N1–N4.
- **Solo simulado:** texto en vivo (audio generado, sin micrófono ni Whisper), dispositivos (salidas grabadas, sin red), Duet (avisos y correo).
- **No reproducido:** el cuelgue de 5 min de la voz. Solo hay diagnóstico (`--timing`).
- **Sin medir:** topes de `/imagen` en tu PC, retraso del texto en vivo, los 8 prefijos OUI de ejemplo.

## Incidentes de la noche

- La prueba de reproducción del revisor de Opus escribió un `config/permisos.json` (no existía) con una regla «siempre» para `dispositivos/escribir/tv`. Lo saqué de `config/` a la carpeta temporal de la sesión; no queda nada en `config/`. De ahí salió el arreglo del «sí, siempre».
- Intenté cerrar mis pytest colgados buscando por nombre y el modo automático lo negó, con razón; los cerré por número de proceso tras comprobar que eran míos.
- En la carpeta hay cambios de otro trabajo (nota de Shannon: `SHANNON_NOTA.md` y líneas en `CONTEXTO.md` y `HOJA_DE_RUTA.md`). No los incluí en mis commits.

## Decisiones tomadas
- Identidad: no inventé respuestas fijas nuevas; solo prompt y prueba.
- El diagnóstico de voz se escribe dos veces como mucho por respuesta (momento «turno» si la lectura sigue, y «lectura» al terminar).
- `/dispositivos autorizar|olvidar` nunca deja permiso guardado.
- No usé Haiku: las búsquedas fueron cortas y directas.

## Necesita tu sí
1. Pruebas a mano: R1 a R6 y N1 a N4 (`PRUEBAS_SEMANA.md`); V1c y V2a ❌ siguen bloqueando `b8-flag`.
2. `/imagen`: instalar OpenCV (quitar ruido), OCR, modelo de visión y súper-resolución.
3. Texto en vivo: engancharlo al launcher con Whisper y medir el retraso; 12.1, 12.5 y 12.6.
4. Dispositivos: descubrimiento real en tu red, Cast/TV/encender por red, instalar librerías, y 14.A, C, F, G y K.
5. Seguridad de Duet: resto de 13.B (`searxng_url` y motores en la huella), 13.C, 13.E, 13.H, 13.I, 13.L y 13.M (recomendaciones en la tabla de la fase B).
6. Push.

# Resumen del maratón del sábado 12-dic-2026

El anterior: `RESUMEN_NOCHE_2026-12-11.md`. Sin push, nada instalado, `config/settings.json`, `defaults.json` y `memory/` sin tocar.
Modelos: Sonnet 5.5 hace todo el código y los documentos; Opus 5.5 solo en las revisiones de las fases C y F (ver cada fase).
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
Revisión de Opus 5.5 de B y C: ver abajo.

## Fase D · Z5 texto en vivo · módulo simulado hecho

`core/voice/vivo.py` (21 pruebas, commit `42cecfe`): parciales por pausa o cada ~4 s, marcados «sin revisar» con el retraso dicho; sin audio en disco (prueba sobre `open`), sin texto en silencio ni alucinaciones, topes de tiempo/caracteres, una tecla corta, órdenes dichas en el audio solo se enseñan, solo con el flag y en `/silencio`.
**No está enganchado al launcher** (cargaría Whisper): necesita tu «sí» y medir el retraso con audio real. Diseño en 2x_DISENO.md, 12.A.

## Fase E · Dispositivos, capa 1 en simulado · hecha

`core/x2/dispositivos.py` (50 pruebas, commit `d9cc996`) con fixtures en `test/fixtures/dispositivos/`: parser de `arp -a` (es/en) y de mDNS grabado, tabla OUI de ejemplo (8 prefijos sin verificar), identidad MAC + nombre de instancia, autorizados en `%LOCALAPPDATA%\Asia\dispositivos\` (fuera del repo), `/dispositivos listar|autorizar|olvidar` con tu «sí» cada vez, MAC enmascarada en pantalla y ausente de la bitácora. Una prueba vigila que el módulo no importe socket, subprocess, zeroconf ni pychromecast. Diseño en 2x_DISENO.md, 14.A.

## Decisiones tomadas
- Identidad: no inventé respuestas fijas nuevas; solo prompt y prueba.
- El diagnóstico de voz se escribe dos veces como mucho por respuesta (momento «turno» si la lectura sigue, y «lectura» al terminar).

## Necesita tu sí
1. R1 a R6 (`PRUEBAS_SEMANA.md`); V1c y V2a ❌ siguen bloqueando `b8-flag`.
2. Push: tuyo.

# Arreglos de tus pruebas 2.1 · 29-dic-2026

Rama `arreglos-2-1` (desde `integracion-x2`), sin push; `main`, `settings.json` y `defaults.json` sin tocar; nada instalado
ni descargado. Ninguna prueba salió a la red, cargó modelos, usó el micrófono ni abrió ventanas: todo con dobles.

**pytest completo:** 10 505 pasan y 2 omitidas, salida 0, en modo normal y con `--asia-2-x`.

**Modelos:** punto 0, integración, arreglos de la revisión y documentos, Sonnet 5.6 (sesión principal); bloques 1 a 7,
subagentes Sonnet 5.6; revisión final, subagente Opus 5.6.

## Qué quedó

| Punto | Arreglo |
|---|---|
| 0 | Un argumento vacío en una herramienta es error. HOJA_DE_RUTA y 2x_DISENO ya tenían los tres temas. |
| 1 | `/subir` llega a OpenRouter; «[Usé: Claude Code]» solo si hubo envío; «0 USD» en `:free`; una confirmación por envío; Brave dice «clave no válida»; Gemini CLI «no disponible» con respaldo a AI Studio; BOM corregido (lo escribía `instalar_gemini_cli.ps1`). |
| 2 | La pregunta investiga con Wikipedia + Brave y no mezcla homónimos; el lector de hechos tolera más formas; el script de Claude falla con aviso de sesión; una errata ya no trae «Derecho de propiedad»; una sola carga de modelo a la vez y `[tiempos]` con etapas. |
| 3 | El crítico ya no se calla por frases corrientes ni repite la ronda 1; `/bots hablar` sigue la conversación; `/debate` sin `<solución>` y local antes que nube; toda creación pregunta; el resumen no inventa archivos. |
| 4 | Vuelve a preguntar si no contestas sí/no; no manda resultados de prueba viejos; la copia ya no pierde cambios por tres vías; rechaza `.env` antes de llamar a Claude. |
| 5 | El chat de la app usa tu modelo de chat y no se traga el segundo mensaje; al abrir una app dice si no pudo comprobar la ventana. |
| 6 | Ctrl+F8 y aviso si no llega; «se soltó la tecla»; femenino; `/voz` dice el micrófono; con otra ventana delante no imprime «No te oí»; ventana de 15 s y `/conversacion` sin «on»; avisos en voz; sin números repetidos. |
| 7 | `/laboratorio apk` dice Flutter y las `.so` (también `.aab` y paquetes partidos); el bóxer busca el nodo por tipo. |

## Ya estaba arreglado antes de este lote
`/animo` (borrar y sin «/»), parte de crear documentos y YAML, `/opciones`, «comfirmar» y `avisos.py` (commits del 23-dic
posteriores a tus pruebas de esa noche). Revisados en el código, sin cambios.

## No confirmado (puede volver a fallar)
- **L15:** el chat mudo no se reprodujo; se arregló la causa probable (modelo de código, lento).
- **R16:** no sé qué vía fue la tuya; la bitácora no guarda texto.
- **R24:** no quedó registrada la respuesta del modelo.
- **V06 y el hilo de V05:** causa probable, sin reproducir.
- **L30:** deducido del código, sin Ollama.
- **R03:** falta ver que la lista real ya no dé modelos que no conversan.
- **Ctrl+F8:** no pude comprobar que Windows Terminal lo entregue.

## Revisión Opus
Ningún envío ni gasto sin «sí». 13 fallos, arreglados con pruebas (`test/test_arreglos_revision_2_1.py`). Los dos graves:
con una charla de bot abierta, el bot se quedaba con «modo local» o «confirmar cambio»; y las preguntas «¿quién…?»
descartaban respuestas correctas. Anotado sin reproducir: la espera de turno entre modelos (hasta 120 s) quizá no se
interrumpa con Ctrl+C.

## Decisiones tomadas
- **R09:** si hay algo emocional no se envía nada (no contestaste; dejé la opción recomendada) y ajusté la fila.
- **«nube on» de un bot** sigue guardado entre sesiones; `critico` lo tiene desde el 27-dic (`/bots nube critico off`).
- Nombrar `.env`, claves, memoria, `data/` o `logs/` en modo código se rechaza, salvo «no toques…», «sin usar…» o «agrega … a .gitignore».
- Las pruebas escribían en `data\bots` real; ya van a una carpeta temporal. Las entradas del 29-dic siguen ahí.

## Qué repetir
Las filas con 🔁 en `PRUEBAS_2_1.md`.

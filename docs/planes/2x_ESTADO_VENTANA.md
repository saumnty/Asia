# 2.x · Estado y onda en `/ventana` (6-dic-2026)

Flag **`asia_2_x`** (nuevo, apagado por defecto; la clave no está en `defaults.json`: «falta» = apagado). Sin red, sin
instalar nada, sin tocar permisos.

1. **Qué.** La ventanita del modo silencioso (Z2) gana una línea arriba: `● Pensando…`, `● Lista` o
   `● Escuchando la reunión…  ▁▂▅▇▅▂▁` (la onda, los últimos 24 niveles de audio).
2. **Qué manda Asia.** Solo un evento `{"type":"estado","texto","onda"}`: el texto sale de una lista de 3 y la onda son
   bloques de barra. Nunca lo escrito, oído o respondido; la ventana solo dibuja si el texto es de su lista y la onda
   son bloques (lo demás se cambia por «Lista»), porque su proceso no importa `core/`.
3. **Cuándo.** `pensando` mientras atiende un mensaje de la ventana, `escuchando` durante la escucha de la reunión (Z3),
   `libre` al terminar y al abrirse.
4. **Onda real.** `VoiceSession.listen(on_level=…)` entrega cada tramo; `estado_ventana.nivel_de` saca su RMS contra
   0,1; el launcher manda la onda cada 0,12 s. Un error de la ventana desactiva el aviso, no corta la escucha.
5. **Flag.** `window.con_estado = flag_2x.activo(settings)` al abrir; sin él `CaptureWindow.estado` no hace nada y
   `listen_meeting` llama a `listen` como siempre.
6. **Límites.** En «pensando» no hay onda (no hay nivel que medir); la escala 0,1 es una suposición, sin ajustar con tu
   micrófono ni con el audio de la PC; la ventana real y su dibujo no se probaron (solo con fakes y la función de texto).
7. **Prueba a mano.** `"asia_2_x": true` en tu `settings.json`, `/silencio`, `/ventana`, escribir algo y `/escucha` con
   un video; la línea debe cambiar y la onda moverse. Luego quitar la clave.
8. **Vuelta atrás.** Quitar la clave: la ventana vuelve a ser la de siempre (sin la línea de estado vacía, que sigue
   ahí pero sin texto).
9. **Pruebas.** `test/test_estado_ventana.py` (19).
10. **No hace.** No cambia el motor de permisos, el aislamiento de la captura ni lo que se guarda.

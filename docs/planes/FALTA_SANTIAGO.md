# Falta de Santiago · maratón 2.x del 15-dic

Rama `2x-maraton` (sin push, sin etiquetas). Todo lo nuevo va detrás de `asia_2_x`.

## Instalar o activar (nada se instaló solo)

| Qué | Para qué | Estado |
|---|---|---|
| `zeroconf` | mDNS en `/dispositivos` (nombre de instancia: sin él no se puede autorizar un aparato) | no instalado; solo ARP |
| `openpyxl` 3.1.5 | escritor XLSX (`core/x2/escritores.py`) | instalado y fijado en requirements.txt |
| `python-docx` 1.2.0 | escritor DOCX | instalado y fijado en requirements.txt |
| clave de Gemini | nivel 2 de `/preguntar` y `/subir` | tú la pones; hoy el nivel 2 solo existe si pides `"proveedores_2x": {"externos": ["gemini"]}` |

## Activar a mano (settings.json; no lo toqué)

- Nivel 2: `"proveedores_2x": {"externos": ["gemini"], "nombres": ["Santy", "Saucedo"]}` (tu nombre de la memoria se tapa solo).
- Dispositivos reales: `"dispositivos_2x": {"real": true, "redes_casa": ["192.168.1.0/24"], "mdns": false}`.
- Híbrido del Knowledge Manager: `"conocimiento_2x": {"hibrido": true}`.
- Texto en vivo en la reunión: `"texto_en_vivo_2x": true` (con `/silencio` y la reunión activa).
- Pulsar-y-hablar: `/pulsar on` usa Ctrl+Espacio; cambia con `"tecla_hablar_2x": "ctrl+f8"` o `"F8"`.

## Pruebas a mano

1. `/preguntar` y `/subir` con una pregunta que mencione tu nombre: la vista previa debe decir «el usuario»; la respuesta, tu nombre.
2. `/m` con una tarea que falle: si repite la misma edición, corta al 2.º intento y divide.
3. `/debate` sin `criterios=`: orden seguridad, costo, simplicidad, reversibilidad.
4. `/pulsar on`, mantener Ctrl+Espacio con Asia delante; con otra ventana delante o con una confirmación pendiente no debe oír.
5. `/dispositivos listar` con `real: true`: te pregunta antes de ejecutar `arp -a`; solo salen aparatos de tus redes.
6. `/programar en 10 minutos: …` y comprobar que sale solo; en `/silencio` sale al salir.
7. `/imagen foto.png ruido`.
8. `/saber buscar …` con el híbrido encendido.

## Diagnóstico de `/pulsar` (16-dic)

`/voz`, luego `/pulsar prueba` (pide tu sí). Mantén Ctrl+Espacio, habla y suelta; repite en silencio. Cada pulsación imprime el
micrófono, su frecuencia, si la tecla se vio y en cuántos ms, cuántos ms grabó, el nivel máximo (dBFS) y por qué paró; no se
envía nada al asistente ni se guarda audio. `/pulsar prueba off` sale. Pásame esa salida tal cual.

## Volver a probar a mano (lote del 15-dic, noche)

1. `/voz`, `/pulsar on` (la pregunta ahora dice «¿Enciendo la tecla para hablar en esta sesión?»): mantén Ctrl+Espacio, habla, suelta.
   Debe transcribir; si no oye nada, ahora dice «(No te oí…)». Luego Enter en vacío: la voz con Enter debe seguir andando.
   Si falla, dime qué sale en pantalla (el error exacto) y si usas Windows Terminal o la terminal de VS Code.
2. `crea un Excel con 3 frutas y sus precios` y `crea un Word con una carta de aviso`: te pregunta «¿Creo …?», dices sí y el
   archivo queda en `data/documentos/`. Repite el pedido: no pisa, crea `_2`.
3. `/debate ¿cómo respaldo Asia?`: ningún abogado habla del continente; no debe salir `<solución>`.
4. `/programar en 1 minuto: probar` y quédate en el prompt: el aviso sale por encima y sigue en el historial tras Enter.
5. Cierra una sesión corta y mira el resumen de la siguiente: solo debe nombrar lo que hiciste (si el modelo inventa algo, queda
   el resumen simple «Sesión de N mensajes…»).

## Conocido y sin arreglar

- «Asia delante» ya compara el PID (Asia y la cadena de intérpretes y terminales que la lanzó) además de la ventana donde dijiste `/pulsar on`; en Windows Terminal sigue valiendo cualquier pestaña de esa ventana. Sin probar a mano.
- La alternancia A-B-A-B de la guardia de `/m` solo puede saltar con más de 3 intentos por paso (`reparaciones` ≥ 3).
- Nivel 3 (Claude Code) sigue por `/delegar`; `/preguntar` no lo conecta.

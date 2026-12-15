# Falta de Santiago · maratón 2.x del 15-dic

Rama `2x-maraton` (sin push, sin etiquetas). Todo lo nuevo va detrás de `asia_2_x`.

## Instalar o activar (nada se instaló solo)

| Qué | Para qué | Estado |
|---|---|---|
| `zeroconf` | mDNS en `/dispositivos` (nombre de instancia: sin él no se puede autorizar un aparato) | no instalado; solo ARP |
| `openpyxl` | escritor XLSX (`core/x2/escritores.py`) | no instalado; dice qué falta |
| `python-docx` | escritor DOCX | no instalado; dice qué falta |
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

## Conocido y sin arreglar

- «Asia delante» se guarda como la ventana activa al decir `/pulsar on`; en Windows Terminal vale la ventana de la terminal entera (cualquier pestaña). Mejor: comparar el PID de la ventana activa con el de Asia o su terminal.
- El hash de la bitácora del chat general (aprendizaje con Gemini) se calcula antes de tapar el nombre; en `/preguntar` y `/subir` sí coincide.
- La alternancia A-B-A-B de la guardia de `/m` solo puede saltar con más de 3 intentos por paso (`reparaciones` ≥ 3).
- Nivel 3 (Claude Code) sigue por `/delegar`; `/preguntar` no lo conecta.

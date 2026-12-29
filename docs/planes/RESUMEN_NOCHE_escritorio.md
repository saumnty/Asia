# Resumen de la noche (28-dic, rama `escritorio-app`, desde `lote-b1`)

La app de escritorio creció sobre el `/escritorio` que ya había (127.0.0.1:8765). Sin push, sin tocar `main`,
`config/settings.json` sin tocar, nada instalado ni descargado. Todo detrás de `asia_2_x`.

## Cómo verla
`Asia> /escritorio` y `sí`: abre una ventana propia (modo app de Edge; si no está, Chrome; si no, tu navegador).

## Qué es real y qué es de ejemplo
| Parte | Estado |
|---|---|
| Chat (solo responde), estado de la voz, avisos en vivo, forma orbe/bóxer, «menos movimiento» | Real |
| Agenda y avisos, Permisos, Modo código, Memoria, Modelos y gasto, Dispositivos, «De Asia» en Ajustes | «Datos de ejemplo»: los botones cambian una copia en memoria que se pierde al apagar el servicio |
| Bóxer | Sigue siendo el marcador: falta el modelo (`escritorio_web/LEEME.txt`) |

## Qué falta para conectarla
Cada pantalla se conecta en `core/x2/panel.py`: se registra en `REALES` la función que da sus datos (la interfaz no
cambia y la etiqueta desaparece sola) y se escriben sus acciones reales.

| Pantalla | De dónde saldrían los datos | Antes de dejar que cambie algo |
|---|---|---|
| Agenda y avisos | pendientes y programados; `core/x2/avisos.py` | agregar y marcar por las mismas funciones que la terminal |
| Permisos | `core/permissions/engine.py` (reglas y bitácora) | cambiar permisos desde la app es lo más delicado: mejor solo lectura |
| Modo código | `core/x2/modo_codigo.py` (sesión, diff) | aprobar escribe archivos: necesita tu «sí» y gasta llamadas de Claude |
| Memoria | `memory/memory_manager.py` | «olvidar» no se deshace: confirmación y respaldo |
| Modelos y gasto | ajustes de modelo, contador de Claude, tope de Brave | cambiar de modelo o tope escribe tu `settings.json` |
| Dispositivos | `core/x2/emparejar.py` y `core/x2/dispositivos.py` | hoy revocar es solo en la terminal |
| Ajustes | `config/settings_manager.py` | lista corta de claves permitidas |

Y para todas:
- Hoy el veto del motor trata cada `POST /panel` como **lectura**. Antes de conectar uno que cambie algo hay que darle su
  nivel y una forma de pedirte el «sí» desde la app (hoy no existe: por la red no llega ningún «sí»).
- `/panel` solo contesta a este equipo, aunque actives la red local.
- El chat sigue sin herramientas (no ejecuta órdenes).

## Pruebas
| Qué | Resultado |
|---|---|
| Pruebas nuevas | `test_x2_panel.py`, `test_x2_ventana_app.py` |
| pytest completo con `--asia-2-x` | 10060 passed, 2 skipped, rc=0 (1 h 46 min) |
| pytest completo sin la bandera | 10060 passed, 2 skipped, rc=0 (1 h 46 min) |
| En Edge sin ventana (servicio temporal, red externa bloqueada) | las 8 pantallas, chat, aprobar, olvidar, HTML como texto, ancho angosto y emparejado |

No probé la ventana real de `/escritorio` en tu sesión ni el chat con tu modelo local.

## Partes y modelos
| Parte | Modelo |
|---|---|
| Diseño, lógica, interfaz, pruebas, arreglos y docs | Sonnet 5.6 |
| Revisión final (subagente, solo lectura) | Opus 5.6 |

Dos avisos de `CLAUDE.md`: el alias «opus» ya es Opus 5.6 (tu tope dice 5.5) y la sesión corrió en Sonnet 5.6 (tu base
dice 5.5). Si quieres esos topes, ajusta `CLAUDE.md` o fija el modelo con `/model`.

## Decisiones tomadas
- La rama sale de `lote-b1` (donde estabas), no de `main`.
- Lo que ya estaba conectado sigue real; no conecté datos nuevos (memoria y permisos no salen por HTTP todavía).
- «Fondo negro»: menú en negro puro y el resto en `#0F0F0F`, el de `IDENTIDAD_VISUAL.md`.
- Sin archivos de imagen: el icono de la ventana se dibuja en la propia app.
- La pregunta pasó de «¿Abro la app de Asia en tu navegador…?» a «¿Abro la app de Asia…?».
- `escritorio_ventana.py` (pywebview) sigue ahí, sin usarse desde `/escritorio`.

## Revisión Opus
Sin hallazgos altos. 13 entre medios y bajos, atendidos: bloqueo del emparejado al navegar sin token, un lugar de
dispositivo gastado por cada `/escritorio` (tope 20), un carácter suelto que rompía una pantalla, acciones de ejemplo
que parecían reales, lo tecleado que se borraba y la reconexión. Queda como aviso (arriba) el nivel de permiso de `POST /panel`.

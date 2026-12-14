# Resumen del maratón nocturno del lunes 14-dic-2026

Rama `2x-trabajo` (desde `main`, 7255758). Sin push, sin fusiones ni etiquetas; `b8-flag` sin tocar. Nada instalado,
sin red real, sin puertos, sin Whisper ni micrófono. `config/settings.json`, `defaults.json` y `memory/` sin tocar.
El anterior: `RESUMEN_NOCHE_2026-12-12_2.md`.

Todo lo nuevo de 2.x está detrás de `asia_2_x` (apagado) y es **simulado, sin probar por Santiago**.

## Cierre previo a 2.0 (14-dic, después del maratón)

| Punto | Qué quedó | Commit |
|---|---|---|
| 1 | `check_primer_audio`: `review_file` 35 s, `/buscar` 45 s; texto, `VELOCIDAD_2_0.md` y hoja de ruta | `88dcdda` |
| 2 | `main`: batería B8 (`f4453ee`) y `config/settings.json` ya no se lee ni se muestra, con sus variantes de ruta. `b8-flag` rebasada sin conflictos | `5eb51e6` |
| 3 | Revisión Opus de los bloques 8 y 9 y sus arreglos | `72d99a2` |
| 4 | La prueba que llamaba al Ollama real usa un doble; `conftest` hace fallar la red real sin `@pytest.mark.red_real` | `4471b2d` |

pytest completo, `rc=0` en los cuatro: `main` 7780 y `2x-trabajo` 7924 pasan (2 omitidas), sin flag y con `--asia-2-0`.
Después se pasó la guarda a `main` (`59f7eda`): `main` 7785 pasan sin flag y con `--asia-2-0`; `b8-flag` rebasada
sin conflictos, 7785 pasan (`rc=0`).

Opus encontró y quedó arreglado: los escritores leían un archivo protegido antes de negarlo (salía su sha256); lo oído
en conversación seguida podía disparar acciones; la tecla de hablar contaba aunque Asia no estuviera delante y no miraba
si había algo por confirmar; nombres reservados de Windows, enlaces en el Markdown y una carrera al crear.

Queda así: en conversación seguida, la charla puede ir al proveedor externo si tu enrutado lo usa; si tu terminal está
dentro de VS Code, el editor cuenta como ventana de Asia; la guarda de red no ve lo que abran los procesos hijos.

## Bloques

| # | Qué quedó | Commit |
|---|---|---|
| 1 | `check_*` en UTF-8; `check_m_agente` sin terminal sale con rc=3; `bateria.ps1` con tope por paso (TIMEOUT) y renombra la salida anterior | `31e3cc7` |
| 2 | Solo medición: `VELOCIDAD_2_0.md`. Recomienda subir `review_file` 25→35 s y `/buscar` 32→45 s. No cambié límites ni código | `93fe430` |
| 3 | `/preguntar` y `/subir`: niveles local → Gemini → Claude Code, con tu sí | `34d4bd2` |
| 4 | `/debate` con tus criterios (solo modelo local) | `2952407` |
| 5 | `/maestro`: correcciones en `data/maestro/`, solo se usan las aprobadas | `19f8afb` |
| 6 | `/transmitir`, `/tv`, `/despertar` con transporte falso | `7531570` |
| 7 | `/animo`: emociones, registro sin frases, tono (sin conectar al chat) | `c17899a` |
| 8 | Escritores de Markdown y YAML; codificación en texto | `742d888` |
| 9 | `/conversacion` y `/pulsar` en el launcher; `vivo.enganche()` sin Whisper | `d99aa5a` |
| 10 | Revisión Opus de 3 a 7 y sus arreglos | `313c3d9`, `c1590cd` |

## Wikipedia 11/12
Falta `Monte_Everest` («montaña más alta del mundo»): tres búsquedas casi iguales cuentan triple en la fusión y lo dejan
6.º. Quitar las repetidas lo pondría 1.º (calculado, no aplicado). Detalle en `VELOCIDAD_2_0.md`.

## Lo que encontró Opus y arreglé
- Direcciones locales que pasaban el filtro de `/transmitir`; la pregunta por voz no decía qué se enviaba.
- El filtro de lo delicado dejaba pasar frases comunes («me puse triste», «mi PIN es…»).
- El registro de ánimo se podía leer con las herramientas de 1.0.
- Niveles: se enviaba más de lo que mostraba la vista previa; con una regla permisiva podía salir sin preguntar.
- Maestro aceptaba uno externo sin preguntar; un problema delicado en `/debate` podía salir del modelo local.

Los bloques 8 y 9 se revisaron en el cierre (arriba).

## Necesita tu sí
1. **Conversación seguida:** solo conversa, lee, busca en local y abre apps; escribir, borrar, ejecutar o cambiar de
   modo pide «Oye Asia» o Enter. Dime si la quieres distinta.
2. **Criterios del juez de `/debate`:** pon los tuyos en `debate_2x.criterios`; hoy usa los de por defecto.
3. **Tecla de pulsar-y-hablar:** `"tecla_hablar_2x": "F8"` (o la que quieras) en tu `settings.json`.
4. **Texto ante una señal de riesgo** en el afecto: la respuesta es decisión tuya.
5. Clientes reales de nivel 2, maestro y aparatos: ninguno conectado; cada uno pide su sí.

## Necesita tu prueba
- Los comandos nuevos con `"asia_2_x": true`: `/preguntar`, `/debate`, `/maestro`, `/animo`, `/transmitir`, `/tv`,
  `/despertar`.
- Voz con micrófono y teclado: `/voz`, `/conversacion on`, `/pulsar on`.
- La batería `scripts\b8\bateria.ps1`; `check_m_agente` sale rc=3 dentro de ella y hay que correrlo aparte.

## Decisiones tomadas
- Archivos escritos sin `[IO.File]::WriteAllText`, pero en UTF-8 sin BOM (comprobado).
- `bateria.ps1`: 40 min por check y 90 para pytest; la salida se escribe al terminar cada paso.
- Nivel 2: 100 llamadas al mes por defecto; lo que pasa de 1500 caracteres no se envía.
- `PyYAML==6.0.3` añadido a `requirements.txt` (ya estaba instalado con chromadb).
- Conversación seguida: no escucha si queda un cambio o una ejecución por confirmar, aunque sea antigua.
- El tono del afecto no está conectado al chat.

## Sin resolver
- Las cifras que citaste (29,6 s, 41 s, 26,7 s) no las encontré en los logs; los del 13-dic dan 24,4, 32,5 y 29,4 s.
- El filtro de lo delicado son reglas: puede fallar. Por eso la vista previa pide revisar antes de enviar.

## Modelos
Sonnet 5.5: diseño, código, pruebas y documentos (en el cierre, los puntos 1, 2, 4 y los arreglos del 3).
Opus 5.5: revisiones de seguridad (en el cierre, la de los bloques 8 y 9).

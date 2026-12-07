# Resumen de la noche · 7 al 8-dic-2026

Para ti, por la mañana. La noche anterior: `RESUMEN_NOCHE_2026-12-07.md`. Reglas: sin push, sin instalar ni descargar, sin tocar `config/` ni `data/voices`, ningún flag encendido, sin tags, ramas b8 ni `scripts/b8`, ningún bloque «Terminado».

## Commits de la noche

| Commit | Punto | Qué cambió | Qué probar a mano |
|---|---|---|---|
| `96d51cb` | 1b | core/x2/git_real.py (nuevo); un tope deja la revisión «incompleta»; sin LICENSE ya no queda a medias. El resumen anterior pasa a RESUMEN_NOCHE_2026-12-07.md | pytest test_x2_git_real test_x2_vigia (38). Sin /vigia todavía |
| `a35ecb4` | 1c | core/x2/proxy_obscura.py (nuevo): solo el sitio autorizado, GET/HEAD o túnel 443, topes. No obliga al binario: sigue sin conectarse | pytest test_x2_proxy_obscura test_x2_obscura. Con el binario real: comprobar que no puede saltarse el proxy |
| `c92e27a` | 1a | Diagnóstico: no es regresión del código; propuesta sin aplicar | Decidir si aceptas 10/12 |
| `e41206d` | 1d | Ya hecho en 9571850 con su prueba (test_estado_ventana); no hay cambio | Nada |
| `4b455ef` | 2a | core/x2/cableado.py; sin proveedores_2x.externos no cambia nada; /m no se engancha porque su regla es no sacar código | Con asia_2_0, asia_2_x, proveedores_2x y GEMINI_API_KEY: /aprender con Ollama apagado debe preguntar antes de enviar |
| `f2b8084` | 2b | /reunion con asia_2_x. Es a petición: la detección automática no se hizo (habría que preguntar permiso sin que lo pidas) | Con asia_2_x, abrir Zoom/Meet, /reunion y contestar sí: propone y no activa |
| `8f18cea` | 2c | /auditar con asia_2_x; fuera de tus carpetas pregunta; .env y claves quedan sin abrir y el estado pasa a «desconocido» | Con asia_2_x: /auditar sobre un repo de juguete; comprobar el informe y que pregunta fuera de la carpeta |
| `dd0db2a` | 3 | Guion de 15 pasos con lo que debe salir | Seguir el guion |
| `1c12cae` | rev-Opus | 9 hallazgos tratados; el del SNI en el túnel solo se documenta | pytest test_x2_* y test_ayuda_2x (208) |
| `9a5fdc2` | 4-docs | Estado, pendientes y hoja de ruta | Leer el Estado de CONTEXTO.md |

## Qué quedó
- Bloque 1: tope de bytes y tiempo en el git del vigía; proxy para Obscura (sin conectar); `getattr` de launcher ya estaba hecho.
- Bloque 2: proveedores, `/reunion` y `/auditar` cableados detrás de `asia_2_x`.
- Bloque 3: guion al final de `PRUEBAS_SEMANA.md`, sin ejecutar.
- Bloque 4: CONTEXTO y hoja de ruta al día; revisión de Opus con 9 hallazgos (ninguno alto), tratados.
- Pytest completo: 6858 pasan, 2 saltadas, código 0, sin flag y con `--asia-2-0`.

## Qué falló o queda abierto
- `check_rag --wikipedia 0`: 10/12 idéntico en 3 corridas (fallan «capital de Australia» y «montaña más alta»). No es el código; causa probable, sin probar: Ollama 0.40.14 → 0.40.21. `scripts/b8/bateria.ps1` sigue pidiendo 11/12.
- Obscura: no se comprobó que el binario respete el proxy; dentro del túnel 443 no se puede mirar el SNI.
- `/reunion` solo a petición, sin detección automática.
- Sin cablear: skills, Obscura, reversa, mcp_politica, comando del vigía y busqueda_web.
- La tarifa de Gemini del tope de 5 USD es una estimación sin verificar.
- `check_m_agente` sigue necesitando tu terminal.
- `B8_ORDEN.md` A1 espera que «abre el bloc de notas» pregunte, pero un nombre exacto de app abre sin preguntar; el guion nuevo usa un nombre mal escrito.

## Qué necesita tu «sí»
1. Aceptar 10/12 en `check_rag --wikipedia 0`.
2. Activar `proveedores_2x` con `GEMINI_API_KEY` (y confirmar la tarifa).
3. Descargar el binario de Obscura.
4. Encender `asia_2_x`.
5. La tabla de decisiones de `2x_DISENO.md`.

## Pruebas manuales que te tocan
- El guion de `PRUEBAS_SEMANA.md` (B2 con el flag y las tres mejoras 2.x).
- `B8_ORDEN.md`.

## Decisiones tomadas
- El proveedor externo es opcional y el local va primero; `/m` no se engancha (el código no sale del equipo).
- `/auditar` nunca abre `.env` ni claves.
- El resumen anterior se archivó como `RESUMEN_NOCHE_2026-12-07.md`.

## Modelos
Sonnet 5.5: código, pruebas y documentos. Opus 5.5: una revisión final de solo lectura. Haiku: no se usó.

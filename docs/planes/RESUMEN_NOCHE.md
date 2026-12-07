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

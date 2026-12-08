# Resumen del maratón (8-dic, segundo)

El anterior está en `RESUMEN_NOCHE_2026-12-08_2.md`. Sin push, sin instalar ni descargar, ningún flag encendido.

## Pytest

| Corrida (en `7631793`) | Resultado |
|---|---|
| Completo sin flag | 7040 passed, 2 skipped, rc=0 |
| Completo con `--asia-2-0` | 7040 passed, 2 skipped, rc=0 |

Después solo cambiaron documentos y la prueba de la Parte 4 (dirigidas).

## Qué quedó

| Punto | Estado |
|---|---|
| 1 | `pypdf==7.0.1` y `pillow==13.0.0` en requirements; prueba de imports de terceros, con 10 excepciones con motivo |
| 2 | Cuaderno: `brain.md`, `permisos.md` ampliado, `escritura_segura.md`, `confidencial.md`, índice con mapa |
| 3 | Parte 4 de `PRUEBAS_SEMANA.md` para pegar (filas 16 a 51), con prueba de comandos y JSON |
| 4 | `test/test_huecos_core.py` |
| 5 | Revisión de Opus: 6 hallazgos |
| 6a | `/cli aprobar\|correr` y `/skills ver\|correr` (`asia_2_x`); sin sandbox real no ejecutan nada |
| 6b | `core/x2/servidor.py`: 127.0.0.1 y token; sin comando; nunca abrió un puerto |
| 6c | Z5 y X en `2x_DISENO.md`, secciones 8 y 9 |

## Revisión de Opus

| Hallazgo | Qué se hizo |
|---|---|
| Grave: con Python 3.11 una unión (junction) dentro de una skill o CLI no se detectaba; se aprobaba código sin auditar | Arreglado, con prueba. Si ya aprobaste alguna skill, revisa que no tenga uniones (ahora ya no pasaría) |
| JSON muy anidado tumbaba la petición de O1 | Arreglado |
| `/skills correr` aceptaba un sandbox con red | Arreglado |
| El runner recibe la carpeta viva tras comprobar el hash | Anotado como requisito del sandbox (`2x_DISENO.md`, 9) |
| Otro programa local puede dejar O1 ocupado | Anotado en el módulo; resolver antes de darle comando |
| En Windows `0600` no protege el token de otras cuentas | Igual |

## Sin verificar

- Nada probado a mano. Los «Debe salir» de la Parte 4 los contrastó Opus en parte (no todas las filas) y las filas 45 a 51 no.
- El cuaderno explica el camino principal de cada función, no cada línea.
- Los diseños de Z5 y X: nada medido; pesos y licencias sin comprobar.

## Pruebas flojas que quedan (huecos no cubiertos)

Sin prueba directa o casi: `core/actions/review.py` (los handlers), `core/actions/hide.py` (por nombre; se prueba vía Z4),
`core/actions/code.py` (handlers sueltos), `core/voice/pronunciation.py`, `core/maraton/_guardia.py` (corre en un
subproceso) y `core/rag/*` (muchas funciones internas solo por la búsqueda completa). Es lectura por nombres, no cobertura
medida (no hay `coverage` instalado).

## Efectos secundarios

La revisión de Opus añadió 3 líneas a `logs/permisos.jsonl` real (ignorado por git).

## Decisiones tomadas

- `numpy`, `httpx`, `onnxruntime`, `scipy`, `av` (llegan con otras) y los opcionales no se añadieron a requirements.
- `/cli` es lo mínimo: aprobar por hash y correr en sandbox; no genera ni instala CLIs.
- O1 sin comando y apagado en modo `local`.
- En la Parte 4 el vigía usa la copia de ARTEX (la más pequeña).

## Necesita tu decisión

1. ¿Fijar también `numpy`, `httpx` y `defusedxml` en requirements? Recomendado: no.
2. X: ¿activar WSL2 e instalar Docker o Podman? Sin eso `/cli`, `/skills correr` y `/reversa` no ejecutan nada. Recomendado: todavía no.
3. Z5: probar Z3 con audio real antes de nada.
4. Lo que ya estaba abierto en `DECISIONES_PENDIENTES.md` (A3, A6, A7, A8, B, C1, C2).

## Modelos

Sonnet 5.5: todo el código, las pruebas y los documentos. Opus 5.5: una revisión de solo lectura.

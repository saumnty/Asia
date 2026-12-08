# Resumen de la noche, 8-dic

El resumen anterior está en `RESUMEN_NOCHE_2026-12-08.md`. Sin push. Los flags `asia_2_0`, `asia_2_x` y `aprendizaje.activo` siguen como estaban.

## Pytest

| Corrida | Resultado |
|---|---|
| Completo sin flag | 6935 passed, 2 skipped, rc=0 |
| Completo con `--asia-2-0` | 6935 passed, 2 skipped, rc=0 |
| Dirigidas tras los arreglos de la revisión final | 386 passed, rc=0 |

El completo arrancó en `67b14fe`, antes de los dos commits de la revisión final (`344313d`, `f9cc8ab`). A esos los cubren las dirigidas.

## Qué quedó

| Punto | Estado |
|---|---|
| 1 | Cableados con `asia_2_x`: proveedores, `/skills`, `/mcp autorizar\|politica`, `/vigia`, `/buscar --web`, `/reversa`; golden con y sin flag. Revisión de seguridad: 7 hallazgos, arreglados (`a08bc9b`) |
| A | `ezdxf` y skill piloto de planos: auditar, aprobar, correr aislada y leer el DXF |
| B | Híbrido BM25 + `nomic-embed-text` (ya estaba instalado). Queda **apagado**: top 5 de 4/14 a 6/14, pero primeros de 4/14 a 3/14 |
| C | Obscura descargado y probado solo en 127.0.0.1. Queda **sin conectar** |
| D | `check_aprender` real (Hermite): nacimiento 24-dic-1822 con cita; 4 de los 5 hechos respaldados no responden la pregunta |
| E | `pip-audit`: 22 de 223 paquetes con avisos (`AUDITORIA_DEPS_8DIC.md`). Nada actualizado |
| 2a, 2b | «borra el archivo X» dice que no borra; no se proponen cambios vacíos |
| 2c, 2e | Ya estaban hechos; en 2c se añadió una prueba |
| 2d | Primera `/buscar` en frío de ~22 s a ~18 s (`BUSCAR_FRIO_8DIC.md`) |
| 3 | `/modelos recomendar` |
| 4 | Wikipedia 0: de 10/12 a 12/12 (3 corridas), en la rama `experimento/palabras-clave`, **sin fusionar** (`EXPERIMENTO_PALABRAS_CLAVE.md`) |
| 5 | `PRUEBAS_SEMANA.md` Parte 4, `DECISIONES_PENDIENTES.md`, contexto y hoja de ruta |
| 6 | `docs/cuaderno/`: permisos, delegado, `/m` e índice (borrador) |
| Cierre | Revisión final sin huecos de seguridad, permisos ni privacidad; hallazgos tratados abajo |

## Qué falló o quedó sin hacer

- Los 78 s de la primera `/buscar` no se reprodujeron.
- Híbrido: la primera `/saber` con él encendido calcula todos los embeddings sin avisar y bloquea. Sin arreglar (está apagado).
- Obscura: no se pudo demostrar que no salga por DNS o UDP; en modo `mcp` ignora `--obey-robots`.
- Sin sandbox real para `/reversa` (solo dice qué correría).
- El cuaderno explica las funciones clave paso a paso, no cada línea.
- Nada probado a mano: el guion está en `PRUEBAS_SEMANA.md` Parte 4.

## Sin permiso, no hecho

Obscura contra internet, ARTEX, Ghidra/Frida/Java, Docker/WSL2, claves o cuentas, nada de administrador, actualizar dependencias, fusionar el experimento.

## Instalado (detalle en `INSTALADO_8DIC.md`)

| Qué | Dónde | Desinstalar |
|---|---|---|
| ezdxf 1.4.5 y fonttools 4.69.1 (dependencia obligatoria) | `C:\Asia\.venv` | `.venv\Scripts\python.exe -m pip uninstall ezdxf fonttools` |
| Obscura v0.2.8 (~151 MB) | `C:\asia_instalados\obscura\` | borrar la carpeta |

## Necesita tu «sí»

Todo en `DECISIONES_PENDIENTES.md`. Lo más inmediato: A1 (fusionar el experimento), A4–A6 (actualizar dependencias) y B1–B5 (encender piezas de 2.x).

## Decisiones tomadas

- 2a y 2b se aplican también con el flag apagado: son arreglos de 1.x que pediste.
- Los proveedores se enganchan solo en el launcher interactivo, nunca en `/m`.
- `/mcp` autoriza de forma explícita y siempre pregunta.
- `/vigia` usa git real solo si lo pides (`vigia.git_real`).
- La búsqueda web se escribe `/buscar --web`; Brave queda fuera.
- `/reversa` exige que exista el documento de permiso.
- Los almacenes de confianza (lo aprobado) quedan protegidos contra escritura.
- Híbrido apagado tras `conocimiento_2x.hibrido`.
- La precarga por texto solo actúa con `asia_2_x`.
- El informe del experimento está en `main`; el código, solo en la rama.

## Modelos usados

- Sonnet 5.5: código, pruebas, mediciones y documentos.
- Opus 5.5: dos revisiones de solo lectura (seguridad tras el bloque 1 y final).
- Haiku: no se usó.

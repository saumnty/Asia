# Resumen de la noche (17-dic, rama `cifrado`)

Sin push. `config/settings.json` sin tocar. Todo tras `asia_2_x`.

## Punto 0: base (0f9cc2a, proveedores-claude), `ollama ps` vacío
| Corrida | Resultado |
|---|---|
| con `--asia-2-x` | 8440 passed, 3 skipped, rc=0 (59 min) |
| sin la bandera | 8440 passed, 3 skipped, rc=0 (56 min) |

Los últimos commits de proveedores-claude (7514bf4..0f9cc2a) pasan completos.

## Rama `cifrado` (final)
| Corrida | Resultado |
|---|---|
| con `--asia-2-x` | 8756 passed, 2 skipped, 1 failed (rc=1) |
| sin la bandera | 8756 passed, 2 skipped, 1 failed (rc=1) |

El fallo era `test_permisos_matriz::test_la_matriz_cubre_todo`: esperaba 12 etiquetas y ahora hay 13 (`cifrado`). Corregido a 13 en un commit aparte; el test pasa solo. Las demás 8756 pasan.

## Partes y modelos
| Parte | Modelo |
|---|---|
| Implementación (cifrado, permisos, llavero, comandos, sugerir, docs) y pruebas | Sonnet 5.5 |
| Revisión de seguridad (2 altas, 6 medias, 5 bajas) | Opus 5.5 (solo lectura) |
| Arreglos de la revisión | Sonnet 5.5 |

## Decisiones tomadas
- Las frases «encripta/cifra/desencripta/descifra <ruta>» se tratan en `cableado.comando` (tras la bandera), no en intents fijos.
- La contraseña se pide oculta; sin terminal, se rechaza. Mínimo 8 caracteres.
- Carpetas → `.zip.asiacif` en memoria; nunca se extraen ni se borran.
- Borrar el original solo se ofrece para archivos, con un «sí» aparte y de una sola vez; no entra en /deshacer.
- `/cifra marcar` no se implementó.
- `/cifra sugerir` usa su propio recorrido (la exclusión de la Biblioteca ocultaría `.env`/settings).
- Se puede cifrar un archivo con nombre de secreto (`.env`); descifrarlo queda denegado.
- El llavero mantiene la maestra en memoria 10 min.
- `cryptography` 50.0.0 (Apache-2.0 o BSD-3) ya estaba instalada; solo se fijó en requirements.

## Pendiente (BAJAS sin arreglar)
- `menciona_confidencial` no detecta rutas con espacios sin comillas en algunos casos.
- El `.bak` del llavero conserva etiquetas olvidadas (misma maestra).
- Sin prueba automática del marcado de adjuntos en `launcher.py`.

## Para Santiago
- Correr PRUEBAS_SEMANA «Cifrado» C1–C12 y anotar la contraseña maestra en papel.
- Sugerencia: `/compact` antes del siguiente prompt.

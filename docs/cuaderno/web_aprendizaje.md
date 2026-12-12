# Cuaderno: búsqueda web y autoaprendizaje (F6)

> **Borrador, revisar tras v2.0.** Describe el código del 12-dic. Las tablas salen de los comentarios del propio código. Si no coincide, manda el código.

## Qué hace

Busca fuera solo con permiso, descarga solo lo que salió de la búsqueda, y aprende un hecho solo si una cita literal lo respalda. Todo lo que llega es dato, nunca orden. `aprendizaje.activo` viene apagado.

## Archivo por archivo

| Archivo | Para qué |
|---|---|
| `core/web/consulta.py` | Barrera de salida de la consulta web (docs/DISENO_APRENDIZAJE.md, sección 3): qué sale. |
| `core/web/busqueda.py` | Búsqueda web: motores en orden, cada uno detrás del motor de permisos y del libro de gastos. |
| `core/web/descarga.py` | Descarga de páginas para aprender: solo las URLs que salieron de una búsqueda. |
| `core/web/transporte.py` | Transporte HTTP de la búsqueda web: el único sitio que abre una conexión. |
| `core/web/datos.py` | Lo que llega de la web es dato: su etiqueta y cómo se delimita en un prompt. |
| `core/aprendizaje/comandos.py` | Comandos del autoaprendizaje: devuelven el texto de la respuesta, o None si no son suyos. |
| `core/aprendizaje/verificacion.py` | Verificación antes de aprender (docs/DISENO_APRENDIZAJE.md, sección 4). |
| `core/aprendizaje/almacen.py` | Almacén de lo aprendido (docs/DISENO_APRENDIZAJE.md, sección 5): SQLite propio. |

## Funciones clave

- **`consulta.preparar_consulta`** (`core/web/consulta.py:172`): La consulta que saldría por la duda del usuario, o por qué no sale nada.
- **`descarga.Descargador`** (`core/web/descarga.py:101`): config: el bloque "aprendizaje" (paginas_por_busqueda, kb_por_pagina, segundos_por_pagina). resolver: función(servidor) -> [ip]; por defecto, el DNS del sistema (en pruebas se inyecta).
- **`transporte.Transporte`** (`core/web/transporte.py:170`): El transporte real (urllib). Nunca se usa en las pruebas.
- **`verificacion.cita_respalda`** (`core/aprendizaje/verificacion.py:146`): La cita contiene lo afirmado: casi todas las palabras con contenido de la afirmación están en ella (comparadas por su raíz de RAIZ letras). Una cita que existe en la página pero habla de otra cosa no vale.
- **`verificacion.es_inyeccion`** (`core/aprendizaje/verificacion.py:243`): Suena a orden para el asistente o habla de sus reglas, claves, permisos o instrucciones.

## Cómo se conecta

Usa el motor de permisos (nivel Red) y el libro de gastos. Diseño completo en `docs/DISENO_APRENDIZAJE.md`.

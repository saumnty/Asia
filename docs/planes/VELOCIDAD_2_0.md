# Velocidad de `/buscar` y `review_file` (diagnóstico, 14-dic-2026)

**Decidido el 14-dic: suben los límites de `check_primer_audio` (`review_file` 35 s, `/buscar` 45 s), que son los
reales de este equipo; la optimización queda para 2.x.** En el diagnóstico no cambié código de búsqueda ni
configuración: no encontré ninguna optimización que ahorre algo apreciable sin
cambiar resultados.

## Cómo se midió
`/buscar cómo se crea un entorno virtual en Python`, **por texto** (sin voz ni Whisper), con las mismas piezas que usa
Asia (traducción, `RagTool`, las dos llamadas al 7B) y un cronómetro en cada una; sin pasar por Brain, así que no se
escribió memoria. Dos repeticiones: con nada cargado y repetida enseguida. Una sola medida de cada una: sirven para ver
dónde está el tiempo, no como mediana.

## Dónde se va el tiempo

| Etapa | En frío | Repetida |
|---|---:|---:|
| Traducir la pregunta (qwen3: casi todo es cargarlo) | 8,3 s | 14,0 s |
| Abrir la colección (Chroma) | 2,9 s | 0,0 s |
| `sync_words` (contar fragmentos) | 1,0 s | 0,3 s |
| Embeddings (nomic, 2 llamadas) | 2,7 s | 2,0 s |
| Búsqueda vectorial | 0,04 s | 0,08 s |
| BM25 + cobertura | 0,5 s | 0,2 s |
| **Recuperar, en total** | **7,1 s** | **2,6 s** |
| Cargar el 7B | 16,3 s | 16,1 s |
| 7B: leer el prompt de citas (1 807 tokens) | 2,9 s | 2,9 s |
| 7B: escribir (≈ 9 tokens/s) | 27,6 s | 6,5 s (sin resumen esta vez) |
| **Total** | **68 s** | **48 s** |

- **BM25, la búsqueda vectorial y la fusión no importan** (menos de 0,6 s). No hay *reranking*: es fusión por rangos.
- **El contexto no es el problema**: 1 800 tokens de prompt, 3 s. `num_ctx` 16384 no se tocó.
- **Lo que pesa son las cargas y el intercambio de modelos**: `/buscar` carga qwen3 para traducir ocho tokens y eso
  obliga a descargar el 7B y volver a cargarlo (≈ 8 s + 16 s).
- **Y la escritura del 7B, que además varía mucho**: el mismo prompt dio 63, 91 y 374 tokens (6 a 44 s).

Con voz, el 7B ya se precarga en paralelo (con `asia_2_x`, también por texto). En la batería del 13-dic
(`logs/b8_bateria.txt`) la mediana fue: `/buscar` 24,4 s en herramienta y 32,5 s de primer audio (límite 32);
`review_file` 29,4 s de generación, de ellos 11,5 s de carga, y 30,2 s de primer audio (límite 25). Tus cifras (29,6 s,
41 s y 26,7 s) son de otra corrida que no está en `logs/`; no las pude desglosar, pero el patrón es el mismo.

## La alternativa que medí (no aplicada)
`rag.translate_domain = "code"` (que traduzca el 7B, sin intercambiar modelos), solo en memoria del proceso:

| | Como está | Traduce el 7B |
|---|---:|---:|
| En frío | 68 s | 79 s (7B escribió 374 tokens) |
| Repetida | 48 s | **31 s** |
| Traducir, repetida | 14,0 s | 1,0 s |

Ahorra la carga doble, pero **la traducción cambia** y con ella lo recuperado (6 707 contra 5 907 caracteres de
contexto). Antes de cambiarlo hay que medir `check_rag --punta-a-punta 1` (25 min) y que no baje de 20/24 y 0 trampas.

## Límites (aplicados el 14-dic)
| Caso | Antes | Ahora | Por qué |
|---|---:|---:|---|
| `review_file`, primer audio | 25 s | **35 s** | 11,5 s son cargar el 7B; nada se solapa con la herramienta (0,1 s) |
| `/buscar`, primer audio (mediana de 5) | 32 s | **45 s** | la variación de la escritura del 7B es mayor que el margen actual |

El aviso hablado sigue saliendo en ≤ 1 s, que es lo que se nota. Para 2.x queda la traducción con el 7B (el único
camino con efecto grande en `/buscar`; no alcanza para `review_file`).

## `check_rag --wikipedia 0`: 11/12 (base 12)
**Falta `Monte_Everest`** («cuál es la montaña más alta del mundo»). Solo diagnóstico; no cambié nada.

- El artículo existe y sale **primero** para la palabra clave «Monte Everest», que qwen3 sí produjo.
- Las otras palabras clave fueron paráfrasis de la pregunta: «Montaña más alta del mundo» y «Más alta montaña del
  mundo» son, tras tokenizar, **la misma búsqueda** que la pregunta. La fusión la cuenta tres veces, así que
  «Mariano Galván» y «Fernando González Rubio» suman tres listas y `Monte_Everest` queda en el puesto 6 (entran 3).
- Calculado sin aplicar: si las búsquedas con las mismas palabras contaran una vez, `Monte_Everest` queda **primero**.
  Es un arreglo pequeño en `candidate_lists` (core/rag/wikipedia.py), pero cambia resultados: propongo medirlo con
  `check_rag --wikipedia 0` y `--wikipedia 1` antes de aceptarlo.
- El disparador es la variación de qwen3 al sacar palabras clave, así que el fallo puede aparecer y desaparecer solo.

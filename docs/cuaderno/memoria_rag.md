# Cuaderno: memoria y biblioteca (RAG)

> **Borrador, se revisa tras v2.0.** Describe el código del 8-dic. Si no coincide, manda el código.

## Qué hace

Son tres cosas distintas:

| Cosa | Dónde vive | Para qué |
|---|---|---|
| Memoria personal | `memory/memory.json` (clave → valor) | Lo que le pides recordar |
| Memoria del proyecto y resumen de sesión | `memory/projects/*.md`, `data/reflexion/` | Notas de cada proyecto y «en qué quedamos» |
| Biblioteca | `data/biblioteca/` y Chroma + SQLite FTS5 | `/buscar` en tus fuentes, documentación, Wikipedia y Stack Exchange, con citas verificadas |

Aparte está el Knowledge Manager de 2.x (`core/conocimiento.py`, `/saber`): otra base, SQLite FTS5 con BM25.

## Archivo por archivo

| Archivo | Para qué |
|---|---|
| `memory/memory_manager.py` | Leer y escribir `memory.json` (escritura atómica) |
| `memory/project_memory.py` | Resúmenes y notas por proyecto; rechaza nombres que salgan de la carpeta |
| `core/actions/memory.py` | «recuerda que…», «olvida…» (con confirmación), memoria de proyecto |
| `core/chat_memory.py` | Qué parte de la memoria entra en un mensaje de la charla |
| `core/memory_review.py` | `/revisar memoria`: duplicados y contradicciones; propone, no aplica solo |
| `core/reflection.py` | Resumen de la sesión en segundo plano y saludo al abrir |
| `tools/rag_tool.py` | Entrada de `/indexar` y `/buscar` |
| `core/rag/library.py` | Fuentes con nombre (`fuentes.json`), una colección por fuente |
| `core/rag/exclusions.py` | Lo que nunca entra: datos de Asia, secretos, `.gitignore`, binarios, tamaños |
| `core/rag/indexer.py`, `chunking.py`, `simulink.py` | Reindexar solo lo que cambió y trocear con sentido |
| `core/rag/embedder.py`, `embedding_cache.py` | Embeddings con Ollama (`nomic-embed-text`) y su caché |
| `core/rag/vector_store.py`, `word_index.py` | Chroma y el índice de palabras |
| `core/rag/retriever.py` | Búsqueda híbrida fusionada por posición (RRF) |
| `core/rag/wikipedia.py`, `article.py`, `keywords.py`, `questions.py`, `qa_page.py` | Lectura de los `.zim` sin indexarlos |
| `core/rag/quotes.py`, `entities.py` | Verificación de citas y reglas de entidad |
| `core/rag/glossary.py`, `translation_glossary.py`, `instructions.py`, `tokens.py` | Glosarios, `ASIA.md` de una fuente y partición en palabras |

## Funciones clave

### Recordar y olvidar (`core/actions/memory.py`)

- `handle_remember`: sin clave o valor, pregunta lo que falta. Con `asia_2_0`, una regla «prohibido» lo para y queda copia previa para `/deshacer`.
- `handle_forget`: **nunca borra a la primera**. Deja `pending_forget` y pregunta «¿Borro «X»? s/N».
- `forget_confirmation`: solo un sí borra; un no lo deja; otra cosa olvida la pregunta.

### Indexar (`ProjectIndexer.index_project`)

1. Lee los archivos que `SourceFilter.allows` deja pasar.
2. Compara el hash de cada uno con el guardado y solo trocea lo que cambió.
3. Genera **todos** los embeddings antes de borrar nada: si Ollama falla a medias, el índice anterior sigue.
4. Borra lo obsoleto e inserta lo nuevo.

### Buscar

`pregunta → candidatos (embeddings y BM25) → merge (RRF, tope por archivo) → relevant → el modelo copia líneas → verify_quotes → respuesta`

- `merge` usa la posición en cada lista, no las puntuaciones (no son comparables).
- `relevant` solo evita gastar el modelo cuando nada tiene que ver.
- `verify_quotes` es la barrera contra lo inventado: una cita que no está en los fragmentos se descarta.

### Qué sale de la máquina

`OllamaEmbedder.check_allowed`: si `ollama_host` apunta fuera de esta máquina y no estás en modo abierto, no se envía contenido para indexar ni buscar. Lo que devuelve la biblioteca va etiquetado (`rag` o `publica`); ver [confidencial.md](confidencial.md).

## Cómo se conecta con lo demás

- `/buscar` y «recuerda que…» entran por [brain.md](brain.md).
- Las copias para deshacer y los vetos son del motor de [permisos.md](permisos.md).
- La escritura de `memory.json` usa `core/atomic_write.py` ([escritura_segura.md](escritura_segura.md)).

## Riesgos conocidos

| Riesgo | Detalle |
|---|---|
| `memory.json` dañado | `MemoryManager.load` no atrapa un JSON inválido (leído en el código) |
| Secretos por nombre | La exclusión se basa en nombres, rutas y `.gitignore`: un secreto escrito dentro de un `.md` entraría |
| Cita real, respuesta equivocada | `verify_quotes` comprueba que la línea exista, no que responda la pregunta |
| `relevant` no separa del todo | La distancia está calibrada para `nomic-embed-text`; con otro modelo hay que recalibrar |
| Medidas con el modelo | La calidad de `/buscar` depende del modelo local; pytest no la mide |

## Cómo se prueba

Con pytest, con carpetas temporales y embeddings falsos: `test_memory*.py`, `test_forget_confirm.py`, `test_deshacer_memoria.py`, `test_chat_memory.py`, `test_reflection.py`, `test_rag_*.py`, `test_zim_keywords.py`, `test_translation_glossary.py`, `test_source_notes.py`, `test_conocimiento.py`.

A mano, con Ollama: `test/manual/check_rag.py` y `test/manual/check_saber_hibrido.py`.

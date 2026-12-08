# Experimento: palabras clave para Wikipedia (7-dic-2026)

Rama local `experimento/palabras-clave`, commit `afb6cbe`. **Fusionada en `main`** con tu «sí» (`fcf28d2`), tras repetir 12/12.

## El problema
«capital de Australia» y «montaña más alta del mundo» no encontraban su artículo: las búsquedas que sacaba qwen3 repetían la pregunta y nunca decían «Canberra» ni «Everest».

## El cambio (solo el prompt, `core/rag/keywords.py`)
Se añade: «La primera línea es el nombre propio que crees que responde la pregunta (una ciudad, una persona, un monte, una obra); las demás, sobre el tema.»

## Resultados con el modelo local

| Medición | Antes | Después |
|---|---|---|
| `check_rag --wikipedia 0`, artículo encontrado (3 corridas) | 10/12, 10/12, 10/12 | 12/12, 12/12, 12/12 |
| `check_rag --wikipedia 1`, respuestas correctas (1 corrida) | 8/12 | 9/12 |
| `check_rag --wikipedia 1`, trampas respondidas | 0/6 | 0/6 |
| Segundos por pregunta | 39 | 42 |
| `check_rag --preguntas 0` (superuser) | 4/6 | 4/6 |

Solo después (no usan este prompt; sirven para ver que nada bajó respecto a su base):

| Medición | Resultado |
|---|---|
| `check_rag` (ranking) | 1.º 12/20, top 3 14/20, top 5 20/20; en su base |
| `check_rag --punta-a-punta 1` | 20/24 con resumen, trampas 0/9, ajenas 0/5, límite conocido 0 (base 2) |
| `check_chat` | 21/21, 0 atribuciones, 0 fugas |
| `check_intents` | 49/49 |

## Un intento que falló
La primera redacción llevaba un ejemplo («para el río más largo de Europa: Volga»). El modelo copió «Europa» en la búsqueda de la montaña y bajó a 9/12 en las 3 corridas. Se descartó.

## Qué hay que saber antes de fusionar
- Las preguntas que se arreglan son **las mismas con las que se ajustó**. 12/12 no promete lo mismo con preguntas nuevas.
- Si el modelo cree saber una respuesta equivocada, la primera búsqueda irá por ella. La cita sigue teniendo que salir del artículo, y las trampas siguieron en 0.
- La medición con respuesta fue de una sola corrida: 8→9 puede ser azar.

## Recomendación
Fusionar (`git merge --no-ff experimento/palabras-clave`), y antes, si quieres más seguridad, medir 5 preguntas nuevas tuyas.

Aparte: `check_rag` imprime con la codificación de la consola y se cae con algunos títulos; se evita con `PYTHONIOENCODING=utf-8`.

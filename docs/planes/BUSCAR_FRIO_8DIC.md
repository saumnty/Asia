# Primera /buscar en frío (medido el 7-dic, texto, índice real, sin modelos cargados)

Pregunta: «cómo funciona el PID en Bolitabot».

| Tramo | Antes |
|---|---|
| Arrancar Brain | 0,5 s |
| Búsqueda (abrir el índice y cargar nomic-embed-text) | 8,2-9,2 s (en caliente 1,7 s) |
| Cargar qwen2.5-coder:7b | 9,9 s |
| Prompt y respuesta del 7B | 2,6 s (en caliente 0,4 s) |

La carga del 7B y la búsqueda iban una detrás de otra. Cargando el 7B a la vez que se busca:

| Corrida | Sin precarga | Con precarga |
|---|---|---|
| 1 | 22,1 s | 18,1 s |
| 2 | 21,5 s | 17,9 s |
| 3 | 21,3 s | 17,1 s |

La búsqueda se alarga (8 → 14 s) porque las dos cargas compiten por el disco, y aun así se ganan ~4 s.

Aplicado solo con `asia_2_x` (por voz ya se hacía). Contra: si la biblioteca no tiene nada, el 7B queda cargado sin usarse.

Los 78 s anotados antes no se reprodujeron: no se midió con voz ni justo tras encender el equipo (con la caché de disco vacía).

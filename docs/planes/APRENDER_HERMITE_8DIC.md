# D · `check_aprender --real` con Wikipedia (Hermite) · 8-dic-2026

Mismo camino del check (`correr_real`), lanzado sin terminal por mí: Wikipedia sin preguntar (como en tu Asia),
cualquier otra pregunta habría sido «no», User-Agent genérico (`cliente-lectura/1.0`) y un transporte que solo deja
`https://es.wikipedia.org` y `en.wikipedia.org`. `aprendizaje.activo` sigue apagado; lo aprendido fue a una carpeta
temporal. Modelo: qwen2.5-coder:7b local (único cargado).

**Resultado: criterio cumplido** (1 hecho o más con cita). 4 páginas, 231,5 s, solo `es.wikipedia.org`, 0 preguntas.
El modelo propuso 25 hechos; los filtros descartaron 18 (8 cita que no está en la página, 6 cita que no respalda,
2 número fuera de la cita, 1 pariente, 1 sin relación).

| Hecho aprendido | ¿Lo respalda su cita? | ¿Responde la pregunta? |
|---|---|---|
| Nació el 24 de diciembre de 1822 | Sí: «Charles Hermite (Dieuze, 24 de diciembre de 1822-París, 14 de enero de 1901)» | **Sí** |
| En 1828 la familia se traslada a Nancy | Sí, copia literal | No |
| Tenía una malformación en el pie derecho | Sí, copia literal | No |
| La escuela no le dejó seguir tras un año (decisión de 13-dic-1842) | Sí, copia literal | No |
| No lo aceptó y dejó la École Polytechnique sin graduarse | Sí, copia literal; «no aceptó esto» solo se entiende con la frase anterior | No |

Fuente de los cinco: https://es.wikipedia.org/wiki/Charles_Hermite. «Respaldado» significa que la cita dice lo que
afirma el hecho, no que sea cierto: es una sola fuente, sin contrastar.

Lo que queda: 4 de los 5 hechos son ciertos para el artículo pero no se pidieron. No lo cambié (aprender está apagado
en 2.0). No revisé `logs/` en busca de claves en esta corrida: no hay clave de Brave en uso.

# Revisiones de seguridad del viernes 11-dic (Opus 5.5)

| Tema | Hallazgos | Estado |
|---|---|---|
| `/skills` | 1 bajo: la lectura de auditoría de `ya_permitido` no se anota en bitácora | Aceptado sin arreglar (arreglarlo arriesga dejar una pregunta pendiente en `engine.check`) |
| Z4 (ventanas) | 1 medio (dueña/paleta TOPMOST), 2 bajos (NOTOPMOST fallido, carrera mínima) | Medio arreglado (f7c74d8); bajos no, `place_below` reintenta 2 veces |
| Voz (`max_spoken_chars`) | valor inválido; corte que partía palabras | Arreglado (6d972cc) |
| Duet (`/avisos`, correo simulado) | 8 hallazgos + 1 menor | Arreglados (a7ca66c) |

Sin verificar por Opus: DNS rebinding hacia SearXNG, si texto del modelo puede llegar a `/avisos` desde `brain.py`, cabeceras del Transporte, si el aviso de Windows (AppID `Asia` sin registrar) llega a verse.

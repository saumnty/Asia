# Cuaderno: recordatorios y programados (2.0)

> **Borrador, revisar tras v2.0.** Describe el código del 12-dic. Las tablas salen de los comentarios del propio código. Si no coincide, manda el código.

## Qué hace

Guarda recordatorios y acciones con hora. Un recordatorio se muestra al llegar; el launcher llama al tick cada 30 s solo con `asia_2_0`.

## Archivo por archivo

| Archivo | Para qué |
|---|---|
| `core/programacion.py` | Programación (2.0, bloque 4): recordatorios y acciones a una hora, persistentes. |

## Funciones clave

- **`programacion.interpretar`** (`core/programacion.py:107`): (cuando, repetir) o None si no se entiende. Nunca adivina: "hoy a las 8" ya pasada es None.
- **`programacion.siguiente`** (`core/programacion.py:164`): (próxima vez > ahora, cuántas veces se perdieron además de la que tocaba).
- **`programacion.Almacen`** (`core/programacion.py:178`): JSON atómico. Si está roto no se pisa: se mueve a .roto, se guarda el error y se empieza vacío.
- **`programacion.Programador`** (`core/programacion.py:222`): ejecutor(herramienta, accion, objetivo) -> str se inyecta (el real lo conecta quien lo use).

## Cómo se conecta

Las acciones programadas pasan por el motor de permisos. `programados.json` está protegido: solo lo escribe este módulo.

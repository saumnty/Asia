# 2.x · Mensajes y ayuda: «¿Quisiste decir…?» y `/ayuda <comando>` (6-dic-2026)

Flag **`asia_2_x`** (el mismo de las otras mejoras de 2.x; apagado, sin clave en `defaults.json`). Sin modelo, sin red, sin
instalar, sin tocar permisos: todo sale de las tablas de `core/commands.py`.

1. **Problema.** Un comando mal escrito (`/opcions`) solo dice «No conozco el comando… Escribe /opciones», y para saber qué
   hace uno hay que leer la lista entera de `/opciones`.
2. **Sugerencia.** Con el flag, el mensaje de comando desconocido añade «¿Quisiste decir /opciones?» (hasta 3 parecidos,
   `difflib`, parecido ≥ 0,6). Sin parecido, el mensaje de siempre.
3. **`/ayuda <comando>`.** Con el flag: la descripción y el ejemplo de ese comando (`/ayuda /silencio`, `/ayuda silencio`,
   mayúsculas o espacios no importan). `/ayuda` sola explica cómo usarla. Sin el flag, `/ayuda` es un comando desconocido, como hoy.
4. **Comandos de 2.0.** Solo se sugieren y se explican con `asia_2_0` encendido; sin él, siguen siendo «desconocidos» (no se
   revela que existen). `/opciones` no cambia y `/ayuda` no aparece en ella (es de 2.x).
5. **Entrada.** El nombre pedido solo puede llevar letras, números, espacios, `.`, `-` (≤ 40); otra cosa («../x», `$(…)`,
   `;`) recibe «No entiendo ese comando». Nunca se ejecuta, abre ni busca nada con ese texto.
6. **Dónde.** `core/ayuda_2x.py` (puro) y una rama en `Brain.process`, justo antes de resolver los comandos «/».
7. **Límites.** No traduce frases («qué hace silencio») ni conoce los comandos del launcher que no están en la tabla
   (`/ocultar` sí; `salir` y `@ruta` no); la sugerencia es por parecido de letras, no de significado.
8. **Prueba a mano.** `"asia_2_x": true`, `/opcions`, `/ayuda /silencio`, `/ayuda /zzz`. Luego quitar la clave.
9. **Vuelta atrás.** Quitar la clave. **Pruebas:** `test/test_ayuda_2x.py` (14, también con `--asia-2-0`).
10. **No hace.** No cambia `/opciones`, la tabla de comandos ni el golden de Brain (con el flag apagado, igual).

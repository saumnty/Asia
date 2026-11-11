# Preguntas del maratón 2 (rama 2.0-maraton2, 2026-11-11)

Cada una trae la opción que usé (la más conservadora). Si no respondes, se queda así.

## Decisiones del maratón 1 (ya respondidas o que se quedan)

- **1. Conectar el motor a Brain:** respondiste que no. Todo lo nuevo queda detrás de flags apagados.
- **6. Pruebas de M:** respondiste que corran con timeout, sin red y sin escribir fuera; si no se puede garantizar, que pregunte. Hecho en el bloque 1 (ver la pregunta 11).
- **7. MCP:** respondiste que solo un servidor de lectura de archivos limitado a una carpeta. Se hace en el bloque 2.
- **2, 3, 4, 5, 8, 9 y 10:** se quedan con la opción conservadora del maratón 1. Están copiadas en el reporte.

## Nuevas

11. **¿El aislamiento de las pruebas de M cuenta como "garantizado"?** Hay dos capas:
    - **Windows (job object):** un solo proceso, 1 GB de memoria, timeout que mata todo y sin portapapeles.
    - **Python (audit hook):** niega red, procesos, ctypes, winreg, enlaces, bytecode hecho a mano y escribir fuera del sandbox o en `.git`.

    Una autoprueba intenta 16 escapes antes de la primera corrida. Si alguno pasa, M pregunta. El hook vive en el mismo proceso que el código, así que no es un aislamiento del kernel. La red solo se bloquea dentro de Python; para salir por otro programa haría falta otro proceso, y el job no lo deja.

    Usé: **sí cuenta**, mientras la autoprueba pase. Alternativa más estricta: un AppContainer de Windows sin red, sin instalar nada pero con mucho más código y riesgo, o pedir un sí por corrida.

# Examen local

30 pedidos típicos en español pasan por el mismo camino que un mensaje escrito en Asia (`launcher.respond` -> `Brain`),
contra tu Ollama, y queda una tabla con lo que acertó, cuánto tardó y si habría necesitado la nube.

## Antes de correrlo

- Ollama abierto, con los modelos de tu configuración ya descargados (el examen no descarga nada).
- **RAM**: carga un modelo a la vez (el de intención/charla o el 7B; `nomic-embed-text` puede convivir con el 7B en las
  búsquedas). Cierra Asia y lo que pese mucho: con poca RAM libre todo va mucho más lento. No corras Asia a la vez.
- Córrelo desde la carpeta de Asia que tiene `.venv`.

## Cómo correrlo

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\examen\examen_qwen.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\examen\examen_qwen.ps1 -Solo quien    # una categoría
powershell -ExecutionPolicy Bypass -File .\scripts\examen\examen_qwen.ps1 -Simulado      # sin Ollama: solo prueba el script
```

Categorías: charla, fecha, apps, archivos, buscar, recordatorios, codigo, quien.

Cuánto tarda depende del equipo, de la RAM libre, de si hay que cargar o cambiar de modelo y del largo de cada
respuesta. El progreso sale pedido a pedido; con Ctrl+C queda guardado lo hecho.

## El resultado

En `data\examen\<fecha>\` (fuera de git): `resultado.md` (tabla y respuestas completas) y `resultado.json`.

| Columna | Qué dice |
|---|---|
| Resultado | Si cumplió el criterio de `pedidos.json`. Es automático y **orientativo** |
| Tiempo (s) | Desde que entra el mensaje hasta que termina la respuesta. El primero incluye cargar el modelo |
| Nube: Asia | `no`, o por qué: ofreció buscar en internet o un modelo externo, dijo que no lo sabe, o se le bloqueó una conexión o un proveedor |
| Nube: debía | `si` / `no` según los datos; «(no coincide)» si Asia hizo otra cosa |
| Por qué falló | Lo que faltó |

- El criterio busca palabras, acciones o efectos: puede dar por buena una respuesta mala o al revés. Sobre todo en
  **quien** (y en charla y código) mira las respuestas completas. En código solo se compila, no se ejecuta.
- **buscar** (y en parte **quien**) depende de tu biblioteca (`/fuentes`): sin Wikipedia o sin documentación de Python
  esas filas fallan aunque el modelo esté bien.
- **apps-04** depende de que Paint salga en tu menú Inicio; apps 1 a 3, de `config\apps.json`.
- En recordatorios vale que pida confirmación: el examen nunca contesta «sí».

## Qué no toca

- No abre apps (anota cuál habría abierto). Para saber el nombre usa `Get-StartApps`, que solo lista.
- Memoria, pendientes, programados, registros, ajustes y archivos van a una carpeta temporal que se borra al final. La
  memoria empieza vacía. De la biblioteca se copia a esa carpeta el índice y la lista de fuentes (ocupa disco un rato).
- En su propio proceso bloquea toda conexión que no sea a este equipo y el arranque de otros programas; los proveedores
  de nube están sustituidos y no engancha los de 2.x (Claude, OpenRouter, Gemini CLI).
- No cambia modelo, `num_ctx` ni `keep_alive`. Solo en la copia temporal de tus ajustes fuerza: proveedor `ollama`, un
  modelo a la vez, sin modo abierto, voz, silencio ni aprendizaje. Si difería de lo tuyo, el informe lo dice.

El bloqueo es de este proceso: Ollama es otro programa y el examen no controla lo que haga él (con modelos locales no
necesita internet; si en los ajustes hay un modelo «cloud», el examen no arranca).

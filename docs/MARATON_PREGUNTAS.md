# Preguntas del maratón (rama 2.0-permisos, 2026-11-11)

Cada una trae la opción que usé (la más conservadora). Si no respondes, se queda así.

1. **¿Conecto ya el motor de permisos a Brain (las acciones de 1.0)?**
   Usé: **no**. El motor existe y lo usan M y el cliente MCP; las confirmaciones de 1.0 ("confirmar cambio", "¿Abro X? s/N", "¿Borro «X»? s/N") siguen igual. Conectarlo cambia lo que ve el usuario de 1.0 y el golden de Brain. Alternativa: conectarlo en 2.0, acción por acción, con el golden regenerado a mano.

2. **¿Dónde viven las reglas propias?** Usé la recomendada de DISENO_PERMISOS (decisión 1, b): `config/permisos.json`, opcional, con los valores por defecto en el código. No lo creé: solo aparece si respondes "sí, siempre" por escrito. Un archivo roto es un error (no se ignora, porque podría abrir lo que una regla prohíbe).

3. **Leer `config/apps.json`:** se permite (no tiene secretos); escribirlo, nunca. `config/settings.json` no se lee ni se escribe por el motor (puede tener claves). ¿Te parece bien?

4. **"Sí a todo" sin carpeta** vale, en la sesión, para esa herramienta y acción con cualquier archivo **dentro** de la carpeta de trabajo (por ejemplo, escribir cualquier archivo del proyecto). Fuera de la carpeta, o para ejecutar, red o dinero, se rebaja a "una vez". Las políticas fijas, las reglas prohibidas y las reglas "preguntar" explícitas siguen ganando. Alternativa más estricta: que "sí a todo" exija carpeta.

5. **Revisión crítica del motor (Fable):** encontró 15 problemas (bypasses de rutas, comandos permitidos con opciones peligrosas, permisos por nombre, git push con variantes, el motor podía reescribir sus reglas…). Arreglé los 15 antes del primer commit, cada uno con su prueba (test/test_permissions_bypass.py). Decisiones que tomé al arreglarlos, todas del lado estricto:
   - "Sí a todo" y "siempre" solo para leer o escribir archivos dentro de la carpeta de trabajo; ejecutar, descargar, pagar y sacar contenido local solo "una vez".
   - Una herramienta sin regla (por ejemplo, un servidor MCP nuevo) pregunta antes de leer (el ROADMAP decía "leer libre"; queda libre cuando agregas la regla del servidor).
   - Lo que llega sin etiqueta cuenta como "desconocido" y no sale sin preguntar.
   - Crear un archivo nuevo es libre solo si de verdad no existe, hay alguien presente y no es de los que se ejecutan solos (conftest.py, pytest.ini, pyproject.toml, *.pth…).
   - La lista de comandos libres acepta solo `pytest`, `python -m pytest`, `python -m py_compile` y `ruff check` con unas pocas opciones (-q, -x, -v, -k, -p no:cacheprovider, --tb=…) y rutas dentro de la carpeta; el intérprete, el de la sesión o el del .venv.

6. **M corre las pruebas del código que genera sin preguntar, dentro de su sandbox.** Es la esencia del ciclo (prueba y commit en cada paso), pero el sandbox es una carpeta con git, no un aislamiento del sistema: el código corre con tus permisos, como el sandbox de 1.0. Usé: permitido solo dentro de la carpeta del sandbox, y el motor sigue negando escribir fuera, .env, claves y archivos protegidos. Alternativa más estricta: pedir un sí por cada corrida de pruebas (M deja de ser desatendido).

7. **N (MCP): ¿conecto ya servidores reales o los comandos de Asia?** Usé: **no**. Hay cliente por stdio (core/mcp/client.py) y la capa con permisos (core/mcp/tools.py, `MCPHub`), probados con un servidor falso. No agregué `mcp_servers` a config/defaults.json ni comandos "/mcp": la lista de servidores permitidos está vacía hasta que la decidas. Instalar un servidor real (Node o paquetes de pip) es una instalación: pide permiso aparte.

8. **MCP, decisiones del lado estricto:** una herramienta sin clase en `herramientas` cuenta como red y pregunta; las anotaciones del servidor (`readOnlyHint`) no bajan el nivel; lo que devuelve una herramienta lleva la etiqueta `desconocido` (no sale sin preguntar) y se pasa al modelo marcado como dato; el servidor no puede pedir sampling ni nada al cliente; su entorno es el mínimo del sandbox (sin claves). ¿Etiqueta propia `herramienta` en core/provenance.py? Usé: no (tocar las etiquetas cambia la fase G); `desconocido` es igual de restrictiva.

9. **check_m --modo local** corre M con el Ollama de esta máquina (se niega si `ollama_host` no es local). No lo corrí con un modelo real: carga el 7B y tarda; queda para cuando lo pidas (`.venv\Scripts\python.exe test\manual\check_m.py --modo local --tarea 01_division_cero`). `--plan-dado` usa los pasos de la tarea como plan para medir solo al constructor.

10. **Revisión crítica de M (Fable): 12 hallazgos, arreglados con su prueba** (test/test_maraton_revision.py y la sección 7 de test/test_check_m.py). Los más serios: si las pruebas borraban `.git`, git trabajaba sobre el repositorio de arriba (ahora `GIT_DIR`/`GIT_WORK_TREE` fijos, `GIT_CEILING_DIRECTORIES` y M para si falta `.git`); retomar con los archivos iniciales pisaba el progreso; una ruta rara del modelo tumbaba la corrida; git corría hooks escritos por las pruebas (ahora `core.hooksPath` vacío). Decisión: un planificador que no se marque `planner_local=True` cuenta como envío externo y pide permiso (sin nadie presente, se niega). Queda sin mitigar, por ser inherente: el código que corre en las pruebas tiene tus permisos.

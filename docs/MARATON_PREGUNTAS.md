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

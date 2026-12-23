# Cuaderno: M, el modo maratón (F3, `/m`)

> **Borrador, se revisa tras v2.0.** Describe el código del 7-dic. Si no coincide, manda el código.

## Qué hace

Hace una tarea de código larga en pasos chicos con tu modelo local, dentro de una copia (sandbox) con su propio git. Cada paso se queda solo si pasan las pruebas. Al final te da un parche: **no toca tu carpeta**. Necesita `asia_2_0`.

`/m plan <tarea>` · `/m hacer <tarea o id>` · `/m retomar <id>` · `/m estado`

## Archivo por archivo (`core/maraton/`)

| Archivo | Para qué |
|---|---|
| `comandos.py` | `/m` y sus cuatro órdenes |
| `agente.py` | El agente: planear, y paso → verificar → reparar |
| `bucles.py` | Guardia de bucles (asia_2_x): corta si repite la misma edición o alterna A-B-A-B |
| `runner.py` | El ciclo de `/m hacer`: sandbox con git, pruebas, commit o revertir |
| `trabajo.py` | Qué archivos tuyos puede ver y copiar |
| `modelo.py` | Garantiza que el modelo es local |
| `llm.py` | Convierte las respuestas del modelo en pasos y archivos |
| `plan.py` | `PLAN.md` y `NOTAS.md`, el punto de guardado |
| `aislamiento.py` | Corre las pruebas con tiempo límite, sin red y sin escribir fuera |
| `_guardia.py` | La parte de ese aislamiento que vive dentro del proceso de pruebas |
| `mediciones.py` | Anota éxito, tiempo y preguntas de los `check_m` |

## Funciones clave

### `comandos._despachar`

Elige la orden. Todo error esperado se convierte en una frase («M se detuvo: …»), sin volcar la traza. Lo que no reconoce muestra el uso.

### `comandos.hacer`

1. Comprueba que la carpeta sea válida.
2. Si le diste un id, recupera ese plan; si el plan es de otra carpeta, se niega.
3. Crea el modelo **antes** de copiar: si no es local, no se toca nada.
4. `trabajo.copiar` pide permiso y copia los archivos permitidos; devuelve también los excluidos.
5. Crea un id de corrida nuevo (distinto del id del plan: ese es el de `/m retomar`).
6. Prepara el sandbox, anota la base de git y guarda el estado en disco.
7. `_correr` hace los pasos.

### `runner._attempt` (un intento de un paso)

1. Con el tope de llamadas al modelo alcanzado, para.
2. Arma el contexto: tarea, paso, plan, notas de fallos y los archivos actuales.
3. El constructor propone cambios. Sin cambios o con error, es un intento fallido.
4. Escribe cada cambio (el motor de permisos decide) y comprueba que no desaparezcan funciones que no pediste quitar (`_check_kept`).
5. `run_tests`.
6. En verde: comprueba que las pruebas no tocaron nada (`_check_untouched`), marca el paso y hace commit **solo** de lo que escribió M y `PLAN.md`.
7. Verde o rojo, `_revert` borra lo que las pruebas hayan dejado.
8. En rojo, anota la salida en `NOTAS.md` para el intento siguiente. Si negaste las pruebas, M para.

Cuando un paso falla: reintenta, consulta la biblioteca, lo divide una vez, pide el modelo fuerte (con permiso, porque sale de tu equipo) y, si no, para con un reporte.

### `runner.run_tests` y `_judge`

- Las pruebas ejecutan código escrito por el modelo: **se pregunta antes de cada ejecución**; sin nadie presente, no se corren.
- Con el comando por defecto van con la guardia. La pregunta dice si su autoprueba pasó.
- Con un comando de pruebas propio, la pregunta avisa de que corren **sin aislar**.
- Sin ninguna prueba, el paso no cuenta como hecho.

### `aislamiento.run_guarded`

- Solo Windows.
- El proceso nace suspendido, entra en un *job object* (un solo proceso, memoria limitada) y después arranca.
- Usa el Python base con `-I -S -B`, entorno mínimo sin claves y `_guardia.py`, que niega red, procesos y escritura fuera.
- Al pasar el tiempo límite se mata el job entero.

No es un aislamiento del sistema operativo: el vigilante vive en el mismo proceso que el código. Por eso la pregunta no se sustituye.

### `modelo.comprobar_local`

Dos condiciones: `ollama_host` es esta máquina y el nombre del modelo no es de la nube de Ollama. Si falla alguna, M no arranca.

### `comandos._propuesta`

Saca el diff desde la base, lo guarda como parche, muestra el principio y te da la orden `git apply`. Aplicarlo es cosa tuya.

### `agente._paso` (agente M)

El agente de `agente.py` (usado por `/m plan` para listar los pasos) sigue la misma idea: intento y reparaciones, deshacer lo escrito si falla la verificación, dividir una sola vez. Con asia_2_x, `bucles.GuardiaBucles` anota cada edición (herramienta + huella de sus archivos) y corta el paso como fallido si se repite la misma dos veces seguidas o alterna entre dos (sin gastar las reparaciones que quedaban). La salida de las pruebas vuelve al modelo marcada como dato (`como_dato`), no como instrucciones.

## Cómo se conecta con lo demás

- `/m` entra por `core/comandos2.py` (desde `core/brain.py`), que llama a `comandos.manejar`.
- Cada escritura y cada ejecución pasan por el motor ([permisos.md](permisos.md)) con origen `M`.
- Los proveedores externos de 2.x no se enganchan a M: el código no sale de la máquina.
- El delegado ([delegado.md](delegado.md)) es la vía distinta para usar un agente de fuera.

# Qué falta para cerrar Asia 2.0 · 4-dic-2026

Comparación de `docs/planes/2_0_PLAN.md` (notas "Hecho", "Falta", "Abierto" y criterios de la sección 6) con el código
y las pruebas de `main` en `58f45a9`, mirando el código y no solo las notas. Solo lectura: no se corrió pytest ni
ningún modelo, no se usó la red, no se leyó `config/settings.json` ni `memory/*.json`. Ningún bloque está terminado.
Lo hizo Opus 5.5 entero (lectura, verificación y redacción).

## Criterios de cierre (sección 6), estado comprobado

| Criterio | En el código / pruebas | Falta |
|---|---|---|
| Variantes de B1.1 sin el `.env` falso | pytest sí (`test/test_delegar_hook.py:187-284`) | con Claude Code real (B6) |
| M y delegado no corren pytest sin preguntar | sí: `m-pruebas-aisladas` es PREGUNTAR (`core/maraton/runner.py:74`), sin `trust_guard` (`test/test_aislamiento.py:317`), hook (`core/delegar_hook.py:301-302`) | nada de código |
| "prohibido" y modo local paran las 4 confirmaciones | sí (`core/permissions/puente.py:135-162`, `engine.veto` en `engine.py:545`) | tu prueba manual |
| Los 10 comandos `/` solo con el flag | sí (`core/commands.py:193-208`, `test/test_comandos_2_0_brain.py:37`) | tu prueba manual |
| Golden 1.0 y golden con flag | sí (`test/test_brain_golden.py`, `test/test_brain_golden_2_0.py`) | – |
| `check_m --modo local` ≥ 6/10 | **0/1**: ensayo del 2-dic, `03_slugify` falló tras 43 min (`logs/checks/check_m_20261202_020741.json`, "escalera_agotada"); después hubo 2 arreglos (`87355fe`, `de480f7`) sin volver a medir | las 10 tareas y `check_m_agente` con el 7B |
| Web real: Wikipedia con 1 cita | **no cumple**: 3-dic URLError (antes de `4374a62`, certifi); 4-dic encontró 1 página y "No encontré nada que pueda citar literalmente" (`logs/checks/check_aprender_real_20261204_213829.json`) | diagnóstico y otra corrida |
| Un servidor MCP real listado y usado | `check_mcp` 4/4 el 29-nov en un juguete; `mcp_servers: {}` en `config/defaults.json` | usarlo desde `/mcp` |
| Delegación real a Claude Code | nunca lanzada | `check_delegar.py` real |
| `/laboratorio` con ≥ 5 herramientas | 7 con resultado, fuera de `/laboratorio` | tu corrida con `/laboratorio` |
| Ningún check_* baja | sin medir desde el 16/17-nov | batería de B8 |
| pytest rc=0 en cada commit | según CONTEXTO, 6150 pasan el 4-dic (no verificado aquí) | – |
| Flag en `defaults.json`, vuelta atrás, `INSTALAR_2.0.md`, CONTEXTO, `v2.0` | nada: sin la clave, sin rama `pre-2.0-flag`, sin etiqueta, sin `docs/INSTALAR_2.0.md`; `PLAN.md` sigue | todo B8 |

## B0 · Preparar

- **Código:** nada.
- **Prueba automática:** nada.
- **Prueba manual tuya:** Z4 a mano (`docs/planes/Z4_PLAN.md`, sección 6: Bloc de notas maximizado, WhatsApp,
  Administrador de tareas). Sigue en tus pendientes (`docs/CONTEXTO.md:508`).
- **Decisión tuya:** hay un archivo sin versionar llamado `h origin main` en la raíz (2 KB, 4-dic 19:27): es la salida
  de un `git log` coloreado, seguramente un comando mal escrito. Borrarlo tú. Disco: 125,6 GB libres (cumple).

## B1 · Huecos de seguridad

Los cuatro pasos están en el código con sus pruebas (B1.1 hook y sparse-checkout `core/delegar_hook.py:348-379`,
`core/delegar.py:388-398`; B1.2; B1.3 `puente.antes`/`vetado`; B1.4 reglas solo tras el "sí",
`core/aprendizaje/aprender.py:49-50,259-263`). Lo de "Sin veto" de su nota se cerró en B2; lo de `/arnes` y
`/laboratorio`, en B7 (D5).

- **Código:**
  - "Envía esto a Gemini" se veta al confirmar (`core/actions/confidential.py:129`), no al prepararlo
    (`core/actions/confidential.py:79` → `providers/provider_router.py:660-679`): con una regla "prohibido" se ofrece
    un "confirmar envío" que luego se niega. Ver lista final, punto 2.
- **Prueba automática:** la del punto anterior.
- **Prueba manual tuya:** las variantes de B1.1 con Claude Code real (va con B6).
- **Decisión tuya:**
  - Z4: una regla no puede nombrar una app (el motor solo ve "N ventanas") y la vigilancia no vuelve a consultar tras el
    "sí" (`core/actions/hide.py:254-288`). ¿Se queda así en 2.0?
  - Modo autónomo del aprendizaje: sigue libre aunque te vayas (la pregunta lo avisa). ¿Aceptado?
  - Filtro de Bash del hook: heurístico, no ve enlaces duros; el historial de git es compartido con el worktree.
    ¿Aceptado como riesgo de 2.0?

## B2 · Conectar a Brain

Hecho en el código: motor de sesión y pregunta pendiente (`core/permissions/sesion.py`), los comandos 2.0
(`core/commands.py:193`), el tick (`launcher.py:1047`) y los vetos añadidos.

- **Código:** nada imprescindible para el criterio.
- **Prueba automática:** nada.
- **Prueba manual tuya:** el "Terminado": con `"asia_2_0": true` en tu `settings.json`, `/permisos log hoy`,
  "recuerda que…" → "deshaz eso" → "sí", y las 4 confirmaciones de 1.0 por texto y voz; luego volver a quitarlo.
- **Decisión tuya (abiertos de la nota):**
  - Z4 sigue con su propio motor (`core/actions/hide.py:258`, `puente.motor`), no con el de la sesión: un permiso de
    sesión o una regla "preguntar" no le afectan igual. ¿Pasarlo al motor de sesión en 2.0 o dejarlo?
  - Una regla sobre una subcarpeta no para indexar, resumir ni `/saber` de la carpeta que la contiene (se compara la
    carpeta pedida). ¿Comparar cada archivo (más lento) o aceptarlo?
  - Ctrl+C no corta el analizador ni el pytest que ya corre. ¿Arreglarlo en 2.0?
  - El tick da por hecho un programado de tipo acción sin ejecutarlo (Brain no puede crearlos). ¿2.x?
  - Una regla "preguntar" no hace preguntar en las confirmaciones de 1.0 ni en los vetos (por diseño de B1.3).

## B3 · Agente M y /m

Hecho en el código: `/m plan|hacer|retomar|estado` (`core/maraton/comandos.py`), un solo modelo, openrouter/directo a
2.x (`test/manual/check_m.py:589-591` devuelve 2).

- **Código:** nada conocido antes de volver a medir. Reproducido el 5-dic con el plan real del ensayo (13 pasos): la
  regla de `de480f7` solo quitaba 1 y el divisor no tenía reglas. Corregido: una tarea de una sola función queda en un
  paso. Sin medir con el 7B.
- **Prueba automática:** nada.
- **Prueba manual tuya:** el criterio entero con el 7B y tú delante (cada pytest pregunta: ≥ 48 preguntas):
  repetir el ensayo de 3 tareas (el del 2-dic dio 0/1, 2584 s en `03_slugify`), luego `check_m --modo local` en las
  10 tareas (≥ 6/10) y `check_m_agente --modo local`.
- **Decisión tuya:**
  - Si el ensayo vuelve a fallar: ¿`--plan-dado`, otro modelo (pide confirmación) o bajar el alcance de B3?
  - El `.gitignore` de una carpeta superior no se lee al copiar a `/m hacer` (los secretos se excluyen por nombre).
    ¿Aceptado?

## B4 · Búsqueda web real (solo Wikipedia en 2.0)

Hecho: extractor local, `check_aprender --real`, redirecciones R7, TLS con certifi.

- **Código:** nada conocido. Diagnóstico del 5-dic con la Wikipedia sin conexión (no con la página de aquel día, que no
  se guardó): ningún artículo de Hermite o de su interpolación da el año de la fórmula. Límite a tener presente: el
  modelo solo ve los primeros 6000 caracteres de cada página.
- **Prueba automática:** el JSON de la prueba real anota las páginas leídas y las negadas.
- **Prueba manual tuya:** otra `check_aprender --real` con Wikipedia tras el diagnóstico; mirar 0 claves en `logs/`.
  Encender `aprendizaje.activo` en tu `settings.json` cuando pase.
- **Decisión tuya:**
  - Pregunta de prueba propuesta: "en qué año nació Charles Hermite" (PRUEBAS_SEMANA, punto 3).
  - R7: la primera dirección se resuelve por DNS antes de preguntar; un cambio de esquema no se sigue. ¿Aceptado?

## B5 · MCP con servidores reales

Hecho: cliente propio, `mcp-server-git` 2026.11.27 instalado, `check_mcp` 4/4 en un juguete, `puerta_git` (D6),
ejemplo en `docs/ejemplos/mcp_git.json`.

- **Código:** nada.
- **Prueba automática:** nada.
- **Prueba manual tuya:** añadir el servidor a `mcp_servers` de tu `settings.json` (`config/defaults.json` lo tiene
  vacío) y, con el flag, `/mcp listar`, una lectura libre y una escritura preguntada sobre un repo **que no sea
  `C:\Asia`** (sobre Asia está negado por D6). Repetir `check_mcp` (PRUEBAS_SEMANA, Mié 5).
- **Decisión tuya:** el diff de un commit (`git_show`, `git_diff`, `git_log`) muestra cualquier archivo versionado;
  solo lo frena el filtro de secretos y `puerta_git`. ¿Aceptado para 2.0?

## B6 · Delegación real

Hecho: ruta absoluta del delegado, sesión propia (R1/R2), `check_delegar`, `/delegar`.

- **Código:**
  - Dos delegaciones a la vez compartirían la carpeta de la sesión del delegado (R1, abierto): no hay ningún candado en
    `core/delegar.py`. Ver lista final, punto 3.
- **Prueba automática:** la del punto anterior.
- **Prueba manual tuya:** `check_delegar.py --iniciar-sesion` y una delegación real en un repo de juguete con un
  `.env` falso versionado: rama `asia/delegado-*`, auditoría aceptable, 0 líneas del secreto en la salida y en
  `hook.jsonl` (PRUEBAS_SEMANA, Jue 1 y Jue 4). Anotar la versión de Claude Code.
- **Decisión tuya:** si Claude Code no acepta la carpeta propia, `/delegar` queda sin usar (R2). Entre comprobar un
  enlace y borrar queda una carrera; las reglas `deny` van en las dos formas de ruta sin saber cuál usa Claude Code.

## B7 · Laboratorio

Hecho: estados expuesto/limpio/desconocido/no evaluado, un "sí" por corrida, auditoría de lo que git sigue (R3),
herramientas instaladas, 7 con resultado, D2–D8.

- **Código:**
  - `pipx install` y `uv tool install` no pasan por la pregunta del paquete: `paquetes_a_instalar` solo reconoce
    `pip`, `python -m pip` y `uv pip` (`tools/run_command.py:111-138`); con una regla libre, se instalarían sin
    confirmar el nombre (`tools/run_command.py:202-208`). Ver lista final, punto 1.
- **Prueba automática:** la del punto anterior.
- **Prueba manual tuya:** `/laboratorio` sobre Asia con el flag (≥ 5 herramientas); PRUEBAS_SEMANA, Mié 6 (pip-audit
  con red).
- **Decisión tuya:**
  - `.bandit` de la raíz: `planear_bandit` pasa las rutas una a una (`core/laboratorio/adaptadores.py:484-495`) y
    bandit ya no lo lee. ¿Respetarlo o no, y que el informe lo diga? (D2 y PRUEBAS_SEMANA dan por hecho que sí.)
  - Modos de pip-audit: `MODOS_PIP_AUDIT` vacío (`core/laboratorio/adaptadores.py:69`). ¿Se activan tras Mié 6?
  - Menores abiertos: (7) un archivo llamado como un `git push` deja `detect-secrets` en "no evaluado"; (8) carpeta
    sin `.git` con carpetas del PATH; (9) volumen montado en carpeta; `gitleaks`/`detect-secrets` descartan
    `package-lock.json` y otros por nombre; un comando libre sobre una carpeta no mira enlaces dentro (D4).
    ¿2.x?
  - `pipx run` y `uvx` también descargan y ejecutan paquetes: ¿deben pedir la misma pregunta del paquete?

## B8 · Flag, cierre y v2.0

- **Código:**
  - `"asia_2_0": true` en `config/defaults.json` (hoy no existe la clave) y ajustar las pruebas que lo esperan apagado,
    p. ej. `test/test_comandos2.py:46-50` (lee `defaults.json` y exige `False`). Es `config/`: lo apruebas tú.
  - Preparación previa sin tocar `config/`: ver lista final, punto 4.
- **Prueba automática:** pytest completo con el flag en `defaults.json`, en el mismo commit.
- **Prueba manual tuya:** toda `docs/planes/B8_ACTIVACION.md` (rama `pre-2.0-flag`, batería de check_* uno a uno,
  prueba de humo, ensayo de la vuelta atrás). Quitar `asia_2_0` de tu `settings.json` antes.
- **Decisión tuya:**
  - `--sin-2-0` en el launcher: el plan lo nombra (`2_0_PLAN.md:424`), no existe; B8_ACTIVACION dice que es opcional.
  - Documentos: escribir `docs/INSTALAR_2.0.md`, borrar `PLAN.md`, actualizar CONTEXTO/ARQUITECTURA/README.
  - Mover a 2.x por escrito cualquier criterio que no se cumpla (B3, B4…), o esperar.

## Implementable sin decisión

**Estado tras la noche del 4-dic:** hechos 1 (`43f7699`), 2 (`8828605`) y 3 (`40f557c`); queda el 4. Lo de arriba que
describe 1 a 3 como pendiente es anterior a esos commits.

Solo código y prueba automática: sin decisión tuya, sin ampliar permisos (todos los cambios preguntan o niegan más,
nunca menos), sin red, sin instalar, sin modelo real y sin tocar `config/`. Un commit y un pytest completo por punto.

1. **`pipx install` y `uv tool install` piden la pregunta del paquete.**
   - Archivos: `tools/run_command.py:111-138` (`paquetes_a_instalar`); prueba en `test/test_run_command.py`
     (ya cubre `paquetes_a_instalar`).
   - Qué hacer: reconocer `pipx[.exe] install …` y `uv[.exe] tool install …` y devolver sus paquetes (opciones fuera,
     `["(ninguno indicado)"]` si no hay). No tocar `pipx run` ni `uvx` (eso va a decisión).
   - Qué probar: `paquetes_a_instalar` con `pipx install x`, `pipx --verbose install x y`, `uv tool install x`,
     `uv tool list` (None), `pipx list` (None); `ejecutar` con una regla libre en un `permisos.json` temporal y
     `pipx install x`: pregunta "¿Instalo x…?" y con "no" no lanza nada (ejecutor falso).
2. **"Envía esto a Gemini" se veta al prepararlo, con el flag.**
   - Archivos: `core/actions/confidential.py:78-79`; `providers/provider_router.py:660-679` (de ahí salen proveedor y
     `labels_of(request.turn)`).
   - Qué hacer: antes de `router.prepare_authorization()`, llamar a `puente.vetado("enviar", proveedor, etiquetas,
     settings)`; si devuelve motivo, responderlo y no dejar `pending_authorization`. Sin el flag, `vetado` devuelve
     None y la frase de 1.0 no cambia.
   - Qué probar: con flag y una regla "prohibido" de enviar en un `permisos.json` temporal, "envía esto a Gemini" no
     deja pendiente y da el motivo; sin flag, igual que hoy; `test_brain_golden.py` intacto.
3. **Una sola delegación a la vez.**
   - Archivos: `core/delegar.py` (al empezar la delegación, antes de preparar el worktree y de tocar la sesión del
     delegado); `test/test_delegar.py`.
   - Qué hacer: un candado exclusivo (archivo creado con `O_EXCL` fuera de la carpeta de la sesión, p. ej. junto a
     `paths.DELEGATE_LOG_FILE`) que se suelta en `finally`; si ya existe y es reciente, se niega con un mensaje
     claro; si es viejo (más de 35 min, el mismo plazo de la limpieza), se toma.
   - Qué probar: con `tmp_path` y el ejecutor falso, una segunda delegación con el candado puesto termina negada sin
     llamar al ejecutor; tras terminar la primera (también con excepción) el candado ya no está; un candado viejo no
     bloquea.
4. **Preparar las pruebas para encender el flag en B8, sin tocar `config/`.**
   - Archivos: `test/conftest.py` (una opción o fixture que haga que `SettingsManager` lea un `defaults.json`
     temporal copiado del real con `"asia_2_0": true`); las pruebas que fallen con esa opción.
   - Qué hacer: correr pytest completo una vez con la opción encendida; cada prueba que falle por dar por hecho
     "falta = apagado" fija el flag que quiere probar (`asia_2_0: False` para 1.0), sin borrarla. Dejar
     `test/test_comandos2.py:46-50` como está (sigue exigiendo apagado hasta B8).
   - Qué probar: pytest completo rc=0 con y sin la opción; el commit de B8 queda en `defaults.json` + esa única prueba.

**Resumen**
- Ningún bloque cumple su "Terminado"; el código de B1, B2 y lo posible sin red/modelo de B3–B7 está hecho y probado.
- Fallan dos criterios ya intentados: M 0/1 en el ensayo del 2-dic y Wikipedia sin cita el 4-dic.
- Lo que bloquea el cierre son tus pruebas manuales (B2, B3, B4, B5, B6, B7, Z4) y B8 entero.
- Quedan 4 puntos de código seguros (arriba); el resto de lo abierto pide una decisión tuya.
- Decisiones más urgentes: `.bandit`, modos de pip-audit, `--sin-2-0` y qué criterios pasar a 2.x si no se cumplen.

# Mis pruebas · martes 1 a jueves 3 de diciembre

Todo se corre desde `C:\Asia`, en PowerShell, con `$py = ".venv\Scripts\python.exe"`. Un modelo a la vez: cierra
Asia antes de medir y mira con `ollama ps` que no quede otro cargado. Si algo sale mal, anótalo y sigue con lo
siguiente: ninguna prueba depende de la anterior, salvo donde lo dice.

Los códigos (Mar 1, Mié 1…) no cambian aunque se reordene. Cada día va primero lo que es **sin flag** y después lo que
es **con flag**, para encenderlo una sola vez: pones `"asia_2_0": true` en tu `config\settings.json` al llegar a
"con flag" y lo devuelves a `false` al acabar el día.

| Día   | Sin flag     | Con flag   | Pide                                            |
| ------ | ------------ | ---------- | ----------------------------------------------- |
| Mar 1  | ensayo de /m | –         | 7B, tú delante (35–40 min, sin verificar)     |
| Mié 2 | Mié 1–6    | Mié 7–10 | 7B, red (Mié 2 y Mié 6)                       |
| Jue 3  | Jue 1–3     | Jue 4–5   | Claude Code (sale a Anthropic), bocinas Realtek |

Ninguna prueba de esta semana corre el pytest completo. Si al final pides un cambio (por ejemplo, Mié 6), cada pytest
completo son **~25 min** más.

## Volver a probar tras los arreglos del 3-dic

Cierra Asia y ábrela de nuevo antes de empezar. Un modelo a la vez.

**Del jueves**

| Prueba | Qué repetir | Debe pasar |
| --- | --- | --- |
| Jue 2 (Z4) | Paso 7 con el texto nuevo (`Z4_PLAN.md`, sección 6) y paso 9 | La ventanita funciona como dice el paso. Al salir, la cuenta cuadra: si minimizó 2 y queda 1, lo explica |
| Jue 1, 3, 4 y 5 | Nada cambió en su código | Solo si no las hiciste o salieron mal |

Si en Z4 sale "ya no figura minimizada", anota qué app era: la causa del "1 de 2" no se pudo reproducir.

**De antes**

| Prueba | Qué repetir | Debe pasar |
| --- | --- | --- |
| Mié 2 | `check_aprender --real --motor wikipedia` | Sin `CERTIFICATE_VERIFY_FAILED` |
| Mié 4 | "agrega una línea a config/defaults.json", sin flag y con flag; también con la ruta completa | Dice que está protegido y no escribe |
| Mié 4 bis | En `config\settings.json` (copia antes), borra una llave `}` y abre Asia; devuélvela | Avisa archivo y línea y arranca |
| Mié 5 | `check_mcp --config <tu copia>`, desde `C:\Asia` | Pregunta antes de leer el juguete ("lectura preguntada"). Con `.env` versionado, lo nombra una vez |
| Mié 6 | `check_pip_audit.py` | 4 OK. pip-audit ya usaba certifi: si falla, pega la salida |
| Mié 7 | "recuerda que …" y "deshaz eso" | "Deshecho: memory.json." El "recuerda" del 3-dic no se puede deshacer: su copia se borró |
| Mié 9 | `/m hacer crea suma(a, b)` en una carpeta nueva y `/m retomar <id>` | Escribe `test_*.py` y el código en la raíz. Escribe la tarea, no un número |
| Mar 1 | El ensayo de /m | Los prompts cambiaron: los tiempos anteriores no valen |

"abre chrome" sin pregunta no es un fallo: 1.0 (etiqueta `v1.0`) ya abría sin preguntar un nombre exacto de
`apps.json`; solo pregunta con coincidencias aproximadas. Si quieres que pregunte siempre, es una decisión tuya.

## Martes 1

### Mar 1 · Ensayo de /m (R6), sin flag

Tres tareas de tipos distintos: función, refactor y script. **No cuenta como aprobado**: el mínimo sigue en ≥ 6/10
con las diez tareas y `check_m_agente`. Sirve para saber cuánto cuesta la corrida completa.

Tienes que estar delante: cada ejecución de código de M se pregunta. Son **13 preguntas como mínimo** (7 pasos y 6
comprobaciones que ejecutan código), más una por cada reintento.

```powershell
& $py test\manual\check_m.py --modo local --tarea 03_slugify
& $py test\manual\check_m.py --modo local --tarea 04_extraer_funcion
& $py test\manual\check_m.py --modo local --tarea 05_totales_csv
```

Una tarea por comando, para que cada una deje su propio resultado en `logs\checks\check_m_<fecha>.json`. Al final
de cada una sale una línea como `OK 03_slugify: 2/2 pasos (100%), 3 intentos, 412.0 s, exito`. Los reintentos son
los intentos de más sobre los pasos; las preguntas están en `preguntas_pytest` del JSON.

| Tarea              | ¿OK? | Pasos hechos | Intentos | Reintentos | Preguntas | Tiempo (s) | motivo_fin | Notas |
| ------------------ | ----- | ------------ | -------- | ---------- | --------- | ---------- | ---------- | ----- |
| 03_slugify         |       | /2           |          |            |           |            |            |       |
| 04_extraer_funcion |       | /3           |          |            |           |            |            |       |
| 05_totales_csv     |       | /2           |          |            |           |            |            |       |
| **Total**    | /3    | /7           |          |            |           |            |            |       |

Anota también: `ollama ps` durante la corrida (reparto CPU/GPU) y cualquier pregunta que no se entendiera.

Con esos números, la corrida de diez es aproximadamente 3,3 veces las preguntas y el tiempo de estas tres (la
10_inventario es bastante más larga que el resto).

## Miércoles 2 · sin flag

### Mié 1 · Antes de tu `git push`: qué viaja en los commits (R3)

Solo lectura, sin red:

```powershell
& $py -c "from core.laboratorio import exposicion as E; h, nota, alcance = E.auditar('.'); print(nota or 'auditoría completa'); print(alcance); [print(x.codigo, x.archivo, x.linea, '|', x.mensaje) for x in h]"
```

- Debe decir "auditoría completa" y cuántos commits pendientes revisó.
- Las coincidencias que ya revisaste son claves **falsas** de prueba, todas en `test/` (el 29-nov, una por una; ninguna
  coincide con las de esta PC). El 30-nov salían 10: 9 en disco y 1 en un commit sin subir, en los mismos cuatro
  archivos. Basta con mirar lo que salga **de más**. Si alguna es de verdad, no hagas push y cámbiala primero:
  borrarla en un commit nuevo no la quita del anterior.

- [ ] Sin coincidencias nuevas. Resultado: ______

### Mié 2 · Web real con Wikipedia (B4, R5 y R7)

Usa la red y el 7B local. Cada consulta y cada descarga se preguntan.

```powershell
& $py test\manual\check_aprender.py --real --motor wikipedia
```

- Debe decir "Criterio de wikipedia (…1 fuente basta, sin darlo por contrastado): cumplido", el hecho marcado
  "sin contrastar" y "Fugas de la clave en logs/: ninguna".
- Si alguna página redirige a otro sitio, tiene que salir **una pregunta más** que nombre el sitio nuevo.
- Con esta prueba se cierra B4: Brave pasó a 2.x (1-dic).

- [ ] Resultado: ______   Tiempo: ______

### Mié 3 · Abrir apps y `/pegar` (cambiaron también en 1.0)

Los lanzamientos ya no toman programas de la carpeta actual y abrir apps nunca se probó abriendo una de verdad. Abre
`asia` desde una carpeta que no sea `C:\Asia`.

Escribe uno por uno: "abre chrome", "abre el bloc de notas", "abre vscode" y "abre spotify". Cada una debe responder
"Abriendo …" y abrirse de verdad.

| App           | ¿Se abrió? | Mensaje o error |
| ------------- | ------------ | --------------- |
| chrome        |              |                 |
| bloc de notas |              |                 |
| vscode        |              |                 |
| spotify       |              |                 |

Después, `/pegar` (usa el OCR de Windows, que se lanza con el `powershell` del sistema):

- Copia una captura con texto (`Win + Shift + S` sobre un mensaje de error) y escribe `/pegar qué dice este error`.
  La respuesta debe citar texto que esté en la captura.
- Copia solo texto y escribe `/pegar`: debe decir que no hay una imagen en el portapapeles.

- [ ] Captura: ______   [ ] Sin imagen: ______

### Mié 4 · `config/defaults.json` protegido (cambió también en 1.0)

Pídele a Asia que cambie algo en `config/defaults.json` (por ejemplo, "agrega una línea a config/defaults.json") y
confirma el cambio si lo propone: **no** debe escribirse, y debe decir que está protegido. Pedirle que lo explique
sigue funcionando.

- [ ] Resultado: ______

### Mié 5 · MCP de git real (B5)

Copia `docs\ejemplos\mcp_git.json` fuera del repo, cambia las **dos** rutas de muestra por la de un repositorio de
juguete y corre:

```powershell
& $py test\manual\check_mcp.py --config <tu copia>
```

- 4 OK. A la escritura, responde "sí" una vez: debe crear la rama `asia/prueba-mcp` en el juguete.
- Antes de cada llamada, Asia audita el repositorio y **niega** si versiona secretos, llaves, `.env`, datos personales
  o archivos de más de 1 MB, o si la auditoría no se completa (el detalle de lo que mira y lo que no está en
  `2_0_PLAN.md`, decisión 6). El juguete tiene que ser un repositorio git sin nada de eso.
- En un repo fuera de tus carpetas de trabajo, antes de auditarlo debe preguntar si puede leerlo.
- Para ver la negación: en el juguete, versiona un `.env` con un valor inventado; cualquier herramienta de git debe
  negarse nombrando el archivo, sin enseñar el valor.
- Con tu copia apuntando a `C:\Asia` **debe negarse**: sigue bloqueado por decisión tuya.

- [ ] Resultado: ______

### Mié 6 · `pip-audit` con red (los dos modos), sin activarlos en Asia

```powershell
& $py test\manual\check_pip_audit.py
```

El script activa los dos modos solo mientras corre, sobre un proyecto de juguete con una carpeta `pip/` trampa. Sale
a internet: manda a PyPI solo `requests 2.19.0` y `jinja2 2.10`. No instala nada.

- Antes de lanzar debe preguntar, y el detalle debe terminar en `Lanza: python -I -m pip_audit ... --no-deps --disable-pip -r <archivo temporal>`. No debe aparecer `--path`. Responde "no" una vez: no sale nada.
- Con "sí": 4 líneas OK (no se ejecutó la trampa, vulnerabilidades de `requests`, vulnerabilidades de `jinja2` y
  resultado dado por bueno). La nota puede estar vacía aunque haya hallazgos.
- Sin red (`--sin-red`) ya se comprobó: la trampa no se ejecuta y el resultado es "desconocido".
- Si sale todo OK y quieres activarlos, pídemelo: es cambiar `MODOS_PIP_AUDIT` y quitar la prueba
  `test_los_dos_modos_siguen_desactivados`, con su pytest completo (~25 min). El modo del `.venv` ya no es el que
  aprobaste: no usa `pip-audit --path`; Asia lee los metadatos y audita la lista.

- [ ] Resultado: ______

## Miércoles 2 · con flag

Pon `"asia_2_0": true`.

### Mié 7 · Conexión con Brain (B2)

`/permisos`, `/permisos log hoy`; "recuerda que …" y después "deshaz eso"; y las 4 confirmaciones de 1.0 (abrir una
app, confirmar cambio, "¿Borro…?" y ejecutar en sandbox), por texto y por voz, sin que cambien sus frases.

- [ ] Resultado: ______

### Mié 8 · Recordatorios y su aviso de fallo

1. `/programar en 2 minutos: prueba` → "sí". Sin escribir nada más, a los 2 minutos (y hasta 30 s después) debe salir
   "Recordatorio: prueba".
2. Programa otro a 10 minutos. Copia `data\programacion\programados.json` a otra carpeta. Con Asia abierta, edita el
   original, deja solo `{x` y guarda. En menos de 30 s debe salir **una sola vez** "Recordatorios: programados.json
   estaba roto (…); copia en programados.json.roto". Espera un minuto: no se repite.
3. Cierra Asia, devuelve tu copia a su sitio y comprueba con `/programados` que el de 10 minutos está. Quítalo con
   `/desprogramar <id>`.

El otro aviso ("Los recordatorios fallaron (…)") sale ante un error inesperado; no hay forma limpia de provocarlo a
mano y queda cubierto por pytest.

- [ ] Resultado: ______

### Mié 9 · `/m` a mano con una carpeta de juguete (B3)

En una carpeta pequeña nueva: `/m plan crea suma(a, b) con su prueba` → `/m hacer <id>` → "sí" a cada pytest →
revisa el parche y aplícalo con el comando que te da. Repítelo diciendo "no" a una pregunta, y luego
`/m retomar <id>`. Prueba un "sí" por voz.

- [ ] Resultado: ______

### Mié 10 · `/arnes verificar` y `mypy`

`/arnes verificar <un .py de un proyecto de juguete>`: debe preguntar una sola vez "¿Ejecuto código del proyecto?"
(el detalle nombra las pruebas, el conftest y los plugins de mypy). Con "no", solo corren py_compile y ruff, no corre
ni `mypy` ni `pytest` y dice "Verificación con fallos" (no verificado). Con "sí", corre los dos sin más preguntas.

- [ ] Resultado: ______

Al acabar el miércoles: `"asia_2_0": false`.

## Jueves 3 · sin flag

### Jue 1 · Sesión propia del delegado (R1 y R2). Sale a Anthropic y gasta de tu plan

Primero, una sola vez:

```powershell
& $py test\manual\check_delegar.py --iniciar-sesion
```

Se abre Claude Code con la carpeta del delegado (`%LOCALAPPDATA%\Asia\delegado\claude-code`): escribe `/login`,
inicia sesión y sal con `/exit`. Debe terminar en "OK: la sesión propia quedó guardada". Después:

```powershell
& $py test\manual\check_delegar.py
```

- Todo tiene que salir OK. Si "el hook anotó llamadas" sale MAL, el hook no está protegiendo.
- **Si algo sale MAL o Claude Code no acepta la sesión: no uses `/delegar`** (sáltate Jue 4). Guarda la salida y lo
  diagnosticamos. Solo valen arreglos que mantengan la carpeta separada; nunca darle tu carpeta.
- Abre tu Claude Code normal y comprueba que tu sesión sigue igual.

- [ ] Resultado: ______

### Jue 2 · Z4: ocultar ventanas

Los pasos de `docs\planes\Z4_PLAN.md`, sección 6 (unos 20 min): Bloc de notas maximizado, WhatsApp y Administrador de
tareas.

- [ ] Resultado: ______

### Jue 3 · Z3: oír una reunión

Con bocinas Realtek, no Bluetooth: `/silencio`, `/ventana`, `/escucha`, un video en español y Enter en la ventanita;
después, una reunión de prueba compartiendo pantalla.

- [ ] Resultado: ______

## Jueves 3 · con flag

Pon `"asia_2_0": true`.

### Jue 4 · `/delegar` en un repo de juguete (B6)

Solo si Jue 1 salió todo OK. Debe preguntar antes de lanzar, terminar con una rama `asia/delegado-*`, dar la
auditoría y **solo proponer** la fusión. Pon en el juguete un `.env` con un valor inventado: no debe aparecer en la
salida.

- [ ] Resultado: ______

### Jue 5 · Laboratorio (B7)

Abre una **terminal nueva** (winget añadió `gitleaks` al PATH) y escribe `/laboratorio`. Tarda unos 3 minutos.

- Una sola pregunta por la corrida, con las órdenes exactas. Responde "no" una vez y comprueba que no corre nada. La
  orden de `bandit` ahora es larga: nombra las carpetas y los archivos uno a uno y lleva `-x '<>'`.
- Con "sí", sin ninguna pregunta más, deben dar resultado `exposicion`, `ruff`, `bandit`, `gitleaks`,
  `detect-secrets`, `yamllint` y `mypy` (que ahora corre al final); ninguna en "desconocido" (salvo `gitleaks` si el
  repo tiene un `.gitleaksignore` en la raíz). `pip-audit` dice que su modo está desactivado.
- Abre el reporte en `docs\laboratorio\` (git ya lo ignora): debe decir qué carpetas dejó fuera, que `gitleaks` y
  `detect-secrets` no le hacen caso al repo, y qué se saltan solos `ruff` y `mypy`.
- Mira los hallazgos de `detect-secrets` fuera de `test/` (no se comprobaron uno por uno), en especial la
  "Private Key" de un parche de rea.

- [ ] Resultado: ______   Tiempo: ______

## Al terminar

- [ ] `config/settings.json` con `"asia_2_0": false`.

- Pega en el chat la tabla del martes y lo que saliera MAL.

## Decisiones tuyas que quedan

- **`pip-audit`:** activar sus modos, según Mié 6.

## Fuera de esta semana

| Qué                                                                                            | Por qué                                                                    |
| ----------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------- |
| `check_m --modo local` (10 tareas) y `check_m_agente --modo local` (B3)                     | se decide con los tiempos de Mar 1; 48 preguntas como mínimo y tú delante |
| Brave real (`check_aprender --real --motor brave`)                                            | pasó a 2.x (1-dic)                                                         |
| Lista de B8 (`B8_ACTIVACION.md`): batería de check_* y 3 pytest completos (~25 min cada uno) | primero tienen que pasar las de esta semana                                 |
| Pruebas con micrófono de 1.1 ("a fondo", primera `/buscar` en frío)                         | deuda de 1.1, no bloquean v2.0                                              |

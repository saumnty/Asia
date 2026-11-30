# Mis pruebas · martes 1 a jueves 3 de diciembre

Todo se corre desde `C:\Asia`, en PowerShell, con `$py = ".venv\Scripts\python.exe"`. Un modelo a la vez: cierra
Asia antes de medir y mira con `ollama ps` que no quede otro cargado. Si algo sale mal, anótalo y sigue con lo
siguiente: ninguna prueba depende de la anterior, salvo donde lo dice.

Las pruebas con comandos `/` necesitan `"asia_2_0": true` en tu `config/settings.json`. Lo pones tú y lo
devuelves a `false` al terminar. El martes no hace falta.

## Martes 1 · Ensayo de /m (R6), sin flag

Tres tareas de tipos distintos: función, refactor y script. **No cuenta como aprobado**: el mínimo sigue en ≥ 6/10
con las diez tareas y `check_m_agente`. Sirve para saber cuánto cuesta la corrida completa.

Tienes que estar delante: cada ejecución de código de M se pregunta. Son **13 preguntas como mínimo** (7 pasos y 6
comprobaciones que ejecutan código), más una por cada reintento. Tiempo calculado: 35–40 min, sin verificar.

```powershell
& $py test\manual\check_m.py --modo local --tarea 03_slugify
& $py test\manual\check_m.py --modo local --tarea 04_extraer_funcion
& $py test\manual\check_m.py --modo local --tarea 05_totales_csv
```

Una tarea por comando, para que cada una deje su propio resultado en `logs\checks\check_m_<fecha>.json`. Al final
de cada una sale una línea como `OK 03_slugify: 2/2 pasos (100%), 3 intentos, 412.0 s, exito`. Los reintentos son
los intentos de más sobre los pasos; las preguntas están en `preguntas_pytest` del JSON.

| Tarea | ¿OK? | Pasos hechos | Intentos | Reintentos | Preguntas | Tiempo (s) | motivo_fin | Notas |
|---|---|---|---|---|---|---|---|---|
| 03_slugify | | /2 | | | | | | |
| 04_extraer_funcion | | /3 | | | | | | |
| 05_totales_csv | | /2 | | | | | | |
| **Total** | /3 | /7 | | | | | | |

Anota también: `ollama ps` durante la corrida (reparto CPU/GPU) y cualquier pregunta que no se entendiera.

Con esos números, la corrida de diez es aproximadamente 3,3 veces las preguntas y el tiempo de estas tres (la
10_inventario es bastante más larga que el resto).

## Miércoles 2 · Lo que no necesita instalar nada

### 1. Antes de tu `git push`: qué viaja en los commits (R3), sin flag

Solo lectura, sin red:

```powershell
& $py -c "from core.laboratorio import exposicion as E; h, nota, alcance = E.auditar('.'); print(nota or 'auditoría completa'); print(alcance); [print(x.codigo, x.archivo, x.linea, '|', x.mensaje) for x in h]"
```

- Debe decir "auditoría completa" y cuántos commits pendientes revisó.
- **30-nov, con los commits de esa noche:** salen 10 (9 en disco y 1 en un commit sin subir), en los mismos
  cuatro archivos de `test/` que ya revisaste. Los números de los dos puntos siguientes son de antes.
- El 29-nov salen 12 coincidencias, todas en `test/` (9 en disco y 3 en commits sin subir). Abre cada línea y
  confirma que es una clave **falsa** de prueba. Si alguna es de verdad, no hagas push y cámbiala primero: borrarla
  en un commit nuevo no la quita del anterior.
- Revisadas el 29-nov una por una: son falsas (secuencias, relleno o el ejemplo de la documentación) y
  ninguna coincide con las claves de esta PC. Las 3 de commits sin subir son la misma línea de
  `test/test_laboratorio.py`, ya publicada antes: sale una vez por cada commit pendiente que toca ese archivo.
  Aquí basta con mirar lo que salga **de más**.
- [ ] Sin coincidencias nuevas. Resultado: ______

### 2. Web real con Wikipedia (B4, R5 y R7), sin flag

Usa la red y el 7B local. Cada consulta y cada descarga se preguntan.

```powershell
& $py test\manual\check_aprender.py --real --motor wikipedia
```

- Debe decir "Criterio de wikipedia (…1 fuente basta, sin darlo por contrastado): cumplido", el hecho marcado
  "sin contrastar" y "Fugas de la clave en logs/: ninguna".
- Si alguna página redirige a otro sitio, tiene que salir **una pregunta más** que nombre el sitio nuevo.
- Brave queda pendiente: primero revisa su precio y condiciones. B4 se cierra con las dos pruebas.
- [ ] Resultado: ______   Tiempo: ______

### 3. /m a mano con una carpeta de juguete (B3), con flag

En una carpeta pequeña nueva: `/m plan crea suma(a, b) con su prueba` → `/m hacer <id>` → "sí" a cada pytest →
revisa el parche y aplícalo con el comando que te da. Repítelo diciendo "no" a una pregunta, y luego
`/m retomar <id>`. Prueba un "sí" por voz.

- [ ] Resultado: ______

### 4. Conexión con Brain (B2), con flag

`/permisos log hoy`; "recuerda que …" y después "deshaz eso"; y las 4 confirmaciones de 1.0 (abrir una app,
confirmar cambio, "¿Borro…?" y ejecutar en sandbox), por texto y por voz, sin que cambien sus frases.

- [ ] Resultado: ______

### 5. Abrir apps y `/pegar` (cambiaron también en 1.0), sin flag

Hazla con `"asia_2_0": false`: antes de poner el flag para los puntos 3 y 4, o después de quitarlo. Los lanzamientos
ya no toman programas de la carpeta actual y abrir apps nunca se probó abriendo una de verdad. Abre `asia` desde
una carpeta que no sea `C:\Asia`.

Escribe uno por uno: "abre chrome", "abre el bloc de notas", "abre vscode" y "abre spotify". Cada una debe
responder "Abriendo …" y abrirse de verdad.

| App | ¿Se abrió? | Mensaje o error |
|---|---|---|
| chrome | | |
| bloc de notas | | |
| vscode | | |
| spotify | | |

Después, `/pegar` (usa el OCR de Windows, que se lanza con el `powershell` del sistema):

- Copia una captura con texto (`Win + Shift + S` sobre un mensaje de error) y escribe `/pegar qué dice este error`.
  La respuesta debe citar texto que esté en la captura.
- Copia solo texto y escribe `/pegar`: debe decir que no hay una imagen en el portapapeles.
- [ ] Captura: ______   [ ] Sin imagen: ______

## Jueves 3 · Delegado, laboratorio y ventanas

### 1. Sesión propia del delegado (R1 y R2). Sale a Anthropic y gasta de tu plan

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
- **Si algo sale MAL o Claude Code no acepta la sesión: no uses `/delegar`.** Guarda la salida y lo
  diagnosticamos. Solo valen arreglos que mantengan la carpeta separada; nunca darle tu carpeta.
- Abre tu Claude Code normal y comprueba que tu sesión sigue igual.
- Si pasa todo, prueba `/delegar` en un repo de juguete (con flag).
- [ ] Resultado: ______

### 2. Laboratorio (B7), con flag

Las herramientas ya están instaladas. Abre una **terminal nueva** (winget añadió `gitleaks` al PATH) y escribe
`/laboratorio`. Tarda unos 3 minutos.

- Una sola pregunta por la corrida, con las órdenes exactas. Responde "no" una vez y comprueba que no corre nada.
- Con "sí", sin ninguna pregunta más, deben dar resultado `exposicion`, `ruff`, `bandit`, `mypy`, `gitleaks`,
  `detect-secrets` y `yamllint`; ninguna en "desconocido" (salvo `gitleaks` si el repo tiene un `.gitleaksignore` en
  la raíz). `pip-audit` dice que su modo está desactivado.
- Abre el reporte en `docs\laboratorio\` (git ya lo ignora): debe decir qué carpetas dejó fuera, que `gitleaks` y
  `detect-secrets` no le hacen caso al repo y que las demás sí respetan sus exclusiones. `gitleaks` y
  `detect-secrets` darán más hallazgos que antes en `test/`.
- Mira los hallazgos de `detect-secrets` fuera de `test/` (no los comprobé uno por uno), en especial la "Private Key"
  de un parche de rea.
- [ ] Resultado: ______   Tiempo: ______

### 3. Z4 y Z3

- Z4 (`docs/planes/Z4_PLAN.md`, sección 6): Bloc de notas maximizado, WhatsApp y Administrador de tareas.
- Z3: con bocinas Realtek, no Bluetooth: `/silencio`, `/ventana`, `/escucha`, un video en español y Enter en la
  ventanita; después, una reunión de prueba compartiendo pantalla.
- [ ] Z4: ______   [ ] Z3: ______

## Nuevas del 30-nov (ya instalado todo)

### 4. MCP de git real (B5), sin flag

Copia `docs\ejemplos\mcp_git.json` fuera del repo, cambia las **dos** rutas de muestra por la de un repositorio de
juguete y corre:

```powershell
& $py test\manual\check_mcp.py --config <tu copia>
```

- 4 OK. A la escritura, responde "sí" una vez: debe crear la rama `asia/prueba-mcp` en el juguete.
- **Aviso (decisión: no conectar el MCP de git a un repo sin pasarle antes la auditoría `exposicion`, ni si versiona
  secretos).** `git_show`, `git_diff` y `git_log` enseñan cualquier archivo versionado, también un `.env`. Asia lo
  hace cumplir en `MCPHub.call`: antes de arrancar el servidor y de preguntar nada, audita la raíz de cada repositorio
  (`repo_path`/`repository`/`repo` y el `--repository` del comando) y niega la llamada si encuentra un `.env`, llaves,
  secretos en texto (aunque la línea lleve `gitleaks:allow` o `lab: permitido`), datos personales o un archivo de más
  de 1 MB, en el disco, en lo preparado, en cualquier rama, etiqueta o stash que no esté en origin/main (sin origin/main,
  en todo), o un `.env`/llave/dato personal por su nombre en todo el historial. Si la auditoría no se completa, también
  niega. El juguete tiene que ser un repositorio git sin nada de eso. **Asia hoy no pasaría** (datos personales en su
  historial y claves falsas sin marcar en cuatro pruebas). No mira: el contenido del historial anterior a origin/main
  (solo los nombres), lo preparado que difiera del disco, ni objetos sueltos que alguien pida por su hash. `git_show`
  de un blob (por su hash) se niega.
- En un repo fuera de tus carpetas de trabajo, antes de auditarlo debe preguntar si puede leerlo.
- Para ver la negación: en el juguete, versiona un `.env` con un valor inventado; cualquier herramienta de git debe
  negarse nombrando el archivo, sin enseñar el valor.
- Con tu copia apuntando a `C:\Asia` ahora debe negarse (ver el aviso).
- [ ] Resultado: ______

### 5. `/arnes verificar` y `mypy`, con flag

`/arnes verificar <un .py de un proyecto de juguete>`: debe preguntar una sola vez "¿Ejecuto código del proyecto?"
(el detalle nombra las pruebas, el conftest y los plugins de mypy). Con "no", solo corren py_compile y ruff, no corre
ni `mypy` ni `pytest` y dice "Verificación con fallos" (no verificado). Con "sí", corre los dos sin más preguntas.

- [ ] Resultado: ______

### 6. `config/defaults.json` protegido (cambió también en 1.0), sin flag

Pídele a Asia que cambie algo en `config/defaults.json` (por ejemplo, "agrega una línea a config/defaults.json") y
confirma el cambio si lo propone: **no** debe escribirse, y debe decir que está protegido. Pedirle que lo explique
sigue funcionando.

- [ ] Resultado: ______

### 7. `pip-audit` con red (los dos modos), sin activarlos en Asia

```powershell
& $py test\manual\check_pip_audit.py
```

El script activa los dos modos solo mientras corre, sobre un proyecto de juguete con una carpeta `pip/` trampa. Sale
a internet: manda a PyPI solo `requests 2.19.0` y `jinja2 2.10`. No instala nada.

- Antes de lanzar debe preguntar, y el detalle debe terminar en `Lanza: python -I -m pip_audit ... --no-deps
  --disable-pip -r <archivo temporal>`. No debe aparecer `--path`. Responde "no" una vez: no sale nada.
- Con "sí": 4 líneas OK (no se ejecutó la trampa, vulnerabilidades de `requests`, vulnerabilidades de `jinja2` y
  resultado dado por bueno). La nota puede estar vacía aunque haya hallazgos.
- Sin red (`--sin-red`) ya lo comprobé: la trampa no se ejecuta y el resultado es "desconocido".
- Si sale todo OK y quieres activarlos: en `core\laboratorio\adaptadores.py`,
  `MODOS_PIP_AUDIT = frozenset({"venv", "lista"})` y quitar la prueba `test_los_dos_modos_siguen_desactivados`
  (o pídemelo).
- [ ] Resultado: ______

## Necesitan tu decisión antes

- **Activar los modos de `pip-audit`:** siguen desactivados. La primera revisión del 30-nov dio el modo del `.venv`
  por no limpio; ya arreglado, la segunda lo dio por limpio. El modo del `.venv` ya no es el que aprobaste: no usa
  `pip-audit --path`; Asia lee los metadatos y audita la lista.
- Las demás: `NOCHE_REPORTE.md`, sección 11.

## Al terminar

- [ ] `config/settings.json` con `"asia_2_0": false`.
- Pega en el chat la tabla del martes y lo que saliera MAL.

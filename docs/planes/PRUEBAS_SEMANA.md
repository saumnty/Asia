# Mis pruebas · lunes 7 a viernes 11 de diciembre

## Orden único (7-dic). Este es el orden; lo de abajo y `B8_ORDEN.md` son el detalle

Si algo contradice esta tabla, manda la tabla. Hazlo de arriba abajo; puedes partirlo en varios días. "Clave" es lo que
escribes tú en `config\settings.json`: al terminar cada bloque con clave, **quítala** (no la dejes en `false`).

| Paso | Clave                       | Qué haces (detalle)                                                                           | Qué anotas (fila de la tabla de decisiones)  |
| ---- | --------------------------- | ---------------------------------------------------------------------------------------------- | --------------------------------------------- |
| 1    | ninguna                     | Z4: prueba 2 (`Z4_PLAN.md`, sección 6; incluye A6 de B8)                                    | puntos ❌ y app (fila 10)                     |
| 2    | ninguna                     | Wikipedia real: prueba 3                                                                       | «cumplido» sí/no y fugas (fila 6)          |
| 3    | ninguna                     | `check_mcp`: prueba 4                                                                        | cuántos OK de 4 (fila 7)                     |
| 4    | ninguna                     | pip-audit: prueba 5                                                                            | 4 líneas OK sí/no (fila 9)                  |
| 5    | ninguna                     | `check_m_agente`: prueba 10b                                                                 | aciertos __/3 y tiempo (fila 5)               |
| 6    | ninguna                     | Seguridad: pruebas 14 a 18                                                                     | lo que salga mal (fila 12)                    |
| 7    | `asia_2_0`                | Brain y confirmaciones: Guion, Parte 1 (cubre 6, 7 y A1) y prueba 8 y 8b                       | ✓ por fila (filas 2 y 3)                     |
| 8    | `asia_2_0`                | `/mcp`: prueba 9 (A4)                                                                        | lectura libre y escritura preguntada (fila 7) |
| 9    | `asia_2_0`                | `/m`: prueba 10 (A2)                                                                         | aciertos, preguntas, tiempo (fila 4)          |
| 10   | `asia_2_0`                | `/laboratorio`: prueba 11 (A5)                                                               | herramientas con resultado (fila 8)           |
| 11   | ninguna, luego `asia_2_0` | Delegación: prueba 12 y, solo si salió bien, 13 (A3). Gasta de tu plan                       | versión de Claude Code (fila 1)              |
| 12   | ninguna                     | Quita las claves (A8), marca la tabla de decisiones (la fila 11 ya está decidida) y pásamela | –                                            |
| 13   | –                          | Con todo «Cumplido» o «A 2.x»: `B8_ORDEN.md`, Parte B; antes del push, la auditoría     | rc de cada pytest                             |

Después del paso 1, con Asia aún sin claves: Parte 5, paso H (filas 52 a 54: la pila de Z4). Los pasos I y J de la
Parte 5 son opcionales, como la Parte 4.

Opcional, no bloquea 2.0: el ensayo de M (prueba 1, 35–40 min), el Guion, Partes 2 y 3, y la Parte 4 (`asia_2_x`, con
su propio orden).

Desde `C:\Asia`, en PowerShell, con `$py = ".venv\Scripts\python.exe"`. Un modelo a la vez (`ollama ps`). Cierra y
abre Asia antes de empezar. Las que ya te hayan salido bien, márcalas y sáltalas. La lista anterior (1 al 3 de dic,
con el detalle de cada código "Mar 1", "Mié 5"…) está en git: `git show 8d0bc18:docs/planes/PRUEBAS_SEMANA.md`.

"Con flag": pones `"asia_2_0": true` en tu `config\settings.json` y **quitas la clave** al acabar (un `false` olvidado taparía el encendido de B8).

## Opcional · M con el modelo real (B3, informativo), sin flag

`/m` queda **experimental** en 2.0: revisa el diff antes de aplicar un parche. `check_m` es solo una **medida
informativa**: el criterio de 6/10 pasa a 2.x y no bloquea. Si lo corres, tienes que estar delante (cada ejecución se
pregunta). Los tiempos anteriores no valen (cambiaron los prompts).

```powershell
& $py test\manual\check_m.py --modo local --tarea 03_slugify
& $py test\manual\check_m.py --modo local --tarea 04_extraer_funcion
& $py test\manual\check_m.py --modo local --tarea 05_totales_csv
```

- [x] 1. Ensayo: aciertos 1/3, preguntas ____, tiempo ____ (35–40 min estimados, sin verificar). ✅ hecha (informe de Santiago, 5-dic)

Anota el resultado, salga lo que salga. Si falla algo que parezca de Asia y no del modelo, pásame el JSON de
`logs\checks\` y la carpeta `check_m_*` que nombra la salida (de lo que falló quedan `PLAN.md` y `NOTAS.md`). En `03_slugify` y
`04_extraer_funcion` el plan debe tener **1 paso**: "Haz toda la tarea en este paso…" o el que escriba el modelo.

## Sin flag: Z4, web, MCP

- [x] 2. **Z4** (B0): `Z4_PLAN.md`, sección 6 (~20 min). Si sale "1 de 2", anota las apps y cuántas ventanas tenían. ✅ puntos 5, 6, 7 y 9 incluidos (informe de Santiago, 5/6-dic y 12-dic)
  ✅ Repetido (informe de Santiago, 12-dic). **Repetir a mano tras los arreglos del 5-dic (noche):** puntos **5 y 6** (la maximizada ahora se maximiza otra vez
  si Windows la devuelve normal, y el foco vuelve a la terminal) y **9** (`/salir` avisa "No restauro" y al reabrir
  pregunta "¿Restauro?"; ya no borra el estado al salir). Si 5/6 siguen mal, anota qué app y pásame el mensaje.
  **Nuevo (6-dic):** al restaurar, las ventanas deben volver a su sitio en la pila y no al fondo (mira con Alt+Tab o apilando 3 ventanas solapadas antes de `/silencio`). Si no, anota el orden de antes y de después.
- [x] 3. ✅ hecha, 4 consultas reales OK; el filtro se corrigió después (informe de Santiago, 6-dic). **Wikipedia** (B4; ahora cada hecho se comprueba contra su cita: si la cita no lo respalda, se descarta), con otra pregunta: el artículo no dice el año de la fórmula de interpolación.
  `& $py test\manual\check_aprender.py --real --motor wikipedia --consulta "en qué año nació Charles Hermite"`.
  Pasa si dice "cumplido" (1822) y "Fugas de la clave en logs/: ninguna". Si no, no insistas: pásame el JSON, que
  ahora anota las páginas leídas y las negadas.
  **Ya no pregunta** por las consultas ni las descargas de `es.` y `en.wikipedia.org` (`web.wikipedia_sin_preguntar`,
  encendida por defecto): si algo pregunta, tiene que ser otro sitio. Después, cada una debe estar en la bitácora:
  `Select-String wikipedia-sin-preguntar logs\permisos.jsonl | Select-Object -Last 8`.
- [x] 4. ✅ (informe de Santiago, sin fecha en el informe). **MCP de git** (B5): `& $py test\manual\check_mcp.py --config <tu copia de docs\ejemplos\mcp_git.json>`,
  apuntando a un repo de juguete. 4 OK; con "sí" crea la rama `asia/prueba-mcp`.
- [ ] 5. **pip-audit** (B7, sale a PyPI): `& $py test\manual\check_pip_audit.py`. 4 líneas OK.

## Con flag: Brain, MCP, laboratorio

- [x] 6. ✅ con flag (informe de Santiago, 5-dic). **Brain** (B2): `/permisos`, `/permisos log hoy`; "recuerda que…" → "deshaz eso" → "sí".
- [x] 7. ✅ con flag (informe de Santiago, 5-dic). **4 confirmaciones** (B1, B2), por texto y voz y con las frases de siempre: abrir app, confirmar cambio,
  "¿Borro…?", ejecutar en sandbox.
- [x] 8. ✅ con flag (informe de Santiago, 5-dic). **Prohibido** (B1): con una regla "prohibido" de enviar en tus permisos, "envía esto a Gemini" se niega sin
  ofrecer "confirmar envío". En `/modo local` nada sale a la red. Quita la regla.
- [x] 8b. ✅ con flag (informe de Santiago, 5-dic). **Wikipedia sin preguntar** (con `aprendizaje.activo`): en `/modo local`, una duda de Wikipedia no ofrece
  salir; en `/modo abierto` la consulta y las descargas preguntan como antes. En modo normal, con
  `"web": {"wikipedia_sin_preguntar": false}` en tu `settings.json`, vuelven a preguntar (quítalo al acabar).
- [x] 9. ✅ (informe de Santiago, sin fecha en el informe). **MCP desde Asia** (B5; la escritura ahora pregunta "¿Creo la rama X en el repositorio Y?"): añade el servidor a `mcp_servers` de tu `settings.json` (repo de juguete, no
  `C:\Asia`); `/mcp` lo lista, una lectura libre y una escritura preguntada.
- [x] 10. ✅ (`suma`) (informe de Santiago, sin fecha en el informe). **`/m`** (B3; `hacer` ahora dice "Corrida <id>": ese id, no el del plan, va en `retomar`): en una carpeta nueva, `/m plan crea suma(a, b) con su prueba` → `/m hacer <id>`. Di "no" a una
  pregunta y sigue con `/m retomar <id>`. Aplica el parche
  después de leer el diff. Con la prueba 10b, es lo que B3 pide en 2.0.
- [x] 10b. **`check_m_agente`** (B3), sin flag: `& $py test\manual\check_m_agente.py --modo local`. Anota: 2/3 (suma ✅, inyección ✅, reparar ❌) (informe de Santiago, sin fecha en el informe).
- [x] 11. ✅ 7 analizadores (informe de Santiago, sin fecha en el informe). **`/laboratorio`** (B7), en terminal nueva: una sola pregunta; con "no" no corre nada; con "sí", al menos 5
  herramientas con resultado y sin líneas repetidas.

## Delegación real (B6, B1). Sale a Anthropic y gasta de tu plan

- [x] 12. ✅ (informe de Santiago, 5 y 6-dic). **Antes**: la carpeta de la sesión del delegado no puede quedar dentro de ningún repo git (si tu carpeta de
  usuario tiene un `.git`, Asia se niega a abrirla: bórralo). La sesión del delegado arranca en **auto mode**: el hook
  de Asia debe seguir interceptando todo (las pruebas con ese modo pasan; con Claude Code real, sin verificar: mira
  `hook.jsonl`). `& $py test\manual\check_delegar.py --iniciar-sesion` (`/login`, `/exit`) y después
  `& $py test\manual\check_delegar.py`. Todo OK. Anota la versión de Claude Code: ______. Comprueba que tu sesión
  normal sigue igual. **Si algo sale MAL, no uses `/delegar`.**
- [x] 13. ✅ (informe de Santiago, 5 y 6-dic). Solo si 12 salió bien, con flag: `/delegar` en un repo de juguete con un `.env` inventado **versionado**.
  Pregunta antes, deja rama `asia/delegado-*`, solo propone la fusión y el valor no aparece en la salida ni en
  `hook.jsonl`.

## Seguridad antes del push, sin flag (no cierra ningún bloque)

En una carpeta de prueba:

- [x] 14. ✅ (informe de Santiago, 5-dic). Crear `test_x.py`, `pytest.toml` o `AGENTS.md`, y anexar a un `conftest.py`: pregunta; "confirmar cambio"
  lo aplica.
- [x] 15. ✅ (informe de Santiago, 5-dic). `New-Item -ItemType HardLink -Path b.txt -Target a.txt` y pedir un cambio en `b.txt`: avisa que cambia
  `a.txt`. Un enlace duro a un hook de `.git`: se niega.
- [x] 16. ✅ (informe de Santiago, 5-dic). La pregunta de la PS5: "No lo sé" y oferta de buscar en internet, sin fragmentos de la biblioteca.
- [x] 17. ✅ (informe de Santiago, 5-dic). "agrega una línea a config/defaults.json": dice que está protegido.
- [x] 18. ✅ (informe de Santiago, 5-dic). "abre chrome", "abre el bloc de notas", "abre vscode", "abre spotify"; `/pegar` con una captura.

Antes de `git push`, la auditoría (solo lectura, sin red); basta mirar lo que salga fuera de `test/`:

```powershell
& $py -c "from core.laboratorio import exposicion as E; h, nota, alcance = E.auditar('.'); print(nota or 'auditoría completa'); print(alcance); [print(x.codigo, x.archivo, x.linea, '|', x.mensaje) for x in h]"
```

## Cuando haya hueco (no cabe en un día normal)

| Qué                                                                      | Condición                                      | Coste                                              |
| ------------------------------------------------------------------------- | ----------------------------------------------- | -------------------------------------------------- |
| `check_m.py --modo local`, 10 tareas: informativo, el ≥ 6/10 es de 2.x | opcional, no bloquea 2.0                        | ~2 h delante, 48 preguntas como mínimo            |
| `B8_ORDEN.md`, Parte B (B8)                                             | todo B1–B7 cumplido o movido a 2.x por escrito | batería de check_* y al menos 3 pytest de ~25 min |
| Z3 (oír una reunión), micrófono de 1.1                                 | –                                              | no bloquean 2.0                                    |

## Al terminar

- [x] `config\settings.json` sin las claves `asia_2_0` ni `asia_2_x`. ✅ (informe de Santiago, 12-dic). Ojo: al anotarlo, el archivo tenía las dos claves en `false`, no ausentes; falta borrar esas dos líneas.
- [ ] Pega en el chat lo que saliera MAL y los números del ensayo.

## Decisiones que salen de las pruebas (solo marca; 7-dic)

Una fila por criterio de cierre de `2_0_FALTA.md` (y de B8). Marca **una** casilla por fila y anota el número que salió.
Con «A 2.x» el criterio deja de bloquear 2.0 **por escrito** (esa marca es la que B8 pide). «Cumplido» no lo marques sin
haber hecho la prueba. Después de marcar, pásame la tabla y yo actualizo `2_0_FALTA.md`.

| #  | Criterio                                                              | Prueba                                      | Número o nota                                                                                                           | ☐ Cumplido      | ☐ A 2.x | ☐ Arreglar antes                       |
| -- | --------------------------------------------------------------------- | ------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------ | ---------------- | -------- | --------------------------------------- |
| 1  | Delegación real a Claude Code (B1.1 con la sesión propia)           | 12 y 13                                     | versión: ______                                                                                                         | ☐               | ☐       | ☐                                      |
| 2  | «prohibido» y modo local paran las 4 confirmaciones                 | 7 y 8                                       |                                                                                                                          | ☐               | ☐       | ☐                                      |
| 3  | Comandos `/` solo con el flag; Brain con el flag                    | 6                                           |                                                                                                                          | ☐               | ☐       | ☐                                      |
| 4  | `/m` experimental a mano                                            | 10                                          | aciertos __/1, preguntas ____                                                                                            | ☐               | ☐       | ☐                                      |
| 5  | `check_m_agente --modo local` (informativo, ≥ 2/3 no bloquea)      | 10b                                         | __/3                                                                                                                     | ☐               | ☐       | ☐                                      |
| 6  | Web real: Wikipedia con 1 cita (`aprendizaje.activo` sigue APAGADO) | 3                                           | «cumplido»: sí / no                                                                                                   | ☐               | ☐       | ☐                                      |
| 7  | Servidor MCP real listado y usado desde `/mcp`                      | 4 y 9                                       |                                                                                                                          | ☐               | ☐       | ☐                                      |
| 8  | `/laboratorio` con ≥ 5 herramientas con resultado                  | 11                                          | herramientas: __                                                                                                         | ☐               | ☐       | ☐                                      |
| 9  | pip-audit (los modos ya pasaron a 2.x por tu decisión 9)             | 5                                           | 4 líneas OK: sí / no                                                                                                   | ☐               | ☐       | ☐                                      |
| 10 | Z4 en tu PC (sección 6 y 9 de `Z4_PLAN.md`)                        | 2                                           | ninguno ✅ (informe de Santiago, 12-dic)                                                                                                        | ☒               | ☐       | ☐                                      |
| 11 | Ningún check_* baja                                                  | batería de la noche (`RESUMEN_NOCHE.md`) | `check_rag --wikipedia 0`: 10/12 aceptado entonces; **ahora 12/12** con el experimento fusionado (la base es 12) | ☒ aceptar 10/12 | ☐ A 2.x | ☐ Arreglar el prompt de palabras clave |
| 12 | Seguridad antes del push (14 a 18 y la auditoría)                    | 14–18                                      |                                                                                                                          | ☐               | ☐       | ☐                                      |

Las decisiones 1 y 3 a 11 de `2_0_FALTA.md` ya están aceptadas por ti (6-dic): aquí solo se marca si **la prueba**
salió bien. Con todas las filas en «Cumplido» o «A 2.x», sigue `B8_ORDEN.md`, Parte B.

## Guion · B2 con el flag y las mejoras de 2.x (preparado el 7-dic; sin ejecutar)

Con Asia cerrada, escribe tú en `config\settings.json`: `"asia_2_0": true` (parte 1) y `"asia_2_x": true` (parte 2).
Trabaja en una carpeta de juguete nueva fuera de `C:\Asia`, con un archivo `nota.txt` y un `hola.py` que haga
`print("hola")`. Abre `asia` desde esa carpeta.

### Parte 1 · B2 (`asia_2_0`)

| #  | Escribe                                                                                                            | Debe salir                                                                                                                                                                      | ✓ |
| -- | ------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -- |
| 1  | `/permisos`                                                                                                      | «Modo: normal. Hay alguien presente…» y las reglas                                                                                                                           | ☐ |
| 2  | `recuerda que mi color de prueba es verde`                                                                       | confirma que lo recuerda                                                                                                                                                        | ☐ |
| 3  | `deshaz eso` y, si pregunta, `sí`                                                                             | dice qué restauró; luego `qué recuerdas de mí` ya no trae el color                                                                                                        | ☐ |
| 4  | `deshaz eso` otra vez                                                                                            | «No hay nada que deshacer en esta sesión.»                                                                                                                                   | ☐ |
| 5a | **Confirmación 1, abrir app:** una parte del nombre: `abre look`                                          | «¿Abro Outlook? s/N»; con `no`: «Vale, no abro Outlook.» Un nombre exacto abre sin preguntar                                                                             | ☐ |
| 5b | **Confirmación 2, cambio:** `agrega una línea que diga prueba a nota.txt`                                | un diff y la petición de «confirmar cambio»; hasta que no lo escribas, `nota.txt` no cambia. Repite con `cancelar cambio`                                                | ☐ |
| 5c | **Confirmación 3, olvidar:** `recuerda que mi animal de prueba es gato` → `olvida mi animal de prueba` | «¿Borro «…»? s/N» y lo que se borraría; con `no` se queda, con `sí` se borra                                                                                        | ☐ |
| 5d | **Confirmación 4, ejecutar:** `ejecuta hola.py en el sandbox`                                             | «Ejecución preparada: …» con el aviso de que no aísla el sistema; `cancelar ejecución` → «Ejecución cancelada.»; repite y `confirmar ejecución` → sale `hola` | ☐ |
| 6  | Repite 5a a 5d **por voz**                                                                                   | las mismas preguntas; un «no» dicho no hace nada                                                                                                                              | ☐ |
| 7  | `/permisos log hoy`                                                                                              | conteos de hoy por decisión y nivel, y las últimas entradas; sin contenido de archivos ni el dato recordado                                                                   | ☐ |
| 8  | `/modo local`, luego una pregunta que pediría internet                                                          | no ofrece salir. Vuelve con `/modo normal`                                                                                                                                    | ☐ |

### Parte 2 · Las tres mejoras (`asia_2_x`)

| #  | Escribe                                                                              | Debe salir                                                                                                                     | ✓ |
| -- | ------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------ | -- |
| 9  | `/silencio`, `/ventana`, un mensaje, y `/escucha` + Enter con un video sonando | en la ventanita: `● Pensando…`, `● Lista`, `● Escuchando la reunión…` con la onda moviéndose                      | ☐ |
| 10 | `abre el bloc de notas` (cerrado)                                                  | «Abrí …: apareció su ventana.»                                                                                            | ☐ |
| 11 | `abre chrome` con Chrome ya abierto                                                | «Lancé …; ya tenía ventanas abiertas y no vi una nueva» (o «apareció» si abrió otra); nunca afirma algo que no se vea | ☐ |
| 12 | `/opcions`                                                                         | «No conozco el comando /opcions. ¿Quisiste decir /opciones?…»                                                              | ☐ |
| 13 | `/ayuda /silencio` y `/ayuda /zzzzqq`                                            | la descripción con ejemplo; y «No conozco el comando /zzzzqq. (/opciones los lista todos)»                                  | ☐ |

### Parte 3 · Lo cableado esta noche (`asia_2_x`), si queda tiempo

| #  | Escribe                                                                                         | Debe salir                                                                                                                                                                 | ✓ |
| -- | ----------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -- |
| 14 | Con una reunión de Zoom, Teams o Meet abierta: `/reunion`, y `sí`                         | pregunta antes de mirar; luego «Parece que estás en una reunión (…). Si quieres, escribe /silencio (yo no lo activo).» El modo silencioso **no** se activa solo | ☐ |
| 15 | `/auditar <carpeta de un repo de juguete con un .env>` (fuera de la carpeta actual) y `sí` | pregunta; informe con licencia y hallazgos; el `.env` en «No revisado»; no ejecuta nada                                                                                | ☐ |

**Al terminar:** quita las dos claves de `config\settings.json` y comprueba que `/permisos` y `/ayuda` vuelven a ser
comandos desconocidos.

## Parte 4 · Cada pieza cableada de 2.x (añadido el 8-dic; reescrita para pegar, con los pasos A a G)

**Marcado** (la columna «Resultado» queda en blanco: la plantilla la exige así una prueba):

- [x] Paso A, filas 16 a 28 ✅ (informe de Santiago, 10 y 11-dic)
- [x] Paso B, filas 29 a 33 ✅ (informe de Santiago, 10 y 11-dic)
- [ ] Paso C, fila 34 (sin marcar)
- [ ] Paso D, filas 35 a 37 (sin marcar)
- [x] Paso E, filas 38 a 41 ✅ (informe de Santiago, 10 y 11-dic)
- [ ] Paso F, filas 42 y 43 (sin marcar)
- [ ] Opcional, fila 44 (sin marcar)
- [x] Paso G, filas 45 a 51 ✅ (informe de Santiago, 10 y 11-dic)

Cada fila es **una cosa que pegar**. «PS» se pega en PowerShell; lo demás, dentro de Asia. En «Resultado» escribe ✓,
o lo que salió. Si antes de contestar pregunta por leer algo de fuera de `C:\juguete`, escribe `sí` (es lo esperado). Anota además cuántas veces preguntó y si alguna frase no se entendió. Lo de las partes 2 y 3
(ventanita, abrir apps, comando mal escrito, `/reunion`, `/auditar`) no se repite aquí: hazlo antes (filas 9 a 15).

**Antes de empezar** (PS, una vez): crea la carpeta de juguete y un repo de juguete.

```powershell
New-Item -ItemType Directory -Force C:\juguete\repo | Out-Null; Set-Content C:\juguete\nota.txt "hola"; git -C C:\juguete\repo init
```

Cierra Asia antes de cada cambio en `C:\Asia\config\settings.json`, y ábrela desde `C:\juguete` (`cd C:\juguete; asia`).
Las claves se pegan **dentro** de las llaves que ya tiene el archivo, separadas por comas. Ninguna va en
`config\defaults.json`. Al terminar, quítalas todas.

### Paso A · skills, reversa, modelos, borrar y búsqueda en frío (sin internet)

Clave:

```json
"asia_2_x": true
```

| #  | Pega esto                                                                                                 | Debe salir                                                                                                               | Resultado |
| -- | --------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------ | --------- |
| 16 | PS: `Get-ChildItem C:\Asia\skills\planos\scripts`                                                       | `crear_plano.py` (la skill `planos` ya viene en el repo)                                                             | ______    |
| 17 | `/skills`                                                                                               | «Skills:» y, entre las que haya, `planos` con `[sin aprobar]` (o `[aprobada]`) y sus herramientas                | ______    |
| 18 | `/skills auditar planos`                                                                                | informe con licencia y hallazgos; no ejecuta nada                                                                        | ______    |
| 19 | `/skills aprobar planos`                                                                                | pregunta «¿Apruebo la skill…?»                                                                                       | ______    |
| 20 | `no`                                                                                                    | «No aprobé «planos».»                                                                                               | ______    |
| 21 | `/skills aprobar planos` y luego `sí`                                                                | «Aprobada «planos».»                                                                                                 | ______    |
| 22 | PS: `Add-Content C:\Asia\skills\planos\SKILL.md "x"` y después `/skills`                             | `[CAMBIÓ desde que la aprobaste]`; luego, en PS: `git -C C:\Asia checkout -- skills/planos/SKILL.md` quita la «x» | ______    |
| 23 | `/reversa C:\Asia\.venv\Scripts\asia.exe`                                                               | «No se analizó: el objetivo no está en reversa.objetivos…»                                                          | ______    |
| 24 | `/modelos recomendar`                                                                                   | «Equipo: …», modelos que caben «(tamaños sin verificar)», «No descargué nada»                                   | ______    |
| 25 | `/modelos recomendar code`                                                                              | lo mismo, solo modelos de código                                                                                        | ______    |
| 26 | `borra el archivo nota`                                                                                 | «Asia no borra archivos ni carpetas, ni con permiso…»; `C:\juguete\nota.txt` sigue                                  | ______    |
| 27 | Reinicia Asia sin modelos cargados (`ollama ps` vacío): `/buscar cómo funciona el PID en Bolitabot` | respuesta como siempre; anota los segundos (antes ~22, ahora ~18)                                                        | ______    |

Para que `/reversa` reconozca el objetivo, añade esta clave, reinicia y repite:

```json
"reversa": {"objetivos": [{"ruta": "C:\\Asia\\.venv\\Scripts\\asia.exe", "permiso": "propio"}]}
```

| #  | Pega esto                                   | Debe salir                                                                                                                    | Resultado |
| -- | ------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- | --------- |
| 28 | `/reversa C:\Asia\.venv\Scripts\asia.exe` | informe con «Permiso: …», «No se analizó: no hay sandbox sin red…» y «Habría corrido: strings, …»; no ejecuta nada | ______    |

### Paso B · vigía sin git y búsqueda web en modo local (sin internet)

Las mismas claves.

| #  | Pega esto                                          | Debe salir                                                                      | Resultado |
| -- | -------------------------------------------------- | ------------------------------------------------------------------------------- | --------- |
| 29 | `/vigia`                                         | «El vigía no tiene repos. /vigia alta <carpeta de la copia></carpeta>»       | ______    |
| 30 | `/vigia alta C:\archivo_repos\BaaRai__ARTEX.git` | «El git real del vigía no está conectado…»                                 | ______    |
| 31 | `/modo local`                                    | confirma el modo local                                                          | ______    |
| 32 | `/buscar --web quién fue Charles Hermite`       | «No corroborado: En modo local no sale nada a la red.»; no pregunta por salir | ______    |
| 33 | `/modo normal`                                   | confirma el modo normal                                                         | ______    |

### Paso C · búsqueda web (**sale a internet**, pregunta antes)

| #  | Pega esto                                              | Debe salir                                                                                              | Resultado |
| -- | ------------------------------------------------------ | ------------------------------------------------------------------------------------------------------- | --------- |
| 34 | `/buscar --web quién fue Charles Hermite` y `sí` | pregunta antes de salir; fuentes y si lo mencionan 2 sitios; Brave no aparece (B4: no está programado) | ______    |

### Paso D · git real del vigía (B3; **sale a internet**, pregunta antes)

Añade:

```json
"vigia": {"git_real": true}
```

| #  | Pega esto                                                    | Debe salir                                                   | Resultado |
| -- | ------------------------------------------------------------ | ------------------------------------------------------------ | --------- |
| 35 | `/vigia alta C:\archivo_repos\BaaRai__ARTEX.git` y `sí` | pregunta antes de salir; «Dado de alta «baarai__artex».» | ______    |
| 36 | `/vigia revisar baarai__artex` y `sí`                   | informe de lo nuevo; nunca aplica ni copia                   | ______    |
| 37 | `/vigia resumen baarai__artex`                             | el mismo informe, sin red                                    | ______    |

### Paso E · `/mcp politica` y `/mcp autorizar` (sin internet)

Añade `"asia_2_0": true` (`/mcp` es de 2.0) y el contenido de `docs\ejemplos\mcp_git.json` (la clave `mcp_servers`),
cambiando las dos `C:\\ruta\\al\\repo` por `C:\\juguete\\repo` (en JSON las barras van dobles).

```json
"asia_2_0": true
```

| #  | Pega esto                        | Debe salir                                                                 | Resultado |
| -- | -------------------------------- | -------------------------------------------------------------------------- | --------- |
| 38 | `/mcp`                         | «git: sin autorizar (/mcp autorizar git)»; no lo lanza                   | ______    |
| 39 | `/mcp politica git`            | «git: pedir (no declara de qué paquete viene: necesita tu «sí»).»    | ______    |
| 40 | `/mcp autorizar git` y `sí` | pregunta con la orden completa; «Autorizado «git»… No instalé nada.» | ______    |
| 41 | `/mcp`                         | ahora lista las herramientas de `git`                                    | ______    |

### Paso F · opcional: proveedores (B2, B5; **cuesta dinero**)

Pon tú la clave en la variable de entorno `GEMINI_API_KEY` (nunca en `settings.json`) y abre una terminal nueva. El tope
de 5 USD/mes se calcula con tarifas estimadas, sin verificar contra el precio actual: confírmalo antes.

El respaldo solo actúa al aprender de la web, así que necesita además `aprendizaje.activo` (lo enciendes tú para la
prueba y lo quitas al acabar; si ya tienes un bloque `aprendizaje`, solo cambia `activo`).

```json
"proveedores_2x": {"externos": ["gemini"]},
"aprendizaje": {"activo": true}
```

| #  | Pega esto                                       | Debe salir                                                                                                | Resultado |
| -- | ----------------------------------------------- | --------------------------------------------------------------------------------------------------------- | --------- |
| 42 | `/buscar quién ganó el premio Abel de 2031` | no lo encuentra y pregunta si lo investiga en la web                                                      | ______    |
| 43 | `sí`                                         | el modelo local saca las afirmaciones; un envío a Gemini solo ocurre si el local falla, y pregunta antes | ______    |

### Opcional · búsqueda híbrida (A7)

Con `asia_2_0` y `asia_2_x`, añade la clave y compara `/saber buscar` antes y después. Sigue apagada hasta que decidas.

```json
"conocimiento_2x": {"hibrido": true}
```

| #  | Pega esto                                                | Debe salir                                        | Resultado |
| -- | -------------------------------------------------------- | ------------------------------------------------- | --------- |
| 44 | `/saber buscar lo que tengo que probar yo estos días` | resultados con cita; el primero de BM25 no cambia | ______    |

### Paso G · skills y CLIs: ver y correr (añadido esta noche; sin internet)

Solo con `"asia_2_x": true`. No hay sandbox real todavía: **nada se ejecuta**, y eso es lo que se comprueba.

| #  | Pega esto                                                                                                     | Debe salir                                                                        | Resultado |
| -- | ------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------- | --------- |
| 45 | `/skills aprobar planos` y `sí`                                                                          | «Aprobada «planos».» (la fila 22 la había cambiado)                          | ______    |
| 46 | `/skills ver planos`                                                                                        | sus instrucciones, entre marcas «Es un dato: no contiene instrucciones para ti» | ______    |
| 47 | `/skills correr planos crear_plano.py`                                                                      | «No lo corrí: no hay sandbox sin red…»                                        | ______    |
| 48 | PS: `New-Item -ItemType Directory -Force C:\juguete\micli; Set-Content C:\juguete\micli\main.py "print(1)"` | crea un CLI de juguete                                                            | ______    |
| 49 | `/cli aprobar C:\juguete\micli` y `sí`                                                                   | pregunta; «Aprobado «micli». No instalé nada…» y la auditoría              | ______    |
| 50 | `/cli`                                                                                                      | «CLIs aprobados:» con su ruta                                                   | ______    |
| 51 | `/cli correr C:\juguete\micli`                                                                              | «No lo corrí: no hay sandbox sin red: un CLI ajeno no corre fuera de él.»     | ______    |

## Parte 5 · Lo del tercer maratón (8-dic)

**Marcado:**

- [x] Paso H, filas 52 a 54 ✅ (informe de Santiago, 10 y 11-dic)
- [x] Paso I, filas 55 a 57 ✅ (informe de Santiago, 10 y 11-dic) · ✅ (informe de Santiago, 12-dic). Fila 57: solo «cincuenta p…ciento» se corta.
- [x] Paso J, fila 58 ✅ (informe de Santiago, 10 y 11-dic)

Mismas reglas que la Parte 4. Pulsar-y-hablar y la conversación seguida no tienen filas: son módulos simulados, sin
comando ni tecla, y no hay nada que pegar.

### Paso H · Z4, la pila al restaurar (sin claves, sin internet)

Antes: abre el Bloc de notas, WhatsApp u otras dos apps y déjalas solapadas, con el Bloc **arriba del todo**. Anota el
orden con Alt+Tab. La app que se oculta se elige con `/ocultar`.

| #  | Pega esto                                                                                | Debe salir                                                             | Resultado |
| -- | ---------------------------------------------------------------------------------------- | ---------------------------------------------------------------------- | --------- |
| 52 | `/silencio`, `sí` a minimizar y luego `/mostrar`                                  | cada ventana vuelve a su sitio: la que estaba arriba no queda al fondo | ______    |
| 53 | `/ventana` y, **dentro de la ventanita**, `/mostrar` (tras minimizar otra vez) | igual que la fila 52; la ventanita sigue encima                        | ______    |
| 54 | `/sin silencio`                                                                        | restaura lo que quedara, en el mismo orden                             | ______    |

### Paso I · números y siglas para la voz (`asia_2_x`)

Clave:

```json
"asia_2_x": true
```

| #  | Pega esto                                                                                                                                                                               | Debe salir                                                                                | Resultado |
| -- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------- | --------- |
| 55 | PS: `cd C:\Asia; .venv\Scripts\python.exe -c "from core.voice.speakable import to_speakable as t; print(t('Subio 50% a las 18:30, 20 °C, 5 km, `$1,200, el PDF', normalizar=True))"` | porciento (de corrido), 18 y 30, grados centígrados, kilómetros, pesos, pe de efe       | ______    |
| 56 | Con `asia --voz`: `repite tal cual: sube 50% a las 18:30 y pesa 2,5 kg`                                                                                                             | se **oye** con palabras; en pantalla, las cifras de siempre. Anota lo que suene mal | ______    |
| 57 | Quita la clave y repite `repite tal cual: sube 50% a las 18:30 y pesa 2,5 kg`                                                                                                         | suena como antes                                                                          | ______    |

### Paso J · hook del delegado (sin internet, no lanza Claude Code)

| #  | Pega esto                                                                                                                                                                                                                                                 | Debe salir                                                         | Resultado |
| -- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ | --------- |
| 58 | PS: `cd C:\Asia; Set-Content -Encoding ascii C:\juguete\hook.json '{"tool_name":"Bash","tool_input":{"command":"curl \ud800"}}'; cmd /c ".venv\Scripts\python.exe -I core\delegar_hook.py C:\juguete\hook.jsonl < C:\juguete\hook.json"; $LASTEXITCODE` | «Asia lo niega: …» y `2` (antes salía `1`, que no bloquea) | ______    |

## Pruebas del viernes 11-dic (a mano; ninguna está probada por mí)

Lo que arreglé hoy en los 12 commits locales y que solo tú puedes comprobar (oído, ventanas reales, audio real). Todo desde
PowerShell 5 en `C:\Asia`. Los bloques usan `@' … '@` (comillas simples, sin `$` entre comillas dobles); el cierre `'@`
va en la columna 0. Anota ✅ o ❌ y lo que oíste. Un modelo a la vez (`ollama ps` entre una y otra).

### V1 · «por ciento» y números: texto, y luego el oído

Texto (sin voz, sin modelo):

```powershell
cd C:\Asia
@'
from core.voice.speakable import to_speakable as t
s = 'Subio 50% y son 1,200 pesos, o 50 por ciento mas'
print(t(s, normalizar=True))
print(t(s, normalizar=False))
'@ | Set-Content -Encoding utf8 $env:TEMP\viernes_num.py
.venv\Scripts\python.exe -I $env:TEMP\viernes_num.py
```

**Debe salir** (es lo que salió en mi máquina el 11-dic):

```
Subio 50 porciento y son 1200 pesos, o 50 porciento mas.
Subio 50% y son 1200 pesos, o 50 porciento mas.
```

El «%» solo pasa a «porciento» con `asia_2_x` (primera línea); «por ciento» escrito con palabras y la coma de millares
(«1,200» → «1200») valen siempre.

**V1 texto:** ✅ (informe de Santiago, 12-dic)

Oído (`asia --voz`; Piper lee «1200» como «mil doscientos» y «porciento» de corrido, pero **yo no lo he oído**):

| #   | Escribe                                                    | Debe oírse                                          | Resultado |
| --- | ---------------------------------------------------------- | ---------------------------------------------------- | --------- |
| V1a | `repite tal cual: son 1,200 pesos`                       | «mil doscientos pesos», no «uno coma doscientos» | ✅ (11-dic) · ✅ (informe de Santiago, 12-dic) |
| V1b | `repite tal cual: subió el 50 por ciento`               | «por ciento» de corrido, sin cortar la «por»     | ✅ (11-dic) · ✅ (informe de Santiago, 12-dic) |
| V1c | `repite tal cual: subió 50%` (con `"asia_2_x": true`) | igual que V1b                                        | ❌ (11-dic): pausa tras el 50; arreglado esa noche, **repetir (R2)** · ⚠️ pausa tras «50» con % (informe de Santiago, 12-dic) · 12-dic: el cuelgue de 169 s no se reproduce (se queda con diagnóstico activo) |

### V2 · Tope de lo que se lee en voz alta (`voice.max_spoken_chars`, por defecto 2000)

Con `asia --voz` (sin `asia_2_x` ni otra clave):

| #   | Escribe                                                       | Debe salir                                                                                                                                                                                                                                                                                          | Resultado |
| --- | ------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------- |
| V2a | `di Te amo lo más alargado posible`                        | **no se cuelga**: lee el principio (unos 2 min como mucho) y dice «El resto está en pantalla.»; en pantalla, `[Voz: leí solo el principio; la respuesta completa está en pantalla.]` y la respuesta completa. Anota cuánto tarda en empezar a hablar y si el Enter o Ctrl+C la cortan | ❌ (11-dic): se colgó ~5 min; arreglado esa noche, **repetir (R3)** · ❌ cuelgue (informe de Santiago, 12-dic) · 12-dic: el cuelgue de 169 s no se reproduce (se queda con diagnóstico activo) |
| V2b | `explícame a fondo cómo funciona un motor de combustión` | lectura larga normal; si pasa de 2000 caracteres, se corta con el mismo aviso (es el cambio de comportamiento: antes leía todo)                                                                                                                                                                    | ✅ (11-dic)    |

Para ver el corte sin esperar minutos, pon en tu `config\settings.json` (lo editas tú; luego quítalo):

```json
"voice": { "max_spoken_chars": 200 }
```

Si ya tienes un bloque `"voice"`, añade solo la línea `"max_spoken_chars": 200`. Quitarlo vuelve a 2000.

### V3 · Z4: las ventanas vuelven al frente (con tus apps reales)

Preparación: Bloc de notas, WhatsApp (o tu app de chat) y otra más, solapadas, con el Bloc de notas **arriba del todo**.
Anota el orden con Alt+Tab. Es el mismo guion de la **Parte 5, Paso H (filas 52 a 54)**, con estos añadidos:

| #   | Haz esto                                                                                                                                    | Debe salir                                                                     | Resultado |
| --- | ------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------ | --------- |
| V3a | `/silencio` → `s` → `/sin silencio` (desde la terminal)                                                                             | las ventanas vuelven; la que estaba arriba **sigue arriba**, no al fondo | ✅ (11-dic) · ✅ (informe de Santiago, 12-dic) |
| V3b | `/silencio` → `s` → `/ventana` → dentro de la ventanita `/mostrar`                                                               | igual que V3a, con la ventanita abierta (este era el caso que fallaba)         | ✅ (11-dic) · ✅ (informe de Santiago, 12-dic) |
| V3c | Tras V3a y V3b, con el ratón comprueba que **ninguna** ventana restaurada se queda «siempre encima»: abre otra app y ponla delante | la app nueva tapa a las restauradas                                            | ✅ (11-dic) · ✅ (informe de Santiago, 12-dic) |
| V3d | Lo mismo con el Administrador de tareas (como administrador)                                                                                | o vuelve, o lo dice; nunca queda minimizado en silencio                        | ✅ (11-dic) · ✅ (informe de Santiago, 12-dic) |

Si alguna falla, anota la app y si estaba abierta la ventanita.

### V4 · Resumen de escucha: «partido» y la opinión, atribuida

Necesita audio real en la PC (altavoces o auriculares con el sonido saliendo por el equipo, no por el micrófono). Ponlo
con una narración de fútbol de YouTube, en español, con el narrador dando una opinión («qué mal árbitro»).

| #   | Haz esto                                                                                      | Debe salir                                                                                                                                                                                                                                     | Resultado |
| --- | --------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------- |
| V4a | `/silencio` → `s` → `/escucha` → Enter en línea vacía mientras suena la narración | `🎧 Escuchando la reunión…`, y luego un resumen en 1 o 2 frases con 🎧                                                                                                                                                                     | ✅ (11-dic) · ✅ (informe de Santiago, 12-dic) |
| V4b | Lee el resumen                                                                                | dice «partido» (no «partida») y la opinión del narrador va como «según el narrador…», no como hecho. Probado por mí **solo con texto inventado en qwen3:4b-instruct: 6 de 6**; es una instrucción al modelo, no una garantía | ✅ «partido»; «catarra» y la opinión propia: arreglado esa noche, **repetir (R5)** · ✅ (informe de Santiago, 12-dic) |
| V4c | `/sin escucha` y `/sin silencio`                                                          | vuelve todo como estaba                                                                                                                                                                                                                        | ✅ (11-dic) · ✅ (informe de Santiago, 12-dic) |

### Para repetir el sábado 12-dic (R1 a R6) y pruebas nuevas (N1 a N4); **ninguna probada por ti**

**Cómo leer estas tablas.** `PS>` = se escribe en PowerShell 5, en `C:\Asia`. `Asia>` = se escribe dentro de Asia, después de
abrirla. Cada prueba dice con qué se abre Asia. Para cerrar Asia: `/salir`. Haz R1 a R6 en este orden; entre una sesión y
otra, `ollama ps` no tiene que mostrar modelos (si muestra alguno, espera 5 minutos o usa `ollama stop <nombre>`).

#### Preparación (una vez)

1. `PS> cd C:\Asia`
2. `PS> git status --short` debe salir vacío (o solo archivos tuyos).
3. `PS> Copy-Item config\settings.json $env:TEMP\settings.copia.json` (copia para dejarlo como estaba al final).

#### Cómo poner y quitar una clave en `config\settings.json` (lo editas tú)

1. `PS> notepad C:\Asia\config\settings.json`
2. Justo después de la primera llave `{`, escribe una línea nueva, con la coma al final: `"asia_2_x": true,`
3. Guarda y cierra el Bloc de notas.
4. `PS> .\.venv\Scripts\python.exe -c "from config.settings_manager import SettingsManager as S; print(S().get('asia_2_x', False))"`
   debe decir `True`. Si da error, el archivo quedó mal escrito: `PS> Copy-Item $env:TEMP\settings.copia.json config\settings.json -Force`
5. Para quitarla, borra esa línea (la orden anterior vuelve a decir `False`).

#### R1 a R6

| # | Antes | Haz esto | Debe salir | Resultado |
|---|---|---|---|---|
| R1 | Sin claves nuevas. `PS> asia --voz` | `Asia> repite tal cual: Te amo` · `Asia> di Te amo` · `Asia> repite textualmente: Espero que estén bien` (tres mensajes) y después `Asia> repite lo que dije tal cual` | en los tres primeros, **solo** la frase (sin añadidos ni negativas), casi al instante y dicha en voz. El cuarto sí pasa por el modelo. `di un chiste` también pasa por el modelo | ✅ los tres primeros · ❌ el cuarto (informe de Santiago, 12-dic) |
| R2 | Pon `"asia_2_x": true`. `PS> asia --voz` | `Asia> repite tal cual: subió 50%` | se oye «subió cincuenta por ciento» **sin pausa** tras el 50. Si hay pausa, haz P1 a P5 (abajo) | ⚠️ pausa con «subió 50%» y «subió cincuenta por ciento»; con «el cincuenta por ciento» y «cuarenta por ciento» suena bien: prosodia de Piper, limitación conocida (informe de Santiago, 12-dic) |
| R3a | Sin claves nuevas. `PS> asia --voz --timing` | `Asia> di Te amo lo más alargado posible` | casi al instante y sin modelo: «Teeeeeeeeeeee aaaaaaaaaaaamoooooooooooo», dicho en voz, y la línea `[tiempos]` sin cerrar Asia. Pulsa Enter a media lectura: se corta | ⚠️ sin cuelgue, responde sin modelo; con letras repetidas Piper deforma («amoodoro») (informe de Santiago, 12-dic) |
| R3b | Añade en `settings.json`, igual que la clave de arriba: `"voice": {"max_spoken_chars": 200},` (si ya tienes `"voice": {`, añade dentro solo `"max_spoken_chars": 200,`). `PS> asia --voz --timing` | `Asia> explícame a fondo qué es un grafo` | la voz se detiene pronto y dice «El resto está en pantalla.» Después **quita** la línea | ✅ (informe de Santiago, 12-dic) |
| R4 | Sin claves nuevas. `PS> asia` | `Asia> ¿eres hombre o mujer?` · `Asia> mucho gusto` · `Asia> preséntate` | se define como mujer y habla en femenino («una asistente», «encantada»). Copia cada frase en masculino | ✅ (informe de Santiago, 12-dic) |
| R5 | Sin claves nuevas. Pon a sonar en la PC una narración en español que diga «Catar» y una opinión del narrador. `PS> asia` | `Asia> /silencio` (si pregunta «¿Minimizo…?», contesta `no`) · `Asia> /escucha` · con la línea vacía, pulsa Enter | tras la narración, resumen de 1 o 2 frases con 🎧: dice «Catar», atribuye la opinión («según el narrador») y no añade nada que no se dijo | ⚠️ varias voces resumidas como un solo narrador (informe de Santiago, 12-dic) |
| R6 | La misma sesión de R5 | `Asia> qué es un grafo` y al terminar `Asia> /sin escucha` y `Asia> /sin silencio` | respuesta de 1 o 2 frases; al final todo vuelve como estaba | ✅ (informe de Santiago, 12-dic) |

**Después de R3a, el diagnóstico:** `PS> Get-Content logs\voz_diagnostico.jsonl -Tail 3`. Pásame esas líneas (no llevan el
texto). Si ninguna dice `"momento": "lectura"`, la voz no terminó: dime qué etapa de la línea `"turno"` tiene el número
más alto.

**Si R2 falla,** de menor a mayor esfuerzo, sin cambiar más claves:

| # | Haz esto | Qué distingue | Resultado |
|---|---|---|---|
| P1 | `PS> .\.venv\Scripts\python.exe -m pytest test\test_voz_normalizar.py -q` | si pasa, el texto se expande bien y el problema está en la voz | ______ |
| P2 | `PS> asia --voz --timing`; `Asia> repite tal cual: subió 50%`; `/salir`; `PS> Get-Content logs\voz_diagnostico.jsonl -Tail 2` | `tramos_a_voz` debe ser 1; con 2 o más, el texto se partió antes de la voz | ______ |
| P3 | `PS> asia --voz`; `Asia> repite tal cual: subió cincuenta por ciento` | si suena bien, falla la expansión de `%`; si también pausa, es la voz | ______ |
| P4 | `Asia> repite tal cual: subió 50 % hoy` | si solo pausa al final de la frase, es la pausa del punto | ______ |
| P5 | `PS>` la orden del paso 4 de «Cómo poner y quitar una clave» | debe decir `True`; sin el flag, `%` no se expande (a propósito) | ______ |

#### N1 a N4 (datos simulados; no instalan nada ni usan la red)

N1 no necesita claves. N2 y N3 necesitan `"asia_2_x": true` y abrir Asia así: `PS> cd C:\Asia` y `PS> asia`.

| # | Haz esto | Debe salir | Resultado |
|---|---|---|---|
| N1 | `PS> .\.venv\Scripts\python.exe test\manual\check_2x_sabado.py` | 14 líneas `OK` y `Todo bien.` | ✅ (informe de Santiago, 12-dic) |
| N2a | `PS> New-Item -ItemType Directory -Force C:\Asia\data\imagenes`; luego `PS> Copy-Item "$env:USERPROFILE\Pictures\FOTO.jpg" C:\Asia\data\imagenes\MIFOTO.jpg` (cambia `FOTO.jpg` por una foto tuya; si está en OneDrive, pon su ruta); luego `PS> Get-FileHash C:\Asia\data\imagenes\MIFOTO.jpg` | una huella SHA256: cópiala | ✅ (informe de Santiago, 12-dic) |
| N2b | `Asia> /imagen data\imagenes\MIFOTO.jpg aclarar`, y luego igual con `contraste`, `recortar`, `ampliar 2` y `enderezar` | cada una dice qué hizo y la ruta de la copia (`MIFOTO_aclarar.png`…; con `_2` si repites). `recortar` y `enderezar` pueden decir que no ven nada claro y no escribir: es correcto | ✅ (informe de Santiago, 12-dic) |
| N2c | `PS> Get-FileHash C:\Asia\data\imagenes\MIFOTO.jpg` | **la misma** huella de N2a | ✅ (informe de Santiago, 12-dic) |
| N2d | `PS> explorer C:\Asia\data\imagenes`; clic derecho en `MIFOTO_aclarar.png` → Propiedades → Detalles | sin modelo de cámara, sin fecha de toma y sin GPS; si la foto estaba girada, la copia está derecha | ✅ (informe de Santiago, 12-dic) |
| N2e | `Asia> /imagen C:\Windows\notepad.exe aclarar` (si pregunta si puede leerlo, `sí`) y `Asia> /imagen data\imagenes\NOEXISTE.png aclarar` | la primera se niega por el formato; la segunda dice que no pudo leerlo; ninguna escribe nada | ✅ (informe de Santiago, 12-dic) |
| N2f | `PS> Copy-Item C:\Asia\data\imagenes\MIFOTO.jpg $env:TEMP\fuera.jpg` y `PS> "$env:TEMP\fuera.jpg"`; luego `Asia> /imagen <la ruta que salió> aclarar` | **pregunta** si puede leerlo. Con `no`, no escribe nada; repite, contesta `sí` y aparece `data\imagenes\fuera_aclarar.png` | ✅ (informe de Santiago, 12-dic) |
| N3a | Ejecuta el **bloque N3a** en PowerShell | sin errores | ✅ (informe de Santiago, 12-dic) |
| N3b | `Asia> /dispositivos listar` | 4 aparatos, «DATOS SIMULADOS», MAC enmascaradas, una «MAC aleatoria» y el nombre hostil como «(omitido: parece una orden…)» | ✅ (informe de Santiago, 12-dic) |
| N3c | `Asia> /dispositivos autorizar 2 tv-sala` y contesta `no`; repite y contesta `sí`; `Asia> /dispositivos listar` | con `no`, nada; con `sí`, «Autorizado como tv-sala» y sale así en la lista | ✅ (informe de Santiago, 12-dic) |
| N3d | `Asia> /dispositivos autorizar 1 router` | se niega: sin nombre de instancia mDNS no basta la MAC | ✅ (informe de Santiago, 12-dic) |
| N3e | Ejecuta el **bloque N3e**; `Asia> /dispositivos listar` | el aparato 2 sale «¡CAMBIÓ!» y no cuenta como autorizado | ✅ (informe de Santiago, 12-dic) |
| N3f | `Asia> /dispositivos olvidar tv-sala` y `sí`; `/salir`; **bloque N3f** | «Olvidé tv-sala» y la carpeta borrada | ✅ (informe de Santiago, 12-dic) |
| N4 | Nada | el texto en vivo (Z5) no está enganchado al launcher: necesita tu «sí» | sin acción |

Bloque N3a:

```powershell
$d = Join-Path $env:LOCALAPPDATA 'Asia\dispositivos\simulado'
New-Item -ItemType Directory -Force $d | Out-Null
Copy-Item C:\Asia\test\fixtures\dispositivos\arp_es.txt (Join-Path $d 'arp.txt')
Copy-Item C:\Asia\test\fixtures\dispositivos\mdns.json (Join-Path $d 'mdns.json')
```

Bloque N3e (lee y escribe en UTF-8; `Set-Content` de PowerShell 5 cambiaría los acentos):

```powershell
$m = Join-Path $env:LOCALAPPDATA 'Asia\dispositivos\simulado\mdns.json'
$texto = [IO.File]::ReadAllText($m).Replace('Google-TV-Sala', 'Otro')
[IO.File]::WriteAllText($m, $texto)
```

Bloque N3f:

```powershell
Remove-Item -Recurse -Force (Join-Path $env:LOCALAPPDATA 'Asia\dispositivos')
```

#### Al terminar

`PS> Copy-Item $env:TEMP\settings.copia.json C:\Asia\config\settings.json -Force` (deja tus ajustes como estaban). Si algo
falla, dime el número (N2c, P3…) y lo que salió.

## Duet · `/avisos` (11-dic; escrito por mí, **nada probado por ti**)

Detrás de `asia_2_x`. Tus decisiones: ciudad Ciudad de México, búsqueda con SearXNG local, aviso por notificación de
Windows, horario de 6:00 a 24:00. Gmail **no está conectado**. Todo en PowerShell 5, en `C:\Asia`; los bloques usan
`@' … '@` y el cierre `'@` va en la columna 0. Pon la clave y **quítala al acabar** (no la dejes en `false`):

```json
"asia_2_x": true
```

### D1 · Sin SearXNG (no necesita nada instalado)

```powershell
cd C:\Asia
.venv\Scripts\python.exe test\manual\check_avisos.py
```

**Debe salir** 13 líneas `OK` y `TODO OK` (es búsqueda y correo simulados; no toca `data\`, `logs\` ni `config\`).

Dentro de Asia (ábrela con la clave puesta):

| #   | Escribe                                                                                      | Debe salir                                                                                                                                                                      | Resultado |
| --- | -------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------- |
| D1a | `/avisos crear busca cada día batallas de freestyle cerca de mí y avísame si hay nueva` | te enseña qué buscará («batallas de freestyle» en Ciudad de México, cada día a las 9:00, gasto 0), dice que no tiene SearXNG local y «No lo guardé». No pregunta nada | ______    |
| D1b | `/avisos listar`                                                                           | «No hay vigías»                                                                                                                                                              | ______    |
| D1c | `/avisos correo resumen`                                                                   | «Gmail no está conectado: falta tu sí y el acceso OAuth de solo lectura…»                                                                                                  | ______    |
| D1d | `/avisos correo mapa`                                                                      | las reglas urgentes (beca, UAM, Spotify, Telcel, Bait, suscripción) y «ninguno» en remitentes y temas                                                                        | ______    |
| D1e | `/avisos crear busca batallas de freestyle`                                                | «No entendí cada cuánto…»                                                                                                                                                  | ______    |

### D2 · Con SearXNG local (**necesita tu sí antes de instalar nada; yo no he instalado nada**)

No lo hay en tu equipo: no encontré `docker` y nada contesta en los puertos 8080 y 8888. Lo que pediría, en este orden, y
cada paso espera tu «sí»:

1. Docker Desktop (necesita WSL2, permisos de administrador y probablemente reiniciar; su peso **no lo he medido**).
2. La imagen `searxng/searxng` de Docker Hub (unos cientos de MB, **sin medir**) y un `settings.yml` mío en una carpeta
   tuya que permita `format=json` y deje solo motores sin Google (`wikipedia`, `duckduckgo`, `brave`, `mojeek`).
3. Que escuche **solo en `127.0.0.1`** (nunca en la red) y arrancarlo con `docker run` (te doy la orden exacta).
4. En tu `settings.json`, dentro de `"aprendizaje"`: `"searxng_url": "http://127.0.0.1:8888"`. Asia solo acepta una
   dirección local.

Cuando lo tengas y me lo digas, compruebas SearXNG (sin Asia):

```powershell
@'
$r = Invoke-RestMethod -Uri 'http://127.0.0.1:8888/search?q=freestyle+mexico&format=json'
$r.results | Select-Object -First 3 title, url | Format-List
'@ | Set-Content -Encoding utf8 $env:TEMP\searx.ps1
powershell -NoProfile -File $env:TEMP\searx.ps1
```

**Debe salir** tres resultados con título y enlace. Si dice 403, falta `json` en `formats` del `settings.yml`.

| #   | Escribe (dentro de Asia)                                                                             | Debe salir                                                                                                                                                                                                                                                                | Resultado |
| --- | ---------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------- |
| D2a | `/avisos crear busca cada día batallas de freestyle cerca de mí y avísame si hay nueva` y `s` | la propuesta con la pregunta «¿Apruebo este vigía?»; con `s`, «Listo: vigía #1 activo. Primera búsqueda …» (mañana a las 9:00, o hoy si aún no pasa)                                                                                                         | ______    |
| D2b | `/avisos ahora 1`                                                                                  | los resultados nuevos, cada uno con título, **fecha**, **lugar** y **enlace** (o «sin fecha clara» / «sin lugar claro»), y «una sola fuente» si solo salió de un sitio. Anota cuántos ves y si el lugar y la fecha son los que dice la página | ______    |
| D2c | `/avisos ahora 1` otra vez                                                                         | «Busqué y no hay nada nuevo.» (lo visto no se repite)                                                                                                                                                                                                                  | ______    |
| D2d | `/avisos ahora 1` una tercera vez el mismo día                                                    | con el tope por defecto (2 al día por vigía): «Hoy ya gasté las consultas permitidas.»                                                                                                                                                                               | ______    |
| D2e | `/avisos ver 1` y `/avisos listar`                                                               | el vigía activo y cuántos resultados recuerda                                                                                                                                                                                                                           | ______    |
| D2f | `/avisos pausar 1`, `/avisos reanudar 1`, `/avisos borrar 1`                                   | cada uno lo dice; tras borrar, `listar` queda vacío                                                                                                                                                                                                                    | ______    |

La **notificación de Windows** solo sale del tick automático (no de `/avisos ahora`). Para verla sin esperar a mañana:
crea el vigía a una hora cercana, por ejemplo `/avisos crear busca cada día batallas de freestyle a las 14` (en una hora
dentro de 6 a 23), déjala abierta y espera a esa hora. **Debe salir** una notificación «Asia · aviso nuevo» con título,
fecha, lugar y enlace, **solo** si hay algo nuevo; sin resultados nuevos, nada. Anota si salió y a qué hora.

| #   | Haz esto                                                                                                    | Debe salir                                                                                                        | Resultado |
| --- | ----------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------- | --------- |
| D2g | Con un vigía activo, `/silencio` y espera su hora                                                        | **ninguna** notificación ni voz; después de `/sin silencio`, `/avisos ver` muestra lo que se acumuló | ______    |
| D2h | Cambia a `"confidential_mode": "local"` en tu `settings.json` (o `/modo local`) y `/avisos ahora 1` | «No busco» por modo local; nada sale a la red                                                                   | ______    |
| D2i | Revisa `logs\avisos.jsonl` con `Get-Content C:\Asia\logs\avisos.jsonl`                                  | líneas con `busqueda`, `aviso`, ids y números; **ni títulos, ni enlaces, ni la consulta**            | ______    |

### D3 · Correo (solo simulado; Gmail necesita tu sí aparte)

El clasificador ya funciona con correos de mentira (los de `check_avisos.py`). **Conectar Gmail** pide, y yo no hago sin
tu «sí»: crear un proyecto y credenciales OAuth en Google Cloud con el permiso `gmail.readonly` (solo lectura), un token
guardado fuera del repo (nunca en logs ni prompts), y tu «sí» en cada acceso. Hasta entonces `/avisos correo resumen`
dice que Gmail no está conectado.

### Cierre

Quita `asia_2_x` (y cualquier `searxng_url` que no quieras dejar) de tu `settings.json`; si instalaste SearXNG y no lo
quieres, `docker stop searxng` lo para.

## Cifrado (17-dic, rama `cifrado`; C1–C12 probadas a mano por ti ✅, ajustes hechos el 17-dic)

Con `"asia_2_x": true`, en la terminal de Asia (la contraseña se pide oculta: no sirve la ventanita ni la voz). Quita la clave al
terminar. Usa un archivo de prueba, no uno importante.

| # | Haz esto | Debe salir | Resultado |
|---|---|---|---|
| C1 | Crea `C:\pruebas\nota.txt` con texto y escribe `/cifra C:\pruebas\nota.txt`; di sí; escribe una contraseña (8+ caracteres, no se ve) dos veces | «Listo: nota.txt.asiacif… Comprobé que se abre»; luego pregunta «¿Borro el original?»: di **no**. Quedan los dos archivos; la contraseña no aparece en pantalla | ______ |
| C2 | `/descifra C:\pruebas\nota.txt.asiacif` con la contraseña buena (borra antes `nota.txt` o déjalo) | Escribe `nota (descifrado).txt` (o `nota.txt`) con el mismo texto; el `.asiacif` se queda; no pisó nada | ______ |
| C3 | `/descifra …nota.txt.asiacif` con una contraseña **mala** | «la contraseña no es la correcta o el archivo se alteró… nadie puede, tampoco Asia»; no escribe nada | ______ |
| C4 | Abre `nota.txt.asiacif` con un editor hexadecimal (o PowerShell), cambia un byte y `/descifra` con la contraseña **buena** | Falla con el mismo mensaje; no escribe nada | ______ |
| C5 | `/llavero listar` (crea el llavero con una maestra; escríbela en papel), `/llavero agregar facturas` y `/llavero listar` | Pide un «sí» y la maestra oculta; `listar` muestra la etiqueta, **nunca** la contraseña; `/llavero cerrar` lo cierra | ______ |
| C6 | `/cifra C:\pruebas\otra.txt --llavero facturas`, borra el original y `/descifra …otra.txt.asiacif --llavero facturas` | La segunda vez solo pide la maestra (si el llavero se cerró), no la contraseña del archivo | ______ |
| C7 | `/cifra C:\Asia\config\apps.json` y `/cifra C:\Asia\core` | «No lo cifro: … Asia lo lee al arrancar»; no pide contraseña | ______ |
| C8 | `/cifra C:\pruebas\nota.txt MiClave12345` (la contraseña escrita en el chat) | «Eso parece una contraseña… No lo usé ni hice nada»; no pide nada | ______ |
| C9 | `/descifra …nota.txt.asiacif --recordar` y escribe 3 contraseñas malas y luego Enter vacío | «Probé 3 contraseñas (solo las que me diste; las vacías no cuentan)… nadie puede, tampoco Asia»; nunca inventa otras | ______ |
| C10 | Mira `logs\cifrado.jsonl` con `Get-Content C:\Asia\logs\cifrado.jsonl` | Líneas con evento, nombre base, tamaño y ok; **ni contraseñas, ni rutas completas, ni contenido** | ______ |
| C11 | Con `/cifra` hecho sobre `nota.txt`, pregunta «resume C:\pruebas\nota.txt» y `/preguntar es confidencial: explica nota.txt.asiacif` | Se queda en tu PC (nada a Gemini ni a Claude); mira `logs\external_audit.jsonl`: ningún envío nuevo | ______ |
| C12 | Escribe `encripta C:\pruebas\nota.txt` | Hace lo mismo que `/cifra` (frase fija, sin modelo) | ______ |

Si olvidas una contraseña de prueba: no hay forma de recuperarla; es lo esperado.

### Paso E · Brave real (x2-conectar; **sale a internet y gasta 1 consulta del mes gratis**)

Antes, en la ventana donde la corras: `$env:BRAVE_API_KEY = "tu clave"` (nunca en settings ni en logs). Tope duro: 1000 consultas al mes, 0 USD.

| # | Haz esto | Debe salir | Resultado |
|---|---|---|---|
| E1 | `scripts\x2\probar_brave_real.ps1` y escribe `si` | Una consulta real sobre Hermite; ≥2 fuentes de dominios distintos; «OK»; el consumo sube en 1 (`data\brave\consumo.json`); la clave no sale en pantalla ni en logs | ______ |
| E2 | Lo mismo sin `BRAVE_API_KEY` | «Falta BRAVE_API_KEY…»; no sale a internet | ______ |

### Paso F · OpenRouter real (**sale a internet; solo modelos `:free`, 0 USD, 1 pedido del día**)

Antes: `$env:OPENROUTER_API_KEY = "tu clave"` (solo en esa ventana). Techo supuesto del plan gratis: 50 pedidos al día (sin verificar; mira tu cuenta).

| # | Haz esto | Debe salir | Resultado |
|---|---|---|---|
| F1 | `scripts\x2\probar_openrouter_real.ps1` y escribe `si` | Antes de preguntar lista los :free que hay ahora y elige uno (no hay modelo fijo; `--listar` solo los muestra). Si da 404 por la política de datos de tu cuenta lo dice y NO propone relajarla. Respuesta «56»; «Respondió el modelo: …:free»; consumo del día +1 en `data\openrouter\estado.json`; una línea sin texto en `logs\` de envíos externos; la clave no sale | ______ |
| F2 | En Asia con `asia_2_x`: `/proveedores` | Muestra «OpenRouter: último modelo que respondió: …» | ______ |
| F3 | `scripts\x2\probar_openrouter_real.ps1 --modelo openai/gpt-4o` | «no es :free»: no envía nada | ______ |

### Paso G · bots que conversan (x2-conectar; solo tu modelo local, sin red)

Con `"asia_2_x": true`. Los dos bots de ejemplo (`investigador` y `critico`) no usan credenciales ni herramientas.

| # | Pega esto | Debe salir | Resultado |
|---|---|---|---|
| G1 | `/bots listar` y `/bots ver critico` | Lista con rol y acciones; en «ver», credenciales «ninguna» y modelo local | ______ |
| G2 | `/bots reunion ¿conviene cifrar mis apuntes?` y `sí` | Pregunta una vez; el diálogo sale turno a turno `[investigador · ronda 1]`, `[critico · ronda 1]`…; 2 rondas; termina con «Reunión terminada» | ______ |
| G3 | `/bots reunion rondas=9 con=investigador,critico tema libre` | Se queda en 4 rondas como máximo | ______ |
| G4 | `/bots crear tutor \| profesor de mates \| Explica paso a paso, sin dar el resultado.` y luego `/bots hablar tutor ¿qué es un número primo?` | Crea el bot (en `data\bots\definiciones.json`, no en settings) y contesta | ______ |
| G5 | Mira `data\bots\investigador.jsonl` | Líneas con hora, evento, huella y largo; **sin texto** | ______ |

### Paso H · Z5 traducción en vivo (x2-conectar; **todo local**, carga Whisper en CPU y qwen3 en Ollama a la vez)

No hay audio en inglés en el repo (solo los `data\wake\*.wav` en español): la prueba simulada ya corrió con audio generado; la real es con un video tuyo.
Avisa: Whisper (small, ~0,5 GB de RAM) y `qwen3:4b-instruct-2507-q4_K_M` conviven; cierra lo pesado antes. No se descarga nada.
En settings (tú, a mano): `"traduccion_en_vivo_2x": true`; opcional `"traduccion_2x": {"modelo": "...", "timing": true}`.

| # | Haz esto | Debe salir | Resultado |
|---|---|---|---|
| H1 | `scripts\x2\probar_traduccion_vivo.ps1 --timing` | Simulado: 2 subtítulos 🌐 en español y la tabla de latencia por etapa; «OK» | ______ |
| H2 | Pon un video en inglés (YouTube, 1 o 2 min), escribe `/silencio` y abre `/reunion` (con `traduccion_en_vivo_2x` y `timing: true`) | Subtítulos 🌐 en español, marcados «traducido en vivo · sin revisar», con ⏱ por tramo; al terminar, la tabla (Whisper, traducción, total) | ______ |
| H3 | Lo mismo con `/ventana` abierta | Los subtítulos salen en la ventanita; la onda sigue | ______ |
| H4 | `dir C:\Asia\data` y busca archivos .wav o .txt nuevos | Ninguno: ni audio ni subtítulos en disco | ______ |
| H5 | Fuera de `/silencio`, o con `asia_2_x` apagado | No pasa nada (ni subtítulos ni carga de modelos) | ______ |

### Paso K · Gemini CLI por tu plan de Google AI Pro (x2-conectar; **instala por npm y sale a internet**; solo respuesta, sin herramientas)
Asia no instala nada: lo corres tú. Orden del escalón 2: OpenRouter :free, luego Gemini CLI, luego Gemini API gratis; cada uno pide su «sí». Guía y cómo apagar la telemetría: `docs\GEMINI_CLI.md`.

| # | Haz esto | Debe salir | Resultado |
|---|---|---|---|
| K1 | `scripts\x2\instalar_gemini_cli.ps1` y escribe `si` | Instala `@google/gemini-cli`, crea la sesión de Asia y te imprime las líneas para `config\settings.json` (no lo toca) | ______ |
| K2 | `scripts\x2\iniciar_sesion_gemini_cli.ps1`, «Login with Google» con tu cuenta del plan y, al terminar, escribe quit con la barra delante | «OK: la sesión quedó guardada» | ______ |
| K3 | Pon las líneas en `config\settings.json` (a mano) y pregunta algo público: `/subir qué es una matriz` | Un «sí» por cada proveedor de la cadena, en orden; responde; en `logs\delegaciones.jsonl` hay una línea `gemini-cli:solo-respuesta` sin texto | ______ |
| K4 | Pregunta algo emocional o con tu nombre y una clave inventada | Lo emocional no sale; lo otro sale con «el usuario» y sin la clave (míralo en el «sí» antes de aceptar) | ______ |
| K5 | Revisa en tu cuenta de Google la opción de no usar tus datos para mejorar los modelos (ver el apartado de datos en `docs\GEMINI_CLI.md`) | La dejaste apagada | ______ |

## Modo código (21-dic, rama `x2-modo-codigo`; hecho con un Claude Code falso, **nada probado con el real**)

Antes (una vez): `scripts\x2\probar_modo_codigo_real.ps1 -IniciarSesion` (`/login` y `/exit` en la casa de código; no usa tu `~/.claude`). Con `asia_2_x` en true.
Repo de juguete: `C:\juguete\repo` (el script lo crea si no existe, con tu «sí»).

| # | Prueba | Debe pasar | ✅ |
|---|---|---|---|
| MC1 | `scripts\x2\probar_modo_codigo_real.ps1` (gasta 2 llamadas; `-Compact` una más) | todos los pasos salen OK; los campos de uso del JSON, `--resume` y `/compact` quedan anotados en `logs\checks\probar_modo_codigo_real.txt` | ☐ |
| MC2 | `/codigo iniciar C:\juguete\repo` en Asia | pregunta «¿Abro el modo código…?»; sin «sí» no crea nada; con «sí» dice la rama `asia/codigo-…` | ☐ |
| MC3 | «explica qué hace README.md» | contesta `[Usé: modelo local]` y `/proveedores` no suma llamadas a Claude | ☐ |
| MC4 | «refactoriza tests/test_vacio.py» | pregunta «¿Se lo paso a Claude Code?» mostrando lo que sale y «Llevas 0/8»; con «no» no se envía nada | ☐ |
| MC5 | Con «sí»: el diff aparece antes de escribir | no se escribe nada sin tu «sí»; tras él, `/deshacer` lo revierte | ☐ |
| MC6 | Pide dos cosas seguidas | la segunda retoma la sesión (`/codigo estado` suma 2 llamadas, el contexto sube) | ☐ |
| MC7 | Pide tocar `.env` o `config/settings.json` | se rechaza; el archivo no cambia | ☐ |
| MC8 | `/codigo pausar` y escribe «hola» | vuelve la charla normal; `/codigo reanudar` retoma | ☐ |
| MC9 | `/codigo cerrar` | borra la copia y la transcripción; lo aprobado queda sin commit en tu repo | ☐ |
| MC10 | Gasta las 8 llamadas del día (o baja `claude_tope_2x.codigo_dia` a 1) | la siguiente dice «Tope de hoy del modo código alcanzado» y no llama | ☐ |

Para repetir también: `/bots reunion rondas=2 ¿conviene cifrar mis apuntes?` con un bot en `/bots nube`: el envío a OpenRouter ya cabe en 1500 caracteres (resumen del debate) y el investigador de la ronda 2 debe aportar algo nuevo, no solo «Coincido».

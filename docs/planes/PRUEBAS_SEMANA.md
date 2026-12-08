# Mis pruebas · lunes 7 a viernes 11 de diciembre

## Orden único (7-dic). Este es el orden; lo de abajo y `B8_ORDEN.md` son el detalle

Si algo contradice esta tabla, manda la tabla. Hazlo de arriba abajo; puedes partirlo en varios días. "Clave" es lo que
escribes tú en `config\settings.json`: al terminar cada bloque con clave, **quítala** (no la dejes en `false`).

| Paso | Clave | Qué haces (detalle) | Qué anotas (fila de la tabla de decisiones) |
|---|---|---|---|
| 1 | ninguna | Z4: prueba 2 (`Z4_PLAN.md`, sección 6; incluye A6 de B8) | puntos ❌ y app (fila 10) |
| 2 | ninguna | Wikipedia real: prueba 3 | «cumplido» sí/no y fugas (fila 6) |
| 3 | ninguna | `check_mcp`: prueba 4 | cuántos OK de 4 (fila 7) |
| 4 | ninguna | pip-audit: prueba 5 | 4 líneas OK sí/no (fila 9) |
| 5 | ninguna | `check_m_agente`: prueba 10b | aciertos __/3 y tiempo (fila 5) |
| 6 | ninguna | Seguridad: pruebas 14 a 18 | lo que salga mal (fila 12) |
| 7 | `asia_2_0` | Brain y confirmaciones: Guion, Parte 1 (cubre 6, 7 y A1) y prueba 8 y 8b | ✓ por fila (filas 2 y 3) |
| 8 | `asia_2_0` | `/mcp`: prueba 9 (A4) | lectura libre y escritura preguntada (fila 7) |
| 9 | `asia_2_0` | `/m`: prueba 10 (A2) | aciertos, preguntas, tiempo (fila 4) |
| 10 | `asia_2_0` | `/laboratorio`: prueba 11 (A5) | herramientas con resultado (fila 8) |
| 11 | ninguna, luego `asia_2_0` | Delegación: prueba 12 y, solo si salió bien, 13 (A3). Gasta de tu plan | versión de Claude Code (fila 1) |
| 12 | ninguna | Quita las claves (A8), marca la tabla de decisiones (la fila 11 ya está decidida) y pásamela | – |
| 13 | – | Con todo «Cumplido» o «A 2.x»: `B8_ORDEN.md`, Parte B; antes del push, la auditoría | rc de cada pytest |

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

- [ ] 1. Ensayo: aciertos __/3, preguntas ____, tiempo ____ (35–40 min estimados, sin verificar).

Anota el resultado, salga lo que salga. Si falla algo que parezca de Asia y no del modelo, pásame el JSON de
`logs\checks\` y la carpeta `check_m_*` que nombra la salida (de lo que falló quedan `PLAN.md` y `NOTAS.md`). En `03_slugify` y
`04_extraer_funcion` el plan debe tener **1 paso**: "Haz toda la tarea en este paso…" o el que escriba el modelo.

## Sin flag: Z4, web, MCP

- [ ] 2. **Z4** (B0): `Z4_PLAN.md`, sección 6 (~20 min). Si sale "1 de 2", anota las apps y cuántas ventanas tenían.
  **Repetir a mano tras los arreglos del 5-dic (noche):** puntos **5 y 6** (la maximizada ahora se maximiza otra vez
  si Windows la devuelve normal, y el foco vuelve a la terminal) y **9** (`/salir` avisa "No restauro" y al reabrir
  pregunta "¿Restauro?"; ya no borra el estado al salir). Si 5/6 siguen mal, anota qué app y pásame el mensaje.
  **Nuevo (6-dic):** al restaurar, las ventanas deben volver a su sitio en la pila y no al fondo (mira con Alt+Tab o apilando 3 ventanas solapadas antes de `/silencio`). Si no, anota el orden de antes y de después.
- [ ] 3. **Wikipedia** (B4; ahora cada hecho se comprueba contra su cita: si la cita no lo respalda, se descarta), con otra pregunta: el artículo no dice el año de la fórmula de interpolación.
  `& $py test\manual\check_aprender.py --real --motor wikipedia --consulta "en qué año nació Charles Hermite"`.
  Pasa si dice "cumplido" (1822) y "Fugas de la clave en logs/: ninguna". Si no, no insistas: pásame el JSON, que
  ahora anota las páginas leídas y las negadas.
  **Ya no pregunta** por las consultas ni las descargas de `es.` y `en.wikipedia.org` (`web.wikipedia_sin_preguntar`,
  encendida por defecto): si algo pregunta, tiene que ser otro sitio. Después, cada una debe estar en la bitácora:
  `Select-String wikipedia-sin-preguntar logs\permisos.jsonl | Select-Object -Last 8`.
- [ ] 4. **MCP de git** (B5): `& $py test\manual\check_mcp.py --config <tu copia de docs\ejemplos\mcp_git.json>`,
  apuntando a un repo de juguete. 4 OK; con "sí" crea la rama `asia/prueba-mcp`.
- [ ] 5. **pip-audit** (B7, sale a PyPI): `& $py test\manual\check_pip_audit.py`. 4 líneas OK.

## Con flag: Brain, MCP, laboratorio

- [ ] 6. **Brain** (B2): `/permisos`, `/permisos log hoy`; "recuerda que…" → "deshaz eso" → "sí".
- [ ] 7. **4 confirmaciones** (B1, B2), por texto y voz y con las frases de siempre: abrir app, confirmar cambio,
  "¿Borro…?", ejecutar en sandbox.
- [ ] 8. **Prohibido** (B1): con una regla "prohibido" de enviar en tus permisos, "envía esto a Gemini" se niega sin
  ofrecer "confirmar envío". En `/modo local` nada sale a la red. Quita la regla.
- [ ] 8b. **Wikipedia sin preguntar** (con `aprendizaje.activo`): en `/modo local`, una duda de Wikipedia no ofrece
  salir; en `/modo abierto` la consulta y las descargas preguntan como antes. En modo normal, con
  `"web": {"wikipedia_sin_preguntar": false}` en tu `settings.json`, vuelven a preguntar (quítalo al acabar).
- [ ] 9. **MCP desde Asia** (B5; la escritura ahora pregunta "¿Creo la rama X en el repositorio Y?"): añade el servidor a `mcp_servers` de tu `settings.json` (repo de juguete, no
  `C:\Asia`); `/mcp` lo lista, una lectura libre y una escritura preguntada.
- [ ] 10. **`/m`** (B3; `hacer` ahora dice "Corrida <id>": ese id, no el del plan, va en `retomar`): en una carpeta nueva, `/m plan crea suma(a, b) con su prueba` → `/m hacer <id>`. Di "no" a una
  pregunta y sigue con `/m retomar <id>`. Aplica el parche
  después de leer el diff. Con la prueba 10b, es lo que B3 pide en 2.0.
- [ ] 10b. **`check_m_agente`** (B3), sin flag: `& $py test\manual\check_m_agente.py --modo local`. Anota: ______.
- [ ] 11. **`/laboratorio`** (B7), en terminal nueva: una sola pregunta; con "no" no corre nada; con "sí", al menos 5
  herramientas con resultado y sin líneas repetidas.

## Delegación real (B6, B1). Sale a Anthropic y gasta de tu plan

- [ ] 12. **Antes**: la carpeta de la sesión del delegado no puede quedar dentro de ningún repo git (si tu carpeta de
  usuario tiene un `.git`, Asia se niega a abrirla: bórralo). La sesión del delegado arranca en **auto mode**: el hook
  de Asia debe seguir interceptando todo (las pruebas con ese modo pasan; con Claude Code real, sin verificar: mira
  `hook.jsonl`). `& $py test\manual\check_delegar.py --iniciar-sesion` (`/login`, `/exit`) y después
  `& $py test\manual\check_delegar.py`. Todo OK. Anota la versión de Claude Code: ______. Comprueba que tu sesión
  normal sigue igual. **Si algo sale MAL, no uses `/delegar`.**
- [ ] 13. Solo si 12 salió bien, con flag: `/delegar` en un repo de juguete con un `.env` inventado **versionado**.
  Pregunta antes, deja rama `asia/delegado-*`, solo propone la fusión y el valor no aparece en la salida ni en
  `hook.jsonl`.

## Seguridad antes del push, sin flag (no cierra ningún bloque)

En una carpeta de prueba:

- [ ] 14. Crear `test_x.py`, `pytest.toml` o `AGENTS.md`, y anexar a un `conftest.py`: pregunta; "confirmar cambio"
  lo aplica.
- [ ] 15. `New-Item -ItemType HardLink -Path b.txt -Target a.txt` y pedir un cambio en `b.txt`: avisa que cambia
  `a.txt`. Un enlace duro a un hook de `.git`: se niega.
- [ ] 16. La pregunta de la PS5: "No lo sé" y oferta de buscar en internet, sin fragmentos de la biblioteca.
- [ ] 17. "agrega una línea a config/defaults.json": dice que está protegido.
- [ ] 18. "abre chrome", "abre el bloc de notas", "abre vscode", "abre spotify"; `/pegar` con una captura.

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

- [ ] `config\settings.json` sin las claves `asia_2_0` ni `asia_2_x`.
- [ ] Pega en el chat lo que saliera MAL y los números del ensayo.

## Decisiones que salen de las pruebas (solo marca; 7-dic)

Una fila por criterio de cierre de `2_0_FALTA.md` (y de B8). Marca **una** casilla por fila y anota el número que salió.
Con «A 2.x» el criterio deja de bloquear 2.0 **por escrito** (esa marca es la que B8 pide). «Cumplido» no lo marques sin
haber hecho la prueba. Después de marcar, pásame la tabla y yo actualizo `2_0_FALTA.md`.

| # | Criterio | Prueba | Número o nota | ☐ Cumplido | ☐ A 2.x | ☐ Arreglar antes |
|---|---|---|---|---|---|---|
| 1 | Delegación real a Claude Code (B1.1 con la sesión propia) | 12 y 13 | versión: ______ | ☐ | ☐ | ☐ |
| 2 | «prohibido» y modo local paran las 4 confirmaciones | 7 y 8 | | ☐ | ☐ | ☐ |
| 3 | Comandos `/` solo con el flag; Brain con el flag | 6 | | ☐ | ☐ | ☐ |
| 4 | `/m` experimental a mano | 10 | aciertos __/1, preguntas ____ | ☐ | ☐ | ☐ |
| 5 | `check_m_agente --modo local` (informativo, ≥ 2/3 no bloquea) | 10b | __/3 | ☐ | ☐ | ☐ |
| 6 | Web real: Wikipedia con 1 cita (`aprendizaje.activo` sigue APAGADO) | 3 | «cumplido»: sí / no | ☐ | ☐ | ☐ |
| 7 | Servidor MCP real listado y usado desde `/mcp` | 4 y 9 | | ☐ | ☐ | ☐ |
| 8 | `/laboratorio` con ≥ 5 herramientas con resultado | 11 | herramientas: __ | ☐ | ☐ | ☐ |
| 9 | pip-audit (los modos ya pasaron a 2.x por tu decisión 9) | 5 | 4 líneas OK: sí / no | ☐ | ☐ | ☐ |
| 10 | Z4 en tu PC (sección 6 y 9 de `Z4_PLAN.md`) | 2 | puntos ❌: ______ | ☐ | ☐ | ☐ |
| 11 | Ningún check_* baja | batería de la noche (`RESUMEN_NOCHE.md`) | `check_rag --wikipedia 0`: 10/12 aceptado entonces; **ahora 12/12** con el experimento fusionado (la base es 12) | ☒ aceptar 10/12 | ☐ A 2.x | ☐ Arreglar el prompt de palabras clave |
| 12 | Seguridad antes del push (14 a 18 y la auditoría) | 14–18 | | ☐ | ☐ | ☐ |

Las decisiones 1 y 3 a 11 de `2_0_FALTA.md` ya están aceptadas por ti (6-dic): aquí solo se marca si **la prueba**
salió bien. Con todas las filas en «Cumplido» o «A 2.x», sigue `B8_ORDEN.md`, Parte B.

## Guion · B2 con el flag y las mejoras de 2.x (preparado el 7-dic; sin ejecutar)

Con Asia cerrada, escribe tú en `config\settings.json`: `"asia_2_0": true` (parte 1) y `"asia_2_x": true` (parte 2).
Trabaja en una carpeta de juguete nueva fuera de `C:\Asia`, con un archivo `nota.txt` y un `hola.py` que haga
`print("hola")`. Abre `asia` desde esa carpeta.

### Parte 1 · B2 (`asia_2_0`)

| # | Escribe | Debe salir | ✓ |
|---|---|---|---|
| 1 | `/permisos` | «Modo: normal. Hay alguien presente…» y las reglas | ☐ |
| 2 | `recuerda que mi color de prueba es verde` | confirma que lo recuerda | ☐ |
| 3 | `deshaz eso` y, si pregunta, `sí` | dice qué restauró; luego `qué recuerdas de mí` ya no trae el color | ☐ |
| 4 | `deshaz eso` otra vez | «No hay nada que deshacer en esta sesión.» | ☐ |
| 5a | **Confirmación 1, abrir app:** una parte del nombre: `abre look` | «¿Abro Outlook? s/N»; con `no`: «Vale, no abro Outlook.» Un nombre exacto abre sin preguntar | ☐ |
| 5b | **Confirmación 2, cambio:** `agrega una línea que diga prueba a nota.txt` | un diff y la petición de «confirmar cambio»; hasta que no lo escribas, `nota.txt` no cambia. Repite con `cancelar cambio` | ☐ |
| 5c | **Confirmación 3, olvidar:** `recuerda que mi animal de prueba es gato` → `olvida mi animal de prueba` | «¿Borro «…»? s/N» y lo que se borraría; con `no` se queda, con `sí` se borra | ☐ |
| 5d | **Confirmación 4, ejecutar:** `ejecuta hola.py en el sandbox` | «Ejecución preparada: …» con el aviso de que no aísla el sistema; `cancelar ejecución` → «Ejecución cancelada.»; repite y `confirmar ejecución` → sale `hola` | ☐ |
| 6 | Repite 5a a 5d **por voz** | las mismas preguntas; un «no» dicho no hace nada | ☐ |
| 7 | `/permisos log hoy` | conteos de hoy por decisión y nivel, y las últimas entradas; sin contenido de archivos ni el dato recordado | ☐ |
| 8 | `/modo local`, luego una pregunta que pediría internet | no ofrece salir. Vuelve con `/modo normal` | ☐ |

### Parte 2 · Las tres mejoras (`asia_2_x`)

| # | Escribe | Debe salir | ✓ |
|---|---|---|---|
| 9 | `/silencio`, `/ventana`, un mensaje, y `/escucha` + Enter con un video sonando | en la ventanita: `● Pensando…`, `● Lista`, `● Escuchando la reunión…` con la onda moviéndose | ☐ |
| 10 | `abre el bloc de notas` (cerrado) | «Abrí …: apareció su ventana.» | ☐ |
| 11 | `abre chrome` con Chrome ya abierto | «Lancé …; ya tenía ventanas abiertas y no vi una nueva» (o «apareció» si abrió otra); nunca afirma algo que no se vea | ☐ |
| 12 | `/opcions` | «No conozco el comando /opcions. ¿Quisiste decir /opciones?…» | ☐ |
| 13 | `/ayuda /silencio` y `/ayuda /zzzzqq` | la descripción con ejemplo; y «No conozco el comando /zzzzqq. (/opciones los lista todos)» | ☐ |

### Parte 3 · Lo cableado esta noche (`asia_2_x`), si queda tiempo

| # | Escribe | Debe salir | ✓ |
|---|---|---|---|
| 14 | Con una reunión de Zoom, Teams o Meet abierta: `/reunion`, y `sí` | pregunta antes de mirar; luego «Parece que estás en una reunión (…). Si quieres, escribe /silencio (yo no lo activo).» El modo silencioso **no** se activa solo | ☐ |
| 15 | `/auditar <carpeta de un repo de juguete con un .env>` (fuera de la carpeta actual) y `sí` | pregunta; informe con licencia y hallazgos; el `.env` en «No revisado»; no ejecuta nada | ☐ |

**Al terminar:** quita las dos claves de `config\settings.json` y comprueba que `/permisos` y `/ayuda` vuelven a ser
comandos desconocidos.


## Parte 4 · Cada pieza cableada de 2.x (añadido el 8-dic)

Con `"asia_2_x": true` en **tu** `config\settings.json`, y desde la carpeta de juguete. Lo de las partes 2 y 3
(ventanita, abrir apps, comando mal escrito, `/reunion`, `/auditar`) no se repite aquí.

**Qué anotar en todos:** ¿salió lo esperado?, la frase que no se entendió, cuántas veces preguntó y cuánto tardó.

### Orden de la Parte 4 (sigue los pasos; las filas de abajo dicen qué escribir)

Cierra Asia antes de cambiar `settings.json` y vuelve a abrirla. Puedes parar al final de cualquier paso. Ninguna clave
se pone en `config\defaults.json`.

| Paso | Claves en tu `settings.json` | Filas | Qué pruebas | Sale a internet |
|---|---|---|---|---|
| 1 | `"asia_2_x": true` | 9–15 (partes 2 y 3, si no las hiciste) | ventanita, apps, ayuda, `/reunion`, `/auditar` | no |
| 2 | igual | 16–19 | `/skills` | no |
| 3 | igual, más `"reversa"` en la fila 26 | 25, 26 | `/reversa` | no |
| 4 | igual | 27, 29, 28 | `/modelos recomendar`, «borra el archivo», `/buscar` en frío | no |
| 5 | igual | 21, 24 | `/vigia` sin git; `/buscar --web` en modo local | no |
| 6 | igual | 23 | `/buscar --web` (B4: Brave no está programado, no hay nada que probar) | sí, pregunta antes |
| 7 | más `"vigia": {"git_real": true}` | 22 | git real del vigía (B3), con **un** repo | sí, pregunta antes |
| 8 | más `"asia_2_0": true` | 20 | `/mcp politica` y `/mcp autorizar` | no |
| 9 | opcional: `"asia_2_0"` y `"proveedores_2x"` | ver abajo | Gemini de respaldo (B2, B5) | sí, **cuesta dinero** |

Al terminar, quita de `config\settings.json` todas las claves que añadiste.

### Filas

| # | Prepara | Escribe | Debe pasar | Anota | ✓ |
|---|---|---|---|---|---|
| 16 | Copia `docs\ejemplos\skills\planos-dxf` a `C:\Asia\skills\planos-dxf` | `/skills` | lista la skill como «sin aprobar» o «aprobada», con sus herramientas | si la descripción basta para saber qué hace | ☐ |
| 17 | | `/skills auditar planos-dxf` | informe con licencia y hallazgos; no ejecuta nada | hallazgos que no entiendas | ☐ |
| 18 | | `/skills aprobar planos-dxf` y `no`; repite y `sí` | pregunta con el hash; con `no` no queda aprobada | si la pregunta dice claro qué apruebas | ☐ |
| 19 | Cambia una letra de su `SKILL.md` | `/skills` | «CAMBIÓ desde que la aprobaste» | | ☐ |
| 20 | Además `"asia_2_0": true` (`/mcp` es de 2.0). En `mcp_servers`, un servidor sin autorizar (modelo: `docs\ejemplos\mcp_git.json`, con un repo de juguete) | `/mcp`, luego `/mcp politica <nombre>` y `/mcp autorizar <nombre>` | sin autorizar no se lanza; «autorizar» siempre pregunta y dice que no instaló nada | si la orden mostrada coincide con tu config | ☐ |
| 21 | | `/vigia` y `/vigia alta C:\archivo_repos\<un repo>` | sin `"vigia": {"git_real": true}`, la lista está vacía y el alta dice que el git real no está conectado | si el aviso dice qué hacer | ☐ |
| 22 | **Solo si quieres usar internet:** añade `"vigia": {"git_real": true}` | `/vigia alta <copia>`, `/vigia revisar <id>`, `/vigia resumen <id>` | pregunta antes de salir; informe de lo nuevo; nunca aplica ni copia | si el resumen sirve para decidir | ☐ |
| 23 | | `/buscar --web quién fue Charles Hermite` | pregunta antes de salir; fuentes y si lo mencionan 2 sitios; Brave no aparece | motores que fallen y por qué | ☐ |
| 24 | `/modo local` | `/buscar --web quién fue Charles Hermite` | no sale nada; vuelve con `/modo normal` | | ☐ |
| 25 | | `/reversa <un .exe tuyo>` sin anotarlo | se niega y menciona `reversa.objetivos` | | ☐ |
| 26 | Anótalo: `"reversa": {"objetivos": [{"ruta": "C:\ruta\tu.exe", "permiso": "propio"}]}` | `/reversa <el mismo .exe>` | informe y «Habría corrido: …»; no ejecuta ninguna herramienta | si la lista de herramientas tiene sentido | ☐ |
| 27 | | `/modelos recomendar` y `/modelos recomendar code` | tu GPU y RAM, modelos que caben «sin verificar»; no descarga nada | si alguno que usas aparece como que no cabe | ☐ |
| 28 | Reinicia Asia y que no haya modelos cargados | `/buscar cómo funciona el PID en Bolitabot` | respuesta como siempre | segundos hasta la respuesta (antes ~22, ahora ~18) | ☐ |
| 29 | | `borra el archivo nota` | «Asia no borra archivos ni carpetas…»; el archivo sigue | | ☐ |

**Opcional, proveedores (paso 9):** pon la clave tú en la variable de entorno `GEMINI_API_KEY` (nunca en
`settings.json`) y abre una terminal nueva. Con `"asia_2_0": true` y `"proveedores_2x": {"externos": ["gemini"]}`, al
aprender de la web (`/aprender`) el modelo local va primero y cada envío a Gemini pregunta. El tope de 5 USD/mes se
calcula con tarifas estimadas, sin verificar contra el precio actual: confírmalo antes.

**Opcional, búsqueda híbrida:** `"conocimiento_2x": {"hibrido": true}` cambia `/saber` (necesita además `asia_2_0` y `asia_2_x`). Sigue apagada hasta que
decidas (A7 de `DECISIONES_PENDIENTES.md`); el primer resultado de BM25 ya no baja.

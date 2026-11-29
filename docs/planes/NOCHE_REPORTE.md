# Reporte de la noche · 29-nov-2026

B3 y el trabajo nocturno (B4 a B7). Todo en `main`, **sin push**, con `asia_2_0` **apagado**.

**Respetado:** no instalé nada, no descargué modelos, no usé red, no corrí ningún modelo ni lancé Claude Code, no leí
tu sesión, no toqué `config/` ni `memory/*.json` y no apliqué los parches de rea. En C: hubo siempre más de 53 GB
libres. No hizo falta revertir ningún paso.

## 1. Commits

| Commit | Paso | pytest completo (pasan, 2 saltadas, rc=0) |
|---|---|---|
| (previo) | línea base, con la nota de B7 sin confirmar | 5075 |
| `6d08bd5` | Nota en B7: primero el falso "limpio" | el de la línea base |
| `22082e8` | Regla de modelos en CLAUDE.md | sin pytest, como pediste |
| `8a7beda` | B3: un "no" a pytest para a M; retomar y diff | 5082 |
| `74f89b1` | B3.1: `/m` | 5102 |
| `8632a58` | B3: arreglos de la revisión | 5120 |
| `5c6ced8` | B3.2: un solo modelo (pruebas; el código entró en B3.1) | 5126 |
| `4c6dc72` | B3.3: `check_m` y cierre de B3 | 5130 |
| `88bb5ea` | B4.1: extractor local de afirmaciones | 5133 |
| `9fc8eda` | B4.2: `check_aprender --real` y la clave en redirecciones | 5144 |
| `23380e5` | B5.1: `mcp-server-git` y `repo_path` | 5158 |
| `26818aa` | B5.2: `check_mcp` | 5164 |
| `d2f1e0c` | B6.1: ruta absoluta del delegado | 5172 |
| `e5507c9` | B6.2: sesión prestada (decisión 7a) | 5196 |
| `b178567` | B6.3: `check_delegar` | 5201 |
| `fc59203` | B6.4: `/delegar` | 5212 |
| `9e12aec` | B6: arreglos de la revisión | 5225 |
| `9b17877` | B7.1: sin falso "limpio" | 5321 |
| `1710050` | B7.2: un "sí" por corrida | 5331 |
| `19ddc16` | B7: arreglos de la revisión | 5339 |

El commit de este reporte lleva su resultado en el mensaje. En dos mensajes (`23380e5` y `9b17877`) puse la cifra antes
de leerla; los corregí con `--amend` en el momento, siendo el último commit y sin push.

## 2. Lo más importante que apareció

Fallos que ya estaban en el código, todos arreglados y con prueba:

| Dónde | Qué pasaba |
|---|---|
| Secretos | `.credentials.json`, tu sesión de Claude Code, no estaba en ninguna lista de secretos |
| Brave | tu clave viajaba a cualquier servidor al que Brave redirigiera (nunca llegó a correr con red) |
| MCP | con `repo_path`, leer un repositorio fuera de tu carpeta era libre |
| Laboratorio | una herramienta caída salía "limpio"; `atheris` salía limpio sin analizar nada; `pip-audit` auditaba el entorno de Asia y no el repo |
| `.gitignore` de la biblioteca | no entendía `[...]` ni `\#`: un archivo ignorado así sí se indexaba |
| M | un paso con la palabra "push" se bloqueaba como `git push` |

Las tres revisiones de Opus hallaron además fallos en lo nuevo (arreglados): en `/m`, lo que las pruebas del modelo
dejaban en el sandbox entraba al parche o falseaba las siguientes (3 graves reproducidos y 5 menores); en `/delegar`,
un `claude.cmd` dejaba que la tarea ejecutara órdenes en tu máquina, y quedaban procesos vivos (5 en total); en el
laboratorio, 4.

## 3. Lo que quedó a medias

Ningún bloque cumple todavía su criterio "Terminado": todos piden modelo, red, instalaciones o que estés delante.

| Bloque | Hecho | Falta |
|---|---|---|
| B3 | `/m` completo con modelo falso y la guardia real | medir con el 7B: **48 preguntas como mínimo**, ~2 h |
| B4 | extractor local y prueba de humo | red real; precio de Brave; paso 3 (estado de red, opcional) sin hacer |
| B5 | configuración de ejemplo y `check_mcp` | instalar `mcp-server-git`; el segundo servidor no se hizo |
| B6 | `/delegar` y todas sus defensas, con delegado falso | `check_delegar` con Claude Code real |
| B7 | sin falso "limpio" y un "sí" por corrida | instalar herramientas, grabar salidas reales y correrlo |
| B8 | no tocado (enciende el flag) | todo |

**Sin verificar contra las herramientas reales:** nombres de herramientas de `mcp-server-git`; formato del hook de
Claude Code y que acepte la sesión copiada; códigos de salida y forma de los informes de cada analizador (si no
coinciden, saldrán "desconocido").

La decisión 14 del plan (proteger `programados.json` y `gastos.jsonl`, y tiempo límite del PDF) no pertenece a ningún
bloque y no la hice.

## 4. Decisiones que necesito de ti

1. **Renovación de tu sesión al delegar.** Si Claude Code renueva el token dentro de la copia, la copia se borra y tu
   sesión real podría quedar invalidada. *Recomiendo:* correr `check_delegar` una vez; si después Claude Code te pide
   iniciar sesión, pasar a una sesión propia para el delegado (inicias sesión una vez en un `HOME` suyo que se
   conserva). No recomiendo copiar el archivo de vuelta: dejaría que el delegado escriba en tu sesión.
2. **Si Claude Code no acepta la copia:** la alternativa b del plan (tu `HOME` real) no la implementé. *Recomiendo* la
   misma sesión propia del punto 1 antes que darle tu `HOME`.
3. **Parches de rea:** ya porté los estados. *Recomiendo* portar la auditoría de lo que git sigue como un adaptador más
   (por el motor) y el umbral `fail_on` solo si vas a usarlo en un script; descartar su ejecutor y su CLI.
4. **`pip-audit -r`** puede descargar paquetes y ejecutar su código de instalación (la pregunta ya lo dice).
   *Recomiendo* dejarlo así y contestar que no en repos que no sean tuyos.
5. **Criterio de B4 ("cita y ≥ 2 fuentes").** Con Wikipedia sola no se puede: cuenta como una fuente. *Recomiendo*
   medirlo con Brave, o aceptar para Wikipedia una cita con una fuente.
6. **Criterio de B3.** ¿Mantienes ≥ 6/10 con 48 preguntas o más? *Recomiendo* empezar con 3 tareas y decidir con esos
   tiempos.
7. **Redirecciones al descargar páginas:** una a otro dominio público se sigue sin volver a preguntar. *Recomiendo*
   tratar el dominio nuevo como otra descarga (una pregunta más), antes de encender el aprendizaje.
8. **Decisión 14:** *recomiendo* hacerla como primer paso de B8, antes de encender el flag.

## 5. Decisiones que tomé sin preguntarte

- `/m plan` solo propone los pasos; `/m hacer` copia tu carpeta (tope 300 archivos y 3 MB; si no cabe, se niega) a un
  sandbox en `%LOCALAPPDATA%\Asia\m` y deja un parche que no aplica. Dentro de `data/`, la guardia habría tenido que
  dejar leer todo `data/`.
- M no escribe archivos ocultos. openrouter y directo, en los `check_m`, quedan para 2.x.
- Un "no", u otro mensaje, a la pregunta de pytest para la corrida; se retoma con `/m retomar <id>`.
- El extractor de B4 es el 7B (1024 tokens). Los resultados MCP salen con los secretos redactados.
- El delegado tiene que ser un `.exe`. Delegar a un externo pregunta siempre, aunque tengas una regla libre.
- Cambié una prueba existente en B3 (sin respuesta, M ya no sigue hasta el modelo fuerte) y otra en B7 (el tiempo
  agotado ahora es "desconocido"). El golden de 2.0 solo cambió por las líneas nuevas de `/opciones`; el de 1.0, nada.
- Los cierres de bloque van en el commit de su último paso. B3.2 es un commit solo de pruebas.

## 6. Pruebas manuales nuevas para ti

Desde `C:\Asia`, con `$py = ".venv\Scripts\python.exe"`. Las que usan `/` necesitan que pongas `"asia_2_0": true` en
tu `config/settings.json` (y volver a `false`). Todas preguntan por la terminal.

1. **`/m` (B3).** En una carpeta pequeña de juguete: `/m plan crea suma(a, b) con su prueba` → `/m hacer <id>` → "sí" a
   cada pytest → revisar el parche y aplicarlo con el comando que te da. Prueba también a decir "no" y luego
   `/m retomar <id>`, y un "sí" por voz.
2. **Medir M con el 7B.** Primero una tarea: `& $py test\manual\check_m.py --modo local --tarea 03_slugify`. Luego
   `& $py test\manual\check_m.py --modo local` y `& $py test\manual\check_m_agente.py --modo local`. Resultados en
   `logs\checks\`.
3. **Web real (B4).** `& $py test\manual\check_aprender.py --real --motor wikipedia`; con `BRAVE_API_KEY` puesta (y su
   precio verificado en su web), `--motor brave`. Debe decir "Fugas de la clave en logs/: ninguna".
4. **MCP (B5).** Instala `mcp-server-git` con versión fija (pide descarga). **Copia** `docs\ejemplos\mcp_git.json`
   fuera del repo, cambia `VERSION` y las dos rutas, y `& $py test\manual\check_mcp.py --config <tu copia>`. Responde
   "no" a la escritura si no quieres la rama de prueba.
5. **Delegación real (B6).** `& $py test\manual\check_delegar.py` (sale a Anthropic). Tiene que dar todo OK; si "el
   hook anotó llamadas" sale MAL, **no uses `/delegar`**: el hook no está protegiendo. Lee la salida completa que
   indica y **abre Claude Code después para ver si tu sesión sigue viva** (decisión 1). Luego, `/delegar` en un repo de
   juguete.
6. **Laboratorio (B7).** Tras instalar lo aprobado: `/laboratorio`. Debe haber una sola pregunta por la corrida más la
   de `pip-audit`; responde "no" una vez y comprueba que no corre nada. Revisa qué sale "desconocido".

Siguen pendientes las de antes: B2 (`/permisos log hoy`, "deshaz eso" y las 4 confirmaciones), Z3 y Z4.

## 7. Modelos

| Parte | Modelo |
|---|---|
| Diseño, implementación, pruebas, documentos y arreglos de las revisiones | Sonnet 5.5 (sesión) |
| Revisiones de seguridad y permisos: B3, B4–B6 y B7 (solo lectura) | Opus 5.5 (tres subagentes) |
| pytest | en segundo plano, sin subagente |

No usé Haiku ni ningún modelo superior a Opus 5.5. B6 estaba planeado como "Opus"; lo implementó Sonnet y Opus lo
revisó.

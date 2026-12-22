# Shannon · nota de archivo (12-dic-2026)

**Estado: solo lectura. No se ejecuta.** Esta nota no es un punto a implementar. Lo que sigue sale de leer el README,
`docs/` y la licencia del commit copiado; nada está probado.

## Qué es

Pentester autónomo de aplicaciones web y sus APIs, de Keygraph (https://github.com/KeygraphHQ/shannon). Lee el código
fuente de la app (caja blanca) y lanza exploits reales contra la app en marcha; solo reporta lo que logra demostrar.

Copia: mirror en `C:\archivo_repos\KeygraphHQ__shannon.git`, commit `ccd96a286f635c6d1d7ccab1e353f7146ed81fc0`
(rama `main`, 2-dic-2026), clonado el 12-dic-2026. No se hace `git remote update`.

## Uso permitido

- **Solo mis sistemas de prueba**, con datos desechables. **Nunca producción.**
- Nada ajeno: ni sistemas, ni repos, ni apps.
- Sus agentes crean usuarios, envían formularios, cambian o borran datos y generan tráfico saliente. Para máximo
  aislamiento, su documentación recomienda una máquina virtual desechable.
- No escanear código en el que no confíe: el contenido del repo puede inyectar instrucciones a sus agentes.
- El mirror trae `CLAUDE.md`, `.claude/`, `.agents/` y skills (`plugins/`). Son datos archivados: no se siguen ni se
  copian a `skills/` de Asia.

## Requisitos para usarlo (hoy no se instala nada)

| Requisito | Detalle |
|---|---|
| Docker | Obligatorio (contenedor del escáner y un servidor Temporal) |
| Node.js 22+ | Para el flujo recomendado con `npx` |
| Windows | Solo dentro de WSL2 (Docker Desktop con ese backend); Windows nativo y Git Bash no se admiten |
| Modelo | API propia (Anthropic, OpenAI, xAI\*, AWS Bedrock u otro) o local compatible con OpenAI (Ollama, LM Studio, vLLM) |
| Código fuente | El de la app a probar |
| Tiempo y costo | Según ellos, 1 a 1,5 h por corrida completa, más lo que cobre la API |

\* xAI figura como no soportado hoy: sus modelos rechazan tareas de ciberseguridad.

- Con API externa, **código fuente y contexto de la app salen hacia ese proveedor**: nada confidencial, y nunca las
  claves de Asia sin decidirlo antes.
- Anthropic y OpenAI aplican salvaguardas que pueden cortar un escaneo; Shannon pide tramitar la verificación de
  seguridad antes de la primera corrida.
- Con modelo local, ellos avisan de que un modelo flojo da resultados peores. En esta PC, con unos 1,7 GB de RAM libre,
  Docker más un modelo local probablemente no quepan (sin medir).

## Riesgo de licencia (AGPL-3.0)

- El repo de Asia es público. Copiar o adaptar código, prompts o skills de Shannon dentro de Asia obligaría a publicar
  la obra combinada bajo AGPL-3.0 con sus avisos. Lo mismo vale para una versión modificada que se ofrezca por red.
- Regla: **nada de Shannon entra en `C:\Asia`**: ni código, ni prompts, ni plantillas de configuración, ni
  dependencia, ni submódulo.
- Invocarlo sin modificar como programa aparte (línea de comandos) y leer sus informes es la vía de menor riesgo. No
  es asesoría legal.
- La licencia anotada es la del `LICENSE` de la raíz. `LICENSES/` trae además Apache-2.0 y MIT de terceros. Keygraph
  ofrece licencia comercial para otros términos.

## Propuesta de fusión con ARTEX (2.x)

ARTEX ya está archivado y diseñado como servicio aparte (`2x_DISENO.md`, sección 3). Dos opciones:

| Opción | Qué es | A favor | En contra |
|---|---|---|---|
| A. Reutilizar solo ideas | Escribir desde cero en el Laboratorio lo que sirva | Sin contagio de licencia ni instalaciones | No da un pentester |
| B. Herramienta aparte | El Laboratorio lo invoca, igual que a ARTEX | Se usa tal cual | Docker, WSL2, Node, RAM y modelo |

**Recomendada: A ahora; B solo si más adelante hay entorno aislado y lo pides.** No fusionar código en ningún caso.

Ideas reutilizables (escritas de nuevo, sin copiar texto ni código):

- Sin exploit demostrado, no se reporta.
- El repo a probar se monta de solo lectura en un contenedor desechable.
- El resultado trae evidencia reproducible y pasa revisión humana.

Si se llega a B: ARTEX y Shannon comparten la misma puerta (nivel Red + Ejecutar, pregunta cada vez, `objetivos.json`,
salida de red limitada desde fuera) y corre **uno a la vez**. Shannon sirve cuando tengo el código de la app; ARTEX
queda para lo demás.

## Verificación del 18-dic (rama `laboratorio-plus`)

Solo lectura; nada se ejecutó ni se clonó de nuevo. El mirror existe (`C:\archivo_repos\KeygraphHQ__shannon.git`), `main` sigue en
`ccd96a2…` y su `LICENSE` es AGPL-3.0. La nota cubre: **requisitos** (tabla de arriba), **licencia** (regla «nada de Shannon entra en
`C:\Asia`») y **convivencia con la futura integración** (opción A ahora, B solo con entorno aislado y tu pedido). Quedan claros, sin
cambiar nada de lo anterior, tres puntos de convivencia con lo nuevo de esta rama:

- **Mismo sandbox que el Laboratorio** (`2x_DISENO.md`, sección 24): si algún día se invoca, solo en una VM desechable sin tus claves ni
  `C:\Asia`, con salida de red limitada desde fuera, **uno a la vez** (con ARTEX) y con objetivo en `objetivos.json`.
- **Nunca por el acceso remoto:** ninguna acción de la lista de Cloudflare (sección 26) lo lanza; un webhook o un mensaje desde el celular
  no puede encenderlo.
- **Nunca con el modelo sin censura** ni con las claves de Asia: el modelo reservado (sección 25) es solo `/laboratorio explicar`; si usa
  API externa, el código de la app a probar sale a ese proveedor y eso se decide aparte.

Si falta el mirror en otra PC: `git clone --mirror https://github.com/KeygraphHQ/shannon.git C:\archivo_repos\KeygraphHQ__shannon.git`
(solo clonar; **no** `git remote update` ni ejecutarlo).

# Qué falta para cerrar Asia 2.0 · 5-dic-2026

Estado de `main` en `7f6a387`. Sustituye la versión del 4-dic (`git show 9aac3c1:docs/planes/2_0_FALTA.md`). Aquí
"pendiente" es solo lo que sigue sin hacer; lo hecho va aparte. **Ningún bloque está terminado.** Sin correr modelos ni
usar la red para escribirlo.

## Ya hecho (fuera de pendientes)

| Qué | Dónde |
|---|---|
| Código de B1 y B2: huecos de seguridad, motor de sesión, comandos de 2.0, vetos, golden con y sin flag | notas "Hecho" de `2_0_PLAN.md` |
| B1: "envía esto a Gemini" se veta al prepararlo, con el flag | `8828605` |
| B3: `/m plan\|hacer\|retomar\|estado`; una tarea de una sola función queda en un paso, también al dividir | `de480f7`, `7285a1f` |
| B4: extractor local, redirecciones que preguntan, TLS con certifi, el JSON de la prueba real anota las páginas | `72e4309` |
| B5: cliente MCP; `mcp-server-git` instalado y `check_mcp` 4/4 en un juguete (29-nov) | notas de B5 |
| B6: ruta absoluta, sesión propia, `check_delegar`, `/delegar`, una sola delegación a la vez | `40f557c` |
| B7: Laboratorio con 7 herramientas con resultado; `pipx install` y `uv tool install` preguntan por el paquete | `43f7699` |
| Decidido e implementado: crear un `test_*.py` o `*_test.py` pide confirmación | `ccf4a14` |
| Los 4 puntos "implementables sin decisión" del 4-dic (el 4, preparar las pruebas, el 5-dic por la noche) | `43f7699`, `8828605`, `40f557c`, `test/conftest.py` |
| Lote del 5-dic (noche): delegado (limpieza con archivos ocupados, sesión fuera de repos git, "no hubo cambios", hook en auto mode), Z4 (maximizada, `/salir`), Aprender (la cita respalda el hecho), `/m` (id de la corrida), mensajes (borrar ruta, Diff nuevo, añadir línea, preguntas MCP) | `RESUMEN_NOCHE.md` |
| Push de `main`: `origin/main..main` no tiene commits (según la referencia local, antes de esta noche) | – |

## Criterios de cierre (2_0_PLAN.md, sección 6)

| Criterio | Hoy | Pendiente |
|---|---|---|
| Variantes de B1.1 sin el `.env` falso | cumplido en pytest | con Claude Code real (B6) |
| M y delegado no corren pytest sin preguntar | cumplido en pytest | – |
| "prohibido" y modo local paran las 4 confirmaciones | cumplido en pytest | prueba manual |
| Comandos `/` solo con el flag | cumplido en pytest | prueba manual |
| Golden de 1.0 y golden con flag | cumplido en pytest | – |
| `/m` (experimental) y `check_m_agente --modo local`; `check_m` ≥ 6/10 pasó a 2.x (R9) | sin medir | `/m` a mano y `check_m_agente` |
| Web real: Wikipedia con 1 cita | **no cumplido**: el 4-dic no citó nada (el dato pedido no está en el artículo) | otra corrida con la pregunta de Hermite |
| Un servidor MCP real listado y usado | `check_mcp` en un juguete | usarlo desde `/mcp` |
| Delegación real a Claude Code | nunca lanzada | `check_delegar.py` y una delegación |
| `/laboratorio` con ≥ 5 herramientas | 7 con resultado, fuera de `/laboratorio` | corrida con `/laboratorio` |
| Ningún check_* baja | sin medir desde el 16/17-nov | batería de B8 |
| pytest rc=0 en cada commit | último completo: ver `RESUMEN_NOCHE.md` | – |
| Flag en `defaults.json`, vuelta atrás probada, `INSTALAR_2.0.md`, CONTEXTO, `v2.0` | `INSTALAR_2.0.md` y los scripts de B8 preparados | encender, ensayar, borrar `PLAN.md`, etiquetar |

## Pendiente por bloque

### B0
- Z4 a mano (`Z4_PLAN.md`, sección 6), sobre todo 5-6 (maximizada) y 9 (`/salir`): arreglados el 5-dic por la noche solo con ventanas falsas.

### B1
- Manual: las variantes de B1.1 con Claude Code real (va con B6).
- Decisiones: Z4 (una regla no puede nombrar una app y la vigilancia no vuelve a consultar tras el "sí"); el modo
  autónomo del aprendizaje sigue libre aunque te vayas; el filtro de Bash del hook es heurístico. ¿Aceptados en 2.0?

### B2
- Manual (el "Terminado"): con `"asia_2_0": true` en tu `settings.json`, `/permisos log hoy`, "recuerda que…" →
  "deshaz eso" → "sí" y las 4 confirmaciones por texto y voz; luego quitar la clave.
- Decisiones: Z4 usa su propio motor, no el de la sesión; una regla sobre una subcarpeta no para indexar, resumir ni
  `/saber` de la carpeta que la contiene; Ctrl+C no corta el analizador o el pytest en curso; el tick da por hecho un
  programado de tipo acción sin ejecutarlo; una regla "preguntar" no hace preguntar en las confirmaciones de 1.0.

### B3
- Manual: `/m plan` → `hacer` → `retomar` y `check_m_agente --modo local`. `check_m` es informativo (R9).
- Límites: el `.gitignore` de una carpeta superior no se lee al copiar a `/m hacer`. La comprobación de borrados no
  vigila métodos, variables ni las funciones de los propios archivos de prueba.

### B4
- Manual: `check_aprender --real` con "en qué año nació Charles Hermite" (PRUEBAS_SEMANA, punto 3), 0 claves en
  `logs/`, y encender `aprendizaje.activo`.
- Límites: el modelo solo ve los primeros 6000 caracteres de cada página; R7 resuelve por DNS la primera dirección antes
  de preguntar.

### B5
- Manual: añadir el servidor a `mcp_servers` de tu `settings.json` y usar `/mcp` sobre un repo que no sea `C:\Asia`.
- Decisión: `git_show`, `git_diff` y `git_log` muestran cualquier archivo versionado; solo lo frenan el filtro de
  secretos y `puerta_git`.

### B6
- Manual: la sesión del delegado arranca en auto mode (comprobar con Claude Code real que el hook sigue interceptando); `check_delegar.py --iniciar-sesion` y una delegación real en un repo de juguete con un `.env` falso. Anotar
  la versión de Claude Code.
- Decisión nueva: `/delegar` ya no pregunta "¿Lo fusiono?" (Asia nunca fusiona; propone la orden). Con 0 commits dice "No hubo cambios" y borra la rama vacía.
- Decisiones: si Claude Code no acepta la carpeta propia, `/delegar` queda sin usar (R2); carrera entre comprobar un
  enlace y borrar; las reglas `deny` van en las dos formas de ruta sin saber cuál usa Claude Code.

### B7
- Manual: `/laboratorio` sobre Asia con el flag; `check_pip_audit.py` (sale a la red).
- Triage de la noche: `LAB_TRIAGE.md` (163 altos: 0 reales; `.bandit` no existe y el adaptador no lo pasa).
- Decisiones: ¿se respeta el `.bandit` de la raíz? (D2 y PRUEBAS_SEMANA dan por hecho que sí); ¿se activan los modos de
  pip-audit?; ¿`pipx run` y `uvx` piden la pregunta del paquete?; menores abiertos de las revisiones (2_0_PLAN, B7).

### B8
- Previo: cada criterio cumplido o movido a 2.x **por ti y por escrito**; quitar `asia_2_0` de tu `settings.json`.
- Manual, con `scripts/b8/` y `B8_ACTIVACION.md`: rama `pre-2.0-flag`, pytest de partida, batería de check_*, prueba
  de humo y ensayo de la vuelta atrás.
- Código (lo apruebas tú, toca `config/`): `"asia_2_0": true` en `config/defaults.json` y, en el mismo commit,
  `test/test_comandos2.py::test_flag_apagado_por_defecto`, con pytest completo.
- Cierre: borrar `PLAN.md`, etiqueta local `v2.0`.
- Decisión: `--sin-2-0` no existe en el launcher (la vuelta atrás no lo necesita).

## Menores de la revisión del 4-dic, sin arreglar
- Toda ruta de red se niega con el mensaje "es un archivo protegido".
- Crear sobre una carpeta existente como `.vscode` lanza un error sin capturar.
- Un pendiente antiguo sobre un archivo con enlaces se niega.
- El aviso del parche de M no mira carpetas como `.vscode`.
- `file_tool` aún escribe sin reemplazo atómico (5-dic).

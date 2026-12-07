# B8 · El orden de mañana (7-dic-2026)

Para Santiago. Todo desde `C:\Asia`, en PowerShell, sin push en ningún paso. Cada paso dice **con qué debe salir**; si
sale distinto, para y pásame la salida.

> **Estado de partida (noche del 6 al 7-dic):** `main` sin cambios de config y con `asia_2_0` apagado. Se corrió el paso 1
> y el paso 2 de B8 (rama local **`pre-2.0-flag`** y batería de check_*, flag apagado). **La rama `b8-flag` NO existe:** un
> check bajó frente a la línea base (`check_rag --wikipedia 0`: 10/12, base 11, reproducible en 3 corridas) y la orden de
> la noche era crearla solo con todo verde. `check_m_agente --simulado` no se puede medir sin ti (pide tu «sí» por la
> terminal antes de cada pytest). Detalle: `RESUMEN_NOCHE.md`. **Tú decides** si 10/12 es aceptable (pasarlo a 2.x por
> escrito en `2_0_FALTA.md`) o se arregla primero; después, la Parte B lo crea.

> **Propuesta (noche del 7 al 8-dic), sin aplicar: aceptar 10/12 en `check_rag --wikipedia 0`.** Tres corridas
> idénticas (`logs/diag_wikipedia_8dic.txt`). No es una regresión del código de Asia: `core/rag/keywords.py` y
> `wikipedia.py` solo cambiaron anotaciones desde la medición del 11/12, y las opciones de la llamada al modelo no
> cambiaron. Con temperatura 0 la salida es estable, así que tampoco es azar: el modelo da hoy otras palabras clave.
> Causa probable, **no demostrada**: Ollama pasó de 0.40.14 a 0.40.21. Si la aceptas, anótalo en `2_0_FALTA.md` y en la
> batería la columna «No puede bajar de» pasa a 10/12 (`scripts/b8/bateria.ps1` sigue diciendo 11/12: no lo toqué).

```powershell
cd C:\Asia
$py = ".venv\Scripts\python.exe"
git status --short          # debe salir vacío (o solo .vscode/ y docs/parches/)
git branch --list pre-2.0-flag            # debe salir
```

## Parte A · Tus pruebas manuales (en `main`)

**El orden y lo que anotas están en `PRUEBAS_SEMANA.md`, «Orden único»**, que incluye pruebas que aquí no salen
(Wikipedia, `check_mcp`, pip-audit, `check_m_agente`, seguridad). A1–A8 son solo el detalle. Z4 (A6) va **sin** la
clave.

Las pruebas con flag las haces con **`"asia_2_0": true` en tu `config\settings.json`** (lo escribes tú). Un modelo a la
vez: `ollama ps` entre una y otra.

### A1 · B2: Brain con el flag

1. Pon `"asia_2_0": true` en `config\settings.json`. Comprueba:
   ```powershell
   & $py -c "from config.settings_manager import SettingsManager as S; print(S().get('asia_2_0', False))"
   ```
   **Debe decir `True`.**
2. Abre `asia`. **Sin errores al arrancar.** `/opciones` muestra los comandos de 2.0.
3. `/permisos` y `/permisos log hoy`. **Debe salir** la lista de reglas y las entradas de hoy (aunque sean pocas).
4. "recuerda que mi color de prueba es verde" → "deshaz eso" → responde "sí". **Debe salir**: la pregunta de
   deshacer, y después la entrada ya no está (`memory\` vuelve a como estaba).
5. Las **4 confirmaciones por texto** y luego **por voz**, con las frases de siempre. **Debe salir** la misma frase que
   en 1.0 en cada una, y un "no" no hace nada:
   - Abrir app: "abre look" → «¿Abro Outlook? s/N»; con "no": «Vale, no abro Outlook.»; repite y con "sí" abre.
     Un nombre exacto ("abre el bloc de notas") abre **sin** preguntar: es lo esperado.
   - un cambio propuesto en un archivo de prueba → "confirmar cambio" lo aplica.
   - "olvida X" → "¿Borro «X»?" → "sí" borra.
   - ejecutar en sandbox → pregunta antes.
6. `/modo local`: nada sale a la red (una duda de Wikipedia no ofrece salir).

### A2 · B3: `/m` (experimental)

En una carpeta nueva y vacía fuera de `C:\Asia`:
```
/m plan crea suma(a, b) con su prueba
/m hacer <id que diga "Corrida …">
```
Di "no" a una pregunta y sigue con `/m retomar <id>`. **Debe salir**: un plan de 1 paso, una pregunta antes de cada
pytest, un parche que **tú** aplicas después de leer el diff. `/m estado` lista la corrida. Anota aciertos y tiempo.

### A3 · B6: delegación real (sale a Anthropic y gasta de tu plan)

```powershell
& $py test\manual\check_delegar.py --iniciar-sesion     # /login, y luego /exit
& $py test\manual\check_delegar.py
```
**Debe salir** todo OK. Anota la versión de Claude Code. Si algo sale mal, **no uses `/delegar`** y salta a B1.
Solo si salió bien: `/delegar` en un repo de juguete con un `.env` inventado versionado: pregunta antes, deja rama
`asia/delegado-*`, solo propone la fusión y el valor falso no aparece en la salida.

### A4 · B5: `/mcp` sobre un repo que no sea `C:\Asia`

Añade `mcp_git` (de `docs\ejemplos\mcp_git.json`) a `mcp_servers` en tu `settings.json`, apuntando a un repo de juguete.
En Asia: `/mcp` lo lista; una lectura (`git_log`) sale sin preguntar; una escritura (crear rama) pregunta con
«¿Creo la rama X en el repositorio Y?». **Debe salir**: sobre `C:\Asia` se niega. Quita el servidor al acabar.

### A5 · B7: `/laboratorio`

En terminal nueva: `/laboratorio`. **Debe salir**: una sola pregunta; con "no" no corre nada; con "sí", **≥ 5
herramientas con resultado** y sin líneas repetidas.

### A6 · Z4 (modo silencioso): puntos 5, 6 y 9 de `Z4_PLAN.md`, sección 6

Bloc de notas maximizado, WhatsApp y el Administrador de tareas. `/silencio` → `s` → `/sin silencio`: el Bloc de notas
vuelve maximizado y en su sitio de la pila, y el foco sigue en la terminal (5 y 6). `/silencio` → `s` → `/salir`: avisa
«No restauro» y al volver a abrir pregunta «¿Restauro?» (9). **Debe salir** ✅ en los tres; si no, anota la app.

### A7 · Pruebas de la noche (si quieres, en el mismo rato)

`docs\planes\RESUMEN_NOCHE.md` lista, por commit, "qué probar a mano". Solo lo que toque a 1.0.

### A8 · Al acabar la parte A

1. **Quita la clave `asia_2_0` de tu `config\settings.json`** (no la dejes ni en `true` ni en `false`).
2. Comprueba que vuelve a `False` (con `main`, sin el commit de `b8-flag`):
   ```powershell
   & $py -c "from config.settings_manager import SettingsManager as S; print(S().get('asia_2_0', False))"
   ```
   **Debe decir `False`.**

## Parte B · Cuando la parte A esté bien (y cada criterio de `2_0_FALTA.md` "cumplido" o movido a 2.x por ti)

Un criterio que no cumpliste **no se cierra por este documento**: dilo por escrito (basta una línea en
`2_0_FALTA.md`) y sigue.

### B1 · Crear `b8-flag` (un commit, revertible)

Con Asia cerrada. Quita antes la clave `asia_2_0` de tu `settings.json` (A8). **Nada de esto toca `main`.**

```powershell
git switch main
git status --short                          # vacío (o solo .vscode/ y docs/parches/)
git switch -c b8-flag
```
1. En `config\defaults.json` añade `"asia_2_0": true` (una línea, con su coma). Es lo único que cambia.
2. En `test\test_comandos2.py`, `test_flag_apagado_por_defecto`: sustituye la última línea
   `assert defaults.get("asia_2_0", False) is False` por `assert defaults.get("asia_2_0") is True`
   (y deja el resto: con `false` en `settings.json` sigue apagado; esas pruebas ya fijan el flag que necesitan).
```powershell
& $py -m pytest; echo "rc=$LASTEXITCODE"            # flag encendido de verdad: rc=0 (~35 min)
& $py -m pytest --asia-2-0; echo "rc=$LASTEXITCODE" # flag encendido simulado: rc=0
git add config\defaults.json test\test_comandos2.py
git commit -m "B8: enciende asia_2_0 por defecto"
.\scripts\b8\bateria.ps1 -SoloChecks     # con el flag ya encendido; `ollama ps` vacío entre checks (el script salta un check si no)
git switch main
```
**Debe salir:** los dos pytest con `rc=0`; en la batería, nada por debajo de la columna «No puede bajar de» (salvo lo
que decidiste en 2.x). Si `bateria.ps1` salta checks porque `ollama ps` no está vacío, espera 5 min o usa
`ollama stop <modelo>` entre uno y otro. Con `git switch main` el flag vuelve a estar apagado:
```powershell
& $py -c "from config.settings_manager import SettingsManager as S; print(S().get('asia_2_0', False))"   # False
```

### B2 · Fusionar `b8-flag`

```powershell
git switch main
git status --short                        # vacío (o solo .vscode/ y docs/parches/)
git log --oneline main..b8-flag           # EXACTAMENTE un commit: el que enciende el flag
git merge --no-ff b8-flag -m "B8: fusiona b8-flag (asia_2_0 encendido por defecto)"
& $py -c "from config.settings_manager import SettingsManager as S; print(S().get('asia_2_0', False))"   # True
& $py -m pytest; echo "rc=$LASTEXITCODE"  # rc=0 (~30-60 min)
```
Hash del commit de encendido (para volver atrás): `git log --oneline --grep "enciende asia_2_0" -1`.

### B3 · Ensayo de la vuelta atrás rápida

```powershell
.\scripts\b8\ensayar_vuelta_atras.ps1
```
**Debe salir**: con `"asia_2_0": false` en tu `settings.json` la orden dice `False`, `/permisos` es un comando
desconocido y las 4 confirmaciones siguen igual; sin la clave, `True`.

### B4 · Cerrar v2.0

```powershell
git rm PLAN.md
# actualiza CONTEXTO.md, ARQUITECTURA.md, README.md, HOJA_DE_RUTA.md y ROADMAP.md (lo que cambió: 2.0 en main)
git add PLAN.md docs\CONTEXTO.md docs\ARQUITECTURA.md README.md docs\planes\HOJA_DE_RUTA.md ROADMAP.md
git commit -m "Cierra 2.0: borra PLAN.md y actualiza la documentación"
& $py -m pytest; echo "rc=$LASTEXITCODE"           # rc=0
git status --short                                  # vacío (o solo .vscode/ y docs/parches/)
.\scripts\b8\etiquetar_v2_0.ps1                     # crea la etiqueta LOCAL v2.0 si todo cuadra
git tag --points-at HEAD                            # debe decir v2.0
```
Antes de subir, la auditoría de `PRUEBAS_SEMANA.md` (Viernes 11, solo lectura). El push lo haces tú:
`git push origin main` y `git push origin v2.0`.

## Cómo volver atrás

**Rápida (siempre la primera):** cierra Asia (`/mostrar` si Z4 minimizó algo), pon `"asia_2_0": false` en tu
`settings.json`, comprueba `False` con la orden de A1, abre Asia.

**Completa (después de la rápida):**
```powershell
.\scripts\b8\vuelta_atras_completa.ps1 -Commit <hash del commit que enciende el flag>
```
Hace `git revert` (sin `reset --hard`), compara `config/defaults.json` con `pre-2.0-flag` y corre pytest. Si hay
conflicto, aborta y te deja como estabas. La etiqueta, si no la subiste: `git tag -d v2.0`; si la subiste, se publica
`v2.0.1`. Quita `"asia_2_0": false` de tu `settings.json` cuando el revert esté hecho.

La rama `pre-2.0-flag` queda como punto de comparación: `git diff pre-2.0-flag -- config/defaults.json` debe salir
vacío tras la vuelta completa.

# B8 · Encender `asia_2_0`, sacar v2.0 y volver atrás · 30-nov-2026

**Nada de esto se ha ejecutado.** El flag sigue apagado, no hay rama `pre-2.0-flag` ni etiqueta `v2.0`. Todo se corre
desde `C:\Asia`, en PowerShell, con `$py = ".venv\Scripts\python.exe"`. Sin push en ningún paso.

**Scripts listos (5-dic, sin ejecutar):** `scripts\b8\crear_rama_pre_flag.ps1 -Respaldo <carpeta fuera del repo>` hace
el paso 1 (respaldo, rama y pytest de partida) y `scripts\b8\ensayar_vuelta_atras.ps1` guía el paso 6. Ninguno hace
push ni escribe en `config\`; los pasos 2 a 5 siguen a mano.

## 0. ¿Se puede? (criterios de cierre, 2_0_PLAN.md, sección 6)

Hoy **no**: no marques el paso 2 hasta que cada fila diga "cumplido" o la muevas tú a 2.x por escrito.

| Criterio | Hoy | Falta |
|---|---|---|
| B1.1 con Claude Code real | solo en pytest | `check_delegar.py` |
| M y delegado no corren pytest sin preguntar | cumplido en pytest | – |
| "prohibido" y modo local paran las 4 confirmaciones | cumplido en pytest | tu prueba manual (B2) |
| Comandos `/` solo con el flag | cumplido en pytest | tu prueba manual (B2) |
| Golden de 1.0 y golden con flag | cumplido en pytest | – |
| `/m` experimental a mano y `check_m_agente` (`check_m` ≥ 6/10 pasó a 2.x, R9) | sin medir | PRUEBAS_SEMANA.md, 10 y 10b |
| Web real: Wikipedia (1 fuente) | sin red | PRUEBAS_SEMANA.md, Mié 2 |
| Servidor MCP real usado | cumplido con `check_mcp` en un juguete (29-nov) | repetirlo (PRUEBAS_SEMANA.md, Mié 5) |
| Delegación real a Claude Code | sin probar | PRUEBAS_SEMANA.md, Jue 1 y Jue 4 |
| `/laboratorio` con ≥ 5 herramientas | 7 con resultado, corridas sin `/laboratorio` | tu corrida |
| Ningún check_* baja | sin medir desde el 16/17-nov | paso 4 |

**Brave pasó a 2.x** (decidido el 1-dic): B4 se cierra con Wikipedia. `aprendizaje.activo` sigue en `false`.

El MCP de git **sigue negado sobre `C:\Asia`** (decisión 6; el 30-nov decidiste no reescribir el historial). No es un
fallo de la activación y no se relaja para cerrar B8.

## 1. Antes de tocar nada

- [ ] Asia cerrada (todas las ventanas y la ventanita). `ollama ps` vacío.
- [ ] Z4: sin ventanas minimizadas por Asia (`/mostrar` antes de cerrar).
- [ ] `git status --short`: solo `.vscode/` y `docs/parches/`.
- [ ] Tu `config\settings.json` **no tiene** la clave `asia_2_0`. La miras y la quitas tú: si se queda en `false`, gana
      sobre `defaults.json` y el cambio no haría nada; si se queda en `true`, la prueba de la vuelta atrás engaña.
- [ ] Copia de tus datos locales fuera del repo (no los versiona git):
      `Copy-Item config\settings.json, memory\*.json <carpeta tuya fuera de C:\Asia>`
- [ ] Punto de partida: `git rev-parse --short HEAD` → ______
- [ ] Rama de respaldo: `git branch pre-2.0-flag`
- [ ] pytest completo en el punto de partida (~25 min; cada pytest completo de esta lista tarda eso), mirando el
      código de salida: `& $py -m pytest; echo "rc=$LASTEXITCODE"`
      → pasan ______, saltadas ______, rc ______

## 2. Encender (un commit)

1. `config/defaults.json`: añadir `"asia_2_0": true`. Hoy la clave no existe y "falta" significa apagado.
2. Las pruebas ya están preparadas (5-dic): `& $py -m pytest --asia-2-0` simula este paso sin tocar `config/`; las que
   prueban 1.0 fijan `asia_2_0: False`. Al añadir la clave solo debería fallar
   `test/test_comandos2.py::test_flag_apagado_por_defecto`, que pasa a comprobar que `false` en `settings.json` lo
   apaga. Si falla otra, se arregla **fijando el flag que quiere probar** (fixture `flag_apagado`), no borrándola.
3. pytest completo con rc=0 y **un solo commit** (`defaults.json` + pruebas): así se revierte con una orden.
   Hash → ______

`--sin-2-0` (B8 del plan) **no existe** en el launcher. La vuelta atrás de abajo no lo necesita. Si lo quieres, es un
commit aparte, anterior a este, con su prueba (`SettingsManager.set_overrides({"asia_2_0": False})`).

## 3. Comprobar que quedó encendido

```powershell
& $py -c "from config.settings_manager import SettingsManager as S; print(S().get('asia_2_0', False))"
```

Debe decir `True`. Solo lee.

## 4. Batería de check_* (una a la vez, `ollama ps` entre una y otra)

Guarda cada salida y su código: `& $py <orden> *> logs\b8_<nombre>.txt; echo "rc=$LASTEXITCODE"`.
Línea base: `docs/PROGRESO_2.0.md`, columna "Después" (salidas `logs/f8_*.txt`).

| Orden (tras `test\manual\`) | No puede bajar de | rc | Resultado |
|---|---|---|---|
| `check_intents.py` | 0 fallos; ~0,5 s ya cargado | | |
| `check_chat.py` | 20/21, 0 atribuciones, 0 fugas | | |
| `check_rag.py` | 12/20 → 14/20 → 20/20 | | |
| `check_rag.py --calibrar` | igual que `f8_check_rag_calibrar.txt` | | |
| `check_rag.py --punta-a-punta 1` | 20/24 | | |
| `check_rag.py --punta-a-punta 1 --sin-glosario` | 18/24 | | |
| `check_rag.py --wikipedia 0` | 11/12, trampas 0 (decisión 14-dic) | | |
| `check_rag.py --preguntas 0` | igual que `f8_check_rag_preguntas0.txt` | | |
| `check_confidencial.py` | 6 de 6 | | |
| `check_afecto.py` | 26/28 | | |
| `check_afecto.py --calibracion` | 19/20 | | |
| `check_reflexion.py` | memoria igual, 0 borradas | | |
| `check_primer_audio.py` | cumple su criterio | | |
| `check_speed.py` | ~10 t/s con el 7B (se anota, no se ajustan límites) | | |
| `check_voz.py --sin-microfono` | rc=0 | | |
| `check_aprender.py --simulado` | 17/17, 0 falsas, 0 inyecciones, 0 fugas | | |
| `check_m_agente.py --simulado` | 3/3, se corre aparte (en la batería rc=3) | | |

La biblioteca y ROADMAP.md han cambiado desde la línea base: si `check_rag` baja, antes de culpar al flag, repite esa
orden con `"asia_2_0": false` en `settings.json` (lo pones y lo quitas tú). Si también baja apagado, no es el flag.

## 5. Prueba de humo a mano, con el flag encendido

- [ ] Arranca `asia` sin errores y sale con `/salir`.
- [ ] `/opciones` muestra los comandos de 2.0.
- [ ] `/permisos` y `/permisos log hoy`.
- [ ] "recuerda que mi color de prueba es verde" → "deshaz eso" → "sí": la entrada ya no está.
- [ ] Las 4 confirmaciones de 1.0, por texto y por voz, con las mismas frases: abrir app, confirmar cambio, "¿Borro…?",
      ejecutar en sandbox.
- [ ] "no" a una pregunta del motor: no se hace nada.
- [ ] Un recordatorio a 2 minutos suena solo; en `/silencio` se guarda y sale después.
- [ ] `/modo local`: nada sale a la red.
- [ ] Charla, `/buscar` y "explica el archivo ROADMAP" responden como antes.

## 6. Ensayar la vuelta atrás (obligatorio antes de etiquetar)

- [ ] Haz la **vuelta atrás rápida** (abajo): la orden del paso 3 dice `False`, `/permisos` es un comando desconocido y
      las 4 confirmaciones siguen igual.
- [ ] Quita la clave de `settings.json`: la orden del paso 3 vuelve a decir `True`.

## 7. Cerrar v2.0

1. Escribir `docs/INSTALAR_2.0.md` (no existe), y actualizar CONTEXTO, ARQUITECTURA, README, HOJA_DE_RUTA y ROADMAP.
   `PLAN.md` ya se borró (12-dic). Commit con pytest completo en verde.
2. `git status --short` limpio salvo `.vscode/` y `docs/parches/`.
3. `git tag -a v2.0 -m "Asia 2.0"` (local). Comprobar: `git tag --points-at HEAD` dice `v2.0`.
4. El push de `main` y de la etiqueta lo haces tú, cuando quieras. Antes, la auditoría de PRUEBAS_SEMANA.md,
   Mié 1.

## Vuelta atrás

### Cuándo

Revierte sin diagnosticar primero si pasa cualquiera de estas:

- algo se escribe, borra, ejecuta o sale a la red sin la pregunta que tocaba, o a pesar de un "no" o de un "prohibido";
- cambia `memory\*.json` o `config\settings.json` sin que lo pidieras;
- una confirmación de 1.0 cambia de frase o deja de funcionar;
- Asia no arranca o se cierra sola;
- un check_* baja y con el flag apagado no.

Antes de revertir, guarda la evidencia: la salida de la terminal y `logs\permisos.jsonl`.

### Rápida (sin git, la primera siempre)

1. Cierra Asia. Si Z4 dejó ventanas minimizadas, `/mostrar` antes de cerrar (funciona también con el flag apagado; si
   se cerró sola, al abrirla pregunta si las restaura).
2. En tu `config\settings.json`, añade `"asia_2_0": false`. Gana sobre `defaults.json`. Lo escribes tú.
3. Comprueba con la orden del paso 3: `False`.
4. Abre Asia.

### Completa (deshace el commit)

Solo después de la rápida. Sin `reset --hard` y sin reescribir historia.

```powershell
git status --short                         # sin cambios propios sin guardar
git revert --no-edit <hash del paso 2>     # y antes, del más nuevo al más viejo, los commits posteriores que dependan de él
& $py -m pytest; echo "rc=$LASTEXITCODE"   # rc=0
git diff pre-2.0-flag -- config/defaults.json   # sin diferencias
```

- Si creaste la etiqueta y **no** la subiste: `git tag -d v2.0`. Si ya la subiste, no la borres: se publica `v2.0.1`.
- Quita `"asia_2_0": false` de `settings.json` cuando el revert esté hecho (ya no hace falta).
- Si `git revert` da conflicto: `git revert --abort`, quédate con la vuelta rápida y se resuelve con calma.

### Lo que la vuelta atrás no deshace

| Qué queda | Efecto con el flag apagado | Qué hacer |
|---|---|---|
| `data\programacion\` | los recordatorios guardados no suenan | nada; vuelven al encender |
| `data\deshacer\` (copias de memoria) | ninguno | sirven para recuperar a mano una memoria cambiada |
| `data\mcp\`, `data\conocimiento\`, `data\aprendizaje\` (si existen) | no se usan | nada |
| `logs\permisos.jsonl` | se siguen anotando las políticas fijas | conservar como evidencia |
| `%LOCALAPPDATA%\Asia\delegado\` | lleva el token del delegado | borrarla tú si no vas a delegar más |
| Ramas `asia/delegado-*` y parches de `/m` | no se fusionan solos | revisarlos o borrarlos tú |
| Archivos que cambiaste con 2.0 encendido | siguen cambiados | `/deshacer` **antes** de apagar, o git |

Si cambió la memoria y no hay copia en `data\deshacer\`, usa la del paso 1.

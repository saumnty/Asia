# Z4 · Ocultar ventanas ajenas en modo silencioso

**Estado (27-nov-2026): pasos 1–5 hechos en main. Falta el paso 6, la
prueba manual (sección 6). Lo que cambió respecto al plan está en la
sección 7.**

Objetivo: en modo silencioso, minimizar una lista de apps que el usuario
elige (WhatsApp, navegador personal…) con un "sí", y restaurarlas
después. Va por el motor de permisos, nivel Ejecutar.

## 1. Uso

1. `/ocultar` (sin argumento): lista numerada de las apps con ventanas
   visibles, por nombre de app y número de ventanas, **sin títulos**.
   Marca las que ya están en tu lista. Ejemplo: "1 WhatsApp ·
   2 Google Chrome (3) · 3 Spotify".
   - En silencio y sin `/ventana`, la lista saldría en la terminal, que
     se ve al compartir: solo muestra los nombres ya guardados y pide
     elegir con `/ventana` abierta o fuera del silencio.
2. `/ocultar 1 3` o `/ocultar whatsapp chrome`: guarda la lista. Es un
   dato local y no pregunta. Fuera del silencio responde que preguntará
   al entrar en `/silencio`; en silencio pasa al paso 3.
3. `/silencio`: si hay ventanas de la lista, además de su respuesta de
   siempre pregunta, por ejemplo, "¿Minimizo 4 ventanas de tu lista
   (WhatsApp, Chrome)? También las nuevas de esas apps mientras dure el
   silencio. (s/N)".
   - La pregunta vale solo para el mensaje siguiente.
   - Un "sí" minimiza y dice cuántas pudo y cuáles no (p. ej. una de
     administrador). Otra respuesta la olvida y queda anotada como "no".
4. `/mostrar` (o `/sin ocultar`): restaura ahora. `/sin silencio`
   también restaura, y dice cuántas ya habías abierto tú.
5. `/salir`, Ctrl+C o fin de entrada estando en silencio: **no
   restaura** y avisa (decisión C).

La pregunta hecha en la ventanita no la contesta un "sí" de la terminal
ni al revés: la pregunta pendiente va en la conversación de cada una
(`conversation_parts`, `core/window_session.py`).

## 2. Diseño

### Qué ventanas cuentan y cómo se identifican

- Candidatas (`EnumWindows`): visibles (`IsWindowVisible`), sin dueña
  (`GetWindow(GW_OWNER)` = 0), sin `WS_EX_TOOLWINDOW` y no ocultas por
  Windows (`DwmGetWindowAttribute(DWMWA_CLOAKED)` = 0; descarta UWP
  suspendidas y las de otros escritorios virtuales).
- Identidad: pid (`GetWindowThreadProcessId`), nombre del .exe en
  minúsculas (`OpenProcess` con `PROCESS_QUERY_LIMITED_INFORMATION` y
  `QueryFullProcessImageNameW`), hora de inicio del proceso
  (`GetProcessTimes`) y clase (`GetClassNameW`).
- Nombre visible: `FileDescription` (`GetFileVersionInfoW`) o, si falta,
  el nombre del .exe sin extensión.
- UWP o empaquetadas (`ApplicationFrameWindow`): se usa el pid del hijo
  `Windows.UI.Core.CoreWindow` (`EnumChildWindows`); si no se puede,
  `GetApplicationUserModelId`, y se guarda como `aumid:<familia>`. Al
  restaurar vale el HWND del marco que se anotó.
- Se identifica **por aplicación** (decisión A). Los títulos
  (`GetWindowTextW`) solo se leen si el usuario escribió el filtro
  opcional de título: se comparan en memoria y nunca se guardan ni se
  muestran.

### Qué se guarda

- `data/ventanas/lista.json`: solo nombres de .exe o AUMID (y el filtro
  de título que escriba el usuario). Añadir `data/ventanas/` a
  `.gitignore`.
- `data/ventanas/minimizadas.json`, escrito con `core/atomic_write.py`
  **antes** de minimizar: por ventana, hwnd, pid, hora de inicio, .exe,
  `WINDOWPLACEMENT` y orden z. Sin títulos.
- La bitácora de permisos anota "ventanas de tu lista" y el número, sin
  nombres de apps.

### Nunca se ofrecen ni se minimizan

En `config/defaults.json` → `ocultar_ventanas.excluir`:

- La terminal: `windowsterminal.exe`, `openconsole.exe`, `conhost.exe`.
- `python.exe` y `pythonw.exe` (Asia y la ventanita de Z2).
- El escritorio y la barra: `explorer.exe` y las clases `Progman`,
  `WorkerW` y `Shell_TrayWnd`.
- Apps de reunión: `zoom.exe`, `ms-teams.exe`, `teams.exe`. Si el
  navegador elegido es el de la reunión (Meet), se avisa.

### Minimizar y restaurar (ctypes; sin librerías nuevas)

Con `user32`, `kernel32`, `dwmapi` y `version`, cargadas al usarlas.

- Minimizar: antes `GetWindowPlacement` (incluye
  `WPF_RESTORETOMAXIMIZED`); se saltan las colgadas (`IsHungAppWindow`);
  `ShowWindowAsync` con `SW_SHOWMINNOACTIVE`, que no roba el foco ni se
  bloquea; se comprueba con `IsIconic` tras unos 300 ms.
- Restaurar: solo las anotadas que conservan la identidad (pid, hora de
  inicio y .exe) y siguen minimizadas. En orden z inverso. Las normales,
  con `SW_SHOWNOACTIVATE`; las maximizadas, con `SetWindowPlacement` y
  luego `SW_SHOWNOACTIVATE`. La posición guardada las devuelve a su
  monitor. Restaurar no pregunta: deshace lo que hizo Asia.
- Linux y Mac: aviso de que solo funciona en Windows (como
  `unsupported_reason` en `core/window_app.py`).

### Casos difíciles

| Caso | Qué hace |
|---|---|
| Ventana de administrador (UIPI) | Falla sin avisar: se detecta con `IsIconic` y se dice. Si `OpenProcess` falla, sale como "(protegida)" y no se ofrece |
| HWND o pid reutilizado | Otra hora de inicio u otro .exe: no se toca |
| El usuario la restaura a mano | No se toca ni se vuelve a minimizar |
| Ventana nueva de una app de la lista | La vigilancia (decisión B) la minimiza |
| Cierre abrupto (X de la consola, caída) | El estado está en disco; al arrancar pregunta si restaura |
| Otros escritorios virtuales | Se saltan |
| Notificaciones emergentes | Z4 no las tapa; al entrar en silencio recomienda "No molestar". No hay API pública para activarlo |

### Motor de permisos

- Nivel Ejecutar: añadir `"hide_windows"` a `ASIA_ACTION_LEVELS`
  (`core/permissions/rules.py`) y a `ASIA_VERBS`
  (`core/permissions/engine.py`), con pregunta propia ("¿Minimizo N
  ventanas de tu lista?") y sin "Esto no se puede deshacer", que hoy
  saldría porque solo Escribir cuenta como reversible.
- Con `asia_2_0` apagado: `puente.antes`, pregunta propia y
  `puente.resuelto` (como `open_app` y `run_sandbox`). Ojo: `antes` solo
  mira las políticas fijas, no las reglas de `config/permisos.json`.
- Con `asia_2_0` encendido: `engine.check` y, en el turno siguiente,
  `engine.answer`. `puente.motor` crea un motor nuevo en cada llamada:
  hay que guardar el motor junto con la pregunta pendiente.

## 3. Pasos (unas 8 h; un commit y un pytest completo por paso, sin push)

| Paso | Qué | Archivos | Tiempo |
|---|---|---|---|
| 1 | Capa Win32 inyectable y lógica (elegir, estado, minimizar, restaurar), con API falsa | `core/hide_windows.py` (nuevo), `core/paths.py`, `.gitignore` | 3 h |
| 2 | Nivel y pregunta en el motor, y puente | `core/permissions/rules.py`, `core/permissions/engine.py` | 1 h |
| 3 | `/ocultar`, `/mostrar`, pregunta pendiente y enganche con el silencio | `core/actions/hide.py` (nuevo), `core/brain.py`, `core/actions/voice.py`, `core/commands.py`, `core/window_session.py` | 2 h |
| 4 | Recuperación al arrancar, aviso al salir y vigilancia de ventanas nuevas | `launcher.py` | 1 h |
| 5 | Valores por defecto y documentación | `config/defaults.json` (`ocultar_ventanas`: `excluir`, `vigilar_nuevas`, `intervalo_s` = 2), `docs/planes/HOJA_DE_RUTA.md`, `docs/CONTEXTO.md` | 0,5 h |
| 6 | Prueba manual: Bloc de notas maximizado, WhatsApp (UWP) y un programa de administrador | — | 0,5 h |

### Pruebas (`test/test_ocultar_ventanas.py`, sin tocar ventanas reales)

Con una API falsa inyectada (como `FakeUser32` en `test/test_ventana.py`)
y carpetas temporales:

- Elegir por número y por nombre.
- Los excluidos nunca se ofrecen ni se minimizan.
- Un título falso ("Chat con Mamá") no aparece en la salida, ni en
  `lista.json`, `minimizadas.json` o `permisos.jsonl`.
- Se minimiza sin activar; se restaura solo lo minimizado por Asia que
  sigue minimizado, en orden z inverso y conservando maximizado.
- HWND reutilizado, restaurada a mano y ventana de administrador.
- Vigilancia: minimiza solo ventanas nuevas de apps de la lista, solo
  tras el "sí" y en silencio; se puede apagar.
- Recuperación al arrancar: pregunta. `/salir` en silencio no restaura.
- "Sí", "no" y otra respuesta, con `asia_2_0` apagado (puente) y
  encendido (motor real, pregunta y respuesta en turnos distintos).
- El "sí" de la terminal no contesta una pregunta de la ventanita.
- Fuera de Windows: mensaje. `defaults.json` tiene la clave.

Con la API real, solo una prueba de que las firmas de ctypes cargan, sin
llamar a nada que cambie ventanas.

## 4. Decisiones (aprobadas el 27-nov: las recomendadas)

| | Pregunta | Elegido |
|---|---|---|
| A | ¿Cómo se identifica una app? | Por aplicación (.exe o AUMID). Para separar el navegador personal del de trabajo cuando es el mismo, un filtro opcional de texto del título que escribe el usuario; se compara en memoria y no se guarda ningún título visto. Con navegadores distintos no hace falta |
| B | ¿Minimizar ventanas nuevas de esas apps? | Sí, revisando cada 2 s, solo apps de la lista y cubierto por el mismo "sí", que la pregunta debe decir. Se puede apagar (`vigilar_nuevas`) |
| C | ¿Restaurar al salir de Asia o tras una caída? | No: la reunión puede seguir. Al volver a abrir, Asia pregunta |
| D | ¿Qué camino de permisos? | Motor completo con `asia_2_0` encendido; puente de 1.0 con él apagado. (La alternativa descartada: usar siempre el motor completo solo para Z4) |
| E | ¿Preguntar en cada `/silencio`? | Sí. Ejecutar solo admite "una vez"; un "sí" vale para las ventanas de la lista en esa sesión de silencio |

## 5. Límites

Van, resumidos, en el texto de ayuda de `/ocultar`:

- Minimizar no oculta el icono de la barra de tareas ni su globo de
  mensajes sin leer.
- Tampoco las miniaturas al pasar el ratón ni Alt+Tab, que muestran una
  vista previa.
- Tampoco las notificaciones emergentes.
- Una ventana nueva puede verse hasta unos 2 s antes de que la
  vigilancia la minimice, y también minimizará una que abras a
  propósito de una app de la lista. Con la vigilancia apagada, lo que la
  app abra de nuevo se ve.
- Puede que no se puedan minimizar los programas de administrador.
- Falta comprobar a mano que una ventana maximizada vuelva maximizada
  sin quitar el foco; si no, la alternativa (`SW_SHOWMAXIMIZED`) sí la
  activa.
- **Orden en la pila (6-dic).** Windows devuelve una ventana restaurada al fondo de la pila, así que Asia la
  recoloca con `SetWindowPos` justo debajo de la que tenía encima al minimizar (se anota en `minimizadas.json`,
  campo `encima`); si esa ya no está o está minimizada, debajo de la anterior colocada y, la primera, debajo de la
  ventana con el foco. Es una aproximación, solo probada con ventanas falsas: si entre `/silencio` y `/mostrar`
  moviste, abriste o cerraste ventanas, el orden exacto no se reconstruye (nunca se activa ni se roba el foco, y un
  fallo al colocar no deshace la restauración). Con las apps abiertas por Asia que cambian de dueño de pila (UWP,
  elevadas) puede que Windows no obedezca; sin medir.
- **Orden en la pila (11-dic): medido con ventanas propias.** Desde Asia (un proceso sin el foco), `SetWindowPos`
  con `HWND_TOP` devuelve 1 y **no mueve nada**; «debajo de tal ventana» sí funciona. Por eso, con la ventanita
  «siempre encima» (o si la ventana era la de más arriba), la primera se quedaba al fondo y las demás, colocadas
  debajo de ella, también. Ahora «arriba de las normales» se hace con «siempre encima» y enseguida «ya no»
  (medido: queda arriba de las normales y debajo de las «siempre encima»). Si había una ventana normal con el foco
  y la restaurada estaba encima de ella, vuelve encima (no la activa). Medido también con Edge (normal y
  maximizado) y la Calculadora: vuelven a su sitio.
- Asia ve qué apps tienes abiertas (en memoria). A disco van solo tu
  lista y los datos técnicos de lo que minimizó.
- Compartir una sola ventana sigue siendo más seguro que compartir toda
  la pantalla; en ese caso Z4 no hace falta.

## 6. Prueba manual (pendiente)

Unos 20 minutos, en tu PC y fuera de una reunión real. Anota ✅ o ❌ en
cada punto.

**Preparación.** Abre el Bloc de notas **maximizado**, WhatsApp y el
Administrador de tareas (corre como administrador). Abre `asia` en una
terminal y deja el foco ahí.

1. `/ocultar`: salen las tres por nombre, sin títulos de ventanas. Anota
   si el Administrador de tareas aparece, falta o cuenta como
   "(protegida)".
2. `/ocultar 1 3 5` con los números que te hayan salido para las tres.
3. `/silencio`: pregunta con el número de ventanas y los nombres.
   Responde `s`.
   - El Bloc de notas y WhatsApp se minimizan.
   - El foco **sigue en la terminal**: escribe sin hacer clic.
   - Del Administrador de tareas: o se minimiza, o dice "No pude con 1
     de…". Falla si dice que lo minimizó y sigue a la vista.
4. En el Bloc de notas abre otra ventana (Ctrl+Mayús+N): se minimiza en
   unos 2 s. Restaura a mano la primera: debe quedarse abierta.
5. Vuelve a la terminal y escribe `/sin silencio`.
   - Las minimizadas vuelven; el Bloc de notas que estaba maximizado
     vuelve **maximizado** (si es el que abriste a mano, no se toca).
   - El foco sigue en la terminal.
   - Dice cuántas restauró y cuántas ya habías abierto tú.
6. Repite 3 y 5 **sin** tocar nada en medio, para ver la maximizada
   volver sola.
7. Ventanita (`/ventana` solo existe dentro de `/silencio`): escribe
   `/silencio`, responde `n`, abre `/ventana` y escribe ahí `/ocultar`,
   luego `/ocultar 1 3` y `s`. En la terminal no debe aparecer ningún
   nombre, y el foco debe seguir en la ventanita.
8. Caída: `/silencio`, `s`, y cierra la terminal con la X. Abre `asia`
   otra vez: pregunta "¿Restauro?". Responde `s`.
9. Salida: `/silencio`, `s`, `/salir`: no restaura y lo avisa. Al volver
   a abrir, pregunta.
10. Si usas el mismo navegador para lo personal y la reunión:
    `/ocultar chrome:"texto del título"` y repite 3.
11. Opcional: compartiendo pantalla en una reunión de prueba, mira desde
    otro dispositivo qué se ve (barra de tareas, Alt+Tab,
    notificaciones: Z4 no los tapa).

Al terminar, `/ocultar nada` vacía la lista si no quieres conservarla.

## 7. Cambios respecto al plan

- **Maximizada y foco.** Medido con ventanas propias de prueba (no con
  apps ajenas): la maximizada vuelve maximizada, la normal vuelve normal
  y la ventana que tenía el foco no cambió. No hizo falta
  `SW_SHOWMAXIMIZED`. Falta verlo con apps reales (puntos 3, 5 y 6).
- Una ventana se da por maximizada solo por `showCmd`: Windows deja
  puesto `WPF_RESTORETOMAXIMIZED` en una que ya volvió a normal.
- **Administrador: sin comprobar.** Abrir un programa elevado pide UAC;
  solo está probado con la API falsa (punto 3).
- Si no hay ventanas de la lista a la vista al entrar en silencio,
  **pregunta igualmente** si minimiza las nuevas mientras dure (cambio
  del 28-nov; en la bitácora queda como "0 ventanas de tu lista"). Con
  `vigilar_nuevas` apagado no pregunta: no habría nada que hacer.
- Si alguna app de la lista está cerrada, la pregunta nombra todas las
  que se vigilarán.
- La que no se confirma en 1 s queda anotada, marcada, por si se
  minimiza tarde.
- Un "sí" no vale si desde la pregunta cambió la lista, se restauró o se
  salió del silencio.
- Con filtro de título, las ventanas abiertas al "sí" que no coincidían
  no se minimizan después; una nueva sí, en cuanto su título coincida.
- En la terminal en silencio, `/ocultar` solo acepta el nombre completo.

## 8. El «1 de 2» (4-dic): no reproducido

No se pudo reproducir una cuenta mal hecha con ventanas falsas. Probado (`test/test_ventanas_cuenta_1_de_2.py` y
`test_ocultar_ventanas.py`): una app empaquetada que suelta a su ventana hija al minimizarse sigue contando; repetir
la ronda no duplica ni pierde ventanas. Con una ventana que la app cierra o esconde después de minimizada, Asia ya lo
dice al salir («1 ya no figura minimizada»).

Sin descartar, porque solo se ve con ventanas reales: una app que al minimizarse se va a la bandeja, o que cambia de
ventana. Si vuelve a salir, anota qué apps había en la lista, cuántas ventanas tenía cada una y cuál faltó.

## 9. Qué falta probar a mano (7-dic): resumen de los menores

Todo lo de aquí se midió **solo con ventanas falsas o propias de prueba**. Nada se cerró. Marca ✅ o ❌ en la sección 6 y
anota la app si algo sale mal; esta lista dice qué mirar en cada punto y por qué.

| Qué | Dónde (sección 6) | Qué debe pasar | Por qué sigue pendiente |
|---|---|---|---|
| Administrador de tareas (corre elevado) | 1 y 3 | aparece como «(protegida)» o falta de la lista; en `/silencio` o se minimiza o dice «No pude con 1 de…». Falla si dice que lo minimizó y sigue a la vista | abrir o tocar un programa elevado pide UAC; solo probado con la API falsa |
| Maximizada vuelve maximizada | 5 y 6 | el Bloc de notas vuelve **maximizado**; si lo abriste tú a mano, no se toca | medido solo con ventanas propias; Windows deja `WPF_RESTORETOMAXIMIZED` en una ya normal |
| El foco no se mueve | 3 y 5 | sigues escribiendo en la terminal sin hacer clic | idem |
| **Orden de la pila (6-dic)** | 5 (con 3 ventanas solapadas) | al restaurar, cada ventana vuelve bajo la que tenía encima (Alt+Tab o apilándolas); no al fondo; también con la ventanita abierta | medido el 11-dic con ventanas propias, Edge y la Calculadora; falta con tus apps |
| Ventana «siempre encima» (6-dic) | 5 | una ventana con «siempre encima» (por ejemplo la propia ventanita de `/ventana`) no se recoloca ni sirve de ancla para las demás | probado con ventanas falsas |
| `/salir` en silencio | 9 | avisa «No restauro»; al volver a abrir pregunta «¿Restauro?» | arreglado el 5-dic solo con ventanas falsas |
| Caída (cerrar con la X) | 8 | al volver a abrir pregunta «¿Restauro?» y con «s» las devuelve | – |
| Ventanita + `/ocultar` | 7 | en la terminal no aparece ningún nombre; el foco queda en la ventanita | – |
| Filtro de título | 10 | `/ocultar chrome:"texto"` solo minimiza esa ventana de Chrome | – |
| Compartiendo pantalla | 11 | desde otro dispositivo se ve lo esperado (barra de tareas, Alt+Tab y notificaciones NO las tapa Z4) | necesita una reunión de prueba |
| El «1 de 2» (sección 8) | 3 | si vuelve: qué apps había, cuántas ventanas tenía cada una y cuál faltó | no reproducido con ventanas falsas |

Límites aceptados que no hay que «arreglar» al probar: Z4 no tapa la barra de tareas, Alt+Tab ni las notificaciones;
compartir **una ventana** es más seguro que compartir la pantalla; una app que se va a la bandeja al minimizarse puede no
contar como minimizada.

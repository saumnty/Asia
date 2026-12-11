# Cuaderno: ventanas en modo silencioso (Z4)

> **Borrador, se revisa tras v2.0.** Describe el código del 8-dic. Si no coincide, manda el código.

## Qué hace

`/ocultar` guarda una lista de apps. Al entrar en `/silencio`, Asia pregunta si minimiza sus ventanas; `/mostrar` o `/sin silencio` las restauran en su sitio. Solo Windows. Plan y prueba manual: [Z4_PLAN.md](../planes/Z4_PLAN.md).

## Archivo por archivo

| Archivo | Para qué |
|---|---|
| `core/hide_windows.py` | La capa de Windows (`Win32Api`, ctypes) y la lógica, que recibe esa capa como parámetro. No pregunta ni decide |
| `core/actions/hide.py` | `/ocultar`, `/mostrar`, la pregunta, el permiso y la vigilancia |
| `launcher.py` | Hilo vigilante (`start_hide_watcher`), caducidad de la pregunta y avisos al abrir y salir |
| `data/ventanas/lista.json` | Tu lista |
| `data/ventanas/minimizadas.json` | Datos técnicos de lo que Asia minimizó y no ha restaurado |

## El flujo

`/silencio → ask_to_hide → hide_question (permiso) → «sí» → hide_confirmation → hide_now → minimize → (hide_tick cada ~2 s) → show_windows → restore`

## Funciones clave

### `list_windows`

Devuelve las ventanas que cuentan, de arriba abajo. Una app se identifica por su `.exe` (o `aumid:` si es empaquetada). La terminal, Asia, el escritorio, la barra y las apps de reunión nunca se ofrecen (`ALWAYS_EXCLUDED`). Los títulos solo se leen si le pusiste un filtro de título a esa app, y no se guardan.

### `hide_question` y `hide_confirmation`

- Con `asia_2_0` decide el motor de permisos (veto, libre o preguntar); si falla, **no minimiza**. Sin el flag, el puente de 1.0.
- La pregunta vale solo para el mensaje siguiente y solo para la conversación que la hizo: un «sí» en la terminal no contesta la de la ventanita.
- Si saliste del silencio entre la pregunta y la respuesta, el «sí» no vale.

### `minimize`

1. Anota la pila **antes** de tocar nada (de ahí sale «quién estaba encima»).
2. Escribe en disco lo que va a minimizar; si no puede escribir, no minimiza.
3. Pide minimizar sin robar el foco y espera.
4. La que no se confirma queda anotada como «sin confirmar»; las colgadas no se tocan.

### `restore` y `_recolocar`

- `same_window`: solo restaura si el HWND, el pid, el arranque del proceso, el `.exe` y la clase coinciden (un número reutilizado no pasa).
- Las que ya abriste tú no se tocan; las que fallan siguen anotadas.
- Una maximizada vuelve maximizada; si no, un segundo intento y se devuelve el foco.
- Cada ventana vuelve debajo de la que tenía encima; las «siempre encima» no se mueven; hay una segunda pasada porque la restauración es asíncrona.
- «Arriba de las normales» no usa `HWND_TOP`: desde Asia (sin el foco) Windows lo ignora y devuelve 1 (medido el 11-dic). Se hace con «siempre encima» y enseguida «ya no». Sin eso, con la ventanita abierta todas volvían al fondo.

### `hide_tick`

Minimiza las ventanas **nuevas** de la lista mientras dure el silencio. Una que ya vio no se vuelve a minimizar. Ante cualquier error, deja de vigilar y avisa.

## Cómo se conecta con lo demás

- Lo arranca el modo silencioso de [voz.md](voz.md).
- El permiso es de nivel Ejecutar en [permisos.md](permisos.md).
- Nada de esto entra en el historial del chat ni en el resumen de sesión.

## Riesgos conocidos

| Riesgo | Detalle |
|---|---|
| No oculta todo | La barra de tareas, Alt+Tab, los paneles de Windows y las apps fuera de la lista siguen a la vista |
| Reglas por app | El motor de permisos solo ve cuántas ventanas son, no cuáles |
| Vigilancia sin volver a preguntar | El «sí» vale para toda la lista mientras dure el silencio |
| Programas de administrador | Pueden no dejarse minimizar; se dice, sin comprobar en un caso real |
| El orden de la pila es aproximado | Lo que cambió de sitio mientras tanto no se reconstruye |
| Sin prueba en tu PC | Maximizada, foco y orden de la pila están medidos solo con ventanas propias o falsas (la pila, el 11-dic, también con Edge y la Calculadora lanzados para la prueba) |

## Cómo se prueba

Con pytest, con `test/ventanas_falsas.py` en lugar de Windows: `test_ocultar_ventanas.py`, `test_ventanas_cuenta_1_de_2.py`, `test_z4_pila.py`, `test_z4_pila_arriba.py`.

A mano: [Z4_PLAN.md](../planes/Z4_PLAN.md), sección 6, y `docs/planes/PRUEBAS_SEMANA.md` (filas 52 a 54).

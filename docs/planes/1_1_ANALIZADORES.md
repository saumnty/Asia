# 1.1 · ruff, bandit y mypy sobre Asia · 30-nov-2026

Partida: el informe del laboratorio (`docs/laboratorio/asia-2026-11-30.md`) y una corrida directa antes y después.
La directa no da las mismas cifras que el informe: usa otras exclusiones y un árbol posterior.

| Herramienta | Antes | Después | En producción |
|---|---|---|---|
| ruff | 660 | 611 | – |
| bandit | 6436 | 6441 (sube por los `assert` de pruebas nuevas) | sin B101 |
| mypy | 495 | 455 | 241 → 201 |

## Arreglado (un commit por grupo, pytest completo rc=0 en cada uno)

| Commit | Qué | Cambia comportamiento |
|---|---|---|
| `7e911d7` | 24 imports sin usar (F401) | no |
| `865679e` | variables muertas, f-strings sin campos, escapes inválidos; marcas invisibles como escapes (bandit B613) | no |
| `b32b3fb` | un chart de Simulink en UTF-16 esquivaba el filtro de DOCTYPE/ENTITY (visto al revisar B314) | sí, con prueba |
| `42e823d` | una acción programada sin acción tumbaba `tick()`; el launcher se lo tragaba y no salía ningún recordatorio | sí, con prueba |
| `fe14f3d` | `X \| None` donde el valor por defecto es None (RUF013 y mypy) | no, solo anotaciones |
| `0723e28` | revisión de Opus: una entrada de programados que no es un objeto también tumbaba `tick()` | sí, con prueba |

## Dudoso o sin tocar, con mi recomendación

### Merece una decisión o un cambio aparte
| Qué | Recomendación |
|---|---|
| `ReminderWatcher.once` (launcher.py) se traga cualquier error: así quedaba oculto el fallo de `tick()` | avisar una vez en pantalla con el tipo del error. Sí, en un cambio aparte |
| Un `tipo` desconocido, una `accion` de tamaño distinto de 3 o una entrada sin `texto` mandan **todo** `programados.json` a `.roto` | apartar solo esa entrada. No lo cambié: `test_estructura_invalida_cuenta_como_rota` lo fija a propósito |
| `de_dict` acepta `accion: "abc"` como `('a','b','c')` (hoy termina en "necesita tu sí") | exigir una lista, junto con el punto anterior |
| Un `programados.json` con ~100 000 listas anidadas lanza `RecursionError` en `cargar` | añadirlo al `except`; solo pasa con un archivo hecho a propósito |
| B608: `core/rag/word_index.py` mete el nombre de la colección en el SQL (`table_of`). No comprobé quién valida ese nombre en todos los caminos | validar en `table_of` con una expresión regular, con prueba |
| `except Exception` amplios (BLE001: 100 en producción) y `try/except/pass` o `continue` (S110, S112) | no tocar en bloque; muchos son a propósito. Revisarlos por módulo, empezando por los que no anotan nada |
| `subprocess.run` sin `check` (PLW1510, 9 en producción) y atributos de clase mutables (RUF012, 12). No los revisé uno por uno | revisar en 1.1; no hacer el arreglo automático |
| Sin configuración propia de ruff ni mypy, el ruido tapa lo real | añadirla en `pyproject.toml`. Ojo: el laboratorio respeta la configuración del repo, así que también callaría ahí |

### Falsos positivos o intencional (no tocar)
- bandit B101: `assert` en pruebas. B404, B603, B606, B607: así lanza Asia sus programas. B102: el `exec` de la
  guardia de M. B105, B106, B108, B104: datos de prueba.
- B314 y B405 siguen saliendo: bandit marca la función, pero los dos usos filtran DOCTYPE y ENTITY antes. `defusedxml`
  no está instalado y no hace falta pedirlo. B310 (OpenRouter): la dirección es una constante `https`.
- ruff F811 (29): fixtures de pytest reimportadas. B023 (`conocimiento.py`): la función se usa en la misma vuelta del
  bucle. ISC004: miré las líneas, son textos partidos a propósito. RUF100 (`noqa: E402`): quitarlos no arregla nada.
  I001, FURB, UP, SIM, RUF059 y similares: estilo.
- mypy `import-not-found` e `import-untyped` (220): pruebas que se importan entre sí y paquetes sin tipos.
  `var-annotated` (66): falta de anotación. `attr-defined` en `core/actions/`: las acciones son partes de `Brain`.
- mypy comprobados leyendo el código: `engine.py` "Too many arguments for Decision" (desempaqueta una pareja),
  `reflection.py` (el hilo existe en ese punto), `arnes.py` (`decode` y los `Path | None` tras revisar el error),
  `agente.py` (los `None` ya se filtraron), `quotes.py` (esa expresión siempre casa), `instructions.py`
  (`read_notes(None)` devuelve ""), `memory_review.py` y `qa_page.py`.
- El resto de los 201 de producción (sobre todo `union-attr`, `operator` y `arg-type`, varios en `engine.py`) **no los
  revisé uno por uno**.

### Fuera de este paso
Los secretos de `exposicion`, `gitleaks` y `detect-secrets`: los de `test/` ya los revisaste. Los de
`detect-secrets` fuera de `test/` siguen sin revisar (PRUEBAS_SEMANA.md). `pip-audit` sigue desactivado.

## Revisión

Opus 5.5, solo lectura, sin pytest ni mypy ni bandit: el diff de los grupos A–E **no introduce errores**. Probó 424
codificaciones y UTF-32 contra el filtro XML con expat 2.6.0 sin saltarlo. Sus hallazgos anteriores al diff están
arriba o en el último commit, que también revisó: nada realista tumba `tick()` ni pierde entradas.

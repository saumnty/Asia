# Cuaderno: el delegado (F4, `/delegar`)

> **Borrador, se revisa tras v2.0.** Describe el código del 7-dic. Si no coincide, manda el código.

## Qué hace

Le encarga una tarea de código a OpenCode o a Claude Code sin dejarle tocar tu rama. Asia pone las reglas antes, deja trabajar en una copia y audita el resultado. **Nunca fusiona**: solo propone la orden. Necesita `asia_2_0`.

## Archivo por archivo

| Archivo | Para qué |
|---|---|
| `core/delegar.py` | Permiso, copia del repo, configuración del delegado, ejecución, auditoría y registro |
| `core/delegar_hook.py` | Se ejecuta **dentro** de Claude Code antes de cada herramienta suya y la niega si toca algo vedado |

## El flujo (`delegar.delegar`)

`flag → ¿está el programa? → ¿hay sesión propia? → permiso → preparar → configurar → ejecutar → auditar → registrar → proponer`

1. `habilitada`: sin `asia_2_0` no hace nada.
2. Busca el ejecutable **antes** de preguntar: no se pide permiso para algo que no se puede lanzar.
3. Claude Code usa una sesión propia del delegado, nunca la tuya.
4. `autorizar` (abajo). Un no queda registrado como `negado`.
5. `preparar` crea la rama y la copia.
6. `preparar_comando` escribe la configuración del delegado; `entorno_delegado` le da un entorno mínimo.
7. El ejecutor corre con un tope de tiempo, con un candado sobre la sesión.
8. Se importa lo que anotó el hook a `logs/permisos.jsonl`.
9. `auditar` compara el resultado con la base.
10. Si el token de la sesión aparece en la salida, el registro o los commits, **se borra la rama** y se te avisa de que inicies sesión de nuevo.
11. Resultado: `aceptable`, `rechazado`, `tiempo`, `error`, `negado`, `no_listo` o `apagado`. El texto pasa por `redact` (sin secretos).
12. `finally`: la copia se borra pase lo que pase.

## Funciones clave

### `autorizar`

```python
if encargo.externo and CONFIDENCIAL in encargo.etiquetas:
    return False, "el proyecto es confidencial: no se delega a un externo"
etiquetas = {PROYECTO} | set(encargo.etiquetas)
detalle = f"Delegar a {encargo.delegado} en «{encargo.nombre}»: {encargo.tarea[:200]}"
resultado = engine.authorize(Request("delegado", "delegar", encargo.objetivo(), ...), ask)
```

- Con un proyecto confidencial y un delegado externo, ni siquiera pregunta: se niega.
- La petición va etiquetada como contenido del proyecto: el motor sabe que eso saldría.
- El detalle (a quién, dónde y qué) es lo que lees en la pregunta.
- A un modelo externo se le pregunta cada vez ([permisos.md](permisos.md), paso 5).

### `preparar`

- `estado_limpio`: con cambios sin guardar no se delega (no se podría distinguir lo tuyo de lo suyo).
- Anota la base (`HEAD`), tu rama y las ramas que existen.
- Crea `asia/delegado-<fecha>` (con `-2`, `-3` si ya existe), nunca `main` ni `master`.
- La trabaja en un **worktree** en una carpeta temporal: tú sigues en tu rama.
- Los archivos protegidos que estén en git (`.env`, memoria…) se dejan fuera de la copia. Si no se logra, se deshace todo y no se delega.
- Guarda una instantánea del repo para compararla después.

### `auditar`

Rechaza si: la rama ya no existe; cambió `.git/config` o `.git/info` (y entonces no ejecuta más git); se movió otra rama; hay remotos nuevos o push/fetch; el proyecto original quedó sucio; aparecieron archivos junto a la copia; o el diff toca lo protegido o sale del proyecto (`_leer_diff`). El diff se pide con `--no-ext-diff --no-textconv` para que git no ejecute programas definidos por el repo.

### El hook (`delegar_hook.main` y `motivo_de`)

- Claude Code le pasa por la entrada estándar la herramienta y sus argumentos.
- Cualquier error al leerlos **niega**.
- Web y MCP: siempre negados.
- `Bash` y `PowerShell` (`_shell`): prueba varias formas del comando (sin comillas, sin barras invertidas) buscando red, claves y protegidos; rechaza comodines, variables, rutas absolutas o `..`, y comandos armados al vuelo. Luego parte por `;`, `&`, `|` y revisa cada segmento.
- Herramientas de archivo: la ruta se resuelve contra la copia y no puede salir de ella.
- Anota cada llamada (sin contenido) y devuelve código 2 con el motivo si la niega.

`pytest` está negado al delegado: ejecutaría el código que acaba de escribir. Las pruebas las corres tú.

## Cómo se conecta con lo demás

- `/delegar` entra por `core/comandos2.py`, desde `core/brain.py`.
- El permiso lo decide el motor ([permisos.md](permisos.md)).
- `/m` ([m.md](m.md)) es otra cosa: usa solo el modelo local y su propio aislamiento.

## Límites

El hook filtra texto de comandos: es una barrera, no un sandbox. La protección que no depende de adivinar es la copia aparte y la auditoría.

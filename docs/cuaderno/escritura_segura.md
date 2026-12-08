# Cuaderno: la escritura segura

> **Borrador, se revisa tras v2.0.** Describe el código del 8-dic. Si no coincide, manda el código.

## Qué hace

Que un archivo tuyo no se pierda ni se cambie sin que lo sepas. Tres protecciones, una encima de otra:

1. **Nunca a medias**: o queda el archivo nuevo entero o el viejo.
2. **Nunca encima sin preguntar**: sobrescribir es proponer un cambio con su diff.
3. **Nunca en otro sitio**: lo que confirmas es el archivo que se escribe, aunque entre medias alguien cambie un enlace.

```
 create_file / append_file                      (tools/file_tool.py)
        │
        ├─ protegido de Asia ──────────────────► se niega
        ├─ .git / se ejecuta solo / memoria ───► propone
        ├─ fuera de tu carpeta ────────────────► propone
        ├─ ya existe (create) ─────────────────► propone
        ├─ vetado por tus reglas ──────────────► se niega
        └─ nada de lo anterior ────────────────► escribe (atómico)

 proponer ──► pending_change.json ──► «confirmar cambio»
                                          │  vuelve a comprobar TODO
                                          ▼
                                   copia .bak + os.replace
```

## Archivo por archivo

| Archivo | Para qué |
|---|---|
| `core/atomic_write.py` | Escribir a un temporal y renombrar |
| `tools/file_tool.py` | Crear, anexar y leer; decide si escribe o propone |
| `tools/apply_changes_tool.py` | El cambio pendiente: proponer, comprobar y aplicar |
| `tools/write_safety.py` | No escribe nada: detecta en **tu código** el patrón «leer y reescribir con `w`» |
| `core/permissions/engine.py` | Las listas de protegidos y de «se ejecuta solo» |
| `core/permissions/enlaces.py` | Los otros nombres de un archivo (enlaces duros) |

## `write_text_atomic`, línea por línea

El problema: `open(ruta, "w")` vacía el archivo **al abrirlo**. Un Ctrl+C justo después lo deja vacío.

| Código | Qué hace y por qué |
|---|---|
| `tempfile.mkstemp(dir=path.parent, ...)` | Temporal en la **misma carpeta**: mismo disco, así el renombrado es atómico |
| `os.fdopen(fd, "w", encoding=encoding)` | Modo texto, igual que `Path.write_text` (en Windows `\n` → `\r\n`) |
| `f.flush()` | Saca los datos del búfer de Python |
| `os.fsync(f.fileno())` | Obliga al sistema a escribirlos en disco antes de renombrar |
| `os.chmod(temp_name, ...)` | Copia los permisos del original (`mkstemp` crea con 0600) |
| `os.replace(temp_name, path)` | El instante del cambio: antes está el viejo, después el nuevo |
| `except BaseException:` | `BaseException` incluye Ctrl+C. Borra el temporal y vuelve a lanzar el error |

`write_bytes_atomic` es igual con bytes y además se niega si el archivo es de solo lectura. `write_json_atomic` serializa **antes** de crear el temporal.

## `FileTool.create_file`, en orden

| Paso | Código | Por qué en ese orden |
|---|---|---|
| 1 | `path = self.base_dir / path` | Las rutas relativas son contra la carpeta desde la que llamaste a Asia |
| 2 | `self.protected(...)` | `config/defaults.json` y compañía: ni se propone |
| 3 | `path.is_dir()` | Una carpeta no es un archivo |
| 4 | `real = self.canonical(path)` | La ruta que Windows abriría de verdad |
| 5 | `self.always_ask(real)` | Mira también **sus otros nombres**: un enlace duro inocente puede ser un hook de git |
| 6 | `not self.is_inside_base_dir(path)` | Las rutas las decide un modelo: fuera de tu carpeta, solo con confirmación |
| 7 | `path.exists()` | No se pisa nada |
| 8 | `self.vetoed(...)` | Tus reglas `prohibido` (con `asia_2_0`) |
| 9 | `write_text_atomic(path, content)` | Solo aquí se escribe |

`append_file` sigue el mismo orden. Dos detalles: si hay que proponer y el archivo no es UTF-8, no propone (se perdería contenido); y si escribe, lee los bytes que había y les suma lo nuevo, sin tocar los finales de línea.

## `real_path`: por qué no basta `resolve()`

Windows acepta varios textos para el mismo archivo: `nota.txt.`, `nota.txt `, `nota.txt::$DATA`, `\\?\C:\…`. `real_path` quita el prefijo largo, corta los flujos NTFS, quita puntos y espacios finales y sigue enlaces y uniones. Sin eso, `settings.json::$DATA` esquivaría la lista de protegidos.

## `propose_change`, línea por línea

| Código | Qué hace |
|---|---|
| `remote_or_device(p)` | Mira **solo el texto**: una ruta de red ni se toca (mirarla ya saldría a la red) |
| `self.vetoed(path, file_path)` | Lo que no se podría aplicar no se propone |
| `unified_diff(...)` | Lo que vas a ver |
| `sin_cambio_real` | Si el «cambio» solo son líneas en blanco al final, no se propone |
| `"absolute_path": str(real)` | Se guarda el destino ya resuelto |
| `"old_hash": file_hash(path)` | La foto del contenido al proponer |
| `"old_links"`, `"old_id"` | Cuántos nombres tenía y cuál archivo era |
| `write_text_atomic(self.pending_file, ...)` | El propio pendiente tampoco queda a medias |
| `destino`, `link_warning` | Si el destino real difiere de lo que escribiste, se dice |

## `apply_pending_change`: no se fía de lo guardado

Entre proponer y confirmar puede pasar de todo, y `pending_change.json` podría estar manipulado. Orden:

1. Rutas de red o dispositivo → se descarta sin tocarlas.
2. Protegido o prohibido → se descarta.
3. `check_pending`: tipos correctos, y la ruta resuelta **ahora** debe ser la misma que se guardó y la misma que se mostró. Si una carpeta se volvió una unión, no coincide.
4. Enlace duro puesto después de proponer → se descarta.
5. `changed_since_proposal`: el `sha256` cambió → no escribe y pregunta si vuelve a proponer.
6. `puente.antes` y `puente.resuelto`: queda anotado en la bitácora.
7. Copia `.bak` con fecha.
8. `write_text_atomic`: reemplaza **este nombre**; no escribe a través de un enlace duro.

## `write_safety.find_truncating_rewrites`

No protege a Asia sino a tu código. Recorre el árbol sintáctico y avisa si un archivo se lee y después se reabre con `w` sin copia ni temporal de por medio. Es una regla en código porque el modelo de 7B no encontraba ese error.

## Límites

- La escritura atómica no es una copia de seguridad: si apruebas un cambio malo, para eso están el `.bak` y `/deshacer`.
- `confirmar cambio` comprueba justo antes de escribir; no hay un candado del archivo.

## Cómo se conecta con lo demás

- [brain.md](brain.md): «confirmar cambio» es texto exacto (`SHORTCUT_ACTIONS`).
- [permisos.md](permisos.md): `puente.py` consulta las políticas fijas.
- [m.md](m.md) y [delegado.md](delegado.md): proponen parches; no usan esta vía para aplicarlos solos.

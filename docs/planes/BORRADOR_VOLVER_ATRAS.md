# Borrador · «Cómo volver atrás» actualizado (noche del 11 al 12-dic-2026)

**Borrador: no se ha ejecutado nada de esto** y no sustituye todavía la sección de `B8_ORDEN.md` (al final de ese archivo). Si te vale,
pásala allí. Todo es `git revert` (un commit nuevo por cada uno): sin `reset --hard`, sin `push`, sin tocar `config\settings.json`
ni `memory\`. Desde `C:\Asia`, con `$py = ".venv\Scripts\python.exe"`.

## 0 · Antes de encender el flag (hoy): el flag no existe en `defaults.json`

No hay nada que apagar: `asia_2_0` ya está apagado por defecto y `main` solo lo enciende lo que tú escribas en `settings.json`.
Con `asia_2_x` pasa igual. **Quitar la clave de tu `settings.json` (no dejarla en `false`) es la vuelta atrás de los dos flags.**
Comprobación (debe decir `False` los dos):

```powershell
& $py -c "from config.settings_manager import SettingsManager as S; s=S(); print(s.get('asia_2_0', False), s.get('asia_2_x', False))"
```

## 1 · Vuelta rápida (siempre la primera; no usa git)

Cierra Asia (`/mostrar` si Z4 minimizó algo), pon `"asia_2_0": false` en tu `settings.json` (o quita la clave si aún no hay `b8-flag`),
comprueba `False` con la orden de arriba y abre Asia. Lo que **no** depende de un flag (los arreglos del 11-dic de la tabla 3) no se
apaga así: se revierte con la tabla 3.

## 2 · Vuelta completa de `b8-flag` (cuando exista y esté fusionada)

```powershell
git log --oneline --grep "enciende asia_2_0" -1          # el hash del commit de encendido
.\scripts\b8\vuelta_atras_completa.ps1 -Commit <ese hash>
```

Hace `git revert` de ese commit (con tu confirmación), compara `config/defaults.json` con la rama `pre-2.0-flag` y corre pytest; si hay
conflicto, aborta y te deja como estabas. Después, `git diff pre-2.0-flag -- config/defaults.json` debe salir vacío. La etiqueta `v2.0`,
si no la subiste: `git tag -d v2.0`; si la subiste, se publica `v2.0.1`. Quita `"asia_2_0": false` de tu `settings.json`.
Ensayo sin riesgo: `.\scripts\b8\ensayar_vuelta_atras.ps1` (ya existe; no se ha corrido).

## 3 · Los arreglos del 11-dic **sin flag** y cómo deshacer cada uno

No tienen interruptor: son comportamiento nuevo de 1.0. Se revierten de **más nuevo a más viejo** (cada uno se lleva su prueba) y
después `& $py -m pytest; echo "rc=$LASTEXITCODE"`.

| Commit | Qué cambió | Qué vuelve si lo revierto |
|---|---|---|
| `0d8fefc` | `data/avisos/` en `.gitignore` | Los vigías de Duet podrían entrar a un commit: **mejor no revertirlo** |
| `230b5da` | Resumen de escucha: solo el texto, opiniones atribuidas, «catarra» → «Catar» | El prompt anterior (también atribuía, pero sin «no añadas nada tuyo») |
| `78f720d` | Identidad sin género | Asia puede volver a decir «encantada» |
| `cb3c9fc` | `%` expandido antes de separar frases (`asia_2_x`) | La pausa tras el 50 (V1c) |
| `3741498` | Corte del texto y la voz sin fin de frase | Texto y voz solo al final en una respuesta sin puntos |
| `9ea0cb7` | `repite/di tal cual X` sin modelo | Vuelve a pasar por el modelo (añade frases o se niega) |

Orden obligatorio entre `cb3c9fc` y `3741498`: los dos tocan `core/voice/reading.py`; el más nuevo primero. Si algo da conflicto,
`git revert --abort` y se resuelve a mano. Los arreglos de la tarde del viernes (`defa57a` y `6d972cc` el tope de voz,
`93a020e` y `f7c74d8` las ventanas de Z4, `de76e52` y `e2172d8` los números) se revierten igual; el tope de voz tiene además su
interruptor: `"voice": {"max_spoken_chars": <número grande>}` en tu `settings.json`.

## 4 · Si lo que falla es un cambio de `config/`, no de código

`data/config_buena/` (ignorada por git) guarda la última copia que se leyó **bien**, y Asia solo la usa si un JSON queda **roto**
(no si un valor es malo): se actualiza cada vez que el archivo se lee sin errores, así que **no sirve para deshacer un valor
equivocado**. Para eso, `git revert` del commit de `config/defaults.json` (sección 2) o quitar la clave de tu `settings.json`.

## 5 · Qué comprobar siempre después de volver atrás

1. `git status --short` vacío (o solo lo tuyo).
2. La orden de la sección 0 dice `False False`.
3. `/permisos` y `/ayuda` son comandos desconocidos (sin flag).
4. `& $py -m pytest; echo "rc=$LASTEXITCODE"` con `rc=0`.
5. Las 4 confirmaciones de 1.0 siguen igual (abrir app, cambio, borrar, ejecutar).

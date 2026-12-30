# Resumen de la noche del 30-dic

Rama `noche-30dic` desde `arreglos-2-1`. Sin push, sin tocar `main`, `settings.json` ni `defaults.json`. Nada instalado,
ninguna petición de red. Nada probado contra Ollama, micrófono, teclado, navegador ni Linux reales.

## Pruebas

| Suite completa, sobre `9cb91cc` | Resultado |
|---|---|
| Normal | 10 553 pasan, 3 omitidas, salida 0 |
| `--asia-2-x` | 10 553 pasan, 3 omitidas, salida 0 |
| Simulado sin Windows (sobre `a046232`, antes del último arreglo) | 10 477 pasan, 78 omitidas, 1 fallo, ya arreglado |

## Lo hecho

| # | Qué | Dónde mirar | Modelo |
|---|---|---|---|
| 0 | CLAUDE.md: base Sonnet 5.6; Opus 5.6 diseño, seguridad y revisión; Haiku búsquedas | `CLAUDE.md` | Sonnet 5.6 |
| 1 | Examen local de 30 pedidos (no corrido contra Ollama) | [LEEME](../../scripts/examen/LEEME.md) | Sonnet 5.6 |
| 2 | Diagnóstico local de L15, R16, R24, V05, V06 y L30 en `logs/diagnostico.jsonl` | [DIAGNOSTICO](../DIAGNOSTICO.md) | Sonnet 5.6 |
| 3 | Capa `core/plataforma` y simulación sin Windows | [MULTIPLATAFORMA](../MULTIPLATAFORMA.md) | Opus 5.6 |
| 4 | Diseño «proactiva y confianza gradual», sin código | [2x_DISENO §34](2x_DISENO.md) | Opus 5.6 |
| 5 | Inventario de ramas: 34 locales se pueden borrar, 0 con commits sueltos. Nada borrado | [RAMAS](RAMAS.md) | Haiku 5.5 |
| 6 | Revisión de todo lo nuevo y arreglos | abajo | Opus 5.6 |

## Cómo correr el examen

Ollama abierto, Asia cerrada, desde `C:\Asia`:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\examen\examen_qwen.ps1
```

La tabla queda en `data\examen\<fecha>\resultado.md`. Es probable que falle `recordatorios-03`: en `core` no hay manejo de
«recuérdame en 20 minutos», solo `/programar`.

## Diagnóstico

No se arregló ninguno de los fallos: no apareció una causa clara. La próxima vez que uno se repita:

```powershell
Get-Content logs\diagnostico.jsonl -Encoding utf8 | Select-String '"fila": "L15"' | Select-Object -Last 40
```

- En modo confidencial `local` no anota nada: repite el fallo en modo normal.
- V06, hipótesis sin comprobar: en Windows Terminal, otra pestaña del mismo proceso cuenta como «Asia delante».

## Revisión Opus

Ninguna regla de seguridad aflojada. Arreglado:

1. El examen dejaba en Temp una copia del índice (~260 MB) en cada corrida.
2. El examen se quedaba parado si algo pedía teclado.
3. El diseño §34 se contradecía sobre qué carpeta proteger (A1 no habría funcionado).
4. El diagnóstico podía cortar la charla si otro hilo cambiaba el Brain.
5. Un hilo de una prueba podía escribir en el log real.
6. R24 recortaba las citas antes de tapar secretos.
7. Detalles del examen (bloqueos, `fecha-03`), un contador raro en `/eventos` y un DeprecationWarning antiguo.

Después, la suite completa encontró 1 fallo más (anotar V05 en la conversación seguida exigía ajustes en `Brain`):
arreglado en `9cb91cc`.

## Decisiones tomadas

- **Linux:** aquí no hay ninguno (Docker apagado; no lo arranqué ni descargué nada). «pytest pasa sin la capa» es en
  simulado (`ASIA_SIN_CAPA_WINDOWS=1`), que no cubre rutas, mayúsculas, codificación ni permisos de Linux. Tienes Ubuntu en
  dual boot: correrlo ahí es la prueba que falta.
- **Permisos, sandbox y procesos** siguen mirando `os.name`, no la capa, para que la capa no pueda aflojarlos.
- **Cambios que también se notan en Windows:** las rutas POSIX entre comillas con espacios se tapan enteras al salir a la
  nube; los protegidos se comparan sin distinguir mayúsculas; un enlace duro que no se puede rastrear queda protegido.
- **Examen:** la memoria empieza vacía y nunca contesta «sí»; pedir confirmación cuenta como acierto.
- **Modo confidencial `local`** = no se anota diagnóstico.
- **Commits de Opus y Haiku** llevan su propio `Co-Authored-By`.

## Sin hacer o sin probar

- El examen con Ollama real (tuyo).
- Linux real. Avisos, arp, OCR, apps y tecla están separados, no portados.
- El envío de contadores desde la app: el JS solo se revisó leyendo.
- El bloqueo de red del examen cubre los sockets de Python; no una conexión asyncio a una IP numérica (no hay código de Asia
  que lo haga).
- Las 8 preguntas de diseño de §34.12 esperan tu respuesta (cada una con recomendación).
- `HOJA_DE_RUTA.md` sigue con tu línea sin commit; su entrada del 21-dic aún dice confianza «por tipo de acción».
- En `C:\Asia` hay un archivo suelto `h -u origin arreglos-2-1` (parece salida de git guardada desde el paginador). No se tocó.

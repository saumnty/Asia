# Resumen de la noche · 17-dic-2026 (rama `noche-17dic`, desde `splus`, sin push)

## Qué hice
| Bloque | Qué | Modelo |
|---|---|---|
| 1 | Runner REAL de Ghidra headless (`core/x2/lab/ghidra_real.py`), por el motor de permisos: Job Object (RAM 3 GB, 420 s, mata el árbol), copia con nombre neutro, entorno mínimo, script propio de solo lectura (`AsiaResumen.java`), nonce por corrida | Sonnet |
| 1 | Asia empaquetada (PyInstaller 6.22.3, `build/laboratorio/`, ignorada, 51 MB el .exe, 554 MB la carpeta) analizada con `/laboratorio binario` y con Ghidra | Sonnet |
| 1 | `/laboratorio explicar`: modelo sin censura reservado al Laboratorio (solo informes de `docs/laboratorio/`, nunca charla, M, delegado ni confidencial local) | Sonnet |
| 1 | TOCTOU del lector: se descarta el análisis si el archivo cambia mientras se lee | Sonnet |
| 2a | Lo sensible Y difícil → Claude sin preguntar; nunca Gemini; filtro de secretos; bitácora (`niveles.ruta_claude`) | Sonnet |
| 2b | Nivel solo por tipo de tarea (`core/x2/tareas.py`) y `test/manual/check_niveles.py` simulado | Sonnet |
| 2c | Maestro-alumno 1: ejemplos few-shot de Claude NO sensibles + pares JSONL para LoRA (`core/x2/ejemplos.py`, `/maestro ejemplos`) | Sonnet |
| Revisión | Seguridad de los bloques 1-2: 1 alta, 3 medias, 4 bajas; las 8 arregladas con prueba | Opus 5.5 (revisó) · Sonnet (arregló) |
| Pruebas | pytest completo | yo (Sonnet), en segundo plano |

## Mediciones
| Qué | Resultado |
|---|---|
| `/laboratorio binario` sobre Asia empaquetada | 6,4 s; riesgo bajo; detecta el cookie de PyInstaller |
| Ghidra sobre ese .exe (51 MB) | 113 s, pico 1.123 MB, 1013 funciones; sobre `where.exe`: 94 s |
| Modelo sin censura (`explicar`) | 89 s con la carga; 5,5 GB cargado (44 % CPU / 56 % GPU, `num_gpu` 16); RAM libre 1,6 GB; descargado después (`ollama ps` vacío) |
| pytest completo con `--asia-2-x` | 8355 pasan, 2 saltadas, rc=0 (49 min) |
| pytest completo sin flag | 8354 pasan, 1 falla (`check_niveles` sin UTF-8, arreglado y reprobado: 31 pasan en su archivo), 2 saltadas. **No repetí la corrida completa sin flag tras el arreglo.** |

## Lo instalado (detalle y hashes en `FALTA_SANTIAGO.md`)
Ghidra 12.2 y JDK 25 Temurin en `C:\herramientas` (hash coincide con el de la página oficial), `huihui_ai/qwen2.5-coder-abliterate:7b` (4,7 GB), PyInstaller en el `.venv`. Los zips siguen en `C:\herramientas\_descargas` (~0,7 GB, bórralos si quieres).

## Decisiones tomadas
- Ghidra sin cortafuegos (pide administrador): `red=False` significa «no se le da red» y el resultado lo dice; no lo presento como bloqueo.
- «Sensible» para la ruta a Claude lo define el texto (salud, reservado, secreto), no solo las etiquetas de archivo/proyecto: eso sigue por nivel 3 con vista previa. Sin nadie presente no se sube nunca, aunque la decisión sea «sin preguntar».
- Los ejemplos de Claude entran al local como dato delimitado, no como instrucción, y sin aprobación manual (tú los ves y borras con `/maestro ejemplos`). El filtro anti-orden es estricto: una respuesta con «regla» se descarta.
- Cliente real de Claude: **no conectado** (usaría tu plan o una clave; no pude probarlo sin gasto).
- Bloque 3: solo el TOCTOU del lector (pendiente de la revisión de S+). Lo demás en 🔄 pide tu sí, hardware o es decisión abierta (Wake-on-LAN, detección automática de reuniones en el prompt, afecto al chat).

## Lo que te toca probar
1. `/laboratorio binario <tu .exe>`, `/laboratorio adaptador ghidra <tu .exe>` y `/laboratorio explicar <informe>`.
2. Decidir el cliente real de Claude (`/delegar` o API) para lo sensible y difícil.
3. `/maestro ejemplos` tras algunas preguntas que lleguen a Claude.
4. Administrador: WSL2 + Docker + ARTEX (comandos en `FALTA_SANTIAGO.md`).
5. Sugerencia: `/compact` antes del siguiente prompt.

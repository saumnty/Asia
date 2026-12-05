# Resumen del maratón nocturno (4 al 5-dic)

Sin push, sin instalar ni descargar, sin tocar `data/voices` ni `config/settings.json`. Ningún bloque marcado como
terminado. Pytest completo al final: **código 0, 6246 pasan, 2 saltadas** (25 min), con las pruebas aisladas de tus
ajustes.

## Commits

| Punto | Commit | Qué | Modelo |
|---|---|---|---|
| 1 | `701e266` | Ninguna prueba abre tu `settings.json` (un guardián la hace fallar) | Sonnet 5.5 |
| 2 | `f81dc4d` | Correcciones de la revisión: nombres que faltaban y enlaces duros | revisión Opus 5.5, arreglo Sonnet 5.5 |
| 3 | `707e5ac` | Hallazgos repetidos del laboratorio, una sola vez | Sonnet 5.5 |
| 4 | `de480f7` | M: una función y su prueba son un paso | Sonnet 5.5 |
| 5 | `58f45a9` | «1 de 2»: no reproducido, documentado en `Z4_PLAN.md` §8 | Sonnet 5.5 |
| 6 | `9aac3c1` | `2_0_FALTA.md` | Opus 5.5 |
| 6 | `43f7699` | `pipx install` y `uv tool install` preguntan por el paquete | Sonnet 5.5 |
| 6 | `8828605` | Un envío prohibido se niega al prepararlo (con el flag) | Sonnet 5.5 |
| 6 | `40f557c` | Una sola delegación a la vez | Sonnet 5.5 |

Los 30 fallos de ayer: sus 11 archivos pasan (231) con un `settings.json` de prueba en `true` y en `false`, en una
copia aparte.

## Qué quedó sin hacer

- **Preparar las pruebas para encender el flag** (`2_0_FALTA.md`, implementable 4): descubrir qué falla pide un
  pytest completo con el flag en `true`, y pediste uno solo. Es lo siguiente que haría.
- **Hallazgos bajos de la revisión** (pediste medios o más):
  - toda ruta de red se niega con el mensaje «es un archivo protegido», que confunde;
  - crear sobre una carpeta existente como `.vscode` lanza un error sin capturar;
  - un pendiente antiguo sobre un archivo con enlaces se niega;
  - el aviso del parche de M no mira carpetas como `.vscode`.
- **Pruebas manuales y bloques de 2.0:** necesitan modelo real, red, instalaciones o a ti (`2_0_FALTA.md`).
- **Sin revisión independiente:** los arreglos de esta noche, incluido `f81dc4d`.
- **«1 de 2»:** solo se descartaron dos causas con ventanas falsas; falta verlo con ventanas reales.

## Decisiones tomadas

- La regla de M va por texto: junta pasos que nombran las mismas funciones (`nombre(` o «función `nombre`») y los
  que solo prueban, ejecutan o guardan. Si el modelo no nombra la función, puede seguir partiendo de más.
- Al anexar o proponer sobre un enlace duro hacia `.git` se niega; hacia otros archivos se avisa.
- `*.js` y demás archivos que Windows ejecuta con doble clic ahora piden confirmación al crearlos.
- El candado de delegación caduca a los 35 minutos.

## Qué probar a mano

1. Con Asia en una carpeta de prueba: pedir crear `pytest.toml` y `AGENTS.md`; deben preguntar.
2. En esa carpeta, `New-Item -ItemType HardLink -Path b.txt -Target a.txt` y pedir crear `b.txt`: la propuesta debe
   avisar que cambia también `a.txt`.
3. Con el flag, `/m plan crea slugify(texto) con su prueba` y el modelo real: debe salir un paso.
4. `/laboratorio` sobre Asia: sin líneas repetidas.
5. Con el flag y una regla «prohibido» de enviar: «envía esto a Gemini» debe negarse sin ofrecer «confirmar envío».
6. Z4: si vuelve el «1 de 2», anota apps y cuántas ventanas tenía cada una.
7. Lo pendiente de `PRUEBAS_SEMANA.md` y `B8_ACTIVACION.md`.

## Qué decidir

1. Un `test/test_*.py` nuevo se crea sin preguntar y el pytest completo lo ejecuta. ¿Debe preguntar?
2. `pipx run` y `uvx` también descargan y ejecutan: ¿misma pregunta del paquete?
3. `.bandit` de la raíz: ¿se respeta?
4. Modos de pip-audit: ¿se activan?
5. ¿Se añade `--sin-2-0` al launcher?
6. Qué criterios pasan a 2.x si no se cumplen. Según `2_0_FALTA.md`, el ensayo de M del 2-dic dio 0/1 y la prueba de
   Wikipedia del 4-dic no sacó ninguna cita.
7. El archivo `h origin main` de la raíz parece la salida de un `git log`: ¿lo borras?
8. El resto de decisiones por bloque, en `2_0_FALTA.md`.

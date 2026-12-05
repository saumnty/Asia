# Resumen de la noche corta del 5-dic

Sin push, sin instalar ni descargar, sin red ni modelos. `data/voices`, `config/` y la memoria no se tocaron. No hay
rama `pre-2.0-flag` ni etiqueta, `PLAN.md` sigue y ningún bloque se marcó como terminado. El resumen anterior (4 al
5-dic): `git show 7f6a387:docs/planes/RESUMEN_NOCHE.md`.

## Pytest

| Corrida | Árbol | Resultado |
|---|---|---|
| Completo con `--asia-2-0` (flag encendido) | antes de arreglar las pruebas | **rc=1**: 30 fallan, 6300 pasan, 2 saltadas (36 min) |
| Los 13 archivos de pruebas tocados, con y sin la opción | `ba4d611` | rc=0 las dos (236) |
| Completo con el flag apagado | `ba4d611` | **rc=0**: 6337 pasan, 2 saltadas (36 min) |
| `test_puente_permisos.py`, con y sin la opción | `dba2c29` | rc=0 las dos (38) |

**No se repitió el completo con el flag encendido** (pediste una vez cada uno): lo arreglado está probado por archivo,
no en una corrida entera. Tampoco hubo un pytest completo por commit.

Los 30 fallos eran pruebas de 1.0 que daban por hecho "falta = apagado". Dos de ellas mostraron una diferencia que es
intencionada: con el flag, un cambio sobre `.env` o `*.pem` se niega ya al proponerlo.

## Commits

| Punto | Commit | Qué | Modelo |
|---|---|---|---|
| 1 | `6d90cfa` | `2_0_FALTA.md` al estado real | Sonnet 5.5 |
| 3 | `7cbbe96` | `INSTALAR_2.0.md`, README, ARQUITECTURA, ROADMAP, hoja de ruta, CONTEXTO | Sonnet 5.5 |
| 4 | `758435e` | `scripts/b8/` (sin ejecutar; solo se revisó su sintaxis) | Sonnet 5.5 |
| 2 | `ba4d611` | `pytest --asia-2-0` y pruebas de 1.0 con el flag fijado | Sonnet 5.5 |
| 5 | `dba2c29` | Prueba que faltaba: secretos con el flag | revisión Opus 5.5, arreglo Sonnet 5.5 |
| 6 | este | Resumen y CONTEXTO | Sonnet 5.5 |

## Revisión de Opus (solo lectura, sobre los 4 primeros commits)

Nada alto. Un medio, arreglado (`dba2c29`). Bajos **sin arreglar**:

1. **Antes de usar los scripts:** si en `settings.json` escribes `"asia_2_0": "false"` (entre comillas),
   `ensayar_vuelta_atras.ps1` lo da por apagado, pero Asia lo toma como encendido. Escríbelo sin comillas: `false`.
2. `crear_rama_pre_flag.ps1` para si Ollama está cerrado ("ollama ps falló"): ábrelo antes.
3. El respaldo copia `settings.json` y `memory\*.json`, no `config\apps_learned.json`, `memory\backups\` ni `data\`; y
   no avisa si no había nada que copiar.
4. `B8_ACTIVACION.md`, paso 7, aún dice que `INSTALAR_2.0.md` no existe.
5. El ensayo se anuncia como "solo lee", pero leer la configuración renueva la copia de `data/config_buena/`.
6. `test_comandos2.py` lee el `defaults.json` real, así que `--asia-2-0` no anticipa que fallará en el paso 2 (está
   avisado en B8).
7. Sin comprobar: en un `.venv` nuevo, `pip install -e . --no-build-isolation` puede pedir `setuptools>=70`.

## Decisiones tomadas

- El flag en pruebas es una opción de pytest que lee una copia temporal de `defaults.json`.
- Los scripts van en `scripts/b8/`. El ensayo cubre la vuelta atrás rápida (paso 6), no la completa con `git revert`.
- `crear_rama_pre_flag.ps1` hace también el respaldo y el pytest de partida del paso 1.

## Pendiente tuyo

- Las pruebas manuales de B0 a B7 (`PRUEBAS_SEMANA.md`; por bloque, `2_0_FALTA.md`).
- Decidir: `.bandit` de la raíz; modos de pip-audit; ¿`pipx run` y `uvx` piden la pregunta del paquete?;
  `--sin-2-0`; qué criterios pasan a 2.x (hoy no se cumplen M ≥ 6/10 ni la cita de Wikipedia).
- Después: `B8_ACTIVACION.md`.
- Push de estos commits.

## Qué probar a mano

Nada de esta noche cambia el comportamiento de Asia (solo pruebas, documentos y scripts). Lo que conviene mirar:

1. Leer `docs/INSTALAR_2.0.md` y corregir lo que no coincida con tu equipo.
2. Leer los dos scripts de `scripts/b8/` antes de que llegue B8. **No los corras todavía:** el primero crea la rama.
3. Cuando quieras comprobar el flag encendido entero: `& $py -m pytest --asia-2-0; echo "rc=$LASTEXITCODE"` (~36 min).
4. Lo ya agendado en `PRUEBAS_SEMANA.md`, empezando por el ensayo de M.

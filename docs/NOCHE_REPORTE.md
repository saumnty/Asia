# Reporte de la noche · 2026-11-11

Rama `noche-2026-11-11`, sin push. Pytest completo en cada commit: **2183** (paso 1) y **2231** (pasos 2 y 3), todos con código 0. No se instaló ni descargó nada y no se tocaron `config/settings.json` ni `config/apps.json`. `config/defaults.json` solo recibió adiciones (25 líneas).

## Terminado

| # | Tarea | Commit | Pruebas nuevas |
|---|---|---|---|
| 1 | Generador de wake word: filtro fonético de negativos casi homófonos; positivos con ≤ 0,1 s de silencio al final y sin clips cortados; `docs/J3_V02.md` al día | `85f4262` | +32 (test_generar_wake) |
| 2 | Explorador de modelos, solo lectura (`core/model_explorer.py`, `model_explorer` y `model_catalog` en defaults.json) | `ac267d6` | +21 |
| 3 | Esqueleto de check_m: esquema, validación, runner que lista y valida, 10 tareas | `4a73af2` | +27 |
| 4 | Este reporte, preguntas, CONTEXTO | (el commit siguiente) | — |

### 1) Generador de sintéticos
- `phonetic_key()` + `is_wake_homophone()` (razón ≥ 0,8 sobre el principio): descartan «hoy hacia», «hoy hacía frío», «o ya sí a», «oye, así»; se quedan «oye Alicia», «Asia», «oye tía», «Malasia»…
- Resultado en el plan de 3000 negativos: familias difíciles «oye Alicia» y «Asia» (750 cada una) y 1500 «parecidas».
- Positivos: se recorta la cola de Piper y solo entonces se añaden 0–0,1 s a «oye Asia» sola; lo corto se rellena por delante; el que pasa de 3 s se re-sintetiza más rápido (hasta 4 veces) y, si no cabe, se descarta (no se guarda cortado).
- Dato que corrige el encargo: con el plan anterior los casi homófonos eran **cerca de un tercio** de los negativos (4 de 6 familias en la mitad «difíciles»), no el 25 %. J3_V02.md lo dice así.

### 2) Explorador de modelos
- `python -m core.model_explorer [--uso …] [--ctx N] [--todos] [--json]`. En esta laptop (4 GB de VRAM, 15,3 GB de RAM) recomienda: qwen3:4b Q4_K_M a 4096 todo en GPU, qwen2.5-coder:7b Q4_K_M con 16/29 capas (coincide con lo medido) y marca el 14B como LENTO.
- Detecta RAM (psutil, o ctypes/proc), VRAM (nvidia-smi) y Jetson (memoria unificada); nunca lanza. No descarga ni llama a Ollama.

### 3) Esqueleto de check_m
- `test/manual/check_m.py`: `--listar`, `--validar`, `--modo local|openrouter|directo` (responde «pendiente: M no existe», código 2). 10 tareas en `test/manual/check_m_tasks/` (2 bugs, 2 funciones, 1 refactor, 2 scripts, 2 lecturas y la larga de 5 pasos para «hasta dónde llegó»).

## No terminado / no hecho
- No se regeneró `sintetico.zip` ni se reentrenó nada (Piper y Colab, decisión tuya).
- check_m no ejecuta nada: falta M. Las tareas no se han probado con ningún modelo.
- Los ⬜ del ROADMAP del explorador y de check_m siguen en ⬜ (hay esqueleto, no la función completa).

## Preguntas
Ver `docs/NOCHE_PREGUNTAS.md` (8, cada una con su opción recomendada).

## Modelos
Diseño de 2 y 3: subagente Opus. Implementación de 2 y 3: dos subagentes Sonnet. Paso 1, integración, pytest y commits: sesión principal. No hubo tareas para Haiku. Sugiero `/compact` antes del siguiente prompt.

# PLAN · noche del 2026-11-11 (rama noche-2026-11-11)

Trabajo sin supervisión. Reglas: un commit por paso con pytest completo, sin push, sin instalar ni descargar, sin tocar config/apps.json ni config/settings.json. Las dudas van a docs/NOCHE_PREGUNTAS.md con la opción recomendada.

## Hecho
- [x] Rama creada.
- [x] 1) Filtro fonético de negativos, positivos con ≤ 0,1 s de silencio al final y sin clips cortados; J3_V02.md al día.
- [x] 2) Explorador de modelos (core/model_explorer.py, model_explorer y model_catalog en defaults.json, 21 pruebas con hardware simulado; CLI: python -m core.model_explorer).
- [x] 3) Esqueleto de check_m (test/manual/check_m.py: validar y listar; 10 tareas en test/manual/check_m_tasks/; --modo responde "pendiente: M no existe"; 27 pruebas).

## Cierre
- [x] docs/NOCHE_REPORTE.md y docs/NOCHE_PREGUNTAS.md escritos; CONTEXTO al día.

## En curso

## Pendiente
- Revisar y fusionar la rama (ver docs/NOCHE_PREGUNTAS.md, pregunta 3).



# PLAN · maratón del 2026-11-11 (rama 2.0-permisos)

Rama creada desde noche-2026-11-11. Sin push, sin tocar main, lo instalado ni el wake. Commits chicos, pytest completo en cada uno. Las dudas van a docs/MARATON_PREGUNTAS.md con la opción más conservadora. Diseño de base: docs/DISENO_PERMISOS.md (decisiones abiertas: la recomendada de la sección 9).

## Hecho
- [x] Rama 2.0-permisos.
- [x] 1) Motor de permisos: core/permissions/ (libre / preguntar / prohibido; reglas por herramienta y acción; bitácora logs/permisos.jsonl; respuesta por voz o texto). Revisión crítica de Fable: 15 hallazgos, todos arreglados con su prueba.
- [x] 2) M modo maratón (core/maraton/): PLAN.md y NOTAS.md, prueba y commit por paso, revertir al fallar, escalera de ayuda, lección de ~20 líneas.
- [x] 3a) check_m: verificador de criterios sin modelo, "hasta dónde llegó", --modo local con M y Ollama local (core/maraton/llm.py), --out; las 10 tareas fallan con sus archivos iniciales.
- [x] 3b) N sin hardware: cliente MCP por stdio (core/mcp), lista de servidores permitidos, motor de permisos por herramienta y por ruta, resultados como dato, bitácora logs/mcp.jsonl.
- [x] Arreglos de la revisión de M (12 hallazgos).
- [x] docs/MARATON_REPORTE.md, docs/MARATON_PREGUNTAS.md y CONTEXTO al día.

## Pendiente
- Revisar docs/MARATON_PREGUNTAS.md y fusionar la rama (borrar este PLAN.md al fusionar).

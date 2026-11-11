# PLAN · maratón del 2026-11-11 (rama 2.0-permisos)

Rama creada desde noche-2026-11-11. Sin push, sin tocar main, lo instalado ni el wake. Commits chicos, pytest completo en cada uno. Las dudas van a docs/MARATON_PREGUNTAS.md con la opción más conservadora. Diseño de base: docs/DISENO_PERMISOS.md (decisiones abiertas: la recomendada de la sección 9).

## Hecho
- [x] Rama 2.0-permisos.
- [x] 1) Motor de permisos: core/permissions/ (libre / preguntar / prohibido; reglas por herramienta y acción; bitácora logs/permisos.jsonl; respuesta por voz o texto). Revisión crítica de Fable: 15 hallazgos, todos arreglados con su prueba.
- [x] 2) M modo maratón (core/maraton/): PLAN.md y NOTAS.md, prueba y commit por paso, revertir al fallar, escalera de ayuda, lección de ~20 líneas.

## En curso

## Pendiente
- [ ] 3) check_m: verificador real de criterios y "hasta dónde llegó"; luego N (cliente MCP por stdio, sin hardware).
- [ ] docs/MARATON_REPORTE.md.

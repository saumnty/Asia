# PLAN · maratones del 2026-11-11 (ramas 2.0-permisos y 2.0-maraton2)

Sin push, sin tocar main, lo instalado ni el wake. Commits chicos, pytest completo en cada uno. Las dudas van a docs/MARATON_PREGUNTAS.md y docs/MARATON2_PREGUNTAS.md con la opción más conservadora.

## Maratón 1 (2.0-permisos): hecho
- [x] Motor de permisos (core/permissions/), revisado por Fable (15 hallazgos).
- [x] M modo maratón (core/maraton/), check_m y N sin hardware (core/mcp/), revisados por Fable (12 hallazgos).

## Maratón 2 (2.0-maraton2): hecho, todo detrás del flag asia_2_0 (apagado)
- [x] 1) Pruebas de M con guardia: core/maraton/aislamiento.py y _guardia.py. Por defecto pregunta (pregunta 11).
- [x] 2) /permisos, /deshacer y /mcp: core/comandos2.py, core/permissions/undo.py y core/mcp/servidor_archivos.py.
- [x] Revisión de Fable de los bloques 1 y 2: 5 hallazgos, arreglados.
- [x] 3) Proveedores: providers/capa.py.
- [x] 4) Programación y recordatorios: core/programacion.py.
- [x] 5) Delegar a OpenCode o Claude Code (ejecutor falso): core/delegar.py.
- [x] 6) Formatos y Knowledge Manager: core/formatos.py y core/conocimiento.py.
- [x] 7) Arnés de ediciones verificadas: core/arnes.py.
- [x] docs/MARATON2_REPORTE.md, docs/MARATON2_ESTADO.md y CONTEXTO al día.
- [x] Decisiones 11 a 17 aplicadas (pypdf y 10 MB, tope de 5 USD, notas en ROADMAP).
- [x] Revisión de Fable de los bloques 3 a 7: 23 hallazgos, arreglados por módulo.

## Pendiente
- Responder docs/MARATON2_PREGUNTAS.md y fusionar 2.0-maraton2; borrar este PLAN.md al fusionar.
- Conectar a Brain, módulo por módulo.

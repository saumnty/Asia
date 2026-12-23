# Changelog de Asia

## v2.1 (22-dic-2026) · todo lo 2.x, detrás del flag `asia_2_x` (apagado por defecto)

Integración en la rama `integracion-2-1` (desde `main` = v2.0): `x2-modo-codigo` (que ya traía 18 ramas 2.x) y `avatar-boxer`.
Sin `asia_2_x: true` en tu `config/settings.json`, Asia se comporta como v2.0.

### Novedades
- **Modo código** (`/codigo`): sesión persistente de Claude Code, local para lo fácil y Claude para lo difícil, diff + «sí» antes de escribir, `/deshacer`, tope de llamadas al día, medidor de contexto con aviso de `/compact`, pruebas sobre una copia sin red.
- **Escritorio y servidor** (`/escritorio`, `/forma`, `/servidor`, `/aprender confirmar`): la casa de Asia, forma del escritorio y emparejado.
- **Conexiones** (`x2-conectar`): `/proveedores` (OpenRouter y otros, con contador), Brave con tope, `/bots` (reuniones y nube con resumen corto), MCP/skills, CLI.
- **Laboratorio** (`/laboratorio`): binario/apk/firmware (Ghidra), `dinamico` (paquete para VM; no ejecuta), `fuente` y estándares, ARTEX (`preparar|apagar|guia|aprobar|revocar`, `auditar`, `revisar`); simulado por defecto.
- **Cifrado** (`/cifra`, `/descifra`, `/llavero`) con formato en `docs/CIFRADO_FORMATO.md`.
- **Claude por `/delegar`** para lo sensible y difícil (tu plan, no la API), con nombre tapado.
- **Maratón 2.x**: `/pulsar` (Ctrl+Espacio), «crea un Excel/Word…» en `data/documentos/`, `/debate`, avisos de `/programar`, descarte de resúmenes con palabras inventadas, guardia de bucles en `/m`.
- **Avatar del boxer**: ficha, diseño (sección 27 de 2x_DISENO.md) y script de Blender; no se ejecuta desde Asia.

### Cambios de configuración por defecto (`config/defaults.json`)
- `web.wikipedia_sin_preguntar`: `true` → `false` (Wikipedia apagada por defecto; decisión de `RED_SIN_SI.md`).
- Añadido `num_gpu: 16` para `huihui_ai/qwen2.5-coder-abliterate:7b`.

### Cambios que se notan aun con `asia_2_x` apagado (revisión Opus 5.5)
- Lo que va a la red pregunta en modo normal; `confidential.check` y el intent con un Ollama externo piden el «sí» por sesión.
- Arrancar un servidor MCP pide «sí».
- El resumen de sesión descarta palabras inventadas; `/deshacer` agrupa por archivo.
- Los modelos «abliterated» quedan reservados al Laboratorio.
- `requirements.txt` añade PyYAML, openpyxl, python-docx y cryptography.

### Higiene
- `.gitignore` cubre subcarpetas de `data/` (bots, brave, claude, escritorio, openrouter, documentos, maestro…) y `p.out`; nunca `data/` entero.
- La sección de avatar de `2x_DISENO.md` pasó de 23 a 27 (el 23 ya era «OpenUltron»).

### Sin hacer / pendiente de tu prueba real
Ver «Pendientes míos» en `docs/CONTEXTO.md`.

## v2.0 (15-dic-2026)
Etiqueta `v2.0` en `ec37d25`: ver `docs/CONTEXTO.md` y `docs/planes/2_0_PLAN.md`.

# Preguntas del maratón 2 (rama 2.0-maraton2, 2026-11-11)

Cada una trae la opción que usé (la más conservadora). Si no respondes, se queda así.

## Decisiones del maratón 1 (ya respondidas o que se quedan)

- **1. Conectar el motor a Brain:** respondiste que no. Todo lo nuevo queda detrás de flags apagados.
- **6. Pruebas de M:** respondiste que corran con timeout, sin red y sin escribir fuera; si no se puede garantizar, que pregunte. Hecho en el bloque 1 (ver la pregunta 11).
- **7. MCP:** respondiste que solo un servidor de lectura de archivos limitado a una carpeta. Se hace en el bloque 2.
- **2, 3, 4, 5, 8, 9 y 10:** se quedan con la opción conservadora del maratón 1. Están copiadas en el reporte.

## Respuestas del usuario (2026-11-11)

- **11:** no confiar. Se queda como está; AppContainer después de 1.0 (en ROADMAP.md).
- **12, 13 y 16:** aceptadas tal como están.
- **14:** configuración en `settings["proveedores_2_0"]` (ejemplo en docs/PROVEEDORES_2_0.md), tope de 5 USD al mes con aviso al 80 %, tarifas en 0. Hecho.
- **15:** nadie llama a `tick` todavía; se conecta en 2.0 con Brain.
- **17:** `pypdf` instalado, PDF real probado, 10 MB solo para docx/xlsx/pptx/pdf, sin embeddings. Hecho.
- **2, 3, 4, 5, 8, 9 y 10 (maratón 1):** aceptadas con la opción conservadora.

Abajo, el texto original de cada una.

## Nuevas

11. **Las pruebas de M no se pueden aislar del todo sin otra capa del sistema: ¿confío en la guardia?**
    La guardia tiene dos capas:
    - **Windows (job object):** un solo proceso, 1 GB de memoria, timeout que mata todo y sin portapapeles.
    - **Python (audit hook):** niega red, procesos, ctypes, winreg, enlaces, bytecode hecho a mano, handles nativos y escribir fuera del sandbox o en `.git`.

    Fable demostró que esto no basta: `_winapi.CreateFile` más `msvcrt` escribían fuera del sandbox sin disparar ningún evento.
    - Las funciones que dejó a la vista ya las cerré.
    - **Sigue abierto:** `_imp.create_builtin` crea un `_winapi` nuevo con esas funciones intactas, y cerrarlo dentro del mismo proceso siempre deja otra puerta.

    Por eso la autoprueba da `ok=False` (con 17 de 18 escapes bloqueados) y M aplica tu decisión 6:
    - **Por defecto pregunta** antes de correr las pruebas, y aun con un sí las corre con la guardia.
    - **Sin nadie presente, no corren.**

    Usé: **no confiar.** Si aceptas el riesgo que queda, `Marathon(trust_guard=True)` o `check_m.py --confiar-aislamiento` las corre sin preguntar, solo si lo único que escapa es ese residuo conocido. Las pruebas de Asia lo activan en conftest.

    Alternativa para garantizarlo de verdad: correr el hijo en un AppContainer de Windows, sin red y con acceso solo al sandbox. No hace falta instalar nada, pero hay que dar permisos de lectura sobre el Python instalado y el `.venv` (un cambio en lo instalado) y es bastante código con ctypes. Queda para cuando lo decidas.

12. **Flag de 2.0:** `asia_2_0`, apagado. No lo agregué a `config/defaults.json`, porque 21 pruebas leen ese archivo: si falta, cuenta como apagado. Se enciende con `"asia_2_0": true` en `config/settings.json`, que no toqué.

13. **El servidor MCP de archivos** sirve por defecto la carpeta de trabajo. Además de lo que excluye la biblioteca, niega `memory/`, `logs/`, `apps.json`, `permisos.json`, `*.jsonl` y los nombres de dispositivo. Leer es libre dentro de la carpeta de trabajo y pregunta fuera de ella.

14. **Capa de proveedores (`providers/capa.py`): tarifas, presupuesto y orden de las cadenas.** Usé lo más conservador:
    - Sin tarifa configurada el costo es 0 y sin presupuesto no hay tope: hasta que pongas tarifas reales (USD por 1M tokens) en la configuración, el control de gastos no corta nada.
    - Sin motor de permisos, ningún externo se usa. Un externo con costo > 0 pregunta siempre; si nadie responde, se salta al siguiente.
    - El corte del 100 % salta a local o falla; el aviso sale desde el 80 %. Los tokens son una estimación (~4 caracteres por token), no los de la factura.
    - Orden por defecto: normal, local primero y luego Gemini; calidad alta, nube primero. Cámbialo en la configuración (`cadenas`, `cadenas_calidad`).
    - Falta decidir dónde vive esa configuración (hoy `settings["proveedores_2_0"]`, que no existe) y el cliente real de OpenRouter, que es solo un esqueleto.

15. **Programación (`core/programacion.py`): quién llama a `tick` y qué acciones se pueden programar.**
    Usé lo más conservador:
    - Nada llama a `tick` todavía (no hay hilo, servicio ni tarea de Windows). Quien lo conecte decide cada cuánto; hasta entonces los programados solo se guardan.
    - Una acción se autoriza dos veces: al crearla (con quien esté presente, así dinero y red se preguntan ahí) y al correr (sin nadie presente, lo que pregunta se niega y queda "necesita tu sí").
    - `/programar` solo crea recordatorios; las acciones se crean desde código con `Programador.crear(..., accion=...)`.
    - Las frases son pocas y exactas; "hoy a las 8" ya pasada no se entiende (no adivina). Sin am/pm.

16. **Delegar (`core/delegar.py`): lo que dejé sin decidir.** Usé lo más conservador:
    - Nada lo conecta a Brain ni a `/comandos`, y el ejecutor real (`ejecutor_real`) no se ha probado con OpenCode ni Claude Code de verdad; las banderas (`opencode run --model`, `OPENCODE_CONFIG`, `claude -p --permission-mode dontAsk --settings`) son lo que dice la documentación que leí, sin ejecutarlas. Verifícalas antes de la primera delegación real.
    - El delegado corre con entorno mínimo y `HOME` falso, así que Claude Code no verá tus credenciales. Cómo darle acceso a su sesión sin pasarle claves queda por decidir.
    - Un proyecto "confidencial" lo marca quien llama con la etiqueta `confidencial`; aún no existe el origen de esa etiqueta en la configuración de proyectos.
    - Delegar a un local también pregunta (es ejecutar), no es libre. Pytest completo del delegado y la fusión siguen siendo manuales: solo se propone `git merge --no-ff`.
    - El worktree se borra al terminar; la rama `asia/delegado-<fecha>` se queda (aunque se rechace) para revisarla. Escribir fuera se detecta por el proyecto original sucio o archivos nuevos junto al worktree, no con un guardia del sistema.

17. **Formatos y Knowledge Manager (`core/formatos.py`, `core/conocimiento.py`): lo que dejé sin decidir.** Usé lo más conservador:
    - **PDF: no disponible.** No hay pypdf, pdfminer ni PyMuPDF en el `.venv`, así que el lector de PDF dice "no disponible" y no indexa. El código para pypdf y PyMuPDF está escrito pero no probado con un PDF real. Si quieres PDF, ¿instalo `pypdf` (pequeño, puro Python)?
    - **Límite de 1 MB para todo**, también para docx/xlsx/pptx/pdf (los documentos suelen pesar más). Subirlo para documentos soportados queda por decidir.
    - **Sin embeddings:** la base usa solo BM25 de SQLite FTS5 (acepta sinónimos solo si están escritos igual; sí ignora acentos y mayúsculas). Los embeddings con `nomic-embed-text` se pueden sumar después sin tocar la base.
    - **Nada lo conecta a Brain ni a `/comandos`:** `manejar("/saber ...", base, settings, ask)` y `BaseConocimiento.contexto()` están listos, pero quien los conecte decide la etiqueta de procedencia (propongo `rag`, constante `ETIQUETA`) y cómo se pasa el motor de permisos.
    - Las carpetas fuera de las de trabajo preguntan al agregarlas (y al reindexar); sin nadie presente se niegan. Sin motor de permisos no se lee nada.

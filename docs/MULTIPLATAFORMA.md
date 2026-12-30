# Asia fuera de Windows (2.x)

Estado al 30-dic-2026. **No se ha probado en Linux de verdad**: aquí no hay uno. Lo que sigue sale de leer el código, de
pruebas con dobles y de una simulación en Windows que cubre solo una parte (abajo se dice cuál).

## La capa

`core/plataforma/` responde una pregunta, `plataforma.es_windows()`, y contiene las llamadas sueltas a Windows
(`windows.py`, que solo se importa en Windows):

| Función | Qué hace en Windows | Fuera de Windows |
|---|---|---|
| `abrir` | `os.startfile`, sin shell | error `SinCapa`: «No pude abrir…» |
| `app_paths` | «App Paths» del registro | lista vacía |
| `notificar` | aviso con PowerShell | `False`; el aviso queda en `/avisos ver` |
| `tabla_arp` | `arp -a` | vacío: no aparece ningún aparato |
| `zona_horaria` | nombre de la zona en el registro | vacío: se dice el desfase, «UTC-06:00» |

Estos módulos le preguntan a la capa y conservan su código de Windows donde estaba (moverlo no aportaba nada):

| Módulo | Parte de Windows | Fuera de Windows |
|---|---|---|
| `core/hide_windows.py`, `core/apps_verificadas.py` | listar y minimizar ventanas | «solo funciona en Windows» |
| `core/window.py` + `core/window_app.py` | ventana oculta en las capturas | se niega a abrirse |
| `core/x2/voz_manos.py` | tecla global y ventana con foco | sin tecla; `en_foco` es siempre no, y el micrófono no se abre |
| `core/ocr.py`, `core/programas.py` | PowerShell y Explorador | no los encuentra: error claro |
| `core/maraton/aislamiento.py` | job object de las pruebas de M | no corre las pruebas de M: `/m` no puede dar un paso por bueno |
| `core/x2/lab/ghidra_real.py` | job object de Ghidra | no lanza Ghidra |
| `core/voice/loopback.py`, `core/model_explorer.py` | audio de la PC, memoria | `soundcard` si está; `/proc/meminfo` |

`core/window_app.py` corre aparte con `-I` y no puede importar la capa: mira `sys.platform` por su cuenta.

**Los permisos no pasan por la capa.** Rutas protegidas, enlaces, sandbox y muerte de procesos siguen mirando `os.name`
donde están. Así ni la capa ni la simulación de las pruebas los aflojan.

## Qué queda atado a Windows y cuánto cuesta portarlo

Estimaciones a ojo, sin haberlo intentado: bajo = una función; medio = un módulo con dependencias del escritorio;
alto = rediseño.

| Parte | Con qué se haría en Linux | Coste |
|---|---|---|
| Avisos | `notify-send` | bajo |
| Tabla ARP | leer `/proc/net/arp` | bajo |
| Abrir apps | archivos `.desktop`; `config/apps.json` trae nombres de Windows | medio |
| OCR | tesseract (instalar) | medio |
| Scripts `.ps1` de `scripts/` | reescribirlos en `.sh` o Python | medio |
| Tecla global | X11 posible; Wayland no deja leer teclas globales | medio o alto |
| Ventanas: listar y minimizar | X11 posible; Wayland, según el escritorio | alto |
| Ventana oculta en capturas | no conozco un equivalente general | alto |
| Aislamiento de M y Ghidra | cgroups y namespaces, o contenedor | alto |
| Laboratorio ARTEX y Camelot | carpetas fijas en `C:/lab`; fuera de ahí se niega | medio |
| Gemini CLI con `.js` | exige `node.exe`: en Linux se niega | bajo |

## Diferencias de seguridad que hay que cerrar antes de usarla en Linux

- **Lector de PDF**: en Windows tiene tope de memoria; en Linux solo tope de tiempo. Ya era así. Falta `RLIMIT_AS`.
- **Procesos que se escapan**: en Linux se mata el grupo; uno que abra su propia sesión (`setsid`) sobrevive.
- **Discos que ignoran mayúsculas** (NTFS montado, macOS): el motor ya compara en minúsculas los archivos protegidos por
  su nombre. `escritura_protegida` y `lectura_protegida` reconocen el archivo si existe; si aún no existe, no.
- **Enlaces duros** (ya cierra): sin la consulta de Windows se recorren las carpetas de trabajo; si falta algún nombre, el
  archivo se trata como protegido y no se toca. Un gestor que instale con enlaces duros (uv) puede toparse con esto.

## Correr las pruebas

En Linux (sin probar), con las dependencias de `requirements-dev.txt`:

    python -m pytest

Simulado, en Windows:

    $env:ASIA_SIN_CAPA_WINDOWS = "1"; .venv\Scripts\python.exe -m pytest; Remove-Item Env:ASIA_SIN_CAPA_WINDOWS

La variable solo la leen las pruebas (`test/conftest.py`, `test/sin_capa.py`); a Asia de verdad no le cambia nada.

- `@pytest.mark.capa_windows`: usa Windows de verdad (ventanas, PowerShell, job object). Se salta en Linux y en simulado.
- `skipif(os.name != "nt")`: depende de las rutas o los procesos de Windows. Se salta solo en Linux.
- Fixture `como_windows`: prueba con dobles un camino de Windows en cualquier sistema.
- Fixture `unir`: una carpeta enlazada; unión en Windows, enlace simbólico en los demás.

### Qué hace la simulación

La capa dice que no hay Windows; el código de Asia y las pruebas no pueden importar `msvcrt`, `winreg`, `winsound` ni
pywin32; `ctypes` no trae `windll`; `os.startfile` no existe; lanzar PowerShell, Explorer, `arp`, `reg`, `schtasks` o
`netsh` falla.

### Qué NO cubre

- Rutas con `\`, letras de unidad, mayúsculas y minúsculas, nombres reservados.
- Codificación por defecto, saltos de línea, permisos de archivo y bit de ejecución.
- Señales, grupos de procesos y todo lo que mira `os.name`: ahí se corre la rama de Windows.
- `core/maraton/aislamiento.py` y `core/permissions/enlaces.py` conservan `ctypes`: su rama de Linux no se ejecuta.
- Las bibliotecas siguen viendo Windows, y los procesos hijos que no sean pytest no están simulados.

Que la suite pase en simulado dice que Asia no se cae sin la capa. No dice que pase en Linux: en la primera corrida real
hay que esperar fallos, sobre todo en pruebas que escriben rutas de Windows.

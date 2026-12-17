# Resumen S+ (Laboratorio estático) · 16-dic-2026

Rama `splus` desde `2x-maraton`. Sin push. `config/settings.json`, `config/apps.json` y `memory/*.json` sin tocar. **No se instaló ni
descargó nada.** Todo detrás de `asia_2_x`. Anterior: `RESUMEN_NOCHE_2026-12-15.md`. Lo que te toca: `FALTA_SANTIAGO.md`.

## Hecho (real, con pruebas)
| Punto | Qué | Dónde |
|---|---|---|
| 0 | Pruebas del 16-dic, decisiones (a) y (b) anotadas (b solo anotado) | CONTEXTO, HOJA_DE_RUTA, 2x_DISENO |
| 1 | `/laboratorio binario <ruta>`: PE propio (cabeceras, secciones, entropía, imports/exports, imphash, cadenas, firma presente-no-verificada, overlay, empaquetado probable, PyInstaller, .NET) y ELF | `core/x2/lab/pe.py`, `elf.py` |
| 2 | `/laboratorio apk`: zip + AndroidManifest binario (permisos, exportados, depurable) + .dex | `apk.py` |
| 3 | `/laboratorio firmware`: firmas tipo binwalk + entropía por bloques; **no extrae nada** | `firmware.py` |
| 4 | Informe en `docs/laboratorio/` (ignorado por git) con riesgos y «lo que NO se pudo ver»; lo leído es dato; lectura fuera de carpeta pide sí | `informe.py`, `comando.py` |
| 6 | Extra: `/laboratorio comparar A B` | `extras.py` |

## Simulado
`/laboratorio adaptadores | adaptador ghidra|frida|artex` (`adaptadores.py`): por el motor (Ghidra/Frida «ejecutar», ARTEX «red»+«ejecutar»,
pregunta cada vez, nunca en local ni sin nadie presente), objetivos en `data/laboratorio/objetivos.json`, aislamiento declarado por el
runner, sin código AGPL. Frida queda **apagado** (ejecuta el objetivo). Sin runner real no se lanza nada.

## Pruebas
| | Resultado |
|---|---|
| `pytest` completo (sin flag) | 8262 pasan, 2 saltadas, salida 0 |
| `pytest --asia-2-x` (`ollama ps` vacío antes) | 8262 pasan, 2 saltadas, salida 0 |
| Pruebas nuevas de S+ | ~100 (`test/test_lab_*.py`) |

Caso real: `.venv\Scripts\python.exe` (PE de este equipo) se analiza sin error. **No existe un Asia empaquetada real** (PyInstaller no está
instalado): se probó con un PE sintético con cookie de PyInstaller.

## Revisión de seguridad (Opus 5.5, solo lectura)
Corregido: DoS por entropía (ELF/PE con secciones solapadas; ahora en C y con presupuesto), zips cifrados/corruptos, PE parcial que rompía el
informe, Markdown/HTML ajeno en el informe (se escapa `[ ] < >`; hallazgos también pasan el filtro de órdenes), IPv6 público como «propio»
(lista blanca + tope /120), ARTEX con motor sin `attended` (ahora falla cerrado), cadenas sin tope de memoria. Confirmado: nada ejecuta lo
analizado, nombres de informe seguros, objetivos sin evasión por URL/IP rara, nonce por llamada.
Pendiente menor (anotado): TOCTOU entre motor y lector; el runner real debe sacar el aislamiento de `docker inspect` y copiar a Ghidra con
nombre neutro (`.bat`).

## Decisiones tomadas
- No instalé nada: los parsers son propios (pefile/androguard sobran), Ghidra/Frida/ARTEX son simulados por tu punto 5, Frida contradice «solo estático», y el JDK de tu PC es 24 (Ghidra 12.2 pide 25, según fuentes de terceros por confirmar).
- Firmware no extrae ni a temporal: más seguro y basta para firmas.
- **Cambio de permisos:** el motor topaba las lecturas en 1 MB, así que el Laboratorio no podía leer un binario real; subí a 128 MB solo para la herramienta `laboratorio` y solo leer (`engine.py`, con prueba). Pide sí fuera de tus carpetas.
- `data/laboratorio/` a `.gitignore` (objetivos.json nombra hosts).
- Puntos extra: ELF, imphash, indicadores (URL/IP/registro), comparar.

## Instalaciones que necesitan tu sí (detalle y comandos en FALTA_SANTIAGO.md)
1. **WSL2 + Docker Desktop** (administrador, lo haces tú): `wsl --update`, `wsl --set-default-version 2`, `wsl --install -d Ubuntu-24.04`, `winget install -e --id Docker.DockerDesktop`. Hoy WSL 1 no es compatible y no hay distros.
2. **ARTEX** (`BaaRai/ARTEX`, AGPL-3.0, solo servicio aparte): imagen, tamaño y hash por verificar; después medir RAM con modelo, uno a la vez.
3. **Ghidra + JDK 25** (~0,7 GB, sin admin), versión y licencia (Apache-2.0) por confirmar en GitHub oficial.
4. **Modelo local sin censura** (~4,5 GB): elige `huihui_ai/qwen2.5-coder-abliterate:7b` o `Josiefied-Qwen2.5-7B-Instruct-abliterated-v2`; verifica su licencia.
5. Frida: no se instala salvo que levantes la política de solo estático.

Modelos por parte: Sonnet 5.5 implementó, probó y documentó; Opus 5.5 hizo la revisión de seguridad. Sugiero `/compact` antes del siguiente prompt.

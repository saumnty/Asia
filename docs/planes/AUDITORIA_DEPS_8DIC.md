# Auditoría de dependencias · 8-dic-2026

`pip-audit` 2.10.1 sobre todo `C:\Asia\.venv` (223 paquetes; `asia`, el local, no se audita), con red a pypi.org.
**22 paquetes con avisos, 172 avisos.** No se actualizó nada.

Que un paquete tenga un aviso no significa que Asia use la parte afectada; la última columna es mi lectura rápida, no una prueba.

| Paquete | Instalado | Avisos | Versiones con arreglo | En requirements | Lo pide | ¿Afecta a Asia? |
|---|---|---|---|---|---|---|
| aiohttp | 3.13.5 | 31 | 3.14.0, 3.14.1, 3.14.2, 3.14.3, 3.14.4 | — | edge-tts, kubernetes | No vi que Asia la use directamente. |
| anyio | 4.13.0 | 2 | 4.14.2 | — | google-genai, httpx, httpx2, mcp, sse-starlette, starlette, watchfiles | Indirecto (google-genai, mcp). |
| certifi | 2026.5.20 | 1 | 2026.10.18 | requirements.txt | edge-tts, httpcore, httpx, kubernetes, requests | Sí (TLS de /aprender y web). Prioridad: actualizar. |
| chromadb | 1.5.9 | 4 | sin arreglo publicado | requirements.txt | asia | Los avisos son del servidor HTTP; Asia usa PersistentClient local, sin servidor. |
| cryptography | 48.0.0 | 4 | 48.0.1, 49.0.0, 50.0.0 | — | google-auth | Indirecto (google-auth). |
| dnspython | 2.8.0 | 2 | 2.9.0, 2.9.2 | — | eventlet | No vi que Asia la use directamente. |
| filelock | 3.29.1 | 36 | 4.0.9, 4.2.1, 4.2.12, 4.3.0 | — | huggingface_hub, torch | No vi que Asia la use directamente. |
| fsspec | 2026.4.0 | 1 | 2026.6.0 | — | huggingface_hub, torch | No vi que Asia la use directamente. |
| httplib2 | 0.31.2 | 1 | 0.32.0 | — | google-api-python-client, google-auth-httplib2 | Indirecto (cliente de Google). |
| multidict | 6.7.1 | 1 | 6.9.1 | — | aiohttp, yarl | No vi que Asia la use directamente. |
| oauthlib | 3.3.1 | 2 | 4.0.0, 4.0.1 | — | requests-oauthlib | No vi que Asia la use directamente. |
| opentelemetry-api | 1.42.1 | 2 | 1.45.1, 1.45.2 | — | chromadb, mcp, opentelemetry-exporter-otlp-proto-grpc, opentelemetry-sdk, opentelemetry-semantic-conventions | No vi que Asia la use directamente. |
| pillow | 12.2.0 | 55 | 12.3.0, 13.0.0 | — | MouseInfo, PyScreeze, python-pptx | Poco: llega por python-pptx y pyautogui. No abras imágenes o fuentes de terceros con ella. |
| pip | 24.0 | 6 | 25.3, 26.0, 26.1, 26.1.2, 26.2, 26.2.0 | — | pip_api | Solo al instalar paquetes. |
| pyasn1 | 0.6.3 | 7 | 0.6.4, 0.6.5 | — | pyasn1_modules | Indirecto (google-auth). |
| pydantic-settings | 2.14.1 | 1 | 2.14.2 | — | chromadb | No vi que Asia la use directamente. |
| sentence-transformers | 5.5.1 | 1 | 5.6.0 | — | — | No vi que Asia la use directamente. |
| setuptools | 81.0.0 | 2 | 83.0.0, 84.1.0 | — | torch, win10toast | Solo al construir o instalar. |
| soupsieve | 2.8.3 | 8 | 2.10.0, 2.8.4, 2.9.0, 3.0.2, 4.0.0 | — | beautifulsoup4 | Selectores CSS hostiles; Asia escribe los suyos (sin verificar cada uso). |
| torch | 2.12.0 | 1 | 2.13.0 | — | sentence-transformers | No vi que Asia la use directamente. |
| urllib3 | 2.7.0 | 3 | 2.8.0 | — | kubernetes, requests, spotipy | Sí, indirecto (requests: Ollama). Avisos de streaming y proxy TLS. |
| werkzeug | 3.1.8 | 1 | 3.1.9 | — | Flask, Flask-SocketIO | No vi que Asia la use directamente. |

## Recomendación
1. Con tu «sí»: `certifi`, `urllib3`, `pip` y `soupsieve` (cambios pequeños), un commit y pytest completo.
2. Aparte, y midiendo antes y después: `pillow`, `cryptography`, `pyasn1`, `anyio`, `httplib2`.
3. Revisar si sobran `edge-tts`, `aiohttp`, `spotipy`, `Flask`, `kubernetes`, `torch` y `sentence-transformers`: no están en requirements*.txt (sin comprobar quién los instaló). Desinstalar quita más avisos que actualizar. *(Superado por «A6», al final.)*
4. `chromadb`: sin versión corregida publicada; no lo levantes como servidor.

Repetir: `.venv\Scripts\pip-audit.exe`

## Actualización (con tu «sí», después de la auditoría)

`pip-audit`: de 22 paquetes con avisos a **3 (9 avisos)**. pytest completo sin flag y con `--asia-2-0`: 6935 passed,
2 skipped, rc=0 los dos. No se repitieron los `check_*` con modelo real ni se probó voz o micrófono tras actualizar.

| Tanda | Actualizados | Pruebas dirigidas |
|---|---|---|
| 1 | certifi 2026.10.18, urllib3 2.8.0, soupsieve 2.10.0, pip 26.2 | 528 pasan |
| 2 | pillow 13.0.0, cryptography 50.0.0, pyasn1 0.6.5, anyio 4.14.2, httplib2 0.32.0 | 3063 pasan, 2 saltadas |
| 3 | aiohttp 3.14.4, multidict 6.9.1, dnspython 2.9.2 (y yarl 1.25.1) | 542 pasan |
| 4 | filelock 4.3.0, fsspec 2026.6.0, oauthlib 4.0.1, pydantic-settings 2.14.2, werkzeug 3.1.9 | 1121 pasan |
| 5 | sentence-transformers 5.6.0; opentelemetry-api, -sdk y exportadores 1.45.2 (semantic-conventions 0.66b2; entra `opentelemetry-exporter-otlp-common`) | 2393 pasan, 2 saltadas |
| 6 | soupsieve 4.0.0 (2.10.0 dejaba 3 avisos) | 1595 pasan, 2 saltadas |

| Sin actualizar | Por qué |
|---|---|
| chromadb 1.5.9 | No hay versión corregida. Los avisos son del servidor HTTP; Asia usa el cliente local |
| setuptools 81.0.0 | `torch` 2.12.0 exige `setuptools<82`. Solo afecta al construir o instalar paquetes |
| torch 2.12.0 | 1 aviso; arreglarlo es bajar otro torch (~127 MB) y no vi que Asia lo use directamente |

- Solo `certifi` está fijado en `requirements*.txt` (actualizado). El resto son dependencias indirectas: una instalación
  nueva tomará lo que resuelva pip.
- `pip check` ya fallaba antes y sigue igual: `gtts` pide `click<8.2` y hay 8.5.0.
- No se desinstaló nada (A6 sigue abierta).

## A6 · Instalado y fuera de `requirements*.txt` (solo lectura; no se desinstaló nada)

224 paquetes instalados; 155 salen de `requirements*.txt` y sus dependencias; **69 quedan fuera**.
Método: metadatos del `.venv` y búsqueda de `import` en los `.py` y `.ipynb` que git sigue.

### Los usa Asia y faltan en `requirements` (no quitar)

| Paquete | Quién lo importa | Sin él |
|---|---|---|
| pypdf 7.0.1 | `core/pdf_lector.py:16` (lo elige `core/formatos.py:600`) | No se leen PDF (salvo con PyMuPDF) |
| pillow 13.0.0 | `core/ocr.py:53`, `test/test_ocr.py:5` | `/pegar` no lee el portapapeles |
| psutil 7.2.2 | `core/model_explorer.py:87` y `:123`, `test/manual/check_obscura_proxy.py:21` | Opcional: hay alternativa (F5) |

`asia` es el propio proyecto.

### `torch`, `sentence-transformers`, `chromadb`, `setuptools`

| Paquete | Quién lo importa en el repo | Si se quita | Coste |
|---|---|---|---|
| torch 2.12.0 | Solo `test/manual/colab/entrenar_voz_propia.ipynb:157` (corre en Colab, no aquí) | Se rompe `sentence-transformers`. `piper.train` y `openwakeword.train` (entrenar en local) dejarían de funcionar | Libera 526 MB. Volver: descargar unos 127 MB |
| sentence-transformers 5.6.0 | Nadie (los embeddings son `nomic-embed-text` por Ollama) | Nada de Asia. Nadie más lo pide | Con torch, `transformers`, `sympy`, `mpmath`, `networkx`, `safetensors` y `regex`: unos 730 MB |
| chromadb 1.5.9 | **Sí está en `requirements.txt`**. `core/rag/vector_store.py:47` y `:155`, `test/test_rag_hybrid.py:3`, `test/manual/check_rag.py:407` | Se rompen la biblioteca, `/buscar` e indexar (`indexer.py`, `retriever.py`) | No quitar. Sustituirlo es reescribir `vector_store.py` (172 líneas) y reindexar |
| setuptools 81.0.0 | Nadie en el repo. `pyproject.toml:2` lo pide para construir; `win10toast` importa `pkg_resources` | Se rompe `win10toast` (que nadie usa). `pip install -e .` tendría que obtenerlo otra vez (sin probar) | 8 MB. No merece la pena. Sin torch ni `win10toast` se podría **actualizar** y cerrar sus avisos |

Comprobado sin desinstalar: con `torch`, `sentence_transformers`, `transformers`, `sympy`, `networkx`, `pkg_resources`
y `setuptools` bloqueados con módulos falsos en `PYTHONPATH`, importan `launcher`, `chromadb`, voz y RAG, y pasan
768 pruebas (`test_rag_*`, `test_voice_*`, `test_wake`, `test_ocr`, `test_entry_point`, `test_lazy_imports`). No se
probó con micrófono, modelo real ni reinstalación.

### El resto: nadie lo importa en el repo

| Grupo | Paquetes | MB aprox. |
|---|---|---|
| Interfaz Qt | PyQt6, PyQt6-WebEngine, PyQt6-sip y sus dos `-Qt6` | 578 |
| IA (cuelgan de torch) | sentence-transformers, torch, transformers, sympy, mpmath, networkx, safetensors, regex | 727 |
| Visión y navegador | opencv-python, playwright, greenlet, pyee, mss | 228 |
| Google | google-api-python-client, google-api-core, google-auth-httplib2, google-auth-oauthlib, httplib2, uritemplate, proto-plus | 102 |
| Web y servidor | Flask, Flask-SocketIO, eventlet, werkzeug, jinja2, MarkupSafe, itsdangerous, blinker, python-socketio, python-engineio, simple-websocket, wsproto, bidict, dnspython | 11 |
| Control del escritorio | pyautogui, MouseInfo, PyScreeze, PyGetWindow, PyMsgBox, PyRect, pytweening, pyperclip, pywinauto, pycaw, comtypes, send2trash, win10toast, pypiwin32, openrgb-python | 7 |
| Otros | duckduckgo-search, primp, edge-tts, tabulate, gTTS, spotipy, redis, python-pptx, XlsxWriter, youtube-transcript-api | 23 |

- `google-api-core` y compañía no son `google-genai` (el que usa `providers/gemini_provider.py:8`).
- `aiohttp` y `kubernetes`, citados antes, **sí** cuelgan de `requirements*.txt` (kubernetes, de `chromadb`): no se quitan sueltos.
- Límite: no se buscó en proyectos de fuera de este repo que usen el mismo `.venv` (en `C:\AsiaVoz` no hay `.py` que importen torch).

**Recomendación A6:** desinstalar solo `sentence-transformers` y `torch` con sus huérfanos si no vas a entrenar en local,
y añadir `pypdf` y `pillow` a `requirements.txt`. `chromadb` y `setuptools` se quedan.

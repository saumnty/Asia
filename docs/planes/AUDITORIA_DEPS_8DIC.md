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
3. Revisar si sobran `edge-tts`, `aiohttp`, `spotipy`, `Flask`, `kubernetes`, `torch` y `sentence-transformers`: no están en requirements*.txt (sin comprobar quién los instaló). Desinstalar quita más avisos que actualizar.
4. `chromadb`: sin versión corregida publicada; no lo levantes como servidor.

Repetir: `.venv\Scripts\pip-audit.exe`

# Resumen del maratón 2.x del 15-dic-2026

Rama `2x-maraton`, trabajada directo en `C:\Asia`. Sin push ni etiquetas. `config/settings.json`, `config/apps.json`
y `memory/*.json` sin tocar. Nada instalado. Red solo a Ollama local (loopback). Todo lo nuevo va detrás de `asia_2_x`.
El anterior: `RESUMEN_NOCHE_2026-12-14.md`. Lo que debes hacer tú: `FALTA_SANTIAGO.md`.

## Commits (sobre 3b44eab)

| Commit | Qué |
|---|---|
| `fe00e14` | merge de `main` (4 bloques de docs, ambos lados) |
| `761a091` | ASIA 2.0 ✅ en hoja de ruta y CONTEXTO |
| `e0ab510` | merge de `secretos-ou` (`d89d0bd`, `f1b27b5`, `4e5f72d`, `a067647`) |
| `0fcfeb2` | nivel 2 de proveedores en Brain; tu nombre se manda como «el usuario» |
| `b16d148` | guardia de bucles en `/m` |
| `a7c41b6` | criterios del debate: seguridad, costo, simplicidad, reversibilidad |
| `88834b0` | pulsar-y-hablar con Ctrl+Espacio |
| `1e369da` | dispositivos reales, solo lectura (`arp -a`; mDNS solo con zeroconf) |
| `ddd43cc` | recordatorios de punta a punta con reloj simulado |
| `c5737e3` | escritores XLSX y DOCX (faltan las librerías) |
| `28f52a0` | texto en vivo enganchado al launcher |
| `487c75c` | Duet con SearXNG simulado por HTTP |
| `8bf7551` | `/imagen ruido` |
| `5b8b968` | arreglos de la revisión Opus (nombre, arp, mDNS, bucles, confirmación) |
| `a7bbb9b` | hoja de ruta del maratón |
| `a62bf47` | arreglos de la 2.ª revisión Opus de secretos |
| `45456af` | opción `--asia-2-x` |
| `3fbe990` | no re-tapar `REDACTED` de gitleaks; requisitos opcionales |
| `e79f15d` | pruebas «sin el flag» apagan también `asia_2_x` |

## Pytest completo

| Pasada | Resultado |
|---|---|
| 1.ª (sin flag, `--asia-2-0`, `--asia-2-x`) | rc=1: 12 / 12 / 31 fallos; causas abajo |
| Final, sin flag, sobre `e79f15d` | **8063 pasan, 5 saltadas, rc=0** (37 min) |
| `--asia-2-0` y `--asia-2-x` tras los arreglos | solo se repitieron los archivos que fallaban (113 pasan en los tres modos); **no** se repitió el suite entero |

Causas de la 1.ª pasada: regresión mía (el arreglo de «contraseña en JSON» rompía el JSON de gitleaks, 10 pruebas),
requisitos opcionales sin declarar (1) y pruebas «sin el flag» que dejaban `asia_2_x` encendido (19, solo `--asia-2-x`).

## Híbrido con nomic-embed-text (ya instalado)

| | primero | en los 5 | MRR |
|---|---|---|---|
| BM25 | 4/14 | 5/14 | 0,321 |
| híbrido | 4/14 | 7/14 | 0,354 |

## Modelos

Sonnet 5.5 implementó, probó y escribió docs. Opus 5.5 hizo dos revisiones de seguridad (puntos 1, 4 y 5 con bucles;
y el filtro de secretos). Haiku no se usó.

## Decisiones tomadas

- Trabajar en `C:\Asia` sin worktree (indicación tuya). Pruebas largas en un worktree desacoplado `C:\Asia-run` (retirado).
- Merges con conflicto de docs: conservé ambos lados.
- Nivel 3 de proveedores sigue por `/delegar`; los niveles 1 y 2 son automáticos.
- Sin zeroconf: dispositivos solo con ARP. Sin openpyxl/python-docx: los escritores avisan qué falta.
- «password is required» se tapa: falso positivo aceptado por el lado seguro.
- `aprendizaje.activo` sigue apagado (tu decisión).

## No hecho o con límites

- Pytest completo con `--asia-2-0` y `--asia-2-x` sin repetir tras los arreglos.
- «Asia delante» no compara el PID de la ventana; el hash de bitácora del chat general es previo al tapado.
- Filtro de secretos: códigos con nbsp o «Código:», tarjetas con puntos, falsos positivos como `#define PIN 1234`,
  `name`/`tool_calls` sin filtrar en `redact_messages`.
- Punto 11: solo `/imagen ruido` y el cuaderno parcial.

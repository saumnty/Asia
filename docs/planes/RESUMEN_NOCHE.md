# Resumen de la noche (28-dic, rama `x2-puntos`, desde `lote-b1`)

Sin push. `main`, `config/settings.json` y `defaults.json` sin tocar. Nada instalado ni descargado; nada salió a la red. Todo tras `asia_2_x` y simulado. `core/x2/escritorio_web` y `core/x2/servidor.py` sin tocar.

## Qué se hizo
| # | Punto | Comando o módulo | Simulado |
|---|---|---|---|
| 1 | T Cloudflare | `cloudflare_red.py`, `cloudflare_access.py` | sin puertos, llaves de prueba, transporte falso |
| 2 | P control de la PC por MCP | `/pc`, `mcp_pc.py` | archivos y terminal; sin cliente real |
| 3 | Q Bolsa | `/bolsa` | datos inventados |
| 4 | Autoinstalación de MCP | `/catalogo` | instalador falso; huellas de relleno |
| 5 | CLI-Anything | `/cli generar · informe · registrar · ejecutar` | la app no se llama |
| 6 | Skills externas | `/skills usar` | modelo falso; plano sin ezdxf |
| 7 | X1 escritorio aislado | `/aislado`, `ESCRITORIO_AISLADO.md` | sin Docker |
| 8 | O3 y O4 | `/equipos` | agentes en memoria |
| 9 | V visión | `/imagen … texto · describir` | modelo falso u OCR |
| 10 | Bots y J4 | `/bots credenciales · revocar · permitir`, `/fondo` | sin micrófono |

## Revisión de Opus (14 hallazgos, todos corregidos, con prueba en `test/test_x2_revision.py` salvo 7 y 13)
| Grado | Qué pasaba | Ahora |
|---|---|---|
| Alta | El texto de una imagen o de algo cifrado podía salir en un turno posterior | la respuesta hereda la etiqueta |
| Alta | Un «sí siempre» en `/pc escribir` dejaba escribir a un cliente MCP sin nadie presente | pregunta cada vez |
| Alta | `/pc leer` entregaba archivos cifrados o descifrados con Asia | se niegan y no se listan |
| Media | El veto de `/cli` se saltaba con `cmd.exe\.` | se veta la ruta real y solo `.exe` |
| Media | `/cli` preguntaba sin mostrar los argumentos | orden final entera |
| Media | `/catalogo auditar` instalaba lo que cambiara durante la pregunta | copia exacta de lo auditado |
| Media | Un proxy del entorno podía recibir las imágenes | cliente sin proxys |
| Media | Un mensaje MCP mal formado tumbaba el servidor | responde error |
| Media | Las órdenes de `/equipos` no caducaban | 2 minutos; `/equipos resultados` |
| Baja | Bloqueo global en `/equipos`; `/bots permitir` mentía con el estado roto; rutas con espacios; recorte sin aviso en skills; escritorio real sin contraseña de VNC | corregidos |

## Decisiones tomadas
- Base `lote-b1` (contiene `main` y `laboratorio-revisar`), en una copia aparte: `C:\asia-x2`. Tu carpeta `c:\Asia` no se tocó.
- `/cli registrar` en vez de «instalar» (`/cli instalar` ya respondía otra cosa).
- Con un cliente MCP externo no hay quien conteste: escribir y ejecutar se niegan.
- La autoinstalación nueva (recordar el «sí» a oficiales) prevalece sobre la política MCP anterior.
- El piloto de planos usa el dibujador de Asia; el script de la skill no corre sin sandbox.
- Lo de imágenes y cifrado sigue local en el resto de la conversación. **Lo emocional no lo cambié** (mismo hueco, desde antes): volvería local toda la charla tras un solo mensaje. Dímelo si lo quieres así.

## Límites conocidos
- Delegar o el modo código pueden leer imágenes dentro de un repo que se le entregue a Claude Code.
- `servidor.py` necesita las rutas `/agente/…` para `/equipos` real.
- F2 no aísla el sistema.

## Necesita tu «sí»
| Para | Qué |
|---|---|
| Cloudflare | cuenta y dominio, instalar `cloudflared`, túnel con Access, bajar las llaves (JWKS), transporte real, abrir el puerto |
| `/pc` | carpetas y programas permitidos; probar con un cliente MCP real |
| `/bolsa` | proveedor de datos, su clave y tope |
| `/catalogo` | instalador real y huellas verificadas contra la red |
| `/cli` | apps reales con `simulado: false` |
| Skills | usar un modelo local (`skills_2x.modelo`) |
| X1 | WSL2 (administrador), Docker, imágenes; resolver la contraseña de VNC |
| `/equipos` | agentes reales en tus equipos y red local |
| Visión | descargar un modelo (antes te digo cuál y cuánto pesa) |
| Bots | cuentas y credenciales reales |
| `/fondo` | bucle con micrófono |

## Pruebas
Suite completa en 8 partes, en la copia `C:\asia-x2-pruebas`.

| Corrida | Pasan | Fallan | Saltadas | Errores |
|---|---|---|---|---|
| Base `431d12f`, sin bandera | 10032 | 0 | 3 | 1 |
| Base, `--asia-2-0` | 10032 | 0 | 3 | 9 |
| HEAD `8b35399`, sin bandera | 10246 | 0 | 3 | 9 |
| HEAD, `--asia-2-0` | 10246 | 0 | 3 | 9 |

- Los errores son todos de `test/test_rag_public.py` y no son de estos cambios: aparecen cuando existe `memory/memory.json` (comprobado: sin él pasan las 32). `conftest` bloquea el acceso, así que no se toca nada real. En `c:\Asia` ese archivo existe: es de esperar que los veas. Sin corregir.
- Por punto, en ambos modos: los puntos 1 a 5 no fallan; del 6 al 10 falla la referencia de 2.x (texto nuevo de `/skills usar`), y en 9 y 10 además la matriz de permisos (no cubría `imagen`). Ambos corregidos en `675191b` y `8b35399`; el historial no se reescribió.

## Modelos
Sonnet 5.6: implementación, pruebas, arreglos y documentos. Opus (subagente, solo lectura): revisión.

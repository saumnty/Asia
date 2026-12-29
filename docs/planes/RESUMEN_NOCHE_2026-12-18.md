# Resumen de la noche (18-dic, rama `laboratorio-plus`, desde `cifrado`)

Sin push. `config/settings.json` sin tocar. Nada instalado ni descargado. Todo tras `asia_2_x`, simulado.

## Qué se hizo (un commit por punto, con su prueba)
| # | Punto | Resultado |
|---|---|---|
| 1 | Laboratorio / ingeniería inversa | `/laboratorio dinamico <ruta>` **prepara** un paquete (copia con nombre neutro + manifiesto) y no ejecuta nada; `scripts/x2/lab/frida_en_vm.ps1` (solo VM/emulador sin red), `frida_trace_*.js` (solo observan), `instalar_re.ps1` (simulacro por defecto). 2x_DISENO §24 |
| 2 | Modelo sin censura | reservado **por código** a `/laboratorio explicar`: `providers/reservados.py` + guardia en `unload_others`, `warm()` y embedder; prueba de que ningún otro módulo lo nombra. §25 |
| 3 | Shannon | mirror verificado (`ccd96a2`, AGPL-3.0); la nota cubre requisitos, licencia y convivencia; prueba de que nada suyo entra en el repo |
| 4 | Cloudflare | `core/x2/cloudflare.py` simulado (entrada remota firmada, avisos, webhooks recogidos, AI Gateway con topes por función, Workers AI de respaldo, MCP solo lectura; el modo local lo corta todo) + `scripts/x2/cloudflare/`. §26 |
| 5 | Revisión y pruebas | Opus 5.5: 0 altas, 5 medias, 9 bajas; arregladas (abajo) |

## Revisión de seguridad (Opus 5.5, solo lectura)
Medias arregladas: «sin red» de la VM (IPv6, adaptadores solo-anfitrión), un único emulador con `adb -s`/`frida -D`, guardia del modelo reservado en `warm()` y en el embedder, worker con ruta firmada + nonce en KV + ventana de 60 s, prueba de Shannon que fallaba con su propio archivo. Bajas arregladas: `ts` NaN, dominio vacío, topes infinitos, costo no informado, avisos sin etiquetas, `query` fuera de lectura, huella del archivo al preparar, hash de la copia de trabajo, tope del log, nombre del modelo por base.
Sin arreglar (diseño pendiente): la cola del Worker no guarda cuerpo/firma original (la respuesta de `/recoger` va firmada; el cliente que la verifique no existe aún).

## pytest completo (`ollama ps` vacío antes)
| Corrida | Resultado |
|---|---|
| con `--asia-2-x` | 8896 passed, 2 skipped, rc=0 (43 min) |
| sin la bandera | 8896 passed, 2 skipped, rc=0 (45 min) |

## Partes y modelos
| Parte | Modelo |
|---|---|
| Diseño, implementación, pruebas, arreglos, docs | Sonnet 5.5 |
| Revisión de seguridad | Opus 5.5 (subagente, solo lectura) |

## Decisiones tomadas
- Lo dinámico no corre en la PC: Asia solo prepara el paquete (un Job Object no aísla archivos ni red).
- Frida y `cloudflared` no se instalan desde Asia; scripts en simulacro por defecto que piden `SI`.
- Un texto con una clave dentro cuenta como «reservado» y no sale a AI Gateway (más estricto que solo redactar).
- El modelo reservado se protege en `unload_others` (toda carga pasa por ahí), no solo en el redactor.
- ARTEX sigue solo en papel (§3); no se tocó.

## Para Santiago
- Tus «sí» están en `FALTA_SANTIAGO.md` («Laboratorio+»): Frida en una VM, VM/emulador, objetivos, modelo definitivo y su medición, Cloudflare (cuenta, `cloudflared`, túnel, Access, acciones, tope de AI Gateway).
- Cloudflare **no funciona de punta a punta**: falta el servidor HTTP de la entrada, el JWT de Access real y los clientes.
- Sugerencia: `/compact` antes del siguiente prompt.

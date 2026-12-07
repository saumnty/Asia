# C · Obscura: descarga y prueba del proxy en local · 8-dic-2026

**Veredicto: sigue SIN CONECTAR.** El proxy aguantó todo lo que pude observar, pero no puedo demostrarlo del todo y el
adaptador que había no vale para este binario.

## Qué se probó
`h4ckf0r0day/obscura` v0.2.8, `x86_64-windows-no-render` (sin la variante stealth), solo en modo `fetch` y solo contra
servidores en 127.0.0.1. Repetir: `.venv\Scripts\python.exe test\manual\check_obscura_proxy.py`.

La página de prueba intenta salir por imagen, CSS, iframe, fetch, localhost, XHR, WebSocket, beacon, EventSource,
Worker, `import()`, WebRTC (STUN) y POST.

| Caso | Leyó el texto | Canarios (solo se alcanzan saltándose el proxy) | Conexiones del proceso |
|---|---|---|---|
| Control: sin proxy, red local permitida | sí | **7 peticiones** (la prueba detecta lo que debe) | directas |
| Con el proxy de Asia y `--obey-robots` | sí | 0 | solo al proxy |
| Con proxy y además `--allow-private-network` | sí | 0 | solo al proxy |
| Solo `HTTP_PROXY` en el entorno (sin `--proxy`) | sí | 0 | solo al proxy |

El proxy negó direcciones privadas, puertos raros y el POST. `robots.txt` se pidió antes de la página.

## Qué NO se puede demostrar desde aquí
- **DNS:** lo hace el servicio de Windows, no el proceso; la caché DNS no registró ni el control. Indicio a favor:
  `prueba.test` no existe en ningún DNS y cargó, así que el nombre lo resolvió el proxy; en el código (reqwest con
  `Proxy::all`) el nombre viaja al proxy. Indicio, no prueba.
- **UDP hacia fuera (QUIC, WebRTC remoto):** solo probé STUN contra 127.0.0.1; `RTCPeerConnection` es un objeto de
  mentira en su código.
- Las conexiones del proceso se miran por muestreo: una muy corta podría escaparse.
- Dentro de un túnel https el proxy no ve la ruta ni el nombre (límite ya anotado).
- Probarlo de verdad pide el cortafuegos (administrador) o una máquina sin red.

## Lo que el binario hace distinto de lo que se suponía
1. **`--obey-robots` no se aplica en `mcp`** (su ayuda dice «fetch y scrape», y en el código no llega a `obscura-mcp`).
   El diseño exigía robots siempre: por MCP no se puede cumplir.
2. Las herramientas MCP son `browser_navigate`, `browser_markdown`…, no las de `PERMITIDAS`.
3. El camino viable sería `obscura --proxy <proxy de Asia> --obey-robots fetch <url> --dump text`, un proceso por
   consulta, sin MCP. No lo implementé: es una decisión tuya (ver DECISIONES_PENDIENTES.md).
4. Tiene `--stealth` también en la variante sin ese transporte: la comprobación de Asia que niega «stealth» sigue
   haciendo falta.

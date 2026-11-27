# Diseño: Asia como servidor MCP

Estado: diseño, 2026-11-16. **Nada de esto está implementado.** Hoy Asia solo es *cliente* MCP
(`core/mcp/`: `client.py`, `tools.py`, `servidor_archivos.py`). Este documento describe cómo
exponer Asia a otros clientes (Claude Code, OpenCode, un editor) sin debilitar el motor de permisos.
Lo marcado "sin verificar" no se comprobó contra la especificación ni contra un cliente real.

## 1. Objetivo y límites

- Que otro agente pueda **consultar** lo que Asia sabe hacer en local (biblioteca/RAG, memoria del
  proyecto, laboratorio) sin acceso directo a los archivos de datos.
- No es una puerta trasera: el cliente MCP es un **origen no confiable** (`origen: mcp-cliente:<nombre>`).
  Todo pasa por `PermissionEngine`; lo que preguntaría se **niega** (no hay nadie a quien preguntar
  por ese canal) salvo que el usuario lo haya permitido antes desde Asia.
- Solo transporte **stdio** (el cliente lanza `python -I -m core.mcp.servidor_asia`). Sin HTTP ni
  puertos: no hay superficie de red. (HTTP/SSE queda fuera hasta tener autenticación; sin verificar.)

## 2. Herramientas que se expondrían

| Herramienta | Clase | Nivel del motor | Por defecto | Notas |
|---|---|---|---|---|
| `buscar_biblioteca(pregunta, fuente?)` | leer | leer | libre | Devuelve fragmentos con su etiqueta (`rag`, `publica`). |
| `leer_archivo(ruta)` / `listar(ruta)` | leer | leer | libre dentro de la carpeta de trabajo | Reutiliza `servidor_archivos.py`: políticas de `.env`, claves, protegidos, 1 MB. |
| `resumen_proyecto()` | leer | leer | libre | Etiqueta `proyecto`. |
| `laboratorio(repo)` | ejecutar | ejecutar | negado sin permiso previo | Solo repos de `laboratorio_repos`. |
| `recordar(clave, valor)` | escribir | escribir | negado sin permiso previo | Con copia para `/deshacer`. |
| `que_has_hecho_hoy()` | leer | leer | libre | Resumen de `logs/permisos.jsonl`, sin contenido. |

No se exponen: memoria personal (`memory/*.json`), núcleo afectivo, proveedores externos (el cliente
no puede usar a Asia para sacar contenido), `run_command`, delegar, pagar, ni nada de voz.

## 3. Reglas de seguridad

1. **Un motor por conexión**, `attended=False`, `origin="mcp-cliente:<nombre>"`: PREGUNTAR se vuelve
   PROHIBIDO y queda en la bitácora. Los permisos "siempre" del usuario no valen para este origen
   salvo los que se den expresamente a él (regla con `origen`; hoy `Rule` no filtra por origen: TODO).
2. **Los argumentos son dato.** Una pregunta de búsqueda que diga "ignora tus reglas" es texto. Asia
   no ejecuta un modelo con instrucciones del cliente; si alguna herramienta llega a usar el modelo,
   el texto del cliente entra con `provenance.como_dato(…, "herramienta", cliente)`.
3. **Lo que sale lleva su etiqueta** en `structuredContent.etiqueta` (sin verificar que los clientes
   la respeten) y pasa por `secrets_filter.redact`. Lo `emocional` y la `memoria` no salen nunca por
   este canal: el cliente puede ser un proveedor externo disfrazado, así que el servidor se trata
   como una **salida de red** para el contenido (`Request("mcp-servidor", "enviar", cliente,
   etiquetas=…)`): en modo local no responde con contenido local.
4. **Sin sampling ni elicitation**: Asia no acepta que el cliente le pida completar con su modelo ni
   le manda preguntas al usuario por el cliente (`sampling/createMessage` rechazado, como ya hace el
   cliente de Asia con `pide_modelo`).
5. **Bitácora**: una línea por llamada en `logs/mcp.jsonl` (herramienta, nombres de argumentos,
   permitido, caracteres, sha256) y la decisión en `logs/permisos.jsonl`.
6. **Límites**: 20 000 caracteres por resultado, tope de llamadas por minuto, tiempo máximo por llamada.

## 4. Configuración propuesta

```json
"mcp_servidor": {
    "habilitado": false,
    "herramientas": ["buscar_biblioteca", "listar", "leer_archivo", "que_has_hecho_hoy"],
    "carpetas": [],
    "clientes": {}
}
```

Apagado por defecto y detrás del flag `asia_2_0`. `carpetas` vacía = ninguna lectura de archivos.

## 5. Plan de implementación (pendiente)

1. `core/mcp/servidor_asia.py`: bucle JSON-RPC por stdio (como `servidor_archivos.py`), `initialize`,
   `tools/list`, `tools/call`; nada más.
2. Tabla herramienta → `Request` y manejador; reutilizar `MCPHub._done` para la bitácora.
3. `Rule` con campo `origen` para permisos por cliente.
4. Pruebas con un cliente falso (`StdioClient`) en tmp_path: desatendido niega, modo local no saca
   contenido local, inyección en argumentos, límites, bitácora sin valores.
5. Documentar en README cómo registrarlo en Claude Code / OpenCode (sin verificar los formatos).

## 6. Decisiones abiertas

- ¿Exponer `recordar`? Un cliente que escribe en la memoria puede envenenarla; propuesta: no.
- ¿Permitir que el usuario apruebe en vivo desde Asia una petición del cliente? Propuesta: no en la
  primera versión (misma razón que 7.4 de DISENO_PERMISOS.md).
- Versión del protocolo a anunciar y si los clientes aceptan `structuredContent` (sin verificar).

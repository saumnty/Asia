# /laboratorio revisar — revisión a fondo con todo a la vez

`/laboratorio revisar <carpeta_codigo> [--objetivo URL]` (detrás de `asia_2_x`; simulado hasta que pongas `"laboratorio_artex_2x": {"real": true}`).
Código: `core/x2/lab/revisar.py`. No duplica nada: llama a lo que ya había.

| Paso | Reusa | Permiso |
|---|---|---|
| a. Código | `fuente_cmd.analizar_con_permiso` + `fuente_cmd.guardar` (= `/laboratorio fuente`) | leer carpeta, escribir `fuente-*.md` |
| b. ARTEX | `auditor.analizar_artex` (= `/laboratorio artex auditar`, API real, solo GET, token en `ARTEX_API_TOKEN`) | leer la API local |
| c. Cruce | `auditor_cruce.cruzar` / `hallazgos` / `clase_de` | — (usa el texto del paso a en memoria) |
| d. Segunda opinión | `auditor_delegado.pedir` con el proveedor seguro | enviar (un «sí») |
| e. Informe | `revisar.guardar` → `docs/laboratorio/revision-*.md` | escribir archivo nuevo |

## Veredicto: de dónde sale
El informe trae una tabla con la parte de **código**, la de **ARTEX** y la de la **segunda opinión**; el veredicto único es el peor de los tres.
- Código: HUECO si halló algo (alta/media) que ARTEX no vio (incluye lo que ARTEX reconoce no haber probado); PARCIAL si quedan clases sin evidencia en ninguno de los dos; si no, SÓLIDO.
- ARTEX: `auditor_informe.veredicto_codigo` (evidencia por clase en las trazas).
- Segunda opinión: solo puede **empeorar**; un riesgo que señale y que los otros pasaron baja SÓLIDO a PARCIAL como mínimo.
- Sin ARTEX nunca es SÓLIDO. Sin segunda opinión, queda «provisional».

## Qué sale hacia la segunda opinión (y qué no)
Solo el resumen estructurado: por clase, lo que ARTEX afirmó, el nivel de evidencia y un par de renglones «método ruta → estado», más título y gravedad de los hallazgos del código.
**Nunca**: tráfico crudo, el código ni rutas/líneas/fragmentos, tu nombre, el token de ARTEX, claves. Antes de salir pasa por el filtro de secretos, rutas absolutas, `sin_nombre` y un barrido del token/JWT.
**Proveedor**: solo Claude por `/delegar` (no entrena con los datos): el `cliente_nivel3` de `claude_delegado` (lista permitida: nombre «claude-code», no local; un callable cualquiera no vale) (hay que pedir `"claude"` en `proveedores_2x.externos`). Gemini (nivel 2) u otro que entrene **jamás**; sin proveedor seguro, el veredicto sale sin segunda opinión y el informe lo dice.

## Si falta algo
ARTEX apagado, sin token (`ARTEX_API_TOKEN`), sin permiso o sin informe: la parte de código sale igual y el informe lista en «Qué quedó sin cubrir» lo que faltó. No revienta.

## Ganchos (pendientes, ya con su sitio)
1. **Corrida fresca de ARTEX antes de auditar** (headless): `revisar.corrida_fresca(brain, objetivo)`. Hoy solo avisa que no lanza nada. Para enchufarla: pon `brain.corrida_fresca_artex = fn(objetivo) -> (bool, aviso)` (debe pedir su propio «sí» al motor, no tocar `config\settings.json` ni devolver tokens). El `--objetivo` ya se valida (http/https, sin usuario ni consulta) y se anota en el informe.
2. **Análisis de binario / apk / firmware según el tipo de objetivo**: `revisar.tipo_de_objetivo(ruta)` detecta el tipo por contenido y `revisar.ANALIZADORES` es la tabla tipo → función `fn(brain, ruta, engine, ask) -> (resultado, motivo)`. Hoy solo existe `"codigo"`; para otros tipos el comando te manda a `/laboratorio apk|binario|firmware`, que ya tienen sus lectores. Falta definir cómo se cruzan sus hallazgos con las clases de ARTEX.

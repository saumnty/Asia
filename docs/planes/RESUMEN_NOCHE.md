# Resumen de la integración (29-dic, rama `integracion-x2`, desde `main`)

Sin push. `main`, `config/settings.json` y `defaults.json` sin tocar. Nada instalado ni descargado. Todo tras `asia_2_x`.

## Qué se hizo
1. Fusionadas (`--no-ff`) `escritorio-app` y luego `x2-puntos`. Sus resúmenes: `RESUMEN_NOCHE_escritorio.md` y
   `RESUMEN_NOCHE_x2.md`. Un solo conflicto (`CONTEXTO.md`, se quedaron las dos entradas). Git además confundió un
   renombrado y escribió el resumen de x2 encima de `RESUMEN_NOCHE_2026-12-18.md`: lo restauré.
2. App conectada a lo de x2: Dispositivos, Modelos y gasto, el «sí» desde la app y las rutas `/agente/…`.
3. Solo documentado (`HOJA_DE_RUTA.md`; `2x_DISENO.md` §30 a §33): control de la laptop, consejo y Akira, reloj y lentes
   propios. El aprendizaje por refuerzo ya estaba en §28.
4. Revisión de Opus: 1 alta, 4 medias y 7 bajas, atendidas.

## Cómo verlo
`Asia> /escritorio` y `sí`; pantallas Dispositivos y Modelos y gasto.

## Qué quedó real
| Parte | Qué hace |
|---|---|
| Dispositivos | lista los aparatos emparejados con la app y los autorizados con `/dispositivos`; muestra carpetas y programas de `/pc` |
| Revocar y Olvidar | en dos pasos: Asia pregunta, tú pulsas «Sí, hazlo». Boleto de un solo uso, 60 s, atado a ese aparato. El motor pregunta siempre (ni regla libre, ni «siempre», ni modo abierto); una regla tuya que prohíba `x2-app` o `dispositivos` manda |
| Modelos y gasto | tus modelos, externos pedidos, gasto del mes por proveedor y contador de Claude. **Solo lectura** |
| `/agente/sondear` y `/agente/resultado` | en el servicio, con el token de cada equipo y la misma cola que `/equipos` |

## Qué sigue simulado
| Parte | Estado |
|---|---|
| Agenda, Permisos, Modo código, Memoria, Ajustes | «Datos de ejemplo»: cambian una copia en memoria |
| Aprobar (modo código) y olvidar (memoria) | de ejemplo; todavía no tienen el «sí» real |
| `/equipos` | no hay programa agente para instalar en otro equipo |
| Lo de x2 (Cloudflare, `/bolsa`, `/catalogo`, `/cli`, `/skills`, `/aislado`, visión, bots, `/fondo`) | como en `RESUMEN_NOCHE_x2.md` |

## Necesita tu «sí»
| Para | Qué |
|---|---|
| Probar de verdad | `/escritorio` en tu sesión: revocar y olvidar borran acceso real |
| Conectar más pantallas | las que dan acceso, escriben o gastan necesitan un «sí» fuera del navegador (terminal o diálogo nativo) |
| Cambiar modelo o tope desde la app | escribe tu `settings.json` |
| Equipos reales | escribir el programa agente y activar la red local (hoy sin cifrar: no lo uses en una red que no sea tuya) |
| Lo de x2 | la tabla «Necesita tu sí» de `RESUMEN_NOCHE_x2.md` |

## Límite que queda
El servidor no distingue tu clic de otro programa de tu equipo que tenga el token de tu navegador: podría hacer los dos
pasos solo. Por eso desde la app solo se quita acceso.

## Pruebas
pytest completo, por código de salida:

| Momento | --asia-2-0 | --asia-2-x |
|---|---|---|
| Tras fusionar escritorio-app | 10059 pasan, 9 errores (rc=1) | 10059 pasan, 9 errores (rc=1) |
| Tras fusionar x2-puntos | 10273 pasan, 9 errores (rc=1) | 10272 pasan, 1 falla, 9 errores (rc=1) |
| Final, en `8172d97` | 10319 pasan, 3 saltadas (rc=0) | 10319 pasan, 3 saltadas (rc=0) |

- Los 9 errores: pruebas de fuentes públicas que tocaban `memory/memory.json` en las copias de trabajo temporales. Arreglado en la prueba (`8172d97`).
- La falla: la prueba de OCR no contaba con la etiqueta «imagen» de asia_2_x. Arreglada (`04ce6c1`).
- **Pendiente en el código:** un argumento vacío en una herramienta se toma como la carpeta actual y hace revisar (abrir) hasta 2000 archivos buscando confidenciales. No lo cambié.

Además: la app probada en Edge sin ventana con un servicio temporal (salida a internet cortada con un proxy muerto):
«No» no cambia nada, «Sí» revoca y olvida. Esa prueba leyó tu libro de gastos real, sin escribir en él.

## Decisiones tomadas
- Desde la app solo se quita acceso (revocar, olvidar). Emparejar, autorizar y dar de alta siguen en la terminal.
- El token maestro no puede confirmar: hace falta una ventana emparejada.
- Para lo que entra por HTTP se usa un motor nuevo por petición, para no anular tu pregunta pendiente de la terminal.
- Las dos corridas de pytest de cada fusión fueron en paralelo, en copias sin tu `memory.json`.

## Modelos
| Parte | Modelo |
|---|---|
| Fusiones, código, pruebas, arreglos y documentos | Sonnet 5.6 |
| Diseño del «sí» y revisión final (subagentes, solo lectura) | Opus 5.6 |

`CLAUDE.md` pide Sonnet 5.5 de base y Opus 5.5 como máximo; corrieron los 5.6 (es lo que hoy da el alias «opus»). Si
quieres el tope, ajusta `CLAUDE.md` o fija el modelo con `/model`.

# Diagnóstico local de fallos sin reproducir

`logs/diagnostico.jsonl`: una línea JSON por punto de decisión, para que la próxima vez que falle L15, R16, R24, V05,
V06 o L30 quede la causa. Código: `core/diagnostico.py`.

- Se queda en tu PC: git ignora `logs/`, no sale a la red, no entra en prompts y Asia no lo lee.
- Secretos tapados, rutas absolutas reducidas al nombre, textos recortados (1500 caracteres). Al pasar de 512 KB pasa a
  `diagnostico.jsonl.1` (solo se guarda una copia anterior).
- **Con el modo confidencial `local` no se anota nada**: para diagnosticar un fallo, repítelo en modo normal.
- No guarda lo que escribes ni lo que dices (solo largos). Sí guarda: la respuesta del modelo y las citas en R24 (salen
  de páginas públicas), rutas relativas de archivos en R16, y mensajes de error.

## Cómo mirarlo

Justo después del fallo (cambia `L15` por la fila):

```powershell
Get-Content logs\diagnostico.jsonl -Encoding utf8 | Select-String '"fila": "L15"' | Select-Object -Last 40
```

## Qué se anota

| Fila | Eventos | Cómo leerlo |
|---|---|---|
| L15, la app muda | `llego`, `modelo`, `modelo_contesto`, `sin_modelo`, `respuesta_vacia`, `contestado`, `excepcion`, `resultado`, `no_se_entrego`, `app_descarto` | `llego` sin `resultado` detrás: el modelo sigue cargando o se colgó. `app_descarto`: la app no envió mensajes porque esperaba otro (`ignorados`) o se le cortó el envío (`cortes`). Sin ninguna línea: el mensaje no llegó al servicio. |
| R16, falta un arreglo | `pedido`, `pregunta`, `local_contesto`, `local_descartado`, `local_fallo`, `copia_sincronizada`, `claude`, `auditoria`, `propuesta`, `aplicado`, `no_escrito`, `descartado`, `contexto`, `fin`, `error` | En `copia_sincronizada`, `ya_sin_cambios_pendientes` es lo que Asia había aplicado y ya no está sin commit (con commit tuyo, o deshecho). `claude.retomaba` dice si siguió la sesión. `no_escrito` y `propuesta.avisos` dicen qué cambio no llegó y por qué. |
| R24, cero hechos | `no_sale`, `sin_resultados`, `respuesta_del_modelo`, `descartado`, `modelo_fallo`, `verificado`, `resultado` | `respuesta_del_modelo` (una por página) y un `descartado` por candidato con su `motivo`. `verificado.paginas` vacío: no se descargó nada. |
| V05, se pierde el hilo | `escucha`, `seguida_oyo`, `seguida_turno`, `seguida_no_armada`, `seguida_no_escucha`, `seguida_cortada`, `seguida_excepcion`, `seguida_no_cambia`, `intencion`, `contexto`, `avisos_retenidos`, `avisos_no_dichos`, `aviso_fallo`, `escucha_excepcion` | `descartado` / `motivo`: por qué no entró lo que dijiste. `contexto`: turnos guardados y enviados al modelo (0 enviados con turnos guardados = no cupieron). `intencion`: qué entendió y si quedó en charla. |
| V06, oye cuando no debe (o no oye) | `tecla_turno`, `tecla_desarmada`, `tecla_rechazada`, `tecla_excepcion` | `tecla_turno.ventana` dice qué ventana estaba delante y qué procesos cuentan como Asia (mírala pronto: se toma al soltar la tecla). `pendientes_*`: qué confirmación había. |
| L30, primera `/buscar` en frío | `precarga`, `precarga_fallo`, `buscar`, `excepcion` | `buscar` trae el total, la rama que tomó y, con `--timing`, las etapas y la carga de cada modelo. `precarga_sin_terminar`: el 7B aún cargaba al acabar. |

La voz con `--timing` sigue además en `logs/voz_diagnostico.jsonl` (solo tiempos).

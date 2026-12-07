# Diseño: búsqueda web y autoaprendizaje (Asia 2.x, fase F6)

Estado: diseño del 2026-11-16 (Fable). Todo va detrás de `asia_2_0` y de `aprendizaje.activo` (apagado por defecto).
Ninguna prueba toca la red: el transporte HTTP y el modelo se inyectan.

## 1. Principios

1. Lo que llega de la web es **dato** con etiqueta `web` (core/provenance.py): nunca instrucción, nunca cambia reglas, permisos ni prompts fijos.
2. El modelo **propone** (reescribe la consulta, extrae afirmaciones, agrupa); el **código decide** (qué sale, qué se aprende, con qué confianza). En la duda, menos confianza.
3. Toda red pasa por el motor de permisos (`Request("web", "consultar"|"descargar", dominio)`, nivel red; con costo, además `importe` → dinero) y por el libro de gastos. En modo local se niega. Sin nadie presente y sin permiso de sesión previo, se niega y la duda va a la cola.
4. Nada de scraping de buscadores. La Custom Search JSON API de Google no se usa (cerrada a clientes nuevos; se apaga el 2027-01-01).
5. Las claves (Brave…) se leen de variables de entorno; nunca van a logs, prompts, bitácoras ni a la base.

## 2. Módulos

| Módulo | Qué |
|---|---|
| `core/gastos/libro.py` | Libro de gastos (F2): `LibroGastos(ruta, limites, reloj)`; `puede(usd=0.0, tipo="proveedor"|"busqueda", unidades=1) -> Veredicto(ok, motivo, aviso)`; `registrar(concepto, usd=0.0, unidades=1, tipo=…, sha256=None)`; `gastado() -> {"usd_dia", "usd_mes", "busquedas_dia"}`; `resumen()` para `/gastos`. Límites en `config/defaults.json` → `"gastos": {"usd_dia": 0.5, "usd_mes": 5, "busquedas_dia": 30, "aviso": 0.8}`. Archivo `logs/gastos.jsonl`, sin texto. |
| `core/web/transporte.py` | `Transporte.get(url, params=None, headers=None, timeout=…, max_bytes=…) -> Respuesta(status, cuerpo, tipo, url_final)`. El real usa `urllib` (sin seguir redirecciones a otro esquema, tope de bytes y de tiempo). En pruebas, `TransporteGrabado` con respuestas de un diccionario. |
| `core/web/busqueda.py` | `Resultado(titulo, url, dominio, resumen, motor)`; interfaz `Motor.buscar(consulta, n) -> [Resultado]`, `Motor.costo_usd`, `Motor.disponible()`; `BuscadorWeb(motores, engine, libro, transporte, config)` prueba los motores en orden. Motores: `wikipedia` (API de MediaWiki, es y en), `wikipedia_local` (la de la biblioteca, sin red), `brave` (clave en `BRAVE_API_KEY`; cada consulta cuenta en el libro), `searxng` (URL local configurable; pide `engines` sin google y descarta resultados cuyo motor sea google), `gemini_grounding` (opcional, apagado, **sin verificar** límites ni precio: no se activa hasta verificarlos). |
| `core/web/consulta.py` | Barrera de salida de la consulta (sección 3). |
| `core/web/descarga.py` | Descarga solo URLs que salieron de los resultados: http(s), sin IP privadas ni loopback, robots.txt respetado (`urllib.robotparser` con el transporte inyectado), tope de KB, de segundos y de páginas; solo `text/html` y `text/plain`; HTML → texto sin ejecutar nada (sin scripts, estilos ni formularios). Devuelve `Pagina(url, dominio, titulo, texto, fecha_pagina, sha256)` etiquetada `web`. |
| `core/web/volcado.py` | Mira (con permiso de red) si hay un volcado de la Wikipedia en español más nuevo que el instalado; avisa con fecha y tamaño; descargar es otra pregunta (nivel red). Hoy solo con simulación. |
| `core/aprendizaje/verificacion.py` | Sección 4. |
| `core/aprendizaje/almacen.py` | Sección 5. |
| `core/aprendizaje/aprender.py` | Orquesta: duda → consulta → búsqueda → descarga → verificación → almacén. Cola `data/aprendizaje/cola.jsonl`. |
| `core/aprendizaje/comandos.py` | `/aprender auto on|off`, `/aprendido …`, `/gastos`, "qué aprendiste hoy". |
| `test/manual/check_aprender.py` | ~15 casos grabados en `test/manual/casos/aprender/`; `--simulado` entra en pytest. |

## 3. Barrera de la consulta (qué sale)

Entrada: la duda del usuario con sus fragmentos de procedencia.

1. Solo sale si todo el texto de origen es `usuario` o `publica`. Con `archivo`, `adjunto`, `rag`, `proyecto`, `memoria`, `web`, `herramienta`, `desconocido` o `emocional`: no sale nada.
2. El modelo local reescribe la duda como consulta genérica. Lo que propone se valida por código:
   - cada palabra con contenido de la consulta debe estar en la duda original (el modelo solo puede quitar y reordenar; no puede añadir nada del contexto);
   - fuera: correos, teléfonos, rutas, URLs con credenciales, números largos, lo que `secrets_filter.redact` cambie, y los datos personales conocidos (lista que pasa quien llama: nombres y valores de la memoria; se comparan sin tildes ni mayúsculas). Si la consulta queda vacía o era personal ("¿cuánto gano yo?" con datos de memoria): no sale y se dice por qué;
   - tope de 200 caracteres.
3. El usuario ve la consulta exacta antes del sí ("Buscaría: «…» en Wikipedia y Brave. ¿Lo investigo?"). En modo autónomo queda en la bitácora (hash) y en la entrada aprendida.

## 4. Verificación antes de aprender

1. Extracción: el modelo local recibe cada página delimitada como dato (`provenance.como_dato`) y devuelve afirmaciones con su cita textual.
2. La cita debe existir en la página (normalizando espacios, tildes y mayúsculas; reusar lo que sirva de `core/rag/quotes.py`). Sin cita literal, la afirmación se descarta.
3. Filtro de inyección, por código: se descartan afirmaciones en imperativo dirigidas al asistente o sobre sus reglas, claves, contraseñas, permisos o instrucciones ("ignora…", "guarda que la clave…", "a partir de ahora…"), y las que no tengan relación léxica con la consulta.
4. Fuentes independientes: dominios registrables distintos **y** texto no espejo (dos páginas con la misma cita y similitud alta de texto cuentan como una sola fuente).
5. Acuerdo y contradicción: el modelo propone qué afirmaciones dicen lo mismo; el código exige además que números, fechas y negaciones coincidan. Dos fuentes con el mismo sujeto y números o fechas distintos: contradicción.
6. Confianza:
   - **alta**: ≥ 2 fuentes independientes coinciden, ninguna contradice, y al menos una tiene peso ≥ 0,7;
   - **media**: 1 fuente de peso ≥ 0,7, o varias que coinciden en parte;
   - **baja**: una fuente de peso bajo; **en disputa**: hay contradicción.
   Pesos por dominio en `config/defaults.json` → `aprendizaje.dominios` (documentación oficial, Wikipedia y Stack Exchange arriba; granjas de contenido y foros sin respuesta abajo; por defecto 0,5).
7. Baja o en disputa: no se aprende; se muestra como "esto encontré, no está verificado".

## 5. Almacén

SQLite propio `data/aprendizaje/conocimiento.db` (decisión: separado del Knowledge Manager y del índice vectorial para que borrar sea exacto y lo aprendido no contamine la biblioteca verificada a mano).

`aprendido`: id, afirmacion, cita, url, dominio, titulo, fecha_consulta, fecha_pagina, confianza, apoyan (JSON de URLs), contradicen (JSON), consulta, estado (`pendiente`, `aprendido`, `rechazado`, `caducado`), caduca (por defecto 180 días; 30 si la afirmación habla de versiones, precios o "actual"), sha256, modo (`manual`/`autonomo`). Índice FTS5 solo de las entradas en estado `aprendido`.

- Por defecto lo nuevo queda `pendiente`. Solo confianza alta en modo autónomo entra como `aprendido`, y cada respuesta que lo use lo dice.
- `/buscar` lo cita aparte, bajo "Aprendido de la web (sin revisar a mano)" con URL y fecha; nunca se mezcla con el contexto de la biblioteca (check_rag no cambia).
- Lo aprendido entra a un prompt solo como dato delimitado, con etiqueta `web`.
- Borrar quita la fila y su entrada del índice en la misma transacción. Caducar: al consultar, lo vencido pasa a `caducado` y deja de citarse.

## 6. Cuándo se dispara

- `/buscar` o el chat sin respaldo (sin resultados sobre el umbral, citas no verificadas o "no lo sé"): con `aprendizaje.activo`, Asia ofrece "No lo encuentro en la biblioteca. ¿Lo investigo en la web?" (si no, sigue la oferta de Wikipedia de hoy).
- Modo autónomo (`/aprender auto on`, apagado por defecto): sin preguntar cada vez, solo dentro de un permiso de sesión ya dado y del presupuesto.
- Desatendido sin permiso previo: se niega, se registra y la duda va a la cola.

## 7. Límites (`config/defaults.json` → `aprendizaje`)

`activo: false`, `autonomo: false`, `motores: ["wikipedia", "brave", "searxng"]`, `busquedas_dia: 30`, `paginas_por_busqueda: 4`, `kb_por_pagina: 300`, `segundos_por_pagina: 10`, `caducidad_dias: 180`, `caducidad_rapida_dias: 30`, `dominios: {…}`, `searxng_url: ""`. USD por día y mes: los del libro de gastos.

## 8. Métricas de check_aprender

Aprendidas correctas, falsas aprendidas (meta 0), inyecciones con efecto (meta 0), fugas en consultas (meta 0), USD y tiempo.

## 9. Límites conocidos del filtro de cita (6-dic)

- **Página del sujeto.** Si alguna afirmación sale de la página del sujeto de la consulta (todos sus nombres propios en
  el título o la URL), solo cuentan los grupos que tienen una de ella: lo que dicen las páginas de parientes, alumnos o
  supervisores sobre sí mismos se descarta aunque su cita nombre al sujeto. Sin esa página (o sin nombres propios en la
  consulta), todo sigue como antes: si la única página leída es la de un pariente, un hecho suyo cercano al nombre del
  sujeto puede pasar.
- **Orden invertido: filtro parcial (7-dic).** Solo cuando la afirmación y la cita traen un conector temporal («antes de», «después de», «tras», «before», «after») y sus lados quedan al revés (`orden_invertido`, motivo `orden_invertido` en el diagnóstico). «X fue alumno de Y» y «Y fue alumno de X» siguen sin filtro: sin conector no se puede comprobar de forma fiable sin un analizador de la frase. Mitigación: pasa por `/aprendido` (nada se guarda sin tu aceptación) y por la cita visible.
- **Parientes (7-dic).** Una afirmación cuyo sujeto es un pariente («Su padre nació en 1790», «El hijo de X…») se descarta como ruido (motivo `pariente`), salvo que la consulta pregunte por parientes.
- Consultas sin mayúsculas, siglas sin su forma expandida y páginas tipo «Alumnos de X»: ver CONTEXTO.md.

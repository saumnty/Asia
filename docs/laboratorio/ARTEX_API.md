# API HTTP de ARTEX (referencia para el auditor)

Fuente leída **solo como referencia** (no se copia código): `C:\lab\artex-src` (Go, repo BaaRai/ARTEX, AGPL). Las citas son `archivo:línea` dentro de esa carpeta.
Instancia del laboratorio: contenedor `artex-src-artex-1`, IU+API en `http://127.0.0.1:8787` (proxy de captura en :8788; **no** es la API).
ARTEX **no** guarda en `C:\lab\artex-src\data`: guarda en Postgres (Docker) y lo expone por esta API. Las tablas de abajo son lo que el código define; lo que
aún no se vio con datos reales está marcado «por capturar» (PUNTO 2, necesita el token).

## Autenticación

| Qué | Dónde |
|---|---|
| Todo `/api/*` pasa por `requireAuth`, salvo `/api/auth/*`, `/api/health`, `/api/ready` | `server/server.go:1120`, `server/auth.go:368-396` |
| El token es un **JWT** en `Authorization: Bearer <jwt>` (o la cookie `artex_token`; la cookie no sirve para scripts de otro origen en POST, para GET da igual) | `server/auth.go:276-285` |
| Se obtiene con `POST /api/auth/login` (contraseña de admin que pusiste al inicializar la instancia) → `{"token": "<jwt>"}` | `server/server.go:795-798`, `server/auth.go:652-710` |
| Caduca a los 7 días (`jwtTTL`) | `server/auth.go:31` |
| **No** sale de `.env` ni de una variable de ARTEX: no hay token estático de API; sin token todo da `401 Unauthorized` | `server/auth.go:378-380` |

Comprobado en vivo: `GET /api/health` → 200 `{"ok":true}`; `GET /api/tasks` sin token → 401.
Para el auditor: el token se pone a mano en la variable de entorno `ARTEX_API_TOKEN` (Asia nunca lo guarda ni lo imprime).

## Endpoints de lectura que usa el auditor (todos GET)

| Ruta | Handler | Devuelve | Forma |
|---|---|---|---|
| `/api/tasks` | `listTasks` `server/server.go:1239` | lista de tareas | `{"tasks":[TaskDTO...],"active":"<id>"}`; TaskDTO (`server/dto.go:32-67`): `id` (string), `exploration_id`, `name`, `description`, `goal`, `status` (created/running/paused/done/failed), `created_at`, `created_unix`, `completed_at`, `completed_unix`, `last_activity_unix`, `goals_total`, `goals_met`, `in_flight`, `findings:{critical,high,medium,low}`, `coverage_enabled`, … |
| `/api/tasks/{id}` | `getTask` `server/server.go:2137` | una tarea | un TaskDTO |
| `/api/tasks/{id}/outcome` | `taskOutcome` `server/task_outcome.go:14` | resultado de la tarea | JSON (por capturar) |
| `/api/report?task={id}` | `getReport` `server/server.go:4683` | **informe final en Markdown** (`Content-Type: text/markdown`), no JSON | texto: título, objetivo, activos, hallazgos con su calidad/PoE y la sección de cobertura |
| `/api/exploration/findings?task={id}` | `findings` `server/server.go:2335` | hallazgos de la tarea | array de FindingDTO (`server/dto.go:~332-350`): `id`, `finding_id`, `vulnclass`, `name`, `severity`, `status`, `report_state`, `summary`, `evidence`, `poe_level`, `verification_status`, `verification_note`, `counterevidence`, `traffic_count`, `ts`… Sin `task`, es la lista global (array, o `{items,total,page,page_size}` con `page`/`limit`) |
| `/api/exploration/findings/{id}` | `getFinding` `server/server.go:2484` (ruta `:907`) | un hallazgo con su `report` (Markdown) | FindingDTO + `report` |
| `/api/exploration/findings/{id}/traffic` | `getFindingTraffic` `server/finding_traffic.go:148` (ruta `:84`) | tráfico enlazado al hallazgo | por capturar |
| `/api/tasks/{id}/coverage` | `taskCoverage` `server/server.go:2157` | cobertura de activos + **ledger** por clase | `Coverage` (`db/task_scope.go:370`): `enabled`, `scope_rows`, `denominator`, `tested`, `pct`, `by_type:[{type,total,tested}]` y, aplanado, el ledger (`db/coverage_ledger.go:99`): `entries:[{surface,risk_area,outcome,evidence,reason,worker,intent_id,updated_at}]`, `gaps:[{kind,surface,risk_area}]`, `unexamined:[clase]`, `findings_by_class:{clase:n}`, `completeness:{complete,state,caveat}`. Con `coverage_enabled=false` solo `{"enabled":false,"by_type":[]}` |
| `/api/tasks/{id}/coverage-graph`, `/api/tasks/{id}/asset-refs` | `server/server.go:2191, 2213` | grafo y referencias por activo | no los usa el auditor |
| `/api/exploration/intents?task={id}` | `intents` `server/server.go:2907` | workers (un «intent» = una sesión de worker) | array de nodos (con `?before=`/`?page=`: `{items,has_more}`) |
| `/api/exploration/activity?task={id}&intent={n}&since={seq}&limit={n}` | `activity` `server/server.go:3181` | **trazas de los workers** (sesión): llamadas a herramientas y resultados | `{"items":[ActivityDTO...],"cursor":n}`; ActivityDTO (`server/dto.go:501-521`): `seq`, `intent_id`, `worker`, `ts`, `kind`, `tool`, `tool_use_id`, `is_error`, `summary`, `detail`, `metadata`, tokens |
| `/api/exploration/activity/{seq}?task={id}` | `activityDetail` `server/server.go:3639` | texto completo de una entrada | `{"detail":"<texto>"}` |
| `/api/exploration/activity/history` | `activityHistory` `server/server.go:3276` | historial paginado | por capturar |
| `/api/exploration/main-sessions` | `mainSessions` `server/server.go:4405` | sesiones del agente principal | por capturar |
| `/api/traffic?page=&size=` | `getTraffic` `server/server.go:3662` | tráfico capturado por el proxy (global, **no** por tarea) | `{enabled,proxy,count,total,page,size,exchanges:[...],rewrite}` |
| `/api/traffic/exchange?id={id}` | `getTrafficExchange` `server/server.go:3791` | una petición y su respuesta completas | `{req,resp,stream_count,stream_kind,id,ts}` |
| `/api/traffic/export/har` | `exportTrafficHAR` `server/traffic_har.go:69` (ruta `server/server.go:944`) | HAR de todo el tráfico | HAR |
| `/api/audit?task={id}` | `getAudit` `server/server.go:4726` | auditoría del guardia de la tarea | `{entries,attributions}` |

## Lo que cambia para el auditor (comparado con lo supuesto)

* El informe **no** es JSON: es Markdown en `/api/report?task={id}` (el código actual ya lo trata como texto o `{markdown|report|text|content}`; vale).
* La cobertura real es `entries` / `gaps` / `unexamined` / `findings_by_class` / `completeness`; no existen `ledger`, `classes` ni `surfaces`. `unexamined` lista las clases obligatorias sin entrada: es la señal directa de «no probado».
* Las trazas de un worker son `activity` (herramienta + resultado), no un HAR. `/api/traffic/export/har` es el tráfico global del proxy y mezcla tareas.
* La última tarea sale de `tasks[]` ordenando por `created_unix` (no `created_at`, que es texto).
* `/api/exploration/activity` pagina con `cursor` (`since`); `limit` por defecto 300.

## Crear una tarea (lo que usa `/laboratorio artex correr`) — leído del fuente el 20-dic, solo lectura

Único endpoint que **escribe** y que Asia usa, y solo desde `/laboratorio artex correr` (con tu «sí» antes de cada lanzamiento).

| Ruta | Handler | Cuerpo / respuesta |
|---|---|---|
| `POST /api/tasks` | `createTask` `server/server.go:1827` (ruta `:808`) | Cuerpo `createTaskReq` (`server/server.go:1797-1818`): `name`, `description`, `goal`, `llm_profile_id` (o `llm_profile_ids`), `company_ids`, `timeout_seconds`, `intercept_rules` (cerco), `coverage_enabled`, `seed_first_intent`. Responde **201** con el TaskDTO (`id`, `status`…). La tarea **arranca sola** (`launchTask`). |
| `GET /api/llm/profiles` | `pgListProfiles` `server/server_mgmt.go:2118` | `{"profiles":[{id,name,…}]}` (la clave nunca viaja). Asia busca el perfil llamado «Asia» por nombre. |
| `GET /api/companies` | `listCompanies` `server/assets.go:104` | array `[{id,name,…}]`. Asia busca «Camelot-lab» por nombre; **no la crea**. |
| `GET /api/tasks/{id}` | `getTask` `server/server.go:2137` | `status`: created / running / paused / done / failed. Asia sondea esto hasta `done`/`failed`. |

Reglas del servidor que importan:
* `goal` de al menos **80 caracteres** y con una URL, host o IP (`server/goal_gate.go:29-42`); si no, 400.
* El cerco por tarea es `intercept_rules[]` (`server/task_intercept.go:14-60`): `{"enabled":true,"action":"allow","kind":"exact_domain","pattern":"app","note":"…"}`. «Allow · Domain (exact)» de la IU = `action:"allow"`, `kind:"exact_domain"`. Otros `kind`: `exact_url`, `exact_ip`, `cidr`, `fuzzy_*`.
* `company_ids` enlaza el alcance de la empresa y toma una foto de sus activos.
* Un `POST` necesita el mismo `Authorization: Bearer <jwt>` que el resto de `/api/*`.

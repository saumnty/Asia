# Runbook del laboratorio ARTEX + Camelot

**Esta es la ÚNICA fuente de los pasos.** `/laboratorio artex preparar` y `/laboratorio artex apagar` leen los bloques
`paso …` de este archivo; si un paso cambia, se edita aquí y en ningún otro sitio. Los bloques de código sin la palabra `paso`
(los «manuales») Asia no los ejecuta jamás.

- Camelot: app propia (copia local) en `C:\lab\camelot`. Sus contenedores viven en la red interna `camelot_lab`, sin internet.
  Objetivo dentro de esa red: `http://app:8080`.
- ARTEX: pentester autónomo (AGPL-3.0), **servicio aparte** en `C:\lab\artex-src`. Su código no entra en Asia: Asia solo lanza
  sus contenedores y te da el enlace de su interfaz.
- Cerebro: Ollama local, accesible desde los contenedores.

URL_IU: http://localhost:8787

## Cómo se leen los bloques `paso`

La línea de apertura de la valla es `paso <fase> <id>` seguida de estos adornos opcionales, y dentro va UNA sola línea (el comando):
`cwd=RUTA` · `env=CLAVE=VALOR` · `ok=codigo0|http|modelos` · `tolera=texto_con_guion_bajo` · `reintentos=N` · `fondo` · `auto=no`.

- `fase`: `preparar` o `apagar`. Se ejecutan en el orden en que aparecen.
- Sin shell: la línea se parte en palabras; no admite `& | ; < > $ ( ) ^` ni comillas. `cwd` debe estar dentro de `C:\lab`.
- `ok=http`: la salida es un código HTTP y debe ser 2xx o 3xx. `ok=modelos`: la salida es el JSON de `/api/tags` con al menos un modelo.
- `tolera=`: si el error contiene ese texto (con `_` por espacio), el paso cuenta como hecho (ej.: ya estaba conectado).
- `fondo`: se lanza y se deja corriendo (Ollama).
- `auto=no`: ese paso nunca entra en el permiso permanente (siempre pide «sí»).

## Antes de nada (una sola vez, manual; Asia no lo hace)

Por tu GPU de 4 GB hay que crear el modelo con contexto de 16 384. No descarga nada: parte de `qwen3:4b-instruct-2507-q4_K_M`,
que ya tienes.

```
# Modelfile (guárdalo como C:\lab\Modelfile.qwen3-ctx16k)
FROM qwen3:4b-instruct-2507-q4_K_M
PARAMETER num_ctx 16384
```

```
ollama create qwen3-ctx16k -f C:\lab\Modelfile.qwen3-ctx16k
```

## Preparar (`/laboratorio artex preparar`)

### 1. Levantar Camelot

```paso preparar camelot-up cwd=C:\lab\camelot
docker compose -f compose.yml up -d
```

### 2. Levantar ARTEX con el overlay desktop

Su interfaz queda en http://localhost:8787. La primera vez, `--build` compila la imagen (y puede bajar imágenes base: eso lo hiciste
tú); si falta algo, Docker lo descarga. Por eso este paso lleva `auto=no`: SIEMPRE te pide «sí», aunque hayas usado `aprobar`.

```paso preparar artex-up cwd=C:\lab\artex-src auto=no
docker compose -f docker-compose.yml -f docker-compose.desktop.yml up -d --build
```

### 3. Arrancar Ollama con acceso desde los contenedores

`OLLAMA_HOST=0.0.0.0:11434` hace que los contenedores lo vean, pero también expone la API de Ollama (sin contraseña) a tu red local: limítalo con el firewall de Windows si estás en una red que no es tuya. Si Ollama ya estaba corriendo (lo arrancaste tú), Asia no lanza otro
ni lo apagará después; si no se arrancó con ese valor, la comprobación de salud 6 fallará y te lo dirá: ciérralo y repite.

```paso preparar ollama-serve env=OLLAMA_HOST=0.0.0.0:11434 fondo
ollama serve
```

### 4. Conectar las redes

ARTEX necesita ver `app`: se conecta su contenedor a la red de Camelot. Si ya estaba conectado, no es un error.

```paso preparar red-conectar tolera=already_exists
docker network connect camelot_lab artex-src-artex-1
```

### 5. Comprobación de salud: Camelot responde

Debe dar 2xx o 3xx. `--pull=never`: si la imagen `curlimages/curl` no está en tu equipo, falla en vez de descargarla (bájala tú
con `docker pull curlimages/curl` y repite). Camelot puede tardar en arrancar: reintenta unas veces.

```paso preparar salud-camelot ok=http reintentos=6
docker run --rm --pull=never --network camelot_lab curlimages/curl -s -o /dev/null -w %{http_code} http://app:8080/actuator/health
```

### 6. Comprobación de salud: ARTEX ve a Ollama

Debe listar modelos (se espera `qwen3-ctx16k`).

```paso preparar salud-ollama ok=modelos reintentos=3
docker exec artex-src-artex-1 wget -qO- http://host.docker.internal:11434/api/tags
```

## Apagar (`/laboratorio artex apagar`)

Al terminar. Se detiene primero ARTEX y luego Camelot. No borra contenedores, volúmenes ni datos (`stop`, no `down`).

```paso apagar artex-stop cwd=C:\lab\artex-src
docker compose -f docker-compose.yml -f docker-compose.desktop.yml stop
```

```paso apagar camelot-stop cwd=C:\lab\camelot
docker compose -f compose.yml stop
```

Ollama: Asia lo para solo si lo arrancó ella (guarda su PID; antes de pararlo comprueba que ese proceso sigue siendo Ollama, y
siempre te pregunta). Si lo arrancaste tú, ciérralo tú.

## Pasos dentro de la IU de ARTEX (manuales, los hace Santiago)

Se muestran con `/laboratorio artex guia` (sin levantar nada) y al final de `/laboratorio artex preparar`, junto al enlace
http://localhost:8787.

A. **Conectar el modelo (una sola vez).** System → LLM → Create. Format: Ollama. Base URL: `http://host.docker.internal:11434`.
   API key: vacía. Model: `qwen3-ctx16k` (o el perfil de nube si aplica). Context window (K): 15. Guardar y «Set as active».

B. **Definir el objetivo (una sola vez).** Abrir el selector «All companies» → Manage companies → crear «Camelot-lab».
   Asset scope: una línea con `app`.

C. **Crear la tarea.** Tasks → New task. Name libre. Description: la app y que es laboratorio autorizado. Goal: qué buscar (SQLi, IDOR,
   auth/sesiones, XSS, config Spring) en `http://app:8080`, solo defensivo. Linked company asset scope: Camelot-lab. Task-level allow
   rules: Add row → Allow · Domain (exact) · `app` (ese es el cerco: solo toca `app`). Multi-LLM rotation: apagado. Create.

D. **Lanzar.** Abrir la tarea → en «Message the main agent» mandar la orden de empezar (ej.: «Empieza la prueba de http://app:8080 según
   el objetivo; quédate solo en el host app»). Ver el avance en Sessions / Findings / Exploration graph. El reporte final está en la
   pestaña Report.

E. **Al terminar:** `/laboratorio artex apagar`.

## Reglas del laboratorio

- Camelot sigue aislado: red interna `camelot_lab`, sin internet. Nada de abrir puertos hacia fuera.
- Las claves de proveedores de nube (si algún día usas Gemini o Claude dentro de ARTEX) se ponen en la IU de ARTEX: Asia no las
  guarda, no las lee y no van a sus registros.
- ARTEX es AGPL-3.0 y servicio aparte: no se copia su código a Asia.

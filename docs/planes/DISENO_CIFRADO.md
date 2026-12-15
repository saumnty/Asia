# Cifrar y descifrar archivos en Asia: diseño (2.x, solo diseño)

15-dic-2026. Nada de esto está programado. Al final está el prompt para tu Claude Code local.

## 1. En una línea

`/cifra <ruta>` y `/descifra <ruta>` (y en lenguaje normal: «encripta tal cosa», «desencripta…»), detrás de
`asia_2_x`, con **AES-256-GCM + Argon2id** de la librería `cryptography`, que **ya tienes instalada** (llega con
google-auth; la auditoría del 8-dic la subió a 50.0.0). No hace falta instalar nada nuevo.

## 2. Librería: cuál y por qué

| Opción | A favor | En contra |
|---|---|---|
| **`cryptography` (recomendada)** | Ya está en tu .venv; trae AES-GCM y Argon2id (desde la 44); la mantiene la PyCA; es la misma que audita pip-audit | El formato del archivo es de Asia: solo Asia (o un script de 20 líneas) lo abre |
| `pyrage` (formato age) | Formato estándar: si Asia se rompe, abres el archivo con el programa `age` oficial; maneja archivos enormes por partes | Paquete nuevo (necesita tu «sí»); su modo contraseña usa scrypt, no Argon2id |
| Fernet (dentro de `cryptography`) | Lo más simple | Infla el archivo un 33 % y no deja guardar parámetros propios |

No se programa cifrado a mano: Asia solo llama a `AESGCM` y `Argon2id` y guarda sus parámetros en una cabecera.

## 3. Dónde vive

- `core/x2/cifrado.py`: cifrar, descifrar, formato y topes. Sin red.
- `core/x2/llavero.py`: tu gestor local de contraseñas.
- `core/x2/cifrado_sugerir.py`: revisa el proyecto y recomienda qué cifrar.
- Comandos en `core/x2/comandos.py` y frases fijas en `core/fixed_intents.py`. Todo pasa por `comun.puerta()` (flag,
  modo confidencial y motor de permisos, en ese orden).
- Datos fuera del repo, como dispositivos: `%LOCALAPPDATA%\Asia\cifrado\` (llavero y bitácora propia).

## 4. Cómo funciona

**Cifrar** (`/cifra C:\ruta\archivo`):
1. Puerta: `Request(herramienta="archivo", accion="cifrar", objetivo=ruta, nivel="escribir")`. Siempre pregunta;
   nunca «siempre sí».
2. Te pide la contraseña **con entrada oculta, dos veces** (prompt_toolkit, `is_password=True`). Nunca por la línea de
   chat: lo que escribes en el chat va a la memoria de sesión y al modelo.
3. Argon2id (64 MiB, 3 pasadas, sal aleatoria de 16 bytes) → llave de 32 bytes → AES-256-GCM con nonce aleatorio de 12
   bytes. La cabecera (`ASIACIF1`, versión, parámetros, sal, nonce, nombre original) va como dato autenticado: si
   alguien la toca, el descifrado falla.
4. Escribe `archivo.ext.asiacif` con `atomic_write`, **lo descifra en memoria para comprobarlo** y solo entonces dice
   «listo».
5. **El original se queda.** Asia ofrece borrarlo con otro «sí» y avisa que en un SSD borrar no lo hace irrecuperable.
   `/deshacer` quita el `.asiacif`.

**Carpetas**: se empaquetan en un zip en memoria y se cifra un solo archivo. Tope de 200 MB por operación (tienes
~1,7 GB libres con el 7B cargado); más grande, Asia dice que no y sugiere BitLocker o 7-Zip con AES.

**Descifrar** (`/descifra archivo.asiacif`): pide contraseña oculta (o la toma del llavero, con tu «sí»), escribe al
lado `archivo.ext` sin pisar nada que exista, y el `.asiacif` se queda.

## 5. Recomendar qué cifrar (`/cifra sugerir`)

Recorre Asia con las mismas exclusiones que la Biblioteca (sin `.git`, binarios ni archivos grandes), pasa
`core/secrets_filter.py` por los archivos de texto pequeños y te da una lista con el **motivo**, sin mostrar el secreto:

- Claves de Gemini/MCP o tokens en texto plano → «muévela al llavero o a Windows» antes que cifrar.
- `data/config_buena`, copias de memoria y bitácoras **archivadas**, `.env` sueltos, lo que marques con `/cifra marcar`.
- **Lista «no cifrar»** (Asia los lee al arrancar y dejaría de funcionar): `config/settings.json`, `config/permisos.json`,
  `config/apps.json`, `memory/*.json` en uso, código y `.git`. Para esos, el camino es sacar el secreto, no cifrar.

Solo sugiere: no cifra nada sin que tú lo pidas archivo por archivo.

## 6. Llaves y contraseñas

- Asia **no guarda la llave**: se deriva de tu contraseña cada vez y se borra de memoria al terminar.
- **Llavero opcional** (`/llavero agregar|listar|olvidar`): archivo `llavero.asiacif` cifrado con tu **contraseña
  maestra** y el mismo formato. Guarda etiqueta → contraseña y qué archivos la usaron. Se abre al usarlo, se cierra
  solo a los 10 minutos o con `/salir`. `listar` muestra etiquetas, nunca contraseñas.
- La contraseña maestra no se guarda en ningún lado. Recomendación: escríbela en papel y guárdala en casa.

## 7. Si olvidas una contraseña

`/descifra archivo.asiacif --recordar`:
1. Prueba las del llavero (necesita la maestra).
2. Te deja escribir **hasta 20 candidatas** que tú recuerdes (entrada oculta), y las prueba. Cada intento tarda ~0,5 s
   a propósito (Argon2id).
3. Si ninguna sirve: «No se puede abrir. Sin la contraseña, nadie puede, tampoco Asia». **Sin listas genéricas, sin
   variaciones automáticas, sin fuerza bruta**, y sin prometer otra cosa.

Si pierdes la **maestra** del llavero, pierdes el llavero entero. Por eso el papel.

## 8. Permisos, modo confidencial y bitácora

- Solo origen `asia` (tú). M, el delegado, MCP y bots tienen `cifrar`/`descifrar` **prohibido** por regla fija:
  así nadie más puede usar Asia como «ransomware» por accidente o por una inyección.
- Respeta `escritura_protegida` y las carpetas protegidas del motor.
- Modo confidencial `local`: funciona igual (no sale nada a la red). El modelo nunca ve contraseñas ni contenido;
  «encripta tal cosa» se resuelve con frases fijas, no con el LLM.
- Bitácora `logs/cifrado.jsonl`: evento, nombre base, tamaño, ok/fallo, número de candidatas probadas. **Nunca**
  contraseñas, pistas, contenido ni rutas completas.

## 9. Riesgos

| Riesgo | Qué se hace |
|---|---|
| Olvidar la contraseña = archivo perdido para siempre | Avisarlo al cifrar; llavero + papel; original se conserva hasta tu «sí» |
| Cifrar algo que Asia necesita y romperla | Lista «no cifrar» que se niega con explicación |
| Que otro agente cifre tus archivos | Prohibido para todo origen que no seas tú; uno por comando; nunca borra solo |
| Contraseña en el chat, logs o modelo | Entrada oculta; si la escribes en el chat, Asia lo dice y no la usa |
| El original sigue en el SSD, en OneDrive o en una copia | Avisarlo; para todo el disco, BitLocker |
| Memoria (RAM) con archivos grandes | Tope 200 MB |
| Formato propio | Versión en la cabecera y `docs/CIFRADO_FORMATO.md` con un script mínimo para abrir sin Asia |

## 10. Decisiones tuyas (si no contestas, va la recomendada)

1. Librería: **`cryptography`** (rec.) o pyrage/age (instalar, formato estándar).
2. Originales: **se conservan y Asia ofrece borrarlos** (rec.) o borrarlos al terminar.
3. Llavero con contraseña maestra: **sí** (rec.) o no.
4. Tope por operación: **200 MB** (rec.).
5. Las claves de settings.json: **sacarlas a Windows (DPAPI), decisión 13.I** (rec.) en lugar de cifrar el archivo.

---

## Prompt para pegar en Claude Code

```
Tarea: módulo de cifrado de archivos para Asia (2.x, detrás de asia_2_x). Diseño completo en el
archivo que te pego abajo / resumido aquí. Sigue CLAUDE.md (clasifica modelos, preguntas juntas,
commit local por cambio, pytest por cambio, sin push).

Antes de empezar:
- Comprueba sin instalar nada: $py -c "import cryptography; print(cryptography.__version__); from cryptography.hazmat.primitives.kdf.argon2 import Argon2id"
  Si falla o es < 44, PARA y dime. Si funciona, fija esa versión en requirements.txt (sin instalar).
- No toques config/settings.json, config/apps.json ni memory/*.json reales.

Qué hacer (un commit por punto, con pruebas en tmp_path):
1. core/x2/cifrado.py: cifrar/descifrar bytes y archivos con AESGCM (llave 256) + Argon2id
   (producción: memory_cost 64 MiB, iterations 3, lanes 4, sal 16 bytes; nonce 12 bytes aleatorio).
   Cabecera "ASIACIF1" + versión + parámetros + sal + nonce + nombre original, autenticada como AAD.
   Sin cifrado propio: solo AESGCM y Argon2id. Escribe con core/atomic_write.py, verifica descifrando
   antes de decir listo, nunca pisa un archivo existente, nunca borra el original. Carpetas: zip en
   memoria. Tope 200 MB. Las pruebas pueden bajar los parámetros de Argon2 con un parámetro, pero el
   código de producción rechaza parámetros por debajo del mínimo.
2. Lista "no cifrar": config/settings.json, config/permisos.json, config/apps.json, memory/*.json,
   .git, código de Asia. Se niega explicando por qué.
3. Permisos: Request(herramienta="archivo", accion="cifrar"/"descifrar", objetivo=ruta,
   nivel="escribir") por comun.puerta(); siempre pregunta, sin "siempre sí"; regla fija que prohíbe
   cifrar/descifrar a todo origen distinto de "asia" (M, claude-code, opencode, mcp, bots).
   Respeta escritura_protegida. Funciona en modo local (no hay red).
4. Contraseñas: siempre con entrada oculta de prompt_toolkit (dos veces al cifrar), nunca por la
   línea de chat, nunca al modelo, nunca a logs. Si el texto del chat trae algo que parece contraseña
   junto a "cifra/descifra", avisa y no lo uses.
5. core/x2/llavero.py: llavero en %LOCALAPPDATA%\Asia\cifrado\llavero.asiacif (mismo formato,
   contraseña maestra), /llavero agregar|listar|olvidar; listar solo etiquetas; se cierra a los
   10 minutos o con /salir. Ruta en core/paths.py como DISPOSITIVOS_DIR.
6. /descifra --recordar: prueba el llavero y hasta 20 candidatas que escriba Santiago (ocultas).
   Nada de listas genéricas, variaciones automáticas ni fuerza bruta. Mensaje final honesto si
   ninguna sirve: sin la contraseña nadie puede abrirlo.
7. core/x2/cifrado_sugerir.py y /cifra sugerir: recorre Asia con las exclusiones de la Biblioteca,
   usa core/secrets_filter.py para detectar secretos en texto plano, y lista candidatos con motivo
   sin mostrar el secreto. Solo sugiere; para settings.json recomienda sacar la clave, no cifrar.
8. Comandos /cifra, /descifra, /llavero en core/x2/comandos.py y frases "encripta/cifra/
   desencripta/descifra <ruta>" en fixed_intents (sin pasar por el LLM). /deshacer quita el
   .asiacif creado. Bitácora logs/cifrado.jsonl: evento, nombre base, tamaño, ok/fallo, n.º de
   candidatas; nunca contraseñas, pistas, contenido ni rutas completas.
9. docs/CIFRADO_FORMATO.md con el formato y un script mínimo para descifrar sin Asia.
   Anota la pieza en docs/planes/2x_DISENO.md y HOJA_DE_RUTA.md (2.x).

Pruebas obligatorias: ida y vuelta; contraseña mala falla; cabecera o datos alterados fallan;
no pisa archivos; tope de tamaño; lista no cifrar; origen M/delegado negado; modo local permitido;
la contraseña no aparece en ningún log ni en lo que va al modelo (grep en tmp); --recordar se detiene
en 20 y no genera candidatas propias; sin flag no hace nada.

Al final: revisión con subagente Opus del diff completo (seguridad), pytest completo en segundo
plano con y sin --asia-2-0, y reporte corto con modelos usados y "Decisiones tomadas".
Decisiones de Santiago: [pega aquí las 5 respuestas o "todas las recomendadas"].
```

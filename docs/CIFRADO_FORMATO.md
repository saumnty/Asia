# Formato `.asiacif` (versión 1) y cómo abrirlo sin Asia

Asia (2.x, detrás de `asia_2_x`) cifra con **AES-256-GCM**; la llave sale de tu contraseña con **Argon2id**. Las dos piezas son de la
librería `cryptography` (Apache-2.0 o BSD-3-Clause, PyCA); Asia no programa cifrado propio. La contraseña no se guarda en ningún lado:
si la pierdes, el archivo no se abre (ni Asia ni nadie puede).

## Disposición del archivo

Todo en orden de red (big-endian):

| Bytes | Campo | Valor |
|---|---|---|
| 8 | marca | `ASIACIF1` |
| 1 | versión | `1` |
| 4 | memoria de Argon2id en KiB | 65536 (64 MiB) |
| 1 | pasadas de Argon2id | 3 |
| 1 | carriles de Argon2id | 4 |
| 16 | sal | aleatoria |
| 12 | nonce de GCM | aleatorio |
| 2 | largo del nombre original | `n` |
| n | nombre original | UTF-8, sin carpetas |
| resto | texto cifrado + etiqueta de GCM (16 bytes) | |

- **Cabecera** = los primeros `45 + n` bytes. Va como dato autenticado (AAD): si alguien toca un solo byte (la sal, los parámetros o
  el nombre), el descifrado falla.
- **Contraseña**: se normaliza en NFKC y se pasa a UTF-8 (la misma contraseña con otro teclado da la misma llave). Mínimo 8 caracteres.
- **Llave**: `Argon2id(salt=sal, length=32, iterations=pasadas, lanes=carriles, memory_cost=memoria)`.
- Asia **rechaza** cabeceras con parámetros por debajo de 64 MiB / 3 pasadas / 1 carril, o por encima de 1 GiB / 10 pasadas / 16
  carriles (una cabecera inventada no puede dejarla sin memoria).
- Una **carpeta** se guarda como un `.zip` hecho en memoria (`carpeta.zip.asiacif`); al descifrar queda el `.zip`, sin extraer.
- Tope por operación: 200 MB. El `.asiacif` se escribe al lado del original, nunca pisa un archivo que exista y se comprueba
  descifrándolo antes de decir «listo».

## Abrirlo sin Asia (Python 3 + `cryptography` ≥ 44)

Guarda esto como `abrir_asiacif.py` y corre `python abrir_asiacif.py archivo.pdf.asiacif` (te pide la contraseña sin mostrarla; deja
el archivo al lado, sin pisar uno que exista):

```python
import getpass, os, struct, sys, unicodedata
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id

ruta = sys.argv[1]
blob = open(ruta, "rb").read()
magic, version, memoria, pasadas, carriles, sal, nonce, n = struct.unpack_from(">8sBIBB16s12sH", blob)
assert magic == b"ASIACIF1" and version == 1, "no es un archivo de Asia (versión 1)"
fin = 45 + n
clave = Argon2id(salt=sal, length=32, iterations=pasadas, lanes=carriles, memory_cost=memoria).derive(
    unicodedata.normalize("NFKC", getpass.getpass("Contraseña: ")).encode("utf-8"))
datos = AESGCM(clave).decrypt(nonce, blob[fin:], blob[:fin])          # falla si la contraseña o algo del archivo no cuadra
nombre = os.path.basename(blob[45:fin].decode("utf-8").replace("\\", "/")) or "descifrado.bin"
destino = os.path.join(os.path.dirname(os.path.abspath(ruta)), nombre)
assert not os.path.exists(destino), f"ya existe {nombre}: muévelo y vuelve a correrlo"
open(destino, "xb").write(datos)
print("Listo:", destino)
```

## El llavero

`%LOCALAPPDATA%\Asia\cifrado\llavero.asiacif` es un `.asiacif` más (su nombre interno es `llavero.json`) cifrado con tu contraseña
maestra; dentro, un JSON con etiqueta → contraseña y los nombres (no las rutas) de los archivos que la usaron. Se abre con el script
de arriba y la maestra. `llavero.asiacif.bak` es la copia del llavero anterior.

## Lo que Asia anota

- `logs/cifrado.jsonl`: evento, nombre base, tamaño, ok/fallo, motivo en una lista fija y cuántas candidatas se probaron. Nunca
  contraseñas, pistas, contenido ni rutas completas.
- `%LOCALAPPDATA%\Asia\cifrado\confidenciales.json`: huellas SHA-256 de las rutas (no del contenido) de lo que cifraste o descifraste.
  Lo que lleve esa huella, o cualquier `.asiacif`, es «confidencial»: no sale a Gemini ni a Claude, ni con autorización.

# Instalado y descargado · 8-dic-2026

Con tu permiso escrito de esa noche («CAMBIO DE REGLAS», solo la lista). Sin administrador, sin claves ni cuentas.

## 1. ezdxf (skill piloto de planos)

| Qué | Versión | Ruta | Tamaño en disco | sha256 de la rueda | Licencia |
|---|---|---|---|---|---|
| `ezdxf` (pedido) | 1.4.5 | `C:\Asia\.venv\Lib\site-packages\ezdxf` | 14 MB (rueda 1,8 MB) | `b5b637c9bdb510e2ed9d49ddd841595dbf98c0181935387c5c9b841ce8418ff1` | MIT |
| `fonttools` (dependencia obligatoria de ezdxf) | 4.69.1 | `C:\Asia\.venv\Lib\site-packages\fontTools` | 14 MB (rueda 1,9 MB) | `0bac72578753c83e902f44be7c881b8b415569da7ce815a192603729ef30eba8` | MIT |

Las otras dependencias de ezdxf (numpy, pyparsing, typing_extensions) ya estaban. Origen: pypi.org. `pip-audit` sobre
estas dos versiones: sin vulnerabilidades conocidas. Fijadas en `requirements-planos.txt`.

Desinstalar:
```powershell
.venv\Scripts\python.exe -m pip uninstall -y ezdxf fonttools
git rm requirements-planos.txt
```

## 2. nomic-embed-text (embeddings)

**No se descargó nada:** ya estaba en Ollama (`nomic-embed-text:latest`, id `0a109f422b47`, 274 MB, instalado hace
meses para la biblioteca). Desinstalarlo rompería la biblioteca; no lo hagas por esto.

## 3. Obscura (descargado, NO conectado a Asia)

| Qué | Valor |
|---|---|
| Origen | https://github.com/h4ckf0r0day/obscura/releases/tag/v0.2.8 |
| Archivo | `obscura-x86_64-windows-no-render.zip`, 44 051 635 bytes |
| sha256 del zip | `0d9be793ef74ca094019bbe9c4cecf74b0365ba4abbc69b1f3cb9b2d76484b47` (coincide con `SHA256SUMS` y con la API) |
| sha256 `obscura.exe` | `275a9872dcfd9931b868bdc170283fc861e5d2eef53cc582c2ae32eeb93b1430` |
| sha256 `obscura-worker.exe` | `576ecec41912a2af918d8ccfa258a2cdd0732c16f78290ca87cbfdcb87e8a7e9` |
| Ruta | `C:\asia_instalados\obscura\` (extraído en `v0.2.8\`) |
| Tamaño | 108 MB extraído + 42 MB del zip |
| Licencia | Apache-2.0 (copiada del mirror a `LICENSE-Apache-2.0.txt`; el zip no la trae) |

No está en el PATH ni en ningún ajuste de Asia. Solo se ejecutó contra 127.0.0.1 (OBSCURA_PRUEBA_8DIC.md).

Desinstalar: `Remove-Item -Recurse C:\asia_instalados\obscura`

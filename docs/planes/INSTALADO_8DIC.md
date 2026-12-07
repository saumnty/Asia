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

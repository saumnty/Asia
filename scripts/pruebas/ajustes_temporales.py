"""Ajustes TEMPORALES de config/settings.json para los scripts de pruebas (scripts/pruebas/bloqueN.ps1).

El respaldo y la restauración exactos (bytes) los hace _comun.ps1; esto solo fija las claves del bloque.
Nunca imprime valores: el settings puede tener claves de API.

Uso:  python -I ajustes_temporales.py <settings.json> '{"asia_2_x": true, "servidor_2x.red_local": false}'
Las claves con punto bajan por diccionarios anidados (se crean si faltan).
"""
import json
import os
import sys


def fijar(ruta, cambios):
    """Aplica `cambios` (claves con punto) sobre el JSON de `ruta`, con escritura atómica. Devuelve las claves tocadas."""
    with open(ruta, encoding="utf-8") as f:
        datos = json.load(f)
    if not isinstance(datos, dict):
        raise ValueError("settings.json no es un objeto JSON")
    tocadas = []
    for clave, valor in cambios.items():
        partes = clave.split(".")
        nodo = datos
        for parte in partes[:-1]:
            if not isinstance(nodo.get(parte), dict):
                nodo[parte] = {}
            nodo = nodo[parte]
        nodo[partes[-1]] = valor
        tocadas.append(clave)
    temporal = ruta + ".tmp"
    with open(temporal, "w", encoding="utf-8", newline="\n") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(temporal, ruta)
    return tocadas


def main(argv):
    if len(argv) != 3:
        print("uso: ajustes_temporales.py <settings.json> '<json con cambios>'", file=sys.stderr)
        return 2
    texto = sys.stdin.read() if argv[2] == "-" else argv[2]   # "-": el JSON llega por stdin (evita líos de comillas en PowerShell)
    cambios = json.loads(texto)
    if not isinstance(cambios, dict):
        print("los cambios deben ser un objeto JSON", file=sys.stderr)
        return 2
    print("Claves fijadas (solo nombres): " + ", ".join(fijar(argv[1], cambios)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

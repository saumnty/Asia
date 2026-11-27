"""Laboratorio (fase F7): correr analizadores sobre un repositorio permitido y dejar un reporte priorizado.

    from core.laboratorio import analizar
    informe = analizar(repo, engine, ask)          # corre lo instalado, normaliza y escribe el reporte
    print(informe.ruta, informe.resumen())

- Un adaptador por herramienta (adaptadores.py): detecta si está instalada, arma el comando,
  lo corre con límite de tiempo por tools/run_command.ejecutar (motor de permisos, sin shell,
  entorno sin claves) y normaliza la salida a `Hallazgo`.
- Solo repos de la lista `laboratorio_repos` (config/defaults.json; por defecto C:\\Asia).
- El reporte (docs/laboratorio/<repo>-<fecha>.md) nunca copia el valor de un secreto: de gitleaks
  y detect-secrets solo salen el tipo, el archivo y la línea, y todo mensaje pasa por
  core.secrets_filter.redact.

Estado: [sin probar]. Ver los TODO de cada módulo.
"""
from core.laboratorio.adaptadores import ADAPTADORES, Hallazgo, disponibles  # noqa: F401
from core.laboratorio.reporte import Informe, analizar, repo_permitido, repos_permitidos  # noqa: F401

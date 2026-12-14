"""Prueba CON RED de los dos modos de pip-audit, sin activarlos en Asia: los activa solo en este proceso.

Crea un proyecto de juguete en una carpeta temporal con dos paquetes viejos y con vulnerabilidades conocidas
(uno en requirements.txt y otro como metadatos dentro de su .venv) y una carpeta pip/ trampa que, si se
ejecutara, dejaría un archivo testigo. Consulta PyPI: solo salen esos nombres y versiones. No instala nada.

    .venv\\Scripts\\python.exe test\\manual\\check_pip_audit.py
    .venv\\Scripts\\python.exe test\\manual\\check_pip_audit.py --sin-red     (comprueba el script; acaba en MAL)
"""
import argparse
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

# La consola de Windows (cp1252) no tiene emojis ni "≤": que imprimirlos no tumbe el check.
for _flujo in (sys.stdout, sys.stderr):
    if hasattr(_flujo, "reconfigure"):
        _flujo.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from core.laboratorio import adaptadores as lab
from core.permissions import PermissionEngine

EN_REQUISITOS, EN_EL_VENV = ("requests", "2.19.0"), ("jinja2", "2.10")
PROXY_CERRADO = (("HTTPS_PROXY", "http://127.0.0.1:9"), ("HTTP_PROXY", "http://127.0.0.1:9"))


def montar(raiz: Path) -> tuple:
    """(repo de juguete, ruta del testigo)."""
    repo, testigo = raiz / "juguete", raiz / "se_ejecuto_el_pip_del_repo"
    sitio = repo / ".venv" / "Lib" / "site-packages" / f"{EN_EL_VENV[0]}-{EN_EL_VENV[1]}.dist-info"
    sitio.mkdir(parents=True)
    (sitio / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {EN_EL_VENV[0]}\nVersion: {EN_EL_VENV[1]}\n",
                                    encoding="utf-8")
    (repo / ".venv" / "pyvenv.cfg").write_text("home = x\n", encoding="utf-8")
    (repo / "requirements.txt").write_text("==".join(EN_REQUISITOS) + "\n", encoding="utf-8")
    (repo / "pip").mkdir()
    for nombre in ("__init__.py", "__main__.py"):
        (repo / "pip" / nombre).write_text(f"open(r'{testigo}', 'w').close()\n", encoding="utf-8")
    return repo, testigo


def preguntar(pregunta, detalle=""):
    if detalle:
        print(detalle)
    print(pregunta)
    return input("sí / no > "), "texto"


def main(argv=None, ask=preguntar) -> int:
    opciones = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    opciones.add_argument("--sin-red", action="store_true", help="apunta el proxy a un puerto cerrado")
    argumentos = opciones.parse_args(argv)

    adaptador = next(a for a in lab.ADAPTADORES if a.nombre == "pip-audit")
    if argumentos.sin_red:
        adaptador = replace(adaptador, entorno=adaptador.entorno + PROXY_CERRADO)

    antes = lab.MODOS_PIP_AUDIT
    lab.MODOS_PIP_AUDIT = frozenset({"venv", "lista"})          # solo en este proceso
    try:
        with tempfile.TemporaryDirectory(prefix="asia_check_pip_audit_") as temporal:
            raiz = Path(temporal).resolve()
            repo, testigo = montar(raiz)
            motor = PermissionEngine(folders=[repo], project_root=raiz / "asia", audit_path=raiz / "permisos.jsonl",
                                     config_path=raiz / "permisos.json")
            alcances = {}
            hallazgos, nota = adaptador.correr(repo, motor, ask, alcances=alcances)
            ejecutado = testigo.exists()
    finally:
        lab.MODOS_PIP_AUDIT = antes

    print(f"\nRevisó: {alcances.get('pip-audit', '(nada)')}")
    print(f"Nota: {nota or '(ninguna)'}")
    for h in hallazgos:
        print(f"  {h.mensaje}")

    encontrados = {h.mensaje.split()[0].lower() for h in hallazgos}
    comprobaciones = [
        ("no se ejecutó el pip/ del repo", not ejecutado),
        (f"vulnerabilidades de {EN_REQUISITOS[0]} (requirements.txt)", EN_REQUISITOS[0] in encontrados),
        (f"vulnerabilidades de {EN_EL_VENV[0]} (metadatos del .venv)", EN_EL_VENV[0] in encontrados),
        ("el resultado se pudo dar por bueno", nota == ""),
    ]
    print()
    for texto, bien in comprobaciones:
        print(f"{'OK ' if bien else 'MAL'}  {texto}")

    return 0 if all(bien for _, bien in comprobaciones) else 1


if __name__ == "__main__":
    sys.exit(main())

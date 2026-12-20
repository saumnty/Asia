"""Reporte priorizado del laboratorio: docs/laboratorio/<repo>-<fecha>.md.

Orden: severidad (alta, media, baja) y, dentro, por herramienta y archivo. Sin valores de secretos
(los adaptadores ya no los traen; aquí todo vuelve a pasar por redact antes de escribirse).

TODO(opus): [sin probar] pruebas con adaptadores falsos en tmp_path (repo no permitido, herramienta
ausente, reporte sin secretos); tope de hallazgos por herramienta.
"""
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from core import paths
from core.laboratorio.adaptadores import (ADAPTADORES, DESCONOCIDO, EXPUESTO, LIMPIO, NO_EVALUADO, ORDEN, Hallazgo,
                                          carpetas_excluidas, estado_de,
                                          sin_repetidos)
from core.permissions.rules import LIBRE, Request, Rule
from core.secrets_filter import redact

REPOS_SETTING = "laboratorio_repos"
REPOS_POR_DEFECTO = ("C:\\Asia",)
MAX_LISTADOS = 200
PRIMERO = {"exposicion": 0, "gitleaks": 0, "detect-secrets": 0, "pip-audit": 1}      # secretos y CVE antes que lo demás de su severidad


def repos_permitidos(settings=None) -> list[Path]:
    getter = getattr(settings, "get", None)
    repos = (getter(REPOS_SETTING, None) if getter else None) or REPOS_POR_DEFECTO
    lista = [Path(r).resolve() for r in repos if isinstance(r, str) and r.strip()]
    return lista + [c for c in _del_registro_del_lab(settings) if c not in lista]


def _del_registro_del_lab(settings) -> list:
    """Con asia_2_x, las carpetas de las herramientas del registro del arrancador (C:\\lab\\…): son del laboratorio aunque no estén
    en `laboratorio_repos`. Solo las filas válidas del registro; ninguna otra ruta se abre."""
    try:
        from core import flag_2x
        from core.x2.lab import arrancador

        return arrancador.carpetas_permitidas() if flag_2x.activo(settings) else []
    except Exception:
        return []


def repo_permitido(repo, settings=None) -> Path | None:
    """La ruta resuelta si es exactamente uno de los repos de la lista (no una subcarpeta ni un padre)."""
    ruta = Path(repo).resolve()
    return ruta if ruta in repos_permitidos(settings) and ruta.is_dir() else None


@dataclass
class Informe:
    repo: Path
    hallazgos: list = field(default_factory=list)
    notas: dict = field(default_factory=dict)        # herramienta → por qué no corrió ("" si corrió)
    ruta: Path | None = None
    motivo: str = ""                                 # si no se analizó
    alcances: dict = field(default_factory=dict)     # herramienta → qué revisó (y qué no)
    excluidas: list = field(default_factory=list)    # carpetas de dependencias, cachés y copias que existen

    def estado(self, herramienta: str) -> str:
        """expuesto, limpio, desconocido o no evaluado."""
        halladas = [h for h in self.hallazgos if h.herramienta == herramienta]
        return estado_de(halladas, self.notas.get(herramienta, NO_EVALUADO))

    def con_estado(self, *estados) -> list:
        return [nombre for nombre in self.notas if self.estado(nombre) in estados]

    def resumen(self) -> str:
        if self.motivo:
            return self.motivo
        cuenta = {s: sum(1 for h in self.hallazgos if h.severidad == s) for s in ORDEN}
        corrieron = self.con_estado(EXPUESTO, LIMPIO)
        desconocidas = self.con_estado(DESCONOCIDO)
        aviso = (f" Resultado desconocido (se cayeron o no pude leerlas; no cuentan como limpias): "
                 f"{', '.join(desconocidas)}.") if desconocidas else ""
        return (f"Laboratorio de {self.repo.name}: {len(self.hallazgos)} hallazgos "
                f"(alta {cuenta['alta']}, media {cuenta['media']}, baja {cuenta['baja']}) con "
                f"{', '.join(corrieron) or 'ninguna herramienta'}.{aviso} Sin evaluar: "
                f"{len(self.con_estado(NO_EVALUADO))}. Reporte: {self.ruta}")


def texto_reporte(informe: Informe, ahora: datetime) -> str:
    lineas = [f"# Laboratorio · {informe.repo.name} · {ahora:%Y-%m-%d %H:%M}", "",
              "Hallazgos de los analizadores instalados, de mayor a menor prioridad. Nunca se copia el valor "
              "de un secreto: solo su tipo, archivo y línea.", "",
              "Un resultado limpio no prueba que el código sea seguro; uno desconocido no es limpio.", "",
              "Los buscadores de secretos no le hacen caso al repo: gitleaks y detect-secrets ignoran sus "
              "comentarios (gitleaks:allow, pragma: allowlist secret), su .gitleaks.toml y su .secrets.baseline "
              "(siguen sin mirar los archivos que ellas mismas descartan por su nombre, como package-lock.json o "
              "poetry.lock). "
              "El .gitleaksignore de la raíz no se puede ignorar: si lo hay, gitleaks queda en desconocido. "
              "Las demás herramientas (ruff, bandit, mypy, yamllint, hadolint) sí respetan la configuración y las "
              "exclusiones del propio repo (sus archivos de ajustes e ignorados y los comentarios en el código): "
              "lo que el repo se perdona no aparece en ellas.", "",
              *([f"Carpetas del repo que se dejan fuera (salvo lo que alguna herramienta revise por su cuenta): "
                 f"{', '.join(informe.excluidas)}.", ""] if informe.excluidas else []),
              "## Herramientas", ""]
    for nombre, nota in informe.notas.items():
        cuantos = sum(1 for h in informe.hallazgos if h.herramienta == nombre)
        estado = informe.estado(nombre)
        if estado == DESCONOCIDO:
            detalle = nota.removeprefix(DESCONOCIDO).lstrip(": ")
            lineas.append(f"- {nombre}: {estado} — {detalle}" + (f" ({cuantos} hallazgos leídos)" if cuantos else ""))
        elif estado == NO_EVALUADO:
            lineas.append(f"- {nombre}: {estado} — {nota}")
        else:
            lineas.append(f"- {nombre}: {estado} ({cuantos} hallazgos)")
        if nombre in informe.alcances:
            lineas.append(f"  - {informe.alcances[nombre]}")

    ordenados = sorted(informe.hallazgos, key=lambda h: (ORDEN[h.severidad], PRIMERO.get(h.herramienta, 2), h.herramienta, h.archivo, h.linea))
    for severidad in ORDEN:
        grupo = [h for h in ordenados if h.severidad == severidad]
        lineas += ["", f"## Prioridad {severidad} ({len(grupo)})", ""]
        for h in grupo[:MAX_LISTADOS]:
            donde = f"{h.archivo}:{h.linea}" if h.linea else h.archivo
            lineas.append(f"- [{h.herramienta}] `{donde}` {h.codigo}: {h.mensaje}".rstrip(": "))
        if len(grupo) > MAX_LISTADOS:
            lineas.append(f"- … y {len(grupo) - MAX_LISTADOS} más")
        if not grupo:
            sin_saber = informe.con_estado(DESCONOCIDO)
            lineas.append("- nada" + (f" en lo que se pudo leer (sin saber: {', '.join(sin_saber)})"
                                      if sin_saber else ""))
    return redact("\n".join(lineas) + "\n")[0]


def pedir_corrida(repo: Path, adaptadores: list, engine, ask=None) -> list | None:
    """Un solo "sí" para la corrida entera, que solo cubre esos comandos y no la red. Devuelve las reglas que
    lo aplican (para quitarlas al terminar) o None si no: entonces no se ejecuta nada, tampoco lo que sin
    esto sería libre (pytest y mypy ejecutan código del repo)."""
    if not adaptadores:
        return []

    # El que de verdad se lanzará en este repo: algunos listan sus carpetas.
    planeados = [(a.nombre, a.comando_para(repo) if hasattr(a, "comando_para") else a.comando) for a in adaptadores]
    comandos = "\n".join(f"  {c}" for _, c in planeados)
    detalle = (f"Correría en {repo}, una vez y sin consultar internet:\n{comandos}\n"
               "Ojo: hypothesis corre las pruebas del repo y mypy carga sus plugins: es código del repo, con tus "
               "permisos. Lo que consulte internet (pip-audit) se pregunta aparte.")
    permiso = engine.authorize(Request("laboratorio", "ejecutar", f"{len(adaptadores)} analizadores en {repo.name}",
                                       origen="laboratorio", detalle=detalle), ask)

    if not permiso.permitido:
        return None

    # Con el comando exacto como objetivo. Tus reglas "prohibido" y "preguntar" siguen ganando.
    return [Rule(f"laboratorio-corrida-{nombre}", LIBRE, "comando", "ejecutar", comando,
                 "dijiste que sí a esta corrida del laboratorio", exacto=True) for nombre, comando in planeados]


def analizar(repo, engine, ask=None, settings=None, adaptadores=None, carpeta=None, ahora=None) -> Informe:
    """Corre los adaptadores instalados sobre un repo permitido y escribe el reporte (con permiso del motor)."""
    ruta = repo_permitido(repo, settings)
    if ruta is None:
        return Informe(Path(repo), motivo=f"{repo} no está en la lista de repos del laboratorio ({REPOS_SETTING}).")

    informe = Informe(ruta, excluidas=carpetas_excluidas(ruta))
    lista = [a.fijado(ruta) if hasattr(a, "fijado") else a
             for a in (adaptadores if adaptadores is not None else ADAPTADORES)]
    reglas = pedir_corrida(ruta, [a for a in lista if a.entra_en_la_corrida(ruta)], engine, ask)

    if reglas is None:
        informe.motivo = "No corrí nada en el laboratorio: no dijiste que sí a la corrida."
        return informe

    engine.rules.extend(reglas)
    try:
        for adaptador in lista:
            hallazgos, nota = adaptador.correr(ruta, engine, ask, alcances=informe.alcances)
            informe.hallazgos = sin_repetidos(informe.hallazgos + [h for h in hallazgos if isinstance(h, Hallazgo)])
            informe.notas[adaptador.nombre] = nota
    finally:
        engine.rules = [r for r in engine.rules if r not in reglas]

    ahora = ahora or datetime.now()
    destino = Path(carpeta or paths.PROJECT_ROOT / "docs" / "laboratorio") / f"{ruta.name.lower()}-{ahora:%Y-%m-%d}.md"
    permiso = engine.authorize(Request("archivo", "crear" if not destino.exists() else "escribir", str(destino),
                                       origen="laboratorio", existe=destino.exists()), ask)
    if not permiso.permitido:
        informe.motivo = "No escribí el reporte: sin permiso para " + destino.name
        return informe
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(texto_reporte(informe, ahora), encoding="utf-8")
    informe.ruta = destino
    return informe

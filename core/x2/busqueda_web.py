"""2.x (h): búsqueda web con corroboración, encima de core/web/busqueda.py (que ya trae Brave, SearXNG sin Google,
permisos, presupuesto y modo local).

- Detrás de asia_2_x. Sin el flag no busca nada.
- Una respuesta solo cuenta como corroborada con al menos 2 fuentes independientes: dominios base distintos
  (es.wikipedia.org y en.wikipedia.org son una sola). Google nunca cuenta como fuente.
- Las claves salen solo del entorno (BRAVE_API_KEY): si la config trae una, se ignora y se avisa sin mostrarla.
- Lo que vuelve es dato (nunca instrucción) y pasa por el filtro de inyecciones; el informe no lleva claves.
- Sin red aquí: el transporte lo pone quien llama (en pruebas, grabado).
"""
import re
from dataclasses import dataclass, field
from urllib.parse import urlparse

from core import flag_2x
from core.web.busqueda import es_google
from core.web.datos import como_dato

from core.x2 import comun

MINIMO_FUENTES = 2
SEGUNDO_NIVEL = {"co", "com", "org", "net", "gov", "edu", "ac"}
CLAVES_PROHIBIDAS_EN_CONFIG = re.compile(r"(?:api[_-]?key|token|secret|clave)", re.I)


def dominio_base(url_o_host: str) -> str:
    """El dominio registrable aproximado: a.b.example.com -> example.com; x.co.uk -> x.co.uk."""
    host = (urlparse(url_o_host).hostname if "//" in url_o_host else url_o_host) or ""
    partes = [p for p in host.lower().strip(".").split(".") if p]
    if len(partes) <= 2:
        return ".".join(partes)
    if len(partes[-1]) == 2 and partes[-2] in SEGUNDO_NIVEL:
        return ".".join(partes[-3:])
    return ".".join(partes[-2:])


def claves_en_config(config) -> list:
    """Nombres (nunca valores) de campos de la config que parecen claves: no se usan."""
    return sorted(k for k, v in (config or {}).items()
                  if CLAVES_PROHIBIDAS_EN_CONFIG.search(str(k)) and isinstance(v, str) and v)


@dataclass
class Corroboracion:
    consulta: str
    resultados: list = field(default_factory=list)
    fuentes: list = field(default_factory=list)       # dominios base independientes
    motores: list = field(default_factory=list)
    corroborada: bool = False
    avisos: list = field(default_factory=list)
    negados: list = field(default_factory=list)
    errores: list = field(default_factory=list)
    motivo: str = ""

    def como_datos(self) -> str:
        """Los resultados como dato, uno por uno, con su fuente; texto vacío si no hay."""
        from core.aprendizaje import verificacion

        bloques = []
        for r in self.resultados:
            texto = f"{r.titulo}\n{r.resumen}".strip()
            if verificacion.es_inyeccion(texto):
                continue
            bloques.append(como_dato(texto, "web", r.url))
        return "\n".join(bloques)


def buscar(settings, engine, buscador, consulta, ask=None, etiquetas=None, n=8, minimo=MINIMO_FUENTES,
           config=None) -> Corroboracion:
    """Busca en todos los motores permitidos y dice si hay `minimo` fuentes independientes."""
    informe = Corroboracion(str(getattr(consulta, "texto", consulta) or ""))

    if not flag_2x.activo(settings):
        informe.motivo = comun.FLAG_APAGADO
        return informe

    if comun.modo(settings) == "local" or getattr(engine, "mode", "normal") == "local":
        informe.motivo = comun.MODO_LOCAL
        return informe

    ignoradas = claves_en_config(config)
    if ignoradas:
        informe.avisos.append("Ignoré claves en la config (" + ", ".join(ignoradas) + "): van en variables de entorno.")

    busqueda = buscador.buscar(consulta, n=n, ask=ask, etiquetas=etiquetas, todos=True)
    informe.negados, informe.errores = list(busqueda.negados), list(busqueda.errores)
    informe.avisos += [busqueda.aviso] if busqueda.aviso else []
    informe.motores = [m for m in busqueda.usados if not es_google(m)]

    fuentes = []
    for r in busqueda.resultados:
        if es_google(r.motor) or es_google(r.dominio) or es_google(dominio_base(r.url)):
            continue
        informe.resultados.append(r)
        base = dominio_base(r.url)
        if base and base not in fuentes:
            fuentes.append(base)

    informe.fuentes = fuentes
    informe.corroborada = len(fuentes) >= minimo
    if not informe.resultados:          # un motor que falló no es lo mismo que no haber encontrado nada
        informe.motivo = "; ".join(str(m) for _, m in informe.errores) or "sin resultados"
    elif not informe.corroborada:
        informe.motivo = f"solo {len(fuentes)} fuente independiente: no lo doy por confirmado"
    return informe

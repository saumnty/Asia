"""/laboratorio revisar · el tipo de proyecto y lo que hace falta para uno móvil (Android / Flutter). Solo lectura.

- `detectar(carpeta)`: web, flutter, android o desconocido, por archivos del proyecto (pubspec.yaml, build.gradle, AndroidManifest.xml,
  package.json, requirements…). Un proyecto desconocido se trata como hasta hoy (código + ARTEX + Claude): no cambia lo que ya funcionaba.
- Un proyecto móvil NO ofrece ARTEX (es un pentester web). Se revisa: código + APK compilado (`--apk <ruta>` o el que haya en
  build/app/outputs) + Ghidra solo en las librerías nativas que sean tuyas + Claude, con UN veredicto y la tabla de fuentes.
- Dart AOT: en Flutter, libapp.so es el código Dart compilado y casi no se lee; libflutter.so es el motor de Flutter. Ghidra no los toca.
- Frida: «pendiente: requiere emulador/VM». No se ejecuta nada del proyecto.
"""
import json
import re
import shutil
import tempfile
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path

from core.x2.lab import adaptadores, apk as lector_apk, auditor_informe as ai, comando, ghidra_real, informe

SOLIDO, PARCIAL, HUECO = ai.SOLIDO, ai.PARCIAL, ai.HUECO
MAX_APKS = 6
MAX_PROFUNDIDAD = 5
MAX_LIBS_GHIDRA = 2
MAX_LIB_BYTES = 64 * 1024 * 1024
MOTORES = frozenset({"libflutter.so", "libapp.so", "libc++_shared.so", "libsentry.so", "libsentry-android.so", "libreactnativejni.so",
                     "libhermes.so", "libjsc.so", "libfbjni.so", "libmonodroid.so", "libunity.so", "libmain.so", "libil2cpp.so"})
ABI_PREFERIDA = ("arm64-v8a", "x86_64", "armeabi-v7a", "x86")
FRIDA_PENDIENTE = "Frida: pendiente (requiere emulador o VM). No ejecuté ni instalé el APK en ningún dispositivo."
DART_AOT = ("Dart AOT: en Flutter el código Dart queda compilado en libapp.so y Ghidra casi no lo puede leer (no hay símbolos ni .dex con tus clases). "
            "Lo que sí se ve es el manifiesto, los permisos, las firmas y el código fuente que leí aparte.")
EXTRA_MOVIL = (" Es un proyecto MÓVIL: no hay ARTEX ni evidencia dinámica de ninguna clase (Frida está pendiente). Solo tienes títulos y gravedad del "
               "código y del APK compilado; no des SÓLIDO.")


@dataclass
class Proyecto:
    tipo: str = "desconocido"
    senales: list = field(default_factory=list)

    @property
    def movil(self) -> bool:
        return self.tipo in ("flutter", "android")


def _texto(ruta: Path, tope: int = 200_000) -> str:
    try:
        if ruta.is_symlink() or not ruta.is_file():
            return ""
        return ruta.read_text(encoding="utf-8", errors="replace")[:tope]
    except OSError:
        return ""


def _dependencias(ruta: Path) -> set:
    try:
        datos = json.loads(_texto(ruta) or "{}")
    except ValueError:
        return set()
    if not isinstance(datos, dict):
        return set()
    return {str(k).lower() for bloque in ("dependencies", "devDependencies") if isinstance(datos.get(bloque), dict) for k in datos[bloque]}


def detectar(carpeta) -> Proyecto:
    c = Path(carpeta)
    flutter, android, web = [], [], []
    pubspec = _texto(c / "pubspec.yaml")

    if re.search(r"(?m)^\s*flutter\s*:|sdk\s*:\s*flutter", pubspec):
        flutter.append("pubspec.yaml con flutter")

    for g in ("build.gradle", "build.gradle.kts", "app/build.gradle", "app/build.gradle.kts", "android/app/build.gradle", "android/app/build.gradle.kts"):
        if "com.android.application" in _texto(c / g):
            android.append(f"{g} con com.android.application")
            break

    for m in ("AndroidManifest.xml", "app/src/main/AndroidManifest.xml", "android/app/src/main/AndroidManifest.xml"):
        if (c / m).is_file():
            android.append(m)
            break

    dependencias = _dependencias(c / "package.json")

    if dependencias & {"react-native", "expo", "@capacitor/android", "nativescript"}:
        android.append("package.json con react-native, expo o capacitor")
    elif (c / "package.json").is_file():
        web.append("package.json")

    if (c / "index.html").is_file():
        web.append("index.html")

    texto_py = (_texto(c / "requirements.txt") + _texto(c / "pyproject.toml")).lower()
    if (c / "manage.py").is_file() or re.search(r"\b(flask|django|fastapi|starlette|aiohttp|tornado|bottle)\b", texto_py):
        web.append("servidor web de Python")

    if re.search(r"spring-boot-starter-web|spring-webmvc|jakarta\.servlet|javax\.servlet", _texto(c / "pom.xml") + _texto(c / "build.gradle")):
        web.append("servidor web de Java")

    if (c / "composer.json").is_file() or (c / "Gemfile").is_file() and "rails" in _texto(c / "Gemfile").lower() or (c / "go.mod").is_file() \
            and re.search(r"gin-gonic|labstack/echo|gofiber|gorilla/mux", _texto(c / "go.mod")):
        web.append("servidor web (PHP, Rails o Go)")

    if flutter:
        return Proyecto("flutter", flutter + android)
    if android:
        return Proyecto("android", android)
    if web:
        return Proyecto("web", web)
    return Proyecto("desconocido", [])


# ------------------------------------------------------------------ el APK

_APK = re.compile(r"(?:^|\s)--apk(?:\s+(\"[^\"]+\"|\S+))?(?=\s|$)")


def extraer_apk(argumento: str) -> tuple:
    """(argumento sin --apk, ruta indicada o "", error)."""
    texto = str(argumento or "")
    hallado = list(_APK.finditer(texto))

    if not hallado:
        return texto, "", ""

    if len(hallado) > 1 or not hallado[0].group(1):
        return texto, "", "--apk lleva una sola ruta: /laboratorio revisar <carpeta> --apk <archivo.apk>"

    return _APK.sub(" ", texto).strip(), hallado[0].group(1).strip('"'), ""


def buscar_apks(carpeta) -> list:
    """Los .apk compilados del proyecto (flutter: build/app/outputs; android: app/build/outputs): primero release, luego el más nuevo."""
    c = Path(carpeta)
    raices = [c / "build" / "app" / "outputs", c / "app" / "build" / "outputs", c / "android" / "app" / "build" / "outputs"]
    hallados = []

    for raiz in raices:
        if not raiz.is_dir() or raiz.is_symlink():
            continue

        def recorrer(carpeta_actual, nivel):
            try:
                entradas = sorted(carpeta_actual.iterdir())
            except OSError:
                return

            for e in entradas:
                if e.is_symlink():
                    continue
                if e.is_dir() and nivel < MAX_PROFUNDIDAD:
                    recorrer(e, nivel + 1)
                elif e.is_file() and e.suffix.lower() == ".apk":
                    hallados.append(e)

        recorrer(raiz, 0)

    def clave(p):
        try:
            return ("release" not in p.name.lower() and "release" not in str(p.parent).lower(), -p.stat().st_mtime)
        except OSError:
            return (True, 0)

    return sorted(hallados, key=clave)[:MAX_APKS]


def veredicto_codigo_movil(r) -> tuple:
    graves = [h for h in r.hallazgos if h.nivel in ("alta", "media")]
    if graves:
        return PARCIAL, [f"El código tiene {len(graves)} hallazgo(s) de gravedad alta o media; en un proyecto móvil no hay ARTEX que diga si se probaron."]
    return SOLIDO, ["El código no mostró hallazgos de gravedad alta o media (una lectura estática no prueba que esté bien)."]


def veredicto_apk(a) -> tuple:
    """(veredicto, motivos) del APK ya analizado. Lo estático nunca pasa de lo que se pudo leer."""
    if a is None:
        return None
    if a.errores:
        return PARCIAL, [f"No pude leer todo el APK ({informe.seguro(a.errores[0], 120)}): lo que no se leyó no cuenta como bueno."]
    altas = [h for h in a.hallazgos if h.nivel == "alta"]
    medias = [h for h in a.hallazgos if h.nivel == "media"]
    if altas or medias:
        return PARCIAL, [f"El APK muestra {len(altas)} señal(es) altas y {len(medias)} medias (p. ej. «{informe.seguro((altas or medias)[0].texto, 100)}»)."]
    return SOLIDO, ["El APK no mostró señales altas ni medias en su manifiesto, firma y estructura (no se decompiló el código)."]


def libs_utiles(a) -> list:
    """Las librerías nativas que parecen tuyas: no el motor de Flutter o de otros marcos. Una por nombre, ABI preferida primero."""
    libs = (a.datos or {}).get("librerias_nativas") or []
    por_nombre = {}

    for ruta in sorted(libs, key=lambda x: (ABI_PREFERIDA.index(x.split("/")[1]) if len(x.split("/")) > 2 and x.split("/")[1] in ABI_PREFERIDA else 99, x)):
        base = ruta.rsplit("/", 1)[-1].lower()
        if base not in MOTORES and base not in por_nombre:
            por_nombre[base] = ruta

    return list(por_nombre.values())[:MAX_LIBS_GHIDRA]


def _extraer_lib(apk_ruta: Path, entrada: str, destino: Path):
    """Copia UNA librería del APK a la carpeta temporal (con tope de tamaño y de proporción). None si no vale."""
    with zipfile.ZipFile(apk_ruta) as z:
        info = z.getinfo(entrada)
        if info.file_size > MAX_LIB_BYTES or (info.compress_size and info.file_size / info.compress_size > lector_apk.MAX_PROPORCION):
            return None
        nombre = re.sub(r"[^A-Za-z0-9_.+-]", "_", entrada.rsplit("/", 1)[-1])[:80]
        salida = destino / nombre
        with z.open(info) as f:
            datos = f.read(MAX_LIB_BYTES + 1)
        if len(datos) > MAX_LIB_BYTES:
            return None
        salida.write_bytes(datos)
        return salida


def ghidra_en_librerias(brain, engine, ask, apk_ruta: Path, a, flutter: bool) -> tuple:
    """([líneas de resultado], [lo que quedó sin cubrir]). Ghidra pide su propio «sí» por cada librería; sin Ghidra conectado solo avisa."""
    sin = []
    util = libs_utiles(a)
    nativas = (a.datos or {}).get("librerias_nativas") or []

    if flutter and any(n.endswith("/libapp.so") for n in nativas):
        sin.append(DART_AOT)
    if not util:
        sin.append("Ghidra: el APK no trae librerías nativas tuyas que valga la pena abrir" + (" (solo las del motor de Flutter)." if flutter else "."))
        return [], sin

    runner = getattr(brain, "runner_ghidra", None) or ghidra_real.crear_runner(brain.settings)
    if runner is None:
        sin.append("Ghidra no está conectado (faltan Ghidra y el JDK portables en C:\\herramientas): no abrí " + ", ".join(u.rsplit('/', 1)[-1] for u in util) + ".")
        return [], sin

    if comando._huella(apk_ruta) != getattr(a, "huella", None):
        sin.append("El APK cambió después de leerlo: no abrí sus librerías con Ghidra.")
        return [], sin

    salidas = []
    for entrada in util:
        carpeta = Path(tempfile.mkdtemp(prefix="asia_apklib_"))
        try:
            try:
                lib = _extraer_lib(apk_ruta, entrada, carpeta)
            except (OSError, KeyError, zipfile.BadZipFile, RuntimeError, zlib.error) as error:
                sin.append(f"No pude sacar {entrada.rsplit('/', 1)[-1]} del APK ({type(error).__name__}).")
                continue
            if lib is None:
                sin.append(f"{entrada.rsplit('/', 1)[-1]} pesa demasiado o está demasiado comprimida: no la abrí.")
                continue
            texto = adaptadores.ghidra(brain, lib, engine, ask, runner)
            salidas.append(f"{entrada}: " + informe.seguro(texto, 600))
        finally:
            shutil.rmtree(carpeta, ignore_errors=True)       # la copia temporal no se queda
            if carpeta.exists():
                sin.append(f"No pude borrar la copia temporal de {entrada.rsplit('/', 1)[-1]} ({carpeta}): bórrala a mano.")

    return salidas, sin


def leer_apk(brain, engine, ask, ruta: Path) -> tuple:
    """(Analisis | None, motivo). Misma ruta de permisos y vigilancia del archivo que /laboratorio apk."""
    paso = comando.autorizar_lectura(brain, engine, ask, ruta)
    if not paso:
        return None, paso.motivo or "Sin permiso para leer el APK."
    motivo = comando.validar(ruta)
    if motivo:
        return None, motivo
    huella = comando._huella(ruta)
    try:
        if comando.detectar(ruta) != "zip":
            return None, "El archivo no es un zip: un APK lo es."
        analisis = lector_apk.analizar_archivo(ruta)
    except (OSError, ValueError, OverflowError, MemoryError, IndexError, KeyError, zipfile.BadZipFile, RuntimeError, EOFError, RecursionError, UnicodeError) as error:
        return None, f"El lector de APK falló ({type(error).__name__})."
    if huella is None or comando._huella(ruta) != huella:
        return None, "El APK cambió mientras lo leía (o no pude verificarlo): no confío en este análisis."
    analisis.huella = huella            # para comprobar que sigue siendo el mismo archivo antes de sacar una librería
    return analisis, ""


def resumen_movil(r, tipo: str, apk_analisis, ghidra_hechos: bool) -> str:
    """SOLO el resumen estructurado para la segunda opinión: títulos y gravedad del código y del APK (sin rutas, líneas ni fragmentos)."""
    from core.x2.lab import revisar

    L = ["## Código (análisis estático; solo título y gravedad)"]
    for h in [h for h in r.ordenados() if h.nivel in ("alta", "media") and h.delegable][:10]:
        titulo = revisar._RUTA.sub("", informe._dato(h.titulo, 100) or "").strip()
        L.append(f"- [{h.nivel}] {titulo or '(título quitado)'}")
    L.append(f"- hallazgos en total: {len(r.hallazgos)}; de gravedad alta o media: {len([h for h in r.hallazgos if h.nivel in ('alta', 'media')])}")
    L = ["\n".join(L)[:revisar.TOPE_CODIGO_ENVIO]]
    L.append(f"## Proyecto {tipo} (móvil): sin ARTEX ni evidencia dinámica")
    if apk_analisis is None:
        L.append("- no hay APK compilado analizado")
    else:
        for h in apk_analisis.ordenados()[:8]:
            if h.nivel in ("alta", "media"):
                L.append(f"- APK [{h.nivel}] {informe.seguro(h.texto, 120)}")
        L.append(f"- APK: {len(apk_analisis.hallazgos)} señales en total; {len(apk_analisis.errores)} errores de lectura")
    L.append(f"- Ghidra en librerías nativas: {'sí' if ghidra_hechos else 'no se usó'}")
    return "\n".join(L)[:revisar.TOPE_ENVIO]

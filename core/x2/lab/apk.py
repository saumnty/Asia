"""Lector de APK (Python estándar): el zip, el AndroidManifest binario (AXML) y la lista de .dex. Sin ejecutar nada.

Vale también para un App Bundle (.aab: todo va bajo <módulo>/) y para un APK partido empaquetado (.apks, .xapk, .apkm: un zip
con base.apk y split_config.*.apk dentro, donde las .so van aparte).

No se extrae ningún archivo a disco: solo se lee en memoria el manifiesto (con tope) y las primeras bytes de cada .dex (y, en un
paquete partido, cada APK de dentro, con tope). Un zip
puede mentir (tamaños, nombres con «..», bombas de compresión): se mira el tamaño declarado y la proporción antes de leer.
No se decompila el código: lo que hace el .dex no se ve aquí.
"""
import hashlib
import io
import re
import struct
import zipfile
import zlib
from pathlib import Path

from core.x2.lab import comun
from core.x2.lab.comun import ALTA, BAJA, INFO, MEDIA, Analisis

MAX_ENTRADAS = 20_000
MAX_MANIFIESTO = 8 * 1024 * 1024
MAX_PROPORCION = 200                 # más comprimido que esto, se avisa y no se lee
MAX_ELEMENTOS = 20_000
MAX_CADENAS = 100_000
MAX_PARTES = 40                          # APK dentro de un paquete partido que se miran
MAX_PARTE = 200 * 1024 * 1024            # y lo más que se descomprime en memoria, entre todos
LIB_APK = re.compile(r"lib/([^/]+)/[^/]+\.so")
LIB_AAB = re.compile(r"[^/]+/lib/([^/]+)/[^/]+\.so")          # <módulo>/lib/<abi>/x.so
MOTOR_FLUTTER = ("libflutter.so", "libapp.so")
BLOQUE_FIRMA_V2 = b"APK Sig Block 42"

# Permisos de Android que merecen verse (pistas; muchos programas legítimos los piden).
PERMISOS_DELICADOS = {
    "READ_SMS": "lee tus SMS", "SEND_SMS": "envía SMS (puede costar dinero)", "RECEIVE_SMS": "intercepta SMS",
    "READ_CONTACTS": "lee tus contactos", "READ_CALL_LOG": "lee el registro de llamadas", "CALL_PHONE": "llama sin abrir el marcador",
    "RECORD_AUDIO": "graba con el micrófono", "CAMERA": "usa la cámara", "ACCESS_FINE_LOCATION": "ubicación precisa",
    "ACCESS_BACKGROUND_LOCATION": "ubicación en segundo plano", "READ_EXTERNAL_STORAGE": "lee el almacenamiento",
    "WRITE_EXTERNAL_STORAGE": "escribe en el almacenamiento", "MANAGE_EXTERNAL_STORAGE": "acceso total a los archivos",
    "SYSTEM_ALERT_WINDOW": "dibuja encima de otras apps", "BIND_ACCESSIBILITY_SERVICE": "servicio de accesibilidad (lee y toca la pantalla)",
    "BIND_DEVICE_ADMIN": "administrador del dispositivo", "REQUEST_INSTALL_PACKAGES": "puede instalar otras apps",
    "RECEIVE_BOOT_COMPLETED": "arranca con el teléfono", "READ_PHONE_STATE": "lee identificadores del teléfono",
    "BIND_NOTIFICATION_LISTENER_SERVICE": "lee tus notificaciones", "QUERY_ALL_PACKAGES": "ve todas las apps instaladas",
    "USE_BIOMETRIC": "biometría", "INTERNET": "acceso a internet",
}
COMPONENTES = {"activity": "actividades", "activity-alias": "alias de actividad", "service": "servicios", "receiver": "receptores",
               "provider": "proveedores de contenido"}
TIPOS_ATRIBUTO = {0x03: "texto", 0x10: "entero", 0x11: "hex", 0x12: "bool", 0x01: "referencia"}


class AxmlError(ValueError):
    pass


def _largo8(datos, c):
    b = datos[c]
    return (((b & 0x7F) << 8) | datos[c + 1], c + 2) if b & 0x80 else (b, c + 1)


def _pool(datos, o):
    tipo, cab, tam, n, n_estilos, banderas, ini_cad, _ = struct.unpack_from("<HHIIIIII", datos, o)
    if tipo != 0x0001 or n > MAX_CADENAS:
        raise AxmlError("tabla de cadenas inválida")
    utf8 = bool(banderas & 0x100)
    fin = o + tam
    cadenas = []
    for i in range(n):
        p = o + cab + 4 * i
        if p + 4 > fin or p + 4 > len(datos):
            raise AxmlError("tabla de cadenas truncada")
        c = o + ini_cad + struct.unpack_from("<I", datos, p)[0]
        if c + 2 > len(datos):
            cadenas.append("")
            continue
        if utf8:
            _, c = _largo8(datos, c)                 # largo en caracteres
            nb, c = _largo8(datos, c)                # largo en bytes
            cadenas.append(datos[c:c + nb].decode("utf-8", "replace"))
        else:
            largo = struct.unpack_from("<H", datos, c)[0]
            c += 2
            if largo & 0x8000:
                largo = ((largo & 0x7FFF) << 16) | struct.unpack_from("<H", datos, c)[0]
                c += 2
            cadenas.append(datos[c:c + largo * 2].decode("utf-16le", "replace"))
    return cadenas, fin


def leer_axml(datos):
    """El AXML como lista de eventos: ('inicio', etiqueta, {atributo: valor}) y ('fin', etiqueta)."""
    if len(datos) < 16 or struct.unpack_from("<H", datos, 0)[0] != 0x0003:
        raise AxmlError("no es un AndroidManifest binario")
    cadenas, o = _pool(datos, 8)

    def cad(i):
        return cadenas[i] if 0 <= i < len(cadenas) else ""

    eventos = []
    while o + 8 <= len(datos) and len(eventos) < MAX_ELEMENTOS:
        tipo, cab, tam = struct.unpack_from("<HHI", datos, o)
        if tam < 8 or o + tam > len(datos):
            raise AxmlError("trozo del manifiesto con tamaño imposible")
        if tipo == 0x0102:
            nombre, a_ini, a_tam, n = struct.unpack_from("<IHHH", datos, o + 20)
            attrs = {}
            for i in range(min(n, 256)):
                p = o + 16 + a_ini + i * (a_tam or 20)
                if p + 20 > o + tam:
                    break
                ns, an, crudo, _, _, dt, dato = struct.unpack_from("<IIIHBBI", datos, p)
                if dt == 0x03 or crudo != 0xFFFFFFFF:
                    valor = cad(crudo)
                elif dt == 0x12:
                    valor = dato != 0
                elif dt == 0x10:
                    valor = struct.unpack("<i", struct.pack("<I", dato))[0]
                else:
                    valor = f"@{dato:#x}"
                attrs[cad(an)] = valor
            eventos.append(("inicio", cad(nombre), attrs))
        elif tipo == 0x0103:
            eventos.append(("fin", cad(struct.unpack_from("<I", datos, o + 20)[0])))
        o += tam
    return eventos


def analizar_manifiesto(datos, a):
    d = a.datos
    try:
        eventos = leer_axml(datos)
    except (AxmlError, struct.error, IndexError) as error:
        a.errores.append(f"manifiesto ilegible: {error}")
        return
    pila, permisos, declarados, comp, sdk = [], [], [], {k: [] for k in COMPONENTES}, {}
    app, actual = {}, None
    flutter = partido = False
    for ev in eventos:
        if ev[0] == "fin":
            if pila:
                pila.pop()
            if ev[1] in COMPONENTES:
                actual = None
            continue
        _, etiqueta, at = ev
        pila.append(etiqueta)
        nombre = str(at.get("name", ""))
        # La marca de Flutter en el manifiesto se ve aunque las .so vayan en otro APK; las de partido, que falta ese APK.
        flutter = flutter or nombre == "flutterEmbedding" or nombre.startswith("io.flutter.")
        partido = partido or at.get("isSplitRequired") is True or bool(at.get("requiredSplitTypes")) \
            or (nombre == "com.android.vending.splits.required" and at.get("value") not in (False, "false"))
        if etiqueta == "manifest":
            d["paquete"] = str(at.get("package", ""))[:200]
            d["version_codigo"] = at.get("versionCode")
            d["version_nombre"] = str(at.get("versionName", ""))[:60]
        elif etiqueta in ("uses-permission", "uses-permission-sdk-23"):
            permisos.append(str(at.get("name", ""))[:200])
        elif etiqueta == "permission":
            declarados.append(str(at.get("name", ""))[:200])
        elif etiqueta == "uses-sdk":
            sdk = {"minimo": at.get("minSdkVersion"), "objetivo": at.get("targetSdkVersion")}
        elif etiqueta == "application":
            app = at
        elif etiqueta in COMPONENTES:
            actual = {"nombre": str(at.get("name", ""))[:200], "exportado": at.get("exported"), "filtro": False,
                      "permiso": str(at.get("permission", ""))[:120]}
            comp[etiqueta].append(actual)
        elif etiqueta == "intent-filter" and actual is not None:
            actual["filtro"] = True
    d["flutter"] = d.get("flutter") or flutter
    d["partido"] = partido
    d["permisos"] = permisos
    d["permisos_declarados"] = declarados
    d["sdk"] = sdk
    d["componentes"] = comp
    d["aplicacion"] = {"depurable": app.get("debuggable") is True, "copia_de_seguridad": app.get("allowBackup"),
                       "trafico_sin_cifrar": app.get("usesCleartextTraffic")}
    if not d.get("paquete"):
        a.hallazgo(MEDIA, "el manifiesto no declara paquete")

    # exportado explícito, o implícito si tiene filtro de intención y no dice «exported=false» (Android < 12)
    expuestos = []
    for etiqueta, lista in comp.items():
        for c in lista:
            sale = c["exportado"] is True or (c["exportado"] is None and c["filtro"])
            c["exportado_efectivo"] = sale
            if sale and not c["permiso"] and etiqueta != "activity":
                expuestos.append((etiqueta, c["nombre"]))
            elif sale and not c["permiso"] and not c["filtro"]:
                expuestos.append((etiqueta, c["nombre"]))
    d["expuestos"] = expuestos
    for etiqueta, nombre in expuestos[:20]:
        a.hallazgo(MEDIA, f"{etiqueta} exportado sin permiso: {nombre} (otras apps pueden llamarlo)")
    if len(expuestos) > 20:
        a.hallazgo(INFO, f"…y {len(expuestos) - 20} componentes exportados más")
    if d["aplicacion"]["depurable"]:
        a.hallazgo(ALTA, "android:debuggable=true: se puede depurar y volcar su memoria en un teléfono")
    if d["aplicacion"]["trafico_sin_cifrar"] is True:
        a.hallazgo(MEDIA, "permite tráfico HTTP sin cifrar (usesCleartextTraffic=true)")
    if d["aplicacion"]["copia_de_seguridad"] is not False:
        a.hallazgo(BAJA, "allowBackup no está en false: sus datos pueden salir con una copia de seguridad (adb)")
    delicados = [(p, PERMISOS_DELICADOS[p.rsplit(".", 1)[-1]]) for p in permisos if p.rsplit(".", 1)[-1] in PERMISOS_DELICADOS
                 and p.rsplit(".", 1)[-1] != "INTERNET"]
    d["permisos_delicados"] = delicados
    for p, texto in delicados:
        nivel = MEDIA if p.rsplit(".", 1)[-1] in ("READ_SMS", "SEND_SMS", "RECEIVE_SMS", "BIND_ACCESSIBILITY_SERVICE", "BIND_DEVICE_ADMIN",
                                                  "REQUEST_INSTALL_PACKAGES", "MANAGE_EXTERNAL_STORAGE", "SYSTEM_ALERT_WINDOW") else BAJA
        a.hallazgo(nivel, f"permiso {p.rsplit('.', 1)[-1]}: {texto}")
    objetivo = sdk.get("objetivo")
    if isinstance(objetivo, int) and objetivo < 30:
        a.hallazgo(BAJA, f"apunta al SDK {objetivo} (viejo): omite protecciones de Android recientes")


def analizar_archivo(ruta) -> Analisis:
    ruta = Path(ruta)
    a = Analisis("apk", str(ruta), ruta.stat().st_size)
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    a.sha256 = h.hexdigest()
    d = a.datos
    try:
        z = zipfile.ZipFile(ruta)
    except (zipfile.BadZipFile, OSError) as error:
        a.errores.append(f"no se pudo abrir como zip ({type(error).__name__})")
        return a
    try:
        with z:
            _analizar_zip(z, ruta, a)
    except (RuntimeError, NotImplementedError, EOFError, zlib.error, zipfile.BadZipFile, OSError, ValueError, OverflowError) as error:
        a.errores.append(f"el zip falló al leerse ({type(error).__name__}): entrada cifrada, compresión rara o dañada")
    a.no_visto += ["código del .dex (qué hace de verdad): no se decompila ni se desensambla",
                   "recursos compilados (resources.arsc) y textos de la interfaz",
                   "validez de la firma y de quién es el certificado", "librerías nativas (.so): solo se listan"]
    if d.get("flutter"):
        a.no_visto.append("Flutter: el código de la app está compilado en libapp.so (lib/<abi>/); no lo decompilo ni lo desensamblo")
    return a


def _es_lib(nombre, aab) -> str:
    """La ABI si esa entrada es una librería nativa; si no, ""."""
    hallado = (LIB_AAB if aab else LIB_APK).fullmatch(nombre)
    return hallado.group(1) if hallado else ""


def _nativas(d, entradas):
    """entradas: (nombre a enseñar, nombre dentro de su zip, ¿es de un .aab?). Se miran TODAS, no solo las primeras MAX_ENTRADAS."""
    libs = [(mostrar, dentro, _es_lib(dentro, aab)) for mostrar, dentro, aab in entradas]
    d["librerias_nativas"] = sorted({mostrar for mostrar, _, abi in libs if abi})[:60]
    d["abis"] = sorted({abi for _, _, abi in libs if abi})
    # Flutter: su motor (libflutter.so) y el código del dueño compilado (libapp.so) van como librerías nativas, no en el .dex; sin esto el
    # informe parecía el de una app casi vacía.
    d["flutter"] = bool(d.get("flutter")) or any(
        (abi and dentro.rsplit("/", 1)[-1] in MOTOR_FLUTTER) or "assets/flutter_assets/" in dentro for _, dentro, abi in libs)


def _abrir_partes(z, a):
    """[(nombre, zip en memoria)] de los .apk que van dentro, con tope de número y de tamaño."""
    partes, total = [], 0
    dentro = [i for i in z.infolist() if i.filename.lower().endswith(".apk")]
    for info in dentro[:MAX_PARTES]:
        total += info.file_size
        if total > MAX_PARTE or (info.compress_size and info.file_size / info.compress_size > MAX_PROPORCION):
            a.no_visto.append(f"{info.filename[:60]} y siguientes: demasiado grandes (o compresión sospechosa) para abrirlos")
            break
        try:
            with z.open(info) as f:
                datos = f.read(info.file_size + 1)
            partes.append((info.filename, zipfile.ZipFile(io.BytesIO(datos))))
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError, zlib.error, ValueError):
            a.no_visto.append(f"{info.filename[:60]}: no se pudo abrir")
    return partes


def _analizar_partido(z, a) -> bool:
    """Un paquete de APK partidos: se analiza el base y se juntan las librerías de todos. False si no es uno."""
    nombres = z.namelist()
    if "AndroidManifest.xml" in nombres or not any(n.lower().endswith(".apk") for n in nombres):
        return False
    partes = _abrir_partes(z, a)
    con_manifiesto = [(n, p) for n, p in partes if "AndroidManifest.xml" in p.namelist()]
    if not con_manifiesto:
        return False

    def orden(parte):
        nombre = parte[0].rsplit("/", 1)[-1].lower()
        es_split = nombre.startswith(("split_", "config."))
        return (nombre != "base.apk", es_split, -len(parte[1].namelist()))

    base, zbase = min(con_manifiesto, key=orden)
    _analizar_zip(zbase, None, a)
    d = a.datos
    d["partes"] = [n for n, _ in partes]
    d["partido"] = False                    # las partes están aquí
    _nativas(d, [(f"{n}!{dentro}", dentro, False) for n, p in partes for dentro in p.namelist()])
    a.hallazgo(INFO, f"paquete partido: {len(partes)} APK dentro; el manifiesto y el .dex son los de {base[:60]}")
    return True


def _analizar_zip(z, ruta, a):
    d = a.datos
    if _analizar_partido(z, a):
        return
    if True:
        infos = z.infolist()
        if len(infos) > MAX_ENTRADAS:
            a.hallazgo(MEDIA, f"{len(infos)} entradas en el zip (tope {MAX_ENTRADAS}): solo miro las primeras")
            infos = infos[:MAX_ENTRADAS]
        d["entradas"] = len(infos)
        nombres = [i.filename for i in infos]
        malos = [n for n in nombres if n.startswith(("/", "\\")) or ".." in n.replace("\\", "/").split("/") or ":" in n]
        if malos:
            a.hallazgo(ALTA, f"{len(malos)} entradas con ruta peligrosa (absoluta o con «..»), como «{malos[0][:80]}»: no extraigo nada")
        repetidas = {n for n in nombres if nombres.count(n) > 1} if len(nombres) <= 5000 else set()
        if repetidas:
            a.hallazgo(MEDIA, f"entradas repetidas en el zip (truco para que dos lectores vean cosas distintas): {sorted(repetidas)[0][:60]}")

        todos = z.namelist()
        aab = "AndroidManifest.xml" not in todos and ("BundleConfig.pb" in todos or "base/manifest/AndroidManifest.xml" in todos)
        dex = []
        for info in infos:
            n = info.filename
            if n.lower().endswith(".dex"):
                cabeza = b""
                if info.file_size >= 8 and info.compress_size and info.file_size / max(info.compress_size, 1) <= MAX_PROPORCION:
                    with z.open(info) as f:
                        cabeza = f.read(8)
                valido = cabeza[:4] == b"dex\n" and cabeza[7:8] == b"\0"
                dex.append({"nombre": n, "tam": info.file_size, "version": cabeza[4:7].decode("ascii", "replace") if valido else "",
                            "cabecera_valida": valido})
                if not valido:
                    a.hallazgo(MEDIA, f"{n} no tiene una cabecera dex válida")
        d["dex"] = dex
        if not dex:
            a.hallazgo(INFO, "no hay .dex (puede ser un paquete sin código Java/Kotlin o uno con el código en otro sitio)")
        incrustados = [n for n in nombres if n.lower().endswith((".apk", ".jar", ".dex", ".elf", ".exe", ".dll")) and not n.startswith("classes")
                       and not (aab and re.fullmatch(r"[^/]+/dex/classes\d*\.dex", n))]
        if incrustados:
            a.hallazgo(MEDIA, f"lleva ejecutables o paquetes dentro ({', '.join(incrustados[:4])}): puede cargar código que el .dex principal no muestra")
        firmas = [n for n in nombres if n.upper().startswith("META-INF/") and n.upper().endswith((".RSA", ".DSA", ".EC", ".SF"))]
        d["firma"] = {"v1": bool(firmas), "v2_o_mas": False, "verificada": False}
        try:
            if ruta is not None and z.start_dir >= 16:
                with open(ruta, "rb") as f:
                    f.seek(z.start_dir - 16)
                    d["firma"]["v2_o_mas"] = f.read(16) == BLOQUE_FIRMA_V2
        except OSError:
            pass
        if not (d["firma"]["v1"] or d["firma"]["v2_o_mas"]):
            a.hallazgo(MEDIA, "sin firma visible (ni v1 en META-INF ni bloque v2): Android no la instalaría tal cual")
        else:
            a.hallazgo(INFO, "trae firma; NO la verifiqué ni sé de quién es el certificado")
        if aab:
            d["app_bundle"] = True
            a.hallazgo(INFO, "es un App Bundle (.aab): para permisos y componentes analiza el APK que sale de él")
            a.no_visto.append("manifiesto del App Bundle (va en protobuf): sin permisos ni componentes")
            _nativas(d, [(n, n, True) for n in todos])
            return
        info_m = next((i for i in infos if i.filename == "AndroidManifest.xml"), None)
        if info_m is None:
            a.hallazgo(ALTA, "no tiene AndroidManifest.xml: no es un APK normal")
        elif info_m.file_size > MAX_MANIFIESTO or (info_m.compress_size and info_m.file_size / info_m.compress_size > MAX_PROPORCION):
            a.hallazgo(ALTA, "el manifiesto declara un tamaño o una compresión absurdos: no lo leo")
            a.no_visto.append("manifiesto: no se leyó (tamaño o proporción sospechosos)")
        else:
            with z.open(info_m) as f:
                crudo = f.read(MAX_MANIFIESTO + 1)
            if len(crudo) > MAX_MANIFIESTO:
                a.hallazgo(ALTA, "el manifiesto real pesa más de lo que declaraba: no lo leo")
            else:
                analizar_manifiesto(crudo, a)
        _nativas(d, [(n, n, False) for n in todos])
        if d.get("partido") and not d["librerias_nativas"]:
            a.hallazgo(INFO, "es la parte base de un APK partido: sus .so van en split_config.<abi>.apk; analiza ese APK o el paquete "
                             "completo (.apks, .xapk, .apkm)")

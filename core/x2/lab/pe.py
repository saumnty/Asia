"""Lector PE propio (Python estándar): cabeceras, secciones, entropía, imports, exports, cadenas, firma y empaquetado.

Solo lee bytes: nunca carga ni ejecuta el archivo. Un PE hostil puede mentir sobre tamaños, conteos y RVA, así que cada
bucle tiene tope y cada lectura fuera de rango se anota en `no_visto` en vez de seguir. «Firma presente» NO es «firma
válida»: aquí no se verifica la cadena de certificados.
"""
import hashlib
import struct
from datetime import datetime, timezone
from pathlib import Path

from core.x2.lab import comun
from core.x2.lab.comun import ALTA, BAJA, INFO, MEDIA, Analisis

MAX_ARCHIVO = 256 * 1024 * 1024      # más grande: solo cabeceras por seek
MAX_SECCIONES = 96
MAX_DESCRIPTORES = 512               # DLL importadas
MAX_FUNCIONES = 6000
MAX_EXPORTS = 3000
MAX_NOMBRE = 256

MAQUINAS = {0x14c: "x86", 0x8664: "x64", 0x1c0: "ARM", 0xaa64: "ARM64", 0x200: "IA64", 0x1c4: "ARMNT"}
SUBSISTEMAS = {1: "nativo", 2: "gráfico (GUI)", 3: "consola", 5: "OS/2", 7: "POSIX", 9: "Windows CE", 10: "EFI"}
DIRECTORIOS = ("exportaciones", "importaciones", "recursos", "excepciones", "firma", "reubicaciones", "depuración",
               "arquitectura", "global", "TLS", "carga", "importaciones ligadas", "IAT", "importaciones diferidas",
               "CLR (.NET)", "reservado")
# Nombres de sección típicos de empaquetadores o protectores (sin distinguir mayúsculas).
SECCIONES_EMPAQUETADOR = {"upx0": "UPX", "upx1": "UPX", "upx2": "UPX", ".upx": "UPX", ".mpress1": "MPRESS", ".mpress2": "MPRESS",
                          ".aspack": "ASPack", ".adata": "ASPack", ".petite": "Petite", ".themida": "Themida", ".vmp0": "VMProtect",
                          ".vmp1": "VMProtect", ".enigma1": "Enigma", ".nsp0": "NsPack", ".nsp1": "NsPack", ".packed": "desconocido",
                          "pec1": "PECompact", "pec2": "PECompact", ".yp": "Y0da", ".svkp": "SVKP"}
COOKIE_PYINSTALLER = b"MEI\x0c\x0b\x0a\x0b\x0e"
# API que, juntas o solas, merecen mirarse. Es una pista, no un veredicto: muchos programas legítimos las usan.
API_SOSPECHOSAS = {
    "inyección de código": {"virtualallocex", "writeprocessmemory", "createremotethread", "ntcreatethreadex", "queueuserapc",
                            "setthreadcontext", "ntunmapviewofsection", "rtlcreateuserthread"},
    "descarga o red": {"urldownloadtofilea", "urldownloadtofilew", "internetopena", "internetopenw", "internetopenurla",
                       "internetopenurlw", "internetreadfile", "winhttpopen", "winhttpsendrequest", "wsastartup", "socket", "connect"},
    "ejecución de procesos": {"winexec", "shellexecutea", "shellexecutew", "shellexecuteexa", "shellexecuteexw", "createprocessa",
                              "createprocessw", "createprocessasusera"},
    "persistencia": {"regsetvalueexa", "regsetvalueexw", "regcreatekeyexa", "regcreatekeyexw", "createservicea", "createservicew"},
    "antidepuración": {"isdebuggerpresent", "checkremotedebuggerpresent", "ntqueryinformationprocess", "outputdebugstringa"},
    "captura de teclado o pantalla": {"setwindowshookexa", "setwindowshookexw", "getasynckeystate", "getkeystate", "getforegroundwindow",
                                      "bitblt"},
    "cifrado": {"cryptencrypt", "cryptacquirecontexta", "cryptacquirecontextw", "cryptgenkey", "bcryptencrypt"},
    "carga dinámica": {"loadlibrarya", "loadlibraryw", "getprocaddress", "loadlibraryexa", "loadlibraryexw"},
}


def _u16(d, o): return struct.unpack_from("<H", d, o)[0]
def _u32(d, o): return struct.unpack_from("<I", d, o)[0]
def _u64(d, o): return struct.unpack_from("<Q", d, o)[0]


class _Imagen:
    """El archivo y la tabla de secciones, con conversión RVA→offset acotada."""

    def __init__(self, datos, secciones):
        self.datos, self.secciones = datos, secciones

    def offset(self, rva):
        for s in self.secciones:
            tam = max(s["tam_raw"], 0) if s["tam_raw"] else 0
            if s["rva"] <= rva < s["rva"] + max(s["tam_virtual"], tam):
                desplazamiento = rva - s["rva"]
                if desplazamiento < s["tam_raw"]:
                    return s["ptr_raw"] + desplazamiento
                return None
        return rva if rva < 0x400 and rva < len(self.datos) else None      # la cabecera misma

    def texto(self, rva):
        o = self.offset(rva)
        if o is None or o >= len(self.datos):
            return None
        fin = self.datos.find(b"\0", o, o + MAX_NOMBRE)
        crudo = self.datos[o:fin if fin != -1 else o + MAX_NOMBRE]
        return crudo.decode("ascii", "replace")


def analizar_bytes(datos, ruta="", tamano_real=None) -> Analisis:
    """Analiza un PE ya leído. `tamano_real` es el tamaño en disco (por si solo se leyó una parte)."""
    a = Analisis("pe", str(ruta), tamano_real if tamano_real is not None else len(datos), hashlib.sha256(datos).hexdigest())
    d = a.datos

    if len(datos) < 0x40 or datos[:2] != b"MZ":
        a.errores.append("no empieza por «MZ»: no es un PE")
        return a

    pe_off = _u32(datos, 0x3c)
    if pe_off < 0x40 or pe_off + 24 > len(datos) or datos[pe_off:pe_off + 4] != b"PE\0\0":
        a.errores.append("e_lfanew apunta fuera del archivo o no hay firma «PE»: cabecera dañada o falsa")
        return a

    # --- COFF
    maquina, n_sec, marca, _, _, tam_opt, caract = struct.unpack_from("<HHIIIHH", datos, pe_off + 4)
    d["maquina"] = MAQUINAS.get(maquina, hex(maquina))
    d["compilado"] = _fecha(marca)
    d["dll"] = bool(caract & 0x2000)
    d["ejecutable"] = bool(caract & 0x0002)
    if marca == 0 or marca > int(datetime.now(timezone.utc).timestamp()) + 86400:
        a.hallazgo(BAJA, "la fecha de compilación es 0 o futura: el compilador la normaliza o alguien la cambió")
    if n_sec > MAX_SECCIONES:
        a.hallazgo(MEDIA, f"dice tener {n_sec} secciones (tope {MAX_SECCIONES}): solo leo las primeras")
        n_sec = MAX_SECCIONES

    # --- cabecera opcional
    op = pe_off + 24
    if tam_opt < 0x60 or op + tam_opt > len(datos):
        a.errores.append("la cabecera opcional no cabe en el archivo")
        return a
    magia = _u16(datos, op)
    pe32 = {0x10b: True, 0x20b: False}.get(magia)
    if pe32 is None:
        a.errores.append(f"magia de cabecera opcional desconocida ({hex(magia)})")
        return a
    d["formato"] = "PE32" if pe32 else "PE32+"
    d["punto_entrada_rva"] = _u32(datos, op + 16)
    d["base_imagen"] = _u32(datos, op + 28) if pe32 else _u64(datos, op + 24)
    d["tam_imagen"] = _u32(datos, op + 56)
    d["checksum"] = _u32(datos, op + 64)
    subsistema, dllcar = struct.unpack_from("<HH", datos, op + 68)
    d["subsistema"] = SUBSISTEMAS.get(subsistema, str(subsistema))
    d["mitigaciones"] = {"ASLR": bool(dllcar & 0x40), "DEP/NX": bool(dllcar & 0x100), "CFG": bool(dllcar & 0x4000),
                         "ASLR de 64 bits": bool(dllcar & 0x20)}
    if not dllcar & 0x40:
        a.hallazgo(BAJA, "sin ASLR (DYNAMIC_BASE): el binario se carga siempre en la misma dirección")
    if not dllcar & 0x100:
        a.hallazgo(BAJA, "sin DEP/NX: la pila y el montón podrían ejecutarse")

    dir_off = op + (96 if pe32 else 112)
    n_dir = min(_u32(datos, dir_off - 4), 16) if dir_off - 4 + 4 <= len(datos) else 0
    dirs = []
    for i in range(n_dir):
        if dir_off + i * 8 + 8 > op + tam_opt:
            break
        dirs.append(struct.unpack_from("<II", datos, dir_off + i * 8))
    d["directorios"] = {DIRECTORIOS[i]: {"rva": r, "tam": t} for i, (r, t) in enumerate(dirs) if t}

    # --- secciones
    tabla = op + tam_opt
    secciones = []
    presupuesto = comun.PresupuestoEntropia()
    for i in range(n_sec):
        o = tabla + i * 40
        if o + 40 > len(datos):
            a.no_visto.append(f"la tabla de secciones se corta en la sección {i + 1}")
            break
        nombre = datos[o:o + 8].rstrip(b"\0").decode("ascii", "replace")
        tam_v, rva, tam_raw, ptr_raw = struct.unpack_from("<IIII", datos, o + 8)
        car = _u32(datos, o + 36)
        trozo = b""
        if ptr_raw < len(datos):
            trozo = datos[ptr_raw:ptr_raw + min(tam_raw, len(datos) - ptr_raw)]
            if tam_raw > len(datos) - ptr_raw:
                a.hallazgo(MEDIA, f"la sección {nombre!r} dice tener {tam_raw} bytes pero el archivo se acaba antes: truncado")
        elif tam_raw:
            a.hallazgo(MEDIA, f"la sección {nombre!r} empieza fuera del archivo")
        secciones.append({"nombre": nombre, "rva": rva, "tam_virtual": tam_v, "ptr_raw": ptr_raw, "tam_raw": tam_raw,
                          "caracteristicas": car, "entropia": (presupuesto.de(trozo, (ptr_raw, tam_raw)) or 0.0) if trozo else 0.0,
                          "ejecutable": bool(car & 0x20000000), "escribible": bool(car & 0x80000000),
                          "legible": bool(car & 0x40000000), "codigo": bool(car & 0x20)})
    d["secciones"] = secciones
    if presupuesto.agotado:
        a.no_visto.append("entropía de algunas secciones: no calculada (secciones que se solapan o suman demasiados datos)")
    img = _Imagen(datos, secciones)

    # --- empaquetado: pistas independientes que se suman
    pistas = []
    for s in secciones:
        marca_emp = SECCIONES_EMPAQUETADOR.get(s["nombre"].lower())
        if marca_emp:
            pistas.append(f"sección {s['nombre']!r} típica de {marca_emp}")
        if s["ejecutable"] and s["escribible"]:
            a.hallazgo(MEDIA, f"la sección {s['nombre']!r} es escribible y ejecutable a la vez")
            pistas.append(f"{s['nombre']!r} escribible y ejecutable")
        if s["entropia"] >= 7.2 and s["tam_raw"] >= 1024:
            pistas.append(f"{s['nombre']!r} con entropía {s['entropia']} (comprimida o cifrada)")
        if s["tam_raw"] == 0 and s["tam_virtual"] >= 0x10000 and s["ejecutable"]:
            pistas.append(f"{s['nombre']!r} sin datos en disco y {s['tam_virtual']} bytes en memoria (se rellena al arrancar)")

    ep = d["punto_entrada_rva"]
    if ep and secciones:
        dueña = next((s for s in secciones if s["rva"] <= ep < s["rva"] + max(s["tam_virtual"], s["tam_raw"])), None)
        if dueña is None:
            pistas.append("el punto de entrada cae fuera de toda sección")
        else:
            d["seccion_entrada"] = dueña["nombre"]
            if dueña is secciones[-1] and len(secciones) > 1:
                pistas.append("el punto de entrada está en la última sección")
            if not dueña["ejecutable"]:
                pistas.append(f"el punto de entrada está en {dueña['nombre']!r}, que no es ejecutable")

    # --- imports
    d["imports"], d["imphash"] = _imports(a, img, dirs, pe32)
    total_imp = sum(len(v) for v in d["imports"].values())
    nombres_api = {f.lower() for v in d["imports"].values() for f in v}
    if d["imports"] and total_imp <= 6 and {"loadlibrarya", "getprocaddress"} & nombres_api and not d.get("dll"):
        pistas.append(f"solo {total_imp} importaciones, con LoadLibrary/GetProcAddress (resuelve el resto al correr)")
    elif not d["imports"] and not d["dll"] and secciones and len(dirs) > 1 and dirs[1][1] == 0:
        pistas.append("sin tabla de importaciones")
    sospechosas = {g: sorted(nombres_api & apis) for g, apis in API_SOSPECHOSAS.items() if nombres_api & apis}
    d["api_sospechosas"] = sospechosas
    for grupo, lista in sospechosas.items():
        if grupo == "carga dinámica":
            continue
        a.hallazgo(MEDIA if grupo in ("inyección de código", "persistencia") else BAJA,
                   f"importa API de {grupo}: {', '.join(lista[:6])} (pista, no prueba)")

    # --- exports
    d["exports"] = _exports(a, img, dirs)

    # --- firma (Authenticode): el offset del directorio 4 es de ARCHIVO, no RVA
    firma = dirs[4] if len(dirs) > 4 else (0, 0)
    d["firma"] = {"presente": bool(firma[1]), "tam": firma[1], "verificada": False}
    if firma[1]:
        a.hallazgo(INFO, "trae una firma Authenticode; NO la verifiqué (ni cadena de certificados ni revocación)")
    else:
        a.hallazgo(BAJA, "sin firma Authenticode")
    a.no_visto.append("validez de la firma: no se comprobó la cadena de certificados")

    # --- overlay
    fin_secciones = max((s["ptr_raw"] + s["tam_raw"] for s in secciones), default=0)
    fin_datos = len(datos)
    if firma[1] and firma[0] >= fin_secciones:
        fin_datos = min(fin_datos, firma[0])
    overlay = datos[fin_secciones:fin_datos] if fin_secciones < fin_datos else b""
    d["overlay"] = {"tam": len(overlay), "entropia": round(comun.entropia(overlay[:1 << 20]), 2) if overlay else 0.0}
    if COOKIE_PYINSTALLER in datos[-65536:] or COOKIE_PYINSTALLER in overlay[-65536:]:
        d["pyinstaller"] = True
        a.hallazgo(INFO, "lleva el cookie de PyInstaller: es un programa Python empaquetado (el código está en el overlay, comprimido); "
                         "no lo extraje")
        pistas.append("empaquetado con PyInstaller (esperable si es un programa Python)")
    elif len(overlay) > 4096 and d["overlay"]["entropia"] >= 7.2:
        pistas.append(f"overlay de {len(overlay)} bytes con entropía {d['overlay']['entropia']}")

    # --- .NET y otras pistas de contenedor
    if "CLR (.NET)" in d["directorios"]:
        d["dotnet"] = True
        a.hallazgo(INFO, "es un ensamblado .NET (CLR): el código es IL; este lector no lo decompila")
        a.no_visto.append("código IL de .NET: no se decompila")

    d["empaquetado"] = _veredicto(pistas)
    d["empaquetado_pistas"] = pistas
    if d["empaquetado"] != "no se ve":
        a.hallazgo(MEDIA if d["empaquetado"] == "probable" else BAJA,
                   f"empaquetado {d['empaquetado']}: " + "; ".join(pistas[:5]))

    # --- cadenas e indicadores
    textos, total, cortado = comun.cadenas(datos)
    d["cadenas"] = {"total": total, "muestra": textos[:40], "recortado": cortado}
    d["indicadores"] = comun.indicadores(textos)
    if d["indicadores"]["url"] or d["indicadores"]["ip"]:
        a.hallazgo(BAJA, f"cadenas con {len(d['indicadores']['url'])} URL y {len(d['indicadores']['ip'])} IP (a qué sitios podría hablar)")

    a.no_visto += ["recursos (iconos, versión, manifiesto): no se recorren", "no se desensambla ni se decompila código",
                   "lo que un empaquetador oculta (código comprimido o cifrado) no se ve sin ejecutarlo"]
    if a.tamano > len(datos):
        a.no_visto.append(f"solo leí {len(datos)} de {a.tamano} bytes")
    return a


def _veredicto(pistas):
    fuertes = [p for p in pistas if any(k in p for k in ("típica de", "entropía", "se rellena", "última sección", "fuera de toda",
                                                         "no es ejecutable", "LoadLibrary"))]
    if len(fuertes) >= 2:
        return "probable"
    return "posible" if pistas else "no se ve"


def _fecha(marca):
    try:
        return datetime.fromtimestamp(marca, timezone.utc).strftime("%Y-%m-%d")
    except (OverflowError, OSError, ValueError):
        return "ilegible"


def _imports(a, img, dirs, pe32):
    imports, hash_partes = {}, []
    if len(dirs) < 2 or not dirs[1][1]:
        return imports, ""
    base = img.offset(dirs[1][0])
    if base is None:
        a.no_visto.append("la tabla de importaciones apunta fuera del archivo")
        return imports, ""
    paso = 4 if pe32 else 8
    funciones = 0
    for i in range(MAX_DESCRIPTORES):
        o = base + i * 20
        if o + 20 > len(img.datos):
            a.no_visto.append("la tabla de importaciones se corta antes de su final")
            break
        orig, _, _, nombre_rva, primer = struct.unpack_from("<IIIII", img.datos, o)
        if not (orig or nombre_rva or primer):
            break
        dll = img.texto(nombre_rva) or "?"
        lista = imports.setdefault(dll.lower(), [])
        hilo = img.offset(orig or primer)
        while hilo is not None and funciones < MAX_FUNCIONES:
            if hilo + paso > len(img.datos):
                break
            valor = int.from_bytes(img.datos[hilo:hilo + paso], "little")
            if valor == 0:
                break
            if valor >> (paso * 8 - 1):
                lista.append(f"ord{valor & 0xFFFF}")
            else:
                nombre = img.texto((valor & 0x7FFFFFFF) + 2)
                lista.append(nombre or "?")
            funciones += 1
            hilo += paso
        else:
            if funciones >= MAX_FUNCIONES:
                a.no_visto.append(f"más de {MAX_FUNCIONES} funciones importadas: lista recortada")
                break
        base_dll = dll.lower().rsplit(".", 1)[0]
        hash_partes += [f"{base_dll}.{f.lower()}" for f in lista]
    else:
        a.no_visto.append(f"más de {MAX_DESCRIPTORES} DLL importadas: lista recortada")
    imphash = hashlib.md5(",".join(hash_partes).encode(), usedforsecurity=False).hexdigest() if hash_partes else ""
    return imports, imphash


def _exports(a, img, dirs):
    if not dirs or not dirs[0][1]:
        return []
    o = img.offset(dirs[0][0])
    if o is None or o + 40 > len(img.datos):
        a.no_visto.append("la tabla de exportaciones apunta fuera del archivo")
        return []
    n_nombres = _u32(img.datos, o + 24)
    nombres_rva = img.offset(_u32(img.datos, o + 32))
    salida = []
    if nombres_rva is None:
        return salida
    if n_nombres > MAX_EXPORTS:
        a.no_visto.append(f"{n_nombres} exportaciones con nombre: solo leo {MAX_EXPORTS}")
    for i in range(min(n_nombres, MAX_EXPORTS)):
        p = nombres_rva + i * 4
        if p + 4 > len(img.datos):
            break
        nombre = img.texto(_u32(img.datos, p))
        if nombre:
            salida.append(nombre)
    return salida


def analizar_archivo(ruta) -> Analisis:
    """Lee el archivo (con tope) y lo analiza. Nunca lo ejecuta."""
    ruta = Path(ruta)
    tam = ruta.stat().st_size
    with open(ruta, "rb") as f:
        datos = f.read(MAX_ARCHIVO)
    a = analizar_bytes(datos, ruta, tamano_real=tam)
    if tam > MAX_ARCHIVO:
        a.no_visto.append(f"el archivo pesa {tam} bytes: solo analicé los primeros {MAX_ARCHIVO}")
    return a

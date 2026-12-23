"""Constructores de archivos de prueba para el Laboratorio estático (PE, APK con AXML, firmware). Todo sale de bytes
escritos aquí: nada se descarga ni se ejecuta."""
import struct
import zipfile

CODIGO, DATOS_INI, LEER, ESCRIBIR, EJECUTAR = 0x20, 0x40, 0x40000000, 0x80000000, 0x20000000


def _alinear(n, a):
    return (n + a - 1) // a * a


def construir_pe(secciones=(), imports=None, entrada=None, overlay=b"", firma=0, car_dll=0x8160, marca=1_700_000_000,
                 pe32=False, clr=False, ordinal=False):
    """secciones: [(nombre, datos, caracteristicas[, tam_virtual])]. imports: {dll: [funciones]}. Devuelve bytes de un PE válido."""
    secciones = [list(s) for s in secciones] or [[".text", b"\x90" * 256 + b"\xc3", CODIGO | LEER | EJECUTAR]]
    if imports:
        secciones.append([".idata", b"", DATOS_INI | LEER])             # se rellena abajo con su RVA
    paso = 4 if pe32 else 8
    tam_opt = (96 if pe32 else 112) + 16 * 8
    inicio_tabla = 0x80 + 24 + tam_opt
    cabeceras = _alinear(inicio_tabla + 40 * len(secciones), 0x200)
    rvas, offs, ptr, rva = [], [], cabeceras, 0x1000
    for s in secciones:
        rvas.append(rva)
        offs.append(ptr)
        tam_v = s[3] if len(s) > 3 else len(s[1])
        rva += _alinear(max(tam_v, len(s[1]), 1), 0x1000)
        ptr += _alinear(len(s[1]), 0x200)

    dir_imp = (0, 0)
    if imports:
        i = len(secciones) - 1
        base = rvas[i]
        n = len(imports)
        desc = bytearray(20 * (n + 1))
        cuerpo = bytearray()
        pos = 20 * (n + 1)                 # relativo a la sección
        for k, (dll, funcs) in enumerate(imports.items()):
            nombre_dll = dll.encode() + b"\0"
            ilt = pos
            pos += paso * (len(funcs) + 1)
            nombres = []
            for f in funcs:
                nombres.append(pos)
                pos += 2 + len(f.encode()) + 1 + ((2 + len(f.encode()) + 1) & 1)
            nom_pos = pos
            pos += len(nombre_dll)
            bloque = bytearray(paso * (len(funcs) + 1))
            for j, (f, np_) in enumerate(zip(funcs, nombres)):
                v = (1 << (paso * 8 - 1)) | (j + 1) if ordinal else base + np_
                bloque[j * paso:(j + 1) * paso] = v.to_bytes(paso, "little")
            cuerpo += bloque
            for f in funcs:
                cuerpo += b"\0\0" + f.encode() + b"\0"
                if (2 + len(f.encode()) + 1) & 1:
                    cuerpo += b"\0"
            cuerpo += nombre_dll
            struct.pack_into("<IIIII", desc, 20 * k, base + ilt, 0, 0, base + nom_pos, base + ilt)
        secciones[i][1] = bytes(desc) + bytes(cuerpo)
        dir_imp = (base, len(secciones[i][1]))
        # recalcular offsets por si cambió el tamaño
        offs, ptr = [], cabeceras
        for s in secciones:
            offs.append(ptr)
            ptr += _alinear(len(s[1]), 0x200)

    fin = ptr
    entrada = entrada if entrada is not None else rvas[0]
    tam_imagen = rva
    dos = bytearray(0x80)
    dos[:2] = b"MZ"
    struct.pack_into("<I", dos, 0x3c, 0x80)
    coff = struct.pack("<HHIIIHH", 0x14c if pe32 else 0x8664, len(secciones), marca, 0, 0, tam_opt, 0x0102 if pe32 else 0x0022)
    opt = bytearray(tam_opt)
    struct.pack_into("<H", opt, 0, 0x10b if pe32 else 0x20b)
    struct.pack_into("<I", opt, 16, entrada)
    if pe32:
        struct.pack_into("<I", opt, 28, 0x400000)
    else:
        struct.pack_into("<Q", opt, 24, 0x140000000)
    struct.pack_into("<I", opt, 56, tam_imagen)
    struct.pack_into("<I", opt, 60, cabeceras)
    struct.pack_into("<HH", opt, 68, 3, car_dll)
    d0 = 96 if pe32 else 112
    struct.pack_into("<I", opt, d0 - 4, 16)
    if dir_imp[1]:
        struct.pack_into("<II", opt, d0 + 8, *dir_imp)
    if firma:
        struct.pack_into("<II", opt, d0 + 32, fin + len(overlay), firma)
    if clr:
        struct.pack_into("<II", opt, d0 + 14 * 8, 0x2000, 72)
    tabla = bytearray()
    for s, r, o in zip(secciones, rvas, offs):
        tam_v = s[3] if len(s) > 3 else len(s[1])
        tabla += s[0].encode().ljust(8, b"\0") + struct.pack("<IIIIIIHHI", tam_v, r, _alinear(len(s[1]), 0x200) if s[1] else 0,
                                                              o if s[1] else 0, 0, 0, 0, 0, s[2])
    cab = bytes(dos) + b"PE\0\0" + coff + bytes(opt) + bytes(tabla)
    salida = bytearray(cab.ljust(cabeceras, b"\0"))
    for s, o in zip(secciones, offs):
        salida[o:o] = b""
        if len(salida) < o:
            salida += b"\0" * (o - len(salida))
        salida += s[1].ljust(_alinear(len(s[1]), 0x200), b"\0")
    salida += overlay
    if firma:
        salida += b"\0" * firma
    return bytes(salida)


# ---------------------------------------------------------------- AXML (AndroidManifest binario)
def _cadena_utf16(texto):
    return struct.pack("<H", len(texto)) + texto.encode("utf-16le") + b"\0\0"


def construir_axml(elementos):
    """elementos: [(etiqueta, {atributo: valor})] como inicio y fin de elemento planos, en orden. Atributos con prefijo
    «android:» llevan el espacio de nombres de Android. Valores texto o ('bool', True)."""
    cadenas = ["android", "http://schemas.android.com/apk/res/android"]
    def idx(t):
        if t not in cadenas:
            cadenas.append(t)
        return cadenas.index(t)
    cuerpo = bytearray()
    cuerpo += struct.pack("<HHIIIII", 0x0100, 16, 24, 1, 0xFFFFFFFF, 0, 1)
    for etiqueta, atributos in elementos:
        if etiqueta.startswith("/"):
            cuerpo += struct.pack("<HHIIIII", 0x0103, 16, 24, 1, 0xFFFFFFFF, 0xFFFFFFFF, idx(etiqueta[1:]))
            continue
        attrs = bytearray()
        for nombre, valor in atributos.items():
            corto = nombre.split(":")[-1]
            ns = 1 if nombre.startswith("android:") else 0xFFFFFFFF
            if isinstance(valor, tuple):
                attrs += struct.pack("<IIIHBBI", ns, idx(corto), 0xFFFFFFFF, 8, 0, 0x12, 0xFFFFFFFF if valor[1] else 0)
            else:
                attrs += struct.pack("<IIIHBBI", ns, idx(corto), idx(valor), 8, 0, 0x03, idx(valor))
        cuerpo += struct.pack("<HHIIIIIHHHHHH", 0x0102, 16, 36 + len(attrs), 1, 0xFFFFFFFF, 0xFFFFFFFF,
                              idx(etiqueta), 0x14, 20, len(attrs) // 20, 0, 0, 0)
        cuerpo += attrs
    cuerpo += struct.pack("<HHIIIII", 0x0101, 16, 24, 1, 0xFFFFFFFF, 0, 1)
    # tabla de cadenas UTF-16
    bloques = [_cadena_utf16(c) for c in cadenas]
    offsets, pos = [], 0
    for b in bloques:
        offsets.append(pos)
        pos += len(b)
    datos = b"".join(bloques)
    datos += b"\0" * (-len(datos) % 4)
    cab_cadenas = 28 + 4 * len(cadenas)
    pool = struct.pack("<HHIIIIII", 0x0001, 28, cab_cadenas + len(datos), len(cadenas), 0, 0, cab_cadenas, 0)
    pool += b"".join(struct.pack("<I", o) for o in offsets) + datos
    total = 8 + len(pool) + len(cuerpo)
    return struct.pack("<HHI", 0x0003, 8, total) + pool + bytes(cuerpo)


def construir_apk(ruta, permisos=(), actividades=(), servicios=(), dex=(b"dex\n035\0" + b"\0" * 64,), extra=None, manifiesto=None,
                  paquete="com.ejemplo.juguete"):
    """Un zip con AndroidManifest.xml binario y classes.dex (de juguete: solo los bytes de la cabecera)."""
    if manifiesto is None:
        el = [("manifest", {"package": paquete})]
        for p in permisos:
            el += [("uses-permission", {"android:name": p}), ("/uses-permission", {})]
        el += [("application", {})]
        for nombre, exportado in actividades:
            el += [("activity", {"android:name": nombre, "android:exported": ("bool", exportado)}), ("/activity", {})]
        for nombre, exportado in servicios:
            el += [("service", {"android:name": nombre, "android:exported": ("bool", exportado)}), ("/service", {})]
        el += [("/application", {}), ("/manifest", {})]
        manifiesto = construir_axml(el)
    with zipfile.ZipFile(ruta, "w") as z:
        z.writestr("AndroidManifest.xml", manifiesto)
        for i, d in enumerate(dex):
            z.writestr("classes.dex" if i == 0 else f"classes{i + 1}.dex", d)
        for nombre, datos in (extra or {}).items():
            z.writestr(nombre, datos)
    return ruta

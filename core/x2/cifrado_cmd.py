"""/cifra, /descifra y /llavero (2.x, solo con asia_2_x). Cada uno recibe (brain, resto, engine, ask) y devuelve el texto de la pantalla.

Reglas que no se mueven:
- La contraseña se pide con entrada oculta (core/x2/secreto.py), nunca por la línea del chat: si algo que parece una contraseña viene
  junto a la orden, se avisa y NO se usa. No va a disco, a logs, a la memoria, al historial ni a ningún proveedor; ni a la pantalla.
- Cada cifrado, descifrado y apertura del llavero pasa por el motor de permisos: pregunta siempre, solo para ti (origen asia).
- El original no se borra sin un segundo «sí» tuyo (y una carpeta nunca se borra desde aquí).
- Nada de «recuperar contraseña»: `--recordar` prueba el llavero y hasta 20 que tú escribas; no inventa ninguna.
- Lo que se cifra o descifra queda anotado como confidencial: no sale a ningún proveedor (core/provenance.py, «cifrado»).
- Lo que Asia imprime nunca lleva contraseñas ni contenido, y no entra al historial ni a ningún modelo.
"""
import os
import re
import shlex
from pathlib import Path

from core.permissions import ESCRIBIR, Request, puente
from core.permissions.engine import BORRAR_ORIGINAL_TOOL, LLAVERO_TOOL
from core.provenance import CIFRADO, Fragment, record
from core.x2 import cifrado, cifrado_registro as registro, llavero, secreto
from core.x2.cifrado import ErrorCifrado
from core.x2.comun import puerta

CANDIDATAS_MAX = 20
LLAVERO_PRUEBAS_MAX = 50
USO_CIFRA = ("Uso: /cifra <archivo o carpeta> [--llavero <etiqueta>] · /cifra sugerir. Te pido la contraseña oculta (dos veces); "
             "el original se queda. Carpeta: la guardo como .zip cifrado (hasta 200 MB).")
USO_DESCIFRA = ("Uso: /descifra <archivo.asiacif> [--llavero [etiqueta]] [--recordar]. Te pido la contraseña oculta. "
                "Lo descifrado queda al lado; el .asiacif se queda.")
USO_LLAVERO = ("Uso: /llavero listar · /llavero agregar <etiqueta> · /llavero olvidar <etiqueta> · /llavero cerrar. Guarda las contraseñas "
               "de tus archivos cifrados bajo una contraseña maestra que no se guarda en ningún lado.")
SIN_TERMINAL = ("No tengo una terminal donde pedirte la contraseña oculta (la ventanita, la voz y las entradas redirigidas no sirven). "
                "No hice nada: ábrelo desde la terminal de Asia.")
CONTRASENA_EN_CHAT = ("Eso parece una contraseña (o algo más) escrito junto a la orden. No lo usé ni hice nada: lo que se escribe en "
                      "el chat queda en la sesión y puede llegar a un modelo. Si era una contraseña real, cámbiala. Vuelve a pedirlo "
                      "solo con la ruta; la contraseña te la pido oculta.")
NO_ENCUENTRO = "No encuentro ese archivo o carpeta. Escribe la ruta entera (entre comillas si tiene espacios)."
MALA_MAESTRA = ("No abrió: la contraseña maestra no es la correcta o el llavero se alteró. Sin la maestra nadie puede abrirlo, "
                "tampoco Asia.")
AVISO_OLVIDO = "Si olvidas la contraseña, no hay forma de recuperarlo: ni Asia ni nadie."

BANDERA = re.compile(r"(?:^|\s)--(llavero|recordar)\b(?:[ \t]+(\"[^\"]+\"|[^\s\-][^\s]*))?")
PALABRA_CLAVE = re.compile(r"(?i)\b(contrase[nñ]a|password|passwd|clave|pass|pwd|llave)\b\s*(?:es|de|=|:)?\s*\S")
FRASE = re.compile(
    r"^(?:por favor[, ]+)?(?:(?:puedes|podrias|quiero que|necesito que)\s+)?"
    r"(?P<verbo>encripta|encriptar|cifra|cifrar|desencripta|desencriptar|descifra|descifrar)\s+"
    r"(?:(?:el|la|este|esta|mi|un|una)\s+)?(?:(?:archivo|carpeta|fichero|documento)\s+)?(?P<resto>.+)$")
DESCIFRAR = {"desencripta", "desencriptar", "descifra", "descifrar"}
# Una frase solo es una orden de archivo si lo que sigue tiene forma de ruta: «cifra los datos del mes» sigue su camino.
FORMA_DE_RUTA = re.compile(r"""^["']|[\\/]|^[A-Za-z]:|\.[A-Za-z0-9]{1,8}(?:\s|$|["'])""")


# ------------------------------------------------------------ piezas

def _pedir(brain):
    return getattr(brain, "pedir_contrasena", None) or secreto.pedir


def _diario(brain):
    return getattr(brain, "diario_deshacer", None) or puente.diario()


def _llavero(brain):
    return getattr(brain, "llavero", None) or llavero.sesion()


def _marcar(nombre):
    """Lo que pasa en este turno (la orden, lo escrito, lo descifrado) no sale a ningún proveedor."""
    record(Fragment(CIFRADO, "/" + nombre))


def _carpeta_base(engine) -> Path:
    return Path(engine.folders[0]) if getattr(engine, "folders", None) else Path.cwd()


def _absoluta(texto, engine) -> Path:
    ruta = Path(os.path.expandvars(texto)).expanduser()
    return ruta if ruta.is_absolute() else _carpeta_base(engine) / ruta


def _es_de_red(texto) -> bool:
    plano = texto.strip().replace("/", "\\")
    return plano.startswith("\\\\")


def partir(resto) -> tuple:
    """(texto de la ruta, banderas {nombre: valor}) con `--llavero [etiqueta]` y `--recordar` fuera del texto."""
    banderas = {}

    def quitar(m):
        banderas[m.group(1)] = (m.group(2) or "").strip('"')
        return " "

    texto = BANDERA.sub(quitar, str(resto or "")).strip()

    if banderas.get("recordar"):                 # --recordar no lleva valor: si trae uno, es una contraseña pegada
        banderas["recordar"] = ""
        banderas["_pegada"] = True

    return texto, banderas


def localizar(texto, engine) -> tuple:
    """(Path, sobrante): la ruta que existe al principio del texto y lo que venga después (una contraseña pegada, por ejemplo).
    (None, "") si no hay ninguna. Una ruta de red no se mira."""
    texto = texto.strip()

    if not texto or _es_de_red(texto):
        return None, ""

    if texto[0] in "\"'":
        cierre = texto.find(texto[0], 1)

        if cierre > 0:
            ruta = _absoluta(texto[1:cierre], engine)
            return (ruta, texto[cierre + 1:].strip()) if ruta.exists() else (None, "")

    palabras = texto.split(" ")

    for fin in range(min(len(palabras), 40), 0, -1):
        ruta = _absoluta(" ".join(palabras[:fin]), engine)

        if ruta.exists():
            return ruta, " ".join(palabras[fin:]).strip()

    return None, ""


def entender(texto) -> str | None:
    """«encripta C:\\a.txt» → «/cifra C:\\a.txt» (y desencripta/descifra → /descifra), o None. Sin modelo: frases fijas."""
    original = " ".join(str(texto or "").split())

    if not original or original.startswith("/") or "\n" in str(texto):
        return None

    coincide = FRASE.match(_sin_acentos(original).lower())

    if not coincide:
        return None

    # Se conserva lo que escribió el usuario (mayúsculas y acentos de la ruta): solo se mira el verbo en minúsculas.
    resto = original[coincide.start("resto"):]

    if not FORMA_DE_RUTA.search(resto):
        return None
    return ("/descifra " if coincide.group("verbo") in DESCIFRAR else "/cifra ") + resto


def _sin_acentos(texto) -> str:
    from core.rag.tokens import without_accents

    return without_accents(texto)


def _preguntar(brain, engine, ask, request):
    return puerta(brain.settings, engine, request, ask)


# ------------------------------------------------------------ /cifra

def comando_cifra(brain, resto, engine, ask) -> str:
    _marcar("cifra")
    primera = str(resto or "").split(maxsplit=1)

    if not primera:
        return USO_CIFRA

    if primera[0].lower() == "sugerir":
        from core.x2 import cifrado_sugerir

        return cifrado_sugerir.comando(brain, engine, ask)

    texto, banderas = partir(resto)
    ruta, sobrante = localizar(texto, engine)

    if ruta is None:
        return NO_ENCUENTRO

    if sobrante or banderas.get("_pegada"):
        registro.anotar("cifrar", nombre=ruta, ok=False, motivo="clave_en_chat")
        return CONTRASENA_EN_CHAT

    ruta = Path(os.path.abspath(ruta))

    if ruta.is_symlink():
        return "Es un enlace: indica el archivo de verdad."

    if motivo := cifrado.no_cifrar(ruta):
        registro.anotar("cifrar", nombre=ruta, ok=False, motivo="no_cifrar")
        return f"No lo cifro: {motivo}"

    destino = cifrado.con_extension(ruta.with_name(ruta.name + ".zip") if ruta.is_dir() else ruta)

    if destino.exists():
        registro.anotar("cifrar", nombre=ruta, ok=False, motivo="existe")
        return f"Ya existe {destino.name} al lado: no lo piso. Muévelo o bórralo tú y vuelve a pedirlo."

    if ruta.is_file() and ruta.stat().st_size > cifrado.TOPE_BYTES:
        registro.anotar("cifrar", nombre=ruta, ok=False, motivo="tope")
        return cifrado._demasiado(ruta.stat().st_size)

    quien = "la carpeta" if ruta.is_dir() else "el archivo"
    paso = _preguntar(brain, engine, ask, Request(
        "archivo", "cifrar", str(ruta), nivel=ESCRIBIR, origen="asia",
        pregunta=f"¿Cifro {ruta.name}? {_como_clave(banderas, True)} y dejo {destino.name} al lado; el original se queda.",
        detalle=f"{AVISO_OLVIDO} Lo que cifras queda como confidencial: no sale a ningún proveedor."))

    if not paso:
        registro.anotar("cifrar", nombre=ruta, ok=False, motivo="negado")
        return paso.motivo or "No lo cifro."

    pedir = _pedir(brain)
    guardar_en = None

    if "llavero" in banderas:
        etiqueta = banderas["llavero"] or ruta.name
        ll, error = _abrir_llavero(brain, engine, ask)

        if ll is None:
            return error

        try:
            existente = ll.obtener(etiqueta)
        except ErrorCifrado as e:
            return str(e)

        if existente:
            clave = existente
        else:
            clave, porque = secreto.pedir_dos_veces(pedir, f"Contraseña nueva para «{etiqueta}» (no se ve; mínimo "
                                                           f"{cifrado.MIN_CONTRASENA} caracteres): ")

            if clave is None:
                return porque

        guardar_en = (ll, etiqueta)
    else:
        clave, porque = secreto.pedir_dos_veces(pedir, f"Contraseña para cifrar {ruta.name} (no se ve; mínimo "
                                                       f"{cifrado.MIN_CONTRASENA} caracteres): ")

        if clave is None:
            registro.anotar("cifrar", nombre=ruta, ok=False, motivo="cancelado")
            return porque

    try:
        hecho = cifrado.cifrar_ruta(ruta, clave)
    except ErrorCifrado as error:
        registro.anotar("cifrar", nombre=ruta, ok=False, motivo="tope" if "BitLocker" in str(error) else "otro")
        return f"No lo cifré: {error}"
    except OSError as error:
        registro.anotar("cifrar", nombre=ruta, ok=False, motivo="otro")
        return f"No lo cifré: no pude leer o escribir un archivo ({type(error).__name__})."

    registro.registrar_confidencial(ruta, hecho.destino)
    registro.anotar("cifrar", nombre=ruta, tamano=hecho.claro, ok=True)
    aviso_llavero = ""
    huella_original = _huella(ruta)

    if guardar_en:
        ll, etiqueta = guardar_en

        try:
            ll.guardar(etiqueta, clave, ruta.name)
            aviso_llavero = f" La contraseña quedó en el llavero con la etiqueta «{etiqueta}»."
        except (ErrorCifrado, OSError) as error:
            aviso_llavero = f" No pude guardarla en el llavero ({error}): apúntala tú, porque sin ella no se abre."

    clave = None
    resumen = (f"Listo: {hecho.destino.name} ({_tamano(hecho.tamano)}). Comprobé que se abre con tu contraseña.{aviso_llavero} "
               f"{AVISO_OLVIDO}")
    return resumen + _ofrecer_borrar(brain, engine, ask, ruta, hecho, quien, huella_original)


def _como_clave(banderas, cifrando=False) -> str:
    """Cómo se consigue la contraseña, para la pregunta: con --llavero sale del llavero (y solo se pide oculta si falta)."""
    if "llavero" in banderas:
        return ("La contraseña sale de tu llavero (si esa etiqueta no existe todavía, te la pido oculta)" if cifrando
                else "La contraseña sale de tu llavero")

    return "Te pido la contraseña oculta"


def _huella(ruta):
    import hashlib

    try:
        return hashlib.sha256(ruta.read_bytes()).hexdigest() if ruta.is_file() else None
    except OSError:
        return None


def _ofrecer_borrar(brain, engine, ask, ruta, hecho, quien, huella_original=None) -> str:
    """El original se queda; solo un archivo (nunca una carpeta) se borra y solo con otro «sí» tuyo."""
    journal = _diario(brain)

    if not ruta.is_file():
        journal.record_write(journal.new_id(), hecho.destino, False, origen="asia")
        return f" La carpeta original se queda: bórrala tú cuando hayas comprobado el .zip cifrado. /deshacer quita el .asiacif."

    paso = _preguntar(brain, engine, ask, Request(
        BORRAR_ORIGINAL_TOOL, "borrar", str(ruta), origen="asia", existe=True,
        pregunta=f"Cifré {ruta.name} y comprobé que se abre. ¿Borro el original?",
        detalle="En un SSD, en OneDrive o en una copia, borrar no lo hace irrecuperable. El .asiacif se queda."))

    if paso:
        if huella_original is None or _huella(ruta) != huella_original:
            journal.record_write(journal.new_id(), hecho.destino, False, origen="asia")
            return " El original cambió mientras esperaba tu respuesta: no lo borro (el .asiacif tiene la versión anterior)."

        try:
            ruta.unlink()
        except OSError as error:
            journal.record_write(journal.new_id(), hecho.destino, False, origen="asia")
            return f" No pude borrar el original ({type(error).__name__}); se queda."

        registro.anotar("borrar_original", nombre=ruta, ok=True)
        # Sin entrada en /deshacer: deshacer quitaría la única copia que queda.
        return " Original borrado (en un SSD o en una copia sincronizada puede quedar rastro)."

    journal.record_write(journal.new_id(), hecho.destino, False, origen="asia")
    return " El original se queda. /deshacer quita el .asiacif."


def _tamano(n) -> str:
    return f"{n / 1024:.1f} KB" if n < 1024 * 1024 else f"{n / (1024 * 1024):.1f} MB"


# ------------------------------------------------------------ /descifra

def comando_descifra(brain, resto, engine, ask) -> str:
    _marcar("descifra")

    if not str(resto or "").strip():
        return USO_DESCIFRA

    texto, banderas = partir(resto)
    ruta, sobrante = localizar(texto, engine)

    if ruta is None:
        return NO_ENCUENTRO

    if sobrante or banderas.get("_pegada"):
        registro.anotar("descifrar", nombre=ruta, ok=False, motivo="clave_en_chat")
        return CONTRASENA_EN_CHAT

    ruta = Path(os.path.abspath(ruta))

    if not ruta.is_file() or ruta.is_symlink() or not cifrado.es_cifrado(ruta):
        return "Eso no es un archivo cifrado por Asia (.asiacif)."

    try:
        cab = cifrado.leer_cabecera(cifrado.leer_inicio(ruta))
    except (ErrorCifrado, OSError) as error:
        return f"No lo abro: {error}"

    paso = _preguntar(brain, engine, ask, Request(
        "archivo", "descifrar", str(ruta), nivel=ESCRIBIR, origen="asia",
        pregunta=f"¿Descifro {ruta.name}? Escribo {cifrado.nombre_seguro(cab['nombre'])} (sin cifrar) al lado; el .asiacif se queda.",
        detalle=f"{_como_clave(banderas)}. Lo descifrado queda en el disco sin protección y como confidencial: no sale a ningún proveedor."))

    if not paso:
        registro.anotar("descifrar", nombre=ruta, ok=False, motivo="negado")
        return paso.motivo or "No lo descifro."

    candidatas, error = _candidatas(brain, engine, ask, banderas, ruta)

    if candidatas is None:
        return error

    try:
        hecho, probadas = cifrado.descifrar_ruta_con(ruta, candidatas)
    except ErrorCifrado as e:
        registro.anotar("descifrar", nombre=ruta, ok=False, motivo="alterado")
        return f"No lo abro: {e}"
    except OSError as e:
        registro.anotar("descifrar", nombre=ruta, ok=False, motivo="otro")
        return f"No lo descifré: no pude leer o escribir un archivo ({type(e).__name__})."

    if hecho is None:
        registro.anotar("descifrar" if "recordar" not in banderas else "recordar", nombre=ruta, ok=False, candidatas=probadas,
                        motivo="mala_clave" if probadas else "cancelado")
        return _no_se_pudo(banderas, probadas)

    registro.registrar_confidencial(hecho.destino, ruta)
    registro.anotar("recordar" if "recordar" in banderas else "descifrar", nombre=ruta, tamano=hecho.claro, ok=True,
                    candidatas=probadas if "recordar" in banderas else None)
    journal = _diario(brain)
    journal.record_write(journal.new_id(), hecho.destino, False, origen="asia")
    return (f"Listo: {hecho.destino.name} (sin cifrar) quedó al lado. El .asiacif se queda. Ahora ese archivo está en claro: "
            "bórralo cuando termines. /deshacer lo quita.")


def _no_se_pudo(banderas, probadas) -> str:
    if "recordar" in banderas:
        del_llavero = min(banderas.get("_del_llavero", 0), probadas)
        origen = (f" ({del_llavero} del llavero y {probadas - del_llavero} que escribiste)" if del_llavero else "")
        return (f"Probé {probadas} contraseña{'s' if probadas != 1 else ''}{origen} (solo las que me diste; las vacías no cuentan) y ninguna lo abre. "
                "No se puede abrir. Sin la contraseña, nadie puede, tampoco Asia: no hago listas, variaciones ni fuerza bruta.")

    if probadas == 0:
        return "No hice nada: no me diste ninguna contraseña."

    return cifrado.MALA_CLAVE + " Prueba otra vez, o con --recordar si quieres probar varias."


def _candidatas(brain, engine, ask, banderas, ruta) -> tuple:
    """(iterable de contraseñas, "") o (None, mensaje). Perezoso: una entrada oculta por candidata."""
    pedir = _pedir(brain)
    llaves = []

    # Con --recordar, el llavero solo se prueba si ya existe (no se crea uno para esto).
    if "llavero" in banderas or ("recordar" in banderas and _llavero(brain).existe()):
        ll, error = _abrir_llavero(brain, engine, ask)

        if ll is not None:
            try:
                if banderas.get("llavero"):
                    unica = ll.obtener(banderas["llavero"])
                    llaves = [unica] if unica else []

                    if not llaves:
                        return None, "El llavero no tiene esa etiqueta."
                else:
                    llaves = [c for _, c in ll.todas()][:LLAVERO_PRUEBAS_MAX]
            except ErrorCifrado as e:
                return None, str(e)
        elif "llavero" in banderas:
            return None, error

    banderas["_del_llavero"] = len(llaves)

    if "recordar" in banderas:
        return _de_recordar(pedir, llaves), ""

    if llaves:
        return llaves, ""

    uno = pedir(f"Contraseña de {ruta.name} (no se ve): ")

    if uno is None:
        return None, SIN_TERMINAL if not _hay_terminal(brain) else "No hice nada: no me diste ninguna contraseña."

    return [uno], ""


def _hay_terminal(brain) -> bool:
    return getattr(brain, "pedir_contrasena", None) is not None or _stdin_es_terminal()


def _stdin_es_terminal() -> bool:
    import sys

    try:
        return bool(sys.stdin.isatty())
    except (AttributeError, ValueError):
        return False


def _de_recordar(pedir, del_llavero):
    """Primero las del llavero, luego hasta 20 que escribas tú (ocultas). Nada generado por Asia."""
    yield from del_llavero

    for numero in range(1, CANDIDATAS_MAX + 1):
        texto = pedir(f"Candidata {numero} de {CANDIDATAS_MAX} (la que recuerdes; vacía para terminar): ")

        if not texto:
            return

        yield texto


# ------------------------------------------------------------ /llavero

def _abrir_llavero(brain, engine, ask, obligatorio=True) -> tuple:
    """(Llavero abierto, "") o (None, motivo). Pregunta (una vez por apertura) y pide la maestra oculta."""
    ll = _llavero(brain)

    if ll.abierto:
        return ll, ""

    pedir = _pedir(brain)
    crear = not ll.existe()
    accion = "crear" if crear else "abrir"
    paso = _preguntar(brain, engine, ask, Request(
        LLAVERO_TOOL, accion, "llavero", nivel=ESCRIBIR, origen="asia",
        pregunta="¿Creo tu llavero? Te pido una contraseña maestra, que no se guarda en ningún lado." if crear
        else "¿Abro tu llavero de contraseñas? Te pido la maestra oculta; se cierra solo a los 10 minutos.",
        detalle="Si pierdes la maestra, pierdes el llavero entero: sin ella nadie lo abre. Escríbela en papel y guárdala en casa."
        if crear else "Nunca muestro las contraseñas guardadas; solo las etiquetas."))

    if not paso:
        return None, paso.motivo or "No abro el llavero."

    try:
        if crear:
            maestra, porque = secreto.pedir_dos_veces(pedir, "Contraseña maestra nueva (no se ve; mínimo 8 caracteres): ")

            if maestra is None:
                return None, porque

            ll.crear(maestra)
            registro.anotar("llavero_crear", ok=True)
        else:
            maestra = pedir("Contraseña maestra (no se ve): ")

            if maestra is None:
                registro.anotar("llavero_abrir", ok=False, motivo="cancelado")
                return None, SIN_TERMINAL if not _hay_terminal(brain) else "No hice nada: no me diste la maestra."

            ll.abrir(maestra)
            registro.anotar("llavero_abrir", ok=True)
    except ErrorCifrado as error:
        registro.anotar("llavero_crear" if crear else "llavero_abrir", ok=False, motivo="mala_clave")
        return None, MALA_MAESTRA if str(error) == cifrado.MALA_CLAVE else str(error)
    except OSError as error:
        return None, f"No pude leer o escribir el llavero ({type(error).__name__})."
    finally:
        maestra = None

    return ll, ""


def comando_llavero(brain, resto, engine, ask) -> str:
    _marcar("llavero")

    try:
        partes = shlex.split(str(resto or ""), posix=True)
    except ValueError:
        return USO_LLAVERO

    accion = partes[0].lower() if partes else "listar"

    if accion == "cerrar" and len(partes) == 1:
        _llavero(brain).cerrar()
        registro.anotar("llavero_cerrar", ok=True)
        return "Llavero cerrado: la maestra y su contenido se olvidaron de la memoria."

    if accion == "listar" and len(partes) == 1:
        ll, error = _abrir_llavero(brain, engine, ask)

        if ll is None:
            return error

        etiquetas = ll.etiquetas()

        if not etiquetas:
            return "Tu llavero está vacío. /llavero agregar <etiqueta> guarda una contraseña."

        lineas = [f"- {e}: {', '.join(a) if a else '(sin archivos anotados)'}" for e, a in etiquetas]
        return "Etiquetas del llavero (nunca muestro las contraseñas):\n" + "\n".join(lineas)

    if accion in ("agregar", "olvidar") and len(partes) == 2:
        return _cambiar_llavero(brain, engine, ask, accion, partes[1])

    if accion in ("agregar", "olvidar") and len(partes) > 2:
        return CONTRASENA_EN_CHAT

    return USO_LLAVERO


def _cambiar_llavero(brain, engine, ask, accion, etiqueta) -> str:
    try:
        etiqueta = llavero.etiqueta_valida(etiqueta)
    except ErrorCifrado as error:
        return str(error)

    ll, error = _abrir_llavero(brain, engine, ask)

    if ll is None:
        return error

    paso = _preguntar(brain, engine, ask, Request(
        LLAVERO_TOOL, accion, "llavero", nivel=ESCRIBIR, origen="asia",
        pregunta=(f"¿Guardo una contraseña en el llavero con la etiqueta «{etiqueta}»?" if accion == "agregar"
                  else f"¿Olvido «{etiqueta}» del llavero? Los archivos cifrados con esa contraseña dejarían de tener cómo abrirse."),
        detalle="Se pide oculta." if accion == "agregar" else "No se puede deshacer."))

    if not paso:
        return paso.motivo or "No cambio el llavero."

    try:
        if accion == "olvidar":
            if not ll.olvidar(etiqueta):
                return f"No hay ninguna etiqueta «{etiqueta}»."

            registro.anotar("llavero_olvidar", ok=True)
            return f"Olvidé «{etiqueta}»."

        clave, porque = secreto.pedir_dos_veces(_pedir(brain), f"Contraseña para «{etiqueta}» (no se ve; mínimo "
                                                               f"{cifrado.MIN_CONTRASENA} caracteres): ")

        if clave is None:
            return porque

        ll.guardar(etiqueta, clave)
        clave = None
    except (ErrorCifrado, OSError) as error:
        registro.anotar("llavero_agregar" if accion == "agregar" else "llavero_olvidar", ok=False, motivo="otro")
        return f"No lo cambié: {error if isinstance(error, ErrorCifrado) else type(error).__name__}"

    registro.anotar("llavero_agregar", ok=True)
    return f"Guardé la contraseña de «{etiqueta}» en el llavero."

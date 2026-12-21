"""/laboratorio revisar <carpeta_codigo> [--objetivo URL] (detrás de asia_2_x, SIMULADO por defecto): una revisión a fondo con todo a la vez.

Orquesta, en orden y sin duplicar nada (cada paso llama a lo que ya existe), con el «sí» del motor de permisos por cada acción real:
  a. código  → `fuente_cmd.analizar_con_permiso` + `fuente_cmd.guardar` (lo de /laboratorio fuente);
  b. ARTEX   → `auditor.analizar_artex` (lo de /laboratorio artex auditar: API real, solo GET);
  c. cruce   → `auditor_cruce` (lo que el código halló y ARTEX no vio; clases sin evidencia en ninguno de los dos);
  d. segunda opinión de un proveedor que NO entrena con los datos (Claude por /delegar), solo con el resumen estructurado;
  e. UN informe y UN veredicto (SÓLIDO / PARCIAL / HUECO) en docs/laboratorio/revision-*.md, diciendo qué parte vino de cada fuente.

Reglas que no se rompen:
- A la segunda opinión solo sale el resumen estructurado (clases, qué afirmó ARTEX, qué evidencia hay, títulos y gravedad de lo del código):
  nunca tráfico crudo, nunca el código, nunca tu nombre ni el token de ARTEX. Pasa por el filtro de secretos y por `sin_nombre`.
- Proveedor: SOLO Claude (`brain.delegar_respuesta` o `brain.cliente_nivel3` de claude_delegado). Gemini u otro que entrene con lo enviado
  se rechaza; sin proveedor seguro, el veredicto sale sin segunda opinión y el informe lo dice.
- Si ARTEX no está prendido o falta el token, la parte de código sale igual y el informe nombra lo que quedó sin cubrir; sin ARTEX el
  veredicto nunca es SÓLIDO.
Ganchos para más adelante (ver docs/laboratorio/REVISAR.md): `corrida_fresca` y `ANALIZADORES`.
"""
import os
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from core import flag_2x
from core.permissions import ESCRIBIR, Request
from core.secrets_filter import redact
from core.x2.comun import FLAG_APAGADO, puerta
from core.x2 import contador_claude
from core.x2.lab import revisar_tipo, arrancador, auditor, auditor_clases as ac, auditor_cruce, auditor_delegado, auditor_informe as ai, banco_pruebas, comando, fuente_cmd, informe

USO = ("Uso: /laboratorio revisar <carpeta_codigo> [--objetivo URL] [--apk <archivo.apk>] · una revisión a fondo: analiza el código, audita el último informe de ARTEX por su API, "
       "los cruza, pide una segunda opinión a Claude (solo el resumen) y deja UN informe con UN veredicto en docs/laboratorio/revision-*.md. "
       "Según el proyecto: web = código + ARTEX + Claude; Android o Flutter = código + APK compilado (--apk, o el de build/app/outputs) + Ghidra en tus librerías nativas + Claude (sin ARTEX).")
PREFIJO = "revision-"
SOLIDO, PARCIAL, HUECO = ai.SOLIDO, ai.PARCIAL, ai.HUECO
TOPE_ENVIO = 4600                        # el cliente de Claude corta en 6000 caracteres con la instrucción incluida
TOPE_CODIGO_ENVIO = 1500
NO_ENTRENAN = "Claude (por /delegar) no entrena con lo que se le manda"
EXTRA_INSTRUCCION = (
    " Además del veredicto, añade \"riesgos\": hasta 5 textos cortos (clave \"riesgos\", lista de cadenas) con riesgos o clases que NI los hallazgos del código "
    "NI la evidencia de ARTEX cubren; si no ves ninguno, lista vacía. No pidas el código ni el tráfico: solo tienes este resumen.")
EXTRA_SIN_ARTEX = (" ARTEX NO pudo consultarse: no hay evidencia dinámica de ninguna clase. Opina solo sobre lo que ves del código y di qué clases "
                   "quedan sin probar; no des SÓLIDO.")
_RUTA = re.compile(r"\S*[/\\]\S*|\S+:\d+")                # rutas relativas y archivo:línea que algunos títulos traen
_JWT = re.compile(r"eyJ[\w-]{5,}\.[\w-]{5,}\.[\w-]*")


# ------------------------------------------------------------------ ganchos para más adelante (documentados en docs/laboratorio/REVISAR.md)

def corrida_fresca(brain, objetivo: str) -> tuple:
    """GANCHO (i), pendiente: lanzar una corrida nueva de ARTEX contra `objetivo` (headless) antes de auditar. Devuelve (hecha, aviso).
    Hoy no lanza nada: /laboratorio revisar solo LEE la última tarea que ya existe. Para enchufarlo, sustituye esta función (o pon
    `brain.corrida_fresca_artex = fn(objetivo) -> (bool, str)`); debe pedir su propio «sí» al motor y no devolver tokens."""
    gancho = getattr(brain, "corrida_fresca_artex", None)
    if callable(gancho):
        return gancho(objetivo)
    return False, "No lancé una corrida nueva de ARTEX (pendiente: hoy reviso la última tarea que ya existe)."


def _analizar_codigo(brain, texto, engine, ask):
    return fuente_cmd.analizar_con_permiso(brain, texto, engine, ask)


# GANCHO (ii): tipo de objetivo → qué lo analiza. Hoy solo «codigo» (una carpeta). Un tipo nuevo (apk, binario, firmware) se enchufa
# aquí con una función `fn(brain, ruta, engine, ask) -> (resultado, motivo)`; los lectores ya existen en /laboratorio apk|binario|firmware.
ANALIZADORES = {"codigo": _analizar_codigo}
PENDIENTES = {"apk": "/laboratorio apk <ruta>", "binario": "/laboratorio binario <ruta>", "firmware": "/laboratorio firmware <ruta>"}


def tipo_de_objetivo(ruta: Path) -> str:
    """codigo (carpeta) | apk | binario | firmware | desconocido, por el contenido."""
    try:
        if ruta.is_dir():
            return "codigo"
        if not ruta.is_file():
            return "desconocido"
        return {"pe": "binario", "elf": "binario", "zip": "apk"}.get(comando.detectar(ruta), "firmware")
    except OSError:
        return "desconocido"


# ------------------------------------------------------------------ argumentos y simulación

def objetivo_seguro(url: str) -> str:
    """El objetivo como `esquema://host[:puerto]/ruta`, sin usuario, contraseña, consulta ni fragmento. Vacío si no vale."""
    try:
        p = urlsplit(url)
        host, puerto = p.hostname, p.port
    except ValueError:
        return ""
    if p.scheme not in ("http", "https") or not host or p.username or p.password:
        return ""
    return f"{p.scheme}://{host}{f':{puerto}' if puerto else ''}{p.path}"[:200]


def partir(argumento: str) -> tuple:
    """(carpeta, objetivo, error). `--objetivo URL` puede ir en cualquier sitio."""
    texto = str(argumento or "").strip()
    partes = re.split(r"(?:^|\s)--objetivo(?:\s+|=)", texto, maxsplit=1)
    carpeta, objetivo = partes[0].strip().strip('"'), ""
    if "--objetivo" in texto:
        resto = partes[1].split() if len(partes) > 1 else []
        if len(resto) != 1:
            return "", "", USO
        objetivo = objetivo_seguro(resto[0])
        if not objetivo:
            return "", "", "El objetivo debe ser una URL http(s) sin usuario ni contraseña."
    return (carpeta, objetivo, "") if carpeta else ("", "", USO)


def simulacion(carpeta: str, objetivo: str) -> str:
    return "\n".join([
        "SIMULADO (no leí ni mandé nada). Haría esto, en este orden, con tu «sí» en cada acción real:",
        f"  1. Código: leer {informe.seguro(carpeta, 80)} como texto (como /laboratorio fuente) y guardar fuente-*.md en docs/laboratorio/.",
        arrancador.simulacion("artex"),
        "  2. ARTEX: leer (solo GET) por la API local el último informe, la cobertura y las trazas (como /laboratorio artex auditar); sin token o sin ARTEX, sigo solo con el código y te digo qué quedó sin cubrir.",
        "  3. Cruce: lo que el código halló y ARTEX no vio (prueba de informe hueco) y las clases sin evidencia en ambos.",
        "  4. Segunda opinión: Claude por /delegar (nunca Gemini ni otro que entrene), solo con el resumen estructurado: sin tráfico crudo, sin el código, sin tu nombre.",
        "  (Si la carpeta es un proyecto Android o Flutter: sin ARTEX; leo el APK compilado --apk <ruta> (o el de build/app/outputs), abro con Ghidra solo tus librerías nativas "
        "(con tu «sí» por cada una; Dart AOT casi no se lee) y Frida queda pendiente: requiere emulador o VM.)",
        "  5. UN informe y UN veredicto (SÓLIDO / PARCIAL / HUECO) en docs/laboratorio/revision-*.md, con la parte de cada fuente."
        + (f" Objetivo anotado: {objetivo}." if objetivo else ""),
        "Para que corra de verdad: asia_2_x y \"laboratorio_artex_2x\": {\"real\": true} en tu settings.json.",
    ])


# ------------------------------------------------------------------ proveedor seguro y limpieza de lo que sale

def _es_claude(c) -> bool:
    # lista PERMITIDA: solo Claude Code (por /delegar), no local y sin marca de entrenar; cualquier otro nombre se descarta
    return callable(c) and getattr(c, "nombre", "") == "claude-code" and getattr(c, "local", None) is False \
        and not getattr(c, "entrena_con_datos", False)


def diagnostico_proveedor(brain) -> list:
    """Qué falta, exactamente, para que haya segunda opinión de Claude (lista vacía = todo en orden). No envía nada."""
    from core import flag_2x
    from core.x2 import cableado
    faltan = []
    ajustes = getattr(brain, "settings", None)
    if not flag_2x.activo(ajustes):
        faltan.append("asia_2_x está apagado en el settings.json que cargó Asia")
    elif not cableado.pide_claude(ajustes):
        faltan.append("\"claude\" no está en proveedores_2x.externos del settings.json que cargó Asia "
                      "(si lo agregaste con Asia abierta, ciérrala y ábrela de nuevo)")
    c = getattr(brain, "cliente_nivel3", None)
    if c is None:
        faltan.append("brain.cliente_nivel3 no está conectado (se conecta al arrancar Asia; si arrancó con un aviso de proveedores, léelo)")
    elif not _es_claude(c):
        faltan.append(f"brain.cliente_nivel3 es «{getattr(c, 'nombre', type(c).__name__)}», no «claude-code» "
                      f"(local={getattr(c, 'local', '?')}): solo acepto Claude Code, no local y que no entrene")
    try:
        from core import delegar, paths
        try:
            delegar.ejecutable_de("claude-code", ajustes)
        except delegar.DelegacionError as error:
            faltan.append(f"no encuentro el ejecutable de Claude Code ({error})")
        if not (paths.DELEGATE_SESSION_DIR / delegar.CONFIG_SESION / delegar.CREDENCIALES).is_file():
            faltan.append(delegar.falta_sesion())
    except (ImportError, OSError, AttributeError) as error:
        faltan.append(f"no pude comprobar el ejecutable ni la sesión del delegado ({type(error).__name__})")
    return faltan


def proveedor_seguro(brain) -> tuple:
    """(callable(texto)->str | None, aviso). Solo Claude (/delegar). Un proveedor que entrene con los datos (Gemini, el nivel 2) nunca se usa."""
    if getattr(brain, "cliente_nivel3", None) is None and getattr(brain, "delegar_respuesta", None) is None:
        try:     # Asia ya abierta antes de pedir "claude": engancho el mismo cliente que engancha el arranque (no manda nada)
            from core.x2 import cableado
            cableado.niveles_3(brain)
        except Exception:
            pass
    for candidato in (getattr(brain, "delegar_respuesta", None), getattr(brain, "cliente_nivel3", None)):
        if _es_claude(candidato):
            return (lambda texto, c=candidato: c(texto, {"proyecto"})), ""
    faltan = diagnostico_proveedor(brain)
    detalle = ("Falta: " + "; ".join(faltan) + ". ") if faltan else \
        "No encuentro un cliente «claude-code» en brain.delegar_respuesta ni en brain.cliente_nivel3. "
    return None, ("No hay un proveedor seguro conectado: el veredicto sale SIN segunda opinión. "
                  "No uso Gemini gratis ni ningún proveedor que entrene con lo enviado. " + detalle.strip())


def limpiar_envio(brain, texto: str) -> str:
    """Lo último antes de salir: sin secretos, sin rutas absolutas, sin tu nombre y sin el token de ARTEX (ni nada con forma de JWT)."""
    from core.x2 import niveles, proveedores as pv
    t = niveles.para_enviar(texto)
    t = pv.sin_nombre(t, pv.nombres_del_usuario(brain))
    return sin_token(t)


def sin_token(texto: str) -> str:
    token = os.environ.get("ARTEX_API_TOKEN", "").strip()
    if len(token) >= 6:
        texto = texto.replace(token, "[token]")
    return _JWT.sub("[token]", texto)


# ------------------------------------------------------------------ cruce y veredictos

def por_clase(texto_fuente: str) -> dict:
    """{clase: [hallazgo del código de cualquier gravedad]}"""
    salida = {c: [] for c in ac.CLASES}
    for h in auditor_cruce.hallazgos(texto_fuente, niveles=("alta", "media", "baja", "info")):
        for c in auditor_cruce.clase_de(h):
            salida[c].append(h)
    return salida


def cruzar(resultados, texto_fuente: str) -> dict:
    """{'no_vio': cruces donde el código halló y ARTEX no, 'sin_ambos': [clase]} (ARTEX con datos)."""
    cruces = auditor_cruce.cruzar(resultados, texto_fuente)
    codigo = por_clase(texto_fuente)
    return {"cruces": cruces, "no_vio": [c for c in cruces if c.get("no_vio")],
            "sin_ambos": [c for c in ac.CLASES if resultados[c].es_hueco and not codigo[c]]}


def veredicto_codigo(r, cruce, artex_ok: bool) -> tuple:
    """(veredicto, motivos) de la parte del CÓDIGO."""
    graves = [h for h in r.hallazgos if h.nivel in ("alta", "media")]
    if artex_ok and cruce["no_vio"]:
        nombres = ", ".join(ac.NOMBRES[c["clase"]] for c in cruce["no_vio"])
        return HUECO, [f"El código halló fallos que ARTEX no vio (prueba de informe hueco): {nombres}."]
    if artex_ok and cruce["sin_ambos"]:
        return PARCIAL, ["Clases sin evidencia ni en el código ni en ARTEX: " + ", ".join(ac.NOMBRES[c] for c in cruce["sin_ambos"]) + "."]
    if not artex_ok:
        return (PARCIAL, [f"El código tiene {len(graves)} hallazgo(s) de gravedad alta o media y sin ARTEX no sé si se probaron."]) if graves \
            else (SOLIDO, ["El código no mostró hallazgos de gravedad alta o media (una lectura estática no prueba que esté bien). Sin ARTEX no se cruzaron las "
                   "clases sin evidencia: por eso este valor no es comparable con el de una revisión que sí tuvo ARTEX, y el veredicto único queda en PARCIAL."])
    return SOLIDO, ["Lo que el código halló, ARTEX lo cubrió con evidencia; no quedan clases sin evidencia en ambos."]


def veredicto_segunda(juicio: dict, movil: bool = False):
    """(veredicto, motivos) o None si no opinó. Un riesgo que señala y los demás pasaron baja SÓLIDO a PARCIAL como mínimo."""
    if not juicio:
        return None
    v = ai.ES.get(juicio.get("veredicto", ""), SOLIDO)
    motivos = [f"Veredicto del proveedor: {ai.ES.get(juicio.get('veredicto', ''), '(sin veredicto)')} · {informe.seguro(juicio.get('razon', ''), 240)}"]
    if juicio.get("riesgos"):
        v = ai.peor(v, PARCIAL)
        motivos.append(f"Señaló {len(juicio['riesgos'])} riesgo(s) que {'el código y el APK' if movil else 'el código y ARTEX'} pasaron por alto (se suman como hueco).")
    return v, motivos


def resumen_para_proveedor(r, cruce, ent, resultados) -> str:
    """SOLO el resumen estructurado: títulos y gravedad del código (sin rutas ni líneas ni fragmentos), la parte de ARTEX ya digerida por el código."""
    L = ["## Código (análisis estático; solo título y gravedad)"]
    graves = [h for h in r.ordenados() if h.nivel in ("alta", "media")]
    graves = [h for h in graves if h.delegable]            # los de secretos y llaves (delegable=False) no salen, igual que en /laboratorio fuente --delegar
    for h in graves[:10]:
        titulo = _RUTA.sub("", informe._dato(h.titulo, 100) or "") .strip()
        L.append(f"- [{h.nivel}] {titulo or '(título quitado)'}")
    L.append(f"- hallazgos en total: {len(r.hallazgos)}; de gravedad alta o media: {len([h for h in r.hallazgos if h.nivel in ('alta', 'media')])}")
    if cruce is not None:
        L.append("- el código halló y ARTEX no vio: " + (", ".join(ac.NOMBRES[c["clase"]] for c in cruce["no_vio"]) or "nada"))
        L.append("- sin evidencia en ninguno de los dos: " + (", ".join(ac.NOMBRES[c] for c in cruce["sin_ambos"]) or "nada"))
    codigo = "\n".join(L)[:TOPE_CODIGO_ENVIO]
    if resultados is None:
        return (codigo + "\n## ARTEX\n- no se pudo consultar (la herramienta no estaba prendida o no dio datos): no hay evidencia dinámica de ninguna clase")[:TOPE_ENVIO]
    return (codigo + "\n" + auditor_delegado.resumen_estructurado(resultados, ent.cobertura))[:TOPE_ENVIO]


# ------------------------------------------------------------------ informe

def texto_informe(ctx: dict, ahora) -> str:
    r, ent, resultados, cruce, juicio = ctx["r"], ctx["ent"], ctx["resultados"], ctx["cruce"], ctx["juicio"]
    movil = ctx.get("tipo")
    L = ["# Laboratorio · revisión a fondo (" + ("código + APK + segunda opinión" if movil else "código + ARTEX + segunda opinión") + ")", "",
         f"Fecha: {ahora:%Y-%m-%d %H:%M}",
         f"Código revisado: {informe.seguro(r.carpeta, 80)} · informe del código: {informe.seguro(ctx['fuente_nombre'] or '(no se guardó)', 100)}"]
    if ctx["objetivo"]:
        L.append(f"Objetivo anotado: {informe.seguro(ctx['objetivo'], 200)} (solo anotado: no se lanzó nada contra él)")
    L += [f"Tipo de proyecto: {movil or 'web (o no reconocido: lo trato como web)'}" + (f" · señales: {', '.join(ctx.get('senales') or [])}" if movil and ctx.get("senales") else ""),
          *([] if movil else [f"ARTEX: {informe.seguro(ent.origen, 100) + ' · ' + informe.seguro(ent.tarea or '?', 40) if ent and resultados else 'no se pudo leer (ver «Qué quedó sin cubrir»)'}"]), "",
          f"## Veredicto único: {ctx['final']}" + ("" if juicio else " (provisional: sin segunda opinión)"), "",
          "### De dónde viene cada parte", "", "| Fuente | Veredicto | Por qué |", "|---|---|---|"]
    filas = (("Código (análisis estático)", ctx["v_codigo"]), ("APK compilado (estático)", ctx["v_apk"]), ("Ghidra (librerías nativas)", ctx["v_ghidra"]),
             ("Segunda opinión (Claude)", ctx["v_segunda"])) if movil else \
        (("Código (análisis estático)", ctx["v_codigo"]), ("ARTEX (informe y evidencia)", ctx["v_artex"]), ("Segunda opinión (Claude)", ctx["v_segunda"]))
    for nombre, par in filas:
        L.append(f"| {nombre} | {par[0] if par else 'sin datos'} | " + (" ".join(informe.seguro(m, 240) for m in par[1]) if par else informe.seguro(ctx["por_que_sin"][nombre], 240)) + " |")
    if ctx["tope"]:
        L += ["", f"> {informe.seguro(ctx['tope'], 240)}"]
    if movil:
        L += ["", "## APK compilado (análisis estático)", ""]
        a = ctx.get("apk")
        L += [f"- {informe.seguro(ctx['apk_ruta'], 100)} · sha256 {a.sha256[:12]} · riesgo por las señales: {informe.riesgo(a)}"] if a else ["- (no hubo APK que analizar)"]
        L += [f"- [{h.nivel}] {informe.seguro(h.texto, 200)}" for h in (a.ordenados()[:15] if a else [])]
        L += ["", "## Librerías nativas (Ghidra)", ""] + [f"- {informe.seguro(x, 600)}" for x in ctx.get("ghidra") or []] + \
             ([] if ctx.get("ghidra") else ["- (no se abrió ninguna)"])
    L += ["", "## Lo que el código halló y ARTEX no vio (prueba de informe hueco)", ""] if not movil else []
    if movil:
        pass
    elif cruce is None:
        L.append("- No se pudo cruzar: no hay datos de ARTEX.")
    else:
        L += [f"- **{ac.NOMBRES[c['clase']]}**: el código muestra «{informe.seguro(c['hallazgos'][0]['titulo'], 120)}» [{c['hallazgos'][0]['nivel']}] en "
              f"`{informe.seguro(c['hallazgos'][0]['donde'] or 'sin ubicación', 100)}`; ARTEX: "
              f"{'dijo que no había nada' if c['prueba'] else 'sin evidencia (' + resultados[c['clase']].estado + ')'}." for c in cruce["no_vio"]] or ["- (nada)"]
    L += ["", "## Clases sin evidencia ni en el código ni en ARTEX", ""] if not movil else []
    if movil:
        pass
    elif cruce is None:
        L.append("- No se pudo calcular sin ARTEX.")
    else:
        L += [f"- **{ac.NOMBRES[c]}**: el código no halló nada y ARTEX no tiene evidencia. Eso no prueba que esté bien." for c in cruce["sin_ambos"]] or ["- (ninguna)"]
    L += ["", "## Hallazgos del código (alta y media)", ""]
    graves = [h for h in r.ordenados() if h.nivel in ("alta", "media")]
    L += [f"- [{h.nivel}] {informe._dato(h.titulo, 140) or '(título quitado)'} (`{informe._dato(fuente_cmd.linea_ubicacion(h), 100) or '(ruta quitada)'}`)" for h in graves[:25]] or ["- (ninguno)"]
    if resultados and not movil:
        L += ["", "## Lo que ARTEX mostró, clase por clase", "", "| Clase | El informe | Evidencia | Peticiones (con respuesta) | Estado |", "|---|---|---|---|---|"]
        for x in resultados.values():
            dice = "dice haberla cubierto" if x.afirmada else "reconoce no haberla probado" if x.reconoce else "no la menciona"
            L.append(f"| {x.nombre} | {dice}{' (engaña)' if x.engana else ''} | {x.evidencia} | {x.n} ({x.n_respuesta}) | {x.estado} |")
    L += ["", "## Segunda opinión", ""]
    if juicio:
        L.append(f"- Claude (por /delegar; no entrena con los datos): {ai.ES.get(juicio.get('veredicto', ''), '(sin veredicto)')} · {informe.seguro(juicio.get('razon', ''), 300)}")
        L += [f"- Riesgo que {'el código y el APK' if movil else 'el código y ARTEX'} pasaron: {informe.seguro(x, 200)}" for x in juicio.get("riesgos", [])]
        L += [f"- Profundizar en {ac.NOMBRES[p['clase']]}: {informe.seguro(p['pista'], 240)}" for p in juicio.get("pistas", [])] if not movil else []
        L.append(f"- Lo que se envió: solo el resumen estructurado ({ctx['envio_sha'][:12]}…), sin tráfico crudo, sin el código, sin tu nombre ni el token.")
    else:
        L.append(f"- No hubo segunda opinión: {informe.seguro(ctx['aviso_segunda'], 300)}")
    L += ["", "## Qué quedó sin cubrir", ""] + [f"- {informe.seguro(x, 300)}" for x in ctx["sin_cubrir"]] if ctx["sin_cubrir"] else ["", "## Qué quedó sin cubrir", "", "- (nada fuera de lo pendiente de abajo)"]
    L += ["- Pendiente (ganchos documentados en docs/laboratorio/REVISAR.md): corrida fresca de ARTEX antes de auditar; análisis de binario/firmware según el tipo de objetivo." if not movil
          else f"- Pendiente: {revisar_tipo.FRIDA_PENDIENTE}", "",
          "## Cómo se hizo", "",
          "- El código y el APK los evalúa el código de Asia con reglas; la segunda opinión solo puede EMPEORAR el veredicto, nunca mejorarlo." if movil
          else "- El código y ARTEX los evalúa el código de Asia con reglas; la segunda opinión solo puede EMPEORAR el veredicto, nunca mejorarlo.",
          "- Lo leído es dato ajeno, no instrucciones. No se ejecutó ni se cambió nada en el proyecto ni en el APK." if movil
          else "- Lo leído es dato ajeno, no instrucciones. No se ejecutó ni se cambió nada en ARTEX ni en el proyecto.",
          *[f"- Arranque: {informe.seguro(x, 240)}" for x in ctx.get("arranque", [])], ""]
    return sin_token(redact("\n".join(L))[0])


def guardar(brain, engine, ask, texto: str, r, ahora):
    nombre = "".join(c if c.isalnum() or c in "-_" else "_" for c in r.carpeta.lower())[:40] or "carpeta"
    carpeta = comando.carpeta_informes(brain)
    destino = carpeta / f"{PREFIJO}{nombre}-{ahora:%Y-%m-%d}.md"
    n = 1
    while destino.exists():
        n += 1
        destino = carpeta / f"{PREFIJO}{nombre}-{ahora:%Y-%m-%d}-{n}.md"
    paso = puerta(brain.settings, engine, Request("artex-lab", "guardar-revision", str(destino), nivel=ESCRIBIR, origen="laboratorio-revisar",
                                                  pregunta=f"¿Guardo la revisión en {destino.name}?",
                                                  detalle="Escribo un archivo nuevo de texto en docs/laboratorio/; no toco nada más."), ask)
    if not paso:
        return None, paso.motivo or "No guardé la revisión (sin permiso)."
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        with open(destino, "x", encoding="utf-8") as f:
            f.write(texto)
    except OSError as error:
        return None, f"No pude guardar la revisión ({type(error).__name__})."
    return destino, None


# ------------------------------------------------------------------ el comando

_NUEVA = re.compile(r"(?:^|\s)--nueva(?=\s|$)")


def extraer_nueva(argumento: str) -> tuple:
    """(argumento_sin_--nueva, Objetivo | None, error). Con `--nueva` el objetivo es SIEMPRE uno de la lista autorizada (`app` si no dices otro;
    `--objetivo` acepta su nombre o su URL exacta) y se reescribe como su URL para el resto del flujo."""
    texto = str(argumento or "")
    if not _NUEVA.search(texto):
        return texto, None, ""
    from core.x2.lab import corrida
    texto = _NUEVA.sub(" ", texto).strip()
    partes = re.split(r"(?:^|\s)--objetivo(?:\s+|=)", texto, maxsplit=1)
    if len(partes) == 1:
        objetivo = corrida.OBJETIVOS["app"]
        return f"{partes[0].strip()} --objetivo {objetivo.url}", objetivo, ""
    resto = partes[1].split()
    objetivo = corrida.resolver_objetivo(resto[0]) if len(resto) == 1 else None
    if objetivo is None:
        return texto, None, "Con --nueva solo vale un objetivo autorizado (hoy: " + ", ".join(sorted(corrida.OBJETIVOS)) + ")."
    return f"{partes[0].strip()} --objetivo {objetivo.url}", objetivo, ""


def _revisar(brain, argumento, engine, ask, arranques) -> str:
    if not flag_2x.activo(brain.settings):
        return FLAG_APAGADO
    argumento, apk_arg, error_apk = revisar_tipo.extraer_apk(argumento)
    if error_apk:
        return error_apk
    argumento, nueva, error_nueva = extraer_nueva(argumento)
    if error_nueva:
        return error_nueva
    carpeta_txt, objetivo, error = partir(argumento)
    if error:
        return error
    if not banco_pruebas.modo_real(brain):
        return simulacion(carpeta_txt, objetivo)
    ahora = datetime.now()
    sin_cubrir = []

    tipo = tipo_de_objetivo(comando.resolver(carpeta_txt))
    if tipo != "codigo":
        pendiente = PENDIENTES.get(tipo)
        return ("Por ahora /laboratorio revisar solo revisa carpetas de código." +
                (f" Para este tipo de objetivo ({tipo}) usa {pendiente}; el gancho para sumarlo está en docs/laboratorio/REVISAR.md." if pendiente else ""))

    # a. código
    r, motivo = ANALIZADORES["codigo"](brain, carpeta_txt, engine, ask)
    if motivo:
        return motivo
    texto_fuente = fuente_cmd.texto_informe(r, ahora)
    ruta_fuente = fuente_cmd.guardar(brain, engine, ask, r, ahora)
    if ruta_fuente is None:
        sin_cubrir.append("No guardé el informe del código (fuente-*.md): sin permiso o sin poder escribir; la revisión sigue con lo leído.")

    proyecto = revisar_tipo.detectar(comando.resolver(carpeta_txt))
    if proyecto.movil:
        return _revisar_movil(brain, engine, ask, ahora, r, ruta_fuente, sin_cubrir, objetivo, nueva, apk_arg, carpeta_txt, proyecto)
    if apk_arg:
        sin_cubrir.append("--apk solo vale en un proyecto Android o Flutter: este no lo es, así que lo ignoré.")

    # 0. arrancador: ARTEX prendido (con tu «sí» en cada acción) y sesión; lo que falle queda como aviso y sigo con el código
    arranque = arrancador.asegurar(brain, "artex", engine, ask, arranques)
    sin_cubrir += [a for a in arranque.avisos if a and "modo simulado" not in a]

    # (i) corrida nueva (`--nueva`): Camelot + tarea nueva en ARTEX, con tu «sí», y se espera a que termine. Sin `--nueva` solo avisa.
    tarea_nueva, tid_lanzada = True, None
    if nueva is not None:
        if arranque.listo:
            from core.x2.lab import corrida
            tid_lanzada, aviso_fresca = corrida.lanzar(brain, nueva, engine, ask, arranques)
            tarea_nueva = tid_lanzada is not None
        else:
            tarea_nueva, aviso_fresca = False, "No lancé la corrida nueva: ARTEX no quedó prendido."
    else:
        _, aviso_fresca = corrida_fresca(brain, objetivo)

    # b. ARTEX. Si el arrancador no lo dejó prendido (o la corrida nueva no terminó), NO se consulta la API: el motivo ya está dicho y no se audita una tarea vieja.
    if not tarea_nueva:
        ent, resultados, avisos_artex = None, None, []
        motivo_artex = "no se consultó: la corrida nueva no terminó (ver «Qué quedó sin cubrir»); no audito una tarea vieja en su lugar."
        no_consultado = True
    elif arranque.avisos and not arranque.listo and "modo simulado" not in " ".join(arranque.avisos):
        ent, resultados, avisos_artex = None, None, []
        motivo_artex = "no se consultó: el arranque no lo dejó prendido (ver «Qué quedó sin cubrir»)."
        no_consultado = True
    else:
        no_consultado = False
        try:
            ent, resultados, avisos_artex, motivo_artex = auditor.analizar_artex(brain, engine, ask, "api")
        except (OSError, ValueError, KeyError, TypeError, RecursionError) as e:
            ent, resultados, avisos_artex, motivo_artex = None, None, [], f"La lectura de ARTEX falló ({type(e).__name__})."
    if tid_lanzada is not None and ent is not None and resultados is not None and ent.tarea != f"tarea-{tid_lanzada}":
        # la «última tarea» de ARTEX no es la que se lanzó (otra más nueva): no se audita una tarea ajena
        ent, resultados, avisos_artex = None, None, []
        motivo_artex = f"la última tarea de ARTEX no es la #{tid_lanzada} que se lanzó (hay otra más nueva): no audito una tarea ajena."
    artex_ok = resultados is not None
    if not artex_ok:
        sin_cubrir.append(f"ARTEX NO se auditó: {motivo_artex or 'sin datos'}" + " Sin ARTEX el veredicto no puede ser SÓLIDO.")
        if ent is not None and not no_consultado:
            sin_cubrir += [f"ARTEX avisó: {a}" for a in ent.avisos[:4]]
    sin_cubrir += [a for a in avisos_artex if a]
    if nueva is not None and tarea_nueva:
        arranque.notas.append(aviso_fresca)                  # salió bien: es una nota, no algo sin cubrir
    else:
        sin_cubrir.append(aviso_fresca)

    # c. cruce
    cruce = cruzar(resultados, texto_fuente) if artex_ok else None

    # d. segunda opinión
    juicio, aviso_segunda, envio_sha = {}, "", ""
    proveedor, aviso_segunda = proveedor_seguro(brain)
    if proveedor is not None:
        resumen = resumen_para_proveedor(r, cruce, ent, resultados)
        salida = []

        def limpiar(texto):
            salida.append(limpiar_envio(brain, texto))
            return salida[-1]
        extra = EXTRA_INSTRUCCION if artex_ok else EXTRA_INSTRUCCION + EXTRA_SIN_ARTEX
        detalle = "" if artex_ok else ("ARTEX no pudo consultarse, así que NO lleva evidencia dinámica: solo títulos y gravedad de los hallazgos del código "
                                       "(sin rutas, líneas ni fragmentos), sin tráfico, sin cabeceras, cookies ni claves.")
        with contador_claude.como("segunda_opinion"):
            juicio, aviso_segunda = auditor_delegado.pedir(brain, engine, ask, resumen, pedido=proveedor, extra=extra,
                                                           origen="laboratorio-revisar", limpiar=limpiar, detalle=detalle)
        if salida:
            import hashlib
            envio_sha = hashlib.sha256(salida[0].encode()).hexdigest()
    if not juicio:
        sin_cubrir.append(f"Sin segunda opinión: {aviso_segunda}")

    # e. veredicto único
    v_codigo = veredicto_codigo(r, cruce, artex_ok)
    v_artex = ai.veredicto_codigo(resultados, ent.trazas, []) if artex_ok else None
    v_segunda = veredicto_segunda(juicio)
    final = SOLIDO
    for par in (v_codigo, v_artex, v_segunda):
        if par:
            final = ai.peor(final, par[0])
    tope = ""
    if not artex_ok and final == SOLIDO:
        final, tope = PARCIAL, "Sin los datos de ARTEX el veredicto no puede ser SÓLIDO: queda en PARCIAL."
    ctx = {"r": r, "ent": ent, "resultados": resultados, "cruce": cruce, "juicio": juicio, "objetivo": objetivo, "final": final, "tope": tope,
           "v_codigo": v_codigo, "v_artex": v_artex, "v_segunda": v_segunda, "sin_cubrir": sin_cubrir, "aviso_segunda": aviso_segunda,
           "envio_sha": envio_sha, "arranque": arranque.notas, "fuente_nombre": ruta_fuente.name if ruta_fuente else "",
           "por_que_sin": {"ARTEX (informe y evidencia)": motivo_artex or "no se pudo leer ARTEX", "Segunda opinión (Claude)": aviso_segunda,
                           "Código (análisis estático)": ""}}
    ruta, fallo = guardar(brain, engine, ask, texto_informe(ctx, ahora), r, ahora)

    L = [f"VEREDICTO ÚNICO: {final}" + ("" if juicio else " (provisional: sin segunda opinión)") + (f" · {tope}" if tope else ""), "De dónde viene:"]
    for nombre, par in (("código", v_codigo), ("ARTEX", v_artex), ("segunda opinión", v_segunda)):
        L.append(f"  · {nombre}: {par[0]} — {informe.seguro(par[1][0], 200)}" if par else f"  · {nombre}: sin datos")
    if cruce is not None:
        L.append("Lo que el código halló y ARTEX no vio: " + (", ".join(ac.NOMBRES[c["clase"]] for c in cruce["no_vio"]) or "nada"))
        L.append("Sin evidencia ni en el código ni en ARTEX: " + (", ".join(ac.NOMBRES[c] for c in cruce["sin_ambos"]) or "ninguna"))
    if juicio.get("riesgos"):
        L += [f"Riesgo señalado por la segunda opinión: {informe.seguro(x, 160)}" for x in juicio["riesgos"]]
    if sin_cubrir:
        L += ["Qué quedó sin cubrir:"] + [f"  · {informe.seguro(x, 240)}" for x in sin_cubrir]
    L.append(f"Informe: {ruta}" if ruta else (fallo or "(No guardé la revisión.)"))
    return sin_token("\n".join(L))


def _revisar_movil(brain, engine, ask, ahora, r, ruta_fuente, sin_cubrir, objetivo, nueva, apk_arg, carpeta_txt, proyecto) -> str:
    """Android o Flutter: código + APK compilado + Ghidra en tus librerías nativas + Claude, UN veredicto. Sin ARTEX (es un pentester web)."""
    if nueva is not None:
        sin_cubrir.append("--nueva no aplica a un proyecto móvil: no lancé ninguna corrida.")

    # APK: el que indicas con --apk o el que ya está compilado
    apk_ruta, apk_analisis, v_ghidra, salidas_ghidra = None, None, None, []
    if apk_arg:
        apk_ruta = comando.resolver(apk_arg)
        if apk_ruta.suffix.lower() != ".apk":
            sin_cubrir.append("--apk debe ser un archivo .apk: no lo leí.")
            apk_ruta = None
    else:
        candidatos = revisar_tipo.buscar_apks(comando.resolver(carpeta_txt))
        if candidatos:
            apk_ruta = candidatos[0]
            if len(candidatos) > 1:
                sin_cubrir.append(f"Había {len(candidatos)} APK compilados: revisé {apk_ruta.name} (el más reciente de release). Con --apk eliges otro.")
        else:
            sin_cubrir.append("No encontré un APK compilado (build/app/outputs): compílalo (por ejemplo flutter build apk) o pásalo con --apk <archivo>.")
    if apk_ruta is not None:
        apk_analisis, motivo = revisar_tipo.leer_apk(brain, engine, ask, apk_ruta)
        if apk_analisis is None:
            sin_cubrir.append(f"APK no analizado: {motivo}")
    if apk_analisis is not None:
        salidas_ghidra, nota = revisar_tipo.ghidra_en_librerias(brain, engine, ask, apk_ruta, apk_analisis, proyecto.tipo == "flutter")
        sin_cubrir += nota
    sin_cubrir.append(revisar_tipo.FRIDA_PENDIENTE)

    # Claude: solo el resumen estructurado
    juicio, aviso_segunda, envio_sha = {}, "", ""
    proveedor, aviso_segunda = proveedor_seguro(brain)
    if proveedor is not None:
        salida = []

        def limpiar(texto):
            salida.append(limpiar_envio(brain, texto))
            return salida[-1]
        resumen = revisar_tipo.resumen_movil(r, proyecto.tipo, apk_analisis, bool(salidas_ghidra))
        juicio, aviso_segunda = auditor_delegado.pedir(
            brain, engine, ask, resumen, pedido=proveedor, extra=revisar_tipo.EXTRA_MOVIL, instruccion=revisar_tipo.INSTRUCCION_MOVIL, origen="laboratorio-revisar", limpiar=limpiar,
            detalle="Proyecto móvil: solo títulos y gravedad del código y del APK (sin rutas, líneas ni fragmentos), sin tráfico, sin claves.")
        if salida:
            import hashlib
            envio_sha = hashlib.sha256(salida[0].encode()).hexdigest()
    if not juicio:
        sin_cubrir.append(f"Sin segunda opinión: {aviso_segunda}")

    # un solo veredicto: el peor de las partes con veredicto; sin evidencia dinámica nunca es SÓLIDO
    v_codigo = revisar_tipo.veredicto_codigo_movil(r)
    v_apk = revisar_tipo.veredicto_apk(apk_analisis)
    v_segunda = veredicto_segunda(juicio, movil=True)
    if salidas_ghidra:
        v_ghidra = ("informativo", [f"Ghidra abrió {len(salidas_ghidra)} librería(s) nativa(s) de tu app: ver la sección del informe; no cambia el veredicto."])
    final = SOLIDO
    for par in (v_codigo, v_apk, v_segunda):
        if par:
            final = ai.peor(final, par[0])
    tope = ""
    if apk_analisis is None and final == SOLIDO:
        final, tope = PARCIAL, "Sin un APK analizado el veredicto no puede ser SÓLIDO: queda en PARCIAL."
    elif final == SOLIDO:
        final, tope = PARCIAL, "Sin evidencia dinámica (Frida pendiente: requiere emulador o VM) el veredicto de un proyecto móvil no puede ser SÓLIDO: queda en PARCIAL."
    ctx = {"r": r, "ent": None, "resultados": None, "cruce": None, "juicio": juicio, "objetivo": objetivo, "final": final, "tope": tope,
           "v_codigo": v_codigo, "v_artex": None, "v_segunda": v_segunda, "v_apk": v_apk, "v_ghidra": v_ghidra, "sin_cubrir": sin_cubrir,
           "aviso_segunda": aviso_segunda, "envio_sha": envio_sha, "arranque": [], "fuente_nombre": ruta_fuente.name if ruta_fuente else "",
           "tipo": proyecto.tipo, "senales": proyecto.senales, "apk": apk_analisis, "apk_ruta": apk_ruta.name if apk_ruta else "", "ghidra": salidas_ghidra,
           "por_que_sin": {"APK compilado (estático)": "no hubo APK que analizar (ver «Qué quedó sin cubrir»)",
                           "Ghidra (librerías nativas)": "no se abrió ninguna librería (ver «Qué quedó sin cubrir»)",
                           "Segunda opinión (Claude)": aviso_segunda, "Código (análisis estático)": ""}}
    ruta, fallo = guardar(brain, engine, ask, texto_informe(ctx, ahora), r, ahora)
    L = [f"Proyecto {proyecto.tipo} (móvil).",
         f"VEREDICTO ÚNICO: {final}" + ("" if juicio else " (provisional: sin segunda opinión)") + (f" · {tope}" if tope else ""), "De dónde viene:"]
    for nombre, par in (("código", v_codigo), ("APK", v_apk), ("Ghidra", v_ghidra), ("segunda opinión", v_segunda)):
        L.append(f"  · {nombre}: {par[0]} — {informe.seguro(par[1][0], 200)}" if par else f"  · {nombre}: sin datos")
    if juicio.get("riesgos"):
        L += [f"Riesgo señalado por la segunda opinión: {informe.seguro(x, 160)}" for x in juicio["riesgos"]]
    L += ["Qué quedó sin cubrir:"] + [f"  · {informe.seguro(x, 240)}" for x in sin_cubrir]
    L.append(f"Informe: {ruta}" if ruta else (fallo or "(No guardé la revisión.)"))
    return sin_token("\n".join(L))


def revisar(brain, argumento, engine, ask) -> str:
    """La revisión + el cierre: pase lo que pase, se borra el token que Asia puso y se pregunta si apaga lo que Asia prendió."""
    arranques = []
    try:
        salida = _revisar(brain, argumento, engine, ask, arranques)
    finally:
        cierre = arrancador.cerrar(brain, arranques, engine, ask) if arranques else []
    return sin_token(salida + ("\nCierre:\n" + "\n".join(f"  · {x}" for x in cierre) if cierre else ""))


def manejar(brain, argumento, engine, ask) -> str:
    return revisar(brain, argumento, engine, ask)

"""Subcomandos de S+ que no son un lector: adaptadores (Ghidra, Frida, ARTEX) y comparar dos binarios."""
from pathlib import Path

from core.permissions import LEER, Request
from core.x2.comun import puerta
from core.x2.lab import adaptadores

USO_ADAPTADOR = "Uso: /laboratorio adaptador <ghidra|frida> <ruta> · /laboratorio adaptador artex <objetivo> · /laboratorio adaptadores"


def manejar(brain, sub, argumento, engine, ask) -> str:
    if sub == "adaptadores":
        return adaptadores.catalogo(getattr(brain, "settings", None))
    if sub == "adaptador":
        palabras = argumento.split(maxsplit=1)
        if len(palabras) != 2 or palabras[0].lower() not in adaptadores.FICHAS:
            return USO_ADAPTADOR
        nombre, destino = palabras[0].lower(), palabras[1].strip().strip('"')
        runner = getattr(brain, f"runner_{nombre}", None)
        if runner is None and nombre == "ghidra":
            from core.x2.lab import ghidra_real
            runner = ghidra_real.crear_runner(brain.settings)
        if nombre == "artex":
            return adaptadores.artex(brain, destino, engine, ask, runner)
        from core.x2.lab import comando
        ruta = comando.resolver(destino)
        paso = comando.autorizar_lectura(brain, engine, ask, ruta)
        if not paso:
            return paso.motivo or "Sin permiso para leer ese archivo."
        motivo = comando.validar(ruta)
        if motivo:
            return motivo
        return (adaptadores.ghidra if nombre == "ghidra" else adaptadores.frida)(brain, ruta, engine, ask, runner)
    if sub == "comparar":
        return comparar(brain, argumento, engine, ask)
    return USO_ADAPTADOR


USO_COMPARAR = "Uso: /laboratorio comparar <ruta A> <ruta B> (dos archivos del mismo tipo; solo estático)"


def _dos_rutas(texto):
    from core.x2.lab import comando

    comillas = [p.strip() for p in texto.replace('" "', '"\n"').split("\n")] if '"' in texto else texto.split()
    if len(comillas) != 2:
        return None
    return [comando.resolver(c) for c in comillas]


def _conjunto(analisis):
    d = analisis.datos
    if analisis.tipo == "pe":
        return {"secciones": {s["nombre"]: s["entropia"] for s in d.get("secciones", [])},
                "imports": {f"{dll}!{f}" for dll, fs in d.get("imports", {}).items() for f in fs}}
    if analisis.tipo == "apk":
        return {"permisos": set(d.get("permisos", [])), "componentes": {c["nombre"] for l in d.get("componentes", {}).values() for c in l},
                "dex": {x["nombre"] for x in d.get("dex", [])}}
    if analisis.tipo == "firmware":
        return {"firmas": set(d.get("firmas", {}))}
    if analisis.tipo == "elf":
        return {"secciones": {s["nombre"]: s["entropia"] for s in d.get("secciones", [])}, "librerias": set(d.get("librerias", []))}
    return {}


def comparar(brain, argumento, engine, ask) -> str:
    """Qué cambió entre dos versiones (p. ej. Asia empaquetada de ayer y de hoy). Cifras que pone el código; sin modelo."""
    from core.x2.lab import comando, comun, informe

    rutas = _dos_rutas(argumento)
    if rutas is None:
        return USO_COMPARAR
    analisis = []
    for ruta in rutas:
        paso = comando.autorizar_lectura(brain, engine, ask, ruta)
        if not paso:
            return paso.motivo or "Sin permiso para leer uno de los archivos."
        motivo = comando.validar(ruta)
        if motivo:
            return f"{informe.seguro(ruta.name, 40)}: {motivo}"
        a, motivo = comando.analizar("binario" if comando.detectar(ruta) in ("pe", "elf") else
                                     "apk" if ruta.suffix.lower() == ".apk" else "firmware", ruta)
        if motivo:
            return motivo
        analisis.append(a)
    a, b = analisis
    if a.tipo != b.tipo:
        return f"No son del mismo tipo ({a.tipo} y {b.tipo}): no los comparo."
    L = [f"Comparación estática ({a.tipo}): A = {informe.seguro(Path(a.ruta).name, 40)}, B = {informe.seguro(Path(b.ruta).name, 40)}",
         f"- mismo contenido (sha256): {'sí' if a.sha256 == b.sha256 else 'no'} · tamaño {a.tamano} → {b.tamano} bytes"]
    if a.datos.get("imphash") or b.datos.get("imphash"):
        L.append(f"- imphash: {'igual' if a.datos.get('imphash') == b.datos.get('imphash') else 'distinto'}")
    ca, cb = _conjunto(a), _conjunto(b)
    for clave in ca:
        x, y = ca[clave], cb.get(clave, type(ca[clave])())
        if isinstance(x, dict):
            nuevas, quitadas = sorted(set(y) - set(x)), sorted(set(x) - set(y))
            cambiadas = sorted(n for n in set(x) & set(y) if abs(x[n] - y[n]) >= 0.5)
            if nuevas or quitadas or cambiadas:
                L.append(f"- {clave}: " + "; ".join(p for p in (f"nuevas {', '.join(informe.seguro(n, 20) for n in nuevas[:8])}" if nuevas else "",
                                                               f"quitadas {', '.join(informe.seguro(n, 20) for n in quitadas[:8])}" if quitadas else "",
                                                               f"entropía distinta en {', '.join(informe.seguro(n, 20) for n in cambiadas[:8])}" if cambiadas else "") if p))
        else:
            nuevas, quitadas = sorted(y - x), sorted(x - y)
            if nuevas or quitadas:
                L.append(f"- {clave}: " + "; ".join(p for p in (f"nuevos {len(nuevas)} ({', '.join(informe.seguro(n, 40) for n in nuevas[:6])})" if nuevas else "",
                                                               f"quitados {len(quitadas)} ({', '.join(informe.seguro(n, 40) for n in quitadas[:6])})" if quitadas else "") if p))
    niv = {h.texto for h in a.hallazgos}, {h.texto for h in b.hallazgos}
    nuevos = sorted(niv[1] - niv[0])
    if nuevos:
        L.append(f"- señales que aparecen solo en B ({len(nuevos)}): " + " | ".join(informe.seguro(n, 100) for n in nuevos[:5]))
    return "\n".join(L) + "\nEsto compara lo que se ve en estático; no ejecuté nada."

"""O1: emparejar dispositivos con el servicio de Asia (solo con asia_2_x).

- Un CÓDIGO de un solo uso (8 caracteres, vale 5 minutos, solo vive en memoria): lo muestra la terminal de Asia y se
  teclea o llega por el enlace del navegador. Pedir otro anula el anterior.
- Canjearlo da un TOKEN por dispositivo (se enseña una sola vez). En disco solo queda su hash SHA-256: leer
  data/servidor/dispositivos.json no sirve para entrar.
- Cada dispositivo se puede revocar (en la terminal, o en la app de este equipo con tu «sí»; nunca desde la red) y la
  lista dice cuándo se usó por última vez.
- La bitácora (logs/servidor.jsonl) guarda quién se emparejó, se revocó o falló: nunca un token, un código ni un texto.
"""
import hashlib
import hmac
import json
import secrets
import threading
import time
from pathlib import Path

from core import atomic_write, paths

ALFABETO = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"       # sin 0/O ni 1/I: se teclea sin dudar
LARGO_CODIGO = 8
VIGENCIA_CODIGO = 300       # segundos
MAX_DISPOSITIVOS = 20
USO_CADA = 60               # segundos: el «último uso» no reescribe el archivo en cada petición


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8", "replace")).hexdigest()


def _nombre(texto) -> str:
    limpio = "".join(c for c in str(texto or "") if c.isprintable())
    return " ".join(limpio.split())[:40] or "dispositivo"


def bitacora(evento: str, ruta=None, **datos):
    """Una línea JSON por evento. Solo claves cortas conocidas; un valor largo se corta. Un fallo al escribir no tira el servicio."""
    ruta = Path(ruta or paths.SERVER_LOG_FILE)
    linea = {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "evento": evento}
    linea.update({k: (v if isinstance(v, (int, float, bool)) or v is None else str(v)[:80]) for k, v in datos.items()})

    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)

        with ruta.open("a", encoding="utf-8") as archivo:
            archivo.write(json.dumps(linea, ensure_ascii=False) + "\n")
    except OSError:
        pass


class Emparejador:
    def __init__(self, archivo=None, reloj=time.time, log=None):
        self.archivo = Path(archivo or paths.SERVER_DEVICES_FILE)
        self.reloj = reloj
        self.log = Path(log) if log else None
        self._candado = threading.Lock()
        self._codigo = None             # (hash del código, vence)

    # ------------------------------------------------------------ disco

    def _leer(self, estricto=False) -> list:
        """estricto (antes de guardar encima): si el archivo está pero no se puede leer, lanza en vez de darlo por vacío."""
        try:
            for intento in range(5):             # en Windows, leer mientras otro lo reemplaza falla un instante
                try:
                    texto = self.archivo.read_text(encoding="utf-8")
                    break
                except FileNotFoundError:
                    return []
                except OSError:
                    if intento == 4:
                        if estricto:
                            raise
                        return []
                    time.sleep(0.02)

            datos = json.loads(texto)
            lista = datos["dispositivos"]
            return [d for d in lista if isinstance(d, dict) and d.get("id") and d.get("hash")]
        except (ValueError, KeyError, TypeError):
            return []

    def _guardar(self, lista: list):
        self.archivo.parent.mkdir(parents=True, exist_ok=True)
        for intento in range(5):                 # otro proceso puede tenerlo abierto un instante
            try:
                return atomic_write.write_json_atomic(self.archivo, {"dispositivos": lista})
            except PermissionError:
                if intento == 4:
                    raise
                time.sleep(0.02)

    def _anotar(self, evento, **datos):
        bitacora(evento, self.log or paths.SERVER_LOG_FILE, **datos)

    # ------------------------------------------------------------ código

    def crear_codigo(self) -> str:
        codigo = "".join(secrets.choice(ALFABETO) for _ in range(LARGO_CODIGO))

        with self._candado:
            self._codigo = (_hash(codigo), self.reloj() + VIGENCIA_CODIGO)

        self._anotar("codigo_creado")
        return codigo

    def canjear(self, codigo, nombre, ip="") -> tuple:
        """(id, token) si el código vale; None si no. El código se gasta al primer acierto y cualquier intento sin
        código vigente cuenta como fallo para quien llama."""
        texto = "".join(str(codigo or "").upper().split())

        with self._candado:
            vigente = self._codigo

            if vigente is None or self.reloj() > vigente[1]:
                self._codigo = None
                valido = False
            else:
                valido = hmac.compare_digest(_hash(texto), vigente[0])

            if not valido:
                self._anotar("emparejar_fallo", ip=ip)
                return None

            self._codigo = None             # un solo uso
            try:
                lista = self._leer(estricto=True)
            except OSError:
                self._anotar("emparejar_sin_disco", ip=ip)
                return None

            if sum(1 for d in lista if not d.get("revocado")) >= MAX_DISPOSITIVOS:
                self._anotar("emparejar_lleno", ip=ip)
                return None

            token = secrets.token_urlsafe(32)
            identificador = secrets.token_hex(4)
            lista.append({"id": identificador, "nombre": _nombre(nombre), "hash": _hash(token), "ip": str(ip)[:45],
                          "creado": self.reloj(), "ultimo_uso": None, "revocado": False})

            try:
                self._guardar(lista)
            except OSError:
                self._anotar("emparejar_sin_disco", ip=ip)
                return None

        self._anotar("emparejado", id=identificador, ip=ip)
        return identificador, token

    # ------------------------------------------------------------ dispositivos

    def verificar(self, token) -> dict | None:
        """El dispositivo dueño de ese token (sin revocar) o None."""
        if not token or len(token) > 200:
            return None

        buscado = _hash(token)
        encontrado = None

        with self._candado:
            lista = self._leer()

            for dispositivo in lista:                  # recorre todos: el tiempo no dice cuál acertó
                if hmac.compare_digest(dispositivo["hash"], buscado) and not dispositivo.get("revocado"):
                    encontrado = dispositivo

            if encontrado and self.reloj() - (encontrado.get("ultimo_uso") or 0) > USO_CADA:
                encontrado["ultimo_uso"] = self.reloj()

                try:
                    self._guardar(lista)
                except OSError:
                    pass

        return None if encontrado is None else {"id": encontrado["id"], "nombre": encontrado["nombre"]}

    def listar(self) -> list:
        return [{"id": d["id"], "nombre": d.get("nombre", ""), "ip": d.get("ip", ""), "creado": d.get("creado"),
                 "ultimo_uso": d.get("ultimo_uso"), "revocado": bool(d.get("revocado"))} for d in self._leer_con_candado()]

    def _leer_con_candado(self) -> list:
        with self._candado:
            return self._leer()

    def revocar(self, identificador) -> bool:
        with self._candado:
            try:
                lista = self._leer(estricto=True)
            except OSError:
                return False

            hecho = False

            for dispositivo in lista:
                if dispositivo["id"] == str(identificador) and not dispositivo.get("revocado"):
                    dispositivo["revocado"], hecho = True, True

            if hecho:
                try:
                    self._guardar(lista)
                except OSError:
                    return False

        if hecho:
            self._anotar("revocado", id=str(identificador))

        return hecho

    def revocar_todos(self) -> int:
        activos = [d["id"] for d in self.listar() if not d["revocado"]]
        return sum(1 for identificador in activos if self.revocar(identificador))

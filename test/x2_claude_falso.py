"""Un Claude Code FALSO para probar el modo código sin gastar el plan. Se usa como `ejecutor` de ModoCodigo (no es una prueba).

Hace lo que `claude -p` hace por fuera: recibe el comando, escribe en la carpeta donde corre (la copia de trabajo), deja una
transcripción en CLAUDE_CONFIG_DIR/projects/<carpeta>/<id>.jsonl y contesta un JSON con `result` y `usage`.
"""
import json
import re
from pathlib import Path


class ClaudeFalso:
    def __init__(self, guion=None, tokens=1_000, codigo=0, es_error=False, texto="Listo."):
        self.guion, self.tokens, self.codigo, self.es_error, self.texto = guion, tokens, codigo, es_error, texto
        self.llamadas = []                       # (comando, cwd, env) de cada llamada

    def __call__(self, comando, cwd, env, timeout):
        self.llamadas.append((list(comando), Path(cwd), dict(env)))
        tarea = comando[comando.index("--") + 1]
        sesion = comando[comando.index("--session-id") + 1] if "--session-id" in comando else comando[comando.index("--resume") + 1]
        texto = self.texto

        if self.guion and tarea != "/compact":
            texto = self.guion(Path(cwd), tarea) or texto

        carpeta = Path(env["CLAUDE_CONFIG_DIR"]) / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(cwd))
        carpeta.mkdir(parents=True, exist_ok=True)
        (carpeta / f"{sesion}.jsonl").write_text("{}\n" * 5, encoding="utf-8")
        (Path(env["CLAUDE_CONFIG_DIR"]) / "settings.json").write_text("{}", encoding="utf-8")      # lo que Claude Code suele dejar
        datos = {"type": "result", "is_error": self.es_error, "result": texto, "session_id": sesion,
                 "usage": {"input_tokens": self.tokens - 100, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0,
                           "output_tokens": 100}}
        return self.codigo, "aviso de arranque\n" + json.dumps(datos)

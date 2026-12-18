"""Palco local da Oficina. Só os eventos publicados liberam mídia para observadores."""
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

_BASE = Path(__file__).resolve().parent
_WAV = re.compile(r"[a-zA-Z0-9_-]+[.]wav")


class Servidor:
    def __init__(self, pasta, porta, iniciar):
        self.audio = Path(pasta) / "audio"
        self.porta, self.iniciar = porta, iniciar
        self._cv = threading.Condition()
        self._eventos = []
        self._publicos = set()
        self._abertura = self._fim = self._parar = False
        self._zero = None

    def __enter__(self):
        self._http = ThreadingHTTPServer(("127.0.0.1", self.porta), _Pedido)
        self._http.sala = self
        self.porta = self._http.server_port
        self.host = "127.0.0.1:" + str(self.porta)
        self.url = "http://" + self.host + "/"
        self._thread = threading.Thread(target=self._http.serve_forever, args=(.1,), daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *_):
        with self._cv:
            self._parar = True
            self._cv.notify_all()
        self._http.shutdown()
        self._http.server_close()
        self._thread.join()

    def publicar(self, evento):
        tipo = evento["tipo"]
        nome = None
        if tipo == "fala":
            nome = evento["arquivo"].removeprefix("/audio/")
            if not _WAV.fullmatch(nome):
                raise ValueError("Nome inválido para áudio da sala")
            # Legendas chegam por evento próprio, após a reprodução.
            evento = {k: evento[k] for k in ("tipo", "ms", "autor", "arquivo", "duracao_ms", "turno")
                      if k in evento}
        dados = json.dumps(evento, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        with self._cv:
            if self._fim or self._parar:
                raise RuntimeError("A sala já terminou")
            if tipo == "inicio":
                if self._zero is not None:
                    raise RuntimeError("A sala já iniciou")
                self._abertura = True
                self._zero = time.monotonic() - evento.get("ms", 0) / 1000
            if nome:
                self._publicos.add(nome)
            self._eventos.append(dados)
            self._fim = tipo == "fim"
            self._cv.notify_all()


class _Pedido(BaseHTTPRequestHandler):
    timeout = 15

    def log_message(self, *_):
        pass

    def _local(self):
        sala = self.server.sala
        return (self.headers.get_all("Host") == [sala.host]
                and self.headers.get_all("Origin") in (None, [sala.url[:-1]]))

    def _responder(self, status, corpo=b"", mime="text/plain; charset=utf-8"):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'unsafe-inline'; "
                         "style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
        if corpo is not None:
            self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        if corpo:
            self.wfile.write(corpo)

    def do_POST(self):
        if not self._local() or self.headers.get_all("X-Oficina") != ["codex"]:
            return self._responder(403)
        if self.path != "/iniciar":
            return self._responder(404)
        s = self.server.sala
        with s._cv:
            repetido = s._abertura or s._parar or s._fim
            s._abertura = True
        if repetido:
            return self._responder(409)
        try:
            s.iniciar()
        except Exception:
            return self._responder(500)
        self._responder(202)

    def do_GET(self):
        if not self._local():
            return self._responder(403)
        caminho = self.path.split("?", 1)[0]
        s = self.server.sala
        if caminho == "/eventos":
            return self._eventos(s)
        if caminho in ("/", "/palco.html"):
            recurso, mime = _BASE / "palco.html", "text/html; charset=utf-8"
        elif caminho == "/capa.jpg":
            recurso, mime = _BASE.parent / "live" / "capa.jpg", "image/jpeg"
        elif caminho.startswith("/audio/"):
            nome = caminho[7:]
            with s._cv:
                publico = nome in s._publicos
            if not publico or not _WAV.fullmatch(nome) or s.audio.is_symlink():
                return self._responder(404)
            recurso, mime = s.audio / nome, "audio/wav"
        else:
            return self._responder(404)
        try:
            if recurso.is_symlink() or not recurso.is_file():
                return self._responder(404)
            dados = recurso.read_bytes()
        except OSError:
            return self._responder(404)
        self._responder(200, dados, mime)

    def _eventos(self, s):
        cursor = self.headers.get("Last-Event-ID", "0")
        if not re.fullmatch("[0-9]{1,10}", cursor):
            return self._responder(400)
        i = int(cursor)
        with s._cv:
            fora = i > len(s._eventos)
            fim = s._fim and i == len(s._eventos)
        if fora or fim:
            return self._responder(409 if fora else 204)
        self._responder(200, None, "text/event-stream; charset=utf-8")
        try:
            self.wfile.write(b": Oficina Viva\n\n")
            while True:
                with s._cv:
                    s._cv.wait_for(lambda: i < len(s._eventos) or s._parar or s._fim, timeout=7)
                    pacote = s._eventos[i:]
                    parar = s._parar or s._fim
                    zero = s._zero
                for dados in pacote:
                    i += 1
                    e = json.loads(dados)
                    if zero is not None:
                        e["ms_agora"] = max(e.get("ms", 0), round((time.monotonic()-zero) * 1000))
                    msg = json.dumps(e, ensure_ascii=False, separators=(",", ":"))
                    self.wfile.write(f"id: {i}\ndata: {msg}\n\n".encode())
                if parar:
                    return
                if not pacote:
                    self.wfile.write(b": ok\n\n")
        except (ConnectionError, OSError):
            pass

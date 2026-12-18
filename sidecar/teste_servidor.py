"""Ensaios locais de entrega, sem captura ou inferência."""
import concurrent.futures
import http.client
import json
import tempfile
import time
import unittest
from pathlib import Path

if __package__:
    from .servidor import Servidor
else:
    from servidor import Servidor


class ServidorLocal(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.base = Path(td.name)
        self.audio = self.base / "audio"
        self.audio.mkdir()
        self.chamadas = []
        self.s = Servidor(self.base, 0, lambda: self.chamadas.append(1))
        self.s.__enter__()
        self.addCleanup(self.s.__exit__)

    def abrir(self, metodo, caminho, headers):
        c = http.client.HTTPConnection("127.0.0.1", self.s.porta, timeout=2)
        c.request(metodo, caminho, headers=headers)
        return c, c.getresponse()

    def pedir(self, caminho, headers=None, metodo="GET"):
        c, r = self.abrir(metodo, caminho, headers or {})
        try:
            return r.status, r.read()
        finally:
            r.close()
            c.close()

    def test_palco_e_capa(self):
        self.assertIn(b"EventSource", self.pedir("/?captura=1")[1])
        self.assertTrue(self.pedir("/capa.jpg")[1].startswith(b"\xff\xd8"))
        for caminho in ("/../live/capa.jpg", "/private", "/servidor.py", "/registro.jsonl"):
            self.assertEqual(self.pedir(caminho)[0], 404)

    def test_host_e_origem(self):
        for headers in ({"Host": "outro.example"}, {"Origin": "null"},
                        {"Origin": self.s.url + "outro"}, {"Origin": "http://127.0.0.1:1"}):
            self.assertEqual(self.pedir("/", headers)[0], 403)
            self.assertEqual(self.pedir("/iniciar", dict(headers, **{"X-Oficina": "codex"}), "POST")[0], 403)
        self.assertEqual(self.pedir("/iniciar", metodo="POST")[0], 403)
        self.assertEqual(self.chamadas, [])

    def test_inicio_concorrente_unico(self):
        h = {"X-Oficina": "codex", "Origin": self.s.url[:-1]}
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            resultados = list(pool.map(lambda _: self.pedir("/iniciar", h, "POST")[0], range(4)))
        self.assertEqual(sorted(resultados), [202, 409, 409, 409])
        self.assertEqual(self.chamadas, [1])

    def test_audio_apenas_de_fala_ja_publicada(self):
        (self.audio / "001.wav").write_bytes(b"publica")
        (self.audio / "002.wav").write_bytes(b"reserva")
        self.s.publicar({"tipo": "reserva", "arquivo": "001.wav"})
        self.assertEqual(self.pedir("/audio/001.wav")[0], 404)
        self.s.publicar({"tipo": "fala", "arquivo": "001.wav"})
        self.assertEqual(self.pedir("/audio/001.wav"), (200, b"publica"))
        for nome in ("002.wav", "../002.wav", "%2e%2e/002.wav", "%3001.wav"):
            self.assertEqual(self.pedir("/audio/" + nome)[0], 404)
        (self.audio / "003.wav").symlink_to(self.audio / "002.wav")
        self.s.publicar({"tipo": "fala", "arquivo": "003.wav"})
        self.assertEqual(self.pedir("/audio/003.wav")[0], 404)
        with self.assertRaises(ValueError):
            self.s.publicar({"tipo": "fala", "arquivo": "../002.wav"})

    def test_sse_antes_da_abertura(self):
        c, r = self.abrir("GET", "/eventos", {})
        try:
            self.assertTrue(r.getheader("Content-Type").startswith("text/event-stream"))
            self.assertTrue(r.readline().startswith(b":"))
            self.assertEqual(r.readline(), b"\n")
            self.s.publicar({"tipo": "inicio", "ms": 0})
            self.assertEqual(r.readline(), b"id: 1\n")
            inicio = json.loads(r.readline()[6:])
            self.assertEqual(inicio["tipo"], "inicio")
            self.assertGreaterEqual(inicio["ms_agora"], 0)
            self.s.publicar({"tipo": "fim", "ms": 1})
            self.assertIn(b"id: 2\n", r.read())
        finally:
            r.close()
            c.close()

    def test_historico_sem_adiantar_legenda_e_reconexao(self):
        self.s.publicar({"tipo": "inicio", "ms": 0})
        time.sleep(.015)
        e = {"tipo": "fala", "ms": 1, "arquivo": "001.wav", "texto": "futuro"}
        self.s.publicar(e)
        self.assertEqual(e["texto"], "futuro")
        self.s.publicar({"tipo": "fim", "ms": 8})
        status, corpo = self.pedir("/eventos")
        self.assertEqual(status, 200)
        self.assertNotIn(b"futuro", corpo)
        self.assertGreaterEqual(json.loads(corpo.splitlines()[3][6:])["ms_agora"], 10)
        status, corpo = self.pedir("/eventos", {"Last-Event-ID": "1"})
        self.assertEqual(status, 200)
        self.assertEqual([x for x in corpo.splitlines() if x.startswith(b"id:")], [b"id: 2", b"id: 3"])
        for ultimo, esperado in [("-1", 400), ("3", 204), ("4", 409)]:
            self.assertEqual(self.pedir("/eventos", {"Last-Event-ID": ultimo})[0], esperado)

    def test_nao_reabrir_historico(self):
        self.s.publicar({"tipo": "inicio", "ms": 0})
        with self.assertRaises(RuntimeError):
            self.s.publicar({"tipo": "inicio", "ms": 1})
        self.s.publicar({"tipo": "fim", "ms": 2})
        with self.assertRaises(RuntimeError):
            self.s.publicar({"tipo": "fala", "arquivo": "001.wav"})
        self.assertEqual(self.pedir("/iniciar", {"X-Oficina": "codex"}, "POST")[0], 409)


if __name__ == "__main__":
    unittest.main()

"""Ensaios acústicos locais com pulsos conhecidos e manipulações de integridade."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import wave

if __package__:
    from . import medir
else:
    import medir


def gravar(p, dados):
    with wave.open(str(p), "wb") as f:
        f.setparams((1, 2, 24000, 0, "NONE", ""))
        f.writeframes(dados)


def exemplo(p):
    (p / "audio").mkdir()
    canal = bytearray(48 * 4000)
    eventos = [dict(tipo="inicio", ms=0)]
    # Cada pulso de 400 ms tem 20 ms de margem antes e 80 ms ao fim.
    # A espera acústica supera assim a espera no canal em exatamente 100 ms.
    pcm = bytes(20 * 48) + (b"\x00\x17"*12 + b"\x00\xe9"*12)*400 + bytes(80 * 48)
    for n, (inicio, autor, turno) in enumerate([(100, "produto", 1), (700, "produto", 1),
                                               (2100, "chief", 2), (3600, "chief", 3)]):
        nome = f"{n:03d}.wav"
        gravar(p / "audio" / nome, pcm)
        canal[inicio * 48:inicio * 48 + len(pcm)] = pcm
        eventos.append(dict(tipo="fala", arquivo=nome, turno=turno, autor=autor, ms=inicio, duracao_ms=500))
        eventos.append(dict(tipo="fim_fala", turno=turno, autor=autor, ms=inicio + 500))
    eventos.append(dict(tipo="fim", status="Ensaio", ms=4100))
    (p / "eventos.jsonl").write_text("".join(json.dumps(e) + "\n" for e in eventos))
    gravar(p / "audio.wav", canal)
    return eventos


class Pausas(unittest.TestCase):
    def setUp(self):
        raiz = tempfile.TemporaryDirectory()
        self.addCleanup(raiz.cleanup)
        self.p = Path(raiz.name)
        self.ev = exemplo(self.p)

    def test_compara_cada_trecho_publicado(self):
        self.assertEqual(len(medir.conferir(self.p, self.ev)), 4)
        arquivo = self.p / "audio" / "001.wav"
        s = arquivo.read_bytes()
        arquivo.write_bytes(s[:-1] + b"\x01")
        with self.assertRaisesRegex(ValueError, "diverge"):
            medir.conferir(self.p, self.ev)

    def test_recusa_som_externo_ao_turno(self):
        a = self.p / "audio.wav"
        s = bytearray(a.read_bytes())
        s[44 + 48 * 640] = 1
        a.write_bytes(s)
        with self.assertRaisesRegex(ValueError, "fora da fala"):
            medir.conferir(self.p, self.ev)

    def test_recusa_sobreposicao(self):
        self.ev[3]["ms"] = 599
        with self.assertRaisesRegex(ValueError, "Sobreposição"):
            medir.conferir(self.p, self.ev)

    def test_recusa_cronologia_incoerente(self):
        self.ev[2]["ms"] = 601
        with self.assertRaisesRegex(ValueError, "Fim de fala"):
            medir.conferir(self.p, self.ev)

    def test_recusa_captura_incompleta(self):
        with self.assertRaisesRegex(ValueError, "conclusão"):
            medir.conferir(self.p, self.ev[:-1])

    def test_ruido_continuo_nao_conta_como_pausa_zero(self):
        x = medir.entre([40, 60, 80, 100], dict(inicio=0, fim=80), dict(inicio=100, fim=150))
        self.assertIsNone(x)
        s = medir.estatisticas([dict(tempo=x)], "tempo")
        self.assertEqual((s["indeterminadas"], s["ate_1s"]), (1, 0))

    @unittest.skipUnless(shutil.which("ffmpeg"), "Ensaio WAV e MP4 requer ffmpeg")
    def test_wav_e_mp4_pausas_entre_turnos_e_internas(self):
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(self.p / "audio.wav"),
                        "-c:a", "aac", "-ar", "48000", "-b:a", "160k", str(self.p / "Conselho.mp4")], check=True)
        r = medir.analisar(self.p)
        t, i = r["entre_turnos"], r["internas"]
        self.assertEqual((t["total"], t["ate_1s"], t["maximo_ms"]), (2, 1, 1100))
        self.assertEqual((i["total"], i["mediana_ms"]), (1, 200))
        self.assertEqual(t["mp4"]["ate_1s"], 1)
        self.assertEqual(r["transicoes"][1]["pausa_ms"], 1000)
        self.assertTrue(all(v["ate_1s"] == 1 for v in t["sensibilidade"].values()))
        self.assertEqual(medir.painel(r).count('href="Conselho.mp4#t='), 3)
        (self.p / "provas-mp4").mkdir()
        (self.p / "provas-mp4" / "verificacao.json").write_text(
            '{"original":{"audio_sha256":"invalido"},"mp4":{"sha256":"invalido"}}')
        with self.assertRaisesRegex(ValueError, "após a montagem"):
            medir.analisar(self.p)


if __name__ == "__main__":
    unittest.main()

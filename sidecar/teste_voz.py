"""Regressões da saída de voz. O ensaio com o say exige macOS e as quatro vozes."""
import concurrent.futures
import hashlib
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import wave

if __package__:
    from . import voz
else:
    import voz


def escrever(destino, pcm, canais=1):
    with wave.open(str(destino), "wb") as w:
        w.setnchannels(canais)
        w.setframerate(voz.TAXA)
        w.setsampwidth(2)
        w.writeframes(pcm)


class Voz(unittest.TestCase):
    def test_rejeita_antes_de_sintetizar(self):
        with patch.object(voz.subprocess, "run") as executar:
            for autor, texto in (("outra", "Oi."), ("chief", "   "), ("produto", "Á" * 641),
                                 ("qualidade", "…"), ("produto", "Nul\0."), ("produto", None)):
                with self.assertRaises(ValueError):
                    voz.sintetizar(autor, texto)
            executar.assert_not_called()

    def test_sem_fallback_para_voz_padrao(self):
        with patch.object(voz, "_instaladas", return_value=set()):
            with self.assertRaises(RuntimeError):
                voz.sintetizar("chief", "Qual é a decisão?")

    def test_nome_curto_ou_longo_na_lista_do_mac(self):
        self.addCleanup(voz._instaladas.cache_clear)
        curtos = [v.split(" (")[0] for v in voz.VOZES.values()]
        for sufixo in ("", " (Portuguese (Brazil))"):
            for ausente in (None, *curtos):
                # O macOS 27 repete linhas. Outro idioma ou variante não substitui a voz.
                linhas = [n + sufixo + " pt_BR    # Olá." for n in curtos if n != ausente] * 2
                linhas += [f"{ausente} (English (US)) en_US    # Hi.", f"{ausente} (Enhanced) pt_BR    # Olá."]
                lista = subprocess.CompletedProcess([], 0, "\n".join(linhas).encode("utf8"))
                voz._instaladas.cache_clear()
                for autor, nome in zip(voz.VOZES, curtos):
                    with self.subTest(sufixo=sufixo, ausente=ausente, autor=autor), \
                            patch.object(voz.subprocess, "run", return_value=lista), \
                            patch.object(voz, "_pcm", return_value=b"som"):
                        if nome == ausente:
                            with self.assertRaisesRegex(RuntimeError, "ausente"):
                                voz.sintetizar(autor, "Oi.")
                        else:
                            self.assertEqual(voz.sintetizar(autor, "Oi."), b"som")

    def test_delimitadores_e_opcoes_nao_controlam_say(self):
        with patch.object(voz, "_instaladas", return_value=set(voz.VOZES.values())), \
                patch.object(voz.subprocess, "run", side_effect=subprocess.TimeoutExpired([], 8)) as executar:
            with self.assertRaises(RuntimeError):
                voz.sintetizar("produto", "-v Reed [[rate 500]] ［［slnc 8000］］ Café.")
            args, kwargs = executar.call_args
            self.assertEqual(args[0][:3], ["/usr/bin/say", "-v", "Luciana"])
            self.assertNotIn("Reed", args[0])
            self.assertFalse(kwargs.get("shell"))
            self.assertNotIn(b"[", kwargs["input"])
            self.assertNotIn(b"]", kwargs["input"])
            self.assertIn("Café.".encode("utf8"), kwargs["input"])
            self.assertFalse(Path(args[0][-1]).exists())

    def test_preserva_ataque_pausa_interna_e_fonema_final(self):
        with tempfile.TemporaryDirectory() as d:
            arq = Path(d) / "voz.wav"
            # Inclui uma pausa interna de um segundo, um som final baixo
            # e um restante de cauda abaixo do limiar dentro da margem.
            trecho = struct.pack("<hh", 256, -1024) + bytes(48000) + struct.pack("<hh", -9, 3)
            escrever(arq, trecho + bytes(48000))
            pcm = voz._pcm(arq, "chief")
            self.assertEqual(pcm, bytes(480) + trecho + bytes(3118))

    def test_preserva_ultimo_fonema_mesmo_sem_cauda(self):
        with tempfile.TemporaryDirectory() as d:
            arq = Path(d) / "voz.wav"
            trecho = struct.pack("<hh", -256, 32767)
            escrever(arq, trecho)
            self.assertEqual(voz._pcm(arq, "engenharia"), bytes(480) + trecho + bytes(3120))

    def test_recusa_silencio_arquivo_truncado_e_estereo(self):
        with tempfile.TemporaryDirectory() as d:
            arq = Path(d) / "voz.wav"
            for pcm, canais, cortar in ((bytes(4800), 1, False), (b"1234" * 100, 1, True),
                                        (b"1234" * 100, 2, False)):
                escrever(arq, pcm, canais)
                if cortar:
                    arq.write_bytes(arq.read_bytes()[:-2])
                with self.assertRaises(ValueError):
                    voz._pcm(arq, "produto")

    @unittest.skipUnless(Path("/usr/bin/say").is_file(), "Requer o sintetizador local do Mac")
    def test_vozes_distintas_em_paralelo(self):
        frase = "Já podemos revisar os resultados com a equipe?"
        with concurrent.futures.ThreadPoolExecutor(4) as executor:
            amostras = list(executor.map(lambda a: voz.sintetizar(a, frase), voz.VOZES))
        self.assertEqual(len({hashlib.sha256(d).digest() for d in amostras}), 4)
        for pcm in amostras:
            self.assertEqual(pcm[:480], bytes(480))
            self.assertGreater(len(pcm), 48000)
            self.assertLess(len(pcm), 480000)
            self.assertEqual(len(pcm) % 2, 0)


if __name__ == "__main__":
    unittest.main()

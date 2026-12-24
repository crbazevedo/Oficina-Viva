"""Testes sem rede e sem reprodução. Executar com python3 -B -m unittest teste_desafio."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

import desafio as d


SO_NO_MAC = unittest.skipUnless(Path('/usr/bin/say').exists(), 'precisa das vozes do Mac')


class TesteDesafio(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pasta = Path(tmp.name)
        self.chave = self.pasta / 'gabarito.json'
        self.audio = self.pasta / 'desafio.wav'
        self.g = d._questao('planeta', 'bicicleta', (5,7,8), 'azul')
        self.audio.write_bytes(b'amostra apenas para testar o verificador')
        self.g['sha256'] = hashlib.sha256(self.audio.read_bytes()).hexdigest()
        self.chave.write_text(json.dumps(self.g))
        self.respostas = {p:dict(codigo='Planéta - BICICLETA!', vence='  VERDE.', diferenca=1)
                          for p in d.PAPEIS}

    def test_inversao_e_diferenca(self):
        self.assertFalse(set(d.PALAVRAS_A) & set(d.PALAVRAS_B))
        for palavras in (d.PALAVRAS_A,d.PALAVRAS_B):
            self.assertGreaterEqual(len(set(palavras)),10)
            self.assertFalse(set(palavras) & {'azul','verde'})
        self.assertTrue(d.TRIOS)
        for trio in d.TRIOS:
            for cor in ('azul','verde'):
                g = d._questao('janela','boneca',trio,cor)
                self.assertNotEqual(g['vence'], min(g['inicial'],key=g['inicial'].get))
                self.assertEqual(g['diferenca'], abs(g['azul']-g['verde']))
                self.assertNotEqual(g['diferenca'], abs(trio[0]-trio[1]))
                self.assertNotIn(g['diferenca'],trio)
                self.assertEqual(g['vence'], 'azul' if g['azul']<g['verde'] else 'verde')

    def test_normalizacao_e_erros(self):
        resultado = d.verificar(self.pasta, self.respostas)
        self.assertTrue(resultado['ok'])
        self.assertEqual(resultado['gabarito'],self.g)
        self.assertEqual(resultado['por_papel'], dict.fromkeys(d.PAPEIS, True))
        for erro in (dict(codigo='planeta bicicleta demais'), dict(codigo='planeta'),
                     dict(codigo='planetabicicleta'), dict(codigo='planeta bisicleta'),
                     dict(vence='azul'),dict(vence='azul ou verde'),dict(vence=[]),
                     dict(diferenca=2),dict(diferenca=True),dict(diferenca='1'),
                     dict(diferenca=1.0),dict(outra='...')):
            respostas = copy.deepcopy(self.respostas)
            respostas['chief'].update(erro)
            resultado = d.verificar(self.pasta, respostas)
            self.assertFalse(resultado['ok'],erro)
            self.assertFalse(resultado['por_papel']['chief'])
            self.assertEqual(sum(resultado['por_papel'].values()),3)

    def test_papeis_exatos(self):
        for r in ({}, None, [], dict(self.respostas, ceo={}),
                  dict(self.respostas, produto=None), dict(self.respostas, qualidade={})):
            self.assertFalse(d.verificar(self.pasta,r)['ok'])
        self.respostas.pop('engenharia')
        self.assertFalse(d.verificar(self.pasta,self.respostas)['ok'])

    def test_integridade(self):
        self.chave.write_text(json.dumps(dict(self.g, diferenca=2)))
        self.assertFalse(d.verificar(self.pasta,self.respostas)['ok'])
        self.chave.write_text(json.dumps(self.g))
        self.audio.write_bytes(b'alterado')
        self.assertFalse(d.verificar(self.pasta,self.respostas)['ok'])
        self.chave.unlink()
        self.assertFalse(d.verificar(self.pasta,self.respostas)['ok'])
        with self.assertRaises(FileExistsError):
            d.gerar(self.pasta)

    def test_releitura_dentro_do_limite(self):
        n = d.LIMITE
        for duracoes, ritmos in (({190:n}, [190]), ({190:n+1, 200:n}, [190,200]),
                                 ({190:n+1, 200:n+1}, [190,200])):
            with self.subTest(duracoes=duracoes), patch.object(
                    d, '_locucao', side_effect=lambda t,x,r:(duracoes[r],b'\1\0'*duracoes[r])) as ler:
                if min(duracoes.values()) > n:
                    with self.assertRaises(ValueError):
                        d._sintetizar(self.pasta,'...')
                else:
                    self.assertEqual(d._sintetizar(self.pasta,'...'),12000)
                    with wave.open(str(self.audio),'rb') as w:
                        self.assertEqual(w.getnframes(),n)
                self.assertEqual([c.args[2] for c in ler.call_args_list],ritmos)

    @SO_NO_MAC
    def test_enunciado_mais_longo_com_a_voz_real(self):
        # O maior medido entre as palavras e os trios: 12,2 s em 190 e 11,7 s em 200.
        texto = d._questao('sapato','bicicleta',(18,7,5),'verde')['texto']
        self.assertLessEqual(d._sintetizar(self.pasta,texto),12000)

    @SO_NO_MAC
    def test_locucao_real_local(self):
        pasta = self.pasta / 'ensaio'
        with patch.object(d.secrets, 'choice', side_effect=['montanha','bicicleta',(18,20,30),'verde']):
            self.assertIsNone(d.gerar(pasta))
        with self.assertRaises(FileExistsError):
            d.gerar(pasta)
        arquivo = pasta / 'desafio.wav'
        g = json.loads((pasta / 'gabarito.json').read_text())
        self.assertEqual(g['sha256'],hashlib.sha256(arquivo.read_bytes()).hexdigest())
        with wave.open(str(arquivo),'rb') as w:
            self.assertEqual(w.getparams()[:3], (1,2,24000))
            self.assertEqual(w.getnframes()*2+44,arquivo.stat().st_size)
            self.assertLessEqual(w.getnframes(),12*24000)
            self.assertGreater(w.getnframes(),5*24000)
            self.assertTrue(any(w.readframes(w.getnframes())))
        r = {p:dict(codigo='montanha bicicleta', vence='azul', diferenca=10) for p in d.PAPEIS}
        self.assertTrue(d.verificar(pasta,r)['ok'])


if __name__ == '__main__':
    unittest.main()

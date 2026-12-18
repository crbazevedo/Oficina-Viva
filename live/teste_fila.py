"""A forma do pedido depende da fila. A postura é sempre uma escolha livre."""
import json
from pathlib import Path
import subprocess
import unittest
import registro


class Fila(unittest.TestCase):
    def test_renovacao_e_parecer(self):
        js=(Path(__file__).parent/'canal.js').read_text()
        trecho=js[js.index('const campos'):js.index('export function conflitoDeAutor')]
        for operacao in ('refletir','lapidar','votar'):
            for mao in (False,True,False):
                momento=dict(turno=1,orador='produto',rito='debate',mao=mao,
                             fila=['qualidade'] if mao else [],segundos=100,ordem=['produto'])
                codigo=trecho+'console.log(JSON.stringify(instrumento("'+operacao+'",'+json.dumps(momento)+')))'
                obj=json.loads(subprocess.check_output(['node','-e',codigo]))
                campos=obj['parameters']['properties']
                self.assertIn('mantem',campos['postura']['enum'])
                self.assertIn('pedir',campos['acao']['enum'])
                for acao in ('retirar','manter','reformular'):
                    self.assertEqual(acao in campos['acao']['enum'],mao)
                c=dict(metadata=dict(turno=operacao+'-1'),output_modalities=['text'],tools=[obj],
                       tool_choice=dict(type='function',name=operacao),max_output_tokens=1536)
                self.assertEqual(registro._ferramenta(c,'qualidade',1,self.assertTrue,not mao),operacao)
                with self.assertRaises(AssertionError):
                    registro._ferramenta(c,'qualidade',1,self.assertTrue,mao)

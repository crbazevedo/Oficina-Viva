"""Verifica o contrato de entrada em diretório vazio. Nunca abre a voz."""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import contexto as c

class Pauta(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base=Path(tmp.name)
        env=patch.object(c,'BASE',base)
        env.start()
        self.addCleanup(env.stop)
        self.p=base/'proxima.json'
        trecho='A proposta continua em aberto na área de comparação.'
        prova=dict(secao='base',citacao=trecho)
        self.doc=dict(id='avaliacao-local',titulo='Estudo',fase='pronta',minutos=6,
            secoes=[dict(id='base',texto=trecho)],agentes=[dict(id=k,check=True) for k in c.PAPEIS],
            agenda=dict(pergunta='Quais as alternativas?',**prova),sintese={},
            comentarios=[dict(autor=k,**prova) for k in c.PAPEIS if k!='chief'])
    def gravar(self):
        self.p.write_text(json.dumps(self.doc))
    def test_modo(self):
        self.assertIsNone(c.pauta())
        self.gravar()
        self.assertEqual(c.contexto(c.pauta())['minutos'],6)
        self.assertEqual(c.contexto(c.pauta())['objetivo'],self.doc['agenda']['pergunta'])
    def test_citacao(self):
        self.doc['secoes'][0]['texto']='outra questão'
        self.gravar()
        with self.assertRaises(ValueError):c.pauta()
    def test_leitura(self):
        for k in c.PAPEIS:
            for a in self.doc['agentes']:a['check']=a['id']!=k
            self.gravar()
            with self.assertRaises(ValueError):c.pauta()
    def test_quatro_canais(self):
        self.gravar()
        configs=[c.configurar(c.contexto(c.pauta()),a) for a in c.PAPEIS]
        self.assertEqual(len({c['audio']['output']['voice'] for c in configs}),4)
        self.assertEqual(len({c['instructions'] for c in configs}),4)
        for cfg in configs:
            self.assertEqual(cfg['audio']['input'],{'turn_detection':None})
            self.assertNotIn('tools',cfg)
            self.assertNotIn('input',cfg)
            self.assertIn('Quais as alternativas?',cfg['instructions'])
if __name__=='__main__':unittest.main()

"""Contratos locais. Sem rede, acesso ao Chaves ou produção de votos."""
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

import consenso


class Detector(unittest.TestCase):
    def setUp(self):
        self.entrada = dict(fase='consulta', turno=4, versao='v1', pergunta='Podemos liberar amanhã?',
                            proposta='Abrir amanhã.', fontes=[
                                dict(id='a', autor='produto', classe='fala',
                                     texto='Apoio se a entrega for reversível.')])
        self.linha = dict(fonte='a', trecho='a entrega for reversível', tipo='condicao', cobertura='')
        self.run = patch('consenso.subprocess.run').start()
        self.addCleanup(patch.stopall)

    def avaliar(self, linhas):
        resposta = dict(status=200, text=json.dumps(dict(requisitos=linhas)))
        self.run.return_value = subprocess.CompletedProcess([], 0, json.dumps(resposta).encode())
        return consenso.avaliar(self.entrada, Path('/teste'))

    def test_confronta_memoria(self):
        self.entrada['prioridade']='Falta verificar a reversibilidade.'
        r=self.avaliar([self.linha])
        self.assertEqual(r['prioridade'],self.entrada['prioridade'])
        self.assertTrue(consenso.conferir(self.entrada,r))
        self.assertFalse(consenso.conferir(self.entrada,dict(r,prioridade='Outra dúvida.')))

    def test_alerta_e_prova(self):
        r = self.avaliar([self.linha])
        self.assertEqual(r['estado'], 'alerta')
        self.assertEqual(r['trecho'], self.linha['trecho'])
        self.assertTrue(consenso.conferir(self.entrada, r))
        self.assertFalse(consenso.conferir(dict(self.entrada, versao='v2'), r))
        self.assertFalse(consenso.conferir(self.entrada, dict(r, tipo='premissa')))
        self.assertNotIn('Apoio', json.dumps(r))
        self.run.assert_called_once()
        self.assertEqual(self.run.call_args[0][0], ['/teste', 'chat'])

    def test_sem_fonte_literal(self):
        for alteracao in [dict(trecho='a entrega será reversível'), dict(fonte='b'),
                          dict(trecho='entrega'), dict(cobertura='alegação inventada')]:
            r = self.avaliar([dict(self.linha, **alteracao)])
            self.assertEqual((r['estado'], r['trecho']), ('incerto', ''))

    def test_cobertura_literal(self):
        self.entrada['pergunta'] = 'Vamos liberar com opção de desfazer?'
        r = self.avaliar([dict(self.linha, cobertura='com opção de desfazer')])
        self.assertEqual(r['estado'], 'alinhado')
        self.assertEqual(self.avaliar([])['estado'], 'alinhado')

    def test_entrada_ambigua(self):
        self.entrada['fontes'] *= 2
        self.assertEqual(self.avaliar([])['estado'], 'falha')
        self.run.assert_not_called()

    def test_falha_nao_e_consenso(self):
        self.run.side_effect = subprocess.TimeoutExpired('chat', 7)
        r = consenso.avaliar(self.entrada, Path('/teste'))
        self.assertEqual(r['estado'], 'falha')
        self.assertFalse(consenso.conferir(self.entrada, r))

    def test_recusa(self):
        self.run.return_value = subprocess.CompletedProcess([], 0, b'{"status":403,"text":"privado"}')
        r = consenso.avaliar(self.entrada, Path('/teste'))
        self.assertEqual(r['estado'], 'falha')
        self.assertNotIn('privado', json.dumps(r))


if __name__ == '__main__':
    unittest.main()

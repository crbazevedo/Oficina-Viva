"""Verifica o contrato de entrada em diretório vazio. Nunca abre a voz."""
import json
from copy import deepcopy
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

class Memoria(unittest.TestCase):
    def setUp(self):
        self.d=dict(id='tema',revisao=2,versao='v2',minutos=4,titulo='Debate',
                    agenda=dict(pergunta='Qual caminho?'),comentarios=[],tarefas=[],entregas={},
                    prioridades=[dict(autor='chief',motivo='Tempo de resposta')])
        def registrar(autor,tipo,pai=None):
            chave='.'.join((tipo,autor,pai or 'base'))
            self.d['tarefas'].append(dict(chave=chave,tipo=tipo,autor=autor,pai=pai,estado='feita',inicio='00',fim='02'))
            self.d['entregas'][chave]=dict(versao='v2',recebida='02')
            if tipo!='organizar':
                i='c'+str(1+len(self.d['comentarios']))
                self.d['comentarios'].append(dict(id=i,autor=autor,pai=pai,em='01',texto='Parecer '+i,
                                                 impacto='Risco '+i,pendencia='Pergunta '+i))
        registrar('chief','organizar')
        for a in ('qualidade','produto','engenharia'):
            registrar(a,'ler')
        registrar('produto','responder','c3')
        registrar('engenharia','responder','c2')
        registrar('chief','consultar')
        self.d['comentarios'][-1]['pai']='c2'
        registrar('engenharia','retornar','c6')

    def test_memoria_por_autor_sem_alterar_bloco_comum(self):
        ctx=c.contexto(self.d)
        antes=deepcopy(ctx)
        comuns=set()
        for papel in c.PAPEIS:
            prompt=c.participante(ctx,papel,{})['instructions']
            bloco,resto=prompt.split('\nMemória da área\n')[1].split('\nPré-leitura comum\n')
            comuns.add(resto)
            m=json.loads(bloco)
            self.assertEqual(m,c.conviccao(ctx,papel))
            self.assertEqual((m['autor'],m['versao'],m['revisao']),(papel,'v2',2))
            if papel=='engenharia':
                self.assertEqual((m['origem'],m['posicao'],m['pendencia']),('c3','Parecer c3','Pergunta c3'))
                self.assertEqual([r['id'] for r in m['respostas']],['c5','c7'])
            if papel=='chief':
                self.assertEqual((m['origem'],m['posicao'],m['prioridade']),('agenda','','Tempo de resposta'))
        self.assertEqual(ctx,antes)
        self.assertEqual(len(comuns),1)

    def test_fonte_estranha(self):
        for alvo,campo,valor in [('c3','autor','qualidade'),('c5','pai','c1'),('c7','versao','v1'),('c5','em','09'),('c4','id','c2')]:
            d=deepcopy(self.d)
            d['comentarios'][int(alvo[1:])-1][campo]=valor
            with self.subTest(alvo=alvo,campo=campo),self.assertRaises(ValueError):
                c.contexto(d)

    def test_troca_de_revisao_ou_autor_da_entrega(self):
        self.d['entregas']['ler.engenharia.base']['versao']='v1'
        with self.assertRaises(ValueError):c.contexto(self.d)
        self.d['entregas']['ler.engenharia.base']['versao']='v2'
        self.d['tarefas'][1]['autor']='engenharia'
        with self.assertRaises(ValueError):c.contexto(self.d)

if __name__=='__main__':unittest.main()

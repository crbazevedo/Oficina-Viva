"""Mídia, intenções e respostas de API sintéticas. Exercita os contratos em conjunto."""
import unittest,subprocess,json
from pathlib import Path
from copy import deepcopy
from registro import conferir

class Consenso(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc=json.loads(subprocess.check_output(['node',Path(__file__).with_name('ensaio.mjs'),'conselho-sintetico']))

    def test_sintetico(self):
        v=conferir(**self.doc)
        self.assertTrue(v['ok'],v)
        self.assertEqual(v['fechos'],1)

    def test_adulteracao(self):
        for tipo,chave,valor in [('voto','mao',True),('voto','voto','discordo'),('voto','recebido',False),
            ('argumento','alvo','a100'),('consulta','proposta','outra'),('decisao','etapa','extra')]:
            with self.subTest(tipo=tipo,chave=chave):
                doc=deepcopy(self.doc)
                next(e for e in doc['ev'] if e['tipo']==tipo)[chave]=valor
                self.assertFalse(conferir(**doc)['ok'])

    def test_placar_do_protocolo_nove(self):
        from governanca import conferir as governar
        ev=deepcopy(self.doc['ev'])
        ev[0]['protocolo']=9
        r={}
        governar(ev,self.assertTrue,r)
        self.assertTrue(r['consenso'])
        self.assertEqual(r['fechos'],1)
        for chave,valor in [('recebido',False),('mao',True),('valido',False),('voto','ressalva')]:
            adulterado=deepcopy(ev)
            next(x for x in adulterado if x['tipo']=='voto')[chave]=valor
            with self.subTest(chave=chave),self.assertRaises(AssertionError):
                governar(adulterado,self.assertTrue,{})

    def test_sem_voto(self):
        doc=deepcopy(self.doc)
        doc['ev'].remove(next(e for e in doc['ev'] if e['tipo']=='voto'))
        self.assertFalse(conferir(**doc)['ok'])

class Compromissos(unittest.TestCase):
    def test_preserva_acao_do_impasse(self):
        from arquivo import atualizar_tarefa
        b=dict(status='impasse',owner='chief',enviado=False,tarefa='Consultar o grupo.')
        f=dict(autor='chief',turno=9,rito='impasse',texto='Faltam testes. Eu vou organizar as verificações com o time.')
        novo=atualizar_tarefa(b,[f])
        self.assertEqual(novo['tarefa'],'Organizar as verificações com o time.')
        self.assertEqual(novo['status'],'impasse')
        self.assertFalse(novo['enviado'])
        self.assertEqual(novo['fonte_tarefa']['texto'],f['texto'])
        self.assertEqual(atualizar_tarefa(b,[dict(f,rito='debate')]),b)

    def test_preserva_acao_do_fecho(self):
        from arquivo import atualizar_tarefa
        b=dict(status='aguardando_decisao',tarefa='Aguardar os votos.')
        f=dict(autor='chief',turno=7,rito='fecho',texto='Todos de acordo. Minha próxima tarefa é preparar a nota sobre a fonte. Depende do CEO.')
        novo=atualizar_tarefa(b,[f])
        self.assertEqual(novo['tarefa'],'Preparar a nota sobre a fonte.')
        self.assertEqual(novo['fonte_tarefa']['turno'],7)
        self.assertEqual(b['tarefa'],'Aguardar os votos.')
        parcial=dict(b,status='interrompida')
        self.assertEqual(atualizar_tarefa(parcial,[f]),parcial)
        with self.assertRaises(ValueError):
            atualizar_tarefa(b,[dict(f,autor='produto')])

    def test_compromisso_em_primeira_pessoa(self):
        from arquivo import compromisso
        f=dict(autor='chief',rito='fecho',turno=6,texto='Adotamos a regra. Eu registro e encaminho. Carlos decide.')
        self.assertEqual(compromisso(f),'Registrar a recomendação e preparar o encaminhamento para Carlos.')
        for trecho in ['Se concordarem, eu registro e encaminho.', 'Eu não registro e encaminho.', 'Eu registro e encaminho?']:
            self.assertIn('Conferir',compromisso(dict(f,texto=trecho)))

    def test_sem_atribuicao_inventada(self):
        from arquivo import compromisso
        self.assertIn('Conferir',compromisso(dict(autor='chief',rito='fecho',turno=4,texto='Todos de acordo.')))

    def test_perguntas_de_trabalho(self):
        from governanca import consulta_expressa
        for frase in ['Todo mundo concorda. Quem vai testar?', 'Se todo mundo concordar, podemos avançar?', 'Há mais alguém que não votou?', 'Produto, qual é a ressalva?', 'Quem é responsável e qual o prazo?', 'Todos concordam. Podemos avançar?']:
            self.assertFalse(consulta_expressa(frase))
        for frase in ['Todo mundo concorda em manter a reserva até o segundo 8?', 'Gente, vamos votar agora. Todo o mundo está de acordo?', 'Todo mundo apoia essa recomendação?', 'Todos concordam?', 'Há alguma objeção?', 'Estão de acordo?']:
            self.assertTrue(consulta_expressa(frase))

class CondicaoComposta(unittest.TestCase):
    def test_cobertura_assimetrica(self):
        from consenso import lacuna_composta
        requisito='Apoio desde que haja cópia local e revisão independente'
        f=dict(id='v',autor='produto',classe='voto',texto=requisito)
        d=dict(fase='votos',pergunta='Concordam com a cópia local?',fontes=[f])
        self.assertEqual(lacuna_composta(d)['trecho'],requisito[6:])
        self.assertIsNone(lacuna_composta(dict(d,pergunta='Cópia local e revisão independente?')))
        self.assertIsNone(lacuna_composta(dict(d,fontes=[f,dict(f,id='v2',texto='Retiro a condição.')])))
        self.assertIsNone(lacuna_composta(dict(d,fase='consulta')))

class Convites(unittest.TestCase):
    def test_limites_da_consulta(self):
        from governanca import consulta_expressa
        for voz in ['Vamos adiante ou alguém tem algo que mudaria essa escolha?',
                    'Alguém ainda tem uma condição específica que impediria seguir com o teste?',
                    'Bom. Pessoal, podemos seguir com o teste nas duas ordens?']:
            self.assertTrue(consulta_expressa(voz),voz)
        for voz in ['Alguém ainda tem uma condição?', 'Pessoal, podemos seguir com a agenda?',
                    'Tom, podemos seguir com o teste?', 'Pessoal, podemos seguir com o teste.']:
            self.assertFalse(consulta_expressa(voz),voz)

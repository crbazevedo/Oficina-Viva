"""Testes locais de contrato. Mensagens, relógio, HTTP e respostas são simulados."""
from email.message import Message
from io import BytesIO
import json
from pathlib import Path
import queue
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Registro
from unittest import TestCase
from unittest.mock import patch

import decisions_worker as worker
import ponderar as p
import servidor as s


def impressao(**nova):
    i=dict(tipo='inferencia',alvo='causalidade',posicao='ainda indeterminada',
           evidencia='vendas subiram depois',certeza='alta',confianca='media',
           urgencia='alta',alternativa='aumento sazonal',revisaria='grupo de controle',
           estado='provisoria',janela='antes do voto',perda='expansão sem controle',
           proposta='intervir')
    return dict(i,**nova)


def observacao(**nova):
    e=dict(autor='engenharia',turno=3,orador='produto',fragmento=2,objetivo='Expansão',
           trecho='Subiu depois, então foi efeito da mudança. Vamos votar.',
           impressao=impressao())
    return dict(e,**nova)


def titular(pedido,**nova):
    return dict(dict(autor='produto',turno=3,objetivo='Expansão',solicitante='engenharia',
                     fila=['qualidade'],pedido=pedido,retomada='Vamos votar.'),**nova)


def resposta(valor):
    if valor is None:
        return Registro(withheld='refusal',confidence=None,value=None)
    return Registro(withheld=None,confidence=.8,value=valor,
                    probabilities=((valor,.7),('outro',.3)))


def api(uid,d):
    dados=dict(id=uid,origem='decisions',recibo='req_'+uid,modelo='gpt-6-luna')
    escolhas=['ceder'] if 'pedido' in d else ['ouvir','nenhuma','curto']
    if 'impressao' in d and 'trecho' in d:
        escolhas.append('intervir')
    return dict(dados,**worker._classificar(d,[resposta(a) for a in escolhas]))


class TestarParecer(TestCase):
    def test_contexto_minimo(self):
        e=observacao(impressao=impressao(alvo='X'*300),campo='privado')
        d=p._observacao(e)
        self.assertEqual(180,len(d['impressao']['alvo']))
        self.assertNotIn('privado',str(d))
        for item in [dict(fragmento=True),dict(fragmento=0),dict(trecho='')]:
            with self.assertRaises(ValueError):p._observacao(observacao(**item))
        for i in [dict(perda='a=ice-pwd:segredo'),dict(urgencia=True),dict(estado='x'),
                  dict(autor='produto'),dict(alvo='  '),dict(posicao={}),dict(evidencia='')]:
            with self.assertRaises(ValueError):
                p._observacao(observacao(impressao=impressao(**i)))

    def test_atitude_nao_e_acesso_a_fonte(self):
        e=p._observacao(observacao())
        for a,b in [('intervir',None),(None,'consultar')]:
            saida=worker._classificar(e,[resposta(x) for x in [b,'dados','medio',a]])
            self.assertIs(saida['abstencao_atitude'],a is None)
            self.assertIs(saida['abstencao'],b is None)
        nunca=resposta('intervir')
        nunca.probabilities=(('intervir',.25),('esperar',.75))
        self.assertTrue(worker._classificar(e,[resposta(v) for v in
                        ['ouvir','nenhuma','curto']]+[nunca])['abstencao_atitude'])

    def test_nunca_inventar_urgencia_ou_pedido(self):
        for i in [dict(janela=''),dict(perda=''),dict(estado='retirada'),dict(proposta='preparar'),
                  dict(proposta='esperar')]:
            with patch.object(p,'_consulta',side_effect=api):
                r=p.investigar(observacao(impressao=impressao(**i)))
            self.assertNotEqual(r['atitude'],'intervir')
        d=p._observacao(observacao())
        for mod in [dict(abstencao_atitude=True),dict(atitude_escolhida='esperar'),
                    dict(recibo=None),dict(superada=True)]:
            r=dict(api('teste',d),**mod)
            self.assertNotEqual(p._politica_atitude(d,r)[0],'intervir')

    def test_requisicoes_inequivocas(self):
        # Digests e esquema de uma chamada com 4 perguntas e outra com 1.
        def pergunta(nome,instr,opcoes):
            return Registro(name=nome,wire=lambda:dict(name=nome,type='choice',instructions=instr,
                choices=[dict(value=v,description=d) for v,d in opcoes]))
        def resp(nome,valor):
            return Registro(name=nome,model_dump=lambda:resposta(valor))
        recebidas=[]
        geradas=[]
        def simular(**corpo):
            worker._guardar(Registro(method='POST',url='https://api.openai.com/v1/decisions',
                                    content=json.dumps(corpo,ensure_ascii=False).encode()))
            recebidas.append(corpo)
            nomes=[q['name'] for q in corpo['questions']]
            valores=['breve'] if nomes==['resposta'] else ['ouvir','nenhuma','curto','intervir']
            return Registro(model=corpo['model'],_request_id='req_teste',answers=[
                resp(k,v) for k,v in zip(nomes,valores)],usage=Registro(input_tokens=20,output_tokens=0))
        ctx=dict(MODEL='gpt-6-luna',cliente=Registro(decisions=Registro(create=simular)),
                 _usage=lambda u:u,_answer=lambda q,a:a,estimate_usd=lambda *_:0,
                 escuta_social=[pergunta(*q) for q in (*worker.BUSCA,worker.ATITUDE)],
                 negociar=[pergunta(*worker.NEGOCIAR)])
        with patch.multiple(worker,create=True,**ctx),patch.object(worker,'_emitir',side_effect=geradas.append):
            worker._executar(dict(id='1',entrada=p._observacao(observacao())))
            d=titular('e'*24,impressao=impressao(),fragmento=2)
            worker._executar(dict(id='2',entrada=p._negociacao(d)))
        self.assertEqual([len(c['questions']) for c in recebidas],[4,1])
        self.assertEqual([r['evidencia_sha256'] for r in geradas],[worker._digest(c) for c in recebidas])
        self.assertEqual(geradas[0]['atitude_escolhida'],'intervir')
        self.assertEqual(geradas[1]['escolha'],'breve')

    def test_erro_e_atraso_preservam_turno(self):
        e=titular('e'*24,impressao=impressao(),fragmento=2)
        with patch.object(p.time,'monotonic',side_effect=(0,.801)),patch.object(p,'_consulta',side_effect=api):
            r=p.negociar(e)
        self.assertEqual((r['acao'],r['motivo'],r['escolha']),('manter','prazo_excedido','ceder'))
        self.assertTrue(r['recibo'])
        for exc in (queue.Empty(),OSError()):
            with patch.object(p,'_consulta',side_effect=exc):
                r=p.negociar(e)
            self.assertEqual(r['acao'],'manter')
            self.assertIsNone(r['recibo'])
            self.assertTrue(r['abstencao'])
        for a in p.RESPOSTAS:
            d=p._negociacao(e)
            r=dict(api('teste',d),ms=799,escolha=a)
            self.assertEqual(p._politica_negociacao(d,r)[0],a)
            for erro in [dict(abstencao=True),dict(superada=True),dict(recibo=None)]:
                self.assertEqual(p._politica_negociacao(d,dict(r,**erro))[0],'manter')


class Protocolo(TestCase):
    def setUp(self):
        self.t=TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.uid='a'*24
        self.d=dict(avals=0,objetivo='Expansão',prontos=set(s.PAPEIS),limite=15,
                    modo='reuniao',t=s.time.monotonic(),memorias={},atuais={},permissoes={})
        self.pasta=Path(self.t.name)/self.uid
        self.pasta.mkdir()
        for mock in [patch.object(s,'REG',self.pasta.parent),patch.dict(s.active,{self.uid:self.d}),
                     patch.object(p,'_consulta',side_effect=api)]:
            mock.start()
            self.addCleanup(mock.stop)

    def post(self,rota,entrada,esperar=200):
        # Exercitar o handler HTTP sem abrir porta nem acessar o helper.
        req=s.Sala.__new__(s.Sala)
        req.path=rota
        body=json.dumps(dict(id=self.uid,entrada=entrada)).encode()
        req.rfile=BytesIO(body)
        req.headers=Message()
        for k,v in [('Host',s.ORIGEM[7:]),('Origin',s.ORIGEM),('X-Oficina','nativa'),
                    ('Content-Length',str(len(body)))]:
            req.headers[k]=v
        req.dar=lambda dados,code=200:(code,dados)
        with patch('builtins.print'):
            code,dados=req.do_POST()
        self.assertEqual(code,esperar)
        return dados

    def diario(self):
        return [json.loads(s) for s in (self.pasta/'decisions.jsonl').read_text().splitlines()]

    def test_titular_e_diario(self):
        pedido=self.post('/investigar',observacao())
        self.assertEqual(pedido['atitude'],'intervir')
        e=titular(pedido['id'])
        r=self.post('/negociar',e)
        self.assertEqual(r['acao'],'ceder')
        self.assertEqual(self.d['avals'],2)
        linhas=self.diario()
        self.assertEqual(linhas[1]['entrada']['impressao'],linhas[0]['entrada']['impressao'])
        self.assertEqual(linhas[1]['resultado'],r)
        self.post('/negociar',e,409)
        self.assertEqual(self.d['avals'],2)

    def test_vinculo_temporal_e_autoria(self):
        orig=self.post('/investigar',observacao())
        for campos in (dict(autor='qualidade'),dict(solicitante='qualidade'),dict(turno=4),
                       dict(impressao=impressao()),dict(objetivo='outra decisão'),
                       dict(fila=['eu']),dict(retomada=''),dict(continuidade={})):
            self.post('/negociar',titular(orig['id'],**campos),409)
        self.post('/investigar',observacao(autor='qualidade',anterior=orig['id']),409)
        self.post('/investigar',observacao(impressao_anterior=impressao()),409)
        self.assertEqual(self.d['avals'],1)
        nova=observacao(fragmento=3,anterior=orig['id'],
                        impressao=impressao(proposta='retirar',estado='retirada'))
        r=self.post('/investigar',nova)
        self.assertEqual(r['atitude'],'retirar')
        self.assertEqual(self.diario()[1]['entrada']['impressao_anterior'],impressao())
        self.post('/negociar',titular(orig['id']),409)
        self.post('/negociar',titular(r['id']),409)
        self.assertEqual(self.d['avals'],2)

    def test_revisao_enquanto_negocia(self):
        pedido=self.post('/investigar',observacao())['id']
        def espera(uid,d):
            if 'pedido' in d:
                self.post('/investigar',observacao(fragmento=3,anterior=pedido,
                          impressao=impressao(estado='retirada',proposta='retirar')))
            return api(uid,d)
        with patch.object(p,'_consulta',side_effect=espera):
            r=self.post('/negociar',titular(pedido))
        self.assertEqual((r['escolha'],r['acao'],r['motivo']),('ceder','manter','pedido_superado'))
        self.assertEqual(len(self.diario()),3)

    def test_alvos_independentes(self):
        r1=self.post('/investigar',observacao())
        self.post('/investigar',observacao(impressao=impressao(alvo='orçamento')))
        self.assertEqual(self.post('/negociar',titular(r1['id']))['acao'],'ceder')

    def test_resposta_antiga_nao_ressuscita_pedido(self):
        def espera(uid,d):
            if d.get('fragmento')==2:
                self.post('/investigar',observacao(fragmento=3))
            return api(uid,d)
        with patch.object(p,'_consulta',side_effect=espera):
            r=self.post('/investigar',observacao())
        self.assertEqual((r['atitude'],r['motivo_atitude']),('esperar','impressao_superada'))
        self.post('/negociar',titular(r['id']),409)

    def test_modo_original(self):
        e=observacao()
        del e['impressao']
        r=self.post('/investigar',e)
        self.assertNotIn('atitude',r)
        self.assertEqual(len(self.diario()),1)
        self.post('/negociar',titular(r['id']),409)

"""Contrato de escuta concorrente. Todos os recibos nestes testes são simulados."""
import concurrent.futures
import json
import queue
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import decisions_worker as worker
import ponderar


def observacao(**campos):
    d = dict(autor='qualidade', turno=2, orador='engenharia', mao=False, fila=['produto'],
             papel='Conferir o fundamento', objetivo='Escolher uma métrica',
             trecho='Acho que a área comparou duas proporções.', pergunta='Qual é a base?',
             condicao='Só comentar se a base mudar.', fonte='dados',
             prazo_ms=4000, estado='inicio', decorrido_ms=0, restante_ms=4000, parciais=[])
    d.update(campos)
    return d


def decidir(acao, entrada=None, fonte='dados', prazo='medio', **campos):
    def chamada(uid, d):
        return dict(id=uid,origem='decisions',escolha=acao,fonte_escolhida=fonte,
                    prazo_escolhido=prazo,abstencao=campos.get('abstencao',False))
    with patch.object(ponderar,'_consulta',side_effect=chamada):
        return ponderar.investigar(entrada or observacao())


class Busca(unittest.TestCase):
    def test_preserva_opcionalidade(self):
        for a in ('ouvir','sinalizar','retirar'):
            r = decidir(a)
            self.assertEqual((r['acao'],r['fonte'],r['prazo_ms']),(a,'nenhuma',0))
        for caso in [observacao(pergunta=''), observacao(estado='parcial'),
                     observacao(restante_ms=0)]:
            self.assertEqual(decidir('consultar',caso)['acao'],'ouvir')
        self.assertEqual(decidir('consultar',fonte='web')['acao'],'ouvir')
        self.assertEqual(decidir('consultar',observacao(fonte='web'),fonte='web')['acao'],'consultar')
        self.assertEqual(decidir('sinalizar',observacao(autor='chief'))['acao'],'ouvir')

    def test_espera_dentro_do_teto(self):
        self.assertEqual(decidir('consultar',observacao(prazo_ms=8000,restante_ms=8000),prazo='longo')['prazo_ms'],8000)
        for preferencia, limite in [(8000,4000),(3200,3200),(850,850),(500,500),(0,0)]:
            r = decidir('consultar',observacao(prazo_ms=preferencia),prazo='longo')
            self.assertEqual(r['prazo_ms'],limite)
        r = decidir('esperar',observacao(estado='parcial',decorrido_ms=3900),prazo='longo')
        self.assertEqual((r['acao'],r['prazo_ms']),('esperar',100))
        for estado in ['prazo','completa','inicio']:
            self.assertEqual(decidir('esperar',observacao(estado=estado))['acao'],'ouvir')

    def test_parcial_e_cancelamento(self):
        for estado in ['parcial','completa','prazo']:
            r=decidir('aproveitar',observacao(estado=estado,parciais=['tabela, base total']))
            self.assertEqual(r['acao'],'aproveitar')
        self.assertEqual(decidir('aproveitar')['acao'],'ouvir')
        self.assertEqual(decidir('cancelar',observacao(estado='em_curso'))['acao'],'cancelar')
        self.assertEqual(decidir('cancelar',observacao(estado='completa'))['acao'],'ouvir')

    def test_erro_ou_abstencao_nao_abre_consulta(self):
        self.assertEqual(decidir('consultar',abstencao=True)['acao'],'ouvir')
        for exc in [queue.Empty(),OSError('sigiloso')]:
            with patch.object(ponderar,'_consulta',side_effect=exc):
                r=ponderar.investigar(observacao())
                self.assertEqual((r['acao'],r['origem'],r['abstencao']),('ouvir','fallback',True))
                self.assertNotIn('sigiloso',str(r))

    def test_projecao_minima_e_entrada_invalida(self):
        proj = ponderar._observacao(observacao(extra='sigiloso',trecho='a'*600,parciais=['b'*400]*9))
        self.assertNotIn('sigiloso',str(proj))
        self.assertEqual(len(proj['parciais']),4)
        self.assertEqual(len(proj['parciais'][0]),320)
        self.assertEqual(len(proj['trecho']),440)
        for args in [dict(orador='qualidade'),dict(fonte='url'),dict(turno=True),
                     dict(fila=[{}]),dict(parciais=[{'a':'x'}]),dict(prazo_ms=-1),
                     dict(trecho='a=ice-pwd:teste')]:
            with patch.object(ponderar,'_consulta') as chamada:
                r=ponderar.investigar(observacao(**args))
                self.assertEqual(r['erro'],'entrada_invalida')
                chamada.assert_not_called()

    def test_requisicao_unica_tres_questoes(self):
        respostas = []
        def construir(nome,regra,opcoes):
            return SimpleNamespace(name=nome,wire=lambda:dict(name=nome,type='choice',instructions=regra,
                     choices=[dict(value=v,description=d) for v,d in opcoes]))
        perguntas=[construir(*q) for q in worker.BUSCA]
        def resposta(q,v):
            return SimpleNamespace(name=q.name,model_dump=lambda:SimpleNamespace(
                withheld=None,value=v,confidence=.9,probabilities=((v,.96),('outra',.04))))
        def simular(**corpo):
            req=SimpleNamespace(method='POST',url='https://api.openai.com/v1/decisions',
                                content=json.dumps(corpo,ensure_ascii=False).encode())
            worker._guardar(req)
            return SimpleNamespace(model='gpt-6-luna',_request_id='req_fixture',
                                   usage=SimpleNamespace(input_tokens=20,output_tokens=3),
                                   answers=[resposta(q,v) for q,v in zip(perguntas,['consultar','dados','curto'])])
        cliente=SimpleNamespace(decisions=SimpleNamespace(create=simular))
        ctx=dict(MODEL='gpt-6-luna',busca=perguntas,cliente=cliente,
                 _usage=lambda x:x,_answer=lambda q,a:a,estimate_usd=lambda *_:0)
        with patch.multiple(worker,create=True,**ctx),patch.object(worker,'_emitir',side_effect=respostas.append):
            entradas=[ponderar._observacao(observacao(turno=n)) for n in [1,2,3]]
            with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
                list(pool.map(worker._executar,[dict(id=str(d['turno']),entrada=d) for d in entradas]))
        self.assertEqual({r['id'] for r in respostas},{'1','2','3'})
        self.assertEqual(len({r['evidencia_sha256'] for r in respostas}),3)
        for r in respostas:
            self.assertEqual((r['escolha'],r['fonte_escolhida'],r['prazo_escolhido']),
                             ('consultar','dados','curto'))

    def test_recusa_e_escolha_incoerente(self):
        recusada=SimpleNamespace(withheld='refusal',value=None,confidence=None)
        divergente=SimpleNamespace(withheld=None,value='consultar',confidence=.8,
                                   probabilities=(('ouvir',.9),('consultar',.1)))
        for resposta in [recusada,divergente]:
            self.assertTrue(worker._classificar(observacao(),[resposta]*3)['abstencao'])


if __name__=='__main__':
    unittest.main()

class LeituraPassiva(unittest.TestCase):
    def test_leitura_de_dados_locais_nao_abre_nova_operacao(self):
        import decisions_worker as worker
        from types import SimpleNamespace
        def resp(v):return SimpleNamespace(withheld=None,value=v,confidence=.32,probabilities=((v,.62),('outra',.38)))
        e={'trecho':'Diário','estado':'parcial','parciais':['informação'], 'fonte':'dados'}
        for acao,recusar in [('cancelar',False),('aproveitar',False),('sinalizar',True),('consultar',True)]:
            self.assertEqual(worker._classificar(e,[resp(acao),resp('dados'),resp('curto')])['abstencao'],recusar)
        e['fonte']='web'
        self.assertTrue(worker._classificar(e,[resp('aproveitar'),resp('web'),resp('curto')])['abstencao'])

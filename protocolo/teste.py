"""Teste sintético de pré-leitura, persistência e rito sem credenciais ou API."""
import json
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from . import agenda, atores, worker, secretaria
from .rastros import Registrada


def exemplo():
    agora=datetime.now(agenda.TZ)
    return dict(id='pauta-exemplo',missao='exemplo',titulo='Teste local',revisao=1,
                slots=[(agora+timedelta(minutes=5)).isoformat()],fontes={},
                secoes=[dict(id='meta',titulo='Meta',texto='Comparar duas opções de navegação em uma página fictícia.')])

def simular(acao,autor,ctx):
    ancora=dict(secao='meta',citacao=ctx['secoes'][0]['texto'])
    if acao=='organizar':
        return dict(**ancora,slot=0,minutos=5,tarefas={a:'Revisar proposta' for a in worker.AREAS})
    if acao=='sintetizar':
        return dict(minutos=4,pendencias=[])
    r=dict(texto='Avaliação de '+autor,impacto='A testar',pendencia='')
    if acao=='ler':
        i=worker.AREAS.index(autor)
        r.update(**ancora,destino=worker.AREAS[(i+1)%len(worker.AREAS)])
    else:
        assert acao=='responder' and ctx['alvo']['autor']!=autor
    return r

def organizar(acao,autor,ctx):
    if acao=='organizar':
        return dict(objetivo='Comparar',topicos=[dict(titulo='Navegação',questao='Como avaliar?',origens=['c1'])])
    assert acao=='priorizar' and autor=='chief'
    return dict(topico='t1',executivo=False,motivo='Teste local')

def testar():
    with TemporaryDirectory() as d:
        p=Path(d)
        agenda.escrever(p/'entrada.json',exemplo())
        worker.run(p,modelo=simular)
        def ler():return json.loads((p/'preparo.json').read_bytes())
        doc=ler()
        agenda.validar(doc)
        assert len(doc['comentarios'])==6 and sum(a['check'] for a in doc['agentes'])==4
        with patch.object(atores,'decidir',organizar):
            agenda.preparar(p)
        mesa=Registrada(p,ler)
        m=mesa.publico()
        assert m['fase']=='pronta' and m['owner']=='produto' and not m['falas']
        doc['agentes'][0]['check']=False
        try:agenda.validar(doc)
        except ValueError:pass
        else:raise AssertionError('Leitura pendente aceita.')
        print('Pré-leitura, quatro confirmações, réplicas, pauta e bloqueio conferidos.')


if __name__=='__main__':
    testar()

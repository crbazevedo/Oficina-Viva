"""Contraprovas locais e sintéticas do protocolo 9. Não há gravação ou rede."""
import json
import unittest
from copy import deepcopy
from registro import _guardas


def evento(tipo, **campos):
    return dict(tipo=tipo, autor='qualidade', turno=2, **campos)


def envio(**campos):
    return evento('envio', dados={'type':'conversation.item.create',
                  'item':dict(call_id='x', output=json.dumps(campos))})


class Guardas(unittest.TestCase):
    def test_cancelamento_e_vez(self):
        inicio = dict(tipo='vez', autor='produto', turno=2, rito='debate')
        escuta = dict(operacao='acompanhar', resposta='A')
        antes = [inicio, evento('fila', fila=['qualidade']), evento('parcial',**escuta),
                 evento('envio',dados=dict(type='response.cancel',response_id='A',event_id='limite_A')),
                 evento('retorno',status='cancelled',**escuta),
                 evento('pressao',pressao=dict(intencao='manter',em_curso=True,ponto='x')),
                 evento('passagem',acao='manter'),evento('revisao',acao='manter',alvo='a2')]
        fim = [evento('ferramenta',call='x',operacao='preparar',valor=dict(pronto=True)),
               envio(estado='debate',para='produto',orientacao=dict(etapa='pressao',turno=2,
                     acao='manter',alvo='a2')), evento('vez',rito='debate')]
        _guardas(antes+fim,self.assertTrue)
        for i,k,v in [(2,'resposta','B'),(4,'status','failed'),(6,'acao','reavaliar'),
                      (8,'valor',dict(pronto=False)),(10,'autor','engenharia')]:
            ev = deepcopy(antes+fim)
            ev[i][k] = v
            with self.subTest(i=i), self.assertRaises(AssertionError):
                _guardas(ev,self.assertTrue)
        # A requisição terminou antes do cancelamento. O agente usa a própria leitura.
        antes[4]['status']='completed'
        fim[0].update(operacao='acompanhar',valor=dict(intencao='manter'))
        fim[1]=envio(estado='debate',para='produto',orientacao=dict(etapa='pressao',turno=2,
                     acao='manter',alvo='a2'),fonte=dict(retida=False),consulta=dict(estado='sem_consulta'))
        _guardas(antes+fim,self.assertTrue)

    def test_destino_e_orientacao(self):
        ev = [evento('vez',rito='abertura'),evento('decisao',etapa='refletir'),
              evento('revisao',acao='pedir',alvo='a2',para='produto'),
              evento('ferramenta',call='x',operacao='refletir')]
        def turno(para='produto',etapa='refletir'):
            return envio(estado='debate',para=para,orientacao=dict(etapa=etapa,turno=2,
                         acao='pedir',alvo='a2'))
        _guardas(ev+[turno()],self.assertTrue)
        for msg in (turno(para='ceo'),turno(etapa='pressao')):
            with self.assertRaises(AssertionError):
                _guardas(ev+[msg],self.assertTrue)

    def test_reaproveitar_escuta_na_duvida(self):
        duvida = evento('duvida',estado='aberta',para='produto')
        for rito in ['explicacao','confirmacao']:
            if rito=='explicacao':
                duvida.update(autor='produto',para='qualidade')
            else:
                duvida.update(autor='qualidade',para='produto')
            ev = [duvida,evento('ferramenta',call='x',operacao='acompanhar'),
                  envio(estado=rito,para='produto')]
            _guardas(ev,self.assertTrue)
            with self.assertRaises(AssertionError):
                _guardas(ev[:-1]+[envio(estado=rito,para='engenharia')],self.assertTrue)

    def test_placar(self):
        ev = [dict(tipo='voto',turno=2,autor=a,voto=v)
              for a,v in zip(['produto','engenharia','qualidade'],['concordo','concordo','ressalva'])]
        q = dict(estado='reabrir',rodada=1,votos=[x['voto'] for x in ev],maos=[])
        ev = [evento('vez',rito='consulta')]+ev+[evento('consulta',estado='reabrir'),
              evento('ferramenta',call='x',operacao='facilitar')]
        _guardas(ev+[envio(estado='aguardar',placar=q)],self.assertTrue)
        q['votos'][2]='concordo'
        with self.assertRaises(AssertionError):
            _guardas(ev+[envio(estado='aguardar',placar=q)],self.assertTrue)

    def test_apoio_condicionado_chega_ao_chief_sem_mudar_de_autor(self):
        ev=[evento('vez',rito='consulta')]
        for area in ['produto','engenharia','qualidade']:
            extra=area=='engenharia'
            ev += [dict(tipo='ferramenta',autor=area,turno=2,call=area,operacao='votar',
                        valor=dict(motivo='M',alcance='adicional' if extra else 'integral')),
                   dict(tipo='voto',autor=area,turno=2,voto='concordo',motivo='M',material=extra,valido=True)]
        ev+=[evento('consulta',estado='reabrir'),evento('ferramenta',call='x',operacao='facilitar')]
        q=dict(estado='reabrir',rodada=1,votos=['concordo']*3,maos=[],motivos=['M']*3,condicionados=['engenharia'])
        _guardas(ev+[envio(estado='aguardar',placar=q)],self.assertTrue,True)
        for nomes in [[],['produto'],['engenharia','engenharia']]:
            with self.assertRaises(AssertionError):
                _guardas(ev+[envio(estado='aguardar',placar=dict(q,condicionados=nomes))],self.assertTrue,True)

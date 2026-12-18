"""Testes locais. Nenhum cliente externo é aberto."""
import queue
import unittest
from unittest.mock import patch

import ponderar


def situacao(acao='pedir', autor='produto', mao=False, consulta=False, **dados):
    h = dict(acao=acao,motivo='Faixas parcialmente coincidentes',alvo=1,
             conteudo='O intervalo total inclui uma pausa',pronta=True,material=False)
    h.update(dados)
    return dict(autor=autor, turno=2, objetivo='Decidir entre alternativas', papel='Produto',
                mao=mao, ultimo=dict(autor='qualidade',turno=2,texto='Há uma ressalva.'),
                argumentos=[dict(id=1,autor='produto',tese='Há redução',movimento='propor',alvo=0)],
                sintese='Aguardar verificação.',consulta=consulta,hipotese=h)


def testar(d, escolha, **extra):
    def resposta(id_,entrada):
        r = dict(id=id_,origem='decisions',modelo='fixture',escolha=escolha,
                 escore=.9,confianca=.8,abstencao=False)
        r.update(extra)
        return r
    with patch.object(ponderar,'_consulta',side_effect=resposta):
        return ponderar.decidir(d)


class Ponderacao(unittest.TestCase):
    def test_sem_especialistas_inventados(self):
        for acao in ['corrigir','ceder','sustentar','esclarecer','rever']:
            self.assertEqual(testar(situacao(),acao)['acao'],'refinar')

    def test_reconsiderar(self):
        self.assertEqual(testar(situacao(mao=True),'ouvir')['acao'],'retirar')
        self.assertEqual(testar(situacao(mao=True),'pedir')['acao'],'manter')
        self.assertEqual(testar(situacao(),'reformular')['acao'],'pedir')
        self.assertEqual(testar(situacao(mao=True),'reformular')['acao'],'reformular')
        self.assertEqual(testar(situacao(pronta=False),'pedir')['acao'],'refinar')
        self.assertEqual(testar(situacao(conteudo=''),'pedir')['acao'],'refinar')

    def test_nao_suprimir_evidencia(self):
        for acao in ['corrigir','rever','esclarecer','sustentar']:
            self.assertEqual(testar(situacao(acao,material=True,consulta=True),'ouvir')['acao'],acao)
        self.assertEqual(testar(situacao('ouvir',consulta=True,voto='discordo'),'ouvir')['acao'],'refinar')
        self.assertEqual(testar(situacao('ouvir',consulta=True,voto='concordo'),'pedir')['acao'],'ouvir')

    def test_moderador(self):
        self.assertEqual(testar(situacao('ouvir',autor='chief'),'pedir')['acao'],'ouvir')
        self.assertEqual(testar(situacao('pedir',autor='chief'),'pedir')['acao'],'pedir')
        self.assertEqual(testar(situacao('pedir',autor='chief'),'refinar')['acao'],'ouvir')

    def test_apoio_e_objecao(self):
        for acao in ('pedir','manter','sustentar'):
            self.assertEqual(testar(situacao(acao,mao=True),'ouvir',abstencao=True,escore=.02)['acao'],'retirar')
            self.assertEqual(testar(situacao(acao,mao=True,material=True),'ouvir',abstencao=True,escore=.02)['acao'],acao if acao!='pedir' else 'manter')
        for acao in ('rever','corrigir','esclarecer'):
            self.assertEqual(testar(situacao(acao),'ouvir',abstencao=True,escore=.02)['acao'],acao)

    def test_abstencao_declarada(self):
        r = testar(situacao('pedir'),'ouvir',abstencao=True)
        self.assertEqual(r['acao'],'pedir')
        self.assertEqual(r['origem'],'decisions')
        self.assertTrue(r['abstencao'])

    def test_nao_atribuir_decisao_a_api_em_falha(self):
        for erro in (queue.Empty(),OSError('sigiloso')):
            with patch.object(ponderar,'_consulta',side_effect=erro):
                r=ponderar.decidir(situacao('rever',material=True))
            self.assertEqual(r['acao'],'rever')
            self.assertEqual(r['origem'],'fallback')
            self.assertTrue(r['abstencao'])
            self.assertNotIn('sigiloso',str(r))

    def test_entrada_invalida_nao_envia_nada(self):
        with patch.object(ponderar,'_consulta') as cliente:
            r = ponderar.decidir(situacao('invalida'))
            self.assertEqual(r['erro'],'entrada_invalida')
            cliente.assert_not_called()

    def test_minimizacao_e_referencia(self):
        d = situacao()
        d['argumentos'].extend(dict(id=i,tese='Texto',conteudo_extra='sigiloso') for i in range(2,11))
        d['extra']='sigiloso'
        d['hipotese']['extra']='sigiloso'
        d['ultimo']['extra']='sigiloso'
        p=ponderar._reduzir(d)
        self.assertEqual([x['id'] for x in p['argumentos']],['1','7','8','9','10'])
        self.assertNotIn('sigiloso',str(p))


if __name__ == '__main__':
    unittest.main()

class Continuidade(unittest.TestCase):
    def setUp(self):
        self.m=dict(produto=dict(autor='produto',origem='c1',versao='v1',posicao='A',pendencia='risco',respostas=[{'texto':'impacto'}]))
        self.atuais={}

    def test_memoria_ao_ouvir_e_ao_votar(self):
        e=situacao(parecer=dict(postura='ajusta',posicao='B',fundamento='novo requisito'))
        ponderar.vincular(e,self.m,self.atuais)
        d=ponderar._reduzir(e)
        self.assertEqual(d['continuidade']['inicial'],'A')
        self.assertNotIn('anterior',d['continuidade'])
        self.assertEqual(d['hipotese']['parecer']['posicao'],'B')
        ouvir=dict(autor='produto',orador='chief',turno=3,trecho='Há acordo?',mao=False)
        ponderar.vincular(ouvir,self.m,self.atuais)
        self.assertEqual(ponderar._observacao(ouvir)['continuidade']['anterior']['posicao'],'B')
        neutro=situacao(parecer=dict(postura='sem_avaliacao',posicao='',fundamento=''))
        ponderar.vincular(neutro,self.m,self.atuais)
        self.assertEqual(self.atuais['produto']['posicao'],'B')
        outra=situacao(autor='engenharia')
        ponderar.vincular(outra,self.m,self.atuais)
        self.assertNotIn('continuidade',outra)
        self.assertEqual(self.m['produto']['posicao'],'A')

    def test_recusa_substituicao_e_troca_de_area(self):
        e=situacao()
        e['continuidade']={}
        with self.assertRaises(ValueError):ponderar.vincular(e,self.m,{})
        with self.assertRaises(ValueError):ponderar.vincular(situacao(),{'produto':dict(self.m['produto'],autor='chief')},{})

class PedidoEmRevisao(unittest.TestCase):
    def test_retomar_exige_decisao_explicita_atual(self):
        d=situacao('refinar')
        d['pressao']=dict(pedido_anterior=True,intencao='avaliar',ponto='Uma ressalva',ouvido='Ponto em revisão',em_curso=False)
        self.assertEqual(testar(d,'pedir',recibo='local')['acao'],'pedir')
        for acao in ('ouvir','manter','retirar','refinar'):
            self.assertEqual(testar(d,acao,recibo='local')['acao'],'refinar')
        self.assertEqual(testar(d,'pedir')['acao'],'refinar')
        self.assertEqual(testar(d,'pedir',recibo='local',abstencao=True)['acao'],'refinar')

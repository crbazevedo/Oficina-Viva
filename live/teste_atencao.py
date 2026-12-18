import unittest
from servidor import localizar
from ponderar import _politica, _reduzir

class Atencao(unittest.TestCase):
    def test_fonte(self):
        pre={'comentarios':[{'texto':'Amostra insuficiente por perfil','id':'c7'}],'secoes':[{'texto':'Um fato confirmado no documento.'}]}
        for fonte in ['c7','Amostra insuficiente por perfil','um fato   confirmado no']:
            self.assertTrue(localizar(pre,fonte))
        for fonte in ['c8','', 'perfil','Uma outra afirmação.']:
            self.assertFalse(localizar(pre,fonte))
    def test_vetos(self):
        d=dict(aviso=dict(localizada=True),hipotese=dict(acao='esclarecer',pronta=True,material=True,motivo='c1',conteudo='Limite.'))
        r=dict(escolha='esclarecer',origem='decisions',abstencao=False,recibo='req_teste',escore=.9)
        self.assertEqual(_politica(d,r)[0],'avisar')
        for delta in [dict(escolha='ouvir'),dict(origem='fallback'),dict(abstencao=True),dict(recibo=None),dict(escore=.49)]:
            self.assertEqual(_politica(d,dict(r,**delta))[0],'ouvir')
        d['aviso']['localizada']=False
        self.assertEqual(_politica(d,r)[0],'ouvir')
    def test_identidade(self):
        d=dict(autor='produto',turno=1,consulta=False,mao=False,ultimo=dict(autor='produto',turno=1,texto='Frase.'),
            hipotese=dict(acao='sustentar',pronta=True,material=True,motivo='c2',conteudo='Fato.'),
            continuidade=dict(versao='v1',origem='c1',autor='produto',inicial='A',pendencia='B',prioridade='',respostas=[]),
            aviso=dict(versao='v1',fonte='c2',localizada=True))
        self.assertEqual(_reduzir(d)['aviso'],d['aviso'])
        for delta in [dict(autor='chief'),dict(autor='qualidade'),dict(turno=2),dict(consulta=True),dict(aviso=dict(d['aviso'],versao='v2'))]:
            with self.assertRaises(ValueError):_reduzir(dict(d,**delta))

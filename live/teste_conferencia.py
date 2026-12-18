import unittest
from conferencia import cotejar,AREAS,impacto,conferir_votos
class Conferencia(unittest.TestCase):
    def test_matriz(self):
        v={a:dict(posicao='teste '+a) for a in AREAS}
        for autor in [*AREAS,None]:
            def avaliar(uid,x,r):
                ok=x['area']==autor
                r.update(origem='decisions',recibo='req_teste',abstencao=False,condicao=.9 if ok else .15,efeito=.91)
            r=cotejar(dict(consulta='Proposta',votos=v),'Resumo','rev',avaliar)
            self.assertEqual(r['valor']['fonte'],autor or '')
            self.assertEqual(len(r['avaliacoes']),3)
            self.assertEqual(r['resultado']['acao'],'avisar' if autor else 'ouvir')
            self.assertEqual(r['valor']['achado'],('{"posicao":"teste '+autor+'"}') if autor else '')
    def test_veto(self):
        r=dict(origem='decisions',recibo='req_teste',abstencao=False,condicao=.9,efeito=.92)
        for delta in [dict(recibo=None),dict(abstencao=True),dict(efeito=0.1),dict(origem='fallback'),dict(condicao=None)]:
            self.assertLess(impacto(dict(r,**delta)),.8)
    def test_registro_vazio(self):
        with self.assertRaises(ValueError):
            conferir_votos([dict(tipo='consulta',turno=1,estado='consenso')])

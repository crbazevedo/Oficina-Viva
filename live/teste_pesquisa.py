import json, threading, time, unittest, tempfile
from pathlib import Path
from unittest.mock import patch
import pesquisa as p

class TestePesquisa(unittest.TestCase):
    def test_contas(self):
        self.assertEqual(p.calcular('(123,3+34)/2'),'78.65')
        for valor in ['2**900','open()','[].x','1//2','1/0','9'*44]:
            with self.assertRaises((ValueError, ArithmeticError)):p.calcular(valor)

    def test_fontes(self):
        ctx={'preleitura':dict(dados={'a':23},secoes=[{'id':'a','texto':'Preço 23'}],comentarios=[])}
        for fonte in ('documento','dados'):
            t=p.Tarefa(ctx,'produto',1,'preço',fonte,1500)
            t.contas=['23*2']
            t.thread.start();t.thread.join(1)
            x=t.ler()
            self.assertEqual(x['estado'],'completa')
            self.assertIn('23',str(x['resultados']))
            self.assertEqual('46' in str([r['texto'] for r in x['resultados']]),fonte=='dados')

    def test_cancelar_real(self):
        bloqueio=threading.Event()
        def exemplo(url,t):
            if t.resultados:bloqueio.wait(.5)
            return ['paralelismo']
        with patch.object(p,'web',exemplo):
            t=p.Tarefa({},'produto',1,'paralelismo','web',4000)
            t.thread.start()
            a=t.ler(0,200)
            self.assertEqual(len(a['resultados']),1)
            t.cancelar();bloqueio.set();t.thread.join(1)
            self.assertEqual(t.ler()['resultados'],a['resultados'])
            self.assertEqual(t.estado,'cancelada')

    def test_prazo(self):
        t=p.Tarefa({},'produto',1,'tempo','dados',1500)
        t.inicio-=2;t.publicar('dados/a','fora do prazo')
        self.assertEqual(t.ler()['estado'],'prazo')
        self.assertFalse(t.resultados)

    def test_permissao_unica(self):
        lock=threading.Lock()
        d=dict(tarefas={},permissoes={},ctx={'preleitura':{'dados':{'v':2}}})
        req=dict(autor='produto',turno=1,decisao='abc',op='iniciar')
        with tempfile.TemporaryDirectory() as path:
            iniciar=lambda:p.atender(d,req,Path(path),lock)
            with self.assertRaises(KeyError):iniciar()
            d['permissoes']['abc']=dict(autor='produto',turno=1,pergunta='Valor',fonte='dados',prazo_ms=1500)
            x=iniciar()
            with self.assertRaises(KeyError):iniciar()
            with self.assertRaises(ValueError):p.atender(d,dict(req,op='ler',tarefa=x['id'],autor='chief'),Path(path),lock)

    def test_rejeita_url_externa(self):
        with self.assertRaises(ValueError):p.web('http://localhost/',None)

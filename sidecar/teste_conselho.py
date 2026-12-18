"""Controles sintéticos de protocolo, sem chamar modelos nem a sala real."""
import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from conselho import Sala, Oferta, primeiro, conferir_pauta
from sessao import TODOS, serial, hashtexto

def dados():
    d=dict(titulo='Teste',contexto='C',objetivo='Caso isolado',dados=[],agenda={'minutos':3})
    v=hashtexto(serial(d))
    return dict(**d,leituras={a:dict(versao=v) for a in TODOS},respostas={},prioridade={},versao=v)

class Stub:
    model='teste'
    async def ask(self,prompt,on_delta=None,timeout=None):
        if 'Abra a reunião' in prompt:
            r=dict(fala=['original','fim original'])
        elif 'A frase em proposta' in prompt:
            r=dict(acao='ouvir',voto='sim',motivo='aceito')
        elif 'Como Caio, confira' in prompt:
            r=dict(fala=['resumo','fecho'],resumo='ok',proximo='ação')
        elif 'Você tem a palavra' in prompt:
            r=dict(acao='breve')
        elif 'Como Caio, pode' in prompt:
            r=dict(acao='consultar',fala=['proposta','consulta'])
        else:
            r=dict(acao='ouvir')
        s=serial(r)
        on_delta(s[:12])
        on_delta(s[12:])
        await asyncio.sleep(.002)
        return s

class Teste(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pasta=Path(tmp.name)
        self.s=Sala(Stub(),dados(),self.pasta,lambda e:None)
        p=patch('conselho.sintetizar',lambda a,t:b'\x55\x05'*2400)
        p.start()
        self.addCleanup(p.stop)

    def test_corte(self):
        self.assertIsNone(primeiro('{"fala":["texto incompleto'))
        self.assertEqual(primeiro('{"fala":["completo", "outra'), 'completo')
        self.s.atual=Oferta('chief','consultar',('segredo',),0,1)
        self.s.oferta('produto','pedir',('rascunho',),0)
        x=serial(self.s.contexto('engenharia'))
        self.assertNotIn('segredo',x)
        self.assertNotIn('rascunho',x)

    async def test_sala(self):
        s=self.s
        a=await s.rodar()
        self.assertEqual(a['status'],'recomendação')
        self.assertEqual(len(s.votos),3)
        self.assertEqual([r['texto'] for r in s.falas],['original','fim original','proposta','consulta','resumo','fecho'])
        for r in map(json.loads,(self.pasta/'inferencias.jsonl').read_text().splitlines()):
            if r['tipo']=='inicio':
                self.assertEqual(r['entrada']['ouvidas'],s.falas[:r['entrada']['corte']])
                self.assertTrue(all(e['fim']<=r['inicio'] for e in r['entrada']['ouvidas']))

    async def test_pedido_em_consulta_e_retirada(self):
        s=self.s
        s.atual=Oferta('chief','consultar',('proposta','consulta'),0,1)
        s.oferta('qualidade','intervir',('outra',),0,'escopo')
        await s.drenar()
        self.assertEqual(s.acordo[1],'breve')
        s.retirar('qualidade')
        self.assertIsNone(s.acordo)
        self.assertFalse(s.fila)

    async def test_pedido_obsoleto(self):
        s=self.s
        s.atual=Oferta('produto','pedir',('ponto',),0,1)
        s.oferta('chief','intervir',('outra',),0,'teste')
        s.turno+=1
        await s.drenar()
        self.assertIsNone(s.acordo)
        self.assertIn('chief',s.fila)

    async def test_interrupcao(self):
        s=self.s
        s.inicio=__import__('time').monotonic()
        s.ouvintes=lambda *args:None
        async def sinal():
            await asyncio.sleep(.06)
            s.oferta('qualidade','intervir',('nova',),0,'dados')
        s.tarefa(sinal())
        corte,aberto=await s.tocar(Oferta('produto','abrir',('abertura','ainda privada'),0,0))
        self.assertTrue(aberto)
        self.assertEqual(corte.autor,'qualidade')
        self.assertEqual(len(s.falas),1)
        self.assertNotIn('ainda privada',serial(s.eventos))

    async def test_veto_despedida(self):
        s=self.s
        s.inicio=__import__('time').monotonic()
        s.consulta='proposta'
        s.votos={a:{'voto':'sim'} for a in TODOS[:-1]}
        async def nova():
            await asyncio.sleep(.02)
            s.oferta('qualidade','pedir',('objeção',),1)
        s.ouvintes=lambda *args:s.tarefa(nova())
        _,aberto=await s.tocar(Oferta('chief','fechar',('resumo','fim'),0,0))
        self.assertTrue(aberto)
        self.assertEqual(len(s.falas),1)
        self.assertEqual(s.escolher().autor,'qualidade')

    def test_sem_leitura(self):
        d=dados()
        conferir_pauta(d)
        d['dados'].append('nova')
        with self.assertRaises(ValueError):
            conferir_pauta(d)

    def test_ausencia(self):
        self.s.consulta='teste'
        self.s.votos={'produto':dict(voto='sim')}
        self.assertFalse(self.s.unanime())


    async def test_reserva_e_escuta_concorrem(self):
        s=self.s
        inicio=asyncio.Event()
        liberar=asyncio.Event()
        async def voz(*args):
            inicio.set()
            await liberar.wait()
            return dict(acao='pedir',fala=['condicional'])
        async def ouvinte():
            await inicio.wait()
            s.oferta('qualidade','pedir',('do agente',),0)
        s.modelo=voz
        s.tarefa(ouvinte())
        r=await asyncio.wait_for(s.vez(),1)
        self.assertEqual(r.autor,'qualidade')
        liberar.set()
        await s.drenar()
        self.assertFalse(any(x['tipo']=='fala' for x in s.eventos))
        self.assertIn('reserva_descartada',[x['tipo'] for x in s.eventos])

    async def test_reserva_nao_atropela(self):
        s=self.s
        inicio=asyncio.Event()
        async def voz(*args):
            inicio.set()
            return dict(acao='pedir',fala=['facilitar'])
        async def ouvinte():
            await inicio.wait()
            await asyncio.sleep(.02)
            s.oferta('engenharia','intervir',('mão levantada',),0)
        s.modelo=voz
        s.tarefa(ouvinte())
        r=await asyncio.wait_for(s.vez(),1)
        self.assertEqual(r.autor,'engenharia')
        await s.drenar()

    async def test_reiteracao_precisa_aceite_explicito(self):
        from conselho import CONFIRMAR, reitera
        s=self.s
        s.avisos=[dict(proposta='Texto X',votos={'produto':dict(voto='ressalva')})]
        s.consulta='Texto  X'
        self.assertFalse(reitera(s.avisos,'produto','Texto X com emenda'))
        self.assertFalse(reitera(s.avisos,'engenharia','Texto X'))
        r=dict(acao='ouvir',voto='sim',motivo='O grupo já incluiu.')
        async def voto(a,k,d,instr):
            self.assertEqual(instr,CONFIRMAR)
            return r
        s.modelo=voto
        await s.escutar('produto',s.contexto('produto'),'voto',s.consulta)
        self.assertNotIn('produto',s.votos)
        self.assertEqual(s.eventos[0]['tipo'],'voto_pendente')
        s.turno+=1
        r.update(aceito_sem_mudanca=True,motivo='Retiro a objeção mesmo sem emenda.')
        await s.escutar('produto',s.contexto('produto'),'voto',s.consulta)
        self.assertEqual(s.votos['produto']['voto'],'sim')

    def test_partir_sem_editar_proposta(self):
        from conselho import frases
        v='Vimos a primeira possibilidade com seus custos conhecidos; a alternativa foi testada apenas com dados simulados.'
        self.assertEqual(len(frases(dict(fala=[v]))),2)
        self.assertEqual(' '.join(frases(dict(fala=[v]))),v)
        self.assertEqual(frases(dict(acao='consultar',fala=[v,'Votem.'])),(v,'Votem.'))
        self.assertEqual(frases(dict(fala=[v]),partir=False),(v,))

    async def test_sala_v2_auditavel(self):
        import auditar
        s=self.s
        class Espaco(Stub):
            async def ask(self,prompt,on_delta=None,timeout=None):
                r=await super().ask(prompt,on_delta,timeout)
                on_delta(' ')
                return r+' '
        s.api.codex=Espaco()
        a=await s.rodar()
        eventos=s.eventos
        inf=[json.loads(l) for l in (self.pasta/'inferencias.jsonl').read_text().splitlines()]
        rel=auditar.conferir(eventos,inf,a,s.pauta)
        self.assertTrue(rel['ok'])
        self.assertEqual(rel['hashes_brutos_nao_reproduzidos'],[])
        next(x for x in inf if x['tipo']=='fim')['texto_original']+=' '
        with self.assertRaisesRegex(ValueError,'bruta'):
            auditar.conferir(eventos,inf,a,s.pauta)

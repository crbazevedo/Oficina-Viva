"""Ensaios sintéticos do protocolo de aviso. Sem modelo, gravação ou rede."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from auditoria_nudge import projetar
from auditoria_escuta import cruzar

HERE = Path(__file__).resolve().parent


class Nudge(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = json.loads(subprocess.check_output([
            'node','--input-type=module','-e',
            "import {EXAME} from './canal.js';console.log(JSON.stringify(EXAME))"],cwd=HERE))
        pre=dict(versao='v1',comentarios=[dict(id='c1',texto='Ponto do teste')],secoes=[])
        cls.cfg={'produto':dict(instructions='Pré-leitura comum\n'+json.dumps(dict(preleitura=pre))+'\nAnexo exclusivo')}

    def exemplo(self):
        ev = [dict(tipo='inicio',ms=0,protocolo=10),dict(tipo='sessao',ms=1,autor='produto',sessao='s'),
              dict(tipo='vez',ms=2,turno=1,autor='produto',rito='abertura')]

        def add(tipo, ms, **d):
            x=dict(autor='produto',sessao='s',tipo=tipo,ms=ms)
            if tipo!='envio': x['turno']=1
            ev.append(dict(x, **d))

        def voz(id_,t,texto):
            c=dict(metadata=dict(turno='1'),output_modalities=['audio'],tool_choice='none',max_output_tokens=4096)
            add('pedido_voz', t, comando=c)
            add('envio', t+1, dados=dict(type='response.create',response=c))
            resultado=dict(resposta=id_,tokensAudio=3,saidaAudio=4)
            add('retorno', t+3, operacao='voz',status='completed',**resultado)
            return dict(inicio=t+2,fim=t+10,texto=texto,sessao='s',**resultado)
        antes = voz('a',3,'Primeira ideia.')
        add('envio',7,dados=dict(type='response.create',event_id='exame_1',
            response=dict(conversation='none',metadata=dict(turno='exame_1'),output_modalities=['text'],
                          tools=[self.tool.copy()],tool_choice=dict(type='function',name='examinar'),max_output_tokens=1800)))
        add('exame',8,resposta='ex1',status='completed',valor=dict(acao='rever',material=True,fonte='c1',achado='Limite.'))
        h = dict(acao='rever',conteudo='Limite.',motivo='c1',alvo='a1',para='produto',material=True,pronta=True,voto='fora')
        r = dict(id='x',origem='decisions',recibo='req_abc',abstencao=False,acao='avisar',escolha='rever',escore=.83)
        add('atencao',9,inicio=8,versao='v1',hipotese=h,resultado=r)
        add('nudge',10,id='x',etapa='enviado')
        add('envio',10,dados=dict(type='conversation.item.create',item=dict(
            type='message',id='aviso_x',role='user',content=[dict(type='input_text',
            text='{"aviso":{"turno":1,"versao":"v1","fonte":"c1","achado":"Limite."}}')])))
        add('nudge',11,id='x',etapa='recebido')
        add('segmento',13,**antes)
        depois = voz('b',14,'Complemento.')
        add('fala',25,rito='abertura',**dict(depois,inicio=antes['inicio'],texto='Primeira ideia. Complemento.',
                                             segmentos=[antes,depois]))
        return ev

    def test_projecao(self):
        ev=self.exemplo()
        original=json.dumps(ev)
        out={}
        r=projetar(ev,self.cfg,self.assertTrue,out)
        self.assertEqual(original,json.dumps(ev))
        self.assertEqual(out['avisos_recebidos'],1)
        self.assertEqual(r[0]['protocolo'],9)
        self.assertEqual([e['tipo'] for e in r[3:]],['pedido_voz','envio','retorno','fala'])
        self.assertEqual(r[-2]['resposta'],'b')
        self.assertEqual(r[-1]['inicio'],5)

    def test_negativos(self):
        ataques=[
            (3,'comando',{}),(4,'sessao','outra'),(5,'saidaAudio',0),(6,'turno',2),
            (7,'status','incomplete'),(8,'versao','v2'),(8,'autor','chief'),(9,'id','y'),
            (10,'dados',dict(type='conversation.item.create',item=dict(type='message',role='system'))),
            (11,'ms',13),(12,'texto','Outra frase.'),(13,'ms',12),(14,'autor','chief'),
            (15,'resposta','a'),(16,'texto','Frase adulterada.'),(16,'inicio',6)
        ]
        for i,k,v in ataques:
            ev=self.exemplo()
            ev[i][k]=v
            with self.subTest(indice=i,campo=k), self.assertRaises(AssertionError):
                projetar(ev,self.cfg,self.assertTrue,{})
        for campo,valor in [('recibo',''),('escore',.1),('abstencao',True),('acao','ouvir')]:
            ev=self.exemplo()
            ev[8]['resultado'][campo]=valor
            with self.subTest(campo=campo), self.assertRaises(AssertionError):
                projetar(ev,self.cfg,self.assertTrue,{})
        ev=self.exemplo()
        ev[6]['dados']['response']['tools'][0]['description']+=' Frase injetada.'
        with self.assertRaises(AssertionError):
            projetar(ev,self.cfg,self.assertTrue,{})

    def test_exame_tardio_sem_aviso(self):
        ev=self.exemplo()
        f=dict(ev[12],tipo='fala',rito='abertura')
        x=dict(ev[7],ms=40,status='expirou',valor=None)
        out={}
        projetar(ev[:7]+[f,x],self.cfg,self.assertTrue,out)
        self.assertEqual(out['continuacoes'],0)
        d=dict(ev[9],ms=41,etapa='descartado')
        proj=projetar(ev[:8]+[f,dict(ev[8],ms=40),d],self.cfg,self.assertTrue,out)
        self.assertEqual(out['avisos_enviados'],0)
        self.assertEqual(proj[-1]['texto'],f['texto'])

    def test_confirmacao_tardia_sem_continuacao(self):
        ev=self.exemplo()
        out={}
        f=dict(ev[12],tipo='fala',rito='abertura')
        proj=projetar(ev[:11]+[f,dict(ev[11],ms=15,etapa='descartado')],self.cfg,self.assertTrue,out)
        self.assertEqual(out['avisos_enviados'],1)
        self.assertEqual(out['avisos_recebidos'],0)
        self.assertEqual(proj[-1]['texto'],f['texto'])

    def test_cruzar(self):
        ev=self.exemplo()
        entrada=dict(hipotese=ev[8]['hipotese'],aviso=dict(versao='v1',fonte='c1',localizada=True),
                     autor='produto',turno=1,continuidade=dict(versao='v1'),
                     ultimo=dict(autor='produto',turno=1,texto='Primeira ideia.'))
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            def conferir():
                out={'falhas':[]}
                (p/'decisions.jsonl').write_text(json.dumps(dict(entrada=entrada,resultado=ev[8]['resultado'])))
                cruzar(p,ev,out)
                return out['ok']
            self.assertTrue(conferir())
            entrada['ultimo']['texto']='Complemento.'
            self.assertFalse(conferir())
            entrada['ultimo']['texto']='Primeira ideia.'
            entrada['aviso']['localizada']=False
            self.assertFalse(conferir())


if __name__=='__main__':
    unittest.main()

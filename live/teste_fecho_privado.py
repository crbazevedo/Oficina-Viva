"""Projeção local de duas reservas sucessivas de uma única sessão."""
import hashlib
import json
import unittest

from auditoria_especulacao import AREAS, projetar, regra, regra_fecho


def sha(texto):
    return hashlib.sha256(texto.encode()).hexdigest()


CFG={'chief':{'instructions':'Pré-leitura comum\n{"preleitura":{"versao":"v"}}'}}


def trilha():
    ev=[]
    def log(tipo,n,t,autor='chief',**dados):
        x=dict(tipo=tipo,turno=n,ms=t,autor=autor,**dados)
        ev.append(x)
        return x
    def reserva(n,t,f,rito,acao,texto,**extra):
        i=f'privada_{n}_chief'
        rid=f'resp_{n}'
        def etapa(k,ms,**dados):
            log('especulacao',n,ms,sessao='s',id=i,base=n-1,estado=k,**dados)
        cmd=dict(conversation='none',metadata=dict(turno=i),output_modalities=['audio'],
                 tool_choice='none',max_output_tokens=4096)
        etapa('pedido',t,versao='v',comando=cmd,origem=f['resposta'],rito=rito,acao=acao,para='orador',**extra)
        instr=regra_fecho(f['texto'],extra['apoios']) if extra else regra(rito,'orador',acao,f)
        etapa('instrucao',t+1,sha=sha(CFG['chief']['instructions']+'\n'+instr))
        etapa('inicio_privado',t+2,resposta=rid)
        etapa('pronta',t+3)
        etapa('gerada',t+4,resposta=rid,tokensAudio=42,saidaAudio=42,status='completed')
        if rito=='consulta':etapa('selada',t+18,resposta=rid)
        log('vez',n,t+11,rito=rito)
        log('pedido_voz',n,t+12,previa=i,comando={})
        etapa('liberada',t+13,resposta=rid)
        log('envio',n,t+13,dados=dict(type='audio.local.play',response={},previa=i))
        etapa('reproducao',t+14,resposta=rid)
        msg=json.dumps(dict(minha_fala_em_reproducao=dict(turno=n,texto=texto)),
                       ensure_ascii=False,separators=(',',':'))
        etapa('memoria',t+15,resposta=rid,item=dict(id='eco_'+i,type='message',role='user',
              content=[dict(type='input_text',text=msg)]))
        etapa('confirmada',t+16)
        return log('fala',n,t+26,rito=rito,inicio=t+14,fim=t+25,resposta=rid,
                   sessao='s',tokensAudio=42,saidaAudio=42,texto=texto)
    log('sessao',0,0,sessao='s')
    log('decisao',1,1)
    f=log('fala',1,8,'produto',rito='debate',inicio=1,fim=7,resposta='r',texto='Teste.')
    consulta=reserva(2,2,f,'consulta','consultar','Todos concordam?')
    apoios=[dict(autor=a,voto='concordo',motivo='Razão '+a) for a in AREAS]
    for v in apoios:
        log('ferramenta',2,19,v['autor'],operacao='votar',valor=dict(voto='concordo',
            acao='ouvir',alcance='integral',motivo=' '+v['motivo']+' '))
        log('voto',2,29,**v,valido=True,recebido=True,mao=False,material=False)
    log('fila',2,29,fila=[])
    log('contraste',2,30,inicio=20,previa=True,fase='votos',resultado=dict(estado='alinhado',recibo='abc'))
    log('consulta',2,31,estado='consenso',pergunta=consulta['texto'])
    reserva(3,21,consulta,'fecho','encerrar','Decidido.',apoios=apoios,cotejo='abc')
    return sorted(ev,key=lambda x:x['ms'])


class FechoPrivado(unittest.TestCase):
    def auditar(self,ev):
        out={}
        projetar(json.loads(json.dumps(ev,sort_keys=True)),CFG,self.assertTrue,out)
        return out

    def test_duas_reservas(self):
        self.assertEqual(self.auditar(trilha()),dict(reservas=2,liberadas=2,descartadas=0))

    def test_provas_necessarias(self):
        for tipo,n,alteracao in [
            ('selada',2,dict(resposta='outra')),('selada',2,dict(ms=22)),
            ('confirmada',2,dict(ms=22)),('instrucao',3,dict(sha='errado')),
            ('ferramenta',2,dict(ms=22)),('ferramenta',2,dict(autor='qualidade')),
            ('pedido',3,dict(cotejo='outro')),('pedido',3,dict(acao='consultar')),
            ('contraste',2,dict(previa=False)),('voto',2,dict(mao=True)),
            ('voto',2,dict(recebido=False)),('voto',2,dict(valido=False)),
            ('voto',2,dict(material=True)),('voto',2,dict(motivo='Outra razão')),
            ('voto',2,dict(ms=32)),('consulta',2,dict(estado='impasse')),
            ('fila',2,dict(fila=['engenharia'])),('consulta',2,dict(pergunta='Outra?'))]:
            ev=trilha()
            x=next(e for e in ev if e['turno']==n and (e['tipo']==tipo or e.get('estado')==tipo))
            x.update(alteracao)
            with self.subTest(tipo=tipo,alteracao=alteracao),self.assertRaises(AssertionError):
                self.auditar(sorted(ev,key=lambda e:e['ms']))

    def test_voto_provisorio(self):
        for k,v in dict(alcance='adicional',acao='pedir',voto='discordo',motivo='outra').items():
            ev=trilha()
            next(e for e in ev if e['tipo']=='ferramenta')['valor'][k]=v
            with self.subTest(campo=k),self.assertRaises(AssertionError):
                self.auditar(ev)

    def test_juizo_e_alerta(self):
        for tipo in ('juizo_chief','aviso_chief'):
            ev=trilha()+[dict(tipo=tipo,turno=2,ms=30,acao='reconsultar',etapa='enviado')]
            with self.subTest(tipo=tipo),self.assertRaises(AssertionError):
                self.auditar(sorted(ev,key=lambda e:e['ms']))

    def test_descartada(self):
        ev=[e for e in trilha() if e['ms']<=28]
        ev.append(dict(tipo='especulacao',turno=3,ms=29,autor='chief',sessao='s',
                       id='privada_3_chief',base=2,estado='descartada'))
        self.assertEqual(self.auditar(ev)['descartadas'],1)

    def test_voz_interrompida(self):
        ev=[e for e in trilha() if e['turno']<3 and e['ms']<=28]
        f=next(e for e in ev if e['tipo']=='fala' and e['turno']==2)
        f.update(corte=dict(prefixo_hash=sha(f['texto'])),texto='[Trecho interrompido · ouvir a gravação]')
        self.assertEqual(self.auditar(ev)['liberadas'],1)
        f['corte']['prefixo_hash']=sha(f['texto'])
        with self.assertRaises(AssertionError):self.auditar(ev)

    def test_recorte_da_memoria_conta_unidades_utf16(self):
        ev=[e for e in trilha() if e['turno']<3 and e['ms']<=28]
        f=next(e for e in ev if e['tipo']=='fala' and e['turno']==2)
        item=next(e['item'] for e in ev if e.get('estado')=='memoria')
        texto='a'*949+'🔎 mais'
        item['content'][0]['text']=item['content'][0]['text'].replace(f['texto'],texto)
        f.update(corte=dict(prefixo_hash=sha('a'*949+'�')),texto='[Trecho interrompido · ouvir a gravação]')
        self.assertEqual(self.auditar(ev)['liberadas'],1)
        f['corte']['prefixo_hash']=sha(texto[:950])
        with self.assertRaises(AssertionError):self.auditar(ev)


if __name__=='__main__':
    unittest.main()

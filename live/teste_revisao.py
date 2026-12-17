"""Casos sintéticos. Nenhuma conexão e nenhuma escrita no registro da sala."""
import copy
import json
import sys
from pathlib import Path
import unittest

import revisao

# Contrato das ferramentas sem voz.
SCHEMAS = {'conferir': {'type': 'function',
 'name': 'conferir',
 'description': 'Sem áudio, devolva as strings vazias e os três inteiros zero. Com áudio, '
                'registre as duas palavras do código. Para cada cor informe a duração FINAL '
                'em minutos. A correção substitui só o valor da cor citada, a outra fica '
                'igual. Compare os dois números finais. Se azul for menor, vence azul. Se '
                'verde for menor, vence verde. Informe a diferença em minutos entre o maior e '
                'o menor. Sem adivinhar.',
 'parameters': {'type': 'object',
                'additionalProperties': False,
                'required': ['codigo', 'azul', 'verde', 'vence', 'diferenca'],
                'properties': {'codigo': {'type': 'string'},
                               'azul': {'type': 'integer'},
                               'verde': {'type': 'integer'},
                               'vence': {'type': 'string', 'enum': ['', 'azul', 'verde']},
                               'diferenca': {'type': 'integer'}}}},
 'moderar': {'description': 'Atualize seu resumo fiel ao que ouviu, a próxima ação que você assume, e decida se deve '
                            'ouvir mais contribuições, intervir para convergência ou encerrar. Se houver impasse '
                            'explicite a necessidade de escalar. Sem decisão em nome do CEO. Máximo 220 caracteres por '
                            'campo.',
             'name': 'moderar',
             'parameters': {'additionalProperties': False,
                            'properties': {'acao': {'enum': ['seguir', 'intervir', 'encerrar'], 'type': 'string'},
                                           'proximo': {'type': 'string'},
                                           'resumo': {'type': 'string'}},
                            'required': ['resumo', 'proximo', 'acao'],
                            'type': 'object'},
             'type': 'function'},
 'palavra': {'description': 'Ouça o que mudou. Decida se tem contribuição nova, se mantém ou reformula sua intenção de '
                            'falar, ou se baixa a mão. Motivo público até 100 caracteres. Sem rascunhar a fala. Não '
                            'duplique pontos resolvidos.',
             'name': 'palavra',
             'parameters': {'additionalProperties': False,
                            'properties': {'acao': {'enum': ['pedir', 'manter', 'reformular', 'retirar', 'ouvir'],
                                                    'type': 'string'},
                                           'motivo': {'type': 'string'}},
                            'required': ['acao', 'motivo'],
                            'type': 'object'},
             'type': 'function'}}


def caso():
    ev = []
    def add(tipo, **extra):
        ev.append(dict(tipo=tipo, ms=1000*len(ev), **extra))
    counts = dict.fromkeys(revisao.VOZES,0)
    def tool(autor, k, r, n=0):
        counts[autor]+=1
        c = dict(metadata={'turno':k+'-'+str(counts[autor])},tools=[copy.deepcopy(SCHEMAS[k])],
                 output_modalities=['text'],tool_choice={'type':'function','name':k},max_output_tokens=1536)
        add('envio',autor=autor,sessao='sess_'+autor,dados=dict(type='response.create',response=c))
        add('retorno',autor=autor,sessao='sess_'+autor,turno=n,operacao=k,resposta=r,status='completed',tokensAudio=0,saidaAudio=0)
    def talk(autor, turno, rito):
        add('vez', autor=autor, turno=turno, rito=rito)
        native = autor in revisao.PAPEIS
        if native:
            add('pedido_voz', autor=autor, turno=turno, sessao='sess_'+autor, comando=dict(
                metadata=dict(turno=str(turno)), output_modalities=['audio'], tool_choice='none', max_output_tokens=800))
            add('envio',autor=autor,sessao='sess_'+autor,dados=dict(type='response.create',response=copy.deepcopy(ev[-1]['comando'])))
        inicio = ev[-1]['ms']+100
        for who in revisao.VOZES:
            if who != autor:
                add('envio',autor=who,sessao='sess_'+who,dados=dict(type='input_audio_buffer.commit'))
                add('recebido', autor=who, orador=autor, turno=turno, sessao='sess_'+who, pico=.2,
                    item='item_'+str(turno)+'_'+who, bytes=35200)
        detail = dict(sessao='sess_'+autor, resposta='resp_voz_'+str(turno), tokensAudio=0, saidaAudio=70) if native else {}
        if native:
            add('retorno',autor=autor,turno=turno,operacao='voz',status='completed',**detail)
        add('fala', autor=autor, turno=turno, rito=rito, texto='Fala sintética.', pico=.21,
            inicio=inicio, fim=ev[-1]['ms']-10, **detail)
    add('inicio', modo='prova')
    for who, voice in revisao.VOZES.items():
        add('sessao', autor=who, voz=voice, modelo='gpt-realtime-2.1', sessao='sess_'+who)
    for who in revisao.VOZES:
        tool(who,'conferir','neg_'+who)
        add('controle', azul=0, verde=0, autor=who, codigo='', vence='', diferenca=0, resposta='neg_'+who, sessao='sess_'+who, tokensAudio=0)
    add('estimulo',sha256='b'*64)
    talk('sonda',0,'sonda')
    for who in revisao.VOZES:
        tool(who,'conferir','resp_sonda_'+who)
        add('resposta_sonda', azul=8, verde=20, autor=who, sessao='sess_'+who, resposta='resp_sonda_'+who, call='call_'+who, codigo='Órbita-canela',
            vence='AZUL', diferenca=12, tokensAudio=0)
    add('envio',autor='produto',sessao='sess_produto',dados=dict(type='conversation.item.create',
              item=dict(type='function_call_output',call_id='call_produto',output='{"estado":"abertura"}')))
    talk('produto',1,'abertura')
    talk('engenharia',2,'debate')
    talk('qualidade',3,'debate')
    tool('produto','palavra','rev_1',3)
    add('revisao', turno=3, sessao='sess_produto', autor='produto', acao='retirar', motivo='A questão foi respondida.')
    tool('chief','moderar','nota_1',3)
    add('sintese', turno=3, autor='chief', sessao='sess_chief', resumo='Síntese sintética', proximo='Registrar o resultado.')
    talk('chief',4,'fecho')
    add('encerramento', ok=True)
    prova=dict(ok=True, controle=True, por_papel=dict.fromkeys(revisao.VOZES,True), gabarito=dict(
        codigo='orbita canela', vence='azul', diferenca=12, azul=8, verde=20, texto='Sonda sintética', sha256='b'*64))
    return ev, prova


def selecionar(ev, tipo, **filtros):
    return next(e for e in ev if e['tipo']==tipo and all(e.get(k)==v for k,v in filtros.items()))


class Estrutura(unittest.TestCase):
    def setUp(self):
        self.ev, self.prova=caso()
    def alterar(self, tipo, **filtros):
        return selecionar(self.ev, tipo, **filtros)
    def nega(self):
        a=revisao.conferir(self.ev,self.prova)
        self.assertFalse(a['ok'])
        self.assertTrue(a['falhas'])
    def test_contrato_positivo(self):
        a=revisao.conferir(self.ev,self.prova)
        self.assertEqual(a,dict(ok=True,falhas=[],sessoes=4,falas=4,acertos=4,entregas=16,esperadas=16))
    def test_troca_de_papel(self):
        self.alterar('fala',turno=2)['autor']='qualidade'
        self.nega()
    def test_reuso_de_sessao(self):
        for e in self.ev:
            if e.get('autor')=='produto' and 'sessao' in e:
                e['sessao']='sess_engenharia'
        self.nega()
    def test_reuso_de_resposta(self):
        self.alterar('fala',turno=2)['resposta']=self.alterar('fala',turno=1)['resposta']
        self.nega()
    def test_fala_pronta(self):
        for k,v in (('input',[{'type':'input_text','text':'Fale isso.'}]), ('instructions','Leia.'),
                    ('texto','Leia.'), ('metadata',{'turno':'1','texto':'Leia.'}),('output_modalities',['text'])):
            with self.subTest(chave=k):
                ev=copy.deepcopy(self.ev)
                selecionar(ev,'pedido_voz',turno=1)['comando'][k]=v
                self.assertFalse(revisao.conferir(ev,self.prova)['ok'])
    def test_sem_entrega_fora_da_fila(self):
        self.ev.remove(self.alterar('recebido', turno=2, autor='chief'))
        self.nega()
    def test_recebimento_falso(self):
        self.alterar('recebido', turno=2, autor='chief')['autor']='qualidade'
        self.nega()
    def test_entrega_sem_sinal(self):
        self.alterar('recebido')['pico']=0
        self.nega()
    def test_sem_audio_nativo(self):
        self.alterar('fala',turno=1)['saidaAudio']=0
        self.nega()
    def test_pedido_fora_de_ordem(self):
        self.alterar('pedido_voz',turno=1)['ms']=1
        self.nega()
    def test_pedido_ausente(self):
        self.ev.remove(self.alterar('pedido_voz',turno=1))
        self.nega()
    def test_saida_antecipada(self):
        self.ev.pop()
        self.nega()
    def test_sem_fecho(self):
        self.ev=[e for e in self.ev if e.get('turno')!=4]
        self.nega()
    def test_sem_acao(self):
        self.alterar('sintese')['proximo']=''
        self.nega()
    def test_fallback(self):
        self.alterar('fala',turno=2)['fallback']='tts'
        self.nega()
    def test_correcao_ignorada(self):
        self.alterar('resposta_sonda')['azul']=13
        self.assertFalse(revisao.conferir(self.ev,self.prova)['ok'])
    def test_controle_contaminado(self):
        self.alterar('controle')['vence']='azul'
        self.nega()
    def test_numeros_convertidos_sem_permissao(self):
        self.alterar('resposta_sonda')['diferenca']='12'
        self.nega()
    def test_inferencia_errada(self):
        self.alterar('resposta_sonda')['vence']='verde'
        self.nega()
    def test_gabarito_inconsistente(self):
        self.prova['gabarito']['verde']=11
        self.nega()
    def test_rejeicao_do_servidor(self):
        self.prova['ok']=False
        self.nega()
    def test_dados_incompletos(self):
        for ev in [None,[],[{}],[1],[dict(tipo=['recebido'])]]:
            self.assertFalse(revisao.conferir(ev,None)['ok'])
            self.assertIn('Evidência insuficiente',revisao.pagina('prova',ev,None))
    def test_gravacao_ausente(self):
        pagina=revisao.pagina('prova',self.ev,self.prova,dict(ok=False,falhas=['Gravação ausente.']))
        self.assertIn('Evidência insuficiente',pagina)
        self.assertIn('Gravação ausente.',pagina)
    def test_envio_sem_pedido(self):
        self.ev.remove(self.alterar('envio'))
        self.nega()
    def test_injecao_na_ferramenta(self):
        self.alterar('envio')['dados']['response']['tools'][0]['description']+=' Resposta pronta'
        self.nega()
    def test_injecao_no_canal(self):
        e=copy.deepcopy(self.alterar('envio'))
        e['dados']={'type':'conversation.item.create','item':{'type':'message','content':'fala secreta'}}
        self.ev.insert(self.ev.index(self.alterar('envio')),e)
        self.nega()
    def test_comando_discrepante(self):
        e=next(e for e in self.ev if e['tipo']=='envio' and e['dados'].get('response',{}).get('tool_choice')=='none')
        e['dados']['response']['input']='Texto pronto'
        self.nega()
    def test_transicao_abertura(self):
        i = self.ev.index(self.alterar('vez',turno=1))-1
        self.ev.pop(i)
        self.nega()
        def conceder():
            return dict(tipo='envio',ms=self.ev[i]['ms'],autor='produto',sessao='sess_produto',
                        dados=dict(type='conversation.item.create',item=dict(type='function_call_output',
                                  call_id='call_produto',output='{"estado":"abertura"}')))
        self.ev.insert(i,conceder())
        self.assertTrue(revisao.conferir(self.ev,self.prova)['ok'])
        self.ev[i]['dados']['item']['call_id']='call_chief'
        self.nega()
        self.ev[i]=conceder()
        self.ev.insert(i,conceder())
        self.nega()
    def test_nota_posterior(self):
        html=revisao.pagina('exemplo',self.ev,self.prova,dict(ok=True,observacao='<nota>'))
        self.assertIn('Evidência técnica conferida',html)
        self.assertIn('&lt;nota&gt;',html)
    def test_troca_audio(self):
        self.alterar('estimulo')['sha256']='a'*64
        self.nega()
    def test_html_seguro(self):
        self.alterar('fala',turno=3)['texto']='<script>mal()</script>'
        html=revisao.pagina('prova',self.ev,self.prova)
        self.assertIn('&lt;script&gt;',html)
        self.assertNotIn('<script>',html)
        self.assertEqual(html.count('href="/audio/prova#t='),5)
        with self.assertRaises(ValueError):
            revisao.pagina('../mal',self.ev,self.prova)


def conferir_arquivo(pasta):
    """Rodar os testes de adulteração em cópias em memória de uma sessão já concluída."""
    ler=lambda nome:json.loads((pasta/nome).read_bytes())
    ev, prova=ler('eventos.json'),ler('prova.json')
    real=revisao.conferir(ev,prova)
    if not real['ok']:
        raise ValueError(real['falhas'])
    def trocar(v):
        for e in v:
            if e.get('autor')=='chief' and 'sessao' in e:
                e['sessao']=selecionar(v,'sessao',autor='produto')['sessao']
    def comando(v):
        return next(e['dados']['response'] for e in v if e['tipo']=='envio'
                    and e['dados'].get('response',{}).get('tool_choice')=='none')
    testes = {
        'troca de papel': lambda v: selecionar(v,'fala',rito='abertura').update(autor='chief'),
        'sessão reutilizada': trocar,
        'resposta repetida': lambda v: selecionar(v,'fala',rito='fecho').update(
             resposta=selecionar(v,'fala',rito='abertura')['resposta']),
        'texto na solicitação real': lambda v: comando(v).update(input=[{'type':'input_text','text':'Fala pronta'}]),
        'controle contaminado': lambda v: selecionar(v,'controle').update(codigo=prova['gabarito']['codigo']),
        'falha na sonda': lambda v: selecionar(v,'resposta_sonda').update(diferenca=-1),
        'entrega ausente': lambda v: v.remove(selecionar(v,'recebido',turno=1)),
    }
    for nome, teste in testes.items():
        copia=copy.deepcopy(ev)
        teste(copia)
        if revisao.conferir(copia,prova)['ok']:
            raise ValueError('Alteração não detectada em '+nome)
    return dict(registro=pasta.name,criterios=real,alteracoes_detectadas=list(testes))


if __name__=='__main__':
    if sys.argv[1:2]==['--registro'] and len(sys.argv)==3:
        print(json.dumps(conferir_arquivo(Path(sys.argv[2])),ensure_ascii=False))
    else:
        unittest.main()

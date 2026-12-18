"""Evidência do protocolo 11. Não se infere mudança de posição de um ACK."""
from hashlib import sha256
import json
import consenso

JULGAR='d3f43716eac161f73a9745ae438073cb47734dd2b45c6b907ea041fcd5fdd8fa'
AREAS={'produto','qualidade','engenharia','ceo'}

def fontes(ev,n,fase):
    todos=[];ult={}
    for e in ev:
        a=e.get('autor')
        if a not in AREAS:continue
        t=e['tipo'];j=e.get('turno',0)
        if t=='fala' and j<n:
            todos.append(dict(id='fala_'+str(j),autor=a,classe='fala',texto=e['texto'][:1600]))
        elif t=='conviccao' and j<n and e['posicao']:
            x=dict(id=f'parecer_{j}_{a}',autor=a,classe='parecer',texto=' '.join(filter(None,(e['posicao'],e['fundamento'])))[:1600])
            todos.append(x);ult['parecer',a]=x
        elif fase=='votos' and j==n and t=='ferramenta' and e['operacao']=='votar':
            v=e['valor']
            x=dict(id=f'voto_{j}_{a}',autor=a,classe='voto',
                   texto=' '.join(v[k] for k in ('voto','motivo','posicao','fundamento') if v.get(k))[:1600])
            todos.append(x);ult['voto',a]=x
    return [x for x in todos if x['classe']=='fala' or x is ult[x['classe'],x['autor']]][-14:]

def entrada(ev,n,fase,versao,prioridade=None):
    fala,=[e for e in ev if e['tipo']=='fala' and e['turno']==n and e['autor']=='chief' and e['rito']=='consulta']
    proposta,=[e['proposta'] for e in ev if e['tipo']=='consulta' and e['estado']=='aberta' and e['turno']==n]
    trechos=fala.get('segmentos',[fala])
    return dict(fase=fase,turno=n,versao=versao,pergunta=trechos[0 if fase=='consulta' else -1]['texto'],
                proposta=proposta,fontes=fontes(ev,n,fase),**(dict(prioridade=prioridade) if prioridade is not None else {}))

def _json(x,ordenar=False):
    return json.dumps(x,ensure_ascii=False,separators=(',',':'),sort_keys=ordenar)

def auditar(ev,cfg,exigir,out):
    memoria=json.loads(cfg['chief']['instructions'].split('Memória da área\n')[1].split('\nPré-leitura comum')[0])
    v=memoria['versao']
    prioridade=(memoria.get('prioridade') or '') if ev[0].get('cotejo') else None
    chefe,=[x['sessao'] for x in ev if x['tipo']=='sessao' and x['autor']=='chief']
    consultas={x['turno']:x for x in ev if x['tipo']=='fala' and x['rito']=='consulta'}
    visto={};fases={};limpo=[];retomadas=set();corrente=0;tempo=0
    total_avisos=0;total_recebidos=0;reconsultas=0
    respostas={x['resposta'] for x in ev if x['tipo'] in ('retorno','exame') and x.get('resposta')}
    for e in ev:
        t=e['tipo'];a=e.get('autor');n=e.get('turno');ms=e['ms']
        exigir(tempo<=ms,'Tempo de conferência inválido.');tempo=ms
        if t=='vez':corrente=n
        d=e.get('dados',{})
        if t=='envio' and d.get('item',{}).get('type')=='message' and a=='chief':
            k=corrente,'votos' if d['item']['id'].endswith('_votos') else 'consulta'
            tipo='mensagem'
        elif t=='envio' and str(d.get('event_id','')).startswith('julgar_'):
            k=corrente,'votos' if d['event_id'].endswith('_votos') else 'consulta'
            tipo='pedido'
        elif t in ('aviso_chief','juizo_chief','contraste'):
            k=n,e['fase'];tipo=e.get('etapa',t)
        else:
            if t=='consulta' and e['estado']=='consenso':
                b=visto[n,'votos']
                exigir(b['resultado']['estado']=='alinhado' or b.get('acao')=='manter','Fecho sem avaliação válida dos votos.')
            if t=='consulta' and e['estado']=='reformulada':
                aberto=next(x for x in ev if x['tipo']=='consulta' and x['estado']=='aberta' and x['turno']==n)
                exigir(n in retomadas or aberto.get('razao') in ('revisao_chief','verificacao_inconclusiva'),
                       'Mudança sem nova consulta.')
            limpo.append(e);continue
        n,f=k
        exigir(f in ('consulta','votos') and n in consultas and a=='chief' and e['sessao']==chefe,
               'Conferência sem consulta do Chief.')
        exigir(corrente==n or tipo in ('contraste','expirou'),'Aviso fora de turno.')
        voz=consultas[n];primeira=voz.get('segmentos',[voz])[0]
        if tipo=='contraste':
            dados=entrada(ev,n,f,v,prioridade)
            r=e['resultado']
            if f=='consulta':
                exigir(primeira['inicio']<=e['inicio']<=primeira['fim'] and e['inicio']<=ms,'Exame fora da voz.')
            else:
                votos=[x for x in ev if x['tipo']=='voto' and x['turno']==n]
                previa=e.get('previa') is True
                if previa:
                    posicoes={x['autor']:x['valor'] for x in ev if x['tipo']=='ferramenta' and x['turno']==n
                             and x['operacao']=='votar' and x['ms']<=e['inicio']}
                    exigir(ev[0].get('continua') and set(posicoes)==AREAS-{'ceo'} and
                           all(v.get('voto')=='concordo' and v.get('alcance')=='integral' and v.get('acao')=='ouvir'
                               for v in posicoes.values()),'Cotejo antecipado sem três posições explícitas.')
                limite=ms if previa else e['inicio']
                exigir(len(votos)==3 and all(x['voto']=='concordo' and x['ms']<=limite for x in votos)
                       and voz['fim']<=limite<=ms,'Verificação sem os votos da rodada.')
            ref=next((s for s in dados['fontes'] if s['id']==r['fonte']),{})
            exigir(k not in visto and e['origem']==ref.get('autor','') and
                (r['estado']=='falha' or consenso.conferir(dados,r)),'Fonte ou prova da análise divergente.')
            visto[k]=dict(resultado=r,ref=ref)
            fases[k]='contraste'
            continue
        b=visto[k];r=b['resultado'];ref=b['ref']
        exigir(r['estado']=='alerta','Aviso sem divergência identificada.')
        uid=f'chief_{n}_{f}'
        if t=='aviso_chief':exigir(e['id']==uid,'Identificador divergente.')
        anterior=fases[k]
        if tipo=='enviado':
            exigir(anterior=='contraste' and (f=='votos' or ms<primeira['fim']),'Envio obsoleto.')
            total_avisos+=1
        elif tipo=='mensagem':
            alerta=dict(turno=n,fase=f,versao=v,tipo=r['tipo'],autor=ref['autor'],classe=ref['classe'],
                        fonte=ref['id'],trecho=r['trecho'])
            if prioridade:alerta['prioridade_previa']=prioridade
            msg=dict(id=uid,type='message',role='user',content=[dict(type='input_text',text=_json(dict(alerta_consenso=alerta)))])
            exigir(anterior=='enviado' and d==dict(type='conversation.item.create',item=msg),'Trecho do aviso adulterado.')
        elif tipo=='recebido':
            exigir(anterior=='mensagem','ACK sem envio ao Chief.')
            total_recebidos+=1
        elif tipo=='pedido':
            chave=f'julgar_{n}_{f}'
            tool,=d['response']['tools']
            esperado=dict(type='response.create',event_id=chave,response=dict(conversation='none',metadata=dict(turno=chave),
                output_modalities=['text'],tools=[tool],tool_choice=dict(type='function',name='julgar'),max_output_tokens=1600))
            exigir(anterior=='recebido' and d==esperado and sha256(_json(tool,True).encode()).hexdigest()==JULGAR,
                   'Juízo sem recebimento ou instruções divergentes.')
        elif tipo=='juizo_chief':
            exigir(anterior=='pedido' and e['acao'] in ('manter','reconsultar','incerto') and type(e['aplicado']) is bool,
                   'Juízo não solicitado.')
            if e['aplicado']:
                exigir(e['acao']!='incerto' and e['status']=='completed' and e['resposta'] and e['resposta'] not in respostas
                       and e['motivo'] and len(e['motivo'])<=240,'Juízo sem resposta do Chief.')
                respostas.add(e['resposta']);b['acao']=e['acao']
                if e['acao']=='reconsultar':
                    reconsultas+=1
                    if f=='consulta':retomadas.add(n)
        else:
            exigir(tipo=='expirou' and anterior in ('contraste','mensagem'),'Estado inválido no aviso.')
        fases[k]=tipo
    for n,x in consultas.items():
        exigir((n,'consulta') in visto and bool(x.get('segmentos'))==(n in retomadas),'Segmento sem nova consulta ou falta da checagem.')
    for k,b in visto.items():
        if b['resultado']['estado']=='alerta':
            exigir(fases[k] in ('juizo_chief','expirou'),'Alerta sem desfecho.')
    out.update(contrastes=len(visto),avisos_chief=total_avisos,recebidos_chief=total_recebidos,reconsultas_chief=reconsultas)
    limpo[0]=dict(ev[0],protocolo=10,contraste=True)
    return limpo,retomadas

def cruzar(p,ev,out):
    arq=p/'contrastes.jsonl'
    linhas=[json.loads(x) for x in arq.read_text().splitlines()] if arq.exists() else []
    reais=[e for e in ev if e['tipo']=='contraste' and e['resultado']['estado']!='falha']
    for e in reais:
        matches=[x for x in linhas if x['resultado']==e['resultado']]
        if len(matches)!=1:
            out['falhas'].append('Registro do detector ausente ou repetido.');continue
        d=matches[0]['entrada']
        if d!=entrada(ev,e['turno'],e['fase'],d['versao'],d.get('prioridade')) or not consenso.conferir(d,e['resultado']):
            out['falhas'].append('Recibo de outra rodada.')
    out['ok']=not out['falhas']

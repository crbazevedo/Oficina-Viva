"""Vincula a geração privada à autorização e à cópia de memória da mesma voz.

A projeção devolvida é só para os verificadores do protocolo anterior. O
diário bruto preserva o pedido remoto e a liberação local em tempos distintos.
"""
import hashlib,json

AREAS=('produto','engenharia','qualidade')

def _recorte(texto,n):
    # String.slice conta unidades UTF-16. TextEncoder substitui um par cortado.
    return texto.encode('utf-16-le','surrogatepass')[:n*2].decode('utf-16-le','replace')

def regra_fecho(pergunta,apoios):
    # A serialização do arquivo pode reordenar as chaves de cada voto.
    votos=[{k:v[k] for k in ('autor','voto','motivo')} for v in apoios]
    campos=json.dumps(dict(estado='fecho',pergunta=pergunta,apoios=votos),separators=(',',':'),ensure_ascii=False)
    return 'Fecho privado condicional. Considere exclusivamente a pergunta da consulta e os três votos abaixo. Resuma o acordo no escopo exato aprovado, assuma o próximo passo e encerre uma única vez. Não acrescente condições ou ações não votadas. A sala só reproduz com consenso efetivo. '+campos

def _fecho(ev,p,f,partes,aplicadas,vezes,exigir):
    q=p['pedido'];b=q['base'];t=q['ms']
    i=f'privada_{b}_chief'
    anterior=partes.get(i,{})
    ordem={id(x):j for j,x in enumerate(ev)}
    def antes(x,y):return ordem[id(x)]<ordem[id(y)]
    exigir(q['autor']==f['autor']=='chief' and f['rito']=='consulta' and
           q['acao']=='encerrar' and q['para']=='orador' and not f.get('corte') and
           i in aplicadas and anterior['pedido']['rito']=='consulta' and
           all(k in anterior and antes(anterior[k],q) for k in ('selada','gerada','confirmada','reproducao')) and
           f['inicio']<=t<=f['fim'] and q.get('cotejo') and isinstance(q['cotejo'],str),
           'Fecho sem consulta privada selada, gerada e confirmada.')
    turno=[x for x in ev if x.get('turno')==b]
    ferramentas=[x for x in turno if x['tipo']=='ferramenta' and x['operacao']=='votar']
    exigir(len(ferramentas)==3 and {x['autor'] for x in ferramentas}==set(AREAS) and
           all(antes(x,q) and f['inicio']<=x['ms'] for x in ferramentas),
           'Fecho sem três manifestações prévias na consulta.')
    apoios=[]
    for a in AREAS:
        v=next(x['valor'] for x in ferramentas if x['autor']==a)
        exigir(v.get('voto')=='concordo' and v.get('alcance')=='integral' and
               v.get('acao')=='ouvir' and isinstance(v.get('motivo'),str) and v['motivo'].strip(),
               'Fecho com voto provisório divergente ou condicionado.')
        apoios.append(dict(autor=a,voto='concordo',motivo=_recorte(v['motivo'].strip(),250)))
    exigir(q.get('apoios')==apoios,'Projeção de voto ou motivo divergente.')
    if 'descartada' in p:return
    vez=vezes[q['turno']]
    votos=[x for x in turno if x['tipo']=='voto']
    consenso=[x for x in turno if x['tipo']=='consulta' and x['estado']=='consenso']
    exigir(len(consenso)==1 and consenso[0]['pergunta']==f['texto'] and antes(consenso[0],vez) and
           len(votos)==3 and {x['autor'] for x in votos}==set(AREAS) and
           all(antes(f,x) and antes(x,consenso[0]) and x['valido'] is True and x['recebido'] is True and
               x['mao'] is False and x['material'] is False and
               dict(autor=x['autor'],voto=x['voto'],motivo=x['motivo']) in apoios for x in votos),
           'Fecho liberado sem os mesmos três votos e consenso efetivo.')
    cotejo=[x for x in turno if x['tipo']=='contraste' and x['fase']=='votos']
    exigir(len(cotejo)==1 and cotejo[0].get('previa') is True and cotejo[0]['autor']=='chief' and
           cotejo[0]['inicio']<=t and antes(cotejo[0],consenso[0]) and
           cotejo[0]['resultado']['estado']=='alinhado' and cotejo[0]['resultado']['recibo']==q['cotejo'],
           'Sem correspondência com o cotejo prévio dos votos.')
    fila=next((x['fila'] for x in reversed(ev) if x['tipo']=='fila' and antes(x,p['liberada'])),[])
    exigir(fila==[] and not any(x['tipo']=='aviso_chief' or
           x['tipo']=='juizo_chief' and x.get('acao')!='manter' or
           x['tipo']=='contraste' and x['resultado']['estado']=='alerta' for x in turno),
           'Fecho com fila ou alerta pendente.')

def regra(rito,para,acao,f):
    campos=json.dumps(dict(estado=rito,para=para,acao=acao,orador=f['autor'],legenda_em_reproducao=f['texto']),separators=(',',':'),ensure_ascii=False)
    return 'Reserva de voz privada. A reflexão terminou e sua próxima intervenção pode receber a palavra. Gere agora sua fala em voz natural para este papel. Use a legenda nativa da última ferramenta e sua avaliação. Não mencione controles. Formule livremente o conteúdo. A sala só tocará o áudio se sua vez for confirmada. '+campos

def projetar(ev,cfg,exigir,out):
    def pegar(tipo):
        return [e for e in ev if e['tipo']==tipo]
    sessoes={e['autor']:e['sessao'] for e in pegar('sessao')}
    falas={e['turno']:e for e in pegar('fala')}
    vezes={e['turno']:e for e in pegar('vez')}
    pedidos={};partes={};aplicadas=set();usadas=set();bases=set()
    trilha=[];tempo=0
    for e in ev:
        exigir(e['ms']>=tempo,'Ordem da reserva divergente.')
        tempo=e['ms']
        a,n=e.get('autor'),e.get('turno')
        if e['tipo']=='especulacao':
            i=e['id'];k=e['estado']
            exigir(e['sessao']==sessoes[a] and i=='privada_'+str(n)+'_'+a and e['base']==n-1 and
                   k in {'pedido','instrucao','gerada','inicio_privado','pronta','liberada','descartada','falha',
                         'selada','reproducao','memoria','confirmada','memoria_falhou','memoria_expirou'},'Evento de reserva inválido.')
            if k=='pedido':
                exigir(i not in partes and n not in bases and len(partes)<20,'Previsão repetida ou fora do orçamento.')
                partes[i]={};bases.add(n)
            exigir(k not in partes[i] and partes[i].get('pedido',e)['autor']==a,'Origem ou etapa da previsão duplicada.')
            if k=='selada':
                exigir(a=='chief' and partes[i]['pedido']['rito']=='consulta' and
                       'inicio_privado' in partes[i] and e['resposta']==partes[i]['inicio_privado']['resposta'],
                       'Fim de captura sem áudio privado correspondente.')
            partes[i][k]=e
            continue
        if e['tipo']=='pedido_voz' and 'previa' in e:
            i=e['previa']
            exigir(i in partes and i not in pedidos and e['turno']==partes[i]['pedido']['turno'] and
                   a==partes[i]['pedido']['autor'] and vezes[n]['ms']<=tempo,'Pedido privado fora da concessão.')
            pedidos[i]=e
        if e['tipo']=='envio' and e['dados']['type']=='audio.local.play':
            d=e['dados'];i=d['previa']
            exigir(i not in aplicadas and i in pedidos and 'liberada' in partes[i] and
                   a==pedidos[i]['autor'] and set(d)=={'type','response','previa'} and
                   d['response']==pedidos[i]['comando'] and pedidos[i]['ms']<=partes[i]['liberada']['ms']<=tempo,
                   'Reprodução sem autorização.')
            aplicadas.add(i)
            # Equivalência de controle para os validadores antigos. Nunca persistir esta projeção.
            e=dict(e,dados=dict(type='response.create',response=d['response']))
        trilha.append(e)
    for i,p in partes.items():
        q=p['pedido'];a=q['autor'];n=q['turno'];b=n-1;f=falas[b]
        fecho=q['rito']=='fecho'
        if fecho:_fecho(ev,p,f,partes,aplicadas,vezes,exigir)
        instr=cfg[a]['instructions']+'\n'+(regra_fecho(f['texto'],q['apoios']) if fecho else regra(q['rito'],q['para'],q['acao'],f))
        versao=json.loads(cfg[a]['instructions'].split('Pré-leitura comum\n',1)[1].split('\nAnexo exclusivo',1)[0])['preleitura']['versao']
        par=q['rito'] in ('explicacao','confirmacao')
        if par:
            explica=q['rito']=='explicacao'
            exigir(q['acao']=='esclarecer' and q['para']==f['autor'] and
                   f['rito']==('pergunta' if explica else 'explicacao') and
                   any(e['estado']=='aberta' and e['origem']+(1 if explica else 2)==b and e['ms']<=q['ms'] and
                       (e['para'] if explica else e['autor'])==a and
                       (e['autor'] if explica else e['para'])==f['autor'] for e in pegar('duvida')) and
                   any(e['turno']==b and e['autor']==a and e['ms']<=q['ms'] for e in pegar('fragmento')),
                   'Reserva de diálogo sem par ou áudio.')
        exigir(q['versao']==versao and q['comando']==dict(conversation='none',metadata=dict(turno=i),
               output_modalities=['audio'],tool_choice='none',max_output_tokens=4096) and
               p['instrucao']['sha']==hashlib.sha256(instr.encode()).hexdigest() and
               (fecho or a!=f['autor']) and f['inicio']<=q['ms']<=f['ms'] and q['origem']==f['resposta'] and not f.get('segmentos')
               and (fecho or par or q['rito'] in ('debate','revisao','pergunta','correcao','consulta')
                    and any(e['turno']==b and e['autor']==a and e['ms']<=q['ms'] for e in pegar('decisao'))),
               'Pedido especulativo sem parecer ou com contexto divergente.')
        if 'descartada' in p:
            exigir(not {'memoria','confirmada','liberada','reproducao'}&set(p) and i not in pedidos and i not in aplicadas,
                   'Reserva descartada chegou à sala.')
            if 'gerada' in p:
                exigir(all(t['resposta']!=p['gerada']['resposta'] for t in pegar('retorno')),'Áudio descartado foi reutilizado.')
            continue
        g=partes[i]['gerada'];l=p['liberada'];v=vezes[n];proxima=falas[n]
        voz=(proxima.get('segmentos') or [proxima])[0]
        exigir(i in aplicadas and g['status']=='completed' and g['resposta'] not in usadas and
               all(p[k]['resposta']==voz['resposta'] for k in ('gerada','inicio_privado','liberada','reproducao','memoria')) and
               all(voz[k]==g[k] for k in ('tokensAudio','saidaAudio','sessao')) and
               f['fim']<=v['ms']<=l['ms']<=voz['inicio'] and q['ms']<=p['pronta']['ms']<=l['ms'] and
               p['reproducao']['ms']>=voz['inicio'] and p['reproducao']['ms']<=voz['fim'] and
               (v['autor'],v['rito'])==(a,q['rito']) and
               not any(e['tipo'] in ('nudge','aviso_chief') and e['turno']==b and e['etapa']=='recebido'
                       and q['ms']<e['ms']<=l['ms'] for e in ev),'Voz especulativa sem liberação válida.')
        usadas.add(g['resposta'])
        if a=='chief':
            exigir(fecho or q['rito']=='consulta' and q['acao']=='consultar' and f['rito']!='consulta','Previsão de fecho indevida.')
        elif not par:
            exigir(any(e['turno']==b and e['autor']==a and e['acao']==q['acao'] and e['para']==q['para'] and
                       e['conteudo'] and not e['inconclusiva'] and e['ms']<=v['ms'] for e in pegar('revisao')),
                   'Mudança de intenção não descartada.')
        texto=voz['texto']
        if voz.get('corte'):
            texto=json.loads(p['memoria']['item']['content'][0]['text'])['minha_fala_em_reproducao']['texto']
            exigir(isinstance(texto,str) and texto and
                   hashlib.sha256(_recorte(texto,950).encode()).hexdigest()==voz['corte']['prefixo_hash'],
                   'Memória da voz interrompida não corresponde ao prefixo nativo.')
        msg=json.dumps(dict(minha_fala_em_reproducao=dict(turno=n,texto=texto)),ensure_ascii=False,separators=(',',':'))
        exigir(p['memoria']['item']==dict(id='eco_'+i,type='message',role='user',content=[dict(type='input_text',text=msg)]) and
               max(g['ms'],voz['inicio'])<=p['memoria']['ms']<=p['confirmada']['ms'],'Memória sem confirmação ou divergente da voz.')
    exigir(set(pedidos)==aplicadas,'Falta vínculo da voz antecipada.')
    out.update(reservas=len(partes),liberadas=len(aplicadas),descartadas=len(partes)-len(aplicadas))
    return trilha

"""Comprovação temporal do conselho em paralelo. Os relógios são os da sala."""
import json
from hashlib import sha256
from pathlib import Path

def auditar(ev,exigir,out):
    areas={'produto','engenharia','qualidade','chief'}
    falas={e['turno']:e for e in ev if e['tipo']=='fala'}
    sessoes={e['autor']:e['sessao'] for e in ev if e['tipo']=='sessao'}
    vistos=set();fragmentos={};leitura={};avaliacoes={};pendentes={}
    itens={e['item'] for e in ev if e['tipo']=='recebido'}
    pesquisas={};sobreposicao=set();cedo=0;chamadas=0;ativos={}
    for e in ev:
        t=e['tipo'];a=e.get('autor');n=e.get('turno');k=(a,n)
        f=falas.get(n)
        if t=='barramento':
            exigir(n not in vistos and f and e['orador']==f['autor'] and set(e['ouvintes'])==areas-{f['autor']}
                   and len(set(e['ouvintes']))==len(e['ouvintes']),'Saída de áudio divergente ou incompleta.')
            vistos.add(n)
        elif t=='fragmento':
            exigir(n in vistos and f and a in areas-{f['autor']} and e['sessao']==sessoes[a] and
                   e['orador']==f['autor'] and e['item'] not in itens and e['pico']>.001 and e['bytes']>1000 and
                   e['ms']>=f['inicio'],'Trecho sem áudio, repetido ou de outra sessão.')
            itens.add(e['item'])
            fragmentos.setdefault(k,[]).append(e)
            leitura.pop(k,None)
        elif t=='ferramenta' and e['operacao']=='acompanhar':
            exigir(k in fragmentos and k not in leitura and e['saidaAudio']==0,'Interpretação sem trecho.')
            leitura[k]=e
        elif t=='paralela':
            exigir(k in leitura and e['fragmento']==len(fragmentos[k]) and
                   leitura[k]['ms']<=e['inicio']<=e['ms'],'Avaliação antecipada sem leitura correspondente.')
            d=e['resultado']
            avaliacoes[k]=e
            if d['origem']=='decisions':
                chamadas+=1
                if f and f['inicio']<=e['inicio']<=e['ms']<f['fim']:
                    cedo+=1;sobreposicao.add(k)
                if d['acao']=='consultar':pendentes[k]=d
        elif t=='pesquisa':
            if e['estado']=='iniciada':
                d=pendentes.pop(k,{})
                exigir(d.get('fonte')==e['fonte'] and d.get('prazo_ms')==e['prazo_ms']
                      and k not in ativos,'Pesquisa sem decisão válida.')
                ativos[k]=e['tarefa'];pesquisas[e['tarefa']]=k
            elif e['estado'] not in ('parcial',):
                exigir(ativos.pop(k,None)==e.get('tarefa'),'Término de outra pesquisa.')
        elif t=='evidencia':
            x=e['consulta']
            exigir(k in leitura and set(x)<= {'acao','estado','resultados','fonte','tarefa'} and
                   x.get('acao') in ('consultar','esperar','aproveitar','ouvir','cancelar','sinalizar','retirar') and
                   x.get('fonte') in ('documento','dados','web','nenhuma') and
                   x.get('estado') in ('sem_consulta','cancelada','falha','aproveitada','concluida','prazo','em_curso') and
                   len(x['resultados'])<=4,'Resposta fora do protocolo.')
            if x.get('estado')=='em_curso':
                ultima=avaliacoes[k]['resultado']
                exigir(ativos.get(k)==x.get('tarefa') and k in ativos and not x['resultados'] and
                       ultima['origem']=='decisions' and ultima['acao']==x['acao']=='esperar' and
                       ultima['fonte']==x['fonte'],'Espera sem decisão ou pesquisa em curso.')
            for r in x['resultados']:
                exigir(pesquisas.get(x.get('tarefa'))==k and set(r)=={'ref','texto','sha256'} and
                    len(r['texto'])<=380 and len(r['ref'])<=120 and sha256(r['texto'].encode()).hexdigest()==r['sha256'],
                    'Achado sem origem verificável.')
    exigir(vistos==set(falas) and not ativos,'Falta barramento ou pesquisa sem desfecho.')
    exigir(cedo>0,'Nenhuma decisão de ouvinte comprovada durante a fala.')
    out.update(fragmentos=sum(map(len,fragmentos.values())),investigacoes=chamadas,durante=cedo,
               ouvintes_por_turno=len(sobreposicao),pesquisas=len(pesquisas))

def cruzar(p,ev,out):
    def ler(nome):
        return [json.loads(s) for s in (p/nome).read_text().splitlines()] if (p/nome).exists() else []
    chamadas=ler('decisions.jsonl')
    recebidas={x['resultado']['id']:x for x in chamadas}
    if ev and ev[0].get('protocolo') in (10,11,12):
        falas = {e['turno']:e for e in ev if e['tipo']=='fala'}
        ids = set()
        for e in ev:
            if e['tipo'] != 'atencao':
                continue
            r = e['resultado']
            linha = recebidas.get(r['id'],{})
            entrada = linha.get('entrada',{})
            aviso = entrada.get('aviso',{})
            f = falas.get(e['turno'],{})
            voz = f.get('segmentos',[f])[0]
            # slice(0,950) do JavaScript conta unidades de código UTF-16.
            prefixo = voz.get('texto','').encode('utf-16-le')[:1900].decode('utf-16-le',errors='surrogatepass')
            if 'corte' in voz:
                prefixo=entrada.get('ultimo',{}).get('texto','')
                if sha256(prefixo.encode()).hexdigest()!=voz['corte']['prefixo_hash']:
                    out['falhas'].append('Trecho privado da checagem não corresponde à resposta interrompida.')
            if (r['id'] in ids or linha.get('resultado')!=r or entrada.get('autor')!=e['autor']
                    or entrada.get('turno')!=e['turno'] or f.get('autor')!=e['autor']
                    or entrada.get('ultimo')!=dict(autor=e['autor'],turno=e['turno'],texto=prefixo)
                    or entrada.get('hipotese')!=e['hipotese'] or aviso.get('versao')!=e['versao']
                    or aviso.get('fonte')!=e['hipotese']['motivo']
                    or entrada.get('continuidade',{}).get('versao')!=e['versao']
                    or (r['acao']=='avisar' and (aviso.get('localizada') is not True
                        or not r.get('recibo') or r.get('origem')!='decisions' or r.get('abstencao') is not False))):
                out['falhas'].append('Aviso sem recibo da própria fala e versão.')
            ids.add(r['id'])
        emitidos = [x['resultado']['id'] for x in chamadas if 'aviso' in x['entrada']]
        if len(emitidos)!=len(ids) or set(emitidos)!=ids or len(recebidas)!=len(chamadas):
            out['falhas'].append('Diário de atenção incompleto ou repetido.')
    for e in ev:
        if e['tipo']=='impressao':
            linha=recebidas.get(e['id'],{})
            ent=linha.get('entrada',{})
            if e['anterior'] and ent.get('impressao_anterior')!=recebidas.get(e['anterior'],{}).get('entrada',{}).get('impressao'):
                out['falhas'].append('O estado anterior da impressão não confere.')
            if (ent.get('impressao')!=e['impressao'] or ent.get('anterior','')!=e['anterior'] or
                 ent.get('fragmento')!=e['fragmento'] or ent.get('orador')!=e['orador']):
                out['falhas'].append('Impressão diferente do registro de origem.')
        if e['tipo']=='negociacao':
            linha=recebidas.get(e['resultado']['id'],{})
            ent=linha.get('entrada',{})
            origem=recebidas.get(e['pedido'],{}).get('entrada',{})
            if ent.get('impressao')!=origem.get('impressao') or ent.get('fragmento')!=origem.get('fragmento'):
                out['falhas'].append('A negociação perdeu a referência à impressão.')
            if ent.get('pedido')!=e['pedido'] or ent.get('solicitante')!=e['solicitante'] or linha.get('resultado')!=e['resultado']:
                out['falhas'].append('Negociação sem recibo do titular.')
        if e['tipo'] in ('decisao','paralela','pressao','negociacao') and e['resultado']['origem']=='decisions':
            x=recebidas.get(e['resultado']['id'])
            if not x or x['resultado']!=e['resultado'] or x['entrada']['autor']!=e['autor'] or x['entrada']['turno']!=e['turno']:
                out['falhas'].append('Avaliação sem recibo correspondente.')
    pesquisas=[x['resposta'] for x in ler('pesquisas.jsonl')]
    for e in ev:
        if e['tipo']!='evidencia':continue
        c=e['consulta']
        if c.get('resultados') and not any(r['id']==c.get('tarefa') and r['autor']==e['autor'] and
                        r['turno']==e['turno'] and r['fonte']==c['fonte'] and r['resultados']==c['resultados'] for r in pesquisas):
            out['falhas'].append('Resultados fora das fontes consultadas.')
    out['ok']=not out['falhas']


# Extensão opt-in. Só projetar para o protocolo de voz anterior depois da
# reconstrução de origem, autorização, pausas e promessas de devolução.
def impressoes(ev,exigir,out):
    falas={e['turno']:e for e in ev if e['tipo']=='fala'}
    indice={};cadeias={};pedidos={};acordos={};pausas={};cortes=set()
    vistos=set();finais=set();leituras={};parciais={};negociacoes=set();iniciadas=set()
    revisar={}
    pares={d['id']:d for d in ev if d['tipo']=='duvida' and d.get('confirmacao')}
    saida=[];revisoes=0
    for e in ev:
        t,n,a=e['tipo'],e.get('turno'),e.get('autor')
        k=a,n
        f=falas.get(n,{})
        if t=='fragmento':
            leituras[k]=e['ms']
        if t=='paralela':
            parciais[e['resultado']['id']]=e
        if t=='envio':
            d=e['dados']
            if d['type']=='audio.local.stop':
                ref=d['pedido']
                voz=next((v for v in falas.values() if v.get('corte',{}).get('pedido')==ref),{})
                x=voz.get('corte',{}).get('local')
                exigir(ref in pausas and ref not in cortes and pausas[ref]['orador']==a==voz['autor'] and
                       x and d==dict(type='audio.local.stop',previa=x,pedido=ref) and
                       any(j['tipo']=='especulacao' and j['id']==x and j['estado']=='liberada' and
                           j['autor']==a and j['resposta']==voz['resposta'] and j['ms']<=e['ms'] for j in ev),
                       'Corte local sem concessão ou fora da faixa em reprodução.')
                cortes.add(ref)
                continue
            if d['type']=='output_audio_buffer.clear':
                ref=d.get('event_id','').removeprefix('ceder_')
                exigir(ref in pausas and ref not in cortes and pausas[ref]['orador']==a and
                       d==dict(type='output_audio_buffer.clear',event_id='ceder_'+ref),
                       'Corte fora da pausa negociada.')
                cortes.add(ref)
                continue
            for tool in d.get('response',{}).get('tools',[]):
                partes=tool.get('description','').split('\nSala ')
                if len(partes)!=2:continue
                x=json.loads(partes[1])
                if tool['name']=='acompanhar':
                    presentes=list(cadeias.get(a,{}).values())[-3:]
                    exigir(x.get('observacoes')==[dict(ref=v['id'],alvo=v['impressao']['alvo'],
                        postura=v['impressao']['posicao'],estado=v['impressao']['estado'],turno=v['turno'])
                        for v in presentes], 'Histórico de impressão incompatível com a sessão.')
                if 'palavra' in x:
                    u=x['palavra'];ref=u['pedido'];p=pedidos[ref]
                    exigir(u['acordo']==acordos.get(ref,'fila') and (
                       u['papel']=='solicitante' and p['autor']==a and revisar.get(ref,p['turno'])==x['turno'] and ref not in finais
                       or u['papel']=='retomar' and ref in iniciadas and p['orador']==a and
                         p['turno']+1==x['turno'] and u['pausa']==(ref in cortes)),
                       'Vínculo de palavra divergente.')
        if t=='impressao':
            ref=e['id'];ant=e['anterior'];v=e['impressao'];p=parciais[ref]
            h=cadeias.setdefault(a,{})
            exigir(ref not in indice and p['autor']==a and p['turno']==n and e['orador']==f.get('autor')!=a and
                   e['fragmento']==p['fragmento'] and leituras[k]==e['msLeitura']<=p['inicio'] and
                   p['resultado']['atitude']==e['atitude'] and p['resultado'].get('recibo') and
                   p['resultado']['origem']=='decisions','Impressão sem leitura ou decisão.')
            anterior=h.pop(ant,None)
            exigir(not ant or anterior,'Revisão fora da cadeia de impressões.')
            delta={x for x in v if v[x]!=anterior['impressao'][x]} if anterior else set()
            exigir(set(e['delta'])==delta,'Mudanças na impressão não conferem.')
            h[ref]=indice[ref]=e
            revisoes+=bool(anterior)
            continue
        if t=='negociacao':
            ref=e['pedido'];p=pedidos[ref];r=e['resultado']
            exigir(ref not in revisar and ref not in negociacoes and a==p['orador'] and p['autor']==e['solicitante'] and
                   n==p['turno'] and p['atitude']=='intervir' and p['ms']<=e['inicio']<=e['ms'],
                   'Negociação sem origem válida.')
            negociacoes.add(ref)
            if e['aplicada']:
                exigir(ref not in finais and r['acao'] in ('ceder','breve','concluir') and
                       e['ms']-e['inicio']<=800 and r.get('recibo') and not r['abstencao'] and
                       r['origem']=='decisions' and e['ms']<=f['fim'] and
                       p['impressao']['proposta']=='intervir' and p['impressao']['perda'] and p['impressao']['janela'],
                       'Concessão vencida ou sem dupla decisão.')
                acordos[ref]=r['acao']
            continue
        if t=='intervencao':
            ref=e['pedido'];p=indice[ref];etapa=e['etapa']
            exigir(p['autor']==a and p['orador']==e['orador'] and p['turno']==n,'Intervenção de outra pessoa.')
            if etapa=='solicitada':
                exigir(ref not in pedidos and p['atitude'] in ('intervir','sinalizar','esclarecer') and
                   f['inicio']<=p['ms']<=e['ms']<=f['fim'],'Pedido repetido ou fora do áudio.')
                if 'reverEm' in e or 'duvida' in e:
                    d=pares[e['duvida']]
                    exigir(n in (d['pergunta'],d['explicacao'],d['confirmacao']) and
                           d['confirmacao']==e['reverEm']==d['origem']+3 and a not in (d['autor'],d['para'])
                           and f['rito'] in ('pergunta','explicacao','confirmacao'),'Pedido fora da dúvida dirigida.')
                    revisar[ref]=e['reverEm']
                pedidos[ref]=p
            else:exigir(ref in pedidos,'Falta pedido.')
            if etapa=='concedida':
                exigir(ref not in vistos and ref in acordos and acordos[ref]==e['acordo'],'Concessão sem aceite.')
                vistos.add(ref)
            elif etapa=='pausa':
                exigir(ref in vistos and ref not in finais and ref not in pausas and acordos[ref]!='concluir'
                     and f['corte']['pedido']==ref and f['resposta']==e['resposta'] and e['ms']-e['ultimoSom']>=290
                     and f['fim']==f['corte']['instante'] and f['texto']=='[Trecho interrompido · ouvir a gravação]',
                     'Pausa sem confirmação ou com transcrição indevida.')
                pausas[ref]=e
            elif etapa=='iniciada':
                exigir(ref in vistos and ref not in finais and falas[n+1]['autor']==a and
                      f['fim']<=e['ms']<=falas[n+1]['inicio'],'Intervenção sem vez ou concorrente.')
                iniciadas.add(ref)
            elif etapa=='retomada':
                exigir(ref in iniciadas and falas[n+2]['autor']==p['orador'],'Devolução sem voz do titular.')
                finais.add(ref)
            elif etapa in ('resolvida','retirada') or etapa=='adiada' and 'em' in e:finais.add(ref)
            continue
        saida.append(e)
    exigir(set(pedidos)==finais and cortes==set(pausas)=={f['corte']['pedido'] for f in falas.values() if 'corte' in f}
           and set(acordos)==vistos,'Pedido sem desfecho ou corte não auditado.')
    out.update(impressoes=len(indice),revisoes_impressao=revisoes,pedidos_antecipados=len(pedidos),
               negociacoes=len(negociacoes),intervencoes=len(iniciadas),pausas_negociadas=len(cortes))
    return saida

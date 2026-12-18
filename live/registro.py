"""Autorrevisão local do conselho. Verifica o protocolo, não a compreensão.

As entregas são os recibos de transporte de cada sessão. Uma dúvida pendente
é uma saída legítima do diálogo. O ensaio de áudio é independente deste fluxo.
"""
import json
from hashlib import sha256

from revisao import PAPEIS, VOZES, comando_valido, numero, texto

RITOS = {'revisao','consulta','impasse','correcao', 'abertura', 'debate', 'informe', 'pergunta', 'explicacao', 'confirmacao', 'fecho'}
ACOES = {'sustentar','rever','ceder','corrigir','pedir', 'ouvir', 'retirar', 'manter', 'reformular', 'esclarecer'}
# Esquemas do canal.js revisados localmente. A descrição da ferramenta também é entrada do modelo.
FERRAMENTAS = {
    'acompanhar':'9a556d32caa570c9360d77417f91c4131763602c0bc9a60467e623bf0f62bda2',
    'votar':'7bbfc82b898c40dca95578da9eee658cc757cc9197867eafd3d1cba6ab909842',
    'refletir':'b1993bb43e5a37a8b68d5ec5341257c71b7653fd9363feb1f1af52f149459639',
    'lapidar':'490eab9e8528ae81708c0e382dcc890095e44a52fe10e556566d28cb3ed2d82a',
    'facilitar':'ab0627fe0203dbe7db77b85f354d4ba9d88426181bfe02c254054c10d7277ad9',
    'preparar': 'd35311abf019acb85b6ff35716b99ed58dc97b8601ed22228b6629c56959ebc8',
    'reagir': '1d2b8daada4dfd13b0bac1b8d7385df3df25b4595138add7a7bd8df53be9dec1',
    'moderar': '31b31ba57e6cf68a73f50c8a614fe9346c6a895ad244f7a2e11b6213f4ecdb06',
    'resolucao': 'd3605476dc60b798776eb111c6cc96b18d5d0ec87d47d9f73dc054e6d38db028',
}
FERRAMENTAS_7 = {
    "acompanhar": "c2b390f5e1c853eb933b7cd048d9d7abd82c805d586abc3607a4d689465827a8",
    "facilitar": "c4e7897a3831044c692d9e80cefb3d66def4e23f99e014fa3a3e15b8cb05fa60",
    "refletir": "fdf511d0349f3c1baf79b91cd73ffa8304438d811ccd807729982791eea7688d",
    "lapidar": "9c4b71cba009f81110ceb674e139b1c84a18a34e29d92ce5b7a811a0f0664538",
    "votar": "1ee7f35abd3f466bc3bdac51b081d8d14af1a123e652b5883fe03b63b30c0897"
}
SEM_PEDIDO = {
    "refletir": "553d1cabc9d88d4f812fff96a5892f272ad36f0b322a50f7fa10494667120a1b",
    "lapidar": "bc5b4e45a1bb776e3f0468c0973e034b3712536e3d1be5a3502882a040a0a4db",
    "votar": "48c19b31faafc18349bf0740081efc55889669298a18fcf8664310fb64bbfdd7"
}
ESCUTA_IMPRESSOES={False:'ab9df429133ea90298503f0fffb41b05bbb01b06ca527609656ac74c899d8183',True:'32125045b258be864797fbf38d5132b10899fd77cf95da0dae55143b1ec636dc'}
VOTO_12 = {False: '091123b4ddee20622bf975594a85f2894620eccfc1b4af04c18facc68ddd8b95', True: 'f7e8b8113caa4d631418a57e8cbcc95c1fcce76c1cb68a978d933c301158f665'}
VOTO_CONDICIONAL = {False:'8662711e761b3e1273bb9a0dc5103439c47b10293095edfdbc5d044b98a5b586',True:'29331a186ffbdbea15f8b9456671e6ef03f9eecd1ab31cd4a6e20e0c506d0b0d'}
ESCUTA_9 = {True:'e2876e34b24b2063b33d31c1744749270972363668cd60c00ed29956f4c88fd3',False:'f3aafe9649351d731c89d9e31d4675748af0e5a74c196062d09e5035e2409cff'}
ETAPAS = ('pergunta', 'explicacao', 'confirmacao')


def conferir(ev, cfg):
    parecer = dict(ok=False, falhas=[], sessoes=0, falas=0, entregas=0, esperadas=0)
    try:
        _conferir(ev, cfg, parecer)
    except (KeyError, AttributeError, TypeError, IndexError, ValueError, OverflowError, RecursionError):
        parecer['falhas'].append('Formato inválido no registro ou configuração.')
    parecer['ok'] = not parecer['falhas']
    return parecer


def _conferir(ev, cfg, out):
    def exigir(ok, motivo):
        if not ok and motivo not in out['falhas']:
            out['falhas'].append(motivo)

    exigir(isinstance(ev, list) and ev and ev[0]['tipo'] == 'inicio' and ev[0]['modo'] == 'reuniao'
           and sum(e['tipo'] == 'inicio' for e in ev) == 1, 'Início de reunião ausente ou ambíguo.')
    exigir(ev and ev[-1]['tipo'] == 'encerramento' and ev[-1]['ok'] is True
           and sum(e['tipo'] == 'encerramento' for e in ev) == 1, 'Encerramento ausente ou incompleto.')
    exigir(set(cfg) == PAPEIS, 'Falta configuração de um dos quatro papéis.')
    if ev[0].get('impressoes'):
        import auditoria_escuta
        exigir(ev[0]['protocolo']==12,'Versão sem contrato de impressões.')
        ev=auditoria_escuta.impressoes(ev,exigir,out)
    if ev[0].get('privada'):
        import auditoria_especulacao
        exigir(ev[0]['protocolo']==12 and ev[0]['continua'] is True,'Protocolo sem voz privada.')
        ev=auditoria_especulacao.projetar(ev,cfg,exigir,out)
    retomadas=set()
    agil=ev[0].get('protocolo')==12
    if agil:
        exigir(ev[0].get('condicoes') is True and ev[0].get('cotejo') is True,'Falta cotejo das condições.')
        exigir(all(c.get('reasoning',{}).get('effort')=='minimal' for c in cfg.values()),'Configuração de esforço divergente.')
    if agil or ev[0].get('protocolo')==11:
        import auditoria_consenso
        ev,retomadas=auditoria_consenso.auditar(ev,cfg,exigir,out)
        ev[0]['agil']=agil
    extensao = ev[0].get('protocolo') == 10
    condicoes = extensao and ev[0].get("condicoes") is True
    if extensao:
        from auditoria_nudge import projetar
        ev = projetar(ev, cfg, exigir, out, retomadas)
    novo=ev[0].get('protocolo') in (5,6,7,8,9)
    paralelo=ev[0].get('protocolo') in (6,7,8,9)
    continuo=ev[0].get('protocolo') in (7,8,9)
    fluxo=ev[0].get('protocolo')==9
    validar_mao=ev[0].get('protocolo') in (8,9)
    prioridades={};escolhas={};descartadas=set()
    fontes={};bases={};pareceres={}
    if continuo:
        for area,config in cfg.items():
            m=json.loads(config['instructions'].split('Memória da área\n',1)[1].split('\nPré-leitura comum',1)[0])
            exigir(m['autor']==area and m['versao'],'Memória trocada.')
            bases[area]=m['origem']
    trechos=set();evidencias={};marcos={}
    if paralelo:
        import auditoria_escuta
        auditoria_escuta.auditar(ev,exigir,out)
    impasse=novo and any(e['tipo']=='impedimento' for e in ev)
    if novo:
        import governanca
        governanca.conferir(ev,exigir,out)
    if fluxo:
        _guardas(ev, exigir, condicoes)
    sessoes, turnos, duvidas = {}, {}, {}
    ordem = dict.fromkeys(PAPEIS, 0)
    comandos, retornos, pedidos = {}, {}, {}
    continua=agil and ev[0].get('continua') is True
    reproduzindo={}
    vozes={e['turno']:e for e in ev if e['tipo']=='fala'}
    propostas={e['turno']:e['proposta'] for e in ev if e['tipo']=='consulta' and e['estado']=='aberta'}
    def votacao(n):
        f=vozes[n]
        return f['rito']=='consulta' and bool(propostas.get(n)) and governanca.consulta_expressa((f.get('segmentos') or [f])[-1]['texto'])
    antecipadas=0
    fundos = {}
    soltos={};fins=set();reavaliar={};inicio_job={};cancelamento=set()
    respostas, itens, calls = set(), set(), set()
    reenviados=set()
    sintetizado, filas = set(), 0
    ferramentas, convocados, controle = {}, {}, {}
    fila, fila_anterior, incidentes = [], [], []
    atual = None
    ms = 0
    for e in ev:
        tipo, a, n = e['tipo'], e.get('autor'), e.get('turno')
        exigir(numero(e['ms']) and e['ms'] >= ms and not e.get('fallback'),
               'Sequência inválida ou fonte alternativa.')
        ms = e['ms']
        if fluxo and tipo in ('parcial','prioridade','pressao','passagem'):
            recibo_tardio=tipo=='pressao' and (a,n) in descartadas and n+1==atual['turno']
            exigir(a in sessoes and (recibo_tardio or n==atual['turno'] and a!=atual['autor']),'Atualização fora da vez.')
            if tipo=='parcial':
                exigir(e['sessao']==sessoes[a] and comandos.get(a)==('acompanhar',n)
                       and set(e['campos'])<={'intencao','ponto','trecho'}
                       and all(isinstance(v,str) and len(v)<=180 for v in e['campos'].values()),'Parcial fora do canal.')
            elif tipo=='prioridade':
                exigir((a,n) not in prioridades and not any(q[1]==n for q in prioridades) and
                    a!='chief' and (not fila or a==fila[0]) and e['mao']==bool(fila),'Pressão fora da fila.')
                prioridades[a,n]=e
            elif tipo=='pressao':
                exigir(e['inicio']==prioridades[a,n]['inicio'] and (a,n) not in escolhas,'Decisão de passagem repetida.')
                escolhas[a,n]=e
            else:
                exigir((a,n) in prioridades and (a,n) not in descartadas, 'Passagem sem prioridade ativa.')
                if e['acao']=='reavaliar':
                    descartadas.add((a,n))
                else:
                    x=escolhas[a,n]
                    exigir(x['resultado']['origem']=='decisions' and not x['resultado']['abstencao'] and
                           x['resultado']['acao']==e['acao'] and 0<=x['ms']-x['inicio']<=1100,'Passagem sem decisão válida.')
            continue
        if agil and tipo=='paralelo_livre':
            r=atual['revisoes'].get(e['pronto'])
            debate=continua and atual['rito']=='consulta' and not votacao(n) and any(
                x['tipo']=='consulta' and x['turno']==n and x['estado']=='sem_votacao' and x['ms']<=ms for x in ev)
            proprio=debate and a==atual['autor']=='chief' and atual['fala'] is not None
            exigir(n==atual['turno'] and (atual['rito'] in ('abertura','informe','debate','correcao','revisao','confirmacao') or debate)
                   and a!=e['pronto'] and a not in soltos and a in sessoes and
                   e['sessao']==sessoes[a] and (proprio or a!=atual['autor'] and a in atual['recebeu']) and r in ('esclarecer','pedir','rever','ceder','corrigir','sustentar','manter','reformular')
                   and (comandos.get(a) in [(k,n) for k in ('refletir','lapidar','facilitar')] or a in controle),
                   'Desacoplamento sem participante pronto.')
            soltos[a]=n
            continue
        if agil and tipo=='retomou_escuta':
            exigir(soltos.pop(a,None)==n and n<=atual['turno']<=n+1 and e['sessao']==sessoes[a]
                   and a not in comandos and a not in controle and a not in retornos,'Retomada fora de ordem.')
            if 'retomar' in e:
                v=ferramentas.get((a,n,'lapidar')) or ferramentas.get((a,n,'refletir')) or {}
                acao=v.get('acao')
                pendente=acao in (ACOES|{"refinar"}) and (v.get('material') is True or acao not in ('ouvir','retirar'))
                exigir(e['retomar'] is pendente,'Intenção tardia sem origem Live.')
                if pendente:reavaliar[a]=n
            fins.add((a,n));continue
        if continuo and tipo=='autoria':
            c=controle[a]
            exigir(n==c['turno'] and (n==atual['turno'] or soltos.get(a)==n and e['operacao']=='facilitar') and c['operacao']==e['operacao'] and
                   e['orador']==turnos[n]['autor'] and c['call']==e['call'] and c['call'] not in fontes
                   and type(e['retida']) is bool,'Origem da interpretação divergente.')
            fontes[c['call']]={k:e[k] for k in ('orador','turno','retida')}
            continue
        if continuo and tipo=='conviccao':
            chave=(n,a,e['etapa'])
            v=ferramentas[chave[1],chave[0],chave[2]]
            h=pareceres.pop(chave)
            exigir(a!='chief' and (n==atual['turno'] or soltos.get(a)==n) and bases[a]==e['origem'] and
                   all(e[k]==h[k] for k in ('posicao','postura','fundamento')) and
                   all(e[k]==str(v.get(k) or '').strip()[:300] for k in ('posicao','fundamento')) and
                   e['postura']==(v.get('postura') or 'sem_avaliacao'),'Parecer incompatível com a sessão.')
            continue
        if continuo and tipo=='decisao' and a!='chief':
            exigir((n,a,e['etapa']) not in pareceres,'Parecer duplicado.')
            pareceres[n,a,e['etapa']]=e['hipotese']['parecer']
        if paralelo and tipo in ('escuta','paralela','pesquisa','barramento'):continue
        if paralelo and tipo=='fragmento':
            exigir(a in trechos and atual and n==atual['turno'] and a in sessoes and e['sessao']==sessoes[a],'Fragmento não solicitado.')
            trechos.discard(a)
            continue
        if paralelo and tipo=='evidencia':
            exigir(a not in evidencias and controle[a]['operacao']=='acompanhar' and n==atual['turno'],'Evidência alheia.')
            evidencias[a]=e['consulta']
            continue
        if novo and tipo in ('reflexao','argumento','decisao','consulta','voto','impedimento'):continue
        if tipo in ('inicio', 'encerramento', 'estado'):
            continue
        if tipo == 'sessao':
            s, c = e['sessao'], cfg[a]
            exigir(not turnos and a in PAPEIS and a not in sessoes and texto(s) and s not in sessoes.values()
                   and e['voz'] == VOZES[a] == c.get('audio', {}).get('output', {}).get('voice', VOZES[a])
                   and e['modelo'].startswith(c.get('model', 'gpt-realtime')) and e['modelo'].startswith('gpt-realtime')
                   and texto(c['instructions']) and e['hash'] == sha256(c['instructions'].encode()).hexdigest(),
                   'Sessão tardia, duplicada ou divergente da voz, modelo ou instruções do servidor.')
            sessoes[a] = s
            continue
        if tipo == 'incidente':
            r = retornos.pop(a, {})
            exigir(a in PAPEIS and r.get('operacao') == e['operacao'] in FERRAMENTAS,
                   'Incidente sem operação silenciosa.')
            incidentes.append(e)
            continue
        if extensao and tipo == 'segundo_plano':
            exigir(a in sessoes and e['sessao']==sessoes[a] and a!='chief' and a not in fila
                   and n==atual['turno'] and a!=atual['autor'] and a not in fundos
                   and atual['rito'] in ('abertura','debate','informe') and comandos.get(a)==('refletir',n)
                   and any(x['tipo']=='retorno' and x.get('resposta')==e['resposta'] and
                           x['autor']==a and x['turno']==n and x['operacao']=='refletir' for x in ev)
                   and any(x['tipo']=='revisao' and x['turno']==n and x['autor']!=a and
                           x['acao'] not in ('ouvir','retirar','refinar') and x.get('conteudo') and
                           not x.get('inconclusiva') and x['ms']+890<=ms for x in ev)
                   and not any(x.get('autor')==a and x.get('turno')==n and (
                       x['tipo']=='parcial' and x['campos'].get('intencao') in ('pedir','manter','reformular')
                       or x['tipo']=='paralela' and x['resultado']['acao']=='sinalizar') for x in ev),
                   'Reflexão sem autorização para continuar em paralelo.')
            fundos[a]=n
            continue
        if tipo == 'vez':
            concorrentes=all(b!=a and ((fundos.get(b)==n-1 and cmd==('refletir',n-1)) or
                             (soltos.get(b)==n-1 and cmd[1]==n-1 and cmd[0] in ('refletir','lapidar','facilitar')))
                             for b,cmd in comandos.items())
            exigir(type(n) is int and n == len(turnos) + 1 and set(sessoes) == PAPEIS and a in PAPEIS | {'ceo'}
                   and e['rito'] in RITOS and not pedidos and concorrentes,
                   'Concessão irregular ou fora de ordem.')
            exigir((n == 1) == (e['rito'] == 'abertura') and (n != 1 or a == 'produto')
                   and (not atual or atual['rito'] != 'fecho'), 'Abertura ou ordem de falas inválida.')
            reavaliar.pop(a,None)
            if e['rito']=='fecho':exigir(not reavaliar,'Pedido tardio sem revisão.')
            if e['rito']=='correcao':
                exigir(atual and atual['revisoes'].get(a)=='corrigir','Correção sem pedido do autor.')
            if a != 'ceo':
                exigir(convocados.pop(a, None) == (e['rito'], n), 'Concessão sem preparo de voz.')
            atual = dict(autor=a, turno=n, rito=e['rito'], ms=ms, recebeu=set(), limpou=set(),
                         commit=set(), fala=None, revisoes={})
            turnos[n] = atual
            continue
        if tipo == 'fila':
            filas += 1
            fila = e['fila']
            exigir(isinstance(fila, list) and len(set(fila)) == len(fila) and set(fila) <= PAPEIS,
                   'Fila com papel inválido ou repetido.')
            if atual and fila:
                exigir(all(atual['revisoes'].get(autor) in {'sustentar','rever','ceder','corrigir','pedir', 'manter', 'reformular', 'esclarecer'}
                           or autor in fila_anterior for autor in fila), 'Entrada na fila sem pedido de fala.')
            fila_anterior = fila
            continue
        if tipo == 'duvida':
            _duvida(e, duvidas, turnos, ferramentas, exigir)
            continue
        voz_ceo = tipo == 'fala' and a == 'ceo'
        exigir(voz_ceo or a in sessoes and e.get('sessao') == sessoes[a], 'Sessão incompatível com o evento.')
        t = (atual or {}).get('turno', 0)
        if tipo in ('pedido_voz', 'recebido', 'fala', 'sintese', 'revisao'):
            exigir(atual and type(n) is int and n == t, 'Evento fora do turno atual.')
        if tipo == 'reenvio':
            pedido=pedidos.get(a,{})
            exigir(ev[0].get('impressoes') is True and comandos.get(a)==('voz',n) and n==t and
                   a==atual['autor'] and (a,n) not in reenviados and not pedido.get('previa') and
                   pedido['ms']<=e['recusa']<=ms-3900 and e['comando']==pedido['comando'] and
                   comando_valido(e['comando'],n) and e['causa']=='rate_limit_exceeded' and
                   e['saidaAudio']==e['tokensSaida']==0 and texto(e['resposta']) and
                   e['resposta'] not in respostas and e['operacao']=='voz' and
                   not any(x['tipo']=='fala' and x['turno']==n and x['inicio']<=ms for x in ev),
                   'Retentativa sem recusa silenciosa ou com alteração do comando.')
            reenviados.add((a,n))
            respostas.add(e['resposta'])
            continue
        if tipo == 'pedido_voz':
            exigir(a == atual['autor'] and not atual['fala'] and a not in pedidos
                   and comando_valido(e['comando'], n) and not {'texto', 'fala', 'input', 'instructions'} & set(e),
                   'Pedido de voz sem concessão ou com instrução extra.')
            pedidos[a] = e
        elif tipo == 'envio':
            d = e['dados']
            op = d['type']
            if op == 'response.create' and set(d) == {'type', 'response'}:
                c = d['response']
                exigir(a not in comandos and a not in retornos and a not in controle, 'Resposta anterior ainda pendente.')
                if a in pedidos and (a,t) not in reproduzindo:
                    exigir(c == pedidos[a]['comando'] and comando_valido(c, t),
                           'Comando de voz diverge do pedido nativo.')
                    comandos[a] = ('voz', t)
                else:
                    ordem[a] += 1
                    k = _ferramenta(c, a, ordem[a], exigir, validar_mao and a not in fila, fluxo, condicoes,agil)
                    if continuo and k in FERRAMENTAS_7:
                        mod=dict(c['tools'][0])
                        mod['description'],sala=mod['description'].split('\nSala ')
                        x=json.loads(sala)
                        if 'palavra' in x or 'observacoes' in x:
                            exigir(ev[0].get('impressoes') is True,'Controle de impressão sem protocolo.')
                        if 'legenda_em_reproducao' in x:
                            vo=vozes[t]
                            orador=vo['autor']
                            exigir(continua and vo['texto']==x['legenda_em_reproducao'] and not vo.get('segmentos')
                                   and (orador,t) in reproduzindo and vo['inicio']<=ms<=vo['ms']
                                   and (a!=orador or a=='chief' and k=='facilitar' and vo['rito']=='consulta')
                                   and x['rito']==('debate' if vo['rito']=='consulta' and not votacao(t) else vo['rito'])
                                   and (votacao(t)==(k=='votar') or k=='facilitar')
                                   and (a==orador or any(i['tipo']=='fragmento' and i['autor']==a and
                                       i['turno']==t and i['ms']<=ms for i in ev)),
                                   'Antecipação sem áudio e legenda estável da própria vez.')
                            antecipadas+=1
                        assinatura=SEM_PEDIDO[k] if validar_mao and a not in fila and k in SEM_PEDIDO else FERRAMENTAS_7[k]
                        if condicoes and k=='votar':assinatura=(VOTO_12 if agil else VOTO_CONDICIONAL)[a in fila]
                        if fluxo and k=='acompanhar':assinatura=(ESCUTA_IMPRESSOES if ev[0].get('impressoes') else ESCUTA_9)[a in fila]
                        if agil and k in ('refletir','lapidar','votar'):
                            exigir(x.get('reavaliar_pedido_do_turno')==reavaliar.get(a),'Referência ao pedido tardio divergente.')
                        if validar_mao:exigir(x['fila']==fila and x['mao']==(a in fila),'Fila informada divergente.')
                        exigir(x['turno']==t and x['orador']==atual['autor'] and
                               x['ordem']==[r['autor'] for r in turnos.values()] and
                               sha256(json.dumps(mod,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()==assinatura,
                               'A sala informada à ferramenta não corresponde ao canal.')
                    comandos[a] = (k, t)
                    inicio_job[a]=ms
            elif fluxo and op=='response.cancel':
                if agil and d['event_id']=='prazo_'+d['response_id']:
                    opj,nj=comandos[a]
                    teto=dict(votar=3800,refletir=3600,lapidar=2650,facilitar=4400,resolucao=2600,preparar=2400)
                    exigir(set(d)=={'type','response_id','event_id'} and opj in teto and ms-inicio_job[a]>=teto[opj]-12
                           and d['response_id'] not in cancelamento and any(x['tipo']=='retorno' and x['turno']==nj and
                           x['autor']==a and x['operacao']==opj and x['resposta']==d['response_id'] and x['ms']>=ms for x in ev),
                           'Prazo de operação inválido.')
                    cancelamento.add(d['response_id'])
                    continue
                adiar=d['event_id']=='adiar_'+d['response_id']
                operacao='refletir' if adiar else 'acompanhar'
                if adiar:
                    exigir(a not in fila and a!='chief' and atual['rito'] in ('abertura','debate','informe')
                           and any(x['tipo']=='revisao' and x['turno']==t and x['autor']!=a and
                               x['acao'] not in ('ouvir','retirar','refinar') and x.get('conteudo') and
                               not x.get('inconclusiva') and x['ms']+890<=ms for x in ev)
                           and not any(x.get('autor')==a and x.get('turno')==t and (
                               x['tipo']=='parcial' and x['campos'].get('intencao') in ('pedir','manter','reformular')
                               or x['tipo']=='paralela' and x['resultado']['acao']=='sinalizar') for x in ev),
                           'Reflexão adiada sem pedido de outro participante.')
                exigir(set(d)=={'type','response_id','event_id'} and (adiar or d['event_id']=='limite_'+d['response_id'])
                  and comandos.get(a)==(operacao,t) and any(x['tipo']=='retorno' and x['turno']==t
                  and x['autor']==a and x['resposta']==d['response_id'] and x['operacao']==operacao for x in ev),
                  'Cancelamento fora da operação silenciosa.')
            elif op == 'input_audio_buffer.clear' and len(d) == 1:
                exigir(a != atual['autor'] and a not in atual['limpou'] and not atual['fala'],
                       'Limpeza de áudio fora de ordem.')
                atual['limpou'].add(a)
            elif op == 'input_audio_buffer.commit' and len(d) == 1:
                if paralelo and not atual['fala']:
                    exigir(a in atual['limpou'] and a not in trechos and a!=atual['autor'],'Confirmação parcial incorreta.')
                    trechos.add(a);marcos[a]=ms
                    continue
                exigir(atual['fala'] and a in atual['limpou'] and a not in atual['commit'],
                       'Entrega sem preparação do canal ou repetida.')
                atual['commit'].add(a)
            elif op == 'conversation.item.create' and set(d) == {'type', 'item'}:
                i = d['item']
                payload = json.loads(i['output'])
                f = controle.pop(a)
                exigir(i['call_id'] == f['call'], 'Controle desvinculado da chamada da ferramenta.')
                bruto=json.dumps(payload,ensure_ascii=False,separators=(',',':'))
                exigir(bruto==i['output'],'Controle divergente.')
                if continuo and f['operacao'] in ('acompanhar','facilitar'):
                    origem=fontes.pop(f['call'])
                    exigir(payload.pop('fonte')==origem,'Controle de autoria divergente.')
                    if origem['retida'] and f['operacao']=='acompanhar':
                        exigir(payload['consulta']==dict(acao='ouvir',estado='sem_consulta',fonte='nenhuma',resultados=[]),'Interpretação retida usada.')
                if paralelo and f['operacao']=='acompanhar':
                    exigir(payload.pop('consulta',None)==evidencias.pop(a),'A pesquisa não coincide com o envio.')
                if paralelo and 'votacao' in payload:
                    exigir(a=='chief' and payload.pop('votacao')=='nao_aberta' and
                        any(c['tipo']=='consulta' and c['estado']=='sem_votacao' and c['ms']<=ms for c in ev),
                        'Aviso de consulta incompatível.')
                if 'placar' in payload:
                    q=payload.pop('placar')
                    if 'condicionados' in q:
                        exigir(continua and set(q.pop('condicionados'))<=governanca.AREAS,'Área condicionada desconhecida.')
                    if condicoes:exigir(len(q.pop('motivos'))==3,'Faltam motivos do placar.')
                    exigir(a=='chief' and set(q)=={'estado','rodada','votos','maos'} and q['estado'] in {'consenso','reabrir','impasse'}
                           and type(q['rodada']) is int and q['rodada'] in (1,2,3) and len(q['votos'])==3
                           and set(q['votos'])<={'concordo','discordo','ressalva','abstenção'} and set(q['maos'])<=PAPEIS,'Placar inválido.')
                if extensao and 'parcial' in payload:
                    resumo=escolhas[a,t]['pressao']
                    exigir(payload.get('estado')=='debate' and payload.get('orientacao',{}).get('etapa')=='pressao'
                           and a!='chief' and bool(resumo['ponto']) and len(resumo['ponto'])<=180
                           and len(resumo['ouvido'])<=180 and payload.pop('parcial')==
                           dict(ponto=resumo['ponto'],ouvido=resumo['ouvido']),
                           'Resumo de outra pessoa ou rodada.')
                if fluxo and 'orientacao' in payload:
                    orientacao=payload.pop('orientacao')
                    exigir(set(orientacao)=={'acao','alvo','turno','etapa'} and orientacao['turno']==t and
                        orientacao['etapa'] in ('refletir','votar','pressao','facilitar') and
                        orientacao['acao'] in ACOES|{'refinar'} and (not orientacao['alvo'] or
                            orientacao['alvo'] in {'a'+str(i) for i in turnos}) and
                        (orientacao['acao']==atual['revisoes'].get(a) or a=='chief' and any(
                            v['tipo']=='decisao' and v['turno']==t and v['autor']==a and
                            v['resultado']['acao']==orientacao['acao'] for v in ev)), 'Orientação sem decisão.')
                if fluxo and f['operacao']=='acompanhar' and payload['estado']!='aguardar':
                    # _guardas confere tanto a passagem efetiva como o par da dúvida.
                    exigir(payload['estado'] in ('debate','explicacao','confirmacao') and a not in convocados,
                           'Atalho sem decisão de vez.')
                    convocados[a]=(payload['estado'],t+1)
                elif fluxo and f['operacao']=='preparar' and f['valor'].get('pronto') is not True:
                    exigir(payload=={'estado':'aguardar','para':'orador'},'Canal indisponível recebeu a palavra.')
                elif f['operacao'] == 'preparar' or (novo and f['operacao'] in ('facilitar','refletir','votar','lapidar') and payload['estado']!='aguardar'):
                    exigir(a not in convocados and payload['estado'] in RITOS,
                           'Preparo de voz repetido ou sem rito.')
                    convocados[a] = (payload['estado'], f['turno'] + 1)
                else:
                    exigir(payload == {'estado': 'aguardar', 'para': 'orador'}, 'Controle sem concessão.')
                exigir(json.dumps(payload,separators=(',',':')) == json.dumps({'estado': payload['estado'], 'para': payload['para']},
                                                  separators=(',', ':')), 'Controle com campos duplicados.')
                exigir(set(i) == {'type', 'call_id', 'output'} and i['type'] == 'function_call_output'
                       and texto(i['call_id']) and i['call_id'] not in calls
                       and set(payload) == {'estado', 'para'} and payload['estado'] in RITOS | {'aguardar'}
                       and payload['para'] in PAPEIS | {'orador', 'ceo'},
                       'Saída de ferramenta com conteúdo ou destino fora do protocolo.')
                calls.add(i['call_id'])
            else:
                exigir(False, 'Comando de canal não autorizado.')
        elif tipo == 'retorno':
            r, k = e['resposta'], e['operacao']
            if k=='refletir' and a in fundos:exigir(fundos.pop(a)==n,'Resultado tardio de outra vez.')
            exigir(comandos.pop(a, None) == (k, n) and (e['status'] == 'completed' or k in FERRAMENTAS) and texto(r)
                   and r not in respostas, 'Retorno sem comando correspondente, incompleto ou duplicado.')
            respostas.add(r)
            exigir(type(e['saidaAudio']) is int and (e['saidaAudio'] > 0 if k == 'voz' else e['saidaAudio'] == 0),
                   'Consumo de saída de áudio incompatível com a operação.')
            if continua and k=='voz':reproduzindo[a,n]=e
            else:retornos[a] = e
        elif tipo == 'ferramenta':
            r = retornos.pop(a)
            exigir(r['status'] == 'completed' and r['operacao'] in FERRAMENTAS and texto(e['call'])
                   and all(e[k] == r[k] for k in ('operacao', 'turno', 'resposta', 'tokensAudio', 'saidaAudio')),
                   'Ferramenta sem retorno correspondente.')
            if validar_mao and a not in fila and e['operacao'] in SEM_PEDIDO:
                exigir(e['valor'].get('acao') not in ('manter','reformular','retirar'),'Mudança de pedido inexistente.')
            ferramentas[a, n, e['operacao']] = e['valor']
            controle[a] = e
        elif tipo == 'fala':
            exigir(not atual['fala'] and a == atual['autor'] and e['rito'] == atual['rito'],
                   'Fala repetida ou sem concessão correspondente.')
            comeco = atual['ms']
            if not voz_ceo:
                r = reproduzindo.pop((a,n)) if continua else retornos.pop(a)
                comeco = pedidos.pop(a)['ms']
                exigir(r['operacao'] == 'voz' and texto(e['texto'])
                       and all(e[k] == r[k] for k in ('turno', 'resposta', 'tokensAudio', 'saidaAudio')),
                       'Fala sem retorno de voz correspondente.')
            # A escuta dos colegas cobre o turno inteiro. O último pedido
            # projetado corresponde apenas ao último segmento desse turno.
            inicio = e['segmentos'][-1]['inicio'] if extensao and e.get('segmentos') else e['inicio']
            exigir(numero(inicio) and numero(e['fim']) and comeco <= inicio < e['fim'] <= ms
                   and numero(e['pico']) and e['pico'] > .001, 'Duração ou sinal de voz inválido.')
            atual['fala'] = e
        elif tipo == 'recebido':
            item = e['item']
            if 'cauda' in e:
                marca=e['cauda'];f=atual['fala']
                exigir(continua and a in trechos and a not in atual['commit'] and f and
                       f['inicio']<=marca['ultimoSom']<=marca['inicio']-145 and
                       marca['inicio']<=marcos[a]<=marca['inicio']+90 and
                       marca['inicio']<=f['fim']<=ms and not f.get('segmentos'),
                       'Confirmação sem silêncio final ou antes de a voz terminar.')
                trechos.discard(a)
                atual['commit'].add(a)
            exigir(a != atual['autor'] and a in atual['commit'] and a not in atual['recebeu']
                   and e['orador'] == atual['autor'] and texto(item) and item not in itens
                   and type(e['bytes']) is int and e['bytes'] > 1000 and numero(e['pico']) and e['pico'] > .001,
                   'Áudio ausente, repetido ou sem transporte comprovado.')
            itens.add(item)
            atual['recebeu'].add(a)
        elif tipo == 'revisao':
            v = ferramentas.get((a, n, 'reagir'), {})
            fallback = any(i['autor'] == a and i['turno'] == n and i['operacao'] == 'reagir' for i in incidentes)
            exigir(a in atual['recebeu'] and a not in atual['revisoes'] and e['acao'] in ACOES
                   and (novo or e['acao'] == ('esclarecer' if v.get('entendimento') in ('incerto','falta_dado') else v.get('acao')) or fallback and e['acao'] == 'ouvir')
                   and isinstance(e['motivo'], str), 'Reação sem áudio ou operação válida.')
            if not e.get('inconclusiva'):reavaliar.pop(a,None)
            atual['revisoes'][a] = e['acao']
        elif tipo == 'sintese':
            v = ferramentas.get((a,n,'facilitar' if novo else 'moderar'), {})
            exigir(a == 'chief' and texto(e['resumo']) and texto(e['proximo']) and n not in sintetizado
                   and e['acao'] == v.get('acao') and all(e[k] == v[k].strip()[:480] for k in ('resumo','proximo')),
                   'Síntese sem moderação ou tarefa.')
            sintetizado.add(n)
        else:
            exigir(False, 'Evento fora do protocolo da reunião.')
    if continua:
        exigir(not reproduzindo,'Reprodução sem entrega.')
        out['antecipadas']=antecipadas
    exigir(not soltos,'Trabalho em paralelo sem retorno.')
    if agil:out.update(paralelos=len(fins),prazos=len(cancelamento))
    exigir(not fontes and not pareceres,'Origem ou parecer pendente.')
    exigir(set(sessoes) == PAPEIS and not (pedidos or comandos or controle or retornos or convocados or trechos or evidencias), 'Faltam sessões ou respostas.')
    if validar_mao and impasse:
        modo_pausa=[e for e in ev if e['tipo']=='impedimento']
        exigir(len(modo_pausa)==1 and modo_pausa[0]['fila']==fila and atual and
               atual['autor']=='chief' and atual['rito']=='impasse' and
               modo_pausa[0]['turno']+1==atual['turno'],'Pausa sem aviso do Chief ou com alteração da fila.')
    exigir(impasse or atual and atual['rito'] == 'fecho' and atual['autor'] == 'chief' and sintetizado,
           'Falta síntese ou encerramento do Chief.')
    exigir(filas and (impasse or not fila), 'Falta registro final da fila.')
    vinculados = [d[k] for d in duvidas.values() for k in ETAPAS if d.get(k)]
    exigir(sorted(vinculados) == sorted(n for n, t in turnos.items() if t['rito'] in ETAPAS),
           'Fala de esclarecimento sem dúvida correspondente.')
    for n, t in turnos.items():
        exigir(t['fala'] and t['recebeu'] == PAPEIS - {t['autor']}, f'Turno {n} sem fala ou entregas completas.')
    out.update(sessoes=len(set(sessoes.values())), falas=sum(bool(t['fala']) for t in turnos.values()),
               entregas=sum(len(t['recebeu']) for t in turnos.values()),
               esperadas=sum(len(PAPEIS - {t['autor']}) for t in turnos.values()),
               incidentes=len(incidentes), duvidas=len(duvidas), esclarecidas=sum(d['estado'] == 'esclarecida' for d in duvidas.values()),
               pendentes=sum(d['estado'] != 'esclarecida' for d in duvidas.values()))


def _guardas(ev, exigir, condicoes=False):
    motivos={}
    condicionados=set()
    """Reconstrói o controle da sala no instante de cada envio do protocolo 9."""
    turno, rodada, fila = 0, 0, []
    tentativas, leituras, canceladas, passagens = {}, {}, set(), {}
    chamadas, revisoes, decisoes, votos, placares = {}, {}, {}, {}, {}
    orador = duvida = None
    for e in ev:
        tipo, a, n = e['tipo'], e.get('autor'), e.get('turno')
        k = a, n
        if tipo == 'vez':
            if turno in passagens:
                exigir((a, e['rito']) == (passagens[turno][0], 'debate'), 'Vez diferente da passagem.')
            turno, orador = n, a
        elif tipo == 'fila':
            fila = e['fila']
        elif tipo == 'parcial':
            exigir(e['operacao']=='acompanhar' and tentativas.setdefault(k,e['resposta'])==e['resposta'],
                   'Parciais de respostas diferentes.')
        elif tipo == 'retorno' and e['operacao']=='acompanhar':
            exigir(tentativas.pop(k,e['resposta'])==e['resposta'], 'Retorno de outra escuta.')
            leituras[k] = e
        elif tipo == 'ferramenta':
            chamadas[e['call']] = e
        elif tipo == 'duvida':
            duvida = e if e['estado']=='aberta' else None
        elif tipo == 'decisao':
            decisoes[k] = e
        elif tipo == 'revisao':
            revisoes[k] = e
        elif tipo == 'voto':
            votos[k] = e['voto']
            if condicoes:
                base=next((i['valor'] for i in reversed(list(chamadas.values())) if i['autor']==a and
                           i['turno']==n and i['operacao']=='votar'),{})
                if e['valido']:
                    exigir(e['motivo']==str(base.get('motivo') or '').strip()[:250],'Motivo de voto divergente.')
                    if e['voto']=='concordo' and base.get('alcance')!='integral':
                        exigir(e['material'],'Apoio condicionado sem ressalva.')
                motivos[k]=e['motivo']
                if e['voto']=='concordo' and e['material']:condicionados.add(k)
        elif tipo == 'consulta' and e['estado'] in ('consenso','reabrir','impasse'):
            rodada += 1
            placares[n] = dict(estado=e['estado'], rodada=rodada, maos=fila,
                              votos=[votos[area,n] for area in ('produto','engenharia','qualidade')])
            if condicoes:
                placares[n]['motivos']=[motivos[area,n] for area in ('produto','engenharia','qualidade')]
        elif tipo == 'pressao':
            leituras[a,n,'pressao'] = e['pressao']
        elif tipo == 'passagem' and e['acao'] in ('pedir','manter'):
            p = leituras[a,n,'pressao']
            retomada=False
            if p.get('pedido_anterior') is True:
                ultimas=[f['valor'] for f in chamadas.values() if f['operacao']=='acompanhar' and f['turno']==n and f['autor']==a][-2:]
                retomada=(len(ultimas)==2 and ultimas[0].get('intencao')=='pedir' and texto(ultimas[0].get('ponto'))
                    and ultimas[1].get('intencao')==p['intencao']=='avaliar' and ultimas[1].get('ponto','').strip()[:180]==p['ponto']
                    and not fila and not p['em_curso'] and ev[0].get('agil'))
            exigir(n not in passagens and e['acao']==('manter' if fila else 'pedir')
                   and (not fila or fila[0]==a) and p['ponto'] and (retomada or p['intencao'] in ('manter','pedir')),
                   'Passagem incompatível com o pedido.')
            passagens[n] = (a,e['acao'])
        elif tipo == 'envio':
            d = e['dados']
            k = a, turno
            if d['type']=='response.cancel' and d['event_id'].startswith('limite_'):
                exigir(tentativas.setdefault(k,d['response_id'])==d['response_id'], 'Cancelamento de outra resposta.')
                canceladas.add(d['response_id'])
            if d['type']!='conversation.item.create':
                continue
            item = d['item']
            f, r = chamadas[item['call_id']], revisoes.get(k,{})
            x = json.loads(item['output'])
            rito, op = x['estado'], f['operacao']
            if 'placar' in x:
                q=x['placar']
                if 'condicionados' in q:
                    esperado=[area for area in ('produto','engenharia','qualidade') if (area,turno) in condicionados]
                    exigir(condicoes and q.pop('condicionados')==esperado,'Apoios condicionados divergentes dos votos.')
                exigir(q==placares.get(turno), 'Placar diferente dos votos ou da fila.')
            rapida = turno in passagens and passagens[turno][0]==a
            if 'orientacao' in x or rapida:
                if a=='chief':
                    etapa, acao, alvo = 'facilitar', decisoes[k]['resultado']['acao'], 'a'+str(turno)
                else:
                    etapa = 'pressao' if rapida else 'votar' if k in votos else 'refletir'
                    acao, alvo = r['acao'], r['alvo']
                exigir(x.get('orientacao')==dict(acao=acao, alvo=alvo, turno=turno, etapa=etapa),
                       'Orientação diferente da decisão aplicada.')
            if rito=='aguardar':
                continue
            if op=='preparar':
                exigir(f['valor'].get('pronto') is True, 'Concessão sem disponibilidade.')
            if rapida:
                p, leitura = leituras[a,turno,'pressao'], leituras[k]
                cancelada = (op=='preparar' and p['em_curso'] and passagens[turno][1]=='manter'
                             and leitura['status']=='cancelled' and leitura['resposta'] in canceladas)
                direta = (op=='acompanhar' and not x['fonte']['retida']
                          and x['consulta']['estado']=='sem_consulta' and f['valor']['intencao']==p['intencao'])
                exigir((cancelada or direta) and rito=='debate' and r['acao']==passagens[turno][1]
                       and r['alvo']=='a'+str(turno) and x['para']==orador, 'Passagem sem confirmação.')
            elif rito in ETAPAS:
                par = (duvida['autor'],duvida['para'])
                exigir((a,x['para'])==(par[::-1] if rito=='explicacao' else par),
                       'Destinatário diferente da dúvida.')
            elif rito in ('debate','correcao','revisao'):
                exigir(op!='acompanhar' and (x['para']==r.get('para') or
                       rito=='debate' and a=='produto' and x['para']=='orador'),
                       'Destinatário ou preparo incompatível com a revisão.')
            else:
                exigir(x['para']==('produto' if rito=='informe' else 'orador'), 'Destinatário incompatível com o rito.')


def _ferramenta(c, a, ordem, exigir, sem_pedido=False, fluxo=False, condicoes=False,agil=False):
    k = c['tool_choice']['name']
    assinaturas={FERRAMENTAS[k]}
    if k in FERRAMENTAS_7:assinaturas.add(FERRAMENTAS_7[k])
    if sem_pedido and k in SEM_PEDIDO:assinaturas={SEM_PEDIDO[k]}
    if k=='acompanhar':assinaturas.add('46bfc77afb65f736b32226ae7377d67a893e3c45e11732e5339bc75a49375935')
    if condicoes and k=='votar':assinaturas={(VOTO_12 if agil else VOTO_CONDICIONAL)[not sem_pedido]}
    if fluxo and k=='acompanhar':assinaturas={ESCUTA_9[not sem_pedido]}
    if k in ('acompanhar','refletir','lapidar','facilitar','votar'):
        mod=dict(c['tools'][0]);descr,sala=mod['description'].split('\nSala ')
        mod['description']=descr
        c=dict(c,tools=[mod])
        x=json.loads(sala)
        campos={'turno','orador','rito','mao','fila','segundos','ordem'}
        if agil and k=='acompanhar' and 'observacoes' in x:
            campos.add('observacoes')
            assinaturas={ESCUTA_IMPRESSOES[not sem_pedido]}
            exigir(isinstance(x['observacoes'],list) and len(x['observacoes'])<=3,'Histórico excessivo.')
        if agil and 'palavra' in x and k in ('votar','refletir','lapidar'):
            campos.add('palavra')
            u=x['palavra']
            exigir(set(u)==({'papel','pedido','acordo','pausa'} if u['papel']=='retomar' else {'papel','pedido','acordo'})
               and u['papel'] in ('retomar','solicitante') and u['acordo'] in ('fila','ceder','breve','concluir')
               and len(u['pedido'])==24,'Estado da vez inválido.')
        if agil and k in ('refletir','lapidar','votar','facilitar') and 'legenda_em_reproducao' in x:
            campos.add('legenda_em_reproducao')
            exigir(texto(x['legenda_em_reproducao']) and len(x['legenda_em_reproducao'])<=1500,'Legenda inválida.')
        if agil and k in ('refletir','lapidar','votar') and 'reavaliar_pedido_do_turno' in x:
            campos.add('reavaliar_pedido_do_turno')
            origem=x['reavaliar_pedido_do_turno']
            exigir(type(origem) is int and 0<origem<x['turno'],'Pedido tardio sem turno anterior.')
        exigir(set(x)==campos and
            type(x['turno']) is int and 1<=x['turno']<=40 and x['turno']==len(x['ordem']) and
            x['orador']==x['ordem'][-1] and set(x['ordem'])<=PAPEIS|{'ceo'} and x['rito'] in RITOS and
            type(x['mao']) is bool and len(x['fila'])<=4 and set(x['fila'])<=PAPEIS and
            type(x['segundos']) is int and 0<=x['segundos']<=720 and
            json.dumps(x,ensure_ascii=False,separators=(',',':'))==sala,'Contexto de ferramenta fora do contrato.')
    # Reagir nos dois primeiros registros Live, com enumerações anteriores.
    if k=='reagir':
        assinaturas.update({'f531ceda82865940404834ad1a1728e632d34eb64658cbea17a8ff6fa0e06f00',
                            '918b74f04e8575b36da821e32d016429ce108280ba09a980ffe564219625b0c2'})
    exigir(set(c) == {'metadata', 'output_modalities', 'tools', 'tool_choice', 'max_output_tokens'}
           and c['metadata'] == {'turno': k + '-' + str(ordem)} and c['output_modalities'] == ['text']
           and k in FERRAMENTAS and (k != 'moderar' or a == 'chief')
           and c['tool_choice'] == {'type': 'function', 'name': k} and len(c['tools']) == 1
           and c['max_output_tokens'] in (512,768,1024,1536,3072)
           and sha256(json.dumps(c['tools'][0], ensure_ascii=False, sort_keys=True,
                                 separators=(',', ':')).encode()).hexdigest() in assinaturas, 'Pedido silencioso fora do protocolo.')
    return k


def _duvida(e, duvidas, turnos, ferramentas, exigir):
    d = e['id']
    antes = duvidas.get(d)
    a, b = e['autor'], e['para']
    exigir(texto(d) and a in PAPEIS and b in PAPEIS | {'ceo'} and a != b
           and e['origem'] in turnos and e['estado'] in ('aberta', 'pendente', 'esclarecida'),
           'Pedido de esclarecimento inválido.')
    exigir(turnos[e['origem']]['revisoes'].get(a) == 'esclarecer', 'Dúvida sem pedido do autor.')
    if e['estado'] == 'esclarecida':
        exigir(antes and ferramentas.get((a, e['confirmacao'], 'resolucao'), {}).get('estado') == 'esclarecida',
               'Falta a resolução do próprio autor.')
    if antes:
        exigir(antes['estado'] == 'aberta' and all(antes[k] == e[k] for k in ('autor', 'para', 'origem'))
               and all(antes.get(k) in (None, e.get(k)) for k in ETAPAS), 'Referências da dúvida alteradas.')
    ultimo = e['origem']
    for k, autor in zip(ETAPAS, (a, b, a)):
        n = e.get(k)
        if n is None:
            exigir(e['estado'] != 'esclarecida', 'Dúvida declarada esclarecida sem toda a troca.')
            break
        exigir(n in turnos and n > ultimo and turnos[n]['autor'] == autor and turnos[n]['rito'] == k,
               'Dúvida sem vínculo com o turno e o papel correspondentes.')
        ultimo = n
    duvidas[d] = e

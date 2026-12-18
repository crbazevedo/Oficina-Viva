"""Protocolo 10. Verifica o caminho de um aviso até a voz, sem inferir persuasão.

O registro original é imutável. Só depois de validar cada operação adicional
projetamos uma voz por turno para as guardas de fila, voto e escuta do protocolo 9.
"""
from hashlib import sha256
import json

from revisao import PAPEIS, numero, texto, comando_valido

EXAME = '21a881b76fc73867f3eecce1cecfe8648df1313da47df24999ef3a2856b76819'
RITOS = {'abertura', 'debate', 'informe', 'correcao', 'revisao'}
INFO = {'inicio', 'fim', 'resposta', 'tokensAudio', 'saidaAudio', 'texto', 'sessao'}


def _json(d, ordenar=False):
    return json.dumps(d, sort_keys=ordenar, ensure_ascii=False, separators=(',', ':'))


def _exame(d, n):
    f, = d['response']['tools']
    chave = 'exame_' + str(n)
    return (sha256(_json(f, True).encode()).hexdigest() == EXAME and
            d == dict(type='response.create', event_id=chave, response=dict(
                conversation='none', metadata=dict(turno=chave), output_modalities=['text'],
                tools=[f], tool_choice=dict(type='function', name='examinar'), max_output_tokens=1800)))


def _aviso(aten):
    h = aten['hipotese']
    msg = dict(aviso=dict(turno=aten['turno'], versao=aten['versao'], fonte=h['motivo'], achado=h['conteudo']))
    return dict(type='conversation.item.create', item=dict(type='message', role='user',
                id='aviso_'+aten['resultado']['id'], content=[dict(type='input_text', text=_json(msg))]))


def _valor(v):
    return (isinstance(v, dict) and set(v) == {'acao', 'achado', 'fonte', 'material'}
            and v['acao'] in {'ouvir', 'rever', 'esclarecer', 'sustentar'} and type(v['material']) is bool
            and isinstance(v['achado'], str) and len(v['achado']) <= 220
            and isinstance(v['fonte'], str) and len(v['fonte']) <= 160
            and all(ord(c) >= 32 for c in v['fonte']+v['achado']))


def _localizada(pre, fonte):
    def normal(s):
        return ' '.join(s.casefold().split())
    ref = normal(fonte)
    return (any(c['id']==ref for c in pre['comentarios']) or
            len(ref)>=15 and any(ref in normal(x['texto']) for k in ('secoes','comentarios') for x in pre[k]))


def _turno(t, pre, exigir, tirar):
    """As referências são índices no log, inclusive em caso de tempos iguais."""
    partes = t['partes']
    f = t['fala']
    itens = f.get('segmentos', [f])
    exigir(1 <= len(partes) == len(itens) <= 2, 'Quantidade de segmentos inválida.')
    for i, (p, voz) in enumerate(zip(partes, itens)):
        ped, env, ret = p['pedido'], p['envio'], p['retorno']
        exigir(comando_valido(ped['comando'], f['turno']) and
               not {'texto', 'fala', 'input', 'instructions'} & set(ped) and
               env['dados'] == {'type':'response.create','response':ped['comando']} and
               ret['status']=='completed' and texto(ret['resposta']) and
               type(ret['saidaAudio']) is int and ret['saidaAudio'] > 0 and
               all(voz[k]==ret[k] for k in ('resposta','tokensAudio','saidaAudio','sessao'))
               and texto(voz['texto']) and numero(voz['inicio']) and numero(voz['fim'])
               and ped['ms'] <= env['ms'] <= voz['inicio'] < voz['fim'] <= f['ms']
               and env['ms'] <= ret['ms'] <= f['ms'], 'Segmento sem origem ou duração válida.')
        if 'segmentos' in f:
            exigir(set(voz)==INFO, 'Campos divergentes no segmento.')
    a = itens[0]
    exigir(f['inicio']==a['inicio'] and f['fim']==itens[-1]['fim']
           and f['texto']==' '.join(x['texto'] for x in itens)
           and all(f[k]==itens[-1][k] for k in ('resposta','sessao','tokensAudio','saidaAudio')),
           'A fala não corresponde à sequência dos segmentos.')
    if 'solicitacao' in t:
        exigir('exame' in t and partes[0]['retorno']['ms'] <= t['solicitacao']['ms']
               and a['inicio'] <= t['solicitacao']['ms'] <= a['fim'],
               'Exame sem retorno ou anterior à voz.')
    if 'atencao' in t:
        att, v = t['atencao'], t['exame']['valor']
        exigir(att['versao']==pre['versao'] and texto(pre['versao']) and att['inicio'] >= t['exame']['ms']
               and att['inicio'] <= min(att['ms'],a['fim']) and att['hipotese']==dict(
                   acao=v['acao'], conteudo=v['achado'], motivo=v['fonte'], alvo='a'+str(f['turno']),
                   para=f['autor'], material=v['material'], pronta=bool(v['achado']), voto='fora'),
               'Atenção divergente do exame ou da versão da pauta.')
        r = att['resultado']
        exigir(r['acao'] in {'avisar', 'ouvir'} and ('enviado' in t or 'descartado' in t),
               'Ação de atenção inválida ou sem desfecho.')
        if r['acao']=='avisar':
            exigir(r['origem']=='decisions' and r['abstencao'] is False and texto(r['recibo'])
                   and v['material'] and v['acao']!='ouvir' and texto(v['fonte']) and texto(v['achado'])
                   and _localizada(pre,v['fonte']) and r['escolha'] in ('rever','sustentar','esclarecer')
                   and numero(r['escore']) and .5 <= r['escore'] <= 1,
                   'Aviso sem origem, fonte ou impacto.')
    if 'enviado' in t:
        exigir('mensagem' in t and ('recebido' in t or 'descartado' in t)
               and a['inicio'] <= t['enviado']['ms'] <= t['mensagem']['ms'] < a['fim'],
               'Envio fora da primeira fala ou sem desfecho.')
    if 'recebido' in t:
        exigir(t['mensagem']['ms'] <= t['recebido']['ms'] < a['fim'],
               'Confirmação fora da primeira fala.')
    exigir(('segmento' in t) == (len(partes)==2), 'Falta vínculo entre segmentos.')
    if len(partes)==2:
        s = t['segmento']
        exigir(('recebido' in t or t.get('retomada_chief')) and 'descartado' not in t and
               a['fim'] <= s['ms'] <= partes[1]['pedido']['ms'] and
               all(s[k]==a[k] for k in INFO), 'Continuação sem aviso confirmado na própria fala.')
        tirar.update(partes[0]['indices'])


def projetar(ev, cfg, exigir, out, retomadas=()):
    exigir(ev[0]['protocolo']==10, 'Protocolo de aviso inválido.')
    turnos, sessoes, respostas, decisoes, tirar = {}, {}, set(), set(), set()
    atual = tempo = 0
    pautas = {a:json.loads(c['instructions'].split('Pré-leitura comum\n',1)[1].split(
        '\nAnexo exclusivo',1)[0])['preleitura'] for a,c in cfg.items()}
    exigir(len({_json(p, True) for p in pautas.values()})==1, 'Versões de pauta divergentes.')
    for i,e in enumerate(ev):
        tipo, a = e['tipo'], e.get('autor')
        exigir(numero(e['ms']) and e['ms'] >= tempo and not e.get('fallback'), 'Relógio de áudio inválido.')
        tempo = e['ms']
        if tipo=='sessao':
            sessoes[a] = e['sessao']
        if tipo=='vez':
            atual = e['turno']
            turnos[atual] = dict(autor=a, rito=e['rito'], partes=[])
        if tipo in ('retorno','exame') and e.get('resposta'):
            exigir(e['resposta'] not in respostas, 'Resposta reutilizada entre operações.')
            respostas.add(e['resposta'])
        if tipo in ('decisao','paralela','pressao','atencao') and e['resultado'].get('id'):
            uid = e['resultado']['id']
            exigir(uid not in decisoes, 'Reutilização de decisão.')
            decisoes.add(uid)
        n = e.get('turno', atual)
        op = None
        if tipo=='envio':
            d = e['dados']
            if d['type']=='response.create' and d['response'].get('conversation')=='none':
                op = 'solicitacao'
            elif d['type']=='conversation.item.create' and d['item'].get('type')=='message':
                op = 'mensagem'
            elif d['type']=='response.create' and d['response'].get('output_modalities')==['audio']:
                op = 'envio'
        elif tipo=='pedido_voz':
            op = 'pedido'
        elif tipo=='retorno' and e['operacao']=='voz':
            op = 'retorno'
        elif tipo in ('exame','atencao','segmento','nudge') or tipo=='fala' and a!='ceo':
            op = tipo
        elif tipo=='fala':
            exigir('segmentos' not in e, 'Intervenção humana com voz sintética.')
        if not op:
            continue
        exigir(n in turnos and (tipo=='envio' or 'turno' in e), 'Operação sem turno conhecido.')
        t = turnos[n]
        exigir(a==t['autor'] and a in PAPEIS and e['sessao']==sessoes[a] and type(n) is int,
               'Voz ou exame de outro participante.')
        tardio = op in ('exame','atencao') or op=='nudge' and e['etapa']=='descartado'
        exigir(tardio or (n==atual and 'fala' not in t), 'Operação fora da vez.')
        partes = t['partes']
        if op in ('pedido','envio','retorno'):
            if op=='pedido':
                exigir(not partes or len(partes)==1 and 'segmento' in t, 'Voz adicional sem intervalo.')
                partes.append(dict(indices=[]))
            p = partes[-1]
            exigir(op==('pedido','envio','retorno')[len(p['indices'])], 'Ordem da voz inválida.')
            p[op] = e
            p['indices'].append(i)
            continue
        if op=='fala':
            t['fala']=e
            continue
        tirar.add(i)
        exigir(((a!='chief' and t['rito'] in RITOS) or (a=='chief' and n in retomadas and op=='segmento' and t['rito']=='consulta')) and partes and 'retorno' in partes[0],
               'Exame fora da contribuição permitida.')
        if op=='solicitacao':
            exigir(_exame(d,n), 'Exame diferente da ferramenta autorizada.')
        elif op=='exame':
            exigir('solicitacao' in t and not e.get('saidaAudio') and isinstance(e['resposta'],str)
                   and texto(e['status']) and (e['valor'] is None and e['status']!='completed' or e['status']=='completed'
                   and texto(e['resposta']) and _valor(e['valor'])), 'Exame inválido ou sem solicitação.')
        elif op=='atencao':
            exigir('exame' in t and _valor(t['exame']['valor']), 'Atenção sem exame válido.')
        elif op=='nudge':
            op = e['etapa']
            r = t['atencao']['resultado']
            exigir(op in ('enviado','recebido','descartado') and texto(e['id']) and e['id']==r['id']
                   and 'descartado' not in t and 'recebido' not in t and
                   (op=='descartado' or r['acao']=='avisar' and (op=='enviado' or 'mensagem' in t)),
                   'Nudge sem decisão válida ou repetido.')
        elif op=='mensagem':
            exigir('enviado' in t and 'descartado' not in t and d==_aviso(t['atencao']),
                   'Conteúdo enviado diverge do aviso permitido.')
        elif op=='segmento':
            t['retomada_chief']=a=='chief' and n in retomadas
            exigir(('recebido' in t or t['retomada_chief']) and len(partes)==1, 'Segmento antes da confirmação.')
        exigir(op not in t, 'Etapa repetida no mesmo turno.')
        t[op] = e
    vozes = [t for t in turnos.values() if t['autor'] in PAPEIS]
    for t in vozes:
        _turno(t, pautas[t['autor']], exigir, tirar)
    out.update(exames=sum('exame' in t for t in vozes), atencoes=sum('atencao' in t for t in vozes),
               avisos_enviados=sum('enviado' in t for t in vozes),
               avisos_recebidos=sum('recebido' in t for t in vozes),
               continuacoes=sum(len(t['partes'])==2 for t in vozes))
    return [dict(ev[0],protocolo=9)] + [e for i,e in enumerate(ev) if i and i not in tirar]

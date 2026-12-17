"""Conferência de uma execução da sala. Nenhuma chamada de modelo ou de rede.

A unidade é o turno. Cada entrega precisa ser da sessão de um destinatário
distinto dentro da mesma concessão. Os registros são locais, sem atestação
externa. O servidor confere separadamente o desafio, o controle e a gravação.
"""
import hashlib
import json
import math
import re
import unicodedata
from html import escape
from string import Template


NOMES = dict(produto='Produto', engenharia='Engenharia', qualidade='Qualidade',
             chief='Chief of Staff', ceo='CEO', sonda='Desafio de áudio')
VOZES = dict(produto='marin', engenharia='cedar', qualidade='coral', chief='ash')
PAPEIS = set(VOZES)


def texto(v):
    return isinstance(v, str) and bool(v.strip())


def numero(v):
    return type(v) in (float, int) and 0 <= v < 1e12 and math.isfinite(v)


def normal(v):
    if not isinstance(v, str):
        return ''
    s = unicodedata.normalize('NFKD', v.casefold())
    return ' '.join(re.findall(r'[a-z0-9]+', ''.join(c for c in s if not unicodedata.combining(c))))


def acerto(e, g):
    return (all(type(e.get(k)) is int and e[k]==g.get(k) for k in ('azul','verde'))
            and normal(g.get('codigo')) and normal(e.get('codigo')) == normal(g.get('codigo'))
            and normal(e.get('vence')) == g.get('vence') in ('azul', 'verde')
            and type(e.get('diferenca')) is int and type(g.get('diferenca')) is int
            and e['diferenca'] == g['diferenca'] > 0)


def comando_valido(c, turno):
    return (isinstance(c, dict)
            and set(c) == {'metadata', 'output_modalities', 'tool_choice', 'max_output_tokens'}
            and c.get('metadata') == {'turno': str(turno)}
            and c.get('output_modalities') == ['audio'] and c.get('tool_choice') == 'none'
            and type(c.get('max_output_tokens')) is int and c['max_output_tokens'] > 0)



# Assinaturas dos esquemas e instruções fixas aprovados para as ferramentas
# silenciosas. Uma mudança em canal.js requer nova conferência das definições.
FERRAMENTAS = dict(
    conferir='c0a5906d3c1d23e03f664c258049e012416cd4400bfe958ff885227de5c8af78',
    palavra='506e03d480fb65bfcae84c6857b2e48eaed877fef071e1ddfc619505cb5be66d',
    moderar='31b31ba57e6cf68a73f50c8a614fe9346c6a895ad244f7a2e11b6213f4ecdb06',
)


def ferramenta(c, papel, ordem):
    if (not isinstance(c, dict) or set(c) != {'metadata','tools','output_modalities','tool_choice','max_output_tokens'}
            or c['output_modalities'] != ['text'] or c['max_output_tokens'] != 1536
            or not isinstance(c['tools'], list) or len(c['tools']) != 1 or not isinstance(c['tools'][0], dict)):
        return None
    t = c['tools'][0]
    k = t.get('name')
    if not texto(k) or k not in FERRAMENTAS or (k == 'moderar' and papel != 'chief'):
        return None
    b = json.dumps(t, ensure_ascii=False, sort_keys=True, separators=(',',':')).encode()
    if (hashlib.sha256(b).hexdigest() == FERRAMENTAS[k] and c['metadata'] == {'turno': k+'-'+str(ordem)}
            and c['tool_choice'] == {'type':'function', 'name':k}):
        return k


def conferir_canais(eventos, exigir):
    """Confronta cada solicitação com o que efetivamente passou pelo canal registrado."""
    ids, sessoes, pedidos, comandos, retornos = set(), {}, {}, {}, {}
    ordem = dict.fromkeys(PAPEIS, 0)
    confirmacoes, itens = set(), set()
    apos_sonda, abriu = {}, False
    fase = None
    for e in eventos:
        a, tipo, n = e.get('autor'), e.get('tipo'), e.get('turno')
        if tipo == 'vez':
            fase = e
        if tipo == 'sessao' and texto(a):
            sessoes[a] = e.get('sessao')
        if tipo not in ('envio','pedido_voz','retorno','recebido','fala','controle','resposta_sonda','revisao','sintese'):
            continue
        if tipo == 'fala' and a in ('ceo','sonda'):
            continue
        if not texto(a) or a not in PAPEIS or a not in sessoes or sessoes[a] != e.get('sessao'):
            exigir(False, 'Canal sem vínculo com a sessão de origem.')
            continue
        if tipo == 'pedido_voz':
            pedidos[a] = e
        elif tipo == 'envio':
            d = e.get('dados')
            op = d.get('type') if isinstance(d, dict) else None
            if op == 'response.create' and set(d) == {'type','response'}:
                c = d['response']
                p = pedidos.pop(a,None)
                exigir(a not in comandos and a not in retornos, 'Resposta anterior ainda pendente.')
                if p:
                    exigir(c == p.get('comando') and comando_valido(c,p.get('turno')),
                           'O canal diverge da concessão de voz.')
                    comandos[a] = ('voz',p.get('turno'))
                else:
                    ordem[a] += 1
                    k = ferramenta(c,a,ordem[a])
                    exigir(k, 'Ferramenta ou pedido sem autorização no canal de dados.')
                    comandos[a] = (k,0 if k == 'conferir' else (fase or {}).get('turno'))
            elif op == 'input_audio_buffer.commit' and len(d) == 1:
                exigir(a not in confirmacoes, 'Recebimento anterior sem confirmação.')
                confirmacoes.add(a)
            elif op == 'input_audio_buffer.clear' and len(d) == 1:
                continue
            elif op == 'conversation.item.delete' and set(d) == {'type','item_id'}:
                exigir(texto(d['item_id']) and d['item_id'] not in itens,
                       'Tentativa de excluir áudio do debate.')
            elif op == 'conversation.item.create' and set(d) == {'type','item'}:
                i = d['item']
                autorizado = (isinstance(i, dict) and set(i) == {'type','call_id','output'}
                              and i['type'] == 'function_call_output' and texto(i['call_id']))
                if autorizado and a == 'produto' and i['output'] == '{"estado":"abertura"}':
                    exigir(not abriu and fase and fase.get('autor') == 'sonda'
                           and set(apos_sonda) == PAPEIS and i['call_id'] == apos_sonda.get(a),
                           'Autorização de abertura sem vínculo com o teste de Produto.')
                    abriu = True
                else:
                    exigir(autorizado and a == 'chief'
                           and i['output'] in ('{"estado":"seguir"}','{"estado":"intervir"}','{"estado":"fecho"}'),
                           'Conteúdo extra na resposta de moderação.')
            else:
                exigir(False, 'Comando de dados fora da lista permitida.')
        elif tipo == 'recebido':
            exigir(a in confirmacoes, 'Entrega sem envio para o receptor.')
            confirmacoes.discard(a)
            if n != 0 and texto(e.get('item')):
                itens.add(e['item'])
        elif tipo == 'retorno':
            r = e.get('resposta')
            exigir(comandos.pop(a,None) == (e.get('operacao'),n) and e.get('status') == 'completed'
                   and texto(r) and r not in ids and a not in retornos, 'Resposta sem comando ou repetida.')
            if texto(r):
                ids.add(r)
            retornos[a] = e
        else:
            if tipo == 'resposta_sonda':
                apos_sonda[a] = e.get('call')
            op = dict(fala='voz', controle='conferir', resposta_sonda='conferir',
                      revisao='palavra', sintese='moderar')[tipo]
            r = retornos.pop(a, {})
            exigir(r.get('operacao') == op and r.get('turno') == (0 if op == 'conferir' else n),
                   'Evento sem retorno do canal correspondente.')
            if op in ('voz','conferir'):
                exigir(r.get('resposta') == e.get('resposta') and r.get('tokensAudio') == e.get('tokensAudio'),
                       'Identificador ou consumo de áudio divergente no retorno.')
            exigir(r.get('saidaAudio') == (e.get('saidaAudio') if op == 'voz' else 0),
                   'Saída de áudio divergente no retorno.')
    if texto(apos_sonda.get('produto')):
        exigir(abriu, 'Falta a transição de Produto após a calibração.')
    exigir(not (comandos or retornos or pedidos or confirmacoes), 'Há comandos sem confirmação no registro.')


def conferir(eventos: list, prova: dict) -> dict:
    """Não toma o sinalizador de sucesso da interface como prova."""
    if not isinstance(eventos, list) or not all(isinstance(e, dict) for e in eventos):
        eventos = []
    if not isinstance(prova, dict):
        prova = {}
    g = prova.get('gabarito')
    if not isinstance(g, dict):
        g = {}
    falhas = []
    def exigir(ok, razao):
        if not ok and razao not in falhas:
            falhas.append(razao)

    conferir_canais(eventos, exigir)
    modo = eventos[0].get('modo') if eventos else None
    exigir(eventos and eventos[0].get('tipo') == 'inicio' and modo in ('prova', 'reuniao')
           and sum(e.get('tipo') == 'inicio' for e in eventos) == 1, 'Início da gravação ausente ou ambíguo.')
    exigir(eventos and eventos[-1].get('tipo') == 'encerramento' and eventos[-1].get('ok') is True
           and sum(e.get('tipo') == 'encerramento' for e in eventos) == 1, 'Encerramento incompleto.')
    exigir(prova.get('ok') is True and prova.get('controle') is True
           and isinstance(prova.get('por_papel'), dict) and set(prova['por_papel']) == PAPEIS
           and all(v is True for v in prova['por_papel'].values()), 'Desafio ou controle sem aprovação do servidor.')
    exigir(texto(g.get('texto')) and re.fullmatch('[0-9a-f]{64}', str(g.get('sha256'))),
           'Desafio sem referência ao áudio de origem.')
    if 'azul' in g or 'verde' in g:
        exigir(all(type(g.get(k)) is int for k in ('azul', 'verde')) and g.get('vence') in ('azul','verde')
               and g[g['vence']] == min(g['azul'],g['verde']) and abs(g['azul']-g['verde']) == g.get('diferenca'),
               'O gabarito não confere com os tempos corrigidos.')

    sessoes, controles, certos = {}, set(), set()
    respostas, itens, turnos = set(), set(), {}
    ultimo = 0
    atual = None
    sinteses = 0
    estimulo = False
    for e in eventos:
        tipo = e.get('tipo')
        a = e.get('autor') if texto(e.get('autor')) else ''
        s, n, ms = e.get('sessao'), e.get('turno'), e.get('ms')
        exigir(texto(tipo) and numero(ms) and ms >= ultimo, 'Sequência de eventos inválida.')
        if numero(ms):
            ultimo = ms
        if tipo in ('erro', 'fallback', 'tts', 'locucao', 'injetar_texto') or e.get('fallback'):
            exigir(False, 'Erro ou fonte alternativa no histórico.')
        if tipo == 'sessao':
            exigir(a in PAPEIS and a not in sessoes and texto(s) and s not in sessoes.values()
                   and e.get('voz') == VOZES.get(a) and str(e.get('modelo','')).startswith('gpt-realtime')
                   and not turnos, 'Sessão duplicada, tardia ou incompatível com o papel.')
            if a in PAPEIS and texto(s):
                sessoes[a] = s
        elif tipo == 'sintese':
            exigir(texto(e.get('resumo')) and texto(e.get('proximo')), 'Síntese ou próximo passo vazio.')
            sinteses += 1
        if tipo in ('pedido_voz','recebido','controle','resposta_sonda') or (tipo == 'fala' and a in PAPEIS):
            exigir(a in sessoes and s == sessoes.get(a), 'Papel ou sessão divergente no evento '+tipo+'.')
        if tipo in ('controle','resposta_sonda') or (tipo == 'fala' and a in PAPEIS):
            r = e.get('resposta')
            exigir(texto(r) and r not in respostas, 'Identificador de resposta ausente ou repetido.')
            if texto(r):
                respostas.add(r)
        if tipo == 'estimulo':
            exigir(not estimulo and not turnos and controles == PAPEIS and e.get('sha256') == g.get('sha256'),
                   'O desafio não corresponde ao áudio original ou veio antes dos controles.')
            estimulo = True
        if tipo == 'controle':
            exigir(not estimulo and not turnos and a not in controles and e.get('codigo') == e.get('vence') == ''
                   and all(type(e.get(k)) is int and e[k]==0 for k in ('azul','verde','diferenca')), 'Controle sem estímulo inválido.')
            controles.add(a)
        elif tipo == 'resposta_sonda':
            exigir(atual and atual['autor'] == 'sonda' and a in atual['ouvintes'] and a not in certos
                   and acerto(e, g), 'Resposta ausente, tardia ou incorreta no desafio de áudio.')
            if acerto(e, g):
                certos.add(a)
        elif tipo in ('vez', 'pedido_voz', 'fala', 'recebido'):
            if type(n) is not int or n < 0:
                exigir(False, 'Identificador de turno inválido.')
                continue
            ref = 'Turno '+str(n)+' · '
            if tipo == 'vez':
                exigir(n not in turnos and (not turnos or n > max(turnos)), ref+'concessão fora de ordem.')
                exigir(a in NOMES and (n == 0) == (a == 'sonda'), ref+'orador inválido.')
                if n == 0:
                    exigir(estimulo and e.get('rito') == 'sonda' and set(sessoes) == controles == PAPEIS,
                           'Faltam sessões ou controles antes do desafio.')
                else:
                    exigir(certos == PAPEIS, 'Discussão iniciada antes da verificação dos quatro participantes.')
                atual = dict(autor=a, turno=n, rito=e.get('rito'), ms=ultimo,
                             ouvintes={}, pedido=None, fala=None)
                turnos[n] = atual
                continue
            if not atual or n != atual['turno']:
                exigir(False, ref+'evento fora da concessão.')
                continue
            if tipo == 'pedido_voz':
                exigir(atual['autor'] == a and a in PAPEIS and not atual['fala'] and not atual['pedido']
                       and comando_valido(e.get('comando'), n)
                       and not {'texto','fala','input','instructions'}.intersection(e),
                       ref+'pedido de voz fora do protocolo ou com conteúdo injetado.')
                atual['pedido'] = e
            elif tipo == 'fala':
                exigir(not atual['fala'] and a == atual['autor'] and atual['rito'] == e.get('rito'),
                       ref+'fala duplicada ou de outro papel.')
                if a in PAPEIS:
                    exigir(atual['pedido'] and texto(e.get('texto')) and type(e.get('saidaAudio')) is int
                           and e['saidaAudio'] > 0, ref+'sem pedido nativo, fala ou saída de áudio.')
                t = (atual['pedido'] or atual).get('ms')
                exigir(numero(t) and numero(e.get('inicio')) and numero(e.get('fim'))
                       and t <= e['inicio']+1 and e['inicio'] < e['fim'] <= ultimo+1
                       and numero(e.get('pico')) and e['pico'] > .001, ref+'áudio ou duração sem confirmação.')
                atual['fala'] = e
            else:
                item = e.get('item')
                exigir(a in PAPEIS and a != atual['autor'] and a not in atual['ouvintes']
                       and e.get('orador') == atual['autor'] and texto(item) and item not in itens
                       and type(e.get('bytes')) is int and e['bytes'] > 1000
                       and numero(e.get('pico')) and e['pico'] > .001, ref+'entrega inválida ou repetida.')
                if texto(item):
                    itens.add(item)
                atual['ouvintes'][a] = ultimo

    exigir(set(sessoes) == controles == certos == PAPEIS and 0 in turnos,
           'As quatro sessões precisam passar pelo controle e pelo desafio de áudio.')
    exigir(sinteses > 0, 'Não há síntese com próximo passo.')
    agentes = [t for t in turnos.values() if t['autor'] in PAPEIS]
    exigir(agentes and agentes[0]['autor'] == 'produto' and agentes[0]['rito'] == 'abertura'
           and agentes[-1]['autor'] == 'chief' and agentes[-1]['rito'] == 'fecho'
           and agentes[-1] is atual and all(t['rito'] == 'debate' for t in agentes[1:-1]),
           'Abertura de Produto ou fecho do Chief fora do protocolo.')
    if modo == 'prova':
        exigir({t['autor'] for t in agentes} == PAPEIS, 'Falta voz própria de algum papel no ensaio.')
    for n, t in turnos.items():
        f = t['fala'] or {}
        exigir(f and numero(f.get('inicio')) and set(t['ouvintes']) == PAPEIS - {t['autor']}
               and all(v + 1 >= f['inicio'] for v in t['ouvintes'].values()),
               'Turno '+str(n)+' · falta fala ou entrega no tempo correto para cada destinatário.')
    return dict(ok=not falhas, falhas=falhas, sessoes=len(set(sessoes.values())), acertos=len(certos & PAPEIS),
                falas=sum(bool(t['fala']) for t in agentes),
                entregas=sum(len(t['ouvintes']) for t in turnos.values()),
                esperadas=sum(len(PAPEIS - {t['autor']}) for t in turnos.values()))


def h(v):
    return escape(str(v if v is not None else '—'))


def nome(a):
    return NOMES.get(a, 'Desconhecido') if texto(a) else 'Desconhecido'


def tempo(ms):
    mm, ss = divmod(int(ms/1000), 60)
    return f'{mm:02d}:{ss:02d}'


def ouvir(f, audio):
    t = f.get('inicio')
    if not numero(t) or not numero(f.get('fim')) or f['fim'] <= t:
        return '<small>Sem marca de áudio</small>'
    url = f'{audio}#t={max(0,t-180)/1000:.3f},{(f["fim"]+220)/1000:.3f}'
    return f'<a href="{url}" aria-label="Ouvir {nome(f.get("autor"))} a partir de {tempo(t)}">▶ {tempo(t)}</a>'


def detalhe(titulo, corpo):
    return f'<details><summary>{h(titulo)}</summary>{corpo}</details>'


def trecho(f, eventos, audio, g):
    a = f.get('autor')
    n = f.get('turno')
    ligados = [e for e in eventos if e.get('turno') == n]
    def unico(k):
        return next((e for e in ligados if e.get('tipo') == k), {})
    entregas = [e for e in ligados if e.get('tipo') == 'recebido']
    texto_fala = g.get('texto') if a == 'sonda' else f.get('texto')
    titulo = {'sonda':'Desafio', 'abertura':'Abertura', 'fecho':'Encerramento'}.get(str(f.get('rito')), 'Turno '+h(n))
    linha = f'<div class="topo"><h3>{nome(a)}</h3><span>{titulo}</span>{ouvir(f,audio)}</div>'
    trilha = ''
    if texto(a) and a in PAPEIS:
        c = unico('pedido_voz')
        rel = 'Somente controle da voz' if comando_valido(c.get('comando'),n) else 'Pedido não confirmado'
        atraso = f"{(f['inicio']-c['ms'])/1000:.2f}".replace('.', ',') if numero(f.get('inicio')) and numero(c.get('ms')) else '—'
        trilha += f'<p>{rel} · {atraso} s do pedido ao início do áudio<br>Tokens de áudio · {h(f.get("tokensAudio"))} de entrada · {h(f.get("saidaAudio"))} de saída</p>'
        trilha += f'<small>Sessão <code>{h(f.get("sessao"))}</code><br>Resposta <code>{h(f.get("resposta"))}</code></small>'
    for d in entregas:
        trilha += f'<p>{nome(d.get("autor"))} · {h(d.get("bytes"))} bytes<br><code>{h(d.get("item"))}</code></p>'
    resumo = 'Recebimentos · '+str(len(entregas))
    return '<article>'+linha+'<p>'+h(texto_fala)+'</p>'+detalhe(resumo, trilha)+'</article>'


def pagina(id: str, eventos: list, prova: dict, parecer=None) -> str:
    """HTML sem JavaScript. Cada link de mídia referencia o áudio pelo intervalo."""
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,120}', str(id)):
        raise ValueError('Identificador inválido.')
    a = conferir(eventos, prova)
    if parecer is not None and (not isinstance(parecer, dict) or parecer.get('ok') is not True):
        a['ok'] = False
        motivos = parecer.get('falhas') if isinstance(parecer, dict) else None
        if not isinstance(motivos, list) or not motivos:
            motivos = ['O servidor não confirmou a gravação.']
        for v in motivos:
            if v not in a['falhas']:
                a['falhas'].append(v)
    if not isinstance(eventos,list) or not all(isinstance(e, dict) for e in eventos):
        eventos = []
    if not isinstance(prova, dict):
        prova = {}
    g = prova.get('gabarito') if isinstance(prova.get('gabarito'), dict) else {}
    def lista(k):
        return [e for e in eventos if e.get('tipo') == k]
    modo = eventos[0].get('modo') if eventos else None
    encontro = 'Ensaio' if modo == 'prova' else 'Reunião' if modo == 'reuniao' else 'Registro parcial'
    audio = '/audio/'+str(id)
    status = 'Evidência técnica conferida' if a['ok'] else 'Evidência insuficiente'
    observacao = parecer.get('observacao') if isinstance(parecer, dict) else None
    nota = '<p>'+h(observacao)+'</p>' if texto(observacao) else ''
    falhas = ''.join('<li>'+h(v)+'</li>' for v in a['falhas'])
    if falhas:
        falhas = '<ul class="avisos">'+falhas+'</ul>'
    matriz = ''
    respostas = lista('resposta_sonda')
    controle = lista('controle')
    for papel, voz in VOZES.items():
        r = next((x for x in respostas if x.get('autor') == papel), {})
        c = next((x for x in controle if x.get('autor') == papel), {})
        correto = acerto(r, g)
        valor = 'Acertou' if correto else 'Revisar' if r else 'Sem resposta'
        antes = 'Em branco' if c.get('codigo') == c.get('vence') == '' and c.get('diferenca') == 0 else 'Revisar'
        produziu = sum(x.get('autor') == papel for x in lista('fala'))
        aceitou = sum(x.get('autor') == papel and x.get('turno') != 0 for x in lista('recebido'))
        depois = f'{h(r.get("codigo"))} · Azul {h(r.get("azul"))} min · Verde {h(r.get("verde"))} min · vence {h(r.get("vence"))} por {h(r.get("diferenca"))} min' if r else 'Sem resposta'
        matriz += f'<div class="papel"><div class="topo"><h3>{nome(papel)}</h3><span class="{"bom" if correto else "falta"}">{valor}</span></div><p>{depois}</p><small>Controle · {antes}<br>Tokens de áudio de entrada · {h(r.get("tokensAudio"))}<br>Na discussão · falas próprias {produziu} · itens de áudio recebidos {aceitou}</small></div>'
    resultado = ''
    if g:
        resultado = f'<p>Gabarito · <strong>{h(g.get("codigo"))}</strong> · {h(g.get("vence"))} · {h(g.get("diferenca"))} min</p>'
    fonte = detalhe('Origem do desafio', '<p>'+h(g.get('texto'))+'</p><small>SHA-256 do áudio original<br><code>'+h(g.get('sha256'))+'</code></small>') if g else ''
    falas = lista('fala')
    historico = ''.join(trecho(f, eventos, audio, g) for f in falas) or '<p>Sem falas registradas.</p>'
    notas = lista('sintese')
    sintese = ''
    if notas:
        v = notas[-1]
        sintese = '<section><h2>Chief of Staff</h2><p>'+h(v.get('resumo'))+'</p><h3>Próximo passo</h3><p>'+h(v.get('proximo'))+'</p></section>'
    revisoes = lista('revisao')
    fila = ''
    if revisoes:
        registros = ''.join(f'<p><strong>{nome(e.get("autor"))}</strong> · {h(e.get("acao"))}<br>{h(e.get("motivo"))}</p>' for e in revisoes)
        fila = detalhe('Pedidos de fala e revisões · '+str(len(revisoes)), registros)
    return PAGINA.substitute(a, id=id, audio=audio, encontro=encontro, status=status, nota=nota,
        classe='bom' if a['ok'] else 'falta', falhas=falhas, matriz=matriz, resultado=resultado,
        fonte=fonte, sintese=sintese, historico=historico, fila=fila)


PAGINA = Template("""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>$encontro · Voz e escuta · Oficina Viva</title><style>
:root{color-scheme:dark;--ink:#fff7e9;--cool:#92e4cf;--warm:#ffd09a;--muted:#bdccdc;--edge:#def3ff29}
*{box-sizing:border-box}
body{margin:0;background:#09121e;color:var(--ink);font:16px/1.5 -apple-system,BlinkMacSystemFont,Arial,sans-serif;overflow-wrap:anywhere}
main{margin:auto;max-width:980px;padding:0 clamp(14px,3vw,36px) 50px}
nav,.topo{display:flex;align-items:center;justify-content:space-between;gap:5px 12px;flex-wrap:wrap}
nav{padding:14px 0}a,summary{display:inline-flex;align-items:center;color:var(--cool);text-decoration:none;font-weight:580;cursor:pointer;min-height:42px}
summary{display:list-item;line-height:42px}summary:hover,a:hover{color:white}a:focus-visible,summary:focus-visible{outline:2px solid var(--warm)}
header,section,.avisos{background:#101f2d;border:1px solid var(--edge);border-radius:22px;padding:clamp(16px,3vw,29px);margin-bottom:16px}
header{background:radial-gradient(ellipse at 89% -18%,#57453b 0%,transparent 55%),linear-gradient(120deg,#13383e,#121d30)}
h1,h2,h3{line-height:1.15;letter-spacing:-.028em;margin:0}h1{font-size:clamp(30px,4.2vw,46px);margin:7px 0 17px}
h2{font-size:24px;margin-bottom:10px}h3{font-size:17px}p{color:#e7edf2;margin:8px 0 14px;white-space:pre-line}
small,span,code,footer{color:var(--muted);font-size:14px}code{font-size:12px}
strong{color:var(--ink)}.bom{color:var(--cool)}.falta,.avisos{color:var(--warm)}
.etiqueta{font-size:12px;font-weight:640;letter-spacing:.12em;text-transform:uppercase;color:var(--cool)}
.marcadores,.papeis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px}
.marcadores b{display:block;font-size:24px;letter-spacing:-.03em;font-weight:570;color:var(--ink);font-variant-numeric:tabular-nums}
audio{display:block;width:100%;margin-top:20px}
.papeis{grid-template-columns:repeat(2,minmax(0,1fr));margin:16px 0}.papel{border-radius:14px;background:#ffffff08;padding:16px}
article,details{border-top:1px solid var(--edge);padding:9px 0}article details{border:0;padding:0}article p{margin:4px 0}
.topo h3{margin-right:auto}article .topo{font-variant-numeric:tabular-nums}footer{padding:12px 0}
@media(max-width:580px){.marcadores{grid-template-columns:1fr 1fr}.papeis{grid-template-columns:1fr}article .topo{gap:6px}}
</style></head><body><main>
<nav><a href="/">‹ Oficina Viva</a><a href="/dados/$id">Registro JSON ↗</a></nav>
<header><span class="etiqueta">$encontro · Voz e escuta</span><h1 class="$classe">$status</h1>
<div class="marcadores"><span><b>$sessoes/4</b>Sessões distintas</span><span><b>$acertos/4</b>Desafio de áudio</span><span><b>$falas</b>Falas de agentes</span><span><b>$entregas/$esperadas</b>Entregas registradas</span></div>
<audio controls preload="metadata" src="$audio" aria-label="Gravação da sessão"></audio></header>
$falhas$nota
<section><h2>O que cada área entendeu?</h2>
<p>Antes do áudio, cada agente deve deixar a resposta em branco. Depois, precisa reconhecer o código, aplicar a correção e calcular a diferença de tempo.</p>
$resultado<div class="papeis">$matriz</div>
<p>Zero tokens informados deixa o consumo de áudio indeterminado. O acerto indica que a resposta usou informação específica do desafio.</p>
$fonte</section>
$sintese
<section><h2>Ouvir por turno</h2><p>Os horários abrem o trecho da gravação. Cada entrega combina sinal na origem, bytes enviados e um item aceito pela sessão de destino. Abra os recebimentos para conferir os identificadores e o tempo de resposta.</p>
$historico$fila</section>
<footer>Conferência local dos eventos. O registro permite verificar os comandos de voz e as respostas observadas. A aprovação técnica, por si só, não avalia a aderência das falas à pauta, nem revela o raciocínio interno ou garante a compreensão de toda a conversa. A fonte é o próprio aplicativo.</footer>
</main></body></html>""")

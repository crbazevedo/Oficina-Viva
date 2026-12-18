"""Decisões individuais da Oficina. Recebe sínteses do agente, nunca uma fala para ler.

O cliente do SDK reside num processo isolado do servidor HTTP. Uma fila por
chamada e um identificador opaco vinculam respostas mesmo fora de ordem.
Sem o runtime local do Praxis, a intenção do Live é registrada como fallback.
"""
import atexit
import json
from pathlib import Path
import queue
import re
import secrets
import subprocess
import threading
import time

VERSAO = 'oficina-debate-3'
VERSAO_BUSCA = 'oficina-escuta-3'
VERSAO_NEGOCIACAO = 'oficina-negociacao-1'
PRAZO_NEGOCIACAO_MS = 800
ATITUDES = ('esperar','preparar','esclarecer','sinalizar','intervir','retirar')
RESPOSTAS = ('ceder','breve','concluir')
TIPOS_ALVO = ('afirmacao','premissa','inferencia','conclusao','fonte','intencao',
              'compromisso','comportamento','indefinido')
GRAUS = ('baixa','media','alta','incerta')
ESTADOS_IMPRESSAO = ('provisoria','sustentada','revista','retirada')
FONTES = ('documento', 'dados', 'web', 'nenhuma')
ESTADOS = ('inicio', 'parcial', 'completa', 'prazo', 'em_curso')
ACOES_BUSCA = ('ouvir','consultar','esperar','aproveitar','cancelar','sinalizar','retirar')
PRAZOS = {'curto': 1500, 'medio': 4000, 'longo': 8000}
PAPEIS = ('produto', 'engenharia', 'qualidade', 'chief')
ACOES = ('ouvir', 'refinar', 'pedir', 'retirar', 'manter', 'reformular',
         'corrigir', 'esclarecer', 'rever', 'sustentar', 'ceder')
LIMITE = 5.0
BASE = Path(__file__).resolve().parent
_lock = threading.Lock()
_processo = None
_pendentes = {}


def _texto(v, tamanho):
    if isinstance(v, (str, int)) and not isinstance(v, bool):
        return str(v).strip()[:tamanho]
    return ''


POSTURAS = ('mantem','ajusta','muda','em_aberto','sem_avaliacao')

def parecer(x):
    if not isinstance(x,dict) or x.get('postura') not in POSTURAS:
        raise ValueError('Parecer desconhecido.')
    return dict(postura=x['postura'],posicao=_trecho(x.get('posicao',''),300),
                fundamento=_trecho(x.get('fundamento',''),300))

def vincular(e,memorias,atuais):
    """Uma cadeia por sessão e autor. Silêncio não apaga nem confirma uma tese."""
    a=e['autor']
    m=memorias.get(a)
    if 'continuidade' in e:raise ValueError('Memória reservada à sala.')
    if not m:return
    if m['autor']!=a:raise ValueError('Memória de outra área.')
    anterior=atuais.get(a)
    if anterior and anterior['turno']>e['turno']:raise ValueError('Turno antigo.')
    e['continuidade']=dict(autor=a,origem=m['origem'],versao=m['versao'],
        inicial=m['posicao'],pendencia=m['pendencia'],prioridade=m.get('prioridade',''),
        respostas=[r['texto'] for r in m['respostas']],anterior=anterior)
    if 'parecer' in e.get('hipotese',{}):
        if a=='chief':raise ValueError('O Chief não vota.')
        v=parecer(e['hipotese']['parecer'])
        if v['postura']!='sem_avaliacao' and (v['posicao'] or v['postura']=='em_aberto'):
            atuais[a]=dict(turno=e['turno'],**v)

def _memoria(e):
    m=e.get('continuidade')
    if not m:return {}
    if m['autor']!=e['autor'] or not m['versao'] or not m['origem']:raise ValueError()
    dados={k:_trecho(m[k],n) for k,n in [('autor',20),('origem',30),('versao',64),('inicial',350),('pendencia',230),('prioridade',200)]}
    dados['respostas']=[_trecho(x,240) for x in m['respostas'][-2:]]
    if m.get('anterior'):
        ant=m['anterior']
        if type(ant['turno'])!=int or not 1<=ant['turno']<=e['turno']:raise ValueError()
        dados['anterior']=dict(turno=ant['turno'],**parecer(ant))
    return {'continuidade':dados}

def _reduzir(e):
    """Projeção explícita. Não enviar o prontuário completo, SDP ou metadados."""
    if not isinstance(e, dict) or e.get('autor') not in PAPEIS:
        raise ValueError()
    if type(e.get('turno')) is not int or not 0 <= e['turno'] <= 200:
        raise ValueError()
    h, u = e['hipotese'], e['ultimo']
    if not isinstance(h, dict) or not isinstance(u, dict) or h.get('acao') not in ACOES:
        raise ValueError()
    if any(type(x) is not bool for x in (e['mao'], e['consulta'], h['material'], h['pronta'])):
        raise ValueError()
    argumentos = e.get('argumentos') or []
    if not isinstance(argumentos, list):
        raise ValueError()
    lista = [a for a in argumentos if isinstance(a, dict)]
    alvo = next((a for a in lista if a.get('id') == h.get('alvo')), None)
    recentes = lista[-4:]
    if alvo and alvo not in recentes:
        recentes.insert(0, alvo)
    voto = h.get('voto', 'fora')
    para = h.get('para', 'orador')
    if voto not in ('fora','concordo','discordo','ressalva','abstenção') or para not in (*PAPEIS,'ceo','orador'):
        raise ValueError()
    d = {
        'autor': e['autor'], 'turno': e['turno'], 'mao': e['mao'], 'consulta': e['consulta'],
        'objetivo': _texto(e.get('objetivo'), 300), 'papel': _texto(e.get('papel'), 280),
        'ultimo': {'autor': _texto(u.get('autor'), 20), 'turno': _texto(u.get('turno'), 4),
                   'texto': _texto(u.get('texto'), 950)},
        'argumentos': [{k: _texto(a.get(k), n) for k, n in
                        (('id', 24), ('autor', 20), ('tese', 225), ('movimento', 32), ('alvo', 24))}
                       for a in recentes],
        'sintese': _texto(e.get('sintese'), 400),
        'hipotese': {'acao': h['acao'], 'voto': voto, 'para': para, 'pronta': h['pronta'], 'material': h['material'],
                     'motivo': _texto(h.get('motivo'), 260), 'alvo': _texto(h.get('alvo'), 24),
                     'conteudo': _texto(h.get('conteudo'), 430)}
    }
    if 'aviso' in e:
        v=e['aviso']
        if ('pressao' in e or e['autor']=='chief' or e['autor']!=u['autor'] or e['turno']!=u['turno']
            or e['consulta'] or e['mao'] or 'parecer' in h or voto!='fora'
            or v['versao']!=e['continuidade']['versao'] or v['fonte']!=h['motivo']
            or h['acao'] not in ('rever','esclarecer','sustentar') or type(v['localizada']) is not bool):
            raise ValueError('Aviso fora da própria fala')
        d['aviso']=dict(versao=_trecho(v['versao'],64),fonte=_trecho(v['fonte'],160),localizada=v['localizada'])
    if 'pressao' in e:
        pr=e['pressao']
        if not isinstance(pr,dict) or e['consulta'] or e['autor']=='chief' or e['ultimo']['autor']==e['autor']:
            raise ValueError('Passagem inválida')
        if pr['intencao'] not in ('ouvir','pedir','manter','reformular','retirar','avaliar') or type(pr['em_curso']) is not bool:
            raise ValueError('Intenção inválida')
        d['pressao']=dict(intencao=pr['intencao'],em_curso=pr['em_curso'],ponto=_trecho(pr['ponto'],180),
                           ouvido=_trecho(pr['ouvido'],180),janela_ms=1100)
        if pr.get('pedido_anterior') is True:
            if e['mao'] or pr['intencao']!='avaliar' or pr['em_curso'] or h['acao']!='refinar':
                raise ValueError('Reavaliação fora de contexto')
            d['pressao']['pedido_anterior']=True
    d.update(_memoria(e))
    if 'parecer' in h:d['hipotese']['parecer']=parecer(h['parecer'])
    return d


def _ler(p):
    try:
        for linha in p.stdout:
            r = json.loads(linha)
            with _lock:
                q = _pendentes.pop((p, r['id']), None)
            if q:
                q.put(r)
    except (OSError, ValueError, TypeError, KeyError):
        pass
    finally:
        with _lock:
            for chave in [k for k in _pendentes if k[0] is p]:
                _pendentes.pop(chave).put({'erro': 'worker_indisponivel'})
        if p.poll() is None:
            p.terminate()


def _abrir():
    global _processo
    if _processo is not None and _processo.poll() is None:
        return _processo
    # Mesma instalação em Oficina-Viva-export/live ou private/praxis-oficinalivenativa.
    raiz = BASE.parent.parent
    python = raiz / 'private/decisions-runtime/bin/python'
    praxis = raiz / 'local/praxis-bootstrap'
    if not python.is_file() or not (praxis / 'decisions/providers.py').is_file():
        raise OSError('runtime indisponível')
    p = subprocess.Popen([str(python), '-I', '-B', '-u', str(BASE/'decisions_worker.py'), str(praxis)],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, text=True, encoding='utf-8', close_fds=True,
                         env={'HOME': str(Path.home()), 'PATH': '/usr/bin:/bin', 'LANG': 'en_US.UTF-8'})
    _processo = p
    threading.Thread(target=_ler, args=(p,), daemon=True).start()
    return p


@atexit.register
def fechar():
    p = _processo
    if p is not None and p.poll() is None:
        p.terminate()


def _consulta(id_, dados):
    payload = json.dumps({'id': id_, 'entrada': dados}, ensure_ascii=False, allow_nan=False)
    q = queue.Queue()
    with _lock:
        p = _abrir()
        chave = (p, id_)
        _pendentes[chave] = q
        try:
            p.stdin.write(payload+'\n')
            p.stdin.flush()
        except Exception:
            _pendentes.pop(chave, None)
            raise
    try:
        return q.get(timeout=LIMITE)
    finally:
        with _lock:
            _pendentes.pop(chave, None)


def _politica(d, r):
    """A API pondera. A camada local protege objeções e a autoria do agente."""
    h = d['hipotese']
    live = h['acao']
    a = r.get('escolha')
    material = h['material']
    ideia = bool(h['conteudo']) or live == 'esclarecer' and bool(h['motivo'])
    if 'aviso' in d:
        if not d['aviso']['localizada']:return 'ouvir','sem_fonte_verificada'
        if (r.get('origem')!='decisions' or r.get('abstencao') or not r.get('recibo')
            or a not in ('rever','sustentar','esclarecer') or not h['pronta'] or not material
            or not h['conteudo'] or not h['motivo'] or not isinstance(r.get('escore'),(float,int))
            or r['escore']<.5):
            return 'ouvir','sem_impacto_confirmado'
        return 'avisar','nova_informacao'
    if 'pressao' in d:
        if r.get('origem')!='decisions' or r.get('abstencao') or a not in ACOES:
            return 'refinar','incerteza_na_passagem'
        if d['mao'] and a=='retirar' and d['pressao']['intencao']=='retirar':
            return 'retirar','pedido_superado'
        if d['pressao'].get('pedido_anterior') and ideia and a=='pedir' and r.get('recibo'):
            return 'pedir','pedido_reconfirmado'
        if a in ('manter','pedir') and ideia and d['pressao']['intencao'] in ('pedir','manter'):
            return ('manter' if d['mao'] else 'pedir'),'vez_disponivel'
        return 'refinar','reavaliar_com_audio_final'
    if r.get('abstencao') or a not in ACOES:
        a = live
    if d['autor'] == 'chief' and live in ('ouvir','pedir'):
        if live == 'ouvir' or not h['pronta'] or not ideia:
            return 'ouvir', 'consulta_sem_proposta'
        return ('pedir' if a not in ('ouvir','retirar','refinar') else 'ouvir'), 'avaliar_consulta'
    if d['consulta'] and h['voto'] in ('discordo','ressalva') and live in ('ouvir','retirar'):
        return 'refinar', 'explicitar_ressalva'
    if live in ('corrigir', 'rever', 'esclarecer') and (material or h['pronta']) and ideia:
        return (live if h['pronta'] else 'refinar'), 'evidencia_do_agente'
    # Baixo impacto e intenção de reiterar, sem abrir mão de correções ou revisões.
    if (not material and live in ('pedir','manter','sustentar','reformular') and
            r.get('origem')=='decisions' and r.get('escolha') in ('ouvir','retirar') and
            isinstance(r.get('escore'),(int,float)) and r['escore']<=0.08 and
            (not d['consulta'] or h['voto']=='concordo')):
        return ('retirar' if d['mao'] else 'ouvir'), 'sem_impacto_novo'
    if material and live not in ('ouvir', 'retirar') and a in ('ouvir', 'retirar', 'ceder'):
        return (live if h['pronta'] and ideia else 'refinar'), 'ressalva_material'
    if live in ('ouvir','retirar'):
        if material or (a == 'refinar' and (r.get('escore') or 0) >= .75):
            return 'refinar', 'reavaliar_omissao'
        return ('retirar' if d['mao'] else 'ouvir'), 'sem_contribuicao'
    if a not in ('ouvir', 'retirar') and (not ideia or not h['pronta']):
        return 'refinar', 'revisar_antes_de_falar'
    # Uma classificação externa não atribui admissão de erro, concessão ou
    # posicionamento a um agente que não os formulou.
    if a in ('corrigir', 'esclarecer', 'rever', 'ceder', 'sustentar') and live != a:
        return 'refinar', 'reavaliar_postura'
    if a == 'pedir' and d['mao']:
        a = 'manter'
    if a in ('manter', 'reformular') and not d['mao']:
        a = 'pedir'
    if a in ('retirar', 'ouvir'):
        a = 'retirar' if d['mao'] else 'ouvir'
    return a, 'hipotese_live' if r.get('abstencao') else 'ponderacao'


def _pedir(uid, d, base):
    try:
        r = _consulta(uid, d)
    except queue.Empty:
        r = {'erro':'tempo_excedido'}
    except (OSError, ValueError, RuntimeError):
        r = {'erro':'worker_indisponivel'}
    if not isinstance(r,dict):
        base['erro'] = 'resposta_invalida'
    elif r.get('erro'):
        base['erro'] = r['erro']
    elif r.get('id') == uid and r.get('origem') == 'decisions':
        base.update(r)
    else:
        base['erro'] = 'resposta_invalida'


def decidir(entrada):
    inicio = time.monotonic()
    uid = secrets.token_hex(12)
    base = dict(id=uid, versao=VERSAO, origem='fallback', modelo=None, abstencao=True,
                confianca=None, escore=None, custo_usd=None, escolha=None, acao='ouvir')
    try:
        d = _reduzir(entrada)
    except (ValueError, KeyError, TypeError):
        return dict(base, ms=0, motivo='entrada_invalida', erro='entrada_invalida')
    _pedir(uid,d,base)
    base['acao'], base['motivo'] = _politica(d, base)
    base['ms'] = round((time.monotonic()-inicio)*1000)
    return base


def _trecho(v, limite):
    if not isinstance(v,str) or re.search(
            r'(?i)(?:a=ice-(?:pwd|ufrag):|\bBearer\s+|\bsk-[\w-]{16,}|BEGIN [A-Z ]*PRIVATE KEY)',v):
        raise ValueError()
    return ' '.join(v.split())[:limite]


def _impressao(i):
    """Projeção de uma impressão. Não inferir a identidade ou a intenção do alvo."""
    if not isinstance(i,dict):
        raise ValueError('Impressão inválida.')
    dados={}
    for chave, opcoes in (('tipo',TIPOS_ALVO),('proposta',ATITUDES),('estado',ESTADOS_IMPRESSAO),
                          ('certeza',GRAUS),('confianca',GRAUS),('urgencia',GRAUS)):
        if i.get(chave) not in opcoes:
            raise ValueError('Dimensão de impressão inválida.')
        dados[chave]=i[chave]
    for chave, tamanho in (('alvo',180),('posicao',180),('evidencia',240),('alternativa',180),
                           ('revisaria',180),('janela',160),('perda',180)):
        dados[chave]=_trecho(i[chave],tamanho)
    if set(i)!=set(dados) or not all(dados[k] for k in ('alvo','posicao','evidencia')):
        raise ValueError('Impressão sem alvo, posição ou evidência.')
    return dados


def _identificador(x):
    if not isinstance(x,str) or not re.fullmatch('[a-f0-9]{24}',x):
        raise ValueError('Referência inválida.')
    return x


def _porcao(e):
    if type(e['fragmento']) is not int or not 1<=e['fragmento']<=100:
        raise ValueError('Trecho sem posição.')
    return dict(fragmento=e['fragmento'],impressao=_impressao(e['impressao']))


def _observacao(e):
    """Dados mínimos do ouvinte e do próprio pedido. Nunca encaminha URLs de execução ou SDP."""
    if not isinstance(e,dict) or 'trecho' not in e:
        raise ValueError()
    autor, orador, turno = e['autor'], e['orador'], e['turno']
    estado, fonte = e.get('estado','inicio'), e.get('fonte','nenhuma')
    mao, fila, parciais = e.get('mao',False), e.get('fila',[]), e.get('parciais',[])
    if (autor not in PAPEIS or orador not in (*PAPEIS,'ceo') or orador==autor or
            type(turno) is not int or not 1<=turno<=200 or
            estado not in ESTADOS or fonte not in FONTES or type(mao) is not bool or
            not isinstance(fila,list) or len(fila)>5 or any(x not in (*PAPEIS,'ceo') for x in fila)
            or not isinstance(parciais,list) or any(not isinstance(x,str) for x in parciais)):
        raise ValueError()
    teto, gasto = e.get('prazo_ms',4000), e.get('decorrido_ms',0)
    if type(teto) is not int or type(gasto) is not int or min(teto,gasto)<0:
        raise ValueError()
    teto = min(teto,8000)
    saldo = max(0,teto-gasto)
    restante = e.get('restante_ms',saldo)
    if type(restante) is not int or restante<0:
        raise ValueError()
    textos = {k:_trecho(e.get(k,''), tamanho) for k,tamanho in
              [('trecho',440),('objetivo',320),('papel',220),('pergunta',280),('condicao',260)]}
    if 'impressao' in e:
        if not textos['trecho']:
            raise ValueError('Impressão sem escuta.')
        textos.update(_porcao(e))
        if e.get('anterior'):
            textos['anterior']=_identificador(e['anterior'])
            textos['impressao_anterior']=_impressao(e['impressao_anterior'])
    return dict(autor=autor,turno=turno,orador=orador,mao=mao,fila=fila,fonte=fonte,
                estado=estado,prazo_ms=teto,decorrido_ms=min(gasto,720000),
                restante_ms=0 if estado=='prazo' else min(saldo,restante),
                parciais=[_trecho(x,320) for x in parciais[-4:] if x],**textos,**_memoria(e))


def _politica_atitude(d,r):
    i=d['impressao']
    a=r.get('atitude_escolhida')
    if r.get('superada'):
        return 'esperar','impressao_superada'
    if (r.get('origem')!='decisions' or r.get('abstencao_atitude') is not False
            or not r.get('recibo') or a not in ATITUDES):
        return 'esperar','sem_parecer_de_atitude'
    if i['estado']=='retirada' or i['proposta']=='retirar':
        return 'retirar','retirada_do_autor'
    if a=='intervir':
        if i['proposta']!='intervir':
            return i['proposta'],'sem_pedido_do_ouvinte'
        if not i['janela'] or not i['perda'] or d['orador'] not in PAPEIS:
            return 'preparar','sem_janela_ou_perda'
    return a,'atitude_avaliada'


def _politica_busca(d, r):
    """Limita efeitos sem fabricar interesse, estender o prazo ou votar durante a fala."""
    a, f = r.get('escolha'), r.get('fonte_escolhida')
    prazo = PRAZOS.get(r.get('prazo_escolhido'))
    def sem(motivo):
        return 'ouvir','nenhuma',0,motivo
    if r.get('origem')!='decisions' or r.get('abstencao',True):
        return sem(r.get('erro','abstencao'))
    if a not in ACOES_BUSCA or f not in FONTES or prazo is None:
        return sem('resposta_invalida')
    ativo = d['estado'] in ('parcial','em_curso')
    restante = d['restante_ms']
    if a=='consultar':
        if d['estado']!='inicio':
            return sem('nao_reiniciar')
        if not d['pergunta'] or f=='nenhuma':
            return sem('sem_pergunta_ou_fonte')
        if f=='web' and d['fonte']!='web':
            return sem('web_nao_solicitada')
        limite = min(prazo,restante)
        if not limite:
            return sem('sem_prazo')
        return a,f,limite,'consulta_proposta'
    if a=='esperar':
        if not ativo or not restante:
            return sem('sem_espera_disponivel')
        return a,d['fonte'],min(prazo,restante),'aguardar_resultado'
    if a=='aproveitar' and not any(d['parciais']):
        return sem('sem_resultado')
    if a=='cancelar' and not ativo:
        return sem('sem_tarefa_ativa')
    if a=='sinalizar' and d['autor']=='chief':
        return sem('facilitador_sem_fila')
    return a,d['fonte'] if a in ('cancelar','aproveitar') else 'nenhuma',0,'escolha_api'


def investigar(entrada):
    inicio = time.monotonic()
    uid = secrets.token_hex(12)
    base = dict(id=uid,versao=VERSAO_BUSCA,origem='fallback',modelo=None,abstencao=True,
                confianca=None,custo_usd=None,escolha=None,fonte_escolhida=None,prazo_escolhido=None,
                recibo=None,evidencia_sha256=None,acao='ouvir',fonte='nenhuma',prazo_ms=0)
    try:
        d = _observacao(entrada)
    except (ValueError, KeyError, TypeError):
        return dict(base, ms=0,motivo='entrada_invalida',erro='entrada_invalida')
    _pedir(uid,d,base)
    base['acao'],base['fonte'],base['prazo_ms'],base['motivo'] = _politica_busca(d,base)
    if 'impressao' in d:
        base.setdefault('abstencao_atitude',True)
        base.setdefault('atitude_escolhida',None)
        base.setdefault('confianca_atitude',None)
        base['atitude'],base['motivo_atitude']=_politica_atitude(d,base)
    base['ms'] = round((time.monotonic()-inicio)*1000)
    return base


def _negociacao(e):
    """O pedido é uma intenção do ouvinte, nunca uma autorização de áudio."""
    a,s=e['autor'],e['solicitante']
    fila=e.get('fila',[])
    if (a not in PAPEIS or s not in PAPEIS or a==s or type(e['turno']) is not int
            or not 1<=e['turno']<=40 or not isinstance(fila,list) or len(fila)>5
            or any(x not in (*PAPEIS,'ceo') for x in fila)):
        raise ValueError('Titular, solicitante ou fila inválidos.')
    d=dict(autor=a,solicitante=s,turno=e['turno'],pedido=_identificador(e['pedido']),
           fila=fila,objetivo=_trecho(e['objetivo'],320),retomada=_trecho(e['retomada'],320),
           **_porcao(e),**_memoria(e))
    if not d['retomada'] or d['impressao']['proposta']!='intervir':
        raise ValueError('Sem referência ao ponto ou ao pedido.')
    return d


def _politica_negociacao(d,r):
    if r.get('superada'):
        return 'manter','pedido_superado'
    if r['ms']>PRAZO_NEGOCIACAO_MS:
        return 'manter','prazo_excedido'
    if (r.get('origem')!='decisions' or r.get('abstencao') is not False
            or not r.get('recibo') or r.get('escolha') not in RESPOSTAS):
        return 'manter','sem_parecer_do_titular'
    return r['escolha'],'resposta_do_titular'


def negociar(entrada):
    inicio=time.monotonic()
    uid=secrets.token_hex(12)
    base=dict(id=uid,versao=VERSAO_NEGOCIACAO,origem='fallback',modelo=None,abstencao=True,
              confianca=None,custo_usd=None,escolha=None,recibo=None,evidencia_sha256=None,
              acao='manter',pedido=entrada['pedido'])
    d=_negociacao(entrada)
    _pedir(uid,d,base)
    base['ms']=round((time.monotonic()-inicio)*1000)
    base['acao'],base['motivo']=_politica_negociacao(d,base)
    return base

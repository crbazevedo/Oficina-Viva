"""Portas locais da deliberação, chamadas em memória e sem servidor."""
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from contextvars import copy_context
from copy import deepcopy
import queue
import json
import threading

if __package__:
    from . import ponderar, pesquisa, decisions_worker, consenso
else:
    import ponderar, pesquisa, decisions_worker, consenso


def localizar(pre,fonte):
    def normal(t):return ' '.join(t.casefold().split())
    ref=normal(fonte)
    if any(c['id']==ref for c in pre.get('comentarios',[])):return True
    return len(ref)>=15 and any(ref in normal(v['texto']) for k in ('secoes','comentarios') for v in pre.get(k,[]))

def iniciar_impressao(d,e):
    if 'impressao_anterior' in e or 'hipotese' in e:
        raise ValueError('Campos reservados.')
    if 'impressao' not in e:
        if e.get('anterior'):raise ValueError('Revisão sem impressão.')
        return None
    anterior=e.get('anterior')
    if anterior:
        antes=d['impressoes'][ponderar._identificador(anterior)]
        if antes['autor']!=e['autor'] or antes['turno']>e['turno']:
            raise ValueError('Revisão de outro autor ou futura.')
        e['impressao_anterior']=antes['impressao']
    dados=ponderar._observacao(e)
    i=dados['impressao']
    chave=(e['autor'],e['turno'],i['tipo'],i['alvo'].casefold())
    referencias=d.setdefault('versoes_impressao',{})
    ordem=(dados['fragmento'],d['avals'])
    # A ordem do áudio tem precedência sobre a ordem de chegada das respostas.
    referencias[chave]=max(referencias.get(chave,ordem),ordem)
    if anterior:
        antes['revista']=True
    return dict(chave=chave,ordem=ordem,autor=dados['autor'],orador=dados['orador'],
                turno=dados['turno'],fragmento=dados['fragmento'],impressao=i)


def vigente(d,item):
    return (not item.get('revista') and
            d['versoes_impressao'][item['chave']]==item['ordem'] and
            d['turno_observado']==item['turno'])


def registrar_impressao(d,item,r):
    if not vigente(d,item):
        r.update(superada=True,atitude='esperar',motivo_atitude='impressao_superada')
    d.setdefault('impressoes',{})[r['id']]=dict(item,atitude=r['atitude'])


def iniciar_negociacao(d,e):
    if set(e)-{'autor','solicitante','turno','pedido','objetivo','retomada','fila'}:
        raise ValueError('A impressão do pedido é vinculada pela sala.')
    item=d['impressoes'][ponderar._identificador(e['pedido'])]
    if (item['atitude']!='intervir' or item.get('negociada') or not vigente(d,item)
            or e['turno']!=item['turno'] or e['autor']!=item['orador']
            or e['solicitante']!=item['autor']):
        raise ValueError('Pedido não elegível.')
    e.update(impressao=item['impressao'],fragmento=item['fragmento'])
    ponderar.vincular(e,d['memorias'],d['atuais'])
    ponderar._negociacao(e)
    item['negociada']=True
    return item


class MesaDecisions:
    """Uma instância por contexto isolado. Não possui cliente de rede."""
    def __init__(self,enviar,objetivo,*,preleitura=None,memorias=None,limite=220,gerar=None,
                 simulado=True):
        if not callable(enviar) or not isinstance(objetivo,str) or not objetivo.strip():
            raise ValueError('configuracao')
        if type(limite) is not int or not 0<=limite<=360:
            raise ValueError('limite')
        self.enviar=enviar
        self.gerar=gerar
        self.simulado=simulado
        self.lock=threading.RLock()
        self.pool=ThreadPoolExecutor(max_workers=4,thread_name_prefix='decisions-bancada')
        self.d=dict(memorias=deepcopy(memorias or {}),atuais={},avals=0,limite=limite,objetivo=objetivo,
                    ctx={'preleitura':deepcopy(preleitura or {'secoes':[],'comentarios':[]})},
                    tarefas={},permissoes={},contrastes=set())

    def _consultar(self,uid,dados):
        # Cada resultado pertence a uma única invocação. Um retorno após o
        # prazo não muda a intenção nem a escolha do próximo participante.
        f=self.pool.submit(copy_context().run, decisions_worker.consultar, uid, dados, self.enviar,
                           simulado=self.simulado)
        try:
            return f.result(timeout=ponderar.LIMITE)
        except TimeoutError:
            f.cancel()
            raise queue.Empty from None

    def fechar(self):
        self.pool.shutdown(wait=False, cancel_futures=True)
        with self.lock:
            for tarefa in self.d['tarefas'].values():
                tarefa.cancelar()

    def post(self, rota, corpo):
        """Recebe chamadas virtuais no mesmo formato do controlador JS."""
        d=self.d
        if not isinstance(corpo,dict):
            raise ValueError('corpo')
        tamanho=len(json.dumps(corpo,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode())
        if tamanho>(44000 if rota=='/contrastar' else 16384):
            raise ValueError('tamanho')
        if rota=='/pesquisa':
            return pesquisa.atender(d,corpo,self.lock)
        entrada=deepcopy(corpo['entrada'])
        if rota=='/contrastar':
            if entrada['versao']!=d['ctx']['preleitura']['versao']:
                raise ValueError('versao')
            chave=entrada['turno'],entrada['fase']
            if not 1<=chave[0]<=24 or chave[1] not in ('consulta','votos'):
                raise ValueError('etapa')
            with self.lock:
                if chave in d['contrastes'] or len(d['contrastes'])>=8:
                    raise ValueError('repeticao')
                d['contrastes'].add(chave)
            entrada['prioridade']=(d['memorias'].get('chief') or {}).get('prioridade') or ''
            return consenso.avaliar(entrada,self.gerar,simulado=self.simulado)
        if rota not in ('/ponderar','/investigar','/negociar'):
            raise ValueError('rota')
        if (entrada['autor'] not in ponderar.PAPEIS or entrada['objetivo']!=d['objetivo'] or
            type(entrada['turno']) is not int or not 1<=entrada['turno']<=40):
            raise ValueError('escopo')
        investigar=rota=='/investigar'
        negociar=rota=='/negociar'
        if investigar!=('trecho' in entrada) or negociar!=('pedido' in entrada):
            raise ValueError('formato')
        item=None
        with self.lock:
            if d['avals']>=d['limite']:
                raise ValueError('limite')
            if 'aviso' in entrada:
                if investigar or negociar or 'parecer' in entrada['hipotese']:
                    raise ValueError('aviso')
                entrada['aviso']['localizada']=localizar(d['ctx']['preleitura'],entrada['aviso']['fonte'])
            if negociar:
                item=iniciar_negociacao(d,entrada)
            else:
                if investigar and 'hipotese' in entrada:
                    raise ValueError('hipotese')
                ponderar.vincular(entrada,d['memorias'],d['atuais'])
                if investigar:
                    item=iniciar_impressao(d,entrada)
            d['avals']+=1
            d['turno_observado']=max(entrada['turno'],d.get('turno_observado',0))
        acao=ponderar.negociar if negociar else ponderar.investigar if investigar else ponderar.decidir
        res=acao(entrada,self._consultar)
        res['simulado']=self.simulado
        with self.lock:
            if investigar and res['origem']=='decisions' and res['acao']=='consultar' and not res.get('abstencao'):
                d['permissoes'][res['id']]=dict(autor=entrada['autor'],turno=entrada['turno'],
                    pergunta=entrada['pergunta'],contas=[s[:90] for s in entrada.get('contas',[])[:4]
                         if isinstance(s,str)],prazo_ms=res['prazo_ms'],fonte=res['fonte'])
            if negociar and not vigente(d,item):
                res.update(superada=True,acao='manter',motivo='pedido_superado')
            if investigar and item:
                registrar_impressao(d,item,res)
        return res

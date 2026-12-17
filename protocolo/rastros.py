"""Instrumentação privada para o conselho. Registro só de campos definidos."""
import os,time,threading,hashlib,json,uuid
from datetime import datetime,timezone
from .mesa import Mesa

def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
class Registrada(Mesa):
    def __init__(self,pasta,*args,**kwargs):
        self.destino_log=pasta/'eventos.jsonl'
        self.serializar=threading.Lock()
        self.incidente=False
        super().__init__(pasta,*args,**kwargs)
        self.inferir=self.modelo
        self.modelo=self.observar
        self.registrar('abertura',versao=self.m['versao'],seq=self.m['seq'],estado=self.m['fase'])
    def registrar(self,tipo,**dados):
        try:
            with self.serializar:
                obj=dict(tipo=tipo,utc=datetime.now(timezone.utc).isoformat(timespec='milliseconds'),monotonic_ns=time.monotonic_ns(),**dados)
                data=(json.dumps(obj,ensure_ascii=False,separators=(',',':'))+'\n').encode()
                fd=os.open(self.destino_log,os.O_WRONLY|os.O_CREAT|os.O_APPEND|os.O_NOFOLLOW,0o600)
                try:
                    if os.write(fd,data)!=len(data):raise OSError('Gravação parcial')
                finally:os.close(fd)
        except (OSError,TypeError,ValueError):
            if not self.incidente:print('Falha no registro de observação da mesa.',flush=True)
            self.incidente=True
    def _salvar(self):
        super()._salvar()
        m=self.m
        self.registrar('estado_gravado',seq=m['seq'],fase=m['fase'],topico=m['atual'],rodada=m['rodada'],
            cultura=m['cultura']['revisao'],autor=(m['falando'] or {}).get('autor'),fala=(m['falando'] or {}).get('id'),
            fila=[i['autor'] for i in m['fila']],escuta={i['autor']:i.get('escuta') for i in m['fila']},
            revisoes=len(m.get('revisoes',[])),estados={i['id']:i['estado'] for i in m['agentes']},
            bloqueios=list(m.get('bloqueios',{})),eventos=len(m['eventos']),falas=len(m['falas']),
            sinteses=len(m['secretaria']['versoes']),leitura=m['secretaria']['fecho']['estado'],
            abertura=m['secretaria']['abertura']['estado'],tarefas={t['id']:t['status'] for t in m['secretaria']['tarefas']},
            prazo=m['prazo'],extensao=m['extensao'],erro=bool(m['erro']),chamadas=m['chamadas'])
    def _registrar_revisao(self,revisao,metricas):
        campos={k:revisao[k] for k in ('autor','orador','fala','acao','fonte')}
        self.registrar('revisao_fila',seq=self.m['seq'],**campos,**metricas)
    def observar(self,acao,autor,ctx):
        ref=uuid.uuid4().hex
        m=ctx['mesa']
        par=dict(chamada=ref,acao=acao,autor=autor,seq=m['seq'],topico=m['atual'],rodada=m['rodada'])
        if acao=='reconsiderar':par['fala']=ctx['escuta']['fala']['id']
        self.registrar('modelo_inicio',**par,sha_contexto=digest(ctx),saldo=m['restante'])
        t=time.monotonic()
        try:r=self.inferir(acao,autor,ctx)
        except Exception as e:
            self.registrar('modelo_erro',**par,duracao_ms=round((time.monotonic()-t)*1000),classe=type(e).__name__)
            raise
        resposta=r.get('acao')
        if acao=='reconsiderar' and resposta not in ('manter','reformular','retirar'):resposta=None
        self.registrar('modelo_fim',**par,duracao_ms=round((time.monotonic()-t)*1000),sha_retorno=digest(r),
           resposta=resposta,tamanho=len(r.get('texto','')),proposta=bool(r.get('proposta')),bloqueio=bool(r.get('bloqueio')))
        return r
    def comando(self,x):
        op=x.get('comando')
        if op not in ('preparar','cultura','executivo','iniciar','retomar','pausar','escutar','fim_audio','ouvido','falar','moderar','decidir','encerrar'):op='outro'
        ref=uuid.uuid4().hex
        self.registrar('pedido',pedido=ref,op=op,seq=x.get('seq') if type(x.get('seq')) is int else None)
        try:d=super().comando(x)
        except Exception as ex:
            self.registrar('recusa',pedido=ref,op=op,classe=type(ex).__name__)
            raise
        self.registrar('aceite',pedido=ref,op=op,seq=d.get('seq',self.m['seq']))
        return d

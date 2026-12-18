"""Fontes de leitura da sessão. A busca é local mesmo quando a página é pública.

Apenas URLs cadastradas saem do Mac. Nenhuma expressão do conselho vira um
termo de busca externo. Um processo de rede em andamento é interrompível.
"""
from html.parser import HTMLParser
from pathlib import Path
import json, re, secrets, subprocess, threading, time, unicodedata
from hashlib import sha256

PAGINAS=(
    'https://pt.wikipedia.org/wiki/Lei_de_Amdahl',
    'https://en.wikipedia.org/wiki/Speedup',
    'https://pt.wikipedia.org/wiki/Computa%C3%A7%C3%A3o_paralela',
)
def palavras(s):
    normal=unicodedata.normalize('NFKD',s.lower()).encode('ascii','ignore').decode()
    return set(re.findall(r'[a-z]{4,}|[0-9]+',normal))

def resumo(s):
    return ' '.join(str(s).split())[:380]

class Texto(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ps=[];self.partes=None
    def handle_starttag(self, tag, attrs):
        if tag=='p':self.partes=[]
        elif tag in ('script','style'):self.partes=None
    def handle_data(self,d):
        if self.partes is not None:self.partes.append(d)
    def handle_endtag(self,tag):
        if tag=='p' and self.partes is not None:
            if len(''.join(self.partes))>45:self.ps.append(''.join(self.partes))
            self.partes=None

def web(url,job):
    if url not in PAGINAS:raise ValueError()
    p=subprocess.Popen(['/usr/bin/curl','-q','--proto','=https','--fail','--silent','--max-time','3',
        '--max-filesize','1000000','-A','OficinaViva/1.0 (research on parallel computing)',url],
        stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
        env={'PATH':'/usr/bin:/bin'})
    try:
        while True:
            if not job.vivo():
                p.kill();return []
            try:
                out,_=p.communicate(timeout=.08)
                break
            except subprocess.TimeoutExpired:pass
        if p.returncode or len(out)>1000000:return []
        doc=Texto();doc.feed(out.decode('utf8','replace'))
        return doc.ps
    finally:
        if p.poll() is None:p.kill()
        p.wait()
        p.stdout.close()

def linhas(ctx,fonte):
    pre=ctx['preleitura']
    if fonte=='dados':
        dados=pre.get('dados',{})
        for chave,info in dados.items():
            yield 'dados/'+str(chave)[:45],json.dumps(info,ensure_ascii=False,separators=(',',':'))
        if dados:return
    for s in pre['secoes']:
        if fonte=='documento' or re.search(r'\d',s['texto']):
            yield 'secao/'+s['id'],s['texto']
    if fonte=='documento':
        for c in pre['comentarios']:
            if c.get('texto'):yield 'comentario/'+c['id'],c['texto']

class Tarefa:
    def __init__(self,ctx,autor,turno,pergunta,fonte,prazo_ms):
        if fonte not in ('documento','dados','web') or type(prazo_ms) is not int or not 0<prazo_ms<=8000:raise ValueError()
        self.id=secrets.token_hex(12);self.autor=autor;self.turno=turno
        self.fonte=fonte;self.contas=[];self.ctx=ctx;self.termos=palavras(pergunta[:260])
        self.inicio=time.monotonic();self.prazo=prazo_ms
        self.estado='em_curso';self.resultados=[];self.cv=threading.Condition()
        self.thread=threading.Thread(target=self._executar,daemon=True)
    def tempo(self):
        return int(1000*(time.monotonic()-self.inicio))
    def vivo(self):
        with self.cv:
            if self.estado=='em_curso' and self.tempo()>=self.prazo:self._terminar('prazo')
            return self.estado=='em_curso'
    def _terminar(self,estado):
        with self.cv:
            if self.estado=='em_curso':self.estado=estado
            self.cv.notify_all()
    def cancelar(self):
        self._terminar('cancelada')
    def publicar(self,ref,texto):
        with self.cv:
            if not self.vivo() or len(self.resultados)>=4:return
            trecho=resumo(texto)
            self.resultados.append(dict(ref=ref[:120],texto=trecho,
                sha256=sha256(trecho.encode()).hexdigest()))
            self.cv.notify_all()
    def ler(self,desde=0,espera=0):
        with self.cv:
            t=time.monotonic()+min(.5,max(0,espera/1000))
            while self.vivo() and len(self.resultados)<=desde and time.monotonic()<t:
                self.cv.wait(min((self.prazo-self.tempo())/1000,t-time.monotonic()))
            return dict(id=self.id,autor=self.autor,turno=self.turno,fonte=self.fonte,
                        estado=self.estado,prazo_ms=self.prazo,decorrido_ms=self.tempo(),
                        resultados=list(self.resultados))
    def _executar(self):
        def pontos(s):return len(self.termos & palavras(s))
        try:
            if self.fonte=='web':
                for url in sorted(PAGINAS,key=pontos,reverse=True):
                    if not self.vivo():break
                    ps=web(url,self)
                    if ps:
                        p=max(ps,key=pontos)
                        if pontos(p):self.publicar(url,' '.join(p.split()[:24]))
            else:
                if self.fonte=='dados':
                    for i,expr in enumerate(self.contas):
                        try:self.publicar('calculo/'+str(i+1),expr+' = '+calcular(expr))
                        except (ValueError,ArithmeticError,SyntaxError):continue
                itens=sorted(linhas(self.ctx,self.fonte),key=lambda x:pontos(x[1]),reverse=True)
                for ref,s in itens[:4]:
                    if not self.vivo():break
                    if self.fonte=='dados' or pontos(s):self.publicar(ref,s)
            if self.vivo():self._terminar('completa')
        except Exception:self._terminar('falha')

def atender(d,req,pasta,lock):
    """Vincular cada início a uma autorização concreta de Decisions da mesma área."""
    op=req['op']
    with lock:
        if op=='iniciar':
            r=d['permissoes'].pop(req['decisao'])
            if r['autor']!=req['autor'] or r['turno']!=req['turno']:raise ValueError()
            obj=Tarefa(d['ctx'],r['autor'],r['turno'],r['pergunta'],r['fonte'],r['prazo_ms'])
            if any(t.autor==obj.autor and t.vivo() for t in d['tarefas'].values()):raise ValueError()
            obj.contas=r.get('contas',[])
            d['tarefas'][obj.id]=obj
            obj.thread.start()
        else:
            obj=d['tarefas'][req['tarefa']]
            if obj.autor!=req['autor'] or obj.turno!=req['turno']:raise ValueError()
    if op=='cancelar':obj.cancelar()
    elif op not in ('iniciar','ler'):raise ValueError()
    resposta=obj.ler(int(req.get('desde',0)),int(req.get('espera',0)))
    with lock:
        with (pasta/'pesquisas.jsonl').open('a') as f:
            f.write(json.dumps(dict(op=op,resposta=resposta),ensure_ascii=False)+'\n')
    return resposta

def calcular(expressao):
    """Aritmética do próprio ouvinte. Sem eval, nomes, potências ou chamadas."""
    import ast
    from fractions import Fraction
    if len(expressao)>90 or not re.fullmatch(r'[0-9 +*/().,-]+',expressao):raise ValueError()
    expr=expressao.replace(',','.').strip()
    if not expr or re.search(r'\d{13}|\*\*|//',expr):raise ValueError()
    def resolver(t):
        if isinstance(t,ast.Constant) and type(t.value) in (int,float):
            return Fraction(ast.get_source_segment(expr,t))
        if isinstance(t,ast.BinOp) and type(t.op) in (ast.Add,ast.Sub,ast.Mult,ast.Div):
            x,y=resolver(t.left),resolver(t.right)
            if isinstance(t.op,ast.Add):return x+y
            if isinstance(t.op,ast.Sub):return x-y
            if isinstance(t.op,ast.Mult):return x*y
            return x/y
        if isinstance(t,ast.UnaryOp) and isinstance(t.op,ast.USub):return -resolver(t.operand)
        raise ValueError()
    return format(float(resolver(ast.parse(expr,mode='eval').body)),'.12g')

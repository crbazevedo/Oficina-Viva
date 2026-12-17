"""Sala privada do Mac. A chave continua no helper da Oficina. Só o modo de voz usa a rede."""
from contexto import *
import os,sys,time,threading,secrets,subprocess,collections,traceback
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import desafio
ORIGEM='http://127.0.0.1:18763'
VIVA=BASE.parent/'estudio'
REG=BASE/'registros'
lock=threading.RLock()
calls=collections.deque()
active={}
def gravar(p,o):
    tmp=p.with_suffix('.tmp')
    tmp.write_text(serial(o))
    tmp.replace(p)
def ler(p):return json.loads(p.read_bytes())
def pasta(uid):
    if not isinstance(uid,str) or not re.fullmatch('[a-f0-9]{24}',uid):raise ValueError()
    return REG/uid
def iniciou(uid):
    d=active[uid]
    if time.monotonic()-d['t']>1200:raise ValueError()
    return d
def sdp(cfg,offer):
    if not isinstance(offer,str) or len(offer)>42000 or not offer.startswith('v=0\r\n') or '\nm=video' in offer or not all(s in offer for s in ['a=fingerprint:','a=ice-ufrag:','m=application ','m=audio ']):raise ValueError()
    args=serial(dict(session=cfg,sdp=offer)).encode()
    if len(args)>76000:raise ValueError('Pauta muito longa')
    out=subprocess.run([str(VIVA/'OficinaChaves'),'chamada'],input=args,capture_output=True,env={'PATH':'/usr/bin:/bin','HOME':str(Path.home()),'LANG':'en_US.UTF-8'},timeout=38)
    r=json.loads(out.stdout or b'{}')
    if r.get('status') not in (200,201) or not r.get('sdp','').startswith('v=0'):raise RuntimeError("Conexão Live recusada. Código "+str(r.get('status',0)))
    return r['sdp']
def corrigir(p,ev):
    def respostas(tipo):
        q=[e for e in ev if e['tipo']==tipo]
        if len(q)!=4:raise ValueError()
        return {e['autor']:{k:e[k] for k in ('codigo','vence','diferenca')} for e in q}
    try:
        result=desafio.verificar(p,respostas('resposta_sonda'))
        result['controle']=respostas('controle')=={k:dict(codigo='',vence='',diferenca=0) for k in PAPEIS}
        for e in ev:
            if e['tipo'] not in ('controle','resposta_sonda'):continue
            neg=e['tipo']=='controle'
            campos=all(type(e.get(k)) is int and e[k]==(0 if neg else result['gabarito'][k]) for k in ('azul','verde'))
            if neg:result['controle'] &= campos
            else:result['por_papel'][e['autor']] &= campos
        result['ok']=bool(result['ok'] and result['controle'] and all(result['por_papel'].values()))
        return result
    except (ValueError,KeyError,OSError,TypeError):return dict(ok=False,controle=False,gabarito={},por_papel={})
def concluir(p,ev,d):
    import revisao
    prova=corrigir(p,ev)
    gravar(p/'eventos.json',ev)
    gravar(p/'prova.json',prova)
    parecer=revisao.conferir(ev,prova)
    # Confrontar a identidade das sessões com o contexto que saiu do servidor.
    for e in ev:
        if e.get('tipo')=='sessao':
            c=d['cfg'].get(e.get('autor'),{})
            if e.get('hash')!=digest(c.get('instructions','')):
                parecer['ok']=False
                parecer['falhas'].append('O contexto inicial não confere com a conexão.')
    if ev[0].get('modo')!=d['modo'] or not d['passou']:
        parecer['ok']=False
        parecer['falhas'].append('Não houve liberação válida para este modo.')
    if parecer['ok']:
        parecer['observacao']='A conferência cobre o caminho do som e o desafio. Aderência à pauta, clareza e qualidade da decisão exigem revisão do conteúdo.'

    if not (p/'voz.webm').exists() or (p/'voz.webm').stat().st_size<5000:
        parecer['ok']=False
        parecer['falhas'].append('Gravação ausente.')
    gravar(p/'conferencia.json',parecer)
    if parecer['ok']:
        resumo=next(e for e in reversed(ev) if e['tipo']=='sintese')
        gravar(p/'ata.json',dict(modo=d['modo'],origem=p.name,versoes=[e for e in ev if e['tipo']=='sintese'],falas=[e for e in ev if e['tipo']=='fala' and e['autor']!='sonda'],decisao=None))
        gravar(p/'backlog.json',dict(owner='chief',origem=p.name,tarefa=resumo['proximo'],status='ensaio' if d['modo']=='prova' else 'aguardando_decisao',enviado=False))
    gravar(p/'resultado.json',dict(ok=parecer['ok'],texto='Prova de áudio e registro técnico conferidos.' if parecer['ok'] else 'Inconclusivo. Confira o relatório.'))
    return ler(p/'resultado.json')
def ultimo():
    return next(iter(sorted(REG.glob('*/resultado.json'),key=lambda p:p.stat().st_mtime,reverse=True)),None)
class Sala(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def dar(self,data,typ='application/json; charset=utf-8',code=200):
        if type(data) not in (bytes,str):data=serial(data)
        if type(data)==str:data=data.encode()
        a,b=0,len(data)-1
        if typ.startswith('audio/') and self.headers.get('Range'):
            r=re.fullmatch('bytes=([0-9]{1,14})-([0-9]{0,14})',self.headers['Range'])
            if not r or int(r[1])>b:return self.dar({},code=416)
            a=int(r[1]);b=min(b,int(r[2] or b));code=206
            if b<a:return self.dar({},code=416)
        self.send_response(code)
        if typ.startswith('audio/'):self.send_header('Accept-Ranges','bytes')
        if code==206:self.send_header('Content-Range',f'bytes {a}-{b}/{len(data)}')
        self.send_header('Content-Length',str(b-a+1))
        self.send_header('Content-Type',typ)
        self.send_header('Cache-Control','no-store')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Permissions-Policy','microphone=(self), camera=()')
        self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; media-src 'self' blob: mediastream:; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        try:self.wfile.write(data[a:b+1])
        except OSError:pass
    def origem(self):
        return self.headers.get_all('Host')==[ORIGEM[7:]]
    def do_GET(self):
        if not self.origem():return self.dar({},code=403)
        try:
            path=self.path.split('?')[0]
            html='text/html; charset=utf-8'
            if path=='/':return self.dar((BASE/'index.html').read_bytes(),html)
            if path in ('/live.js','/tela.js','/canal.js','/estilo.css'):return self.dar((BASE/path[1:]).read_bytes(),('text/css' if path.endswith('css') else 'text/javascript')+'; charset=utf-8')
            if path=='/capa.jpg':return self.dar((BASE/'capa.jpg').read_bytes(),'image/jpeg')
            if path=='/config':
                pr=pauta()
                ctx=contexto(pr)
                return self.dar(dict(titulo=ctx['titulo'],objetivo=ctx['objetivo'],oficial=bool(pr),papeis={k:dict(nome=v[0],voz=v[1]) for k,v in PAPEIS.items()},ultimo=bool(ultimo())))
            if path=='/ultimo':
                last=ultimo()
                if last:
                    p=last.parent
                    return self.dar(dict(id=p.name,eventos=ler(p/'eventos.json')+[dict(tipo='resultado',ms=ler(p/'eventos.json')[-1]['ms'],**ler(last))],audio=(p/'voz.webm').exists()))
            if re.fullmatch('/(audio|dados|relatorio)/[a-f0-9]{24}',path):
                p=pasta(path.split('/')[-1])
                if not (p/'resultado.json').exists():raise ValueError()
                if path.startswith('/audio'):return self.dar((p/'voz.webm').read_bytes(),'audio/webm')
                ev=ler(p/'eventos.json')
                pv=ler(p/'prova.json')
                if path.startswith('/dados'):return self.dar(dict(eventos=ev,prova=pv,conferencia=ler(p/'conferencia.json'),config=ler(p/'config.json')))
                import revisao
                return self.dar(revisao.pagina(p.name,ev,pv,ler(p/'conferencia.json')),html)
        except (OSError,ValueError,KeyError,StopIteration,TypeError):pass
        return self.dar({},code=404)
    def do_POST(self):
        if not self.origem() or self.headers.get_all('Origin')!=[ORIGEM] or self.headers.get('X-Oficina')!='nativa' or self.headers.get('Transfer-Encoding') or len(self.headers.get_all('Content-Length',[]))!=1:return self.dar({},code=403)
        try:
            n=int(self.headers['Content-Length'])
            if not 0<n<=(32000000 if self.path=='/gravar' else (2300000 if self.path=='/finalizar' else 64000)):raise ValueError()
            raw=self.rfile.read(n)
            if self.path=='/gravar':
                uid=self.headers['X-Registro']
                iniciou(uid)
                if not raw.startswith(b'\x1aE\xdf\xa3'):raise ValueError()
                with (pasta(uid)/'voz.webm').open('xb') as f:f.write(raw)
                return self.dar({'ok':True})
            x=json.loads(raw)
            if self.path=='/iniciar':
                modo=x['modo']
                if modo not in ('prova','reuniao'):raise ValueError()
                pr=pauta() if modo=='reuniao' else None
                if not pr and modo=='reuniao':raise ValueError()
                ctx=contexto(pr)
                uid=secrets.token_hex(12)
                p=pasta(uid);p.mkdir(mode=0o700)
                cfg={k:configurar(ctx,k) for k in PAPEIS}
                gravar(p/'config.json',cfg)
                active[uid]=dict(t=time.monotonic(),modo=modo,cfg=cfg,reservas=set(),prontos=set(),passou=False)
                return self.dar(dict(id=uid,minutos=ctx['minutos']))
            uid=x['id'];d=iniciou(uid);p=pasta(uid)
            if self.path=='/conectar':
                a=x['autor'];cfg=d['cfg'][a]
                with lock:
                    now=time.monotonic()
                    while calls and calls[0]<now-600:calls.popleft()
                    if a in d['reservas'] or len(calls)>=24:raise ValueError()
                    d['reservas'].add(a);calls.append(now)
                answer=sdp(cfg,x['sdp'])
                d['prontos'].add(a)
                return self.dar(dict(sdp=answer,hash=digest(cfg['instructions']),voz=cfg['audio']['output']['voice']))
            if self.path=='/sonda' and d['prontos']==set(PAPEIS):
                with lock:
                    if (p/'gabarito.json').exists():raise ValueError()
                    desafio.gerar(p)
                return self.dar((p/'desafio.wav').read_bytes(),'audio/wav')
            if self.path=='/avaliar':
                if 'tentativa' in d:raise ValueError()
                d['tentativa']=True
                d['passou']=corrigir(p,x['eventos'])['ok']
                return self.dar(dict(ok=d['passou']))
            if self.path=='/finalizar':
                ev=x['eventos']
                if not isinstance(ev,list) or not ev or len(ev)>6000:raise ValueError()
                if not d['passou'] and ev[-1]['tipo']=='encerramento':raise ValueError()
                out=concluir(p,ev,d);active.pop(uid,None)
                return self.dar(out)
        except RuntimeError as e:return self.dar({'erro':str(e)[:90]},code=409)
        except Exception as e:
            print(self.path.split('?')[0][:28],type(e).__name__,traceback.extract_tb(e.__traceback__)[-1].lineno,flush=True)
        return self.dar({},code=409)
if __name__=='__main__':
    os.umask(0o077)
    REG.mkdir(exist_ok=True)
    ThreadingHTTPServer(('127.0.0.1',18763),Sala).serve_forever()

import os
import voz
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from collections import deque
import fcntl, urllib.parse, motor
from motor import *
HOST='127.0.0.1'
PORT=int(os.environ.get('OFICINA_PORT','18743'))
URL=f'http://{HOST}:{PORT}'

# Cada gravação confirmada tem seu próprio quadro imutável. O motor usa RLock,
# inclusive ao gravar uma transição dentro de uma operação já protegida.
_mudou=threading.Condition(LOCK)
_quadros=deque()
_seq=0
_bytes=0
_original=getattr(motor.store,'_original_oficina',motor.store)

def estado():
 with LOCK:
  return {**motor.estado(),'seq':_seq}

def _quadro():
 return json.dumps(estado(),ensure_ascii=False,separators=(',',':')).encode('utf-8')

def store(j):
 global _seq,_bytes
 with _mudou:
  _original(j)
  _seq+=1
  quadro=_quadro()
  _quadros.append((_seq,quadro))
  _bytes+=len(quadro)
  # Mesmo uma fotografia maior que a janela permanece disponível isoladamente.
  while len(_quadros)>1 and (len(_quadros)>256 or _bytes>16*1024*1024):
   _bytes-=len(_quadros.popleft()[1])
  _mudou.notify_all()

store._original_oficina=_original
motor.store=store

def _proximo(cursor):
 # Retoma pelo próximo id disponível. Um salto de seq revela perda da janela.
 return _quadros[max(0,cursor+1-_quadros[0][0])]

class Handler(BaseHTTPRequestHandler):
 def cabecalhos(self,mime,code,rule,size=None):
  self.send_response(code)
  self.send_header('Content-type',mime if mime.startswith(('audio/','video/','image/')) else mime+'; charset=utf-8')
  if size is not None:self.send_header('Content-Length',str(size))
  else:
   self.send_header('Connection','close')
   self.send_header('X-Accel-Buffering','no')
  self.send_header('Cache-Control','no-store')
  self.send_header('Referrer-Policy','no-referrer')
  self.send_header('Cross-Origin-Resource-Policy','same-origin')
  self.send_header('X-Content-Type-Options','nosniff')
  mic='(self)' if not rule and self.path.split('?',1)[0]=='/' and mime=='text/html' and code==200 else '()'
  self.send_header('Permissions-Policy',f'camera=(), microphone={mic}, geolocation=(), payment=()')
  self.send_header('Content-Security-Policy',rule or "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; frame-src 'self'; connect-src 'self'; img-src data:; media-src 'self' blob: mediastream:; frame-ancestors 'none'; form-action 'none'; base-uri 'none'")
  self.end_headers()
 def emit(self,data,mime='application/json',code=200,rule=None):
  if isinstance(data,(dict,list)):data=js(data)
  if isinstance(data,str):data=data.encode()
  self.cabecalhos(mime,code,rule,len(data))
  try:self.wfile.write(data)
  except (ConnectionError,OSError):pass
 def fluxo(self):
  self.close_connection=True
  ultimo=self.headers.get('Last-Event-ID','')
  cursor=int(ultimo) if re.fullmatch('[0-9]{1,18}',ultimo) else -1
  with _mudou:
   if _quadros and _quadros[0][0]-1<=cursor<_seq:
    cursor,dados=_proximo(cursor)
   else:
    cursor,dados=_seq,_quadro()
  try:
   self.connection.settimeout(6)
   self.cabecalhos('text/event-stream',200,"default-src 'none'; frame-ancestors 'none'")
   pulso=time.monotonic()+5
   while True:
    # Nunca fazer E/S na conexão enquanto o motor estiver bloqueado.
    if dados is not None:
     self.wfile.write(f'id: {cursor}\ndata: '.encode()+dados+b'\n\n')
     self.wfile.flush()
    if time.monotonic()>=pulso:
     vida=json.dumps({'seq':cursor,'at':agora()},separators=(',',':'))
     self.wfile.write(f': heartbeat\n\nevent: pulse\ndata: {vida}\n\n'.encode())
     self.wfile.flush()
     pulso=time.monotonic()+5
    with _mudou:
     if _mudou.wait_for(lambda:_seq>cursor,timeout=max(0,pulso-time.monotonic())):
      cursor,dados=_proximo(cursor)
     else:dados=None
  except OSError:pass
 def valid(self):
  return self.headers.get('Host')==f'{HOST}:{PORT}' and self.headers.get('Sec-Fetch-Site','none') in ('none','same-origin') and self.headers.get('Origin',URL)==URL
 def do_GET(self):
  path=urllib.parse.urlsplit(self.path).path
  if path=='/' and self.headers.get('Host')==f'{HOST}:{PORT}':return self.emit((BASE/'painel.html').read_bytes(),'text/html')
  if not self.valid():return self.emit({'error':'Origem não aceita.'},code=403)
  if path=='/estado':return self.emit(estado())
  if path=='/fluxo':return self.fluxo()
  if path=='/saude':return self.emit({'app':'oficina','pid':os.getpid()})
  if path=='/favicon.ico':return self.emit('','image/x-icon',204)
  arquivo=None
  with LOCK:
   ar=re.fullmatch(r'/arquivo/([0-9a-f]{12})/([a-zA-Z0-9_.-]+)',path)
   if ar and (j:=JOBS.get(ar[1])) and ar[2] in j['files']:
    arquivo=((pasta(j)/ar[2]).read_bytes(),'text/plain',"default-src 'none'; sandbox; frame-ancestors 'none'")
   prev=re.fullmatch(r'/previa/([0-9a-f]{12})',path)
   if prev and (j:=JOBS.get(prev[1])) and j['preview'] and j['head'] in j['files']:
    arquivo=((pasta(j)/j['head']).read_bytes(),'text/html',CSP+"; sandbox allow-scripts; frame-ancestors 'self'")
  if arquivo:return self.emit(arquivo[0],arquivo[1],rule=arquivo[2])
  self.emit({'error':'Resultado indisponível.'},code=404)
 def do_POST(self):
  if self.path not in ('/acao','/voz') or len(self.headers.get_all('Origin',[]))!=1 or len(self.headers.get_all('Content-Length',[]))!=1 or self.headers.get('Transfer-Encoding') or not self.valid() or self.headers.get('Origin')!=URL or self.headers.get('X-Oficina')!='local' or self.headers.get_content_type()!='application/json':return self.emit({'ok':False,'error':'Ação não aceita.'},code=403)
  try:
   n=int(self.headers.get('Content-Length','0'))
   if not 1<=n<=(48000 if self.path=='/voz' else 24000):raise ValueError('Pedido vazio ou grande demais.')
   x=json.loads(self.rfile.read(n))
   if not isinstance(x,dict) or not isinstance(x.get('text',''),str) or not isinstance(x.get('id',''),str):raise ValueError('Pedido inválido.')
   if self.path=='/voz':
    def fetch(uid):
     with LOCK:
      return deepcopy(JOBS.get(uid))
    info,code=voz.handle(x,fetch)
    if isinstance(info,bytes):return self.emit(info,'audio/wav' if info.startswith(b'RIFF') else 'audio/mpeg')
    return self.emit(info,code=code)
   resposta=acao(x)
  except OSError:return self.emit({'error':'O armazenamento da sala está indisponível.'},code=503)
  except (ValueError,TypeError,KeyError) as e:return self.emit({'ok':False,'error':str(e)},code=409)
  self.emit(resposta)
 def log_message(self,*args):pass
def main():
 global fd
 fd=open(ROOT/'.motor.lock','a')
 try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
 except BlockingIOError:return
 srv=ThreadingHTTPServer((HOST,PORT),Handler)
 recuperar()
 for j in JOBS.values():rodar(j)
 print(URL,flush=True)
 try:srv.serve_forever()
 finally:
  srv.server_close()
  with LOCK:
   for j in JOBS.values():interromper(j)
if __name__=='__main__':main()

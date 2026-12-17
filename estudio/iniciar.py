import os,json,sys,time,subprocess,urllib.request
from pathlib import Path
url='http://127.0.0.1:'+str(int(os.environ.get('OFICINA_PORT','18743')))
def ativo():
 try:
  with urllib.request.urlopen(url+'/saude',timeout=1) as f:return json.load(f)['app']=='oficina'
 except Exception:return False
if not ativo():
 Path('dados').mkdir(mode=0o700,exist_ok=True)
 with open('dados/servidor.log','a') as f:
  p=subprocess.Popen([sys.executable,'-B','servidor.py'],stdin=subprocess.DEVNULL,stdout=f,stderr=f,start_new_session=True)
 for _ in range(50):
  if ativo():break
  time.sleep(.12)
 if not ativo():raise SystemExit('Não foi possível abrir a Oficina. Veja dados/servidor.log.')
print(url)
if '--sem-abrir' not in sys.argv:subprocess.run(['/usr/bin/open',url])

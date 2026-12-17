#!/bin/zsh
set -eu
cd "${0:A:h}"
python3 -B - <<'PY'
import urllib.request, json, os, signal, subprocess, time,sys
url='http://127.0.0.1:'+str(int(os.environ.get('OFICINA_PORT','18743')))
def ler(tipo):return json.load(urllib.request.urlopen(url+'/'+tipo,timeout=2))
try:saude=ler('saude')
except OSError:sys.exit('A Oficina não está acessível.')
pid=saude['pid']
if saude['app']!='oficina' or type(pid) is not int or pid<=1 or not subprocess.check_output(['ps','-p',str(pid),'-o','command='],text=True).strip().endswith('-B servidor.py'):sys.exit('Servidor não reconhecido.')
if 'n'+os.getcwd() not in subprocess.check_output(['/usr/sbin/lsof','-p',str(pid),'-a','-d','cwd','-Fn'],text=True).splitlines():sys.exit('Este serviço é de outro checkout.')
if any(any(t['status']=='running' for t in j['tasks']) or (not j['paused'] and j['phase'] not in ('ready','failed','stopped','decision')) for j in ler('estado')['jobs']):
 sys.exit('Há uma missão em execução. Pause e aguarde o fim das tarefas ativas ou use Encerrar no painel antes de desligar o serviço.')
os.kill(pid,signal.SIGTERM)
print('Serviço da Oficina encerrado. Missões preservadas.')
PY

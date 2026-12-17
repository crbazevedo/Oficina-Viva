import os, json, time, subprocess as sp, signal, tempfile, secrets, shutil, threading, re, sys
from datetime import datetime
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from contratos import instrucao
os.umask(0o077)
BASE=Path(__file__).resolve().parent
ROOT=BASE/'dados'
ROOT.mkdir(exist_ok=True)
NODE=shutil.which('node') or 'node'
CODEX=shutil.which('codex') or 'codex'
LOCK=threading.RLock()
JOBS={}; RUNS={}; PROCS={}
FIM=('ready','failed','stopped')
nomes={'mesa_produto':'Mesa · Produto','mesa_engenharia':'Mesa · Engenharia','produto':'Parecer de produto','arquitetura':'Parecer de engenharia','extra':'Ampliação de cobertura','plan':'Produto e arquitetura','ui':'Interface','logic':'Engenharia','qa':'Critérios de aceite','review':'Revisão técnica','repair':'Correção integrada','check':'Validação no Chrome'}
def agora():return datetime.now().astimezone().isoformat(timespec='milliseconds')
def js(x):return json.dumps(x,ensure_ascii=False,indent=2)
def write(dst,data):
 tmp=dst.with_suffix('.tmp')
 with tmp.open('w') as f:
  f.write(data);f.flush();os.fsync(f.fileno())
 os.replace(tmp,dst)
def pasta(j):return ROOT/j['id']
def store(j):
 j['updated']=agora();write(pasta(j)/'estado.json',js(j))
def event(j,what,detail=''):
 j['events'].append({'at':agora(),'what':what,'detail':detail});store(j)
def arq(j,name,data):
 assert re.fullmatch(r'[a-zA-Z0-9_.-]+',name) and name!='estado.json'
 if name in j['files']:raise RuntimeError('Arquivo anterior protegido')
 write(pasta(j)/name,data if isinstance(data,str) else js(data))
 j['files'].append(name);return name
def load(j,name):return json.loads((pasta(j)/name).read_text())
def vivo(j,rev):return j['revision']==rev and j['phase'] not in FIM
class Abort(Exception):pass
def guard(j,rev):
 if not vivo(j,rev):raise Abort()
def kill(p):
 if p.poll() is None:
  try:os.killpg(p.pid,signal.SIGKILL)
  except ProcessLookupError:pass
def call(j,rev,role,ctx,tag,programa=False):
 path=f'r{rev}-{tag}.json'
 with LOCK:
  guard(j,rev)
  if path in j['files']:return load(j,path)
  if j['paused']:raise Abort()
  if not programa and j['used']>=j['limit']:raise RuntimeError('Limite de chamadas atingido. Trabalho preservado.')
 with tempfile.TemporaryDirectory(prefix='oficina-') as td:
  d=Path(td)
  env={k:v for k,v in os.environ.items() if k in ('PATH','HOME','TMPDIR','USER','LANG','LC_ALL','SHELL','LOGNAME','__CF_USER_TEXT_ENCODING')}
  if programa:
   inp=js(ctx)
   if 'NODE_PATH' in os.environ:env['NODE_PATH']=os.environ['NODE_PATH']
   args=[NODE,str(BASE/'verificar.cjs')]
  else:
   inp,schema=instrucao(role,ctx)
   (d/'schema.json').write_text(js(schema))
   args=[CODEX,'exec','--ignore-user-config','--ephemeral','--skip-git-repo-check','-s','read-only','-C',td,
         '-c','model_reasoning_effort="low"','-c','web_search="disabled"','--disable','memories','--disable','apps','--disable','shell_tool','--disable','multi_agent',
         '--json','--output-schema',str(d/'schema.json'),'-o',str(d/'result.json'),'-']
  with LOCK:
   guard(j,rev)
   if j['paused']:raise Abort()
   if not programa:
    if j['used']>=j['limit']:raise RuntimeError('Limite de chamadas atingido')
    if role in ('mesa_produto','mesa_engenharia'):
     if j['limit']-j['used']<=4:raise RuntimeError('Quatro chamadas reservadas para a entrega.')
     if j.get('mesa_pendente')==path:raise RuntimeError('Fala interrompida sem resultado confirmado. A chamada não será repetida.')
     j['mesa_pendente']=path
    j['used']+=1
    store(j)
   p=sp.Popen(args,stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.PIPE,text=True,cwd=d,env=env,start_new_session=True)
   ident=(j['id'],rev,tag);PROCS[ident]=p
   t=dict(role=nomes[role],status='running',start=agora(),end='',detail='Chrome local' if programa else 'Codex em execução',pid=p.pid,rev=rev,tag=tag)
   j['tasks'].append(t)
   event(j,nomes[role]+' iniciou',f'Processo local {p.pid} · revisão {rev}')
  try:
   out,err=p.communicate(inp,timeout=100 if programa else 230)
   with LOCK:
    guard(j,rev)
    if p.returncode:raise RuntimeError('Processo interrompido ou indisponível. '+(err[-320:] or out[-200:]))
    if programa:
     result=json.loads(out)
     assert isinstance(result['ok'],bool) and isinstance(result['results'],list)
     resumo=('Passou' if result['ok'] else 'Reprovado')+f" · {len(result['results'])} verificações"
    else:
     lines=[json.loads(x) for x in out.splitlines() if x.startswith('{')]
     if not any(x.get('type')=='turn.completed' for x in lines):raise RuntimeError('Resposta interrompida.')
     if any(x.get('item',{}).get('type') in ('command_execution','mcp_tool_call','file_change') for x in lines):raise RuntimeError('Ferramenta não prevista. Resultado descartado.')
     result=json.loads((d/'result.json').read_text())
     if set(result)!=set(schema['properties']):raise RuntimeError('Resposta não obedece ao contrato.')
     if role=='plan' and (len(set(result['options']))!=2 or result['recommendation'] not in result['options']):raise RuntimeError('O parecer não escolheu uma das alternativas.')
     t['usage']=next((x.get('usage',{}) for x in lines if x.get('type')=='turn.completed'),{})
     if role in ('mesa_produto','mesa_engenharia') and not result['summary'].strip():raise RuntimeError('A fala retornou vazia.')
     resumo=result['summary'][:650]
    arq(j,path,result)
    t.update(status='done',end=agora(),detail=resumo,file=path)
    event(j,nomes[role]+' concluiu',resumo)
    return result
  except BaseException as e:
   kill(p);p.wait()
   with LOCK:
    t.update(status='failed',end=agora(),detail='Interrompido por mudança de escopo.' if not vivo(j,rev) else str(e)[:400])
    event(j,nomes[role]+' interrompido',t['detail'])
   raise
  finally:
   with LOCK:PROCS.pop(ident,None)
def new(goal,auto=False):
 with LOCK:
  if sum(j['phase'] not in FIM for j in JOBS.values())>=4:raise ValueError('Quatro missões abertas. Conclua ou encerre uma antes de abrir outra.')
  if not (3<=len(goal)<=3500):raise ValueError('Descreva o resultado em 3 a 3500 caracteres.')
  uid=secrets.token_hex(6)
  j=dict(id=uid,title=goal[:60],goal=goal,phase='plan',created=agora(),updated=agora(),paused=False,auto=auto,used=0,limit=15,revision=1,plan=None,pareceres=[],meetings=[],decision='',feedback=[],tasks=[],events=[],files=[],preview=False,error='',head='',source='')
  pasta(j).mkdir();JOBS[uid]=j
  arq(j,'objetivo.md',goal)
  event(j,'Objetivo recebido','Escolha delegada à recomendação da equipe.' if auto else 'O CEO decidirá o escopo após o plano.')
  return j
def plan(j,rev):
 c={k:deepcopy(j[k]) for k in ('goal','revision','feedback','plan','decision')}
 if j['plan']:return
 if j.get('previous'):c['goal']+='\nContexto da versão anterior para preservar comportamentos compatíveis. '+j['previous']
 a=call(j,rev,'plan',c,'plano')
 with LOCK:
  guard(j,rev)
  j.update(title=a['title'],plan=a,phase='decision' if j['auto'] else 'plan')
  arq(j,f'RFC-{rev}.md',f"# {a['title']}\n\n{a['summary']}\n\n## {a['question']}\n\n"+'\n\n'.join(a['options'])+'\n\nRecomendação da equipe\n\n'+a['recommendation']+'\n\n## Contrato\n\n'+a['contract'])
  event(j,'RFC aberta',a['question'])
def conselho(j,r):
 with LOCK:
  guard(j,r)
  if j['phase']!='plan' or j['auto'] or j.get('pareceres') or j['decision']:return
  if j['paused']:raise Abort()
  c={k:deepcopy(j[k]) for k in ('goal','revision','feedback','plan','decision')}
  event(j,'Consulta de produto e engenharia','Dois processos recebem as opções sem acesso ao voto um do outro.')
 with ThreadPoolExecutor(max_workers=2) as pool:
  fs={k:pool.submit(call,j,r,k,c,k) for k in ('produto','arquitetura')}
  pareceres=[dict(v.result(),role=nomes[k]) for k,v in fs.items()]
 with LOCK:
  guard(j,r)
  j.update(pareceres=pareceres,phase='decision')
  arq(j,f'conselho-{r}.md','\n\n'.join('## '+q['role']+' · opção '+q['option']+'\n\n'+q['summary']+'\n\nRisco · '+q['objection']+'\n\nProva · '+q['proof'] for q in pareceres))
  acordo=pareceres[0]['option']==pareceres[1]['option']
  resumo=('As duas avaliações preferem a opção '+pareceres[0]['option']+'.' if acordo else 'As avaliações divergem.')
  if j['limit']-j['used']>=6:
   abrir_mesa(j,'',resumo)
  else:
   event(j,'Sua decisão está aberta',resumo+' A construção aguarda sua escolha.')

def atas(j,r):
 return [m for m in j.get('meetings',[]) if m['rev']==r and m['status']=='done']

def abrir_mesa(j,text,resumo=''):
 if j['phase']!='decision' or not j['plan'] or j['decision'] or j['auto']:
  raise ValueError('A mesa exige uma decisão aberta do CEO.')
 if j['limit']-j['used']<6:raise ValueError('São necessárias duas chamadas para a mesa e quatro reservadas para construir e revisar.')
 historico=j.setdefault('meetings',[])
 n=1+sum(m['rev']==j['revision'] for m in historico)
 m=dict(rev=j['revision'],number=n,question=text or j['plan']['question'],at=agora(),status='running',turns=[])
 historico.append(m)
 j['phase']='meeting'
 if resumo:j['events'].append(dict(at=agora(),what='Pareceres recebidos',detail=resumo))
 event(j,f'Mesa {n} convocada',m['question'])

def encerrar_mesa(j,m,status,erro=''):
 j.pop('mesa_pendente',None)
 m['status']=status
 if erro:m['error']=erro
 nome=f"r{m['rev']}-mesa-{m['number']}.md"
 texto=f"# Mesa {m['number']} · revisão {m['rev']}\n\n{m['question']}\n\n"
 texto+='\n\n'.join(f"## {t['speaker']} · {t['at']}\n\n{t['text']}\n\nFonte · {t['file']}" for t in m['turns'])
 texto+='\n\n'+(erro or 'Consulta encerrada. A decisão permanece com o CEO.')
 try:
  if nome not in j['files']:arq(j,nome,texto)
 except OSError:
  m.update(status='failed',error='Não foi possível gravar a ata. Consulte as falas no histórico.')
 j['phase']='decision'
 event(j,'Mesa concluída' if m['status']=='done' else 'Mesa interrompida',m.get('error','A decisão continua aberta para o CEO.'))

def mesa(j,r):
 with LOCK:
  guard(j,r)
  if j['phase']!='meeting':return
  m=j['meetings'][-1]
 try:
  while True:
   with LOCK:
    guard(j,r)
    if j['paused']:raise Abort()
    i=len(m['turns'])
    if i==2:
     encerrar_mesa(j,m,'done')
     return
    role,speaker=(('mesa_produto','Produto'),('mesa_engenharia','Engenharia'))[i]
    tag=f"mesa-{m['number']}-{i+1}"
    path=f'r{r}-{tag}.json'
    c={k:deepcopy(j[k]) for k in ('goal','revision','feedback','plan','decision')}
    c['pareceres']=deepcopy(j.get('pareceres',[]))
    c.update(meetings=deepcopy(atas(j,r)),question=m['question'],turns=deepcopy(m['turns']))
   resposta=call(j,r,role,c,tag)
   with LOCK:
    guard(j,r)
    tarefa=next((t for t in reversed(j['tasks']) if t.get('file')==path),None)
    turno=dict(speaker=speaker,text=resposta['summary'].strip(),at=tarefa['end'] if tarefa else agora(),file=path)
    m['turns'].append(turno)
    j.pop('mesa_pendente',None)
    event(j,speaker+' falou na mesa',turno['text'])
 except Abort:raise
 except Exception as e:
  with LOCK:
   guard(j,r)
   encerrar_mesa(j,m,'failed',str(e)[:300] or 'Fala sem retorno confirmado.')

def cancelar_mesa(j):
 if j['phase']=='meeting':
  encerrar_mesa(j,j['meetings'][-1],'stopped','Consulta interrompida pelo operador.')

def decidir(j,text,origem):
 if j['phase']!='decision' or not j['plan'] or j['decision'] or not text.strip():raise ValueError('Sem decisão aberta para essa revisão.')
 r=j['revision'];p=j['plan']
 links=''.join(f"\n- r{r}-mesa-{m['number']}.md" for m in atas(j,r))
 arq(j,f'ADR-{r}.md',f"# {p['question']}\n\n{origem} · {agora()}\n\n## Decisão\n\n{text}\n\n## Opções avaliadas\n\n"+'\n\n'.join(p['options'])+'\n\n## Parecer de produto\n\n'+p['summary']+('\n\n## Atas consultivas\n'+links if links else '')+'\n\n## Alcance\n\nSomente esta versão local. Um novo direcionamento reabre o plano.')
 j.update(decision=text,phase='build')
 event(j,'Decisão registrada · '+origem,text)
def fase(j,rev,phase,desc):
 with LOCK:
  guard(j,rev)
  if j['paused']:raise Abort()
  if j['phase']!=phase:
   j['phase']=phase;event(j,desc)
def build(j,r):
 with LOCK:
  guard(j,r)
  if j['paused']:raise Abort()
  c={k:deepcopy(j[k]) for k in ('goal','revision','feedback','plan','decision')}
  c['pareceres']=deepcopy(j.get('pareceres',[]))
  c['meetings']=deepcopy(atas(j,r))
  if not c['decision']:raise ValueError('Falta a escolha de produto.')
  if j['used']+sum(f'r{r}-{k}.json' not in j['files'] for k in ('ui','logic','qa'))>j['limit']:raise ValueError('Saldo insuficiente para iniciar as três frentes.')
  if not any(f'r{r}-{k}.json' in j['files'] for k in ('ui','logic','qa')):
   event(j,'Abertas três frentes pelo mesmo contrato','Interface, comportamento e aceite recebem a mesma decisão. Cada processo cria seu próprio artefato.')
 with ThreadPoolExecutor(max_workers=3) as pool:
  fut={k:pool.submit(call,j,r,k,c,k) for k in ('ui','logic','qa')}
  c.update({k:v.result() for k,v in fut.items()})
 return c
def recuperar():
 for src in sorted(ROOT.glob('*/estado.json')):
  j=json.loads(src.read_text());j.setdefault('meetings',[]);JOBS[j['id']]=j
  if j['phase'] in FIM or j['phase']=='decision' and not j['auto'] and not any(t['status']=='running' for t in j['tasks']):continue
  for t in j['tasks']:
   if t['status']=='running':t.update(status='failed',end=agora(),detail='Interrupção do coordenador. Não há resultado confirmado.')
  event(j,'Coordenador conectado','Resultados já gravados serão reutilizados.')
CSP="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; font-src data:; connect-src 'none'; frame-src 'none'; worker-src 'none'; base-uri 'none'; form-action 'none'"
def compor(c):
 ui=c['ui'];body=ui['body'];css=ui['css'];script=c['logic']['js']
 if (len(body+css+script)>160000 or re.search(r'<\s*/?\s*(script|iframe|meta|object|embed|link|base|style|form)\b|\son\w+\s*=|\s(?:href|src|action)\s*=',body,re.I)
  or re.search(r'</style|@import|url\s*\(',css,re.I)
  or re.search(r'</script|\b(?:eval|fetch|import|window\.open|location|parent|top\.location|postMessage|navigator|WebSocket|SharedWorker|localStorage|sessionStorage|XMLHttpRequest|Function|innerHTML|outerHTML|insertAdjacentHTML)\b',script)):
  raise ValueError('A integração local requer código sem rede, HTML dinâmico, navegação ou persistência.')
 return f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="{CSP}"><title>Entrega local</title><style>{css}</style></head><body>{body}<script>{script}</script></body></html>"""
def integrar(j,r,c):
 import hashlib,difflib
 for i in range(3):
  tag=f'r{r}-v{i+1}'
  feito=f'r{r}-revisao-{i+1}.json' in j['files']
  if not feito:fase(j,r,'check','Validando a composição no navegador')
  try:
   html=compor(c)
  except ValueError as e:
   html='';checks={'ok':False,'results':[],'errors':[str(e)]}
   with LOCK:
    guard(j,r);event(j,'Composição recusada',str(e))
  if html:
   with LOCK:
    guard(j,r)
    if tag+'.html' not in j['files']:
     arq(j,tag+'.html',html)
     old=(pasta(j)/j['source']).read_text() if j['source'] else ''
     arq(j,tag+'.diff',''.join(difflib.unified_diff(old.splitlines(True),html.splitlines(True),fromfile=j['source'] or 'vazio',tofile=tag+'.html')))
     j['source']=tag+'.html'
     event(j,'Versão candidata criada',tag+'.html · '+hashlib.sha256(html.encode()).hexdigest()[:12])
   checks=call(j,r,'check',{'html':html,'tests':c['qa']['tests']},'testes-'+str(i+1),True)
  c['checks']=checks
  if not feito:fase(j,r,'review','Revisão do pedido, das mudanças e dos testes')
  rev=call(j,r,'review',c,'revisao-'+str(i+1))
  c['review']=rev
  with LOCK:
   guard(j,r)
   if j['paused']:raise Abort()
   if html and checks['ok'] is True and len(checks['results'])>=4 and all(x['ok'] is True for x in checks['results']) and rev['verdict']=='pass' and rev.get('route','done')=='done' and not rev['findings']:
    j.update(preview=True,head=tag+'.html',phase='ready',error='')
    event(j,'Entrega local disponível',tag+'.html · testes e revisão concluídos. Nenhuma publicação.')
    return
   if not feito:event(j,'Integração bloqueada',' '.join(rev['findings']+checks['errors'])[:650] or 'Faltou evidência de aceite.')
  if i>=2:raise RuntimeError('Limite de reparos atingido. Consulte o relatório de testes e a revisão.')
  fase(j,r,'repair','Replanejamento após bloqueio. Os testes originais permanecem.')
  route=rev.get('route','both')
  if not checks['ok'] and route=='evidence':route='both'
  if route not in ('evidence','both','code'):route='code'
  with LOCK:
   guard(j,r)
   if f'r{r}-rotas-{i+1}.md' not in j['files']:
    note={'both':'Código e novas provas em paralelo.','evidence':'Acrescentar provas mantendo a implementação.','code':'Reparar o código mantendo os testes.'}[route]
    arq(j,f'r{r}-rotas-{i+1}.md',note+'\n\n'+'\n'.join(rev['findings']))
    event(j,'Trabalho redirecionado',note)
  with ThreadPoolExecutor(max_workers=2) as pool:
   a=pool.submit(call,j,r,'repair',c,'reparo-'+str(i+1)) if route in ('code','both') else None
   b=pool.submit(call,j,r,'extra',c,'provas-'+str(i+1)) if route in ('evidence','both') else None
   fix=a.result() if a else None
   extra=b.result() if b else None
  if fix:
   c['ui']={k:fix[k] for k in ('body','css','summary')}
   c['logic']={k:fix[k] for k in ('js','summary')}
  if extra:
   c['qa']={'tests':c['qa']['tests']+extra['tests'],'summary':c['qa']['summary']+' '+extra['summary']}
def executar(j,r):
 try:
  with LOCK:
   guard(j,r)
   if j['paused']:return
  plan(j,r)
  conselho(j,r)
  mesa(j,r)
  with LOCK:
   guard(j,r)
   if j['paused']:return
   if not j['decision']:
    if not j['auto']:return
    decidir(j,j['plan']['recommendation'],'Recomendação delegada')
  c=build(j,r)
  integrar(j,r,c)
 except Abort:pass
 except Exception as e:
  with LOCK:
   if vivo(j,r):
    j.update(phase='failed',error=(str(e) or type(e).__name__)[:660])
    event(j,'Missão interrompida',j['error'])
 finally:
  with LOCK:
   RUNS.pop((j['id'],r),None)
   for pending in JOBS.values():rodar(pending)
def rodar(j):
 with LOCK:
  k=(j['id'],j['revision'])
  if k in RUNS or j['paused'] or j['phase'] in FIM or (j['phase']=='decision' and not j['auto']):return
  if RUNS:
   if not j.get('waiting'):
    j['waiting']=True;event(j,'Aguardando capacidade','O próximo turno começa quando a execução atual terminar.')
   return
  j['waiting']=False
  t=threading.Thread(target=executar,args=(j,j['revision']),daemon=True);RUNS[k]=t;t.start()
def interromper(j):
 for (uid,rev,tag),p in list(PROCS.items()):
  if uid==j['id']:kill(p)
def acao(x):
 with LOCK:
  op=x.get('op');text=x.get('text','').strip()
  if len(text)>3500:raise ValueError('Use até 3500 caracteres.')
  if op=='new':
   j=new(text,x.get('auto') is True)
  else:
   j=JOBS.get(x.get('id'))
   if not j or j['revision']!=x.get('revision'):raise ValueError('Esta versão mudou. Confira a última atualização.')
   if op=='feedback':
    if not text:raise ValueError('Escreva a nova orientação.')
    if sum(q!=j and q['phase'] not in FIM for q in JOBS.values())>=4:raise ValueError('Limite de missões abertas.')
    if j['limit']-j['used']<(5 if j['auto'] else 7):raise ValueError('Saldo insuficiente para outro ciclo. Abra outra missão.')
    interromper(j);cancelar_mesa(j)
    if j['plan']:j['previous']=j['plan']['contract'][:5600]+'\nEscolha anterior: '+j['decision']
    j['feedback'].append(text)
    j.update(phase='plan',plan=None,pareceres=[],decision='',error='',revision=j['revision']+1,paused=False,waiting=False)
    arq(j,f"direcao-{j['revision']}.md",text)
    event(j,'Direção recebida. Novo plano solicitado.',text)
   elif j['phase'] in FIM:raise ValueError('Missão encerrada.')
   elif op=='meet':
    if j['paused']:raise ValueError('Retome a missão antes de convocar a mesa.')
    abrir_mesa(j,text)
   elif op=='decide':decidir(j,text,'Decisão na interface local')
   elif op=='pause' and not j['paused']:
    j['paused']=True;event(j,'Pausa solicitada','Chamadas em curso terminam. Nenhuma nova etapa será iniciada.')
   elif op=='resume' and j['paused']:
    j['paused']=False;event(j,'Operação retomada')
   elif op=='stop':
    cancelar_mesa(j);j.update(phase='stopped',paused=False,waiting=False);interromper(j)
    event(j,'Missão encerrada pelo operador','Artefatos anteriores preservados.')
   else:raise ValueError('Comando indisponível neste estado.')
  rodar(j)
  return {'ok':True,'id':j['id']}
def estado():
 with LOCK:
  jobs=sorted(JOBS.values(),key=lambda a:(a['phase'] not in FIM,a['updated']),reverse=True)
  return {'active':jobs[0]['id'] if jobs else '', 'jobs':deepcopy(jobs)}

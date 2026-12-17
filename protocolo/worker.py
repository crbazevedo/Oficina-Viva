"""Preparação independente do navegador. Uma instância por conta, uma pauta confirmada."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import argparse, fcntl, hashlib, json, os, sqlite3
from .inteligencia import executar

TZ = ZoneInfo('America/Sao_Paulo')
NOMES = dict(chief='Chief of Staff', produto='Produto', engenharia='Engenharia', qualidade='Qualidade')
AREAS = tuple(k for k in NOMES if k!='chief')
MAXIMO=24
def agora():
    return datetime.now(TZ).isoformat(timespec='milliseconds')
def serial(x):
    return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def hash_de(x):
    return hashlib.sha256(serial(x).encode()).hexdigest()
def atomico(path,s):
    tmp=path.with_suffix('.novo')
    with tmp.open('w',encoding='utf-8') as f:
        f.write(s);f.flush();os.fsync(f.fileno())
    os.replace(tmp,path)

class Preparo:
    def __init__(self,base,modelo=executar):
        self.base=Path(base)
        self.modelo=modelo
        self.pedido=self.base/'entrada.json'
        self.doc=json.loads(self.pedido.read_bytes())
        if not all(isinstance(self.doc.get(k),str) and self.doc[k].strip() for k in ('id','missao','titulo')):
            raise ValueError('Faltam identificadores da pauta, da missão ou o título.')
        if type(self.doc.get('revisao')) is not int or self.doc['revisao']<1:
            raise ValueError('A revisão deve ser um inteiro positivo.')
        self.v=hash_de(self.doc)
        self.db=sqlite3.connect(self.base/'agenda.sqlite3')
        self.db.execute('PRAGMA synchronous=FULL')
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS edicoes(versao TEXT PRIMARY KEY, revisao INTEGER UNIQUE, documento TEXT, estado TEXT);
        CREATE TABLE IF NOT EXISTS chamadas(n INTEGER PRIMARY KEY,versao TEXT,chave TEXT,inicio TEXT,contexto TEXT,fim TEXT,resultado TEXT,erro TEXT);
        CREATE UNIQUE INDEX IF NOT EXISTS resposta_unica ON chamadas(versao,chave) WHERE resultado IS NOT NULL;
        ''')
        self.publico=self.base/'preparo.json'
        row=self.db.execute('SELECT versao,revisao,estado FROM edicoes ORDER BY revisao DESC LIMIT 1').fetchone()
        if row and row[0]==self.v:
            self.s=json.loads(row[2])
        else:
            if row and self.doc['revisao']<=row[1]:
                self.s=json.loads(row[2])
                self.s.update(fase='bloqueada',erro='O documento mudou sem uma revisão nova. Preparação suspensa.')
                atomico(self.publico,serial(self.s))
                raise ValueError('Conflito de revisão')
            self.s={k:self.doc[k] for k in ('id','titulo','revisao','secoes')}
            self.s.update(versao=self.v,atualizado=agora(),fase='organizando',inicio=None,minutos=None,agenda=None,sintese=None,erro='',
                agentes=[dict(id=k,nome=nome,estado='Aguardando',check=False,tarefa='Receber a pauta',atualizado=agora()) for k,nome in NOMES.items()],
                comentarios=[],eventos=[],tarefas=[],entregas={},presenca='preparo')
            self.db.execute('INSERT INTO edicoes VALUES (?,?,?,?)',(self.v,self.s['revisao'],serial(self.doc),serial(self.s)))
            self.evento('chief','Pré-leitura publicada. Nova revisão requer novas leituras.' if row else 'Pré-leitura disponível para organizar o conselho.')
            self.incluir('organizar','chief')
            self.salvar()
    def close(self):
        self.db.close()
    def salvar(self):
        self.s['atualizado']=agora()
        self.db.execute('UPDATE edicoes SET estado=? WHERE versao=?',(serial(self.s),self.v))
        self.db.commit()
        atomico(self.publico,serial(self.s))
    def evento(self,autor,texto):
        ev=self.s['eventos']
        ev.append(dict(seq=len(ev)+1,em=agora(),autor=autor,texto=texto))
    def agente(self,k):
        return next(a for a in self.s['agentes'] if a['id']==k)
    def marcar(self,k,estado,tarefa=None,**campos):
        if tarefa:campos['tarefa']=tarefa
        self.agente(k).update(estado=estado,atualizado=agora(),**campos)
    def incluir(self,tipo,autor,pai=None):
        chave='.'.join([tipo,autor,pai or 'base'])
        if any(t['chave']==chave for t in self.s['tarefas']):return
        self.s['tarefas'].append(dict(chave=chave,tipo=tipo,autor=autor,pai=pai,estado='fila',tentativas=0,erro='',criada=agora()))
    def raiz(self,ident):
        return next(c for c in self.s['comentarios'] if c['id']==ident)
    def avancar(self):
        s=self.s
        if any(t['estado']!='feita' for t in s['tarefas']):return
        if s['fase']=='lendo':
            roots=s['comentarios']
            assert len(roots)==3 and all(a['check'] for a in s['agentes'])
            s['fase']='discutindo'
            self.evento('chief','Leituras validadas. As três áreas receberam as posições das colegas.')
            for c in roots:
                self.incluir('responder',c['destino'],c['id'])
            for area in AREAS:
                if not any(c['destino']==area for c in roots):
                    alvo=next(c for c in roots if c['autor']!=area and c['pendencia']) if any(c['autor']!=area and c['pendencia'] for c in roots) else next(c for c in roots if c['autor']!=area)
                    self.incluir('responder',area,alvo['id'])
                    self.evento('chief','Segunda perspectiva solicitada a '+NOMES[area]+' sobre a contribuição de '+NOMES[alvo['autor']]+'.')
        elif s['fase']=='discutindo' and s.get('consulta'):
            s['fase']='sintetizando'
            self.incluir('sintetizar','chief',s['consulta'])
            self.evento('chief','Consulta respondida. Atualizando a síntese com as novas posições.')
        elif s['fase']=='discutindo':
            reps=[c for c in s['comentarios'] if c['pai']]
            assert {c['autor'] for c in reps}==set(AREAS)
            assert all(any(r['pai']==c['id'] and r['autor']==c['destino'] for r in reps) for c in s['comentarios'] if not c['pai'])
            s['fase']='sintetizando'
            self.incluir('sintetizar','chief')
            self.evento('chief','Todas as contribuições receberam resposta. Revisão da pauta iniciada.')
    def contexto(self,t):
        s=self.s
        alvo=self.raiz(t['pai']) if t['pai'] else None
        return deepcopy(dict(titulo=s['titulo'],secoes=s['secoes'],revisao=s['revisao'],versao=self.v,
            fontes=self.doc['fontes'],slots=self.doc['slots'],agenda=s['agenda'],
            comentarios=s['comentarios'] if t['tipo'] not in ('organizar','ler') else [],
            sintese=s.get('sintese'),
            alvo=alvo,erro_anterior=t['erro']))
    def iniciar(self,t):
        a=t['autor'];tipo=t['tipo']
        acao={'consultar':'Reavaliando','retornar':'Analisando','organizar':'Organizando','ler':'Lendo','responder':'Respondendo','sintetizar':'Consolidando'}[tipo]
        if tipo=='consultar':foco='Verificar se há uma pendência que as áreas podem resolver agora'
        elif tipo in ('responder','retornar'):
            foco='Responder a '+NOMES[self.raiz(t['pai'])['autor']]
        elif tipo=='organizar':foco='Reservar horário e distribuir a pauta'
        elif tipo=='sintetizar':foco='Conferir as respostas e rever a duração'
        else:foco=self.s['agenda']['tarefas'][a]
        self.marcar(a,acao,foco)
        ctx=self.contexto(t)
        n=self.db.execute('INSERT INTO chamadas(versao,chave,inicio,contexto) VALUES(?,?,?,?)',(self.v,t['chave'],agora(),hash_de(ctx))).lastrowid
        t.update(estado='ativa',tentativas=t['tentativas']+1,inicio=agora(),n=n)
        self.evento(a,acao+' · '+foco)
        return ctx
    def incorporar(self,t,r):
        a=t['autor'];tipo=t['tipo'];s=self.s
        if tipo in ('organizar','ler'):
            txt=next((x['texto'] for x in s['secoes'] if x['id']==r['secao']),None)
            if not txt or not 20<=len(r['citacao'])<=200 or r['citacao'] not in txt:
                raise RuntimeError('Trecho ausente da revisão. Copie uma frase literal da seção.')
            if tipo=='ler' and (not r['impacto'].strip() or r['destino'] not in AREAS or r['destino']==a):
                raise RuntimeError('Indique outra área para revisar o comentário e declare a implicação.')
        if tipo=='organizar':
            inicio=self.doc['slots'][r['slot']]
            if datetime.fromisoformat(inicio)<=datetime.now(TZ):raise RuntimeError('Horário ultrapassado. Escolha um horário futuro.')
            s.update(agenda=r,inicio=inicio,minutos=r['minutos'],fase='lendo')
            self.marcar(a,'Pauta organizada','Consolidar depois das respostas',check=True)
            self.evento(a,'Conselho reservado para '+datetime.fromisoformat(inicio).strftime('%d/%m às %Hh%M')+' na Oficina. Leituras distribuídas.')
            for k in AREAS:
                self.incluir('ler',k)
                self.marcar(k,'Na agenda',r['tarefas'][k])
        elif tipo=='consultar':
            s['reavaliada']=True
            if r['alvo']=='nenhum':
                s.update(fase='pronta',presenca='reservada')
                self.marcar(a,'Preparado','Aguardar o conselho')
                self.evento(a,r['motivo'])
            else:
                alvo=self.raiz(r['alvo'])
                uid='c'+str(len(s['comentarios'])+1)
                s['comentarios'].append(dict(id=uid,autor=a,em=agora(),pai=r['alvo'],secao=alvo['secao'],
                    citacao=alvo['citacao'],texto=r['texto'],impacto=r['motivo'],pendencia='',destino=None))
                s.update(consulta=uid,fase='discutindo')
                self.marcar(a,'Aguardando respostas','Revisar a síntese')
                self.evento(a,'Pediu outra análise a '+' e '.join(NOMES[k] for k in r['areas'])+'. '+r['motivo'])
                for k in r['areas']:
                    self.incluir('retornar',k,uid)
                    self.marcar(k,'Na agenda','Avaliar a pergunta do Chief')
        elif tipo in ('ler','responder','retornar'):
            alvo=self.raiz(t['pai']) if t['pai'] else r
            if t['pai'] and alvo['autor']==a:raise RuntimeError('Um agente não pode responder ao próprio comentário.')
            c=dict(id='c'+str(len(s['comentarios'])+1),autor=a,em=agora(),pai=t['pai'],secao=alvo['secao'],citacao=alvo['citacao'],
                   texto=r['texto'],impacto=r['impacto'],pendencia=r['pendencia'],destino=r.get('destino'))
            s['comentarios'].append(c)
            if tipo=='ler':
                self.marcar(a,'Leitura conferida','Acompanhar os comentários',check=True)
                self.evento(a,'Comentou a pré-leitura e solicitou revisão de '+NOMES[c['destino']]+'.')
            else:
                self.marcar(a,'Respondeu','Aguardar a consolidação')
                self.evento(a,'Respondeu ao comentário de '+NOMES[alvo['autor']]+'.')
        elif tipo=='sintetizar':
            assert all(a['check'] for a in s['agentes'])
            s.update(sintese=r,minutos=r['minutos'],fase='pronta',presenca='reservada')
            for k in NOMES:self.marcar(k,'Preparado' if k=='chief' else 'Preparada','Aguardar o conselho')
            self.evento(a,'Pauta revisada após as respostas. Nenhuma decisão foi tomada.')
        t.update(estado='feita',fim=agora(),erro='')
        self.db.execute('UPDATE chamadas SET fim=?,resultado=? WHERE n=?',(t['fim'],serial(r),t['n']))
        s['entregas'][t['chave']]=dict(versao=self.v,recebida=t['fim'])
        s['erro']=next((x['erro'] for x in s['tarefas'] if x['estado']=='fila' and x['erro']), '')
    def falhar(self,t,motivo):
        t.update(estado='fila',fim=agora(),erro=motivo)
        self.db.execute('UPDATE chamadas SET fim=?,erro=? WHERE n=?',(t['fim'],motivo,t['n']))
        self.marcar(t['autor'],'Pendente','Retomar a última tarefa')
        self.evento(t['autor'],motivo)
        self.s['erro']=motivo
    def reconciliar(self):
        s=self.s
        if not s.get('inicio'):return
        now=datetime.now(TZ);start=datetime.fromisoformat(s['inicio'])
        if s['fase']=='pronta':
            if now>=start and s['presenca']=='reservada':
                s['presenca']='aguardando'
                self.evento('chief','Horário da pauta alcançado. Leituras conferidas. Aguardando entrada do CEO, sem abrir áudio.')
                self.salvar()
            if now>=start+timedelta(minutes=s['minutos']) and s['presenca']=='aguardando':
                s['presenca']='pendente'
                self.evento('chief','A reserva terminou. Pauta disponível para retomada pelo CEO. Não houve decisão automática.')
                self.salvar()
    def tick(self):
        s=self.s
        # Uma rodada discricionária, sem reabrir leituras ou repetir as perguntas originais.
        if (s['fase']=='pronta' and not s.get('reavaliada') and s['sintese'].get('pendencias')
            and datetime.fromisoformat(s['inicio'])>datetime.now(TZ)+timedelta(minutes=10)
            and self.db.execute('SELECT COUNT(*) FROM chamadas').fetchone()[0]<=MAXIMO-4):
            self.incluir('consultar','chief')
            s['fase']='sintetizando'
            self.evento('chief','Revisão de pendências antes do encontro.')
            self.salvar()
        if s['fase'] in ('bloqueada','pausada','pronta'):
            self.reconciliar()
            if not self.publico.exists() or self.publico.read_text()!=serial(s):atomico(self.publico,serial(s))
            return
        for t in s['tarefas']:
            if t['estado']=='ativa':self.falhar(t,'Tentativa interrompida. Recuperando a tarefa incompleta.')
        self.salvar()
        while s['fase']!='pronta':
            self.avancar()
            saldo=MAXIMO-self.db.execute('SELECT COUNT(*) FROM chamadas').fetchone()[0]
            lote={}
            for t in s['tarefas']:
                if t['estado']=='fila' and t['autor'] not in lote and len(lote)<saldo and t['tentativas']<3:lote[t['autor']]=t
            if not lote:
                s.update(fase='bloqueada',erro=s['erro'] or 'Limite de preparação atingido. Verifique o serviço.')
                self.evento('chief','Preparação suspensa. Os resultados já conferidos foram preservados.')
                self.salvar();return
            falhou=False
            with ThreadPoolExecutor(max_workers=3) as pool:
                pendentes={}
                for t in lote.values():
                    ctx=self.iniciar(t);self.salvar()
                    pendentes[pool.submit(self.modelo,t['tipo'],t['autor'],ctx)]=t
                for f in as_completed(pendentes):
                    t=pendentes[f]
                    if hash_de(json.loads(self.pedido.read_bytes()))!=self.v:
                        self.falhar(t,'Revisão desatualizada. Resposta descartada.')
                        falhou=True
                    else:
                        try:self.incorporar(t,f.result())
                        except (RuntimeError,ValueError,KeyError,TypeError,IndexError) as e:
                            self.falhar(t,str(e)[:200] if type(e) is RuntimeError else 'Formato de contribuição inválido.')
                            falhou=True
                    self.salvar()
            if falhou:return
        self.reconciliar()

def run(path,modelo=executar):
    base=Path(path)
    with (base/'.tick.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return
        w=Preparo(base,modelo)
        try:w.tick()
        finally:w.close()

if __name__=='__main__':
    os.umask(0o077)
    parser=argparse.ArgumentParser()
    parser.add_argument('--tick',action='store_true',required=True)
    parser.add_argument('pasta',type=Path)
    run(parser.parse_args().pasta)

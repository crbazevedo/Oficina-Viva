"""Mesa consultiva. Apenas o servidor da Oficina escreve neste estado."""
import json,threading,re
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
from datetime import datetime,timedelta
from . import inteligencia,atores,secretaria
from .agenda import (exigir,validar,versao,escrever,evento,priorizar,agora,iso,
                    AREAS,DIRETORES,PAPEIS)
EM_CURSO=('abrindo','debate','fechando')
MAX=42
class Cancelada(Exception):pass
class Vencida(Exception):pass
class Capacidade(ValueError):pass

def limpo(x,n):
    exigir(type(x)==str and len(x)<=n and all(c.isprintable() or c=='\n' for c in x)
        and not inteligencia._PRIVADO.search(x),'Texto inválido. Remova dados privados ou abrevie.')
    return x.strip()

class Mesa:
    def __init__(self,pasta,pauta,modelo=atores.decidir,escala=1):
        self.base=Path(pasta)
        self.dest=self.base/'mesa.json'
        self.pauta=pauta
        self.modelo=modelo
        self.escala=escala
        self.trava=threading.Condition(threading.RLock())
        self.epoca=0
        self.pool=ThreadPoolExecutor(max_workers=4)
        # Rascunhos e retornos do controlador só existem na época ativa e em memória.
        self._limpar_fila()
        self.canal=None
        self.sintese=None
        self.ultima_sintese=None
        self.notas=0
        self.p=json.loads((self.base/'pauta.json').read_text())
        self.m=m=json.loads((self.dest if self.dest.exists() else self.base/'inicial.json').read_text())
        m.setdefault('bloqueios',{})
        m.setdefault('revisoes',[])
        m.setdefault('secretaria',secretaria.nova(m))
        self.notas=len(m['secretaria']['versoes'])
        m.setdefault('culturas',[deepcopy(m['cultura'])])
        self.reserva=m.get('saldo',m['minutos']*60)
        exigir(m['owner'] in AREAS and all(t['owner'] in AREAS for t in m['topicos']),'Responsável inválido.')
        if m['fase'] in EM_CURSO+('preparando',):
            if m['fase']=='preparando':m['forum']=False
            self._parar('pausada' if m.get('iniciada') else 'pronta','Serviço reiniciado. Tarefas pendentes canceladas.')
        elif not self.dest.exists():self._salvar()
        if m['cultura']['revisao']>1:escrever(self.base/'cultura.json',m['cultura'])

    def _ler(self):
        p=self.pauta()
        validar(p)
        exigir(versao(p)==self.m['versao'],'Pré-leitura alterada. O responsável precisa renovar a pauta.')
        return p

    def _salvar(self):
        self.m['seq']+=1
        escrever(self.dest,self.m)

    def _evento(self,a,s):
        evento(self.m,a,s)
    def _pessoa(self,a):
        return next(x for x in self.m['agentes'] if x['id']==a)
    def _estado(self,a,s):
        if a in PAPEIS:self._pessoa(a)['estado']=s

    def publico(self):
        with self.trava:
            d=deepcopy(self.m)
            try:self._ler()
            except (ValueError,OSError,KeyError,TypeError,StopIteration):
                d.update(checks=0,erro='A pré-leitura mudou ou está indisponível. Confira a revisão.')
            return d

    def _limpar_fila(self):
        self.pedidos={}
        self._limpar_recibo()

    def _limpar_recibo(self):
        self.recibo=None
        self.seq_fala=None
        self.ouvintes=()
        self.recebidas={}

    def _parar(self,fase,porque):
        m=self.m
        self.epoca+=1
        self._limpar_fila()
        self._cortar()
        if m['prazo']:self.reserva=max(1,self._restante())
        for a in m['agentes']:a['estado']='Em pausa' if fase in ('pausada','erro') else 'Disponível'
        m.update(fase=fase,prazo=None,falando=None,fila=[],saldo=self.reserva)
        self._evento('chief',porque)
        self._salvar()
        with self.trava:self.trava.notify_all()

    def _restante(self):
        if self.m['fase']=='fechando':return 100
        return max(0,int((datetime.fromisoformat(self.m['prazo'])-agora()).total_seconds()+.999)) if self.m['prazo'] else self.reserva

    def _vigente(self,k):
        if k!=self.epoca:raise Cancelada
        if self.m['fase']=='fechando' and self.m.get('congelado'):return
        self._ler()
        if self.m['prazo'] and self._restante()<=0:raise Vencida

    def _iniciar(self,acao):
        self.epoca+=1
        self._limpar_fila()
        self.m['erro']=''
        self.m['desde']=self.m['seq']+1
        if acao=='executivo':
            self.m['fase']='preparando'
        else:
            self.m.update(fase='abrindo' if acao=='abrir' else 'debate',iniciada=True)
            if not self.m['prazo']:self.m['prazo']=(agora()+timedelta(seconds=self.reserva)).isoformat()
            for a in self.m['agentes']:a['estado']='Ouvindo'
        self._salvar()
        self.thread=threading.Thread(target=self._rodar,args=(self.epoca,acao),daemon=True)
        self.thread.start()

    def _registro(self,a,texto):
        m=self.m
        f=dict(id=len(m['falas'])+1,autor=a,texto=texto,em=iso(),interrompida=False,topico=m['atual'],cultura=m['cultura']['revisao'])
        m['falas'].append(f)
        return f

    def comando(self,x):
        with self.trava:
            m=self.m
            cmd=x.get('comando');fase=m['fase']
            exigir(type(cmd)==str and type(x.get('seq'))==int and 0<=x['seq']<=m['seq'],'Atualize a mesa.')
            if cmd not in ('encerrar','pausar'):self._ler()
            if cmd in ('falar','moderar','pausar','encerrar'):
                exigir(max(m.get('desde',0),m['seq']-12)<=x['seq'],'A conversa avançou. Confira o tópico atual.')
            if cmd in ('cultura','decidir','iniciar','retomar','executivo','preparar'):
                exigir(x['seq']==m['seq'],'O estado mudou. Confira a sala antes de confirmar.')
            if cmd=='preparar':
                exigir(fase in ('consulta','escalada','encerrada'),'A ata precisa ser fechada.')
                if secretaria.preparar(m,x.get('tarefa')):self._salvar()
            elif cmd=='cultura':
                exigir(fase in ('pronta','pausada'),'Pause para ajustar a cultura.')
                c=x['cultura']
                exigir(type(c)==dict and all(type(c.get(t))==int and 0<=c[t]<=100 for t in ('debate','ritmo','evidencia')),'Traços inválidos.')
                exigir(c.get('revisao',m['cultura']['revisao'])==m['cultura']['revisao'],'Cultura alterada em outro dispositivo.')
                m['cultura']=dict(prompt=limpo(c['prompt'],600),revisao=m['cultura']['revisao']+1,**{t:c[t] for t in ('debate','ritmo','evidencia')})
                self._evento('ceo','Cultura ajustada para as próximas contribuições. Revisão '+str(m['cultura']['revisao'])+'.')
                m.setdefault('culturas',[]).append(deepcopy(m['cultura']))
                self._salvar()
                escrever(self.base/'cultura.json',m['cultura'])
            elif cmd=='executivo':
                exigir(fase=='pronta' and len(m['prioridades'])==1 and not m.get('forum'),'Revisão já solicitada ou pauta em curso.')
                m['forum']=True
                self._evento('ceo','Estratégia e Operações convocadas para avaliar a prioridade antes do briefing.')
                self._iniciar(cmd)
            elif cmd in ('iniciar','retomar'):
                exigir(fase in (('pronta',) if cmd=='iniciar' else ('erro','pausada')),'Ação incompatível com a sessão.')
                exigir(x.get('modo') in ('texto','live'),'Escolha o modo de participação.')
                exigir(m['chamadas']<MAX or m.get('destino_fecho'),'Limite do conselho atingido.')
                exigir(not m.get('forum') or len(m['prioridades'])==3,'Fórum incompleto.')
                if x['modo']=='live':
                    exigir(type(x.get('canal'))==str and re.fullmatch('[a-f0-9]{32}',x['canal']),'Canal inválido.')
                    self.canal=x['canal']
                else:self.canal=None
                m['modo']=x['modo']
                self._evento('ceo','Início autorizado.' if cmd=='iniciar' else 'Retomada autorizada.')
                if m.get('destino_fecho'):
                    self._retomar_fecho()
                else:self._iniciar('abrir' if not m.get('abriu') else 'participar')
            elif cmd=='pausar':
                exigir(fase in EM_CURSO,'Nenhuma discussão em curso.')
                self._parar('pausada','Discussão interrompida pelo CEO.')
            elif cmd in ('escutar','fim_audio','ouvido'):
                return self._audio(cmd,x)
            elif cmd in ('falar','moderar'):
                exigir((cmd=='falar' and fase in ('debate','pausada','abrindo','consulta','fechando')) or (cmd=='moderar' and fase=='debate'),'Não há discussão para intervir.')
                minimo=1 if cmd=='moderar' else len(AREAS)+3
                exigir(m['chamadas']+minimo<=MAX,'Capacidade insuficiente para outra rodada. O registro atual foi preservado.')
                exigir(x['seq']>m.get('ultimaIntervencao',-1),'Intervenção já recebida.')
                if cmd=='falar':
                    txt=limpo(x.get('text'),1000);exigir(txt,'Registre uma intervenção.')
                if fase in EM_CURSO:self._parar('pausada','A palavra foi solicitada pelo CEO.')
                m['ultimaIntervencao']=m['seq']
                if m['modo']=='live' and self.canal!=x.get('canal'):
                    m['modo']='texto';self.canal=None
                if cmd=='falar':
                    self._registro('ceo',txt)
                    self._evento('ceo','Intervenção enviada às áreas.')
                    if fase=='consulta' or m.get('destino_fecho'):
                        self.notas=0
                        secretaria.continuar(m)
                        m['resultados']=[];m['proposta']='';m['rodada']=0
                        m['atual']=m.get('primeiro',m['atual'])
                        self.reserva=max(self.reserva,45)
                m['posicoes']={}
                self._iniciar('abrir' if not m.get('abriu') else 'participar' if cmd=='falar' else 'moderar')
            elif cmd=='decidir':
                exigir(fase=='consulta' and m['proposta'] and not m['bloqueio'],'Não há proposta pronta para decisão.')
                text=limpo(x['text'],1000);exigir(text,'Registre sua decisão.')
                m['decisao']=text
                self._registro('ceo',text)
                secretaria.preparar_atuais(m)
                self._parar('encerrada','Decisão registrada pelo CEO. A entrega não foi modificada.')
            elif cmd=='encerrar':
                exigir(fase in ('abrindo','debate','consulta','erro','pausada'),'Sem reunião aberta.')
                if fase=='consulta':
                    m['fase']='encerrada'
                    secretaria.preparar_atuais(m)
                    self._parar('encerrada','Consulta encerrada pelo CEO sem decisão.')
                else:
                    exigir(m.get('iniciada'),'Sem reunião iniciada.')
                    if fase in ('erro','pausada') and self.canal!=x.get('canal'):
                        self.canal=None
                        m['modo']='texto'
                    try:self._ler()
                    except (ValueError,KeyError,TypeError,OSError,StopIteration):
                        m['congelado']=True
                        self.canal=None
                        m['modo']='texto'
                        self._evento('chief','Pré-leitura alterada. Encerramento em texto com os dados já registrados, sem novas inferências.')
                    if m.get('destino_fecho')!='encerrada':
                        if m.get('destino_fecho'):
                            secretaria.continuar(m)
                            m['proposta']=''
                        self._marcar_fecho(self.epoca,'encerrada','Encerrada pelo CEO sem decisão.')
                    self._retomar_fecho()
            else:raise ValueError('Ação desconhecida.')
            return deepcopy(m)

    def _retomar_fecho(self):
        self.epoca+=1
        self._limpar_fila()
        self.m.update(fase='fechando',erro='',prazo=None,desde=self.m['seq']+1)
        self._salvar()
        self.trava.notify_all()
        self.thread=threading.Thread(target=self._rodar,args=(self.epoca,'fechar'),daemon=True)
        self.thread.start()

    def _reservar(self,n):
        if not 0<n<=MAX-self.m['chamadas']:raise Capacidade('Limite de chamadas atingido.')
        self.m['chamadas']+=n

    def _escuta(self,a,f):
        return dict(anterior=deepcopy(self.pedidos[a]),fala=deepcopy(f),
                    bloqueada=a in self.m['bloqueios'])

    def _validar_revisao(self,a,f,r):
        # O mesmo contrato vale para resultados do controlador e da inferência local.
        ctx=dict(pauta=self.p,mesa=self.m)
        atores._validar(r,atores._contrato('reconsiderar',ctx))
        atores._coerencia('reconsiderar',r,self.m,self._escuta(a,f))
        motivo=limpo(r['motivo'],240)
        exigir('AUDIO_INDISPONIVEL' not in motivo,'Áudio indisponível para revisão.')
        exigir(not any(p['texto'].strip().casefold() in motivo.casefold()
                       for p in self.pedidos.values()),'Motivo contém rascunho.')
        return dict(acao=r['acao'],motivo=motivo,texto=limpo(r['texto'],480))

    def _retornos(self,x,f):
        itens=x.get('revisoes',[])
        exigir(type(itens) is list and len(itens)<=len(self.ouvintes),'Revisões incompatíveis com a fila.')
        exigir(not itens or f.get('fim_audio'),'Confirme primeiro o fim da fala.')
        vistos=set()
        aceitas={}
        for item in itens:
            exigir(type(item) is dict and item.get('autor') in self.ouvintes and item['autor'] not in vistos,
                   'Ouvinte desconhecido ou repetido.')
            a=item['autor']
            vistos.add(a)
            # Um comprovante ausente/incompleto aciona recuperação só para esta área.
            campos=set(item)-{'autor','acao','texto','motivo'}
            if campos not in ({'ms','audio_tokens'},{'ms','bytes_rtp','sinal'}):continue
            if not all(type(item[c]) is int and item[c]>0 for c in campos):continue
            if 'sinal' in campos and (item['bytes_rtp']<1000 or not 500<item['sinal']<=1_000_000):continue
            try:
                r=self._validar_revisao(a,f,{c:item[c] for c in ('acao','texto','motivo')})
            except (KeyError,ValueError,RuntimeError):
                continue
            aceitas[a]=(r,{c:item[c] for c in campos})
        return aceitas

    def _audio(self,cmd,x):
        m=self.m
        f=m['falando']
        exigir(m['fase'] in EM_CURSO and m['modo']=='live' and self.canal and self.canal==x.get('canal')
               and f and type(x.get('fala')) is int and x['fala']==f['id'] and self.recibo is None
               and self.seq_fala is not None and x['seq']>=self.seq_fala and self._restante()>0,
               'Concessão vencida.')
        fila=m['fila']
        if cmd=='escutar':
            exigir(fila and not self.ouvintes and not f.get('fim_audio'),'Não há escuta pendente.')
            autores=tuple(i['autor'] for i in fila)
            exigir(set(autores)==set(self.pedidos) and len(set(autores))==len(autores)
                   and f['autor'] not in autores,'Fila desatualizada.')
            topico=next(t['questao'] for t in m['topicos'] if t['id']==m['atual'])
            self._reservar(len(fila))
            self.ouvintes=autores
            for i in fila:i.update(escuta='recebendo',fonte='audio')
            self._salvar()
            return dict(ouvintes=[dict(autor=a,anterior=deepcopy(self.pedidos[a]),bloqueada=a in m['bloqueios'])
                                  for a in autores],topico=topico,cultura=deepcopy(m['cultura']))
        if cmd=='fim_audio':
            exigir(self.ouvintes and not f.get('fim_audio'),'Não há áudio pendente.')
        else:
            self.recebidas=self._retornos(x,f)
            self.recibo=f['id']
        if not f.get('fim_audio'):
            self._tempo(f)
            f['fim_audio']=iso()
            self._estado(f['autor'],'Ouvindo')
        for i in fila:
            a=i['autor']
            i.update(escuta='reavaliando',fonte='audio' if cmd=='fim_audio' or a in self.recebidas else 'recuperacao')
            self._estado(a,'Pensando')
        if self.recibo:
            self._confirmar_rito(f)
            m['falando']=None
        self._salvar()
        self.trava.notify_all()
        return deepcopy(m)

    def _inferir(self,k,acao,a,ctx):
        with self.trava:self._vigente(k)
        return self.modelo(acao,a,ctx)

    def _chamar(self,k,acao,papeis,escutas=None):
        with self.trava:
            self._vigente(k)
            m=self.m
            self._reservar(len(papeis))
            for a in papeis:self._estado(a,'Pensando')
            self._salvar()
            # Mesmo corte para todos os candidatos. O texto de quem fica na fila não é exibido.
            quadro=dict(m,restante=self._restante())
            quadro['secretaria']=dict(m['secretaria'],tarefas=[],leituras=[],versoes=m['secretaria']['versoes'][-1:])
            ctx=dict(pauta=self.p,mesa=quadro)
            pend={}
            for a in papeis:
                contexto=deepcopy(ctx)
                if escutas is not None:contexto['escuta']=deepcopy(escutas[a])
                pend[self.pool.submit(self._inferir,k,acao,a,contexto)]=a
        r={}
        while pend:
            with self.trava:self._vigente(k)
            f=next((f for f in pend if f.done()),None)
            if f is None:
                with self.trava:self.trava.wait(.05)
                continue
            with self.trava:
                self._vigente(k)
                a=pend.pop(f);op=f.result();r[a]=op
                if acao!='reconsiderar':self._estado(a,'Ouvindo')
                if acao=='participar':
                    m['posicoes'][a]=dict(acao=op['acao'],motivo=op['motivo'])
                    if op['acao']=='bloquear':m['bloqueios'][a]=op['motivo']
                    elif op['acao']=='convergir' and a in m['bloqueios']:
                        del m['bloqueios'][a]
                        self._evento(a,'Retirou a objeção. '+op['motivo'])
                    if op['acao'] in ('pedir','bloquear'):
                        self.pedidos[a]={c:op[c] for c in ('acao','motivo','texto')}
                        m['fila'].append(dict(autor=a,motivo=op['motivo'],escuta='aguardando'))
                        m['fila'].sort(key=lambda x:(r[x['autor']]['acao']!='bloquear',self._pessoa(x['autor'])['segundos']))
                        self._estado(a,'Mão levantada')
                        self._evento(a,'Pediu a palavra. '+op['motivo'])
                    else:
                        self._evento(a,('Sinalizou convergência. ' if op['acao']=='convergir' else 'Preferiu ouvir. ')+op['motivo'])
                if acao!='reconsiderar':self._salvar()
        return r

    def _um(self,k,acao,a):
        return self._chamar(k,acao,[a])[a]

    def _tempo(self,f):
        dt=(agora()-datetime.fromisoformat(f['em'])).total_seconds()
        self._pessoa(f['autor'])['segundos']+=max(0,round(dt))

    def _reavaliar(self,k,f):
        with self.trava:
            self._vigente(k)
            m=self.m
            fila=tuple(i['autor'] for i in m['fila'])
            if not fila:return
            recebidas=self.recebidas.copy()
            fonte='recuperacao' if m['modo']=='live' else 'texto'
            escutas={a:self._escuta(a,f) for a in fila if a not in recebidas}
            if escutas and fonte=='recuperacao':
                self._evento('chief','Escuta de áudio indisponível para parte da fila. Revisão pelo texto da fala.')
                self._salvar()
        respostas=self._chamar(k,'reconsiderar',tuple(escutas),escutas) if escutas else {}
        with self.trava:
            self._vigente(k)
            exigir(m['falas'][-1]['id']==f['id'] and tuple(i['autor'] for i in m['fila'])==fila,
                   'A fila já avançou.')
            # Validação integral antes de aplicar o lote. Uma falha não concede a palavra a ninguém.
            for a,r in respostas.items():recebidas[a]=(self._validar_revisao(a,f,r),{})
            novas=[]
            for i in m['fila']:
                a=i['autor']
                r,metricas=recebidas[a]
                acao=r['acao']
                origem='audio' if metricas else fonte
                revisao=dict(autor=a,fala=f['id'],orador=f['autor'],acao=acao,motivo=r['motivo'],fonte=origem,em=iso())
                m['revisoes'].append(revisao)
                novas.append((revisao,metricas))
                if acao=='retirar':
                    del self.pedidos[a]
                    self._estado(a,'Ouvindo')
                    if a not in m['bloqueios']:m['posicoes'][a]=dict(acao='ouvir',motivo=r['motivo'])
                else:
                    anterior=self.pedidos[a]
                    anterior.update(acao=acao,motivo=r['motivo'],texto=r['texto'] or anterior['texto'])
                    i.update(motivo=r['motivo'],escuta='reformulada' if acao=='reformular' else 'mantida',fonte=origem)
                    self._estado(a,'Mão levantada')
                label={'retirar':'Baixou a mão. ','manter':'Manteve o pedido de fala. ','reformular':'Reformulou a contribuição. '}
                self._evento(a,label[acao]+r['motivo'])
            m['fila']=[i for i in m['fila'] if i['autor'] in self.pedidos]
            self._limpar_recibo()
            self._salvar()
            for revisao,metricas in novas:self._registrar_revisao(revisao,metricas)

    def _registrar_revisao(self,revisao,metricas):
        """Gancho opcional para instrumentação sem o conteúdo da fala."""

    def _falar(self,k,a,r=None,rito=None):
        with self.trava:
            self._vigente(k);m=self.m
            if r is None:
                exigir(m['fila'] and m['fila'][0]['autor']==a and a in self.pedidos,'Concessão inválida.')
                r=self.pedidos.pop(a)
                m['fila'].pop(0)
            else:exigir(a not in self.pedidos,'Pedido de fala ainda pendente.')
            f=self._registro(a,r['texto'])
            if rito:
                f['rito']=rito
                m['secretaria'][rito].update(fala=f['id'],estado='pendente')
            self._estado(a,'Falando')
            m['falando']=f
            self._limpar_recibo()
            live=m['modo']=='live'
            for i in m['fila']:
                i['escuta']='aguardando' if live else 'recebendo'
                if live:i.pop('fonte',None)
                else:i['fonte']='texto'
            self._salvar()
            self.seq_fala=m['seq']
            tempo=(85 if rito=='fecho' else 45) if live else min(22,max(4,len(f['texto'].split())/3.2))
            self.trava.wait_for(lambda:k!=self.epoca or self.recibo==f['id'] or f.get('fim_audio'),
                                timeout=min(tempo*self.escala,self._restante()))
            self._vigente(k)
            if live and f.get('fim_audio') and self.recibo is None:
                self.trava.wait_for(lambda:k!=self.epoca or self.recibo==f['id'],
                                    timeout=min(25*self.escala,self._restante()))
                self._vigente(k)
            if live and self.recibo!=f['id']:
                self._parar('pausada','Sem confirmação de áudio. Retome em texto ou reconecte a voz.')
                raise Cancelada
            if not live:
                self._confirmar_rito(f)
                self._tempo(f)
                self._estado(a,'Ouvindo')
                m['falando']=None
                for i in m['fila']:i['escuta']='reavaliando'
                self._salvar()
            if rito!='fecho':self._atualizar(k,f)
        try:self._reavaliar(k,f)
        except (Cancelada,Vencida):raise
        except Exception:
            with self.trava:
                if k==self.epoca:
                    self._parar('pausada','Não foi possível revisar a fila com segurança. Os pedidos anteriores foram descartados.')
            raise Cancelada

    def _contexto_resumo(self):
        m=deepcopy(self.m)
        m['restante']=self._restante()
        # As minutas anteriores permanecem no backlog, fora da entrada de novas inferências.
        m['secretaria']['tarefas']=[]
        m['secretaria']['versoes']=m['secretaria']['versoes'][-1:]
        m['secretaria']['leituras']=[]
        m['falas']=[f for f in m['falas'] if not f['interrompida'] and f.get('rito')!='fecho' and f!=m['falando']]
        return dict(pauta=self.p,mesa=m)

    def _atualizar(self,k,f):
        # Uma síntese concorrente de cada vez. As falas e a fila têm prioridade.
        m=self.m
        if m['fase'] not in ('abrindo','debate') or m['chamadas']>=MAX-10:return
        if self.sintese and not self.sintese.done():return
        if self.notas>=7 or self._restante()<14:return
        self.notas+=1
        self._reservar(1)
        ctx=self._contexto_resumo()
        self._salvar()
        self.sintese=self.pool.submit(self._rascunhar,k,f['id'],ctx)

    def _rascunhar(self,k,ate,ctx):
        try:
            r=self._inferir(k,'sintetizar','chief',ctx)
            secretaria.validar(ctx['mesa'],r)
        except Exception:
            # Nunca substituir o último resumo confirmado por uma inferência inválida.
            return
        with self.trava:
            m=self.m
            if k!=self.epoca or m['fase'] not in ('abrindo','debate') or m.get('destino_fecho'):return
            self._vigente(k)
            secretaria.versao(m,r,'chief',ate)
            self._evento('chief','Resumo e próximo passo revistos até a fala '+str(ate)+'.')
            self._salvar()

    def _marcar_fecho(self,k,destino,motivo):
        if k!=self.epoca:raise Cancelada
        m=self.m
        self._cortar()
        if m['fila']:self._evento('chief','Fim da discussão. Pedidos de palavra não atendidos ficam registrados no histórico.')
        self._limpar_fila()
        for a in m['agentes']:a['estado']='Ouvindo'
        if m['prazo']:self.reserva=max(1,self._restante())
        m.update(fase='fechando',destino_fecho=destino,motivo_fecho=motivo,prazo=None,falando=None,fila=[],erro='')
        self._estado('chief','Pensando')
        self._evento('chief','Revisão final da ata e dos próximos passos.')
        self._salvar()
        self.trava.notify_all()

    def _ultima_versao(self,k):
        with self.trava:
            self._vigente(k)
            m=self.m
            ctx=self._contexto_resumo()
            ate=ctx['mesa']['falas'][-1]['id'] if ctx['mesa']['falas'] else 0
            futuro=None
            chave=(m['destino_fecho'],ate,m['cultura']['revisao'])
            if self.ultima_sintese and self.ultima_sintese[0]==chave and not m.get('congelado'):
                futuro=self.ultima_sintese[1]
            elif m['chamadas']<MAX and not m.get('congelado'):
                self._reservar(1)
                self._salvar()
                futuro=self.pool.submit(self._inferir,k,'sintetizar','chief',ctx)
                self.ultima_sintese=(chave,futuro)
        try:
            if not futuro:raise RuntimeError('Limite de chamadas.')
            r=futuro.result(timeout=22)
            secretaria.validar(ctx['mesa'],r)
            fonte='chief'
        except Exception:
            if futuro:futuro.cancel()
            r=secretaria.contingencia(ctx['mesa'])
            fonte='registro'
        with self.trava:
            self._vigente(k)
            if fonte=='registro':self._evento('chief','Síntese do modelo indisponível. Fechamento com base no registro da mesa.')
            v=secretaria.versao(m,r,fonte,ate,True)
            m['secretaria']['fecho'].update(texto=secretaria.leitura(v),versao=v['id'])
            self._salvar()

    def _fechar(self,k):
        with self.trava:
            self._vigente(k)
            m=self.m
            s=m['secretaria']
            dest=m['destino_fecho']
            # Se o prazo venceu no briefing, o owner reabre explicitamente antes da leitura.
            falta=s['abertura']['estado']!='confirmada'
        if falta:
            pergunta=next(t['questao'] for t in m['topicos'] if t['id']==m['atual'])
            self._falar(k,m['owner'],dict(texto='Abro a reunião com a questão da pauta. '+pergunta),rito='abertura')
        if not s['fecho']['texto']:self._ultima_versao(k)
        with self.trava:
            self._vigente(k)
            texto=s['fecho']['texto']
            pendente=s['fecho']['estado']!='lido'
        if pendente:self._falar(k,'chief',dict(texto=texto),rito='fecho')
        with self.trava:
            self._vigente(k)
            exigir(s['fecho']['estado']=='lido' and s['abertura']['estado']=='confirmada','Falta a leitura final.')
            v=s['versoes'][-1]
            exigir(v['final'] and v['id']==s['fecho']['versao'],'Síntese final desatualizada.')
            secretaria.atribuir(m,v)
            secretaria.preparar_atuais(m)
            motivo=m.pop('motivo_fecho')
            m.pop('destino_fecho')
            self._parar(dest,motivo)
            e=self.epoca
        if dest=='escalada':self._forum(e)

    def _cortar(self):
        m=self.m
        if m['falando'] and not m['falas'][-1].get('fim_audio'):
            f=m['falas'][-1]
            f['interrompida']=True
            self._tempo(f)
            if f.get('rito')=='abertura':m['secretaria']['abertura']['estado']='interrompida'
            if f.get('rito')=='fecho':m['secretaria']['fecho']['estado']='interrompido'

    def _confirmar_rito(self,f):
        m=self.m
        if f.get('rito')=='abertura':
            m['abriu']=True
            m['secretaria']['abertura'].update(estado='confirmada',fala=f['id'])
        if f.get('rito')=='fecho':
            m['secretaria']['fecho'].update(estado='lido',fala=f['id'],modo=m['modo'],em=iso())

    def _escalar(self,k,motivo):
        with self.trava:
            if k!=self.epoca:raise Cancelada
            m=self.m
            m['bloqueio']=motivo
            m['escalada']=dict(destino='Fórum executivo',questao=motivo,topico=m['atual'],em=iso(),status='pendente')
            self._marcar_fecho(k,'escalada','Encerrada sem decisão. Impedimento encaminhado ao fórum executivo da Oficina.')
        self._fechar(k)

    def _forum(self,e):
        m=self.m
        # O fórum assessora, sem votar em nome do titular e sem reabrir a sessão.
        try:
            r=self._chamar(e,'avaliar',DIRETORES)
            with self.trava:
                self._vigente(e)
                m['escalada'].update(status='consulta ao CEO',pareceres=r)
                secretaria.preparar_atuais(m)
                for a,d in r.items():self._evento(a,d['motivo'])
                self._evento('chief','Pareceres executivos registrados para consulta ao CEO.')
                self._salvar()
        except (RuntimeError,ValueError,Cancelada):
            with self.trava:
                self._evento('chief','Revisão executiva pendente. Consulte o impedimento antes de prosseguir.')
                self._salvar()

    def _rodar(self,k,acao):
        try:
            try:
                if acao=='fechar':self._fechar(k)
                else:self._conduzir(k,acao)
            except Capacidade:
                self._escalar(k,'Não há capacidade para outra rodada. O fórum deve avaliar os pontos pendentes.')
            except Vencida:
                self._escalar(k,'O tempo disponível terminou antes da conclusão. Reveja as pendências registradas no tópico.')
        except Cancelada:pass
        except Exception as e:
            with self.trava:
                if k!=self.epoca:return
                if acao=='executivo':self.m['forum']=False
                self.m['erro']=str(e) if type(e) in (ValueError,RuntimeError) else 'Uma contribuição não pôde ser confirmada.'
                self._parar('erro' if acao!='executivo' else 'pronta','Preparação ou discussão suspensa. '+self.m['erro'])

    def _conduzir(self,k,acao):
        m=self.m
        if acao=='executivo':
            votos=self._chamar(k,'priorizar',DIRETORES)
            with self.trava:
                self._vigente(k)
                for a in DIRETORES:priorizar(m,a,votos[a])
                if all(v['executivo'] for v in votos.values()):
                    m['bloqueio']='As duas áreas executivas indicaram um impedimento para incluir a questão. Consulte os pareceres.'
                    self._parar('escalada',m['bloqueio'])
                else:
                    m['fase']='pronta'
                    self._evento('chief','Revisão executiva registrada. Prioridade definida por indicações, com desempate pela facilitação.')
                    self._salvar()
            return
        if acao=='abrir':
            with self.trava:
                self._vigente(k)
                m['primeiro']=m['atual']
                m.setdefault('culturas',[deepcopy(m['cultura'])])
            self._falar(k,m['owner'],self._um(k,'abrir',m['owner']),rito='abertura')
            with self.trava:
                self._vigente(k)
                m.update(abriu=True,fase='debate')
                self._salvar()
        pedido=acao=='moderar'
        while True:
            with self.trava:
                self._vigente(k)
                m['posicoes']={}
                if not pedido:m['rodada']+=1
                self._salvar()
            if not pedido:
                self._chamar(k,'participar',AREAS)
                # A moderação recebe a fila ainda aberta após a primeira concessão.
                with self.trava:
                    self._vigente(k)
                    a=m['fila'][0]['autor'] if m['fila'] and self._restante()>10 else None
                if a:self._falar(k,a)
            mod=self._um(k,'moderar','chief')
            with self.trava:
                self._vigente(k)
                self._evento('chief',mod['motivo'])
                op=mod['acao'];resta=self._restante()
                if op=='estender':
                    if m['extensao']==0 and resta<=50:
                        m['extensao']=60
                        m['prazo']=(agora()+timedelta(seconds=60+max(0,resta))).isoformat()
                        self._evento('chief','Prorrogação de um minuto registrada.')
                    else:
                        op='consultar' if resta<25 else 'seguir'
                        self._evento('chief','Prorrogação indisponível. Mantido o horário vigente.')
                self._salvar()
            if op in ('intervir','escalar','estender'):self._falar(k,'chief',mod)
            if op=='escalar':
                self._escalar(k,mod['texto']);return
            # Cada revisão pode reduzir a fila ou substituir a próxima fala.
            fila=False
            while True:
                with self.trava:
                    self._vigente(k)
                    if not m['fila'] or self._restante()<=10:break
                    a=m['fila'][0]['autor']
                fila=True
                self._falar(k,a)
            with self.trava:
                self._vigente(k)
                bloqueios=list(m['bloqueios'].values())
                pendentes=bool(m['fila'])
                limite=(self._restante()<=25 or m['rodada']>=3 or m['chamadas']>=MAX-7)
                if not pendentes and not limite and (pedido or fila or op in ('intervir','seguir','estender') or bloqueios):
                    pedido=False
                    continue
                t=next(t for t in m['topicos'] if t['id']==m['atual'])
                motivo='Uma objeção permaneceu aberta. '+bloqueios[0] if bloqueios else ('Tempo esgotado com pedidos de fala pendentes.' if pendentes else '')
            if motivo:self._escalar(k,motivo);return
            r=self._um(k,'concluir',t['owner'])
            self._falar(k,t['owner'],r)
            with self.trava:
                self._vigente(k)
                m['resultados'].append(dict(topico=t['id'],owner=t['owner'],proposta=r['proposta'],bloqueio=r['bloqueio']))
                seguintes=[x for x in m['topicos'] if not any(s['topico']==x['id'] for s in m['resultados'])]
                motivo=r['bloqueio']
                if not motivo and seguintes:
                    m.update(atual=seguintes[0]['id'],rodada=0,desde=m['seq']+1)
                    self._evento(t['owner'],'Próximo ponto · '+seguintes[0]['titulo'])
                    if self._restante()<25 or m['chamadas']>MAX-8:
                        motivo='Não houve tempo ou capacidade para tratar de '+seguintes[0]['titulo']+'.'
                if not motivo and not seguintes:
                    m['proposta']='\n\n'.join(v['proposta'] for v in m['resultados'])
                    self._marcar_fecho(k,'consulta','Proposta de Produto registrada para decisão do CEO.')
                else:self._salvar()
            if motivo:self._escalar(k,motivo);return
            if not seguintes:self._fechar(k);return
            pedido=False

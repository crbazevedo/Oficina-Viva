"""Conselho Codex. A fila contém intenções, a sala recebe só voz liberada."""
import asyncio
import json
import math
import time
import wave
from dataclasses import dataclass
from pathlib import Path

from sessao import AREAS, CHIEF, TODOS, Inferencia, gravar, hashtexto, serial
from voz import TAXA, VOZES, sintetizar

ORADOR = """Formule você mesmo a fala em português brasileiro natural e direto. Fale como colega próximo, sem título ou direção de cena. Em geral duas ou três frases de 10 a 20 palavras cada. Uma ideia completa por frase. Diga números naturalmente. Fale com colegas que já leram o documento. Evite repetir o que ouviu. Diferencie proposta e autorização. """
ESCUTAR = ORADOR + """
Somente as frases em ouvidas terminaram de tocar. O orador ainda pode se corrigir. Reavalie sua impressão e sua vontade de falar a cada novidade. Escolha ouvir, preparar (em privado), pedir (próxima vez), intervir (pedir uma pausa agora) ou retirar (desistir). Avalie consequências de esperar até o fim da fala e custo de quebrar a ideia. Pode agir em qualquer fase. Não use a vez só para concordar. Defenda o que realmente pode mudar a recomendação. Se faltar critério, avalie se vale propor um ou se falta informação. Em fala inclua sua contribuição quando pedir, preparar ou intervir, senão []. Em alvo apenas o objeto específico.
Retorne nessa ordem {"acao":"ouvir","fala":[],"alvo":"...","posicao":"impressão em até 12 palavras","certeza":"baixa|média|alta","urgencia":"baixa|média|alta","perda":"risco de esperar ou nenhum","rever":"condição de revisão"}"""
FACILITAR = """Como Caio, pode também escolher consultar quando a proposta estiver clara e você quiser verificar o acordo. A primeira frase deve ser a proposta EXATA inteira, com todas as condições que estão em votação, fiel ao que o grupo propôs. Em seguida convide as três áreas a votar e levantar pontos que possam mudar a decisão, sem acrescentar termos nessas frases. Se a discussão precisa avançar, pode facilitar. Não encerre agora."""
ABRIR = ORADOR + """Abra a reunião como responsável por Produto. Dê seu briefing, assuma uma posição concreta para resolver a pendência e organize o que importa decidir. Se cabe um mínimo de participantes e critério de erro proponha-os com justificativa, ou explique seu limite. Não presuma aprovação. {"fala":["...","...","..."]}"""
NEGOCIAR = """Um colega pediu espaço imediato. Você tem a palavra e controla sua cessão, em qualquer fase. Considere o ponto do pedido e o que já se ouviu. Escolha ceder e retomar depois se necessário, breve para ouvir a objeção e retomar, ou concluir seu ponto e devolver a palavra. {"acao":"ceder|breve|concluir","motivo":"até dez palavras"}"""
VOTAR = """A frase em proposta já foi pronunciada pelo Chief. É a única versão em votação. Seu voto é independente. Se há condição ausente ou impedimento, indique qual. Pode pedir espaço imediatamente ou após esta fala, inclusive para um ponto esquecido. Só use sim para apoio integral. {"voto":"sim|nao|ressalva","motivo":"até 18 palavras","acao":"ouvir|pedir|intervir","fala":[]} Em pedir, intervir ou para uma objeção, inclua sua contribuição em primeira pessoa."""
FECHAR = ORADOR + """Como Caio, confira a proposta literal e os três votos. Se sustentam integralmente a mesma recomendação, leia uma síntese fiel com os termos acordados e o próximo passo concreto que ficará no seu backlog. Encerre explicitamente só na última frase, após o resumo. Carlos ainda decide. Não acrescente condições. Caso haja contradição, indique em divergencia o que falta e deixe fala vazia. {"divergencia":"","resumo":"até 28 palavras","proximo":"sua tarefa","fala":["...","...","..."]}"""
IMPASSE = ORADOR + """Não há consenso verificável. Indique pendências, assuma uma tarefa e encerre sem decisão. {"resumo":"pendência","proximo":"sua tarefa","fala":["...","..."]}"""
RETOMAR = ORADOR + """Ouviu o colega que pediu espaço. Pode retomar com uma contribuição atualizada ou desistir com fala vazia. A fala antiga foi descartada. {"acao":"retomar|retirar","fala":["..."]}"""
REVER = """Reavalie sua próxima frase à luz do que se tornou público desde que preparou sua contribuição. A primeira já começou, não a repita. Se a continuação ainda vale, manter. Se perdeu sentido, retirar. Se precisa corrigir, revisar e fornecer somente a nova continuação. {"acao":"manter|retirar|revisar","fala":[]}"""

RESERVA = ORADOR + FACILITAR + """
Escutas podem estar em curso. Prepare em privado uma contribuição condicional apenas para o caso de todos os outros preferirem ouvir. Não deduza concordância nem antecipe o que vão dizer. Considere as ressalvas anteriores ao formular a proposta. {"acao":"consultar|pedir","fala":["...","..."]}"""
CONFIRMAR = VOTAR + """
A redação está INALTERADA desde sua objeção. Compare a proposta literal à ressalva. O que foi dito fora da proposta não a modifica. Se agora aceita a redação como está, sem a mudança, indique também "aceito_sem_mudanca":true e justifique a retirada no motivo. Se ainda precisa de emenda, mantenha sua objeção."""

def reitera(historico,autor,proposta):
    def chave(t):
        return ' '.join((t or '').casefold().split())
    for item in reversed(historico):
        anterior=item.get('votos',{}).get(autor)
        if anterior and chave(item.get('proposta'))==chave(proposta):
            return anterior['voto']!='sim'
    return False

def sem_confirmacao(r):
    return r.get('voto')=='sim' and (r.get('aceito_sem_mudanca') is not True or
            not isinstance(r.get('motivo'),str) or not r['motivo'].strip())

def frases(r,partir=True):
    v=r.get('fala',[])
    if not isinstance(v,list) or len(v)>7 or any(not isinstance(t,str) or not 0<len(t.strip())<=640 for t in v):
        raise ValueError('Formato de voz inválido')
    if not partir or r.get('acao')=='consultar' or 'resumo' in r or 'proximo' in r:
        return tuple(t.strip() for t in v)
    # Respeitar a pontuação da fala. Nunca antecipar texto posterior à faixa.
    # Preservar a proposta literal como unidade atômica da votação.
    import re
    return tuple(p for t in v for p in (
        re.split(r'(?<=[;!?])\s+|(?<=\.)\s+(?=[A-ZÀ-Ý])',t.strip())
        if len(t.strip())>100 else [t.strip()]))

def primeiro(prefixo):
    import re
    m=re.search(r'"fala"\s*:\s*\[\s*(?=")',prefixo)
    if m:
        try:
            v,_=json.JSONDecoder().raw_decode(prefixo[m.end():])
            if isinstance(v,str) and 0<len(v.strip())<=640:
                return v.strip()
        except ValueError:
            pass

def wav(path,pcm):
    tmp=path.with_suffix('.part')
    with wave.open(str(tmp),'wb') as out:
        out.setparams((1,2,TAXA,0,'NONE',''))
        out.writeframes(pcm)
    tmp.replace(path)

@dataclass
class Oferta:
    autor: str
    acao: str
    textos: tuple
    base: int
    ordem: int
    alvo: str=''
    avaliada: bool=False

class Sala:
    def __init__(self,codex,pauta,pasta,publicar):
        self.pasta,self.publicar,self.pauta=pasta,publicar,pauta
        self.api=Inferencia(codex,pasta,self)
        self.falas,self.audios,self.eventos=[],[],[]
        self.fila,self.preparadas,self.ultimas,self.versoes={},{},{},{}
        self.escutas=set()
        self.ordem=self.turno=self.audio_final=self.rodadas=0
        self.atual=self.acordo=self.negociando=self.pendente=None
        self.erros,self.avisos=[],[]
        self.votos,self.detalhe={},{}
        self.consulta=self.inicio=self.foco=None
        self.encerrada=False
        self.notificado=asyncio.Event()
        self.pasta.mkdir(parents=True,exist_ok=True)
        (pasta/'audio').mkdir()
        self.base={k:pauta[k] for k in ('objetivo','dados','leituras','respostas','prioridade')}
        self.minutos=max(2,min(7,int(pauta['agenda']['minutos'])))

    def ms(self):
        return 0 if self.inicio is None else int((time.monotonic()-self.inicio)*1000)

    def emitir(self,tipo,**campos):
        ev={'tipo':tipo,'ms':self.ms(),**campos}
        self.eventos.append(ev)
        with (self.pasta/'eventos.jsonl').open('a') as arq:
            arq.write(serial(ev)+'\n')
        self.publicar(ev)

    def estado(self,a,v):
        self.emitir('estado',autor=a,estado=v)

    def contexto(self,a):
        # Sem transcrição em reprodução, rascunhos ou impressões privadas alheias.
        return dict(pauta=self.base,eu=a,ouvidas=list(self.falas),corte=len(self.falas),
                    anterior=self.ultimas.get(a),pedidos=list(self.fila),
                    turno=self.turno,orador=self.atual.autor if self.atual else None,
                    segundos_restantes=max(0,self.minutos*60-self.ms()//1000),
                    consultas_anteriores=list(self.avisos))

    def sintetizar(self,a,t):
        k=(a,t)
        if k not in self.preparadas:
            self.preparadas[k]=asyncio.create_task(asyncio.to_thread(sintetizar,a,t))
        return self.preparadas[k]

    async def modelo(self,a,tipo,dados,instr):
        parcial=None
        def ler(s):
            nonlocal parcial
            if not parcial:
                parcial=primeiro(s)
                if parcial:
                    self.sintetizar(a,parcial)
        r=await self.api.pedir(a,tipo,dados,instr,ler)
        voz=frases(r)
        if voz:
            self.sintetizar(a,voz[0])
        return r

    def tarefa(self,coro):
        t=asyncio.create_task(coro)
        self.escutas.add(t)
        def pronto(f):
            self.escutas.discard(f)
            if not f.cancelled() and f.exception():
                self.erros.append(type(f.exception()).__name__)
                self.emitir('falha',classe=self.erros[-1])
            self.notificado.set()
        t.add_done_callback(pronto)
        return t

    def retirar(self,a):
        if self.fila.pop(a,None):
            self.emitir('retirada',autor=a)
        if self.acordo and self.acordo[0].autor==a:
            self.acordo=None
        if self.foco==a:
            self.foco=None

    def oferta(self,a,acao,textos,n,alvo=''):
        ant=self.fila.get(a)
        self.ordem+=1
        o=Oferta(a,acao,textos,n,ant.ordem if ant else self.ordem,alvo)
        self.fila[a]=o
        self.emitir('pedido' if not ant else 'revisao',autor=a,acao=acao,base=n)
        self.estado(a,'na fila')
        if self.acordo and self.acordo[0].autor==a:
            self.acordo=None
        self.despachar()
        self.notificado.set()
        return o

    def despachar(self):
        if self.negociando or self.acordo or not self.atual:
            return
        for o in self.fila.values():
            if o.acao=='intervir' and o.autor!=self.atual.autor and not o.avaliada:
                o.avaliada=True
                self.negociando=o
                self.tarefa(self.negociar(self.atual,o,self.turno))
                break

    async def negociar(self,titular,o,turno):
        a=titular.autor
        d=dict(self.contexto(a),pedido=dict(autor=o.autor,alvo=o.alvo),intencao=titular.acao)
        try:
            r=await self.api.pedir(a,'negociação',d,NEGOCIAR)
            acao=r.get('acao')
            valida=(self.atual is titular and self.turno==turno and self.fila.get(o.autor) is o
                    and acao in ('ceder','breve','concluir'))
            self.emitir('negociacao',autor=a,solicitante=o.autor,acao=acao,aplicada=valida,turno=turno)
            if valida:
                if acao=='concluir':
                    self.foco=o.autor
                else:
                    self.acordo=(o,acao)
        finally:
            self.negociando=None
            self.despachar()


    async def escutar(self,a,d,modo='escuta',consulta=None):
        corte=d['corte']
        tag=(d['turno'],corte)
        if modo=='voto':
            instr=CONFIRMAR if reitera(self.avisos,a,consulta) else VOTAR
            d=dict(d,proposta=consulta)
        else:
            instr=ESCUTAR+(FACILITAR if a==CHIEF else '')
            if modo=='conferência':
                instr+='\nO Chief está concluindo. Se houve distorção material ou ponto novo relevante, você ainda pode agir. Se o resumo é fiel, não recapitule.'
        r=await self.modelo(a,modo,d,instr)
        if self.encerrada or self.versoes.get(a,(-1,-1))>=tag or (
            self.atual and self.atual.autor==a) or self.turno!=d['turno']:
            self.emitir('superada',autor=a,base=corte)
            return
        self.versoes[a]=tag
        acao=r.get('acao')
        falas=frases(r)
        if modo=='voto':
            if self.consulta!=consulta or r.get('voto') not in ('sim','nao','ressalva'):
                return
            if instr==CONFIRMAR and sem_confirmacao(r):
                self.emitir('voto_pendente',autor=a,turno=self.turno,base=corte)
                self.estado(a,'confirmação pendente')
                if falas:
                    self.oferta(a,'intervir' if acao=='intervir' else 'pedir',falas,corte,r.get('motivo',''))
                return
            self.votos[a]=dict(voto=r['voto'],motivo=r.get('motivo',''),base=corte)
            self.emitir('voto',autor=a,turno=self.turno,**self.votos[a])
            if r['voto']!='sim' and falas and acao!='intervir':
                acao='pedir'
        else:
            self.ultimas[a]={k:r.get(k,'') for k in ('acao','alvo','posicao','certeza','urgencia','perda','rever')}
            self.emitir('impressao',autor=a,base=corte,acao=acao)
        if acao=='consultar' and (a!=CHIEF or len(falas)<2):
            acao='pedir'
        if acao in ('pedir','intervir','consultar') and falas:
            self.oferta(a,acao,falas,corte,r.get('alvo') or r.get('motivo',''))
        elif acao in ('ouvir','preparar','retirar'):
            self.retirar(a)
            self.estado(a,'preparando' if acao=='preparar' else 'ouvindo')
        if modo=='voto' and self.unanime() and not self.fila:
            self.pendente=self.tarefa(self.conclusao(False))

    def unanime(self):
        return bool(self.consulta and set(self.votos)==set(AREAS)
                    and all(v['voto']=='sim' for v in self.votos.values()))

    async def conclusao(self,impasse):
        d=dict(self.contexto(CHIEF),proposta=self.consulta,votos=dict(self.votos))
        r=await self.modelo(CHIEF,'síntese',d,IMPASSE if impasse else FECHAR)
        if r.get('divergencia') or not frases(r):
            self.avisos.append(dict(revisar=r.get('divergencia','Síntese ausente')))
            return None
        self.detalhe=r
        return Oferta(CHIEF,'impasse' if impasse else 'fechar',frases(r),d['corte'],0)

    def ouvintes(self,oferta,indice,ultimo):
        """Reagir a unidades de sentido concluídas. Sem acesso à próxima frase."""
        if oferta.acao=='consultar':
            if indice>0:
                return
            self.consulta=self.falas[-1]['texto']
            self.rodadas+=1
            self.emitir('consulta',turno=self.turno,proposta=self.consulta)
            modo='voto'
        elif oferta.acao in ('fechar','impasse'):
            if ultimo:
                return
            modo='conferência'
        else:
            modo='escuta'
        for a in TODOS:
            if a==oferta.autor:
                continue
            self.estado(a,'reconsiderando' if a in self.fila else 'refletindo')
            self.tarefa(self.escutar(a,self.contexto(a),modo,self.consulta))

    async def pausa(self,ms):
        while self.ms()<ms:
            await asyncio.sleep((ms-self.ms())/1000)

    async def frase(self,o,t):
        pcm=await self.sintetizar(o.autor,t)
        if not pcm or len(pcm)%2:
            raise ValueError('Faixa de voz inválida')
        num=len(self.audios)+1
        nome=f'{num:03}.wav'
        wav(self.pasta/'audio'/nome,pcm)
        dur=math.ceil(len(pcm)*1000/(2*TAXA))
        # A fonte só passa a existir na rota pública nesta posição da trilha.
        inicio=self.ms()
        assert inicio>=self.audio_final
        self.audios.append((inicio,pcm))
        self.audio_final=inicio+dur
        self.emitir('fala',ms=inicio,autor=o.autor,arquivo=nome,duracao_ms=dur,turno=self.turno)
        await self.pausa(self.audio_final)
        self.emitir('fim_fala',ms=self.audio_final,turno=self.turno,autor=o.autor)
        # O livro de frases é a única fonte de transcrição compartilhada.
        item=dict(id=num,turno=self.turno,autor=o.autor,texto=t,fim=self.audio_final)
        self.falas.append(item)
        self.emitir('legenda',**item)

    async def revisar(self,o):
        d=self.contexto(o.autor)
        # Somente o próprio agente recebe o seu rascunho privado.
        d['minha_reserva']=list(o.textos)
        d['base_reserva']=o.base
        return await self.modelo(o.autor,'revisão',d,REVER)

    async def tocar(self,o):
        self.turno+=1
        self.atual=o
        self.acordo=None
        self.fila.pop(o.autor,None)
        self.emitir('concessao',autor=o.autor,turno=self.turno,base=o.base,acao=o.acao)
        self.estado(o.autor,'falando')
        self.despachar()
        partes=list(o.textos)
        if not partes:
            raise ValueError('Concessão sem fala')
        for t in partes:
            self.sintetizar(o.autor,t)
        revisar=None
        if o.acao=='consultar' and o.base<len(self.falas):
            self.emitir('proposta_condicional',autor=CHIEF,base=o.base,turno=self.turno)
        if o.base<len(self.falas) and len(partes)>1 and o.acao in ('pedir','intervir','retomar'):
            revisar=self.tarefa(self.revisar(o))
        corte=None
        i=0
        while partes:
            t=partes.pop(0)
            await self.frase(o,t)
            if revisar and revisar.done():
                if not revisar.cancelled() and not revisar.exception():
                    nova=revisar.result()
                    if nova.get('acao')=='retirar':
                        partes=[]
                    elif nova.get('acao')=='revisar' and frases(nova) and i==0:
                        partes=list(frases(nova))
                    self.emitir('reavaliacao',autor=o.autor,acao=nova.get('acao'),turno=self.turno)
                revisar=None
            if self.acordo and self.fila.get(self.acordo[0].autor) is self.acordo[0]:
                pedido,tipo=self.acordo
                if partes:
                    corte=pedido
                    self.emitir('interrupcao',autor=pedido.autor,titular=o.autor,turno=self.turno,acordo=tipo)
                    break
                self.foco=pedido.autor
            # Uma objeção ainda em aberto invalida a frase de encerramento.
            if partes and o.acao in ('fechar','impasse') and self.fila:
                self.emitir('reabertura',autor=CHIEF,turno=self.turno)
                break
            self.ouvintes(o,i,not partes)
            if len(partes)==1 and o.acao in ('fechar','impasse'):
                # A despedida não ultrapassa a conferência da última ideia.
                await self.drenar()
                if self.fila or (o.acao=='fechar' and not self.unanime()):
                    if self.acordo and self.fila.get(self.acordo[0].autor) is self.acordo[0]:
                        corte=self.acordo[0]
                        self.emitir('interrupcao',autor=corte.autor,titular=o.autor,turno=self.turno,acordo=self.acordo[1])
                    self.emitir('reabertura',autor=CHIEF,turno=self.turno)
                    break
            i+=1
            if partes:
                await asyncio.sleep(.105)
        self.estado(o.autor,'ouvindo')
        self.atual=None
        self.acordo=None
        return corte, bool(partes)

    def escolher(self):
        if self.foco and self.foco in self.fila:
            return self.fila[self.foco]
        # Nada de precedência por cargo. Uma consulta não ultrapassa uma mão.
        return min(self.fila.values(),key=lambda v:(v.acao=='consultar',v.ordem),default=None)

    async def drenar(self):
        while self.escutas:
            await asyncio.wait(list(self.escutas),return_when=asyncio.FIRST_COMPLETED)
            await asyncio.sleep(0)

    async def vez(self):
        # O facilitador trabalha em paralelo, sem ganhar precedência na fila.
        # A reserva privada só pode ser usada no corte que a originou.
        reserva=None
        while True:
            escolha=self.escolher()
            if escolha:
                if reserva:
                    self.emitir('reserva_descartada',autor=CHIEF,base=d['corte'])
                if self.foco==escolha.autor:
                    self.foco=None
                return escolha
            if reserva is None:
                d=self.contexto(CHIEF)
                reserva=self.tarefa(self.modelo(CHIEF,'reserva',d,RESERVA))
            if reserva.done() and not self.escutas-{reserva}:
                break
            self.notificado.clear()
            await self.notificado.wait()
        r=reserva.result()
        if not frases(r) or d['corte']!=len(self.falas) or d['turno']!=self.turno:
            raise ValueError('Reserva ausente ou desatualizada')
        acao='consultar' if r.get('acao')=='consultar' and len(frases(r))>1 else 'pedir'
        return Oferta(CHIEF,acao,frases(r),d['corte'],0)

    async def retomar(self,titular):
        d=self.contexto(titular)
        r=await self.modelo(titular,'devolução',d,RETOMAR)
        if r.get('acao')=='retomar' and frases(r):
            return Oferta(titular,'retomar',frases(r),d['corte'],0)

    def mix(self):
        n=max(self.ms(),self.audio_final)
        pcm=bytearray(2*TAXA*n//1000)
        for inicio,b in self.audios:
            offset=2*TAXA*inicio//1000
            pcm[offset:offset+len(b)]=b
        wav(self.pasta/'audio.wav',pcm)


    async def discutir(self):
        self.estado('produto','preparando')
        r=await self.modelo('produto','fala',self.contexto('produto'),ABRIR)
        proxima=Oferta('produto','abrir',frases(r),0,0)
        devolver=[]
        while True:
            if self.ms()>600000 or self.api.n>=179:
                raise RuntimeError('Sessão suspensa por limite técnico')
            o=proxima
            if o.acao=='consultar':
                self.consulta=None
                self.votos={}
                self.pendente=None
            corte,incompleta=await self.tocar(o)
            if corte:
                devolver.append(o.autor)
                self.foco=None
                proxima=corte
                if o.acao in ('consultar','fechar'):
                    self.avisos.append(dict(proposta=self.consulta,estado='interrompida'))
                    self.consulta=None
                continue
            if o.acao in ('fechar','impasse') and not incompleta:
                return 'recomendação' if o.acao=='fechar' else 'impasse'
            if devolver:
                a=devolver.pop()
                self.emitir('devolucao',autor=a)
                redacao=await self.retomar(a)
                if redacao:
                    self.emitir('retomada',autor=a)
                    proxima=redacao
                    continue
                self.retirar(a)
            if o.acao=='consultar':
                # Uma consulta exige os três votos dessa versão. Ausência não vale sim.
                await self.drenar()
                if self.unanime() and not self.fila and self.pendente and not self.pendente.exception():
                    if self.pendente.result():
                        proxima=self.pendente.result()
                        continue
                self.avisos.append(dict(proposta=self.consulta,votos=dict(self.votos),estado='reaberta'))
                self.emitir('reabertura',autor=CHIEF,turno=self.turno)
            if (self.rodadas>=3 or self.ms()>self.minutos*60000 or self.api.n>=143) and not self.fila:
                await self.drenar()
                if not self.fila:
                    proxima=await self.conclusao(True)
                    if not proxima:
                        raise RuntimeError('Sem fechamento verificável')
                    continue
            proxima=await self.vez()

    async def rodar(self):
        self.inicio=time.monotonic()
        self.emitir('inicio',ms=0,protocolo=2,titulo=self.pauta['titulo'],contexto=self.pauta['contexto'],
                    leituras=list(self.pauta['leituras']),vozes=VOZES,modelo=self.api.codex.model)
        status='interrompida'
        try:
            status=await asyncio.wait_for(self.discutir(),timeout=680)
        finally:
            self.encerrada=True
            trabalhos=list(self.escutas)
            for t in trabalhos:
                t.cancel()
            await asyncio.gather(*trabalhos,return_exceptions=True)
            # Drenar trabalhos de voz privada. O material privado não entra no WAV.
            await asyncio.gather(*self.preparadas.values(),return_exceptions=True)
            met=dict(chamadas=self.api.n,turnos=self.turno,buscas=0)
            for k,tipo in [('impressoes','impressao'),('pedidos','pedido'),('interrupcoes','interrupcao')]:
                met[k]=sum(e['tipo']==tipo for e in self.eventos)
            met['consultas']=self.rodadas
            met['votos']=sum(e['tipo']=='voto' for e in self.eventos)
            proposta=self.consulta if status=='recomendação' else None
            detalhe=self.detalhe if status!='interrompida' else {}
            decisao=proposta or ('Sem consenso' if status=='impasse' else 'Sessão incompleta')
            proximo=detalhe.get('proximo','Revisar a sessão incompleta antes de retomar.')
            ata=dict(status=status,recomendacao=proposta,decisao_ceo=None,erros=self.erros,
                     resumo=detalhe.get('resumo',''),proximo=proximo,metricas=met,votos=self.votos,
                     falas=self.falas,historico=self.avisos)
            gravar(self.pasta/'ata.json',ata)
            gravar(self.pasta/'backlog.json',dict(owner=CHIEF,tarefa=proximo,enviado=False,
                   estado='aguardando Carlos' if proposta else 'pendente',pauta=self.pauta['versao']))
            self.mix()
            self.emitir('fim',status=status,decisao=decisao,proximo=proximo,resumo=ata['resumo'],metricas=met)
        return ata

def conferir_pauta(pauta):
    dados={k:pauta[k] for k in ('titulo','contexto','objetivo','dados','agenda')}
    if (hashtexto(serial(dados))!=pauta['versao'] or set(pauta['leituras'])!=set(TODOS) or
        any(r.get('versao')!=pauta['versao'] for r in pauta['leituras'].values())):
        raise ValueError('Documento alterado ou sem as quatro leituras')

async def servir(pauta,pasta,porta,filmar):
    from codex_stream import Codex
    from servidor import Servidor
    conferir_pauta(pauta)
    pasta=pasta.resolve()
    pasta.mkdir(parents=True,exist_ok=True)
    if any(pasta.iterdir()):
        raise FileExistsError('Escolha um diretório vazio para preservar capturas anteriores')
    loop=asyncio.get_running_loop()
    iniciar=asyncio.Event()
    async with Codex() as c:
        with Servidor(pasta,porta,lambda:loop.call_soon_threadsafe(iniciar.set)) as http:
            sala=Sala(c,pauta,pasta,http.publicar)
            print(http.url,flush=True)
            processo=None
            if filmar:
                processo=await asyncio.create_subprocess_exec('node',str(Path(__file__).with_name('gravar.cjs')),
                    '--url',http.url,'--saida',str(pasta))
            try:
                await asyncio.wait_for(iniciar.wait(),timeout=45 if filmar else 900)
                ata=await sala.rodar()
                print(ata['status'],ata['metricas'],flush=True)
            finally:
                if processo:
                    if await asyncio.wait_for(processo.wait(),timeout=155):
                        raise RuntimeError('Falhou a montagem da gravação')
                else:
                    await asyncio.sleep(5)

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument('pauta',type=Path)
    p.add_argument('saida',type=Path)
    p.add_argument('--porta',type=int,default=18764)
    p.add_argument('--gravar',action='store_true')
    a=p.parse_args()
    asyncio.run(servir(json.loads(a.pauta.read_bytes()),a.saida,a.porta,a.gravar))

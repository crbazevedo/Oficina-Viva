"""Verificação de deliberação com base nas ações e nos recibos, sem rede."""
from revisao import normal
import re

AREAS={'produto','engenharia','qualidade'}

def consulta_expressa(texto):
    import unicodedata
    t=''.join(c for c in unicodedata.normalize('NFD',texto.lower()) if not unicodedata.combining(c))
    return any(re.search(r'\b(concordam|todo (o )?mundo (concorda|esta de acordo|e a favor|apoia)|voce concorda\b[^?？]*\balguem (ainda )?(tem|ve) (algo|alguma ressalva|alguma objecao)|apoiam|ratificam|ha consenso|estao (todos )?de acordo|todos (de acordo|a favor|favoraveis)|ha (alguma )?objec(ao|oes)|alguem (tem|ve) (alguma )?objec(ao|oes)|alguem (ainda )?tem (algo que (mudaria|pode mudar|possa mudar) (essa|esta|a) (decisao|escolha|proposta)|uma condicao (especifica )?que (impediria|impeca|impede) (seguir|avancar) com (o teste|a proposta|a recomendacao|o plano))|^(pessoal|gente|time),? podemos (seguir|avancar) com (o teste|a proposta|a recomendacao|o plano))\b',' '.join(q.split()))
               for q in re.findall(r'[^.!?？]+[?？]',t))

def conferir(ev,exigir,out):
    fila=[];votos={};falas={};resultados={};perguntas={};consenso=None;encerrado=False
    votos_validos={};debate={};concessoes=0;total=0;avaliados=set();contagem=0
    passagens={};rapidas=set();fluxo=ev[0].get('protocolo')==9
    for e in ev:
        t=e['tipo'];n=e.get('turno');a=e.get('autor')
        if fluxo and t=='pressao':
            passagens[n,a]=e['resultado']
        elif fluxo and t=='passagem' and e['acao']!='reavaliar':
            d=passagens[n,a]
            exigir(d['acao']==e['acao'] and not d['abstencao'],'Intenção fora da decisão de vez.')
            resultados[n,a]=d
            if e['acao'] in ('manter','pedir'):rapidas.add(n)
        elif t=='fila':
            fila=e['fila']
        elif t=='vez':
            exigir(not encerrado,'Concessão após o fecho.')
            if e['rito']=='fecho':
                exigir(not fila and consenso==n-1 and a=='chief','Fecho sem consenso atual ou com fila.')
                encerrado=True;concessoes+=1
            elif e['rito']!='consulta':consenso=None
        elif t=='fala':
            falas[n]=e
            if e['rito']=='consulta':
                exigir(n in perguntas and a=='chief','Consulta sem convocação.')
                votos={}
            if e['rito']!='fecho':
                exigir(not re.search(r'\b(declaro encerrad[ao]|reuniao encerrada|encerro a reuniao|damos por encerrad[oa])\b',normal(e['texto'])),'Houve despedida fora do fecho.')
        elif t=='ferramenta' and e['operacao'] in ('refletir','lapidar','facilitar','votar'):
            debate[n,a,e['operacao']]=e['valor']
        elif t=='decisao':
            d=e['resultado'];h=e['hipotese'];op=e['etapa']
            v=debate.get((n,a,op))
            exigir(v is not None and (op=='facilitar' or v.get('acao')==h['acao']),'Hipótese sem autor Live.')
            avaliados.add((n,a))
            resultados[n,a]=d
            contagem+=1
            total+=int(d['origem']=='decisions')
        elif t=='revisao':
            exigir((n,a) in resultados or any(x.get('turno')==n and x.get('autor')==a and x['tipo']=='incidente' for x in ev),'Intenção sem avaliação.')
        elif t=='argumento':
            exigir(e['id']=='a'+str(n) and a==falas[n]['autor'] and
                   (not e['alvo'] or e['alvo'] in {'a'+str(j) for j in falas if j<n}),'Referência argumentativa inválida.')
        elif t=='voto':
            if ev[0].get('continua'):
                exigir(n in falas and falas[n]['rito']=='consulta' and perguntas.get(n)
                       and consulta_expressa((falas[n].get('segmentos') or [falas[n]])[-1]['texto'])
                       and e['ms']>=falas[n]['fim'] and any(x['tipo']=='recebido' and
                       x['turno']==n and x['autor']==a and x['ms']<=e['ms'] for x in ev),
                       'Voto antes do fim da pergunta ou sem áudio confirmado.')
            if fluxo:
                v=debate.get((n,a,'votar'))
                exigir((e['valido'] and v and v['voto']==e['voto']) or
                    (not e['valido'] and e['voto']=='abstenção' and e['material']),'Voto sem posição válida.')
            exigir(n in perguntas and a in AREAS and a not in votos and ((n,a) in avaliados or e['voto']=='abstenção' and e['material'] and any(x['tipo']=='incidente' and x.get('turno')==n and x.get('autor')==a for x in ev)) and e['recebido'],'Voto duplicado, sem escuta ou sem avaliação.')
            exigir(any(e['voto']==debate.get((n,a,k),{}).get('voto') for k in ('refletir','lapidar','votar')) or e['voto']=='abstenção','Voto alheio à sessão.')
            votos[a]=e
        elif t=='consulta':
            if e['estado']=='aberta':
                perguntas[n]=e['proposta'];consenso=None;votos={}
            elif e['estado']=='reformulada':
                f=falas[n]
                exigir(ev[0].get('contraste') and n in perguntas and not votos and f['rito']=='consulta'
                       and (f.get('segmentos') or [f])[-1]['texto']==e['pergunta']==e['proposta'],
                       'Alteração de proposta divergente do áudio.')
                perguntas[n]=e['proposta']
            elif e['estado']=='consenso':
                exigir(n in perguntas and perguntas[n] and perguntas[n]==e['proposta'] and
                       falas[n]['rito']=='consulta' and consulta_expressa(falas[n]['texto']) and not fila and
                       set(votos)==AREAS and all(v['turno']==n and v['voto']=='concordo' and
                          not v['mao'] and not v['material'] for v in votos.values()),'Consulta inconclusiva declarada unânime.')
                consenso=n;votos_validos=dict(votos)
    exigir(contagem>0 and total>0,'Sem avaliações da Decisions API.')
    livres={e['turno'] for e in ev if e['tipo']=='paralelo_livre' and e['autor']=='chief'}
    def direta(n,f):
        if not ev[0].get('agil'):return False
        if n in livres:
            return n+1 in falas and falas[n+1]['rito'] in ('pergunta','debate','revisao','correcao') and any(
                r['tipo']=='revisao' and r['turno']==n and r['autor']==falas[n+1]['autor']
                and r['acao'] not in ('ouvir','retirar','refinar') and not r['inconclusiva'] and r.get('conteudo') for r in ev)
        seguinte={'pergunta':'explicacao','explicacao':'confirmacao'}.get(f['rito'])
        return bool(seguinte and falas.get(n+1,{}).get('rito')==seguinte and any(
            e['tipo']=='duvida' and e.get(f['rito'])==n and e.get(seguinte)==n+1 for e in ev))
    exigir(all((n,'chief') in avaliados or direta(n,f) or n in rapidas and n+1 in falas and falas[n+1]['rito']=='debate'
               and (n,falas[n+1]['autor']) in passagens for n,f in falas.items() if f['rito'] not in ('fecho','impasse')),'Falta avaliação do Chief.')
    exigir((concessoes==1 and len(votos_validos)==3) or (not concessoes and any(x['tipo']=='impedimento' for x in ev)),'Fecho ou impasse inválido.')
    out.update(consultas=len(perguntas),consenso=bool(votos_validos),fechos=concessoes,decisions=total,avaliacoes=contagem)

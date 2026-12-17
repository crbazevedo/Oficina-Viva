"""Abertura condicionada à revisão exata que gerou a pauta."""
from pathlib import Path
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from collections import Counter
import hashlib,os,json,tempfile
TZ=ZoneInfo('America/Sao_Paulo')
PAPEIS={'produto':'Produto','chief':'Chief of Staff','engenharia':'Engenharia','qualidade':'Qualidade'}
AREAS=tuple(k for k in PAPEIS if k!='chief')
DIRETORES=('estrategia','operacoes')
# A cultura editável orienta o estilo. O rito permanece no prompt em toda revisão.
RITO="""Toda reunião tem abertura e encerramento. A pessoa responsável pela pauta abre com um briefing e apresenta as recomendações. O Chief of Staff facilita a conversa, cuida do tempo e atualiza o resumo executivo (TL;DR) e o próximo passo ao longo da reunião. A cada mudança, reveja as ressalvas, o que foi resolvido e o que depende do CEO.
Reserve tempo para a leitura final. Ao encerrar, o Chief of Staff lê em voz alta o TL;DR e o próximo passo, pelo qual responde no backlog. Uma nova reunião exige uma questão concreta que justifique reunir o grupo. Caso contrário, prepare a ata para o time e a liderança. Diante de impasse, prepare a questão para o fórum executivo. Envios, convites e agendamentos dependem de autorização. A cultura editável não substitui estas responsabilidades."""
PADRAO=dict(prompt='Conteste premissas com respeito. Mostre o efeito na experiência de quem usa o produto. Prefira um teste pequeno e reversível quando faltar evidência.',debate=70,ritmo=65,evidencia=80,revisao=1)
def agora():
    return datetime.now(TZ)
def iso():
    return agora().isoformat(timespec='milliseconds')
def exigir(ok,texto):
    if not ok:raise ValueError(texto)
def serial(x):
    return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':'))
def escrever(dest,obj):
    with tempfile.NamedTemporaryFile(mode='w',dir=dest.parent,encoding='utf-8',delete=False) as f:
        f.write(serial(obj));f.flush();os.fsync(f.fileno())
    os.replace(f.name,dest)
def versao(p):
    dados=[p.get(k) for k in ('id','versao','secoes','comentarios','agenda','sintese','inicio','minutos')]
    return hashlib.sha256(serial(dados).encode()).hexdigest()
def validar(p):
    exigir(isinstance(p['id'],str) and p['id'].strip() and p['fase']=='pronta' and not p['erro'],'A pré-leitura precisa estar pronta.')
    exigir({a['id'] for a in p['agentes'] if a['check']}==set(PAPEIS),'Leituras pendentes para esta revisão.')
    por_id={s['id']:s['texto'] for s in p['secoes']}
    for papel in PAPEIS:
        leitura=p['agenda'] if papel=='chief' else next((c for c in p['comentarios'] if c['autor']==papel and not c['pai']),None)
        exigir(leitura and leitura['citacao'] and leitura['citacao'] in por_id.get(leitura['secao'],''),'Uma leitura perdeu o trecho citado.')
def cultura(pasta):
    perfil=Path(pasta)/'cultura.json'
    return json.loads(perfil.read_text()) if perfil.is_file() else PADRAO.copy()

def novo(p,pasta=None):
    validar(p)
    return dict(titulo=p['titulo'],seq=0,versao=versao(p),agenda=p['inicio'],minutos=p['minutos'],prazo=None,fase='preparando',erro='',
        owner='produto',objetivo='',topicos=[],atual='',prioridades=[],cultura=cultura(pasta) if pasta else PADRAO.copy(),posicoes={},resultados=[],
        agentes=[dict(id=k,nome=v,estado='Preparado',segundos=0) for k,v in PAPEIS.items()],fila=[],falas=[],falando=None,
        eventos=[],proposta='',bloqueio='',decisao='',modo='texto',checks=4,chamadas=0,rodada=0,extensao=0)
def evento(m,autor,texto):
    m['eventos'].append(dict(autor=autor,em=iso(),texto=texto))
def priorizar(m,autor,r):
    exigir(autor in DIRETORES+('chief',),'Somente a facilitação ou o fórum podem priorizar.')
    m['prioridades'].append(dict(r,autor=autor))
    votos=Counter(a['topico'] for a in m['prioridades'])
    m['atual']=votos.most_common(1)[0][0]
    evento(m,autor,'Prioridade proposta · '+r['motivo'])
def preparar(pasta):
    # Somente a preparação solicitada. Não inicia a sala nem faz chamadas de mídia.
    from .atores import decidir
    pasta=Path(pasta).resolve()
    confirmado=pasta/'pauta.json'
    p=json.loads((pasta/'preparo.json').read_text())
    validar(p)
    if confirmado.exists():
        exigir(versao(json.loads(confirmado.read_text()))==versao(p),'A preparação mudou após a confirmação.')
    else:
        escrever(confirmado,p)
    dest=pasta/'inicial.json'
    m=json.loads(dest.read_text()) if dest.exists() else novo(p,pasta)
    exigir(m['versao']==versao(p),'Pauta diferente.')
    if m['fase']=='pronta':return
    def pedir(acao,id):
        exigir(m['chamadas']<5,'Limite de preparação atingido.')
        m['chamadas']+=1
        escrever(dest,m)
        print(iso(),acao,id,m['chamadas'],flush=True)
        return decidir(acao,id,dict(pauta=p,mesa=m))
    if not m['topicos']:
        r=pedir('organizar',m['owner'])
        m.update(objetivo=r['objetivo'],topicos=[dict(t,owner=m['owner'],id='t'+str(i+1)) for i,t in enumerate(r['topicos'])])
        evento(m,m['owner'],'Organizei os tópicos a partir das respostas à pré-leitura.')
        escrever(dest,m)
    if not m['prioridades']:
        priorizar(m,'chief',pedir('priorizar','chief'));escrever(dest,m)
    if m['prioridades'][0]['executivo']:
        for a in DIRETORES:
            if not any(i['autor']==a for i in m['prioridades']):
                priorizar(m,a,pedir('priorizar',a));escrever(dest,m)
    if all(i['executivo'] for i in m['prioridades']):
        m['fase']='escalada';m['bloqueio']='As áreas executivas também apontaram um impedimento de alçada. É necessária orientação do CEO.'
        evento(m,'chief',m['bloqueio'])
    else:
        m['fase']='pronta'
        evento(m,'chief','Leituras validadas. Produto abrirá o encontro quando o CEO iniciar a sala.')
    m['seq']+=1
    escrever(dest,m)
    print(iso(),m['fase'],m['atual'],m['prioridades'],flush=True)
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('pasta',type=Path)
    preparar(parser.parse_args().pasta)

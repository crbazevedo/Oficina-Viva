"""Projeção da ata e tarefas dentro da mesma gravação atômica da mesa."""
from .agenda import iso,exigir,evento
from . import atores
from copy import deepcopy
from hashlib import sha256

def nova(m):
    return dict(origem='reuniao',abertura=dict(autor=m['owner'],estado='pendente',fala=None),
                versoes=[],fecho=vazio(),tarefas=[],leituras=[])

def vazio():
    return dict(estado='pendente',fala=None,modo=None,texto='')

def continuar(m):
    s=m['secretaria']
    if s['fecho'].get('texto') or s['origem']=='posterior':
        s['leituras'].append(dict(s['fecho'],origem=s['origem']))
    s.update(fecho=vazio(),origem='reuniao')
    for t in s['tarefas']:
        if t['status']!='superada':
            t.update(status='superada',atualizado=iso())
    m.pop('destino_fecho',None)
    m.pop('motivo_fecho',None)
    m.pop('escalada',None)
    m['bloqueio']=''

def validar(m,r):
    ctx=dict(mesa=m,pauta={})
    atores._validar(r,atores._contrato('sintetizar',ctx))
    atores._coerencia('sintetizar',r,m)
    exigir((r['tipo']=='escalar')==(m.get('destino_fecho')=='escalada'),'Destino de acompanhamento divergente.')

def versao(m,r,fonte,ate,final=False):
    s=m['secretaria']
    anterior=s['versoes'][-1] if s['versoes'] else None
    if anterior and anterior['ate']>ate:raise ValueError('Resumo superado.')
    v=dict(id=len(s['versoes'])+1,ate=ate,em=iso(),fonte=fonte,origem=s['origem'],final=final,
        resumo=r['resumo'],proximo=r['proximo'],tipo=r['tipo'])
    s['versoes'].append(v)
    return v

def abreviar(txt,n=202):
    txt=' '.join(txt.split())
    return txt if len(txt)<=n else txt[:n-1].rsplit(' ',1)[0]+'…'

def contingencia(m):
    """Em falha do modelo só reproduzir conteúdo presente na mesa com alçada explícita."""
    dest=m.get('destino_fecho')
    if dest=='escalada':
        return dict(resumo='Sem decisão. '+abreviar(m['bloqueio']),tipo='escalar',
                    proximo='preparar para o fórum executivo a questão em aberto e as objeções registradas.')
    if dest=='consulta':
        resumo='Produto apresentou uma recomendação em '+str(len(m['resultados']))+' pontos. A decisão cabe ao CEO. Todas as condições constam da proposta e acompanharão a ata.'
    elif dest=='encerrada':
        resumo='Encerramos sem decisão sobre '+abreviar(m['objetivo']).rstrip('.')+'.'
    else:
        ultima=next((f for f in reversed(m['falas']) if not f['interrompida']),None)
        resumo='Em discussão. '+abreviar(ultima['texto'] if ultima else m['objetivo'])
    return dict(resumo=resumo,tipo='circular',
                proximo='preparar a ata para o time e a liderança, com as ressalvas e questões pendentes.')

def leitura(v):
    t=v['proximo']
    return 'Em resumo. '+v['resumo'].rstrip('. ') + '. Vou '+t[0].lower()+t[1:].rstrip('. ')+'. Obrigado. Encerramos por aqui.'

def atribuir(m,v):
    s=m['secretaria']
    chave=m['versao'][:12]+'-chief-'+str(v['id'])
    atual=next((t for t in s['tarefas'] if t['id']==chave),None)
    if atual:return atual
    destino={'circular':'Time e liderança','reunir':'Responsável pela pauta e áreas envolvidas','escalar':'Fórum executivo'}[v['tipo']]
    t=dict(id=chave,owner='chief',titulo=v['proximo'][0].upper()+v['proximo'][1:],versao=v['id'],
           origem=s['origem'],tipo=v['tipo'],em=iso(),destino=destino,status='pendente',material='')
    s['tarefas'].append(t)
    evento(m,'chief','Adicionei ao meu backlog de acompanhamento. '+t['titulo'])
    return t

def preparar(m,identificador):
    s=m['secretaria']
    t=next((t for t in s['tarefas'] if t['id']==identificador and t['owner']=='chief'),None)
    exigir(t and t['status']!='superada' and s['versoes'][-1]['id']==t['versao'],'Tarefa ausente ou superada.')
    v=s['versoes'][-1]
    destino=m.get('destino_fecho',m['fase'])
    consulta=destino=='consulta' and not m['decisao']
    status='aguardando_decisao' if consulta else 'preparada'
    titulo={'circular':'Minuta de ata','reunir':'Proposta de nova reunião','escalar':'Consulta ao fórum executivo'}[v['tipo']]
    conteudo=[titulo+' · '+m['titulo'],t['destino'],'Síntese da discussão',v['resumo']]
    if m.get('proposta'):conteudo.extend(['Recomendação de Produto',m['proposta']])
    if m.get('bloqueio'):conteudo.extend(['Impedimento',m['bloqueio']])
    if m['decisao']:conteudo.extend(['Decisão posterior do CEO',m['decisao']])
    elif consulta:conteudo.append('Aguardando decisão do CEO.')
    else:conteudo.append('Sem decisão registrada.')
    if v['tipo']=='reunir':
        conteudo.extend(['Objetivo da próxima conversa',v['proximo'],'Pauta sugerida']+[x['questao'] for x in m['topicos'] if x['id']==m['atual']])
    if v['tipo']=='escalar' and m.get('escalada',{}).get('pareceres'):
        conteudo.extend(['Pareceres do fórum']+[a.capitalize()+' · '+p['motivo'] for a,p in m['escalada']['pareceres'].items()])
    conteudo+=['Acompanhamento do Chief of Staff',t['titulo'],'Documento interno. Nenhum envio ou agendamento realizado.']
    material='\n\n'.join(conteudo)
    if t['material']==material and t['status']==status:return False
    pendencia=('Acompanhar a decisão do CEO e atualizar o material antes de pedir autorização.' if consulta else
        {'reunir':'Confirmar com o responsável a necessidade da reunião e obter autorização antes de convidar.',
         'circular':'Obter autorização antes de circular a ata com o time e a liderança.',
         'escalar':'Acompanhar a consulta do fórum e levar os pontos em aberto ao CEO.'}[t['tipo']])
    t.update(material=material,status=status,pendencia=pendencia,atualizado=iso(),sha256=sha256(material.encode()).hexdigest())
    evento(m,'chief',titulo+' disponível no backlog. '+('Aguardo a decisão do CEO.' if consulta else 'Sem envio ou agendamento.'))
    return True

def preparar_atuais(m):
    for t in m['secretaria']['tarefas']:
        if t['status']!='superada':preparar(m,t['id'])

def complementar(m,r):
    exigir('secretaria' not in m and m['fase']=='consulta' and m['abriu'] and not m['decisao'],'Consulta histórica inesperada.')
    f=m['falas'][0]
    exigir(f['autor']==m['owner'] and not f['interrompida'],'Abertura histórica não comprovada.')
    validar(m,r)
    s=m['secretaria']=nova(m)
    s.update(origem='posterior')
    s['abertura'].update(estado='confirmada',fala=f['id'])
    s['fecho']['estado']='ausente'
    v=versao(m,r,'chief',len(m['falas']),True)
    evento(m,'chief','Acompanhamento posterior ao conselho. Não houve leitura de encerramento na gravação.')
    t=atribuir(m,v)
    preparar(m,t['id'])
    return t

from contexto import *
from html import escape

def compromisso(fecho):
    # O compromisso precisa vir do fecho do próprio Chief. A síntese anterior
    # à votação pode pedir uma ação que já foi concluída.
    if fecho.get('autor')!='chief' or fecho.get('rito') not in ('fecho','impasse'):
        raise ValueError('Falta uma fala final do Chief.')
    texto=' '.join(fecho['texto'].split())
    acao=re.search(r'\b(?:minha (?:próxima )?(?:tarefa|ação) (?:é|será)|meu próximo passo (?:é|será)|vou)\s+(.+?)(?:[.!?](?=\s|$)|$)',texto,re.I)
    if acao:
        valor=acao[1].strip()
        return valor[:1].upper()+valor[1:]+'.'
    # Compromisso em primeira pessoa. A fala não é prova de envio ou autorização.
    if re.search(r'(?:^|[.!?] )eu registro e encaminho(?:[.;,!]|$)',texto,re.I):
        return 'Registrar a recomendação e preparar o encaminhamento para Carlos.'
    return 'Conferir o compromisso do Chief na fala '+str(fecho['turno'])+' antes de encaminhar a recomendação.'

def atualizar_tarefa(backlog,falas):
    rito={'aguardando_decisao':'fecho','impasse':'impasse'}.get(backlog.get('status'))
    if not rito or not falas or falas[-1].get('rito')!=rito:
        return backlog
    fecho=falas[-1]
    return dict(backlog,tarefa=compromisso(fecho),fonte_tarefa=dict(autor='chief',turno=fecho['turno'],texto=fecho['texto']))

def arquivar(p,ev,d,gravar):
    gravar(p/'eventos.json',ev)
    if ev and ev[0].get('impressoes'):
        # Projeção privada, sem autorizar importação ou inferência de reputação.
        gravar(p/'impressoes.json',[e for e in ev if e['tipo'] in ('impressao','intervencao','negociacao')])
    falas=[e for e in ev if e['tipo']=='fala']
    versoes=[e for e in ev if e['tipo']=='sintese']
    duvidas={e['id']:e for e in ev if e['tipo']=='duvida'}
    pendentes=[e for e in duvidas.values() if e['estado']!='esclarecida']
    ultimo_debate=max((e['turno'] for e in falas if e['rito']!='fecho'),default=0)
    correcoes=[e for e in ev if e['tipo']=='revisao' and e['turno']==ultimo_debate and e['acao']=='corrigir']
    completo=bool(falas and falas[-1]['rito']=='fecho' and ev[-1]['tipo']=='encerramento')
    consulta=next((e for e in reversed(ev) if e['tipo']=='consulta' and e['estado']=='consenso'),{})
    impasse=next((e for e in ev if e['tipo']=='impedimento'),None)
    if impasse:pendentes.append(impasse)
    gravar(p/'ata.json',dict(modo='reuniao',origem=p.name,versoes=versoes,falas=falas,duvidas=list(duvidas.values()),decisao=None,recomendacao=consulta.get("proposta") if completo else None,completa=completo,impasse=impasse,argumentos=[e for e in ev if e["tipo"]=="argumento"],votos=[e for e in ev if e["tipo"]=="voto"]))
    backlog=dict(owner='chief',origem=p.name,tarefa=versoes[-1]['proximo'] if versoes else 'Revisar o registro parcial',status='aguardando_decisao' if completo else 'impasse' if impasse else 'interrompida',enviado=False,pendencias=pendentes,correcoes_pendentes=correcoes)
    gravar(p/'backlog.json',atualizar_tarefa(backlog,falas) if (completo and consulta) or impasse else backlog)
    try:
        import registro
        parecer=registro.conferir(ev,d['cfg'])
        if ev and ev[0].get('protocolo') in (6,7,8,9,10,11,12):
            import auditoria_escuta
            auditoria_escuta.cruzar(p,ev,parecer)
            if ev[0].get('protocolo') in (11,12):
                import auditoria_consenso
                auditoria_consenso.cruzar(p,ev,parecer)
    except Exception as ex:
        parecer=dict(ok=False,falhas=['Conferência indisponível · '+type(ex).__name__])
    if not (p/'voz.webm').exists() or (p/'voz.webm').stat().st_size<5000 or not (completo or impasse) or not versoes:
        parecer['ok']=False
        parecer['falhas'].append('Registro incompleto.')
    gravar(p/'conferencia.json',parecer)
    resultado=dict(ok=parecer['ok'],texto=('Reunião gravada. Dúvidas pendentes · '+str(len(pendentes)+len(correcoes))) if parecer['ok'] else 'Verificar registro parcial ou inconsistências.')
    gravar(p/'resultado.json',resultado)
    return resultado

def pagina(p,ev,parecer):
    linhas=''.join('<p><b>'+escape(e['autor'])+' · '+escape(e['rito'])+'</b> '+escape(e['texto'])+'</p>' for e in ev if e['tipo']=='fala')
    votos=''.join('<p><b>'+escape(e['autor'])+' · '+escape(e['voto'])+'</b> '+escape(e.get('motivo',''))+'</p>' for e in ev if e['tipo']=='voto')
    if votos:linhas+='<h2>Votos e condições de apoio</h2>'+votos
    dados=escape(serial(parecer))
    return f"""<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Oficina Viva · Conselho</title>
    <body style="background:#101d24;color:#effafa;font:18px/1.6 system-ui;max-width:46em;margin:5% auto;padding:1em"><h1>Conselho · Registro</h1>
    <audio controls src="/audio/{p.name}"></audio> <a style="color:#7de8cf" href="/dados/{p.name}">Eventos e conferência</a>{linhas}
    <p>O transporte de áudio não comprova compreensão. Confira a resposta e a confirmação de cada participante.</p>
    <details><summary>Conferência local</summary><pre style="white-space:pre-wrap">{dados}</pre></details></body></html>"""

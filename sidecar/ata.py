"""Caderno offline. Indexa somente legendas e eventos públicos já registrados."""
import json
from html import escape
from pathlib import Path
import sys

NOMES={'produto':'Lia','engenharia':'Tom','qualidade':'Bia','chief':'Caio'}

def tempo(ms):
    return '%02d:%02d'%divmod(int((ms+500)//1000),60)

def el(t):
    return escape(str(t))

def repeticoes(ev, principal, btn):
    """Compara o texto votado literalmente. O instante do voto difere do início da voz."""
    consultas = []
    leitura = None
    for e in ev:
        if e['tipo'] == 'fala':
            leitura = e
        elif e['tipo'] == 'consulta':
            inicio = leitura['ms'] if leitura and leitura['turno'] == e['turno'] else e['ms']
            consultas.append((e, inicio, []))
        elif e['tipo'] == 'voto' and consultas and e['turno'] == consultas[-1][0]['turno']:
            consultas[-1][2].append(e)
    anteriores, blocos = {}, []
    for n, (consulta, inicio, votos) in enumerate(consultas, 1):
        proposta = consulta.get('proposta')
        if not proposta:
            continue
        if proposta in anteriores:
            numero, primeira, ressalvas = anteriores[proposta]
            links = [btn(primeira, f'Consulta {numero} · Ouvir a proposta', '')]
            for r in ressalvas:
                autor = NOMES.get(r['autor'], r['autor'])
                links.append(btn(r['ms'], f'{autor} · Ressalva registrada', r['motivo']))
                fala = next((e for e in ev if e['tipo'] == 'fala' and e['autor'] == r['autor']
                             and r['ms'] < e['ms'] < inicio), None)
                if fala:
                    links.append(btn(fala['ms'], f'Ouvir a fala seguinte de {autor}', ''))
            links.append(btn(inicio, f'Consulta {n} · Ouvir a mesma proposta', ''))
            teor = ('<p>As duas consultas usaram exatamente o texto acima.</p>'
                    if proposta == principal else f'<p>{el(proposta)}</p>')
            blocos.append('<div class="repeticao"><small>PROPOSTA REPETIDA</small>'
                          + teor + ''.join(links) + '</div>')
        ressalvas = [v for v in votos if v.get('voto') == 'ressalva']
        if ressalvas:
            anteriores[proposta] = (n, inicio, ressalvas)
    return ''.join(blocos)

def montar(p):
    def ler(a):
        return json.loads((p/a).read_text())
    ata=ler('ata.json')
    ev=[json.loads(s) for s in (p/'eventos.jsonl').read_text().splitlines()]
    if ev[-1]['tipo']!='fim' or ev[0]['tipo']!='inicio':
        raise ValueError('Sem registro de fim')
    f=[e for e in ev if e['tipo']=='fala']
    l=[e for e in ev if e['tipo']=='legenda']
    if len(f)!=len(l) or len(l)!=len(ata['falas']):
        raise ValueError('Transcrição incompleta')
    def btn(ms,nome,ref,fim=None):
        faixa = '' if fim is None else f' data-inicio="{int(ms)}" data-fim="{int(fim)}"'
        return f'<button data-t="{max(0,ms-300)/1000}"{faixa}><time>{tempo(ms)}</time><strong>{el(nome)}</strong><span>{el(ref)}</span></button>'
    texto=[]
    for a,b,c in zip(f,l,ata['falas']):
        if a['autor']!=c['autor'] or b['texto']!=c['texto'] or a['turno']!=c['turno']:
            raise ValueError('Legenda divergente')
        texto.append(btn(a['ms'],NOMES[a['autor']],b['texto'],b['fim']))
    itens=[]
    for e in ev:
        k=e['tipo']
        a=NOMES.get(e.get('autor'),'Sala')
        z={'pedido':'pediu uma pausa' if e.get('acao')=='intervir' else 'pediu a vez',
           'retirada':'retirou o pedido','interrupcao':'entrou durante a fala de '+NOMES.get(e.get('titular'),''),
           'retomada':'retomou a palavra','consulta':'abriu a votação','reabertura':'reabriu o debate',
           'negociacao':{'breve':'abriu espaço breve','ceder':'cedeu a vez','concluir':'preferiu concluir'}.get(e.get('acao')) if e.get('aplicada') else None,
           'voto':{'sim':'votou a favor','nao':'votou contra','ressalva':'apresentou ressalva'}.get(e.get('voto')),
           'fim':'sumário da sessão'}.get(k)
        if z:
            itens.append(btn(e['ms'],a,z))
    placar=''.join(f"<p><b>{NOMES[a]} · {el(v['voto'])}</b> {el(v['motivo'])}</p>" for a,v in ata['votos'].items())
    m=ata['metricas']
    resumo=' · '.join(str(m[k])+' '+nome for k,nome in [('chamadas','chamadas Codex'),('impressoes','impressões'),('pedidos','pedidos'),('interrupcoes','cortes'),('buscas','buscas')])
    html="""<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Oficina Viva · Caderno da reunião</title>
<style>*{box-sizing:border-box}body{background:radial-gradient(ellipse at top right,#193651,transparent 55%),#08131e;color:#eff6ff;font:16px/1.48 system-ui;margin:auto;max-width:1420px;padding:3vw 4vw 6vw}header,nav{display:flex;gap:18px;align-items:center;flex-wrap:wrap}nav{margin-left:auto}h1,h2{letter-spacing:-.04em;margin:15px 0}h1{line-height:1.08;font-size:clamp(28px,4vw,50px)}h2{font-size:21px;color:#b9d7ed}article{display:grid;grid-template-columns:2.2fr 1fr;gap:22px}article>*{min-width:0}video{display:block;width:100%;border-radius:16px;aspect-ratio:1.6;background:#01070e}section,aside{border:1px solid #314559;background:#0c1a28;border-radius:16px;padding:6px 20px 18px;overflow-wrap:anywhere}small,time,b,a{color:#8ce4ce}p,span{color:#c0d4e4}button{font:inherit;color:inherit;text-align:left;width:100%;cursor:pointer;display:block;border:none;background:none;padding:12px 0;border-top:1px solid #21374b}button:hover,button:focus,button.ativo{background:#19354a}time{font:14px ui-monospace,monospace;display:inline-block;width:60px}span{display:block}article aside{max-height:clamp(300px,38vw,570px);overflow:auto}small{letter-spacing:.08em}main{display:grid;grid-template-columns:1fr 1fr;gap:22px;margin-top:22px}main section{min-width:0}#falas{max-height:670px;overflow:auto}@media(max-width:780px){article,main{grid-template-columns:1fr}article aside{max-height:235px}nav{margin:0}body{padding:20px 14px 60px}}
.repeticao{border-left:2px solid #dfbf88;padding:4px 0 0 14px;margin:22px 0}.repeticao small{color:#edcc96}.repeticao p{margin:6px 0 12px}.repeticao button{font-size:15px;padding:9px 0}.repeticao span:not(:empty){margin-top:5px}
</style><header><small>OFICINA VIVA &nbsp; / &nbsp; CODEX + VOZ LOCAL</small><nav><a href="Conselho.mp4">MP4</a><a href="Fluidez.html">Pausas</a><a href="backlog.json">Backlog</a></nav></header>"""
    html+=f"""<h1>{el(ev[0]['titulo'])}</h1><p>{el(ev[0]['contexto'])}</p>
<article><div><video playsinline controls preload="metadata" src="Conselho.mp4"></video><p>{el(resumo)}</p></div>
<aside><h2>Momentos da reunião</h2>{''.join(itens)}</aside></article>
<main><section><h2>{'Recomendação a Carlos' if ata['recomendacao'] else el(ata['status']).capitalize()}</h2><p>{el(ata['recomendacao'] or ata['resumo'])}</p>{repeticoes(ev,ata['recomendacao'],btn)}<small>ÚLTIMA CONSULTA</small>{placar or '<p>Sem votos registrados</p>'}
<h2>Caio · Próximo passo</h2><p>{el(ata['proximo'])}</p><p>Tarefa local. Sem envio externo ou decisão executiva.</p></section>
<section id="falas"><h2>Ouvir por trecho</h2>{''.join(texto)}</section></main>"""
    html+="""
<script>const v=document.querySelector('video'),bs=Array.from(document.querySelectorAll('button'));for(const b of bs)b.onclick=()=>{v.currentTime=Number(b.dataset.t);v.play().catch(()=>{});if(innerWidth<=780)v.scrollIntoView({block:'center'})}
const faixas=bs.filter(b=>b.hasAttribute('data-inicio'))
function destacar(){
 const ms=v.currentTime*1000
 for(const b of faixas)b.classList.toggle('ativo',!v.ended&&Number(b.dataset.inicio)<=ms&&ms<Number(b.dataset.fim))
}
let quadro
function acompanhar(){destacar();if(!v.paused&&!v.ended)quadro=requestAnimationFrame(acompanhar)}
v.onplay=()=>{cancelAnimationFrame(quadro);acompanhar()}
v.onpause=v.onseeked=v.onseeking=v.onended=destacar</script></html>"""
    (p/'Ata.html').write_text(html)

if __name__=='__main__':
    montar(Path(sys.argv[1]))

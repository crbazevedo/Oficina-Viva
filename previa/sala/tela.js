import {iniciar} from './live.js'
import {contagens} from './metricas.js'

const $=id=>document.getElementById(id)
const texto=(id,v)=>{
 const no=$(id)
 no.textContent=v??''
 if(id==='avisoMic')no.toggleAttribute('data-rotina',/^(Microfone desligado|Segure o botão|Gravação local)/.test(v))
}
const exibir=(id,v)=>{$(id).hidden=!v}
const el=(tag,t,classe)=>{
  const no=document.createElement(tag)
  no.textContent=t??''
  if(classe)no.className=classe
  return no
}
const tempo=ms=>{
  const s=Math.max(0,Math.floor((Number(ms)||0)/1000))
  return [Math.floor(s/60),s%60].map(n=>String(n).padStart(2,'0')).join(':')
}
const pertoDoFim=no=>no.scrollHeight-no.scrollTop-no.clientHeight<45
const audio=$('audio'), mic=$('mic')
const ausentes=new Set()
const lugares=new Map(),duvidas=new Map()
const captura=new URLSearchParams(location.search).get('palco')==='1'
document.body.classList.toggle('captura',captura)
const ritos={
  abertura:'Abertura',debate:'Debate',informe:'Informe',pergunta:'Pergunta',
  consulta:'Consulta às áreas',revisao:'Revisão de posição',impasse:'Impasse',
  correcao:'Correção',explicacao:'Esclarecimento',confirmacao:'Reconfirmação',fecho:'Encerramento'
}
const situacoes={consulta:'Consultando as áreas',revisao:'Revendo a posição',impasse:'Registrando impasse',correcao:'Corrigindo',pergunta:'Perguntando',explicacao:'Explicando',confirmacao:'Reconfirmando'}
let rito,emissao,relogioSala=0,estadoConsulta,ultimaDuracao,impedimento
const duracoes=new Map(),reflexoes=new Map(),votos=new Map(),argumentos=new Map()
const areas=['produto','engenharia','qualidade']
const movimento={
 propor:'Proposta',contestar:'Contestação',corrigir:'Correção',rever:'Revisão',sustentar:'Defesa',
 ceder:'Concessão',apoiar:'Apoio',perguntar:'Pergunta',responder:'Resposta',facilitar:'Mediação'
}
const atividade={
 corrigir:'Quer corrigir',manter:'Manteve a mão',retirar:'Baixou a mão',reformular:'Reformulou',pedir:'Pediu a palavra',
 ouvir:'Ouvindo',esclarecer:'Pediu esclarecimento',rever:'Revendo a posição',sustentar:'Mantém a posição',
 ceder:'Cedeu',refinar:'Refinando',reconsiderando:'Reconsiderando',pensando:'Pensando',refinando:'Refinando'
}
const falhasVoto=new Set()
const rotuloVoto=v=>v?.voto==='abstenção'&&falhasVoto.has(v.autor)?'Sem voto válido':escolhas[v?.voto]
const escolhas={concordo:'Concorda',discordo:'Discorda',ressalva:'Ressalva',abstenção:'Abstenção',abstencao:'Abstenção'}
const ouvintes=new Map(),emFundo=new Set(),reavaliar=new Set()
const escutando={ouvindo:'Ouvindo',avaliando:'Avaliando',reconsiderando:'Reconsiderando',pronto:'Ouvindo'}
const intencoes={
 ouvir:'Ouvindo',consultar:'Vai conferir',esperar:'Aguardando',aproveitar:'Usa o resultado',
 cancelar:'Interrompe a busca',sinalizar:'Pensa em falar',retirar:'Repensa o pedido'
}
const origens={documento:'Pré-leitura',dados:'Dados',web:'Web'}
const pesquisas={
 iniciada:'Consultando',parcial:'Parcial',concluida:'Concluída',cancelada:'Cancelada',
 prazo:'Prazo atingido',aproveitada:'Resultado usado',falha:'Falha na consulta'
}
const emCurso=e=>e?.estado==='iniciada'||e?.estado==='parcial'
const segundos=ms=>(Math.max(0,ms)/1000).toFixed(1).replace('.',',')+' s'
const conciso=(t,n)=>!t?'':t.length>n?t.slice(0,n-1).trimEnd()+'…':t
let config,ativo=null,versao=0,replay=null,intervalo
let canais,recebidos,fila,orador,vez,falas,marcas,erro,modo

const pessoas={produto:'Lia',engenharia:'Tom',qualidade:'Bia',chief:'Caio'}
const nome=id=>pessoas[id] || config.papeis[id]?.nome || ({ceo:'Alex · CEO',controle:'Controle',sonda:'Desafio de áudio'})[id] || id
const conteudo=e=>e.texto || (e.autor==='ceo'?'Intervenção por voz':e.autor==='sonda'?'Calibração por áudio':'')
function aviso(msg=''){
  exibir('aviso',!!msg)
  texto('aviso',msg)
}
function equipe(){
  const olhos={
    produto:'M13 20v-1a1.8 1.8 0 0 1 3.6 0v1M20 20v-1a1.8 1.8 0 0 1 3.6 0v1',
    engenharia:'M12 18h4m4 0h4',
    qualidade:'M11 17l4 2-4 2m13-4-4 2 4 2',
    chief:'M13 17v3m10-3v3'
  }
  for(const id of ['produto','chief','engenharia','qualidade']){
    const no=$('lugar').content.firstElementChild.cloneNode(true)
    no.dataset.autor=id
    no.querySelector('b').textContent=nome(id)
    no.querySelector('.identidade').after(el('span',config.papeis[id].nome,'cargo'))
    no.querySelector('.olhos').setAttribute('d',olhos[id])
    lugares.set(id,no)
    $('equipe').append(no)
  }
}

const posicaoSala=()=>ativo?performance.now()-relogioSala:replay?.projetando?audio.currentTime*1000+replay.origem:0
// O relógio só conta áudio iniciado. Após a fala, prevalece sua duração registrada.
function atualizarTempos(){
 const posicao=posicaoSala()
 atualizarPrazos(posicao)
 const parcelas=new Map(duracoes)
 let segmento=ultimaDuracao
 if(emissao){
   const {id,inicio,fim}=emissao
   segmento=(emissao.anterior||0)+Math.max(0,(fim??posicao)-inicio)
   parcelas.set(id,(parcelas.get(id)||0)+segmento)
 }
 if(replay?.projetando){
   const d=replay.duracoes.get(vez)
   $('foco').style.setProperty('--decorrido',(d?Math.min(100,100*(segmento||0)/d):0)+'%')
 }
 const total=[...parcelas.values()].reduce((a,b)=>a+b,0)
 texto('falado',tempo(total))
 texto('tempoVez',tempo(segmento??0))
 if(segmento!=null&&vez>0)texto('turno','Fala '+vez+' · '+tempo(segmento))
 for(const [id,no] of lugares){
   const ms=parcelas.get(id)||0
   const share=total>0?100*ms/total:0
   no.querySelector('time').textContent=tempo(ms)
   no.querySelector('.cota').textContent=Math.round(share)+'%'
   no.querySelector('.trilho div').style.width=share+'%'
 }
}
function iniciarVoz(e){
 if(e.autor==='sonda'||e.turno!==vez)return
 const anterior=emissao?.fim&&emissao.id===e.autor?emissao.fim-emissao.inicio:0
 emissao={id:e.autor,inicio:e.ms,anterior}
 atualizarTempos()
}
function limparPainel(m){
 emissao=null;estadoConsulta=null;ultimaDuracao=null;impedimento=null
 limparEscuta()
 duracoes.clear();emFundo.clear();reavaliar.clear();reflexoes.clear();argumentos.clear();votos.clear();falhasVoto.clear()
 $('votos').replaceChildren();$('movimentos').replaceChildren()
 for(const id of ['consulta','contexto','ponderacao','canal'])exibir(id,false)
 const visivel=!!m
 exibir('totalVoz',visivel)
 for(const no of lugares.values()){
   for(const filho of no.querySelectorAll('time,.cota,.trilho'))filho.hidden=!visivel
 }
 atualizarTempos()
}
function assentos(){
  for(const [id,no] of lugares){
    const atual=reflexoes.get(id)
    const escuta=ouvintes.get(id)
    const pos=orador===id||atual?.mao===false?0:fila.indexOf(id)+1
    const mao=!ausentes.has(id)&&orador!==id&&(pos>0||!!atual?.mao||!!escuta?.sinal)
    no.classList.toggle('emFila',mao)
    no.classList.toggle('refletindo',emFundo.has(id)||reavaliar.has(id)||['pensando','refinando','reconsiderando','refinar'].includes(atual?.estado)||
      (!atual&&escuta?.processando===true))
    no.classList.toggle('naVez',orador===id)
    const badge=no.querySelector('i')
    badge.hidden=!mao
    badge.textContent=pos||'↑'
    badge.setAttribute('aria-label',pos?'Mão levantada, posição '+pos:'Mão levantada')
    const voz=canais.get(id)||config.papeis[id]?.voz||''
    no.title=voz?'Voz · '+voz:''
    const situacao=ausentes.has(id)?'Indisponível':orador===id?(situacoes[rito]||'Com a palavra'):
      reavaliar.has(id)?'Reconsiderando':emFundo.has(id)?(mao?'Reconsiderando':'Refletindo'):
      atividade[atual?.estado]||(!atual&&escuta?.status)|| (mao?(pos?'Na fila · '+pos:'Mão levantada'):
      orador&&canais.has(id)?'Canal aberto':
      recebidos.has(id)?'Áudio local':canais.has(id)?'Na sala':
      ativo?'Conectando…':voz)
    no.querySelector('small').textContent=situacao
  }
}
let chamadas=[],cartaoAtual
$('atividade').onclick=()=>$('painelAtividade').showModal()
function exibirAtividade(){
 const {decisoes,ferramentas}=contagens(chamadas)
 function serie(id,lista,titulo,valores){
   const ns=Object.values(valores),max=Math.max(1,...ns)
   const total=ns.reduce((a,b)=>a+b,0)
   const grupo=el('span','','barras')
   grupo.setAttribute('aria-hidden','true')
   const linhas=Object.entries(valores).map(([label,n])=>{
     const item=el('li'),barra=el('span','','medida')
     const v=n/max
     const haste=el('span')
     haste.style.height=(2+v*20)+'px'
     if(!n)haste.className='vazia'
     haste.title=label+' · '+n
     grupo.append(haste)
     barra.style.setProperty('--parte',(v*100)+'%')
     item.append(el('span',label),barra,el('strong',n))
     return item
   })
   $(lista).replaceChildren(...linhas)
   $(id).replaceChildren(grupo,el('span',titulo),el('strong',total))
 }
 serie('consultas','categorias','Decisions',decisoes)
 serie('buscas','fontes','Buscas',ferramentas)
}
function mostrarCartao(c){
 cartaoAtual=c
 exibir('panorama',!!c)
 if(!c)return
 texto('titulo',c.titulo);texto('questao',c.contexto)
 texto('perguntaCompleta',c.pergunta)
 texto('edicao','Pré-leitura'+(c.revisao?' · Revisão '+c.revisao:''))
 const l=c.leituras||{},ids=Object.keys(pessoas)
 const ok=ids.filter(id=>l[id]).length
 $('leituras').replaceChildren(el('span','Pré-leitura'),el('strong',(ok===ids.length?'✓ ':'')+ok+'/'+ids.length))
 $('recibos').replaceChildren(...ids.map(id=>{
   const item=el('li'),data=new Date(l[id])
   item.append(el('span',nome(id)+' · '+config.papeis[id].nome),el('time',l[id]&&Number.isFinite(+data)?'✓ '+data.toLocaleTimeString('pt-BR'):'Sem recibo'))
   return item
 }))
 exibirAtividade()
}
function preparar(m,cartao=m==='prova'?null:config.cartao){
  modo=m
  limparPainel(m)
  ausentes.clear();exibir('degradada',false);exibir('nivelMic',false)
  canais=new Map();recebidos=new Set()
  fila=[];vez=null;orador=null;erro=false;falas=new Map();marcas=new Map()
  rito=null;exibir('rito',false)
  duvidas.clear();$('trocas').replaceChildren();exibir('duvidas',false)
  exibir('resumo',m==='reuniao'&&!!config.objetivo&&!!ativo)
  texto('tituloResumo','Em pauta');texto('sintese',config.objetivo)
  texto('proximo','');exibir('tarefa',false)
  exibir('revisao',false);exibir('historico',false)
  $('falas').replaceChildren();$('pedidos').replaceChildren();exibir('decisoes',false)
  $('decisoes').open=false
  texto('instrucao','')
  const pauta=ativo&&config.minutos?' · '+config.minutos+' min previstos':''
  texto('tipo',m==='prova'?'Ensaio · Prova de escuta':m==='reuniao'?'Conselho · Reunião Live'+pauta:'Sala Live')
  texto('titulo',config.titulo)
  chamadas=[];mostrarCartao(cartao)
  texto('turno','');texto('estado','');texto('orador','Em pauta')
  legenda(m==='prova'?'Um desafio só em áudio para conferir como cada agente responde.':config.objetivo)
  $('palco').dataset.autor=''
  atualizarFila([])
  assentos()
}
function atualizarFila(ids){
  fila=ids
  texto('totalFila',ids.length)
  exibir('filaVazia',!ids.length)
  $('fila').replaceChildren(...ids.map((id,i)=>{
    const no=el('li',(i+1)+' · '+nome(id)+(ausentes.has(id)?' · Pendente':''))
    no.dataset.autor=id
    return no
  }))
}
function esclarecer(e){
  if(!e.id)return
  const no=duvidas.get(e.id)||el('li')
  no.dataset.estado=e.estado
  const fase=e.estado==='pendente'?'Pendente':e.estado==='esclarecida'?'Esclarecida':
    e.explicacao?'Aguarda confirmação':e.pergunta?'Aguarda resposta':'Dúvida aberta'
  const envolvidos=nome(e.autor)+(e.para?' → '+nome(e.para):'')
  no.replaceChildren(el('b',fase),el('span',envolvidos))
  if(e.motivo)no.append(el('p',e.motivo,'nota'))
  duvidas.set(e.id,no)
  $('trocas').prepend(no)
  const contar=estado=>[...duvidas.values()].filter(item=>item.dataset.estado===estado).length
  const pendentes=contar('pendente')
  texto('balanco','Esclarecimentos'+(pendentes?' · '+pendentes+' pendente'+(pendentes>1?'s':''):''))
  exibir('duvidas',true)
}
// Em captação a página fica sem operador. Ajuste a legenda inteira antes de rolar.
function ajustarResumo(){
  const box=$('resumo')
  if(!captura||!ativo||!box.clientHeight)return
  const partes=[$('sintese'),$('proximo')]
  for(const p of partes)p.style.fontSize=''
  let tamanho=parseInt(getComputedStyle(partes[0]).fontSize,10)
  while(box.scrollHeight>box.clientHeight&&tamanho>14){
    tamanho--
    for(const p of partes)p.style.fontSize=tamanho+'px'
  }
  ajustarLegenda()
}
function ajustarLegenda(){
  if(!captura)return
  const box=$('legenda'),p=$('texto')
  p.style.fontSize=''
  if(!ativo||getComputedStyle(box).getPropertyValue('--ajustar')!=='1')return
  let tamanho=parseInt(getComputedStyle(p).fontSize,10)
  while(box.scrollHeight>box.clientHeight&&tamanho>15){
    p.style.fontSize=(--tamanho)+'px'
  }
  box.scrollTop=box.scrollHeight
}
if(captura)new ResizeObserver(ajustarLegenda).observe($('legenda'))
function legenda(t){
  const box=$('legenda'),anexar=pertoDoFim(box)
  $('texto').classList.toggle('longo',(t||'').length>245)
  texto('texto',t)
  ajustarLegenda()
  if(anexar)box.scrollTop=box.scrollHeight
}
function adicionar(e){
  if(falas.has(e.turno))return
  const lista=$('falas'),acompanhar=pertoDoFim(lista)
  const li=el('li'),cab=el('div','','faixa')
  li.dataset.autor=e.autor
  cab.append(el('b',nome(e.autor)))
  if(ritos[e.rito])cab.append(el('span',ritos[e.rito],'nota'))
  cab.append(el('small',e.autor==='ceo'?'Microfone · sem transcrição':e.corte?'Interrompida':'Texto Live · áudio não verificado','nota'))
  li.append(cab,el('p',conteudo(e)))
  falas.set(e.turno,li)
  lista.append(li);exibir('historico',true)
  if(acompanhar)lista.scrollTop=lista.scrollHeight
}
function marcarVotos(){
 const nomes={sem_votacao:'Debate · Votação não aberta',aberta:'Aguardando pergunta',reabrir:'Debate reaberto',consenso:'Consenso',impasse:'Sem consenso'}
 const n=areas.filter(a=>votos.get(a)?.voto==='concordo'&&votos.get(a).recebido!==false).length
 $('consulta').dataset.estado=estadoConsulta
 texto('situacaoVoto',nomes[estadoConsulta]||'Consulta às áreas')
 texto('placar',estadoConsulta==='sem_votacao'?'Sem votos':n+'/3 a favor')
 $('votos').hidden=estadoConsulta==='sem_votacao'
 $('votos').replaceChildren(...areas.map(id=>{
   const v=votos.get(id)
   const no=el('li')
   no.dataset.voto=v?.recebido===false?'':v?.voto||''
   no.append(el('b',nome(id)),el('span',v?.recebido===false?'Sem recibo':rotuloVoto(v)||'Aguarda'))
   no.title=v?.motivo||''
   return no
 }))
 exibir('consulta',true)
}
function argumentoDe(alvo){
 const id=String(alvo||'').replace(/^a/,'')
 const item=argumentos.get(alvo)||argumentos.get('a'+id)
 const no=falas.get(Number(id))
 return item||(no?{autor:no.dataset.autor,turno:Number(id),tese:no.querySelector('p')?.textContent}:null)
}
function relacao(e){
 const alvo=argumentoDe(e.alvo)
 if(!alvo||alvo.turno===e.turno)return ''
 return ' ↳ '+nome(alvo.autor)+' · fala '+alvo.turno
}
function indicarArgumento(e){
 if(!e)return
 if(e.id)argumentos.set(e.id,e)
 const rel=relacao(e),rotulo=movimento[e.movimento]||'Argumento'
 const turno=falas.get(e.turno)
 if(turno&&!turno.querySelector('.referencia')&&e.tese){
   const nota=el('div','','referencia')
   nota.append(el('b',rotulo+rel),el('p',e.tese))
   turno.append(nota)
 }
 if(e.turno!==vez||(!rel&&!e.tese))return
 texto('ligacao',rotulo+rel)
 const base=rel?argumentoDe(e.alvo):e
 texto('tese',conciso(base.tese,190))
 $('contexto').dataset.autor=base.autor
 $('contexto').title=base.tese||''
 exibir('contexto',true)
}
function guardarDecisao(e,titulo,detalhe){
 const li=el('li')
 li.dataset.autor=e.autor
 li.append(el('b',titulo))
 if(detalhe)li.append(el('p',detalhe))
 $('pedidos').prepend(li)
 texto('quantidade',$('pedidos').childElementCount)
 exibir('decisoes',true)
}
function limparEscuta(){
 ouvintes.clear()
 $('ouvintes').replaceChildren()
 texto('retornoAPI','')
 exibir('paralelo',false)
}
// O prazo avança no relógio da sala ou no tempo do áudio reproduzido.
// Chegar a zero não é confirmação de término, cancelamento ou nova mão.
function atualizarPrazos(ms){
 for(const {busca,no,limite} of ouvintes.values()){
  if(!emCurso(busca)||!(busca.prazo_ms>0))continue
  const resta=Math.max(0,limite-Math.max(ms,busca.ms))
  no.querySelector('.restante').textContent=segundos(resta).slice(0,-2)+' / '+segundos(busca.prazo_ms).replace(',0 ',' ')
  no.style.setProperty('--resta',Math.min(1,resta/busca.prazo_ms))
 }
}
function rotuloAPI(d){
 if(d.origem!=='decisions')return 'Sem Decisions'
 if(d.abstencao)return 'Decisions · Abstenção'
 return 'Decisions'+(Number.isFinite(d.ms)?' · '+Math.round(d.ms)+' ms':'')
}
function statusBusca(e,decisao){
 if(e.estado==='aproveitada'&&decisao?.estado==='parcial')return 'Parcial usada'
 return pesquisas[e.estado]
}
function acompanharEscuta(e){
 if(!lugares.has(e.autor))return
 const d=e.resultado
 let item=ouvintes.get(e.autor)
 const acao=e.tipo==='paralela'?intencoes[d?.acao]:e.tipo==='pesquisa'?statusBusca(e,item?.decisao):escutando[e.estado]
 if(!acao)return
 const fonte=origens[e.fonte||d?.fonte]
 const desde=tempo(e.ms)+' · Fala '+e.turno+(e.fragmento?' · Avaliação '+e.fragmento:'')
 if(e.tipo!=='escuta'){
  const meta=e.tipo==='paralela'?rotuloAPI(d):Number.isFinite(e.total)?e.total+(e.total===1?' resultado':' resultados'):''
  const prazo=e.prazo_ms||d?.prazo_ms
  const tempoBusca=prazo>0&&(e.tipo==='pesquisa'||['consultar','esperar'].includes(d?.acao))?'Prazo de '+segundos(prazo):''
  guardarDecisao(e,[nome(e.autor),acao,fonte,meta].filter(Boolean).join(' · '),
    [desde,tempoBusca,e.pergunta,e.condicao,e.amostra].filter(Boolean).join(' · '))
 }
 // Uma resposta tardia continua no histórico da fala correta.
 if(e.turno!==vez||e.autor===orador||reflexoes.has(e.autor))return
 if(!item){
  const no=el('li')
  no.dataset.autor=e.autor
  $('ouvintes').append(no)
  item={no}
  ouvintes.set(e.autor,item)
 }
 if(item.fragmento>e.fragmento)return
 if(e.fragmento&&e.fragmento!==item.fragmento){
  // Ao ouvir outro fragmento, a intenção anterior fica apenas no histórico.
  item={no:item.no,fragmento:e.fragmento,sinal:item.sinal,pedidos:item.pedidos}
  ouvintes.set(e.autor,item)
 }
 if(e.tipo==='pesquisa'){
  item.busca=e
  const teto=e.ms-(e.decorrido_ms||0)+e.prazo_ms
  item.limite=e.estado==='iniciada'?teto:Math.min(item.limite??teto,teto)
 }
 if(e.tipo==='paralela'){
  item.decisao=e
  if(d.acao==='esperar'&&Number.isFinite(e.inicio)&&d.prazo_ms>0&&emCurso(item.busca)){
    item.limite=Math.min(item.limite,e.inicio+d.prazo_ms)
  }
  texto('retornoAPI',rotuloAPI(d))
 }
 if(e.tipo==='escuta')item.estado=e.estado
 const {no,estado,decisao,busca}=item
 const emBusca=emCurso(busca)
 const pensa=e.tipo==='escuta'&&['avaliando','reconsiderando'].includes(estado)
 const escolha=decisao?.resultado?.acao
 const sinal=escolha==='sinalizar'||escolha==='retirar'
 const procura=busca&&(!sinal||e.tipo==='pesquisa')
 const rotulo=pensa?escutando[estado]:procura?statusBusca(busca,decisao):item.impressao||intencoes[escolha]
 item.processando=emBusca||pensa
 item.status=pensa?escutando[estado]:emBusca?'Consultando':procura?'Ouvindo':item.impressao||intencoes[escolha]||'Ouvindo'
 const papel=el('b',nome(e.autor))
 const resumo=el('div','','linhaEscuta')
 resumo.append(papel,el('span',rotulo||escutando[estado]||'Ouvindo'))
 const fonteBusca=origens[busca?.fonte]||origens[decisao?.resultado?.fonte]
 if(fonteBusca&&(procura||escolha==='consultar'))resumo.append(el('small',fonteBusca,'fonteBusca'))
 if(emBusca&&busca.prazo_ms>0){
  const timer=el('time','','restante')
  timer.title='Tempo restante de '+segundos(busca.prazo_ms)
  timer.setAttribute('aria-live','off')
  resumo.append(timer)
 }
 no.replaceChildren(resumo)
 no.dataset.estado=busca?.estado||escolha||estado
 no.classList.toggle('buscando',emBusca&&busca.prazo_ms>0)
 const condicao=decisao?.condicao||busca?.condicao
 const pergunta=busca?.pergunta||decisao?.pergunta
 const amostra=busca?.amostra
 const n=busca?.total
 const quantidade=n>0?n+(n===1?' resultado':' resultados'):''
 const objetivo=condicao||pergunta
 if(objetivo)no.append(el('p',objetivo,'condicao'))
 if(amostra||quantidade)no.append(el('p',[quantidade,amostra].filter(Boolean).join(' · '),'amostra'))
 no.title=[pergunta,condicao,amostra].filter(Boolean).join('\n')
 exibir('paralelo',true)
 atualizarPrazos(posicaoSala())
}
function registrarMovimento(e,acao){
 const alvo=argumentoDe(e.alvo)
 const descricao=nome(e.autor)+' · '+acao+(alvo?' ↳ '+nome(alvo.autor)+' · fala '+alvo.turno:'')
 const t=Number.isFinite(e.msDecisao)?' · '+Math.round(e.msDecisao)+' ms':''
 guardarDecisao(e,descricao+t,e.motivo)
 if(e.acao==='ouvir'&&[...$('movimentos').children].some(item=>item.dataset.turno===String(e.turno)&&item.dataset.acao!=='ouvir'))return
 const bloco=el('li')
 bloco.dataset.autor=e.autor;bloco.dataset.turno=e.turno;bloco.dataset.acao=e.acao||'voto'
 bloco.append(el('b',descricao),el('p',conciso(e.motivo,132)))
 bloco.title=e.motivo||''
 $('movimentos').prepend(bloco)
 while($('movimentos').childElementCount>3)$('movimentos').lastChild.remove()
 exibir('revisao',true)
}
function selecionar(e){
  if(e.turno!==vez){
    falas.get(vez)?.classList.remove('atual')
    vez=e.turno;ultimaDuracao=null;texto('tempoVez','00:00');recebidos.clear();rito=null;exibir('contexto',false)
    $('legenda').scrollTop=0
  }
  falas.get(vez)?.classList.add('atual')
  $('palco').dataset.autor=e.autor
  rito=e.rito||rito
  texto('rito',ritos[rito]);exibir('rito',!!ritos[rito])
  texto('orador',nome(e.autor))
  texto('turno',e.autor==='sonda'?'Calibração':e.turno!=null?'Fala '+e.turno:'')
}
function evento(e,trilha=false){
  if(e.tipo==='cartao'){mostrarCartao(e.cartao);return}
  if(cartaoAtual&&['decisao','paralela','pesquisa','pressao','atencao','negociacao'].includes(e.tipo)){
    chamadas.push(e)
    exibirAtividade()
  }
  switch(e.tipo){
    case 'nivel_ceo':
      $('nivelMic').value=20*Math.log10(Math.max(.001,e.pico))
      exibir('nivelMic',!!pressao);return
    case 'diagnostico':{
      const item=falas.get(e.turno)
      if(e.revisarBorda&&item&&!item.dataset.borda){
        item.dataset.borda='revisar'
        item.append(el('small','Conferir final do áudio','nota'))
      }
      return
    }
    case 'fim_captura':
      exibir('nivelMic',false)
      if(ativo&&!trilha)texto('avisoMic',e.pico>.001?'Pergunta recebida. Identificando quem deve responder…':'Sem áudio. Verifique o microfone.')
      return
    case 'espera_descarte':
      texto('estado','Aguardando o fim de uma saída anterior de '+nome(e.autor))
      return
    case 'voz_suspensa':
      texto('estado',e.motivo==='prioridade_ceo'?'Prioridade de Alex':'Voz de '+nome(e.autor)+' pendente · Sem nova concessão')
      return
    case 'pergunta_pendente':
      if(e.motivo==='sem_sinal'){orador=null;legenda('Sem áudio detectado.');assentos()}
      texto('avisoMic',e.motivo==='sem_sinal'?'Sem áudio. Verifique o microfone, segure o botão e repita a pergunta.':e.motivo==='voz_pendente'?'Resposta pendente · Sem confirmação de fim':e.motivo==='sem_canais'?'Voz registrada localmente · Sem destinatário disponível':e.motivo==='indisponivel'?'Destinatário indisponível · Pergunta pendente':e.motivo==='destino'?'Segure o botão e diga um nome ou todos.':e.motivo==='repetir'?'Segure o botão e repita a pergunta. Pode dirigir a alguém ou ao grupo.':'Quem deve responder? Segure o botão, diga o nome e repita a pergunta.')
      return
    case 'isolado':
      ausentes.add(e.autor);canais.delete(e.autor);recebidos.delete(e.autor)
      reflexoes.delete(e.autor);ouvintes.delete(e.autor);emFundo.delete(e.autor);reavaliar.delete(e.autor)
      if(orador===e.autor){orador=null;legenda('Voz interrompida · Fala pendente')}
      texto('degradada','Sala degradada · Indisponível: '+[...ausentes].map(nome).join(', ')+(ausentes.has('chief')?' · Moderação suspensa':'')+' · Sem decisão final')
      exibir('degradada',true);exibir('canal',false)
      atualizarFila(fila)
      if(ativo&&modo==='reuniao')mic.disabled=false
      break
    case 'inicio':relogioSala=performance.now()-(e.ms||0);break
    case 'envio':
      if(e.dados?.response?.metadata?.turno==='exame_'+vez&&e.autor===orador)texto('rito','Conferindo em paralelo')
      return
    case 'exame':
      if(e.turno===vez&&e.autor===orador)texto('rito',ritos[rito])
      return
    case 'contraste':
      if(e.turno===vez&&e.resultado.estado==='alerta')texto('rito','Conferindo condição')
      return
    case 'aviso_chief':
      if(e.turno===vez&&e.etapa==='recebido'){
        texto('rito','Caio recebeu um aviso')
        $('rito').dataset.aviso='sim'
        exibir('rito',true)
      }
      return
    case 'juizo_chief':
      if(e.turno===vez)texto('rito',e.aplicado?(e.acao==='reconsultar'?'Caio vai consultar de novo':'Caio manteve a pergunta'):'Conferência pendente')
      return
    case 'nudge':
      if(e.turno===vez&&e.autor===orador&&e.etapa==='recebido'){
        texto('rito','Aviso recebido')
        $('rito').dataset.aviso='sim'
      }
      return
    case 'segmento':
      texto('rito','Retomando a fala')
      return
    case 'voz_inicio':iniciarVoz(e);return
    case 'voz_fim':
      if(emissao&&e.turno===vez)emissao.fim=e.ms
      atualizarTempos();return
    case 'barramento':
      if(e.turno===vez&&Array.isArray(e.ouvintes)&&e.ouvintes.length){
        texto('canal','Áudio comum · '+e.ouvintes.length+' canais')
        $('canal').title=e.ouvintes.map(nome).join(' · ')
        exibir('canal',true)
      }
      break
    case 'impressao':{
      const item=ouvintes.get(e.autor)
      guardarDecisao(e,nome(e.autor)+' · '+(e.anterior?'Revisão':'Impressão')+' · '+e.atitude,
       e.impressao.alvo+' · '+e.impressao.posicao)
      if(item&&e.turno===vez){
       const legenda=e.anterior&&e.delta?.length?'Revendo':({preparar:'Ponderando',retirar:'Recuando',sinalizar:'Na fila',intervir:'Pediu a vez',esclarecer:'Com dúvida'})[e.atitude]||'Ouvindo'
       item.status=legenda;item.impressao=legenda
       const resumo=item.no?.querySelector('.linhaEscuta span')
       if(resumo)resumo.textContent=legenda
       lugares.get(e.autor)?.setAttribute('aria-description',legenda+' · '+e.impressao.alvo)
      }
      break
    }
    case 'intervencao':{
      const item=ouvintes.get(e.autor)
      if(item&&(e.turno===vez||e.em===vez||e.revisao)){
       const ids=item.pedidos??=new Set()
       if(['solicitada','concedida'].includes(e.etapa))ids.add(e.pedido)
       else if(['retirada','iniciada','resolvida'].includes(e.etapa)||e.etapa==='adiada'&&e.em!=null)ids.delete(e.pedido)
       item.sinal=ids.size>0
      }
      const nomeCurto=k=>nome(k).split(' ')[0]
      const solicitante=nomeCurto(e.autor),titular=nomeCurto(e.orador)
      const textoEtapa=({solicitada:solicitante+' pediu a vez',concedida:e.acordo==='concluir'?titular+' vai concluir':titular+' cede a vez',
        pausa:'Pausa para '+solicitante,retirada:solicitante+' retirou',iniciada:solicitante+' intervém',
        retomada:titular+' retoma',adiada:'Pedido em revisão',resolvida:'Ponto resolvido'})[e.etapa]
      if(textoEtapa){texto('rito',textoEtapa);exibir('rito',true)}
      break
    }
    case 'escuta':
    case 'paralela':
    case 'pesquisa':
      acompanharEscuta(e)
      break
    case 'decisao':{
      const d=e.resultado
      if(!d)return
      const t=d.origem==='decisions'?(d.abstencao?'Decisions · Abstenção':'Decisions'+(Number.isFinite(d.ms)?' · '+Math.round(d.ms)+' ms':'')):'Só Live'
      texto('ponderacao',t)
      $('ponderacao').title=nome(e.autor)+' · Última avaliação'
      exibir('ponderacao',true)
      break
    }
    case 'parcial':
      if(e.turno===vez&&e.campos?.ponto&&ouvintes.has(e.autor)){
        const item=ouvintes.get(e.autor)
        item.status=fila.includes(e.autor)?'Reconsiderando':'Avaliando'
        lugares.get(e.autor)?.setAttribute('aria-description',e.campos.ponto)
      }
      break
    case 'paralelo_livre':emFundo.add(e.autor);break
    case 'retomou_escuta':emFundo.delete(e.autor);if(e.retomar)reavaliar.add(e.autor);break
    case 'passagem':
      if(e.turno===vez)texto('estado',nome(e.autor)+' · '+(e.acao==='reavaliar'?'Reavaliando':e.acao==='retirar'?'Retirou a mão':'Próxima voz'))
      break
    case 'reflexao':
      if(e.turno===vez&&ouvintes.size)limparEscuta()
      if(e.estado!=='pronto'||!reflexoes.has(e.autor))reflexoes.set(e.autor,e)
      else if(['pensando','reconsiderando','refinando'].includes(reflexoes.get(e.autor).estado))reflexoes.set(e.autor,e)
      break
    case 'argumento':indicarArgumento(e);break
    case 'incidente':
      if(e.operacao==='votar')falhasVoto.add(e.autor)
      break
    case 'impedimento':
      impedimento=e
      if(Array.isArray(e.fila))atualizarFila(e.fila)
      texto('estado',e.motivo)
      if(ativo&&modo==='reuniao'&&(ausentes.size||e.vozPendente)){
       mic.disabled=false
       texto('avisoMic','Sem decisão · Alex pode dirigir perguntas a quem está presente.')
      }
      estadoConsulta='impasse';marcarVotos()
      break
    case 'consulta':
      estadoConsulta=e.estado
      if(estadoConsulta==='aberta'){votos.clear();falhasVoto.clear()}
      if(e.proposta||estadoConsulta==='aberta'){
        texto('proposta',conciso(e.proposta,210));$('proposta').title=e.proposta||''
      }
      marcarVotos();break
    case 'voto':
      if(!areas.includes(e.autor))return
      estadoConsulta='votando'
      votos.set(e.autor,e)
      reflexoes.set(e.autor,{mao:e.mao,estado:e.mao?'pedir':'pronto'})
      registrarMovimento(e,rotuloVoto(e)||'Votou')
      marcarVotos();break
    case 'estado':
      if(orador==='ceo')legenda(e.texto)
      else texto('estado',e.texto)
      if(!trilha&&(pressao||e.texto?.includes('indisponível')))texto('avisoMic',e.texto)
      break
    case 'sessao':canais.set(e.autor,e.voz);break
    case 'vez':
      reavaliar.delete(e.autor)
      delete $('rito').dataset.aviso
      limparEscuta()
      exibir('canal',false)
      reflexoes.clear();ultimaDuracao=null
      if(estadoConsulta==='reabrir'&&e.rito!=='consulta')exibir('consulta',false)
      atualizarFila(fila.filter(id=>id!==e.autor))
      if(ativo&&modo==='reuniao'){
        if(e.rito==='abertura'){
          mic.disabled=false
          texto('avisoMic','Segure o botão e aguarde sua vez para falar.')
        }else if(e.rito==='fecho'||e.rito==='impasse'){
          mic.disabled=true;soltar()
          texto('avisoMic',e.rito==='fecho'?'Encerramento pelo Chief of Staff':'Sessão sem consenso')
        }
      }
      if(e.autor!=='sonda')texto('estado','')
      marcas.set(e.turno,e.ms)
      orador=e.autor;selecionar(e)
      if(e.autor==='ceo'&&!trilha)iniciarVoz(e)
      if(e.alvo)indicarArgumento(e)
      legenda(e.autor==='sonda'?'Desafio de áudio em andamento…':e.autor==='ceo'?'Preparando a intervenção…':'Com a palavra…')
      break
    case 'destinatario':
      if(ativo&&!trilha&&e.autor&&!ausentes.has(e.autor))texto('avisoMic','Pergunta dirigida a '+nome(e.autor)+' · Resposta pendente')
      break
    case 'legenda':
      if(vez!==e.turno||!orador){orador=e.autor;selecionar(e);assentos()}
      legenda(e.texto);return
    case 'fala':
      emissao=null
      exibir('canal',false)
      if(e.autor!=='sonda'&&Number.isFinite(e.fim-e.inicio)){
        ultimaDuracao=(e.segmentos||[e]).reduce((total,x)=>total+Math.max(0,x.fim-x.inicio),0)
        duracoes.set(e.autor,(duracoes.get(e.autor)||0)+ultimaDuracao)
      }
      if(ativo&&e.autor==='ceo')soltar()
      if(Number.isFinite(e.inicio))marcas.set(e.turno,e.inicio)
      if(!trilha)adicionar(e)
      selecionar(e);legenda(conteudo(e));orador=null;atualizarTempos()
      indicarArgumento(argumentos.get('a'+e.turno));break
    case 'recebido':if(e.turno===vez)recebidos.add(e.autor);break
    case 'fila':atualizarFila(e.fila);break
    case 'duvida':esclarecer(e);break
    case 'revisao':{
      if(!e.inconclusiva)reavaliar.delete(e.autor)
      const mao=['retirar','ouvir'].includes(e.acao)?false:e.mao
      reflexoes.set(e.autor,{estado:e.acao,mao})
      registrarMovimento(e,atividade[e.acao]||e.acao)
      break
    }
    case 'compromisso':
      texto('proximo',e.tarefa);exibir('tarefa',true);ajustarResumo();break
    case 'sintese':
      texto('tituloResumo','Chief of Staff · Síntese')
      texto('sintese',e.resumo);texto('proximo',e.proximo)
      exibir('resumo',true);exibir('tarefa',!!e.proximo)
      ajustarResumo();break
    case 'erro':if(!trilha){erro=true;soltar();aviso(e.texto)}break
    case 'resultado':if(!trilha)texto('resultado',e.texto);break
    case 'encerramento':
    case 'fim':
      if(ativo){mic.disabled=true;soltar()}
      limparEscuta()
      exibir('canal',false)
      emissao=null;reflexoes.clear()
      orador=null;recebidos.clear();canais.clear();atualizarFila(impedimento?.fila||[]);atualizarTempos();break
    default:return
  }
  assentos()
}

function barra(){
  $('prova').disabled=!!ativo
  $('reuniao').disabled=!!ativo||!config.oficial
  texto('ajuda',(config.oficial?'O ensaio é opcional e ocorre em outra sessão.':'A reunião aguarda a pré-leitura.')+
    ' Vozes Live com uso de API cobrado.')
  exibir('entrada',!ativo);exibir('sessao',!!ativo)
  exibir('mic',!!ativo&&modo==='reuniao')
  $('parar').disabled=false
}
function verRegistro(r){
  preparar(r.eventos.find(e=>e.tipo==='inicio')?.modo||r.modo,r.cartao||null)
  aviso()
  // O texto para o replay vem da saída da própria sessão. Fica só na visualização.
  const eventos=r.eventos.filter(e=>e&&Number.isFinite(e.ms))
  const temLegenda=new Set(eventos.filter(e=>e.tipo==='legenda').map(e=>e.turno))
  const lista=eventos.flatMap(e=>{
    if(e.tipo!=='fala'||!Number.isFinite(e.inicio))return [e]
    const durante=(e.segmentos||[e]).flatMap(s=>{
      const partes=[{...e,tipo:'voz_inicio',ms:s.inicio}]
      if(!temLegenda.has(e.turno))partes.push({...e,tipo:'legenda',ms:s.inicio,texto:'Reproduzindo áudio · Texto de referência em Conversa'})
      if(Number.isFinite(s.fim))partes.push({...e,tipo:'voz_fim',ms:s.fim})
      return partes
    })
    return [...durante,e]
  }).sort((a,b)=>a.ms-b.ms)
  const origem=r.audio_ms??lista.find(e=>e.tipo==='gravacao')?.ms??0
  if(r.backlog?.fonte_tarefa&&r.backlog.origem===r.id)lista.push({tipo:'compromisso',ms:lista.at(-1).ms,tarefa:r.backlog.tarefa})
  replay={lista,origem,parcial:r.parcial,sincronia:r.sincronia,indice:lista.length,projetando:false,duracoes:new Map(eventos.filter(e=>e.tipo==='fala').map(e=>[e.turno,e.fim-e.inicio]))}
  for(const e of lista)evento(e)
  evento({tipo:'fim'})
  document.body.dataset.modo='registro'
  texto('sinal',ausentes.size||r.parcial?'Registro parcial':'Registro local')
  if(r.parcial)texto('resultado','Registro parcial · Consulte as pendências')
  if(impedimento&&!erro){
    texto('resultado','Sem decisão · '+(impedimento.fila?.length?'Fila preservada':'Retomada pendente'))
    for(const [id,lugar] of lugares){
      const status=ausentes.has(id)?'Indisponível':fila.includes(id)?'Mão pendente':id==='chief'?'Mediação':rotuloVoto(votos.get(id))||'Sem voto'
      lugar.querySelector('small').textContent=status
    }
  }
  if(r.sincronia==='revisar')texto('resultado','Registro parcial · Confira a sincronia do vídeo e do áudio')
  texto('registro',modo==='prova'?'Último ensaio':'Última reunião')
  if(!$('resultado').textContent)texto('resultado',erro?'Registro parcial':'Consulte as evidências no relatório.')
  texto('estado',erro?'Sessão interrompida':ausentes.size?'Registro parcial · Canal indisponível':r.parcial?'Registro parcial':impedimento?.motivo||'Fim do registro')
  texto('relogio',tempo(lista.at(-1)?.ms-origem))
  exibir('relogio',true)
  const edicao=r.completa?'/completa/':r.integral?'/integral/':''
  exibir('video',!!(r.video||edicao))
  exibir('parte',!!(r.video&&edicao))
  texto('video',edicao?'▶ Ver conselho completo':'▶ Ver gravação')
  if(r.video||edicao)$('video').href=(edicao||'/video/')+encodeURIComponent(r.id)
  if(edicao&&r.video)$('parte').href='/video/'+encodeURIComponent(r.id)
  $('relatorio').href='/relatorio/'+encodeURIComponent(r.id)
  exibir('arquivo',true);exibir('audio',!!r.audio);exibir('falhaAudio',!r.audio)
  texto('falhaAudio','Áudio indisponível para este registro.')
  if(!r.audio)return
  audio.src='/audio/'+encodeURIComponent(r.id)
  texto('instrucao','Toque no horário · Gravação contínua')
  for(const [n,li] of falas){
    if(!marcas.has(n))continue
    const inicio=Math.max(0,marcas.get(n)-origem)
    const botao=el('button','▶ '+tempo(inicio))
    botao.type='button'
    botao.setAttribute('aria-label','Ouvir fala '+n+' a partir de '+tempo(inicio))
    botao.onclick=()=>{
      audio.currentTime=Math.max((inicio-80)/1000,0)
      audio.play().catch(()=>exibir('falhaAudio',true))
    }
    li.firstChild.prepend(botao)
  }
  $('falas').scrollTop=0
}
function sincronizar(){
  if(!replay||ativo||!replay.projetando)return
  const {lista,origem}=replay
  const ms=audio.currentTime*1000
  texto('relogio',tempo(ms))
  if(replay.indice>0&&lista[replay.indice-1].ms>ms+origem){
    const historico=falas
    falas.get(vez)?.classList.remove('atual')
    preparar(modo,cartaoAtual)
    falas=historico
    $('falas').replaceChildren(...falas.values());exibir('historico',falas.size>0)
    texto('instrucao','Toque no horário · Gravação contínua')
    replay.indice=0
  }
  while(replay.indice<lista.length&&lista[replay.indice].ms<=ms+origem){
    evento(lista[replay.indice++],true)
  }
  atualizarTempos()
}
audio.onplay=()=>{
  if(!replay||ativo){audio.pause();return}
  replay.projetando=true;document.body.dataset.modo='replay';texto('sinal','Reprodução')
  sincronizar()
}
audio.onseeked=audio.ontimeupdate=sincronizar
audio.onpause=()=>{if(!ativo&&replay)texto('sinal','Em pausa')}
audio.onended=()=>{
  if(!replay||ativo)return
  while(replay.indice<replay.lista.length)evento(replay.lista[replay.indice++],true)
  evento({tipo:'fim'})
  replay.projetando=false
  document.body.dataset.modo='registro'
  texto('sinal',ausentes.size||replay.parcial?'Registro parcial':'Registro local')
  if(replay.parcial)texto('resultado',replay.sincronia==='revisar'?'Registro parcial · Confira a sincronia do vídeo e do áudio':'Registro parcial · Consulte as pendências')
  texto('estado','Fim do registro')
}
audio.onerror=()=>{if(replay&&!ativo)exibir('falhaAudio',true)}

async function carregar(id){
  const v=versao
  const req=await fetch('/ultimo',{cache:'no-store'})
  if(v!==versao||ativo)return
  if(req.status===404&&!id)return
  if(!req.ok)throw Error()
  const r=await req.json()
  if(v!==versao||ativo)return
  if(!r.id||id&&r.id!==id||!Array.isArray(r.eventos))throw Error()
  verRegistro(r)
}
function terminar(id){
  clearInterval(intervalo)
  soltar()
  ativo=null;barra();document.body.dataset.modo='registro'
  texto('sinal',impedimento?'Sem consenso':'Encerrada')
  evento({tipo:'fim'})
  if(!id){if(!erro)aviso('Não foi possível confirmar o registro local.');return}
  exibir('arquivo',true);texto('registro',modo==='prova'?'Ensaio':'Reunião')
  exibir('video',false);exibir('parte',false)
  $('relatorio').href='/relatorio/'+encodeURIComponent(id)
  carregar(id).catch(()=>aviso('Registro encerrado. Consulte o relatório para verificar o áudio.'))
}

function abrir(m){
  if(ativo||m==='reuniao'&&!config.oficial)return
  const v=++versao,inicio=performance.now()
  const atual=ativo={v}
  replay=null;audio.pause();audio.removeAttribute('src');audio.load()
  exibir('arquivo',false);exibir('audio',false);exibir('falhaAudio',false)
  aviso();texto('resultado','')
  preparar(m);barra()
  mic.disabled=true
  document.body.dataset.modo='ativa'
  if(captura)window.scrollTo(0,0)
  texto('sinal',m==='prova'?'Ensaio ao vivo':'Reunião ao vivo')
  texto('avisoMic',m==='prova'?'Gravação local · Sem microfone':'Microfone desligado · Aguarde a abertura da pauta')
  texto('relogio','00:00');exibir('relogio',true)
  intervalo=setInterval(()=>{
    texto('relogio',tempo(performance.now()-inicio))
    if(emissao)atualizarTempos()
    else if(ouvintes.size)atualizarPrazos(posicaoSala())
  },200)
  try{
    atual.controle=iniciar(m,e=>{
      if(ativo!==atual)return
      evento(e)
      if(e.tipo==='fim')terminar(e.id)
    })
  }catch{
    aviso('Falha ao iniciar a sala.');erro=true
    terminar()
  }
}
$('prova').onclick=()=>abrir('prova')
$('reuniao').onclick=()=>abrir('reuniao')
$('parar').onclick=()=>{
  $('parar').disabled=true;soltar()
  texto('estado','Encerrando e salvando o registro…')
  ativo?.controle?.parar()
}

let pressao=null
async function pressionar(){
  if(pressao||!ativo?.controle||modo!=='reuniao'||$('parar').disabled||mic.disabled)return
  const p=pressao={controle:ativo.controle}
  texto('avisoMic','Abrindo o microfone…')
  try{
    const ok=await p.controle.microfone(true)
    if(pressao!==p)return
    if(ok===false)throw Error()
    mic.setAttribute('aria-pressed','true');texto('avisoMic',orador==='ceo'?'Fale agora · Solte para concluir':'Microfone aberto · Aguarde sua vez')
  }catch{
    if(p===pressao){soltar();aviso('Não foi possível abrir o microfone. Confira a permissão e sua conexão.')}
  }
}
function soltar(evento){
  const p=pressao
  if(!p)return
  pressao=null
  mic.setAttribute('aria-pressed','false')
  texto('avisoMic','Microfone desligado')
  exibir('nivelMic',false)
  Promise.resolve(p.controle.microfone(false,evento?.type||'controle')).catch(()=>aviso('Confira se o microfone foi desligado.'))
}
mic.onpointerdown=e=>{
  if(e.button!==0||!e.isPrimary)return
  mic.setPointerCapture(e.pointerId)
  pressionar()
}
mic.onpointerup=mic.onpointercancel=mic.onlostpointercapture=mic.onblur=soltar
mic.oncontextmenu=e=>e.preventDefault()
mic.onkeydown=e=>{if([' ','Enter'].includes(e.key)){e.preventDefault();if(!e.repeat)pressionar()}}
mic.onkeyup=e=>{if([' ','Enter'].includes(e.key))soltar(e)}
addEventListener('blur',soltar)
document.addEventListener('visibilitychange',()=>{if(document.hidden)soltar({type:'visibilitychange'})})

async function carregarSala(){
  const r=await fetch('/config',{cache:'no-store'})
  if(!r.ok)throw Error()
  config=await r.json()
  equipe();preparar();barra()
  texto('sinal','Sala local')
  if(config.ultimo&&!captura)await carregar().catch(()=>aviso('Não foi possível carregar o último registro.'))
}
carregarSala().catch(()=>aviso('Não foi possível abrir a sala local. Recarregue a página.'))

// O painel compacto acompanha a energia do áudio comum, inclusive nas pausas.
const ondas=Array.from({length:35},()=>document.createElement('i'))
$('pulso').replaceChildren(...ondas)
const reduzir=matchMedia('(prefers-reduced-motion: reduce)')
document.addEventListener('oficina:nivel',e=>{
 if(reduzir.matches)return
 ondas.forEach((barra,i)=>barra.style.height=(4+92*e.detail[i])+'%')
})
$('detalhar').onclick=()=>{
 const aberta=document.body.classList.toggle('detalhada')
 $('detalhar').setAttribute('aria-pressed',String(aberta))
 $('detalhar').setAttribute('aria-label',aberta?'Voltar à sala compacta':'Mostrar transcrição e detalhes')
 $('detalhar').querySelector('span').textContent=aberta?'Compacta':'Detalhes'
 atualizarTempos()
}

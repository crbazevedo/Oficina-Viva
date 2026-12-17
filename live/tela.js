import {iniciar} from './live.js'

const $=id=>document.getElementById(id)
const texto=(id,v)=>{$(id).textContent=v??''}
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
const lugares=new Map()
let config,ativo=null,versao=0,replay=null,intervalo
let canais,recebidos,fila,orador,vez,falas,marcas,erro,modo

const nome=id=>config.papeis[id]?.nome || ({ceo:'CEO',controle:'Controle',sonda:'Desafio de áudio'})[id] || id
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
    no.querySelector('.olhos').setAttribute('d',olhos[id])
    lugares.set(id,no)
    $('equipe').append(no)
  }
}

function assentos(){
  for(const [id,no] of lugares){
    const pos=fila.indexOf(id)+1
    no.classList.toggle('emFila',pos>0)
    no.classList.toggle('naVez',orador===id)
    const badge=no.querySelector('i')
    badge.hidden=!pos
    badge.textContent=pos
    const voz=canais.get(id)||config.papeis[id]?.voz||''
    no.title=voz?'Voz · '+voz:''
    const situacao=orador===id?'Com a palavra':pos?'Na fila · '+pos:
      recebidos.has(id)?'Áudio recebido':canais.has(id)?'Na sala':
      ativo?'Conectando…':voz
    no.querySelector('small').textContent=situacao
  }
}
function preparar(m){
  modo=m
  canais=new Map();recebidos=new Set()
  fila=[];vez=null;orador=null;erro=false;falas=new Map();marcas=new Map()
  exibir('resumo',false);exibir('revisao',false);exibir('historico',false)
  $('falas').replaceChildren();$('pedidos').replaceChildren();exibir('decisoes',false)
  $('decisoes').open=false
  texto('instrucao','')
  texto('tipo',m==='prova'?'Ensaio · Prova de escuta':m==='reuniao'?'Conselho · Reunião Live':'Sala Live')
  texto('titulo',config.titulo)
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
    const no=el('li',(i+1)+' · '+nome(id))
    no.dataset.autor=id
    return no
  }))
}
function legenda(t){
  const box=$('legenda'),anexar=pertoDoFim(box)
  $('texto').classList.toggle('longo',(t||'').length>245)
  texto('texto',t)
  if(anexar)box.scrollTop=box.scrollHeight
}
function adicionar(e){
  if(falas.has(e.turno))return
  const lista=$('falas'),acompanhar=pertoDoFim(lista)
  const li=el('li'),cab=el('div','','faixa')
  li.dataset.autor=e.autor
  cab.append(el('b',nome(e.autor)))
  li.append(cab,el('p',conteudo(e)))
  falas.set(e.turno,li)
  lista.append(li);exibir('historico',true)
  if(acompanhar)lista.scrollTop=lista.scrollHeight
}
function selecionar(e){
  if(e.turno!==vez){
    falas.get(vez)?.classList.remove('atual')
    vez=e.turno;recebidos.clear()
    $('legenda').scrollTop=0
  }
  falas.get(vez)?.classList.add('atual')
  $('palco').dataset.autor=e.autor
  texto('orador',nome(e.autor))
  texto('turno',e.autor==='sonda'?'Calibração':e.turno!=null?'Fala '+e.turno:'')
}
function evento(e,trilha=false){
  switch(e.tipo){
    case 'estado':
      if(orador==='ceo')legenda(e.texto)
      else texto('estado',e.texto)
      if(pressao&&!trilha)texto('avisoMic',e.texto)
      break
    case 'sessao':canais.set(e.autor,e.voz);break
    case 'vez':
      atualizarFila(fila.filter(id=>id!==e.autor))
      if(ativo&&modo==='reuniao'){
        if(e.autor==='produto'&&e.rito==='abertura'){
          mic.disabled=false
          texto('avisoMic','Segure o botão e aguarde sua vez para falar.')
        }else if(e.rito==='fecho'){
          mic.disabled=true;soltar()
          texto('avisoMic','Encerramento pelo Chief of Staff')
        }
      }
      if(e.autor!=='sonda')texto('estado',e.rito==='fecho'?'Leitura final':e.rito==='abertura'?'Abertura da pauta':'')
      marcas.set(e.turno,e.ms)
      orador=e.autor;selecionar(e)
      legenda(e.autor==='sonda'?'Desafio de áudio em andamento…':e.autor==='ceo'?'Preparando a intervenção…':'Com a palavra…')
      break
    case 'legenda':
      if(vez!==e.turno||!orador){orador=e.autor;selecionar(e);assentos()}
      legenda(e.texto);return
    case 'fala':
      if(ativo&&e.autor==='ceo')soltar()
      if(Number.isFinite(e.inicio))marcas.set(e.turno,e.inicio)
      if(!trilha)adicionar(e)
      selecionar(e);legenda(conteudo(e));orador=null;break
    case 'recebido':if(e.turno===vez)recebidos.add(e.autor);break
    case 'fila':atualizarFila(e.fila);break
    case 'revisao':{
      const acao=({manter:'manteve a mão',retirar:'baixou a mão',reformular:'reformulou o pedido',pedir:'pediu a palavra',ouvir:'preferiu ouvir'})[e.acao]||e.acao
      const descricao=nome(e.autor)+' '+acao
      texto('motivo',[descricao,e.motivo].filter(Boolean).join(' · '))
      const li=el('li')
      li.dataset.autor=e.autor
      li.append(el('b',descricao),el('p',e.motivo))
      $('pedidos').prepend(li)
      texto('quantidade',$('pedidos').childElementCount)
      exibir('decisoes',true)
      exibir('revisao',true);break
    }
    case 'sintese':
      texto('sintese',e.resumo);texto('proximo',e.proximo)
      exibir('resumo',true);exibir('tarefa',!!e.proximo);break
    case 'erro':if(!trilha){erro=true;aviso(e.texto)}break
    case 'resultado':if(!trilha)texto('resultado',e.texto);break
    case 'encerramento':
    case 'fim':
      if(ativo){mic.disabled=true;soltar()}
      orador=null;recebidos.clear();canais.clear();atualizarFila([]);break
    default:return
  }
  assentos()
}

function barra(){
  $('prova').disabled=!!ativo
  $('reuniao').disabled=!!ativo||!config.oficial
  texto('ajuda','Ensaio com vozes Live, sem microfone. Uso da API cobrado.'+
    (!config.oficial?' Reunião indisponível até a pré-leitura.':''))
  exibir('entrada',!ativo);exibir('sessao',!!ativo)
  exibir('mic',!!ativo&&modo==='reuniao')
  $('parar').disabled=false
}
function verRegistro(r){
  preparar(r.eventos.find(e=>e.tipo==='inicio')?.modo||r.modo)
  aviso()
  // O texto para o replay vem da saída da própria sessão. Fica só na visualização.
  const eventos=r.eventos.filter(e=>e&&Number.isFinite(e.ms))
  const temLegenda=new Set(eventos.filter(e=>e.tipo==='legenda').map(e=>e.turno))
  const lista=eventos.flatMap(e=>e.tipo==='fala'&&Number.isFinite(e.inicio)&&!temLegenda.has(e.turno)
    ? [{...e,tipo:'legenda',ms:e.inicio,texto:conteudo(e)},e] : [e]).sort((a,b)=>a.ms-b.ms)
  const origem=r.audio_ms??lista.find(e=>e.tipo==='gravacao')?.ms??0
  replay={lista,origem,indice:lista.length,projetando:false}
  for(const e of lista)evento(e)
  evento({tipo:'fim'})
  document.body.dataset.modo='registro'
  texto('sinal','Registro local')
  texto('registro',modo==='prova'?'Último ensaio':'Última reunião')
  if(!$('resultado').textContent)texto('resultado',erro?'Registro parcial':'Consulte as evidências no relatório.')
  texto('estado',erro?'Sessão interrompida':'Fim do registro')
  texto('relogio',tempo(lista.at(-1)?.ms-origem))
  exibir('relogio',true)
  $('relatorio').href='/relatorio/'+encodeURIComponent(r.id)
  exibir('arquivo',true);exibir('audio',!!r.audio);exibir('falhaAudio',!r.audio)
  texto('falhaAudio','Áudio indisponível para este registro.')
  if(!r.audio)return
  audio.src='/audio/'+encodeURIComponent(r.id)
  texto('instrucao','Toque no horário para ouvir')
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
    preparar(modo)
    falas=historico
    $('falas').replaceChildren(...falas.values());exibir('historico',falas.size>0)
    texto('instrucao','Toque no horário para ouvir')
    replay.indice=0
  }
  while(replay.indice<lista.length&&lista[replay.indice].ms<=ms+origem){
    evento(lista[replay.indice++],true)
  }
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
  document.body.dataset.modo='registro';texto('sinal','Registro local');texto('estado','Fim do registro')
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
  texto('sinal','Encerrada')
  evento({tipo:'fim'})
  if(!id){if(!erro)aviso('Não foi possível confirmar o registro local.');return}
  exibir('arquivo',true);texto('registro',modo==='prova'?'Ensaio':'Reunião')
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
  texto('sinal',m==='prova'?'Ensaio ao vivo':'Reunião ao vivo')
  texto('avisoMic',m==='prova'?'Gravação local · Sem microfone':'Microfone desligado · Aguarde a abertura da pauta')
  texto('relogio','00:00');exibir('relogio',true)
  intervalo=setInterval(()=>texto('relogio',tempo(performance.now()-inicio)),300)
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
    if(pressao!==p){await p.controle.microfone(false);return}
    if(ok===false)throw Error()
    mic.setAttribute('aria-pressed','true');texto('avisoMic','Microfone ligado · Aguarde sua vez com o botão pressionado')
  }catch{
    if(p===pressao){soltar();aviso('Não foi possível abrir o microfone. Confira a permissão e sua conexão.')}
  }
}
function soltar(){
  const p=pressao
  if(!p)return
  pressao=null
  mic.setAttribute('aria-pressed','false')
  texto('avisoMic','Microfone desligado')
  Promise.resolve(p.controle.microfone(false)).catch(()=>aviso('Confira se o microfone foi desligado.'))
}
mic.onpointerdown=e=>{
  if(e.button!==0||!e.isPrimary)return
  mic.setPointerCapture(e.pointerId)
  pressionar()
}
mic.onpointerup=mic.onpointercancel=mic.onlostpointercapture=mic.onblur=soltar
mic.oncontextmenu=e=>e.preventDefault()
mic.onkeydown=e=>{if([' ','Enter'].includes(e.key)){e.preventDefault();if(!e.repeat)pressionar()}}
mic.onkeyup=e=>{if([' ','Enter'].includes(e.key))soltar()}
addEventListener('blur',soltar)
document.addEventListener('visibilitychange',()=>{if(document.hidden)soltar()})

async function carregarSala(){
  const r=await fetch('/config',{cache:'no-store'})
  if(!r.ok)throw Error()
  config=await r.json()
  equipe();preparar();barra()
  texto('sinal','Sala local')
  if(config.ultimo)await carregar().catch(()=>aviso('Não foi possível carregar o último registro.'))
}
carregarSala().catch(()=>aviso('Não foi possível abrir a sala local. Recarregue a página.'))

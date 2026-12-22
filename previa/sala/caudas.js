// Memória exclusiva da aba. Nunca expor os blocos pelo diário, áudio ou transporte.
// Um episódio associa o descarte à última cauda local do mesmo canal, sem
// inferir continuidade. Cada cauda é consumida no máximo uma vez.
const N=48000,MAX=8,PARTES=128,TTL=300000
const autores=['produto','chief','engenharia','qualidade']
function faixa(){return {pcm:new Int16Array(N),n:0,pos:0,partes:[],parcial:false}}
function apagar(f){if(f){f.pcm.fill(0);f.partes.length=0;f.n=0}}
function copiar(f,x,meta,cauda){
 if(!cauda&&(f.n===N||f.partes.length===PARTES)){f.parcial=true;return}
 const n=Math.min(x.length,cauda?N:N-f.n)
 const salto=cauda?x.length-n:0
 if(n<x.length||f.n+n>N)f.parcial=true
 if(f.partes.length===PARTES){
  // Limitar também o número de referências mesmo com muitos blocos pequenos.
  const velha=f.partes.shift()
  f.n-=velha.n;f.parcial=true
 }
 const sobra=f.n+n-N
 if(sobra>0){
  let k=sobra
  while(k){
   const a=f.partes[0],c=Math.min(k,a.n)
   k-=c;a.n-=c;a.salto+=c;f.n-=c
   if(!a.n)f.partes.shift()
  }
 }
 const ate=Math.min(n,N-f.pos)
 f.pcm.set(x.subarray(salto,salto+ate),f.pos)
 if(ate<n)f.pcm.set(x.subarray(salto+ate,salto+n))
 f.partes.push({...meta,n,salto})
 f.n+=n;f.pos=(f.pos+n)%N
}
// Ordem temporal do anel. Somente para comparação síncrona após a parada.
export function amostra(f,i){return f.pcm[(f.pos+N-f.n+i)%N]}
export function criarCaudas(consentiu,aoLimpar=()=>{}){
 if(consentiu!==true)return
 const inicio=performance.now(),parede=Date.now()
 const canais=new Map(),pares=[]
 let fechado=false,selado=false,incompleto=false,timer
 function limpar(){
  if(fechado)return
  fechado=true;clearTimeout(timer)
  for(const c of canais.values())apagar(c.aceita)
  for(const p of pares){apagar(p.aceita);apagar(p.descarte)}
  canais.clear();pares.length=0
  try{aoLimpar()}catch{}
 }
 function vigente(margem=0){
  if(!fechado&&(performance.now()-inicio+margem>=TTL||Date.now()-parede+margem>=TTL))limpar()
  return !fechado
 }
 timer=setTimeout(limpar,TTL)
 function registrar({autor,rx,ms,turno,concessao,resposta,aceito,descartes,fim}){
  if(selado||!vigente()||!autores.includes(autor))return
  try{
   if(!Number.isSafeInteger(rx)||rx<1||!Number.isFinite(ms)||!Number.isSafeInteger(turno))throw Error()
   const id=x=>x==null?null:typeof x==='string'&&x.length<=48&&new RegExp('^local-'+autor+'-[0-9]+$').test(x)?x:null
   const meta={rx,ms,turno,concessao:id(concessao),resposta:id(resposta)}
   if(!canais.has(autor))canais.set(autor,{})
   const c=canais.get(autor)
   if(aceito){
    if(!meta.resposta||!(aceito instanceof Int16Array)||!aceito.length)throw Error()
    if(c.par)c.par.semFim=true
    c.par=null
    if(c.id!==meta.resposta){apagar(c.aceita);c.aceita=null}
    c.id=meta.resposta
    copiar(c.aceita??=faixa(),aceito,meta,true)
   }
   if(descartes?.length){
    if(!c.par){
     if(pares.length>=MAX){incompleto=true;return}
     c.par={autor,aceita:c.aceita,descarte:faixa(),semFim:true}
     pares.push(c.par);c.aceita=null
    }
    const f=c.par.descarte
    for(const parte of descartes){
     if(f.n===N||f.partes.length===PARTES){f.parcial=true;break}
     const b=parte.inlineData.data
     if(typeof b!=='string'||!b.length||b.length>128000||b.length%4)throw Error()
     const bytes=Uint8Array.fromBase64?Uint8Array.fromBase64(b):Uint8Array.from(atob(b),c=>c.charCodeAt(0))
     try{
      if(!bytes.length||bytes.length%2)throw Error()
      copiar(f,new Int16Array(bytes.buffer,bytes.byteOffset,bytes.length/2),meta,false)
     }finally{bytes.fill(0)}
    }
   }
   if(fim&&c.par){c.par.semFim=false;c.par=null}
  }catch{
   // Não repetir, aguardar nem preencher buracos com silêncio.
   incompleto=true;selado=true
  }
 }
 function concluir(ler){
  if(!vigente())return
  selado=true
  for(const c of canais.values())apagar(c.aceita)
  canais.clear()
  ler(pares,incompleto,vigente)
 }
 return {registrar,concluir,limpar}
}

// Contexto novo, criado pelo clique após a parada. Única conexão com a
// saída local. Nenhum URL, arquivo, AudioElement, stream ou nó da reunião.
function escuta(vigente,aviso){
 let ctx,no,versao=0
 function parar(){
  versao++
  if(no){
   no.onended=null
   try{no.stop()}catch{}
   try{no.disconnect()}catch{}
   try{no.buffer?.getChannelData(0).fill(0)}catch{}
   no=null
  }
  aviso.textContent=''
 }
 async function ouvir(e,f,titulo){
  if(!e.isTrusted||document.hidden||!f.n||!vigente(f.n/24))return
  parar()
  const v=versao
  try{
   ctx??=new AudioContext()
   if(ctx.state!=='running')await ctx.resume()
   if(v!==versao||document.hidden||!vigente(f.n/24)||!f.n)return
   const buffer=ctx.createBuffer(1,f.n,24000),x=buffer.getChannelData(0)
   for(let i=0;i<f.n;i++)x[i]=amostra(f,i)/32768
   no=ctx.createBufferSource()
   no.buffer=buffer
   no.connect(ctx.destination)
   no.onended=()=>{if(v===versao)parar()}
   aviso.textContent=titulo+' · saída local'
   no.start()
  }catch{
   if(v===versao){parar();aviso.textContent='Saída local indisponível'}
  }
 }
 function fechar(){
  parar()
  if(ctx){ctx.close().catch(()=>{});ctx=null}
 }
 return {ouvir,parar,fechar}
}
function painel(pares,incompleto,limpar,vigente){
 const caixa=document.createElement('section')
 caixa.style.cssText='position:fixed;left:12px;bottom:12px;z-index:9998;background:#102130;color:#f3edde;border-radius:14px;padding:12px;max-width:90vw;max-height:72vh;overflow:auto'
 function criar(no,tag,texto){
  const e=document.createElement(tag)
  if(texto)e.textContent=texto
  no.append(e);return e
 }
 const abrir=criar(caixa,'button','Comparar caudas · '+pares.length+(incompleto?' · incompleto':''))
 criar(caixa,'button','Apagar').onclick=limpar
 const aviso=criar(caixa,'small')
 const player=escuta(vigente,aviso)
 criar(caixa,'button','Parar áudio').onclick=player.parar
 const corpo=criar(caixa,'div')
 corpo.hidden=true
 abrir.onclick=()=>{player.parar();corpo.hidden=!corpo.hidden}
 criar(corpo,'p','Use fones · 2 s por lado · Origem remota incerta')
 if(!pares.length)criar(corpo,'p','Sem PCM descartado disponível para comparação.')
 for(const p of pares){
  const bloco=criar(corpo,'details')
  criar(bloco,'summary',p.autor+' · rx '+(p.descarte.partes[0]?.rx??'—')+(p.semFim?' · fim não observado':''))
  const tela=criar(bloco,'canvas')
  tela.width=800;tela.height=104;tela.style.cssText='width:min(76vw,800px);display:block'
  const ctx=tela.getContext('2d')
  for(const [f,aceita] of [[p.aceita,true],[p.descarte,false]]){
   const titulo=aceita?'Cauda aceita':'Descarte'
   if(!f?.n){criar(bloco,'p',titulo+' · sem amostras');continue}
   criar(bloco,'button',aceita?'Ouvir cauda aceita':'Ouvir descarte').onclick=e=>player.ouvir(e,f,titulo)
   const cor=aceita?'#8fe1d3':'#ffc580'
   ctx.fillStyle=cor
   // 120 amostras por coluna. Alinhar bordas não elimina o intervalo real.
   for(let j=0;j<f.n;j+=120){
    let pico=0
    for(let i=j;i<Math.min(f.n,j+120);i++)pico=Math.max(pico,Math.abs(amostra(f,i)))
    const h=Math.max(.5,50*pico/32768)
    ctx.fillRect((aceita?400-Math.ceil(f.n/120):400)+j/120,52-h,1,2*h)
   }
   const d=criar(bloco,'details')
   criar(d,'summary',titulo+' · '+(f.n/24).toFixed(1)+' ms'+(f.parcial?' · janela parcial':'')).style.color=cor
   const tabela=criar(d,'pre')
   tabela.textContent='rx  ms da sala  turno  concessão local  resposta local  amostras  offset\n'+
    f.partes.map(x=>[x.rx,x.ms,x.turno,x.concessao??'—',x.resposta??'—',x.n,x.salto].join('  ')).join('\n')
  }
 }
 document.body.append(caixa)
 const ocultar=()=>{if(document.hidden)player.parar()}
 document.addEventListener('visibilitychange',ocultar)
 return ()=>{
  document.removeEventListener('visibilitychange',ocultar)
  player.fechar()
  for(const c of caixa.querySelectorAll('canvas'))c.width=0
  caixa.replaceChildren();caixa.remove()
 }
}
export function opcaoCaudas(extra,diagnostico){
 let ativa,remover,marcada=false,confirmada=false,encerrada=false
 extra.checked=false
 const ajustar=()=>{
  extra.disabled=!diagnostico.checked
  if(extra.disabled){extra.checked=false;marcada=false}
 }
 ajustar()
 diagnostico.addEventListener('change',ajustar)
 extra.addEventListener('click',e=>{marcada=e.isTrusted&&extra.checked&&diagnostico.checked})
 const limpar=()=>ativa?.limpar()
 function iniciar(){
  const sim=marcada&&extra.checked&&diagnostico.checked
  diagnostico.removeEventListener('change',ajustar)
  extra.disabled=true;diagnostico.disabled=true
  if(!sim)return
  try{
   ativa=criarCaudas(true,()=>{
    window.removeEventListener('pagehide',limpar)
    remover?.();remover=null;ativa=null
   })
   window.addEventListener('pagehide',limpar,{once:true})
  }catch{limpar()}
 }
 return {iniciar,registrar:e=>ativa?.registrar(e),limpar,
  confirmar(mp4){confirmada=mp4===true},
  encerrar(audioParado){
   if(encerrada)return
   encerrada=true
   if(!confirmada||audioParado!==true){limpar();return}
   try{ativa?.concluir((pares,parcial,vigente)=>{remover=painel(pares,parcial,limpar,vigente)})}
   catch{limpar()}
  }}
}

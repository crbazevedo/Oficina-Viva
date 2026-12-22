// Ponte entre a sala de voz e o coordenador Node local. Nenhum acesso do navegador à API externa.
import {opcaoCaudas} from './caudas.js'
import {montar} from './bancada.js'
const $=id=>document.getElementById(id)
const ws=new WebSocket('ws://'+location.host+'/sala')
const enviados=[]
let caudas
const canais=new Map(),pendentes=new Map()
let proximo=0,bancada,usada=false,pronta=false,finalizada=false,seq=0
const avisar=texto=>{$('ajuda').textContent=texto;$('estado').textContent=texto}
function mandar(op,dados={}){
 if(ws.readyState!==1||ws.bufferedAmount>12*1024*1024)throw Error('Conexão local indisponível')
 ws.send(JSON.stringify({op,...dados}))
}
function solicitar(op,dados={},signal,delta){
 return new Promise((resolve,reject)=>{
  if(signal?.aborted)return reject(Error('Cancelado'))
  const id=++proximo
  mandar(op,{id,...dados})
  const parar=()=>{
   if(!pendentes.has(id))return
   concluir(false,Error('Resposta local inconclusiva'))
   try{mandar('cancelar',{id})}catch{}
  }
  const timer=setTimeout(parar,op==='finalizar'?180000:34000)
  function concluir(ok,v){
   clearTimeout(timer)
   signal?.removeEventListener('abort',parar)
   pendentes.delete(id)
   if(ok)resolve(v);else reject(v)
  }
  pendentes.set(id,{concluir,delta})
  signal?.addEventListener('abort',parar,{once:true})
 })
}
async function* estruturar(autor,corpo,{signal}){
 let fim=false,erro,acordar
 const fila=[]
 solicitar('reflexao',{autor,corpo},signal,d=>{fila.push(d);acordar?.()})
 .catch(e=>erro=e).finally(()=>{fim=true;acordar?.()})
 while(!fim||fila.length){
  if(signal.aborted)throw Error('Cancelado')
  if(fila.length)yield fila.shift()
  else await new Promise(ok=>acordar=ok)
 }
 if(erro)throw erro
}
function abrirFluxo(autor,receber,{privada}){
 if(privada||canais.has(autor))throw Error('Canal extra indisponível')
 canais.set(autor,receber)
 return {enviar:(dados,turno,controle)=>mandar('live',{autor,dados,turno,controle}),
  retirar:resposta=>mandar('retirar_voz',{autor,resposta}),fechar(){
  canais.delete(autor)
  if(ws.readyState===1)mandar('fimlive',{autor})
 }}
}
function falha(texto){
 pronta=false
 $('reuniao').disabled=true
 bancada?.porta.falhar(Error(texto))
 avisar(texto)
}
ws.onclose=()=>{
 for(const p of pendentes.values())p.concluir(false,Error('Conexão local perdida'))
 if(!finalizada)falha('Conexão interrompida. Preserve a aba e os registros. Não repita.')
}
async function carregar(contexto){
 if(!isSecureContext||!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder?.isTypeSupported('audio/webm;codecs=opus')||!window.AudioContext)throw Error('Áudio local indisponível')
 caudas=opcaoCaudas($('caudas'),$('diagnostico'))
 const opcao=$('hipoteses'),diag=$('diagnostico')
 let aceitou=false,registrarRota=false
 opcao.checked=false
 const ajustarRota=()=>{
  opcao.disabled=usada||!diag.checked
  if(!diag.checked)opcao.checked=aceitou=false
 }
 ajustarRota()
 diag.addEventListener('change',ajustarRota)
 opcao.addEventListener('click',e=>{aceitou=e.isTrusted&&diag.checked&&opcao.checked})
 bancada=montar({simulado:false,contexto,abrirFluxo,estruturar,privada:false,caudas,
  ganho:()=>Math.min(9,Math.max(0,Number($('ganho').value)||0)),
  diagnostico:()=>$('diagnostico').checked,
  registrar:evento=>{
   const copia=structuredClone(evento)
   mandar('diario',{evento:copia})
   enviados.push(copia)
  },
  abrirMic:()=>navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,channelCount:1},video:false}),
  decisoes:(rota,corpo)=>solicitar('motor',{rota,corpo}),
  decidirConvite:(corpo,signal,rota)=>solicitar('convite',{corpo,rota:registrarRota?rota:undefined},signal),
  async gravarBloco(blob,captura){
   const bytes=new Uint8Array(await blob.arrayBuffer())
   let texto=''
   for(let i=0;i<bytes.length;i+=8192)texto+=String.fromCharCode(...bytes.subarray(i,i+8192))
   const bloco=++seq
   const confirmado=await solicitar('audio',{seq:bloco,bytes:btoa(texto),captura})
   if(confirmado!==bloco)throw Error('Recibo de áudio divergente')
  },
  async salvarLocal({tipo,simulado,eventos}){
   if(tipo!=='registro'||simulado!==false)throw Error('Registro inválido')
   $('estado').textContent='Salvando a gravação local…'
   const registro=await solicitar('finalizar',{eventos:eventos.length===enviados.length?enviados:eventos,seq})
   finalizada=true
   caudas?.confirmar(registro?.mp4)
   return registro
  }
 })
 document.addEventListener('oficina:gravacao',e=>{
  try{mandar('gravacao',{tipo:e.detail.tipo})}catch{
   // Sem o fim, o servidor não entra em salvamento. O close drena o que o
   // navegador já aceitou e aciona a parada parcial, sem repetir o comando.
   if(ws.readyState===1)ws.close()
   falha('Gravação local indisponível. Preserve esta aba.')
  }
 })
 $('prova').hidden=true
 $('reuniao').addEventListener('click',async e=>{
  e.stopImmediatePropagation()
  if(!pronta||usada||!e.isTrusted||document.hidden)return
  usada=true
  registrarRota=aceitou&&opcao.checked&&diag.checked
  ajustarRota()
  caudas.iniciar()
  $('reuniao').disabled=true
  try{
   avisar('Reservando esta entrada pessoal…')
   await solicitar('autorizar',{registrarRota})
   $('reuniao').onclick()
  }catch{caudas.limpar();falha('Entrada não confirmada. Consulte o Terminal. Não repita.')}
 },true)
 await import('./tela.js')
 const ajustar=()=>{
  if(usada||!pronta)$('reuniao').disabled=true
  if(!usada&&pronta&&$('ajuda').textContent!==ajuda)$('ajuda').textContent=ajuda
  if(finalizada&&$('ajuda').textContent!==salva)$('ajuda').textContent=salva
 }
 const ajuda='Entrada única · Gemini com cobrança · 10 min previstos · Use fones. A gravação inclui a sala e seu microfone ao falar.'
 const salva='Sessão finalizada. Consulte o registro. Feche a janela para liberar o Terminal.'
 pronta=true
 new MutationObserver(ajustar).observe($('ajuda'),{childList:true})
 ajustar()
}
ws.onmessage=({data})=>{
 try{
  const m=JSON.parse(data)
  if(m.op==='pronto')carregar(m.contexto).catch(()=>falha('A sala não ficou pronta. Confira o navegador.'))
  if(m.op==='isolado')bancada.porta.isolar(m.autor,m.codigo)
  if(m.op==='retirada')canais.get(m.autor)?.(null,null,null,m)
  if(m.op==='live')canais.get(m.autor)?.(m.dados,m.rx,m.concessao??null)
  if(m.op==='registro_omitido')avisar('Registro local de hipóteses indisponível.')
  if(m.op==='delta')pendentes.get(m.id)?.delta(m.dados)
  if(m.op==='resposta')pendentes.get(m.id)?.concluir(!m.erro,m.erro?Error('Operação inconclusiva'):m.resultado)
  if(m.op==='falha')falha('Sessão interrompida · '+m.codigo+'. Aguarde a gravação local.')
 }catch{falha('Falha ao receber evento local.')}
}

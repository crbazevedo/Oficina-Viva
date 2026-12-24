import {recibos} from './recibos.mjs'
import {diario} from './diario.mjs'
import {join} from 'node:path'
import {mkdirSync,appendFileSync,writeFileSync} from 'node:fs'
import {setup,vozes} from './sala/gemini.js'
import {indice} from './sala/bancada.js'
import {isDeepStrictEqual} from 'node:util'

const exigir=ok=>{if(!ok)throw Error('invalido')}
const dados=(p,x)=>writeFileSync(p,JSON.stringify(x)+'\n',{flag:'wx',mode:0o600})
const limites=Object.freeze({decisions:245,texto:260})
const papeis=Object.keys(vozes)
export function ligar({socket,pasta,contexto,motor,autorizar,video,aoFinal}){
 const player=recibos()
 const ausentes=new Set(),conexoes=new Map(),ativos=new Map(),total={decisions:0,texto:0}
 let turnoAtual=0,ultimo=0,estado='espera',api,tempo,videoAtivo=false,gravou=false,seq=0,inicio,encerrada=false
 let consentiu=false,diagnostico=false
 const registrados=new Set()
 // Somente o campo entregue ao roteador, sem salvar pauta, headers ou respostas.
 function registrarRota(m){
  if(!consentiu||!diagnostico||!m.rota)return
  const {turno,origens}=m.rota
  if(turno!==turnoAtual||!Number.isSafeInteger(turno)||turno<1||registrados.has(turno)||registrados.size>=24)return
  try{
   const {ultima,orador}=JSON.parse(m.corpo.input)
   if(orador!=='ceo'||!Array.isArray(ultima)||!ultima.length||ultima.length>4||
      !Array.isArray(origens)||origens.length!==ultima.length||new Set(origens).size!==origens.length||
      !origens.every(a=>papeis.includes(a)||a==='auxiliar')||
      !ultima.every(x=>typeof x==='string'&&x.length&&x.length<=1400))return
   const sensivel=ultima.some(x=>/bearer |api[_ -]?key|senha|password|token de acesso|chave de api|[a-z0-9_+=-]{24,}/i.test(x))
   const item={turno,idLocal:m.id,ms:Math.round(performance.now()-inicio),origens,
    ...(sensivel?{omitido:true}:{hipoteses:ultima})}
   appendFileSync(arquivo('hipoteses-locais.jsonl'),JSON.stringify(item)+'\n',{flag:registrados.size?'a':'wx',mode:0o600})
   registrados.add(turno)
  }catch{consentiu=false;enviar({op:'registro_omitido'})}
 }
 const naoEscritos=new Set()
 let registro=null,problema=null,falhaVideo=false,jaFinalizou=false,seguro,gravador,semAudio=false
 const trilha=diario(pasta,contexto.id)
 const arquivo=n=>join(pasta,n)
 function enviar(m){
  if(socket.readyState===1)socket.send(JSON.stringify(m))
 }
 function uso(e){
  if(e.operacao==='live'&&['fechado','falha'].includes(e.estado)&&Object.keys(e.porTurno||{}).length)
   naoEscritos.add(e.autor)
  appendFileSync(arquivo('consumo.jsonl'),JSON.stringify({ms:Math.round(performance.now()-inicio),sala:contexto.id,turno:turnoAtual,...e})+'\n',{mode:0o600})
  if(e.estado==='falha'&&['http_401','http_403','http_429'].includes(e.codigo))queueMicrotask(()=>falhar(e.codigo))
 }
 function cortar(){
  player.fechar(problema?'erro':'parada')
  clearTimeout(tempo)
  api?.fechar()
  for(const a of ativos.values())a.abort()
  ativos.clear()
  motor.fechar()
 }
 function fechar(ok){
  if(jaFinalizou)return
  jaFinalizou=true
  clearTimeout(seguro)
  cortar()
  gravador?.parar()
  aoFinal(ok)
 }
 function falhar(codigo){
  if(problema||encerrada||jaFinalizou)return
  problema=codigo
  enviar({op:'falha',codigo})
  cortar()
  seguro=setTimeout(()=>fechar(false),30000)
 }
 async function pedir(op,corpo,opcoes,convite){
  exigir(api&&!problema&&!encerrada&&estado==='ativa'&&performance.now()-inicio<720000)
  const k=op==='decisions'?'decisions':'texto'
  if(total[k]>=limites[k]){falhar('limite_de_pedidos');throw Error('limite')}
  total[k]++
  const retorno=api.pedir(op,corpo,{...opcoes,turno:turnoAtual})
  if(convite)registrarRota(convite)
  return retorno
 }
 async function reservar(){
  exigir(estado==='espera'&&!problema)
  estado='reservando'
  mkdirSync(pasta,{mode:0o700})
  gravador=video(()=>{falhaVideo=true;falhar('video_incompleto')})
  // Vídeo nativo (SCK): só autorizar depois do preparo; falha, prazo ou cancelamento abortam sem SOLICITAR.
  // Outros gravadores não expõem preparado(): comportamento inalterado.
  await gravador.preparado?.()
  if(problema||jaFinalizou)throw Error('interrompida')
  api=await autorizar(uso)
  if(problema||jaFinalizou){api.fechar();throw Error('interrompida')}
  inicio=performance.now()
  tempo=setTimeout(()=>falhar('limite_de_12_minutos'),720000)
  estado='ativa'
  return true
 }
 function isolar(autor,codigo){
  if(ausentes.has(autor)||problema||encerrada||estado==='salvando')return
  if(/^(registro_invalido|live_erro_http_(401|403|429)|http_(401|403|429))$/.test(codigo))return falhar(codigo)
  player.interromper(autor,'erro')
  ausentes.add(autor)
  conexoes.get(autor)?.fechar()
  enviar({op:'isolado',autor,codigo})
 }
 function fluxo({autor,sessao,dados,turno,controle}){
  if(problema||estado==='salvando')return
  exigir(estado==='ativa'&&videoAtivo&&papeis.includes(autor))
  if(ausentes.has(autor))return
  if(!conexoes.has(autor)){
   exigir(isDeepStrictEqual(dados,setup(autor,contexto.instrucoes[autor])))
   let canal
   try{canal=api.abrir(autor,{
    mensagem:(dados,rx,concessao)=>{
     if(!problema&&!jaFinalizou&&estado==='ativa'&&!ausentes.has(autor)&&conexoes.get(autor)===canal)
      enviar({op:'live',autor,sessao,dados,rx,concessao})
    },
    falha:codigo=>isolar(autor,codigo)
   })}catch(e){if(!ausentes.has(autor)&&!problema)throw e;return}
   conexoes.set(autor,canal)
  }
  try{
   conexoes.get(autor).enviar(dados,turno,controle)
   if(!ausentes.has(autor)&&!problema)player.controle(autor,controle)
  }
  catch(e){
   // O callback pode ter isolado o mesmo canal antes da exceção.
   if(!ausentes.has(autor)&&!problema)isolar(autor,'live_excecao')
  }
 }
 function gravacao(tipo){
  exigir(estado==='ativa')
  if(tipo==='inicio'){
   exigir(!gravou&&!problema)
   gravou=videoAtivo=true
   gravador.iniciar()
  }else{
   exigir(tipo==='fim'&&videoAtivo)
   videoAtivo=false
   gravador.parar()
   estado='salvando'
   cortar()
   clearTimeout(seguro)
   seguro=setTimeout(()=>fechar(false),175000)
  }
 }
 function audio(m){
  exigir(gravou&&!encerrada&&Number.isSafeInteger(m.seq)&&m.seq>0&&m.seq<=seq+1&&typeof m.bytes==='string'&&m.bytes.length<=2048000)
  const b=Buffer.from(m.bytes,'base64')
  exigir(b.length&&b.toString('base64')===m.bytes&&seq<2000)
  const recebido=trilha.audio(m.seq,b,m.captura)
  seq=Math.max(seq,recebido)
  return recebido
 }
 async function finalizar(m){
  exigir(!encerrada&&estado==='salvando'&&Array.isArray(m.eventos)&&m.eventos.length&&
    m.eventos.every(e=>e.simulado===false&&typeof e.tipo==='string'))
  encerrada=true
  const eventos=m.eventos
  dados(arquivo('eventos.json'),eventos)
  const audio=!!seq&&seq===m.seq&&!semAudio
  const confirmado=trilha.conferir(eventos)
  const ok=confirmado&&!naoEscritos.size&&!eventos.some(e=>e.tipo==='isolado')&&!ausentes.size&&!problema&&audio&&!eventos.some(e=>e.tipo==='erro'||e.tipo==='falha_fechamento')&&eventos.some(e=>e.tipo==='encerramento'&&e.ok)
  const mp4=audio&&await gravador.exportar()&&!falhaVideo
  const sincronia=gravador.medida?.()?.sincronia??'sem_medicao'
  const completa=!!(ok&&mp4&&sincronia==='dentro_da_tolerancia')
  const texto=completa?'Gravação local salva · Consulte o registro.':'Registro parcial · Verifique as pendências e preserve os arquivos.'
  const indiceLocal={...indice(eventos,false),completa,audio,video:mp4,diarioConfirmado:confirmado,degradada:!!ausentes.size||eventos.some(e=>e.tipo==='isolado')}
  dados(arquivo('indice.json'),indiceLocal)
  registro={id:contexto.id,cartao:contexto.cartao,modo:'reuniao',audio,video:mp4,eventos,audio_ms:0,parcial:!completa,sincronia}
  dados(arquivo('estado.json'),{completa,confirmado,problema,ausentes:[...ausentes],mp4,audio,sincronia,escritaPendente:[...naoEscritos],pedidos:total,blocos:seq,fatura:null})
  setImmediate(()=>fechar(completa))
  return {texto,ok:completa,mp4:mp4===true}
 }
 async function receber(m){
  const {op,autor,id}=m
  if(op==='cancelar'){ativos.get(id)?.abort();return}
  if(op==='retirar_voz'){
   if(!ausentes.has(autor)&&!problema&&estado==='ativa'){
    const situacao=conexoes.get(autor).retirar(m.resposta)
    enviar({op:'retirada',autor,resposta:m.resposta,situacao})
   }
   return
  }
  // A troca de sessão não interrompe o som já entregue ao player.
  if(op==='fimlive'&&m.troca===true){conexoes.get(autor)?.fechar();conexoes.delete(autor);return}
  if(op==='fimlive'){player.interromper(autor,'parada');conexoes.get(autor)?.fechar();return}
  if(op==='gravacao')return gravacao(m.tipo)
  if(op==='diario'){
   exigir(gravou&&!encerrada)
   trilha.evento(m.evento)
   player.evento(m.evento)
   if(m.evento.tipo==='inicio'&&m.evento.idEvento===1)diagnostico=m.evento.diagnostico===true
   if(m.evento.tipo==='isolado'&&papeis.includes(m.evento.autor))ausentes.add(m.evento.autor)
   if(m.evento.tipo==='vez')turnoAtual=m.evento.turno
   return
  }
  if(op==='live')return fluxo(m)
  exigir(Number.isSafeInteger(id)&&id>ultimo&&!encerrada&&!jaFinalizou)
  ultimo=id
  const ac=new AbortController()
  ativos.set(id,ac)
  try{
   let resultado
   if(op==='autorizar'){exigir(estado==='espera');consentiu=m.registrarRota===true;resultado=await reservar()}
   else if(op==='audio')resultado=audio(m)
   else if(op==='finalizar')resultado=await finalizar(m)
   else{
    exigir(estado==='ativa'&&videoAtivo&&!problema)
    if(op==='motor')resultado=await motor.post(m.rota,m.corpo)
    else if(op==='convite'){
     resultado=(await pedir('decisions',m.corpo,{signal:ac.signal},m)).resultado
    }
    else{
     exigir(op==='reflexao'&&(autor==='sala'||papeis.includes(autor)&&conexoes.has(autor)&&!ausentes.has(autor)))
     const s=m.corpo?.systemInstruction?.parts?.[0]?.text
     exigir(typeof s==='string'&&(autor!=='sala'&&s.startsWith(contexto.reflexoes[autor]+'\nOperação ')||
      autor==='sala'&&s.startsWith('Escuta do microfone de Alex.\nOperação escuta_ceo.')))
     await pedir('reflexao',m.corpo,{autor,signal:ac.signal,delta:dados=>enviar({op:'delta',id,dados})})
    }
   }
   enviar({op:'resposta',id,resultado})
  }catch{
   if(op==='audio')semAudio=true
   enviar({op:'resposta',id,erro:true})
   if(op==='finalizar'||op==='autorizar')fechar(false)
   else if(op==='audio')falhar('audio_local')
  }finally{ativos.delete(id)}
 }
 socket.on('message',b=>{
  try{receber(JSON.parse(b)).catch(()=>falhar('ligacao_local'))}
  catch{falhar('envelope_local')}
 })
 socket.on('error',()=>falhar('transporte_local'))
 socket.on('close',()=>{player.fechar('desconexao');if(!encerrada)fechar(false)})
 const {memorias,...publico}=contexto
 enviar({op:'pronto',contexto:publico})
 return {estadoReproducao:player.estado,pedir,falhar,fechar:()=>fechar(false),registro:()=>registro}
}

// Somente no processo Node autorizado. Nenhuma descoberta de chaves, SDK,
// redirecionamento, retomada de sessão ou reenvio automático.
import https from 'node:https'
import { createRequire } from 'node:module'
const require = createRequire(import.meta.url)

const host='generativelanguage.googleapis.com'
const live='wss://'+host+'/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent'
const vozes={produto:'Aoede',engenharia:'Charon',qualidade:'Kore',chief:'Puck'}
const texto='gemini-3.1-flash-lite'
const rotas=new Map([
 ['decisions','/v1beta/decisions'],
 ['estruturada','/v1beta/models/'+texto+':generateContent'],
 ['reflexao','/v1beta/models/'+texto+':streamGenerateContent?alt=sse']
])
const exigir=(ok,codigo)=>{if(!ok)throw Error(codigo)}
const objeto=x=>x!==null&&typeof x==='object'&&!Array.isArray(x)
const contador=n=>Number.isSafeInteger(n)&&n>=0
const status=n=>Number.isInteger(n)&&n>=100&&n<600?'http_'+n:'http_invalido'

// Amostras cumulativas da API, não incrementos. Ausente não implica zero.
function tokens(m){
 if(!objeto(m))return undefined
 const campos=['total_input_tokens','total_output_tokens','total_tokens','promptTokenCount',
   'responseTokenCount','candidatesTokenCount','thoughtsTokenCount','totalTokenCount']
 return Object.fromEntries(campos.filter(k=>contador(m[k])).map(k=>[k,m[k]]))
}
function preparar(op,b){
 exigir(rotas.has(op)&&objeto(b),'operacao_invalida')
 if(op==='decisions'){
  exigir(b.model==='gemini-decision-2'&&objeto(b.questions)&&
    Object.keys(b.questions).length>0&&Object.keys(b.questions).length<=1000,'decisions_invalido')
 }else{
  const cfg=b.generationConfig
  exigir(cfg?.responseMimeType==='application/json'&&objeto(cfg.responseJsonSchema)&&
    Number.isSafeInteger(cfg.maxOutputTokens)&&cfg.maxOutputTokens>0&&cfg.maxOutputTokens<=3072&&
    !b.tools&&!b.cachedContent&&!b.model,'estruturada_invalida')
  exigir(!cfg.thinkingConfig||cfg.thinkingConfig.thinkingLevel==='MINIMAL','nivel_invalido')
  b={...b,generationConfig:{...cfg,thinkingConfig:{thinkingLevel:'MINIMAL'}}}
 }
 let bytes
 try{bytes=Buffer.from(JSON.stringify(b))}catch{throw Error('pedido_invalido')}
 exigir(bytes.length<=(op==='reflexao'?8*1024*1024:512*1024),'pedido_grande')
 return bytes
}

// Cada evento data contém uma GenerateContentResponse independente.
// Decodificar UTF-8 e enquadrar eventos atravessando limites de pacote.
function sse(receber){
 let resto='',dados=[],eventos=0
 return (parte,fim)=>{
  const linhas=(resto+parte).split('\n')
  resto=linhas.pop()
  for(let linha of linhas){
   if(linha.endsWith('\r'))linha=linha.slice(0,-1)
   if(linha.startsWith('data:'))dados.push(linha.slice(5))
   if(!linha&&dados.length){
    receber(JSON.parse(dados.join('\n')))
    eventos++
    dados=[]
   }
  }
  if(fim)exigir(eventos&&!resto&&!dados.length,'sse_incompleto')
 }
}

// O segundo parâmetro é usado apenas na bancada com ambos os canais em memória.
export function criarProvedor({fornecer,modeloTexto=texto,uso=()=>{}},
                             {socket,post}={socket:require('ws'),post:https.request}){
 exigir(typeof socket==='function'&&typeof post==='function','transporte_incompleto')
 exigir(modeloTexto===texto&&typeof fornecer==='function'&&typeof uso==='function','configuracao_invalida')
 const canais=new Map(),fim=new AbortController()
 const registrar=ev=>{try{uso(ev)}catch{throw Error('registro_invalido')}}
 const cabecalho=()=>{
  let v
  try{v=fornecer()}catch{throw Error('autorizacao_ausente')}
  exigir(typeof v==='string'&&/^[!-~]+$/.test(v),'autorizacao_ausente')
  return {'x-goog-api-key':v}
 }
 function abrir(autor,{mensagem,falha}){
  exigir(!fim.signal.aborted&&typeof autor==='string'&&Object.hasOwn(vozes,autor)&&!canais.has(autor)&&
    typeof mensagem==='function'&&typeof falha==='function','canal_indisponivel')
  let numero=0,recebidos=0,atual={},w,fechada=false,aguardando,configurado=false,pronto=false
  // Uma escrita em voo por socket. Orçamento conjunto, incluindo o frame.
  const pendentes=[],teto=256*1024
  // Identificadores da Ponte, únicos neste canal. Só evitam repetir
  // controles locais. Não identificam PCM nem terminais vindos do serviço.
  const controles=new Map()
  let voo=null,bytesEspera=0,enviado,concessao=null,iniciada=null,continuarAtividade=false
  const evento=(estado,outros={})=>registrar({operacao:'live',autor,estado,...outros})
  function fechar(codigo){
   if(fechada)return
   fechada=true
   // Só um encerramento pedido libera o participante para outra sessão.
   if(!codigo)canais.delete(autor)
   controles.clear()
   aguardando=undefined
   const porTurno={}
   for(const {ref} of voo?[voo,...pendentes]:pendentes){
    const x=porTurno[ref.turno]??={audio:0,controle:0}
    x[ref.operacaoLive==='audio'?'audio':'controle']++
   }
   const saldo={porTurno,turnoEmVoo:voo?.ref.turno,itensPendentes:pendentes.length,bytesEspera,emVoo:voo?.ref.numero,idadeMs:voo?Math.round(performance.now()-voo.t):0}
   pendentes.length=0;bytesEspera=0;voo=null
   try{if(w?.readyState===1&&!codigo)w.close(1000);else w?.terminate()}catch{}
   try{evento(codigo?'falha':'fechado',{codigo,...atual,...saldo})}catch{codigo='registro_invalido'}
   if(codigo)falha(codigo)
  }
  canais.set(autor,()=>fechar())
  const headers=cabecalho()
  evento('tentativa')
  try{
   w=new socket(live,{headers,followRedirects:false,perMessageDeflate:false,
     handshakeTimeout:5000,maxPayload:2*1024*1024})
  }catch{fechar('live_conexao');throw Error('live_conexao')}
  function bombear(){
   if(fechada||voo||!pendentes.length)return
   const item=voo=pendentes.shift()
   bytesEspera-=item.custo
   const ref=enviado={...item.ref,fila:w.bufferedAmount,esperaMs:Math.round(performance.now()-item.t)}
   try{
    exigir(w.readyState===1,'live_estado')
    exigir(w.bufferedAmount<teto,'live_fila')
    // Marcador local só no despacho do último controle, nunca no enfileiramento.
    if(ref.concessao)iniciada=ref.concessao
    if(ref.ultimoControle)concessao=ref.concessao
    evento('envio_local',ref)
    const inicio=performance.now()
    w.send(item.str,e=>{
     if(fechada||voo!==item)return
     const fim={...ref,demoraMs:Math.round(performance.now()-inicio)}
     if(e){atual=fim;fechar('live_callback');return}
     try{evento('escrita_local',fim)}catch{fechar('registro_invalido');return}
     voo=null
     if(pendentes.length)queueMicrotask(bombear)
    })
   }catch(e){
    atual=ref
    const erro=['live_estado','live_fila','registro_invalido'].includes(e.message)?e.message:'live_excecao'
    fechar(erro)
    return erro
   }
  }
  function escrever(str){
   const ref={...atual,socket:w.readyState,fila:w.bufferedAmount,bytes:Buffer.byteLength(str)}
   atual=ref
   exigir(w.readyState===1,'live_estado')
   const custo=ref.bytes+14
   exigir(Math.max(voo?.custo||0,w.bufferedAmount)+bytesEspera+custo<=teto,'live_fila')
   if(voo&&!pendentes.length)evento('pressao',{...ref,emVoo:voo.ref.numero})
   pendentes.push({ref,str,custo,t:performance.now()});bytesEspera+=custo
   const erro=bombear()
   if(erro)throw Error(erro)
  }
  w.on('error',()=>fechar('live_conexao'))
  w.once('unexpected-response',(_,res)=>{res.destroy();fechar(status(res.statusCode))})
  w.once('close',n=>fechar('live_fechado_'+(Number.isInteger(n)?n:0)))
  w.once('open',()=>{
   if(fechada)return
   try{
    evento('aberto')
    if(aguardando){escrever(aguardando);aguardando=undefined}
   }catch(e){fechar(['live_estado','live_fila','registro_invalido'].includes(e.message)?e.message:'live_abertura_envio')}
  })
  let mensagemLocal=0,limiteSolicitado
  const flag=(o,k)=>!Object.hasOwn(o,k)?'ausente':typeof o[k]==='boolean'?o[k]:'outro'
  w.on('message',bytes=>{
   const msgLocal=++mensagemLocal
   if(fechada)return
   try{
    const m=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes))
    const sc=m.serverContent
    const rx=sc?++recebidos:undefined
    const pcm=sc?.modelTurn?.parts?.filter(x=>!x.thought&&x.inlineData?.mimeType==='audio/pcm;rate=24000')||[]
    const bytesPcm=pcm.reduce((n,x)=>n+Buffer.byteLength(x.inlineData.data,'base64'),0)
    if(sc)evento('entrada_live',{rx,msgLocal,
     flags:{geracao:flag(sc,'generationComplete'),fim:flag(sc,'turnComplete'),interrupcao:flag(sc,'interrupted'),espera:flag(sc,'waitingForInput')},
     temEstado:Object.hasOwn(sc,'interactionStatus'),temMotivo:Object.hasOwn(sc,'turnCompleteReason'),bytesPcm,concessao,turno:enviado?.turno,apos:enviado?.numero,bytes:bytes.length,
     emVoo:voo?.ref.numero,itensPendentes:pendentes.length,interrompida:!!sc.interrupted,
     geracaoConcluida:!!sc.generationComplete,esperandoEntrada:!!sc.waitingForInput,
     estadoInteracao:['IDLE','IN_PROGRESS'].includes(sc.interactionStatus)?sc.interactionStatus:undefined,
     motivoFim:['STOP','TURN_COMPLETE_REASON_UNSPECIFIED','MAX_TOKENS'].includes(sc.turnCompleteReason)?sc.turnCompleteReason:sc.turnCompleteReason?'outro':undefined,
     partes:sc.modelTurn?.parts?.length||0,legenda:!!sc.outputTranscription?.text,
     hipotese:!!sc.inputTranscription?.text,fim:!!sc.turnComplete})
    if(m.error)return fechar('live_erro_'+status(m.error.code))
    if(m.setupComplete){
     exigir(configurado&&!pronto,'live_setup')
     pronto=true
     evento('pronto',{msgLocal,limiteSolicitado})
    }
    exigir(pronto,'live_setup')
    if(m.usageMetadata)evento('consumo',{msgLocal,rx,ultimoRxLocal:recebidos,tokens:tokens(m.usageMetadata)})
    mensagem(m,rx,concessao)
   }catch(e){fechar(e.message==='registro_invalido'?'registro_invalido':'live_mensagem')}
  })
  function retirar(id){
   exigir(typeof id==='string'&&/^local-[a-z]+-[0-9]+$/.test(id),'live_envelope')
   let retirados=0
   for(let i=pendentes.length-1;i>=0;i--){
    const item=pendentes[i]
    if(item.ref.concessao!==id)continue
    if(item.ref.operacaoLive==='activityEnd')continuarAtividade=true
    bytesEspera-=item.custo;pendentes.splice(i,1);retirados++
   }
   const estado=iniciada===id?(concessao===id?'despachada':'parcial'):retirados?'retirada':'incerta'
   if(controles.has(id))controles.set(id,'retirado')
   evento('concessao_retirada',{concessao:id,retirados,situacao:estado})
   if(estado==='parcial'||estado==='incerta')fechar('live_controle_incerto')
   return estado
  }
  function enviar(obj,turno=0,controle){
   atual={numero:++numero,turno:Number.isSafeInteger(turno)?turno:0,
    operacaoLive:obj?.setup?'setup':['audio','text','activityStart','activityEnd'].find(k=>obj?.realtimeInput?.[k])||'outra'}
   exigir(!fechada,'canal_fechado')
   try{
    exigir(objeto(obj)&&Object.keys(obj).length===1,'live_envelope')
    if(!configurado){
     const c=obj.setup?.generationConfig
     exigir(obj.setup?.model==='models/gemini-live-1'&&!obj.setup.tools&&!obj.setup.sessionResumption&&
      c?.responseModalities?.length===1&&c.responseModalities[0]==='AUDIO'&&
      Number.isInteger(c.maxOutputTokens)&&c.maxOutputTokens>0&&c.maxOutputTokens<=8192&&
      c.speechConfig?.voiceConfig?.prebuiltVoiceConfig?.voiceName===vozes[autor]&&
      obj.setup.realtimeInputConfig?.automaticActivityDetection?.disabled===true,'live_setup')
     limiteSolicitado=c.maxOutputTokens
     configurado=true
    }else exigir(pronto&&objeto(obj.realtimeInput),'live_entrada')
    if(controle){
     exigir(typeof controle.id==='string'&&/^local-[a-z]+-[0-9]+$/.test(controle.id)&&
       ['text','activityEnd'].includes(atual.operacaoLive)&&typeof controle.ultimo==='boolean','live_envelope')
     const fase=controles.get(controle.id)
     exigir(!fase||fase==='texto'&&controle.ultimo&&atual.operacaoLive==='activityEnd','live_controle_duplicado')
     controles.set(controle.id,controle.ultimo?'final':'texto')
     atual.concessao=controle.id;atual.ultimoControle=controle.ultimo
    }
    // Se o fim foi retirado, a atividade de escuta anterior permanece aberta.
    if(continuarAtividade&&atual.operacaoLive==='activityStart'){
     continuarAtividade=false;evento('escuta_continua',atual);return
    }
    if(atual.operacaoLive==='activityEnd')continuarAtividade=false
    const str=JSON.stringify(obj)
    exigir(Buffer.byteLength(str)<256*1024,'live_tamanho')
    if(w.readyState===0&&!aguardando)aguardando=str // só o setup
    else escrever(str)
   }catch(e){
    const motivo=['live_estado','live_fila','live_envelope','live_controle_duplicado','live_tamanho','live_setup','live_entrada','registro_invalido'].includes(e.message)?e.message:'live_excecao'
    fechar(motivo);throw Error(motivo)
   }
  }
  return {enviar,retirar,fechar:()=>fechar()}
 }

 let idPedido=0
 async function pedir(operacao,corpo,{signal,delta,turno=0,autor='sala'}={}){
  const ref={operacao,turno,autor,numero:++idPedido}
  const fluxo=operacao==='reflexao'
  exigir(!fim.signal.aborted&&!signal?.aborted,'cancelado')
  exigir(!fluxo||typeof delta==='function','delta_ausente')
  const bytes=preparar(operacao,corpo)
  const headers={...cabecalho(),'Content-Type':'application/json','Content-Length':bytes.length,
   Accept:fluxo?'text/event-stream':'application/json'}
  const prazo=AbortSignal.timeout(30000)
  const parar=AbortSignal.any([fim.signal,prazo,...(signal?[signal]:[])])
  let codigo='rede',medida,requestId=null,req
  registrar({...ref,estado:'tentativa'})
  try{
   const res=await new Promise((resolve,reject)=>{
    req=post({hostname:host,path:rotas.get(operacao),method:'POST',headers,signal:parar,agent:false},resolve)
    req.on('error',reject)
    req.end(bytes)
   })
   if(res.statusCode!==200){codigo=status(res.statusCode);res.destroy();throw Error(codigo)}
   codigo=fluxo?'sse_invalido':'resposta_invalida'
   function id(v){
    if(typeof v==='string'&&/^[a-zA-Z0-9_+./=:-]{1,256}$/.test(v))requestId??=v
   }
   id(res.headers['x-request-id']);id(res.headers['x-goog-request-id'])
   const aceitar=m=>{
    exigir(objeto(m)&&!m.error&&!parar.aborted,codigo)
    id(m.responseId)
    medida=tokens(m.usageMetadata??m.usage)??medida
    if(fluxo)delta(m)
    return m
   }
   let bruto='',total=0
   const leitor=new TextDecoder('utf-8',{fatal:true})
   const absorver=fluxo?sse(aceitar):x=>{bruto+=x}
   for await(const bloco of res){
    exigir((total+=bloco.length)<=2*1024*1024,codigo)
    absorver(leitor.decode(bloco,{stream:true}))
   }
   exigir(!parar.aborted&&res.complete!==false,codigo)
   absorver(leitor.decode(),true)
   const resultado=fluxo?null:aceitar(JSON.parse(bruto))
   registrar({...ref,estado:'concluido',tokens:medida})
   return {resultado,requestId}
  }catch{
   req?.destroy()
   if(parar.aborted)codigo=prazo.aborted?'prazo':'cancelado'
   registrar({...ref,estado:'falha',codigo,tokens:medida})
   throw Error(codigo)
  }
 }
 function fechar(){
  fim.abort()
  try{for(const parar of canais.values())parar()}
  finally{canais.clear();fornecer=null}
 }
 return {abrir,pedir,fechar}
}

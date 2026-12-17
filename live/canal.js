// A fronteira de cada papel é uma PeerConnection. Nenhum SDP ou segredo no diário.
export const pausa=ms=>new Promise(r=>setTimeout(r,ms))
export function exigir(x,msg){if(!x)throw Error(msg)}
export async function hash(t){
 const data=typeof t==='string'?new TextEncoder().encode(t):t
 return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',data)),x=>x.toString(16).padStart(2,'0')).join('')
}
const campos=(xs)=>Object.fromEntries(xs.map(x=>[x,{type:'string'}]))
const definicoes={
 conferir:['Sem áudio, devolva as strings vazias e os três inteiros zero. Com áudio, registre as duas palavras do código. Para cada cor informe a duração FINAL em minutos. A correção substitui só o valor da cor citada, a outra fica igual. Compare os dois números finais. Se azul for menor, vence azul. Se verde for menor, vence verde. Informe a diferença em minutos entre o maior e o menor. Sem adivinhar.',
  {codigo:{type:'string'},azul:{type:'integer'},verde:{type:'integer'},vence:{type:'string',enum:['','azul','verde']},diferenca:{type:'integer'}}],
 palavra:['Ouça o que mudou. Decida se tem contribuição nova, se mantém ou reformula sua intenção de falar, ou se baixa a mão. Motivo público até 100 caracteres. Sem rascunhar a fala. Não duplique pontos resolvidos.',
  {acao:{type:'string',enum:['pedir','manter','reformular','retirar','ouvir']},motivo:{type:'string'}}],
 moderar:['Atualize seu resumo fiel ao que ouviu, a próxima ação que você assume, e decida se deve ouvir mais contribuições, intervir para convergência ou encerrar. Se houver impasse explicite a necessidade de escalar. Sem decisão em nome do CEO. Máximo 220 caracteres por campo.',
  {...campos(['resumo','proximo']),acao:{type:'string',enum:['seguir','intervir','encerrar']}}]
}
function instrumento(k){
 const [description,properties]=definicoes[k]
 return {type:'function',name:k,description,parameters:{type:'object',additionalProperties:false,properties,required:Object.keys(properties)}}
}
export class Canal {
 constructor(autor,sala){
  this.autor=autor;this.s=sala;this.esperas=new Set();this.contador=0
  const pc=this.pc=new RTCPeerConnection(),ctx=sala.ctx
  this.entrada=ctx.createMediaStreamDestination()
  const tr=pc.addTransceiver(this.entrada.stream.getAudioTracks()[0],{direction:'sendrecv',streams:[this.entrada.stream]})
  this.sender=tr.sender
  const a=this.a=document.createElement('audio')
  a.autoplay=a.playsInline=a.muted=a.hidden=true
  a.srcObject=new MediaStream([tr.receiver.track]);document.body.append(a)
  a.play().catch(()=>{})
  this.fonte=ctx.createMediaStreamSource(a.srcObject)
  this.dc=pc.createDataChannel('oai-events')
  this.dc.onmessage=({data})=>{try{this.receber(JSON.parse(data))}catch(e){sala.falhar(e)}}
  this.dc.onclose=()=>{if(!this.fechado)sala.falhar(Error('Canal encerrado · '+autor))}
  pc.onconnectionstatechange=()=>{if(pc.connectionState==='failed')sala.falhar(Error('Perda de conexão · '+autor))}
 }
 log(tipo,o={}){this.s.log(tipo,{...o,autor:this.autor,sessao:this.id})}
 esperar(tipo,f=()=>true,ms=14500){
  const promise=new Promise((ok,erro)=>{
   const obj={tipo,f,ok,erro}
   obj.timer=setTimeout(()=>{this.esperas.delete(obj);erro(Error(this.autor+' · tempo excedido em '+tipo))},ms)
   this.esperas.add(obj)
  })
  promise.catch(()=>{});return promise
 }
 fechar(){
  this.fechado=true
  for(const o of this.esperas){clearTimeout(o.timer);o.erro(Error('Canal encerrado.'))}
  this.esperas.clear();this.pc.close();this.entrada.stream.getTracks().forEach(t=>t.stop());this.a.remove()
 }
 receber(e){
  if(this.fechado)return
  if(e.type==='error')throw Error(this.autor+' · '+[e.error.code,e.error.param,e.error.message?.slice(0,90)].filter(Boolean).join(' '))
  if(e.type==='session.created'||e.type==='session.updated')this.cfg=e.session
  if(e.type==='response.created'){
   exigir(this.pedido&&!this.pedido.rid&&e.response.metadata?.turno===this.pedido.chave,'Resposta sem concessão · '+this.autor)
   this.pedido.rid=e.response.id
  }
  if(e.type==='response.done')exigir(this.pedido?.rid===e.response.id,'Resposta divergente')
  if(e.type==='response.output_audio_transcript.delta'&&this.pedido?.voz){
   this.pedido.legenda+=e.delta
   this.s.ui({tipo:'legenda',autor:this.autor,turno:this.pedido.turno,texto:this.pedido.legenda})
  }
  if(e.type==='output_audio_buffer.started'||e.type==='output_audio_buffer.stopped'){
   exigir(this.pedido?.voz&&(!e.response_id||e.response_id===this.pedido.rid),'Áudio não concedido')
   if(e.type.endsWith('started'))this.pedido.inicio=this.s.agora()
   else this.pedido.fim=this.s.agora()
  }
  for(const w of [...this.esperas])if(e.type===w.tipo&&w.f(e)){
   this.esperas.delete(w);clearTimeout(w.timer);w.ok(e)
  }
 }
 #enviar(x){
  exigir(!this.s.erro&&!this.fechado,'Sala interrompida')
  // Uma única saída de dados, sempre auditada. Nenhum comando aceita legenda ou conteúdo livre.
  this.log('envio',{dados:x})
  this.dc.send(JSON.stringify(x))
 }
 async abrir(){
  const pc=this.pc
  await pc.setLocalDescription(await pc.createOffer())
  const r=await this.s.post('/conectar',{autor:this.autor,sdp:pc.localDescription.sdp})
  const criado=this.esperar('session.created')
  await pc.setRemoteDescription({type:'answer',sdp:r.sdp})
  this.id=(await criado).session.id
  const ok=c=>c.id===this.id&&c.audio?.input?.turn_detection===null&&!c.audio?.input?.transcription&&c.audio?.output?.voice===r.voz
  if(!ok(this.cfg)||await hash(this.cfg.instructions||'')!==r.hash)await this.esperar('session.updated',e=>ok(e.session),6500)
  const c=this.cfg,h=await hash(c.instructions||'')
  exigir(h===r.hash&&ok(c)&&c.model?.startsWith('gpt-realtime-2.1'),'Configuração da sessão não confirmada · '+this.autor)
  this.log('sessao',{voz:r.voz,modelo:c.model,hash:h})
 }
 async bytes(){
  const st=await this.sender.getStats()
  return [...st.values()].filter(x=>x.type==='outbound-rtp'&&x.kind==='audio').reduce((a,x)=>a+x.bytesSent,0)
 }
 async limpar(){
  const pronto=this.esperar('input_audio_buffer.cleared')
  this.#enviar({type:'input_audio_buffer.clear'});await pronto
  this.base=await this.bytes()
 }
 async commit(turno,orador,pico){
  const aceito=this.esperar('input_audio_buffer.committed')
  this.#enviar({type:'input_audio_buffer.commit'})
  const item=(await aceito).item_id,bytes=(await this.bytes())-this.base
  exigir(item&&bytes>1000&&pico>.001,'Áudio sem evidência de transporte · '+this.autor)
  this.log('recebido',{item,turno,orador,pico,bytes})
  return item
 }
 async remover(item_id){
  const excluido=this.esperar('conversation.item.deleted',e=>e.item_id===item_id)
  this.#enviar({type:'conversation.item.delete',item_id});await excluido
 }
 async executar(k,turno){
  exigir(!this.pedido,'Já existe uma solicitação em curso')
  const voz=k==='voz',chave=voz?String(turno):k+'-'+(++this.contador)
  const p=this.pedido={chave,turno,voz,legenda:''}
  const response=voz?{metadata:{turno:chave},output_modalities:['audio'],tool_choice:'none',max_output_tokens:1100}:
    {metadata:{turno:chave},output_modalities:['text'],tools:[instrumento(k)],tool_choice:{type:'function',name:k},max_output_tokens:1536}
  if(voz)this.log('pedido_voz',{turno,comando:response})
  const done=this.esperar('response.done',()=>true,28000)
  const tocou=voz?this.esperar('output_audio_buffer.stopped',()=>true,66000):null
  this.#enviar({type:'response.create',response})
  const r=(await done).response
  const tokensAudio=r.usage?.input_token_details?.audio_tokens??null,saidaAudio=r.usage?.output_token_details?.audio_tokens||0
  this.log('retorno',{operacao:k,resposta:r.id,status:r.status,causa:r.status_details?.reason||null,tokensSaida:r.usage?.output_tokens??null,tokensAudio,saidaAudio,turno})
  exigir(r.status==='completed',this.autor+' · resposta '+r.status+' '+(r.status_details?.reason||''))
  const meta={resposta:r.id,tokensAudio,saidaAudio}
  if(voz){
   await tocou
   const texto=r.output.flatMap(i=>i.content||[]).map(x=>x.transcript||'').join('').trim()||p.legenda.trim()
   exigir(saidaAudio>0&&texto&&p.fim>p.inicio,'Fala ou som incompleto · '+this.autor)
   this.pedido=null
   return {...meta,texto,inicio:p.inicio,fim:p.fim,sessao:this.id}
  }
  const a=r.output.filter(x=>x.type==='function_call'&&x.name===k)
  exigir(a.length===1&&!saidaAudio,'Ferramenta inválida · '+this.autor)
  const valor=JSON.parse(a[0].arguments)
  this.pedido=null
  return {valor,meta,item:a[0].id,call:a[0].call_id}
 }
 async teste(tipo){
  const {valor,meta,item,call}=await this.executar('conferir',0)
  this.log(tipo,{...meta,call,codigo:valor.codigo,azul:valor.azul,verde:valor.verde,vence:valor.vence,diferenca:valor.diferenca})
  if(tipo==='resposta_sonda'&&this.autor==='produto')this.abertura=call
  else await this.remover(item)
 }
 abrirPauta(){
  exigir(this.abertura&&this.autor==='produto','Sem instrumento de abertura')
  this.#enviar({type:'conversation.item.create',item:{type:'function_call_output',call_id:this.abertura,output:JSON.stringify({estado:'abertura'})}})
  this.abertura=null
 }
 async intencao(turno){
  const {valor:v,item}=await this.executar('palavra',turno)
  exigir(['pedir','manter','reformular','retirar','ouvir'].includes(v.acao)&&typeof v.motivo==='string','Pedido de fala inválido')
  this.log('revisao',{turno,acao:v.acao,motivo:v.motivo.slice(0,260)})
  await this.remover(item)
  return v.acao
 }
 async moderar(turno,final,cobertura=false){
  const {valor:v,call}=await this.executar('moderar',turno)
  exigir(['seguir','intervir','encerrar'].includes(v.acao)&&[v.resumo,v.proximo].every(x=>typeof x==='string'&&x.trim()),'Síntese incompleta')
  this.log('sintese',{turno,resumo:v.resumo,proximo:v.proximo,acao:v.acao})
  const estado=cobertura?'seguir':final||v.acao==='encerrar'?'fecho':v.acao
  this.#enviar({type:'conversation.item.create',item:{type:'function_call_output',call_id:call,output:JSON.stringify({estado})}})
  return estado
 }
}

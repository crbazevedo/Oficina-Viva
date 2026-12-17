import {Canal,exigir,pausa,hash} from './canal.js'
const papeis=['produto','engenharia','qualidade','chief']
class Mesa {
 constructor(modo,ui){
  this.ui=ui;this.modo=modo;this.ctx=new AudioContext();this.barramento=this.ctx.createMediaStreamDestination()
  this.canais={};this.eventos=[];this.fila=[];this.n=0;this.tempoVoz=0
  this.inicio=performance.now();this.agora=()=>Math.round(performance.now()-this.inicio)
  this.relogio=this.ctx.createConstantSource();this.relogio.offset.value=0;this.relogio.connect(this.barramento);this.relogio.start()
  this.sair=()=>this.falhar(Error('Sala fechada.'))
  window.addEventListener('pagehide',this.sair)
 }
 log(tipo,o={}){
  const e={...o,ms:this.agora(),tipo}
  this.eventos.push(e);this.ui(e)
 }
 async post(url,dados){
  const gravar=url==='/gravar'
  const headers={'Content-Type':gravar?'audio/webm':'application/json','X-Oficina':'nativa'}
  if(gravar)headers['X-Registro']=this.id
  const r=await fetch(url,{method:'POST',redirect:'error',cache:'no-store',headers,body:gravar?dados:JSON.stringify({id:this.id,...dados})})
  if(r.ok&&url==='/sonda')return r.arrayBuffer()
  const x=await r.json()
  exigir(r.ok,x.erro||'Falha local em '+url)
  return x
 }
 falhar(e){
  if(this.erro||this.encerrada)return
  this.erro=e
  this.log('erro',{texto:e.message||'A sessão parou.'})
  Object.values(this.canais).forEach(c=>c.fechar())
  this.soltar?.();this.mic?.getTracks().forEach(t=>t.stop());this.fonte?.disconnect()
 }
 async microfone(on){
  if(!on){
   this.pressionado=false;this.soltar?.()
   this.mic?.getTracks().forEach(t=>t.stop())
   if(!this.emVoz)this.mic=null
   return true
  }
  if(this.finalizando||!this.discussao||this.modo!=='reuniao'||this.mic||this.pressionado||this.erro)return false
  this.pressionado=true
  try{
   const stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true},video:false})
   if(this.finalizando||!this.pressionado||!this.discussao||this.erro){stream.getTracks().forEach(t=>t.stop());return false}
   this.mic=stream;this.log('estado',{texto:'CEO na fila. Mantenha pressionado até receber a palavra.'})
   return true
  }catch{this.pressionado=false;return false}
 }
 async transmitir(autor,rito,buffer=null){
  if(this.erro)throw this.erro
  const turno=autor==='sonda'?0:++this.n
  this.log('vez',{turno,autor,rito})
  const canal=this.canais[autor]
  const outros=Object.values(this.canais).filter(c=>c!==canal)
  const src=this.fonte=canal?canal.fonte:buffer?this.ctx.createBufferSource():this.ctx.createMediaStreamSource(this.mic)
  const medidor=this.ctx.createAnalyser();medidor.fftSize=2048
  const amostra=new Float32Array(2048)
  let pico=0,tempo
  try{
   await Promise.all(outros.map(c=>c.limpar()))
   src.connect(this.barramento);src.connect(medidor)
   if(autor!=='ceo')src.connect(this.ctx.destination)
   for(const c of outros)src.connect(c.entrada)
   tempo=setInterval(()=>{medidor.getFloatTimeDomainData(amostra);for(const x of amostra)pico=Math.max(pico,Math.abs(x))},20)
   let info
   if(canal){
    info=await canal.executar('voz',turno)
    this.tempoVoz+=info.fim-info.inicio
   }else{
    const inicio=this.agora()
    if(buffer){
     src.buffer=buffer
     await new Promise(resolve=>{src.onended=resolve;src.start()})
    }else{
     this.log('estado',{texto:'CEO com a palavra. Solte para concluir.'})
     if(this.pressionado)await Promise.race([new Promise(r=>this.soltar=r),pausa(35000)])
     this.soltar=null;this.pressionado=false
    }
    info={inicio,fim:this.agora(),texto:buffer?'Desafio sonoro sorteado no Mac':'Intervenção de voz do CEO'}
   }
   await pausa(400)
   exigir(pico>.001,'Sem sinal de áudio de '+autor)
   src.disconnect()
   this.log('fala',{autor,turno,rito,pico,...info})
   await Promise.all(outros.map(async c=>{
    const item=await c.commit(turno,autor,pico)
    if(buffer)c.sonda=item
   }))
  }finally{clearInterval(tempo);src.disconnect();this.fonte=null}
 }
 async validar(){
  const todos=Object.values(this.canais)
  this.log('estado',{texto:'Controle sem estímulo. Cada sessão responde em privado.'})
  await Promise.all(todos.map(c=>c.teste('controle')))
  const wav=await this.post('/sonda',{})
  this.log('estimulo',{sha256:await hash(wav)})
  this.log('estado',{texto:'Prova às cegas. A correção chega somente por áudio.'})
  await this.transmitir('sonda','sonda',await this.ctx.decodeAudioData(wav))
  await Promise.all(todos.map(c=>c.teste('resposta_sonda')))
  const r=await this.post('/avaliar',{eventos:this.eventos})
  exigir(r.ok,'Prova inconclusiva. A discussão não foi iniciada.')
  await Promise.all(todos.map(c=>c.remover(c.sonda)))
  this.canais.produto.abrirPauta()
  this.log('estado',{texto:'Quatro respostas corretas. Abrindo a discussão nas mesmas sessões.'})
 }
 async debater(){
  const fim=performance.now()+this.minutos*60000
  const ensaio=this.modo==='prova'
  const manifestados=new Set()
  this.discussao=true
  let a='produto'
  for(let i=0;i<(ensaio?4:16);i++){
   if(this.erro)throw this.erro
   if(this.mic&&i>0){
    if(this.pressionado){a='ceo';this.emVoz=true}
    else {this.mic.getTracks().forEach(t=>t.stop());this.mic=null}
   }
   await this.transmitir(a,i?'debate':'abertura')
   if(a==='ceo'){this.mic?.getTracks().forEach(t=>t.stop());this.mic=null;this.emVoz=false}
   manifestados.add(a)
   const disponiveis=papeis.filter(k=>k!=='chief'&&k!==a)
   const ultimos=ensaio?['engenharia','qualidade'].filter(k=>!manifestados.has(k)):[]
   const final=performance.now()>fim-29000||this.tempoVoz>184000||i===(ensaio?3:15)||(ensaio&&!ultimos.length)
   this.finalizando=final
   const [mod,novos]=await Promise.all([
    this.canais.chief.moderar(this.n,final,!final&&!!((ensaio&&ultimos.length)||this.mic)),
    final?[]:Promise.all(disponiveis.map(async k=>[k,await this.canais[k].intencao(this.n)]))
   ])
   const pedidos=novos.filter(([,v])=>['pedir','manter','reformular'].includes(v)).map(([k])=>k)
   this.fila=[...new Set([...this.fila.filter(k=>pedidos.includes(k)),...pedidos])]
   this.log('fila',{fila:[...this.fila]})
   if(final||mod==='fecho')break
   if(ensaio){
    // Cobertura explícita do microfone de cada papel no ensaio técnico.
    a=this.fila.find(k=>ultimos.includes(k))||ultimos[0]
   }else if(mod==='intervir'&&a!=='chief')a='chief'
   else if(this.fila.length)a=this.fila[0]
   else if(this.mic&&this.pressionado)a='produto'
   else{await this.canais.chief.moderar(this.n,true);break}
   this.fila=this.fila.filter(k=>k!==a)
  }
  this.discussao=false;await this.microfone(false)
  this.log('fila',{fila:[]})
  await this.transmitir('chief','fecho')
 }
 async rodar(){
  const blocos=[]
  let rec
  try{
   await this.ctx.resume()
   const {id,minutos}=await this.post('/iniciar',{modo:this.modo})
   this.id=id;this.minutos=minutos
   if(this.erro)throw this.erro
   rec=new MediaRecorder(this.barramento.stream,{mimeType:'audio/webm;codecs=opus',audioBitsPerSecond:96000})
   rec.ondataavailable=e=>{if(e.data.size)blocos.push(e.data)}
   rec.start(500);this.inicio=performance.now()
   document.dispatchEvent(new CustomEvent('oficina:gravacao',{detail:{tipo:'inicio',id}}))
   this.log('inicio',{modo:this.modo})
   this.log('estado',{texto:'Abrindo quatro sessões de voz independentes…'})
   for(const k of papeis)this.canais[k]=new Canal(k,this)
   for(let i=0;i<4;i+=2)await Promise.all(papeis.slice(i,i+2).map(a=>this.canais[a].abrir()))
   await this.validar()
   await this.debater()
   if(this.erro)throw this.erro
   this.log('encerramento',{ok:true})
  }catch(e){this.falhar(e)}
  finally{
   this.encerrada=true;this.discussao=false
   window.removeEventListener('pagehide',this.sair)
   Object.values(this.canais).forEach(c=>c.fechar())
   this.mic?.getTracks().forEach(t=>t.stop())
   try{
    if(rec?.state==='recording')await new Promise(resolve=>{rec.onstop=resolve
      document.dispatchEvent(new CustomEvent('oficina:gravacao',{detail:{tipo:'fim',id:this.id}}))
      rec.stop()})
    if(this.id){
     if(blocos.length)await this.post('/gravar',new Blob(blocos))
     const r=await this.post('/finalizar',{eventos:this.eventos})
     this.ui({tipo:'resultado',ms:this.agora(),...r})
    }
   }catch(e){this.ui({tipo:'erro',texto:'Falha ao arquivar o registro. '+e.message})}
   this.relogio.stop();await this.ctx.close()
   this.ui({tipo:'fim',ms:this.agora(),id:this.id})
  }
 }
}
export function iniciar(modo,ui){
 const m=new Mesa(modo,ui)
 m.rodar()
 return {parar:()=>m.falhar(Error('Interrompido pelo operador.')),microfone:on=>m.microfone(on)}
}

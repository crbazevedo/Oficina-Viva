import {acompanharVoz,caudaSilenciosa} from './escuta.js'
import {Impressoes} from './impressoes.js'
import {deliberar} from './conselho.js'
import {Canal,exigir,pausa,hash} from './canal.js'
// Só para o palco. O centro reflete a energia das amostras mais recentes.
function emitirNivel(amostra){
 const barras=Array(35).fill(0)
 if(amostra){
  let fim=amostra.length
  for(let i=0;i<=17;i++){
   const ini=Math.floor(amostra.length*(17-i)/18)
   let soma=0
   for(let j=ini;j<fim;j++)soma+=amostra[j]*amostra[j]
   const rms=Math.sqrt(soma/(fim-ini))
   const nivel=Math.min(1,Math.log10(1+32*Math.max(0,rms-.002)))
   barras[17-i]=barras[17+i]=nivel*(1-.82*(i/17)**2)
   fim=ini
  }
 }
 document.dispatchEvent(new CustomEvent('oficina:nivel',{detail:barras}))
}
const papeis=['produto','engenharia','qualidade','chief']
export function motivoDescarte(x,m,autor,rito){
 const fecho=x.rito==='fecho'&&rito==='fecho'&&autor==='chief'
 if(m.erro||m.pressionado||m.mic||m.finalizando&&!fecho)return 'interrupcao'
 if(x.base!==m.n||x.turno!==m.n+1||x.versao!==m.versao)return 'versao'
 if(x.autor!==autor||x.rito!==rito||!['consulta','revisao','debate','correcao','pergunta','explicacao','confirmacao','fecho'].includes(rito))return 'vez'
 const f=m.eventos.findLast(e=>e.tipo==='fala')
 if(!f||f.turno!==x.base||f.resposta!==x.origem||f.segmentos)return 'revisao'
 if(m.eventos.some(e=>e.turno===x.base&&(
   (e.tipo==='aviso_chief'||e.tipo==='nudge')&&e.etapa==='recebido'&&e.ms>x.pedidoMs||
   e.tipo==='juizo_chief'&&e.aplicado&&e.acao==='reconsultar')))return 'aviso'
 if(fecho){
  const eventos=m.eventos.filter(e=>e.turno===m.n)
  const votos=eventos.filter(e=>e.tipo==='voto')
  const consulta=eventos.findLast(e=>e.tipo==='consulta')
  const cotejo=eventos.findLast(e=>e.tipo==='contraste'&&e.fase==='votos')
  if(!m.finalizando||f.autor!=='chief'||f.rito!=='consulta'||x.pergunta!==f.texto||
     consulta?.estado!=='consenso'||consulta.pergunta!==x.pergunta||x.acao!=='encerrar'||
     m.fila.length||m.impressoes?.bloquear(m.n)||votos.length!==3||!x.cotejo||!cotejo?.previa||
     cotejo.resultado.estado!=='alinhado'||cotejo.resultado.recibo!==x.cotejo||
     !['produto','engenharia','qualidade'].every((a,i)=>{
       const v=votos.find(v=>v.autor===a),antes=x.apoios?.[i]
       return v?.valido&&v.recebido&&v.voto==='concordo'&&!v.material&&!v.mao&&antes?.autor===a&&
         antes.voto===v.voto&&antes.motivo===v.motivo&&v.ms<=consulta.ms
     }))return 'consenso'
 }else if(x.autor==='chief'){
  if(rito!=='consulta'||m.fila.length||f.rito==='consulta')return 'pendencia'
 }else if(rito==='fecho')return 'vez'
 else if(['explicacao','confirmacao'].includes(rito)){
  const d=m.parAberto,explica=rito==='explicacao'
  if(!d||d.estado!=='aberta'||x.acao!=='esclarecer'||d.origem+(explica?1:2)!==m.n||
     (explica?d.para:d.autor)!==autor||(explica?d.autor:d.para)!==f.autor||
     x.para!==f.autor||f.rito!==(explica?'pergunta':'explicacao'))return 'interlocutor'
 }else{
  const r=m.eventos.findLast(e=>e.tipo==='revisao'&&e.autor===autor&&e.turno===x.base)
  if(!r||r.inconclusiva||r.acao!==x.acao||r.para!==x.para||!r.conteudo)return 'intencao'
 }
 if(x.erro||!x.pronta||!x.rid)return 'indisponivel'
 return ''
}
class Mesa {
 constructor(modo,ui){
  this.analises=[];this.ui=ui;this.modo=modo;this.ctx=new AudioContext();this.barramento=this.ctx.createMediaStreamDestination()
  this.fluxo=modo==='reuniao';this.canais={};this.eventos=[];this.fila=[];this.n=0;this.tempoVoz=0
  this.inicio=performance.now();this.agora=()=>Math.round(performance.now()-this.inicio)
  this.relogio=this.ctx.createConstantSource();this.relogio.offset.value=0;this.relogio.connect(this.barramento);this.relogio.start()
  this.sair=()=>this.falhar(Error('Sala fechada.'))
  window.addEventListener('pagehide',this.sair)
 }
 log(tipo,o={}){
  const e={...o,ms:this.agora(),tipo}
  this.eventos.push(e);document.dispatchEvent(new CustomEvent('oficina:evento',{detail:e}));this.ui(e)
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
  const x=this.reservaVoz
  if(x)x.canal.descartarVoz(x,'interrupcao')
  try{
   const stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true},video:false})
   if(this.finalizando||!this.pressionado||!this.discussao||this.erro){stream.getTracks().forEach(t=>t.stop());return false}
   this.mic=stream;this.log('estado',{texto:'CEO na fila. Mantenha pressionado até receber a palavra.'})
   return true
  }catch{this.pressionado=false;return false}
 }
 async transmitir(autor,rito,buffer=null){
  if(this.erro)throw this.erro
  let reserva=this.reservaVoz
  if(reserva){
   const motivo=motivoDescarte(reserva,this,autor,rito)
   this.reservaVoz=null
   if(motivo){reserva.canal.descartarVoz(reserva,motivo);reserva=null}
  }
  const drenar=this.canais[autor]?.desaguando
  if(drenar)await Promise.race([drenar,pausa(4500).then(()=>{throw Error('Faixa anterior em uso')})])
  const turno=autor==='sonda'?0:++this.n
  this.impressoes?.iniciar(turno,autor,rito)
  const vinculo=this.vinculo;this.vinculo=null;this.log('vez',{turno,autor,rito,...vinculo})
  const canal=this.canais[autor]
  const outros=Object.values(this.canais).filter(c=>c!==canal)
  let src=this.fonte=reserva?reserva.no:canal?canal.fonte:buffer?this.ctx.createBufferSource():this.ctx.createMediaStreamSource(this.mic)
  const medidor=this.ctx.createAnalyser();medidor.fftSize=2048
  const amostra=new Float32Array(2048)
  const comum=this.ctx.createGain()
  let pico=0,tempo,processo
  try{
   const limpeza=Promise.all(outros.map(c=>c.limpar()))
   const sobrepor=this.continua&&canal&&turno>1
   if(!sobrepor)await limpeza
   else limpeza.catch(e=>this.falhar(e))
   // Uma única saída lógica para gravação, reprodução e todos os ouvintes.
   // Exclui o retorno de microfone do próprio orador.
   src.connect(comum);comum.connect(this.barramento);comum.connect(medidor)
   if(autor!=='ceo')comum.connect(this.ctx.destination)
   for(const c of outros)comum.connect(c.entrada)
   if(this.modo==='reuniao'){
    this.log('barramento',{turno,orador:autor,ouvintes:outros.map(c=>c.autor)})
    if(canal&&!['fecho','impasse'].includes(rito))processo=acompanharVoz(this,canal,outros,turno,rito,()=>pico)
   }
   let leituras=0,ultimoSom,cauda
   const medir=()=>{
    medidor.getFloatTimeDomainData(amostra)
    let nivel=0
    for(const x of amostra)nivel=Math.max(nivel,Math.abs(x))
    pico=Math.max(nivel,pico)
    if(nivel>.004)ultimoSom=this.agora()
   }
   tempo=setInterval(()=>{
    medir()
    const agora=this.agora()
    if(canal&&!cauda)this.impressoes?.cortar(canal,ultimoSom,comum)
    if(!cauda&&processo?.prontoParaCauda()&&
       caudaSilenciosa(canal.reproducao||canal.pedido,agora,ultimoSom)){
     cauda={inicio:agora,ultimoSom,recibos:new Map()}
     for(const c of outros){
      const tarefa=c.commit(turno,autor,pico,'cauda')
      tarefa.catch(e=>this.falhar(e))
      cauda.recibos.set(c,tarefa)
     }
    }
    if(++leituras%4===0)emitirNivel(amostra)
   },20)
   let info
   if(canal){
    const examinar=!!this.versao&&autor!=='chief'&&['abertura','debate','informe','correcao','revisao'].includes(rito)
    info=await canal.executar('voz',turno,{examinar,vigiar:this.consenso&&autor==='chief'&&rito==='consulta',reserva,
     trocarFonte:()=>{src.disconnect();src=this.fonte=canal.fonte;src.connect(comum)}})
    await limpeza
    this.tempoVoz+=(info.segmentos||[info]).reduce((t,f)=>t+f.fim-f.inicio,0)
   }else{
    const inicio=this.agora()
    if(buffer){
     src.buffer=buffer
     await new Promise(resolve=>{src.onended=resolve;src.start()})
    }else{
     this.log('estado',{texto:'CEO com a palavra. Solte para concluir.'})
     const voz={voz:true,inicio}
     if(this.modo==='reuniao')processo=acompanharVoz(this,{autor,pedido:voz},outros,turno,rito,()=>pico)
     if(this.pressionado)await Promise.race([new Promise(r=>this.soltar=r),pausa(35000)])
     voz.fim=this.agora()
     this.soltar=null;this.pressionado=false
    }
    info={inicio,fim:this.agora(),texto:buffer?'Desafio sonoro sorteado no Mac':'Intervenção de voz do CEO'}
   }
   processo?.parar()
   this.falaConcluida={turno,texto:info.texto}
   // A avaliação de passagem começa antes de esperar ferramentas ou o áudio final.
   if(processo)this.antecipar?.({turno,autor,rito,...info})
   if(processo){
    const prazo=setTimeout(()=>{for(const c of outros)c.interromperEscuta(turno)},650)
    processo.concluir().catch(()=>{}).finally(()=>clearTimeout(prazo))
   }
   if(cauda){medir();await pausa(15);medir()}
   else await pausa(this.continua&&canal?40:330)
   const retomou=cauda&&ultimoSom!==cauda.ultimoSom
   if(retomou)await pausa(Math.max(70,190-(this.agora()-cauda.inicio)))
   const canais=processo?.canais()||{}
   this.prontos={}
   // O último commit de cada canal deve vir depois do seu próprio fragmento.
   // Cada ouvinte inicia a próxima reflexão assim que o seu canal fica livre.
   if(!this.fluxo)await processo?.concluir()
   exigir(pico>.001,'Sem sinal de áudio de '+autor)
   src.disconnect()
   this.log('fala',{autor,turno,rito,pico,...info,...(vinculo?{alvo:vinculo.alvo}:{} )})
   for(const c of outros){
    const pronto=Promise.resolve(canais[c.autor]).then(async()=>{
     await c.fundo
     if(cauda){
      const parcial=await cauda.recibos.get(c)
      if(!retomou){
       c.log('recebido',{...parcial,cauda:{inicio:cauda.inicio,ultimoSom}})
       return
      }
      c.log('fragmento',parcial)
     }
     const item=await c.commit(turno,autor,pico)
     if(buffer)c.sonda=item
    })
    pronto.catch(()=>{})
    this.prontos[c.autor]=pronto
   }
   if(!this.fluxo||['fecho','impasse','pergunta','confirmacao','explicacao'].includes(rito))
    await Promise.all(Object.values(this.prontos))
  }finally{processo?.parar();clearInterval(tempo);src.disconnect();comum.disconnect();this.fonte=null;emitirNivel()}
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
   this.geracoes=0
   if(this.modo==='reuniao'&&this.ctx.audioWorklet){
    try{await this.ctx.audioWorklet.addModule('/reserva-audio.js');this.privada=true}
    catch{this.ui({tipo:'estado',texto:'Reprodução direta disponível'})}
   }
   const {id,versao,minutos,portaVoz,objetivo,limiteAvaliacoes,origens,cartao}=await this.post('/iniciar',{modo:this.modo})
   if(cartao)this.ui({tipo:'cartao',cartao})
   this.agil=this.modo==='reuniao'&&!!versao;this.continua=this.agil;this.consenso=!!versao;this.condicoes=!!versao;this.versao=versao;this.origens=origens;this.id=id;this.minutos=minutos;this.limiteAvaliacoes=limiteAvaliacoes
   if(this.erro)throw this.erro
   if(this.agil)this.impressoes=new Impressoes(this)
   rec=new MediaRecorder(this.barramento.stream,{mimeType:'audio/webm;codecs=opus',audioBitsPerSecond:96000})
   rec.ondataavailable=e=>{if(e.data.size)blocos.push(e.data)}
   rec.start(500);this.inicio=performance.now()
   document.dispatchEvent(new CustomEvent('oficina:gravacao',{detail:{tipo:'inicio',id}}))
   this.log('inicio',{modo:this.modo,...(this.modo==='reuniao'?{protocolo:versao?12:9,...(this.condicoes?{condicoes:true,cotejo:true,continua:true,impressoes:true,...(this.privada?{privada:true}:{})}:{})}:{})})
   this.log('estado',{texto:'Abrindo quatro sessões de voz independentes…'})
   for(const k of papeis)this.canais[k]=new Canal(k,this)
   for(let i=0;i<4;i+=2)await Promise.all(papeis.slice(i,i+2).map(a=>this.canais[a].abrir()))
   if(this.modo==='prova'){await this.validar();await this.debater()}
   else await deliberar(this,portaVoz,objetivo)
   if(this.erro)throw this.erro
   await Promise.all(this.analises)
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

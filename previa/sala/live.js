import {acompanharVoz,caudaSilenciosa} from './escuta.js'
import {Impressoes} from './impressoes.js'
import {deliberar} from './conselho.js'
import {isolar,isolada,ativos,exigirAtivo,aguardarAtivos} from './continuidade.js'
import {observar,diagnostico} from './captura.js'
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
 if(m.causal){
  // O mesmo destinatário deve sustentar o MESMO ponto após ouvir o fim.
  // Outra formulação, outra amostra ou retirada exige gerar nova voz.
  if(rito!=='debate'||!x.fragmento||!x.leitura||!x.ponto||!f.autor||f.autor!==x.para)return 'base'
  const deste=e=>e.autor===autor&&e.turno===x.base
  const trecho=m.eventos.findLast(e=>deste(e)&&e.tipo==='fragmento')
  const leitura=m.eventos.findLast(e=>deste(e)&&e.tipo==='ferramenta'&&e.operacao==='acompanhar')
  const recebeu=m.eventos.findLast(e=>deste(e)&&e.tipo==='recebido')
  const r=m.eventos.findLast(e=>deste(e)&&e.tipo==='revisao')
  if(trecho?.item!==x.fragmento||leitura?.call!==x.leitura||leitura?.valor?.intencao!==x.acao||
     leitura?.valor?.ponto?.trim().slice(0,180)!==x.ponto||!recebeu||recebeu.ms<f.fim||
     !r||r.ms<f.fim||r.conteudo!==x.ponto||r.inconclusiva)return 'reavaliacao'
  const d=m.eventos.findLast(e=>deste(e)&&['pressao','decisao'].includes(e.tipo))
  if(!d||d.ms<f.fim||d.resultado?.acao!==x.acao||d.resultado.origem!=='decisions'||
     d.resultado.abstencao||!d.resultado.recibo)return 'decisao'
 }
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
// Blocos sequenciais da MESMA gravação. Não retentar uma gravação cujo
// recebimento ficou incerto. Reter os bytes na aba até o recibo local.
export function capturar(m,rec){
 const blocos=[]
 let fila=Promise.resolve(),falha,parou,escritaFalhou=false
 const fim=new Promise(ok=>parou=ok)
 let selada=false,paradaPedida=false,link
 const resgatar=()=>{
  if(m.gemini.simulado||!blocos.length)return
  if(!link){
   link=document.createElement('a')
   link.download='oficina-parcial.webm'
   link.textContent='Salvar áudio parcial desta aba'
   link.style.cssText='position:fixed;top:10px;right:10px;z-index:9999;color:white;background:#522;padding:12px'
   document.body.append(link)
  }
  if(link.href)URL.revokeObjectURL(link.href)
  link.href=URL.createObjectURL(new Blob(blocos,{type:rec.mimeType}))
 }
 const interromper=()=>{
  if(falha)return
  falha=Error('Gravação local incompleta. Preserve esta aba.')
  m.falhar(falha)
 }
 rec.onstop=()=>{selada=true;parou();if(!paradaPedida)interromper()}
 rec.onerror=interromper
 rec.ondataavailable=e=>{
  if(!e.data.size)return
  blocos.push(e.data)
  if(selada){resgatar();interromper();return}
  // Registrar o callback de captura antes que a fila passe a outro turno.
  // Um erro do encoder não invalida blocos entregues. Escrita incerta não se repete.
  const captura={turno:m.n,ms:m.agora?.(),tempoBlob:Number.isFinite(e.timecode)?e.timecode:null,
   ctxMs:m.ctx?Math.round(m.ctx.currentTime*1000):null}
  if(m.gemini.gravarBloco)fila=fila.then(()=>{
   if(!escritaFalhou)return m.gemini.gravarBloco(e.data,captura)
  }).catch(()=>{escritaFalhou=true;interromper()})
 }
 rec.start(500)
 return async()=>{
  let timer
  try{
   // Inativo antes de stop significa que a parada não foi solicitada aqui,
   // mesmo que o callback onstop ainda esteja na fila do navegador.
   if(rec.state!=='inactive'){paradaPedida=true;rec.stop()}
   await Promise.race([fim,new Promise(ok=>{timer=setTimeout(()=>{selada=true;interromper();ok()},3000)})])
   clearTimeout(timer)
   await fila
   exigir(blocos.length,'Sem mídia local.')
   if(falha)throw falha
   if(!m.gemini.gravarBloco)await m.post('/gravar',new Blob(blocos,{type:rec.mimeType}))
  }catch(e){
   selada=true;resgatar()
   await fila
   throw e
  }finally{clearTimeout(timer)}
 }
}
export class Mesa {
 constructor(modo,ui,gemini){
  exigir(typeof gemini?.simulado==='boolean','Identifique o transporte')
  gemini.associar?.(this)
  this.gemini=gemini;this.ausentes=new Set();this.diagnostico=diagnostico(gemini.diagnostico?.())
  this.analises=[];this.ui=ui;this.modo=modo;this.ctx=new AudioContext();this.barramento=this.ctx.createMediaStreamDestination()
  this.fluxo=modo==='reuniao';this.canais={};this.eventos=[];this.fila=[];this.n=0;this.tempoVoz=0
  this.inicio=performance.now();this.agora=()=>Math.round(performance.now()-this.inicio)
  this.relogio=this.ctx.createConstantSource();this.relogio.offset.value=0;this.relogio.connect(this.barramento);this.relogio.start()
  this.sair=()=>this.falhar(Error('Sala fechada.'))
  window.addEventListener('pagehide',this.sair)
 }
 isolar(autor,codigo,ramo){isolar(this,autor,codigo,ramo)}
 log(tipo,o={}){
  if(this.ausentes.has(o.autor)&&['fala','voto','revisao','impressao','decisao','recebido','reflexao','sintese','paralela','escuta','vez','parcial'].includes(tipo))return
  const e={...o,idEvento:this.eventos.length+1,sala:this.id,ms:this.agora(),tipo,simulado:this.gemini.simulado}
  this.eventos.push(e)
  if(!this.diarioFalhou&&this.id){
   try{this.gemini.registrar?.(e)}
   catch{this.diarioFalhou=true;queueMicrotask(()=>this.falhar(Error('Diário local indisponível')))}
  }
  document.dispatchEvent(new CustomEvent('oficina:evento',{detail:e}));this.ui(e)
 }
 async post(url,dados){
  return this.gemini.post(url,dados)
 }
 falhar(e){
  if(this.erro||this.encerrada||isolada(this,e))return
  this.erro=e
  this.acordarPergunta?.()
  // Invalidar também uma abertura assíncrona. O evento de UI pode soltar de novo.
  this.pedidoMic=null;this.pressionado=false
  const mic=this.mic
  this.mic=null
  this.soltar?.();mic?.getTracks().forEach(t=>t.stop())
  this.log('erro',{texto:e.message||'A sessão parou.'})
  this.fecharCanais()
  this.fonte?.disconnect()
 }
 fecharCanais(){
  for(const c of Object.values(this.canais)){
   try{c.fechar()}catch{
    this.log('falha_fechamento',{autor:c.autor,turno:this.n})
    this.erro??=Error('Fechamento local incompleto')
   }
  }
 }
 async microfone(on,motivo='controle'){
  if(!this.encerrada&&this.id&&(on||this.pressionado||this.pedidoMic))this.log('gesto',{turno:this.n,acao:on?'pressionar':'soltar',motivo})
  if(!on){
   this.pedidoMic=null;this.pressionado=false;this.soltar?.()
   this.mic?.getTracks().forEach(t=>t.stop())
   if(!this.emVoz)this.mic=null
   return true
  }
  if(this.encerrada||this.finalizando||!this.discussao||this.modo!=='reuniao'||this.mic||this.pressionado||this.erro)return false
  const pedido=this.pedidoMic={}
  this.pressionado=true
  const x=this.reservaVoz
  if(x)x.canal.descartarVoz(x,'interrupcao')
  try{
   // Só o gesto de segurar o microfone solicita a fonte do hospedeiro.
   const stream=await this.gemini.abrirMic()
   if(this.pedidoMic!==pedido||this.finalizando||!this.pressionado||!this.discussao||this.erro){stream.getTracks().forEach(t=>t.stop());return false}
   this.mic=stream
   this.esperaVoz?.abort()
   this.cederAAlex()
   // A retirada pode ter agendado isolamento. Um erro do diário ou do
   // transporte compartilhado invalida o gesto, a perda só do orador não.
   await Promise.resolve()
   const valido=()=>!this.erro&&!this.diarioFalhou&&!this.encerrada&&this.pressionado&&this.pedidoMic===pedido
   if(!valido())return false
   this.acordarPergunta?.()
   this.log('estado',{texto:'CEO na fila. Mantenha pressionado até receber a palavra.'})
   return valido()
  }catch{
   if(this.pedidoMic===pedido){
    this.pressionado=false;this.pedidoMic=null
    this.mic?.getTracks().forEach(t=>t.stop());this.mic=null
   }
   return false
  }
 }
 async pedirEsclarecimento(motivo){
  const texto=motivo==='abertura'?'Alex, a palavra é sua. Segure o botão para falar.':
   motivo==='sem_sinal'?'Sem áudio. Verifique o microfone e repita a pergunta.':
   motivo==='indisponivel'?'Canal indisponível. Segure o botão e repita a pergunta para outra pessoa.':
   motivo==='destino'?'Segure o botão e diga um nome ou todos.':motivo==='repetir'?'Segure o botão e repita a pergunta. Pode dirigir a alguém ou ao grupo.':'Quem deve responder? Segure o botão, diga o nome e repita a pergunta.'
  this.log('estado',{texto})
  if(!this.erro&&!this.encerrada&&this.discussao&&!(this.mic&&this.pressionado)){
   await new Promise(ok=>{
    const fim=()=>{clearTimeout(timer);this.acordarPergunta=null;ok()}
    const timer=setTimeout(()=>{this.semEsclarecimento=true;fim()},Math.max(0,this.prazoPerguntas-this.agora()))
    this.acordarPergunta=fim
   })
  }
  if(this.erro)throw this.erro
 }
 cederAAlex(){
  const canal=this.canais[this.oradorGemini],p=canal?.pedido
  // Um corte humano local não depende da legenda nem da revisão do orador.
  // O prefixo reproduzido fica só no áudio, sem atribuir texto incompleto.
  const direto=this.gemini.simulado===false&&canal?.ponte&&!p?.privada
  if(direto&&this.mic&&this.pressionado&&this.discussao&&!this.finalizando&&p?.voz&&p.inicio==null&&p.fim==null)
   return canal.ponte.suspenderAntesDoSom?.('prioridade_ceo')??false
  if(!this.mic||!this.pressionado||this.finalizando||!this.discussao||!p?.voz||
     !direto&&(!p.estavel||p.aviso)||p.inicio==null||p.fim!=null||p.corte||p.privada&&!p.reserva?.confirmada)return false
  const instante=this.agora()
  // Prefixo ainda curto demais para confirmar um turno e fazer commit.
  // Ceder também se o microfone abriu logo após agendar o primeiro nó.
  if(direto&&instante-p.inicio<120)return canal.ponte.suspenderAntesDoSom?.('prioridade_ceo')??false
  p.corte={pedido:'ceo_'+this.n,instante,...(direto?{humano:true}:{}),...(p.privada?{local:p.reserva.id}:{})}
  if(this.saida)this.saida.gain.value=0
  canal.pararSaida(p)
  this.log('intervencao_ceo',{turno:this.n,autor:canal.autor,instante})
  return true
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
  exigirAtivo(this,autor)
  // O microfone pode ter aberto durante preparar ou a drenagem anterior,
  // antes de termos registrado o AbortController desta espera.
  if(autor!=='ceo'&&this.modo==='reuniao'&&this.discussao&&this.mic&&this.pressionado){
   reserva?.canal.descartarVoz(reserva,'interrupcao')
   this.log('voz_suspensa',{autor,turno:this.n,motivo:'prioridade_ceo'})
   throw Object.assign(Error('Vez do CEO'),{vozSuspensa:autor,motivo:'prioridade_ceo'})
  }
  const ponte=this.canais[autor]?.ponte
  if(!reserva&&ponte?.principal?.descartando){
   const guarda=this.esperaVoz=new AbortController()
   try{await ponte.aguardarDescarte(ponte.principal,guarda.signal)}
   finally{if(this.esperaVoz===guarda)this.esperaVoz=null}
   if(this.erro)throw this.erro
   exigirAtivo(this,autor)
   if(guarda.signal.aborted||ponte.principal.descartando||ponte.fechada){
    const motivo=guarda.signal.aborted?'prioridade_ceo':'superado'
    this.log('voz_suspensa',{autor,turno:this.n,motivo})
    throw Object.assign(Error('Concessão cancelada'),{vozSuspensa:autor,motivo})
   }
  }
  const turno=autor==='sonda'?0:++this.n
  this.impressoes?.iniciar(turno,autor,rito)
  const vinculo=this.vinculo;this.vinculo=null;this.log('vez',{turno,autor,rito,...vinculo})
  const canal=this.canais[autor]
  const outros=ativos(this).filter(c=>c!==canal)
  // Não rotular a espera pelo primeiro PCM como uma fala para os ouvintes.
  // A voz do CEO e a reserva já renderizada entram diretamente.
  this.aguardaPCM=!!(canal?.ponte&&!reserva)
  this.oradorGemini=autor
  let src=this.fonte=reserva?reserva.no:canal?canal.fonte:buffer?this.ctx.createBufferSource():this.ctx.createMediaStreamSource(this.mic)
  const medidor=this.ctx.createAnalyser();medidor.fftSize=2048
  const amostra=new Float32Array(2048)
  const comum=this.saida=this.ctx.createGain()
  let pico=0,tempo,processo,terminar,anotada=false
  try{
   const limpeza=Promise.all(outros.map(c=>c.limpar()))
   const sobrepor=this.continua&&canal&&turno>1
   if(!sobrepor)await limpeza
   else limpeza.catch(e=>this.falhar(e))
   exigirAtivo(this,autor)
   // Uma única saída lógica para gravação, reprodução e todos os ouvintes.
   // Exclui o retorno de microfone do próprio orador.
   if(autor==='ceo'&&this.gemini.ganho?.()>0){
    const ajuste=this.ctx.createGain(),limite=this.ctx.createWaveShaper()
    ajuste.gain.value=10**(this.gemini.ganho()/20)
    // Curva sem latência adicional, com compressão suave dos picos.
    limite.curve=Float32Array.from({length:4097},(_,i)=>Math.tanh(i/2048-1))
    src.connect(ajuste);ajuste.connect(limite);limite.connect(comum)
    this.log('ganho',{turno,db:this.gemini.ganho()})
   }else src.connect(comum)
   terminar=observar(this,comum,autor,turno)
   comum.connect(this.barramento);comum.connect(medidor)
   if(autor!=='ceo')comum.connect(this.ctx.destination)
   for(const c of outros)if(!c.isolado)comum.connect(c.entrada)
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
    if(canal&&!cauda&&!this.cederAAlex())this.impressoes?.cortar(canal,ultimoSom,comum)
    if(!cauda&&processo?.prontoParaCauda()&&
       caudaSilenciosa(canal.reproducao||canal.pedido,agora,ultimoSom)){
     cauda={inicio:agora,ultimoSom,recibos:new Map()}
     for(const c of outros){
      if(c.isolado)continue
      const tarefa=c.commit(turno,autor,pico,'cauda')
      tarefa.catch(e=>this.falhar(e))
      cauda.recibos.set(c,tarefa)
     }
    }
    if(++leituras%4===0){
     emitirNivel(amostra)
     if(autor==='ceo')this.ui({tipo:'nivel_ceo',pico:amostra.reduce((a,x)=>Math.max(a,Math.abs(x)),0)})
    }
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
     if(this.pressionado)await new Promise(ok=>{
      const timer=setTimeout(()=>{this.log('gesto',{turno,acao:'limite'});this.microfone(false,'limite')},35000)
      this.soltar=()=>{clearTimeout(timer);ok()}
     })
     voz.fim=this.agora()
     medir()
     this.log('fim_captura',{autor,turno,inicio,fim:voz.fim,pico,confirmacaoRemota:false})
     if(this.modo!=='reuniao'&&pico>.001){
      this.log('fala',{autor,turno,rito,pico,inicio,fim:voz.fim,texto:'Intervenção de voz do CEO'})
      anotada=true
     }
     this.soltar=null;this.pressionado=false
    }
    info={inicio,fim:this.agora(),texto:buffer?'Desafio sonoro sorteado no Mac':'Intervenção de voz do CEO'}
   }
   processo?.parar()
   this.falaConcluida={turno,texto:info.texto}
   // A avaliação de passagem começa antes de esperar ferramentas ou o áudio final.
   // Após o CEO, só ceder a vez após ouvir a resposta de endereçamento.
   // A escuta concorrente e as mãos continuam ativas nesse intervalo.
   if(processo&&(autor!=='ceo'||this.gemini.simulado))this.antecipar?.({turno,autor,rito,...info})
   if(processo){
    const prazo=setTimeout(()=>{for(const c of outros)if(!c.isolado)c.interromperEscuta(turno)},650)
    processo.concluir().catch(e=>{if(!isolada(this,e))this.falhar(e)}).finally(()=>clearTimeout(prazo))
   }
   if(cauda){medir();await pausa(15);medir()}
   else if(autor==='ceo'&&!buffer&&this.modo==='reuniao'){
    const avancou=await this.intervencao.drenar()
    this.log('captura_drenada',{turno,avancou})
    if(this.erro)throw this.erro
    if(pico<=.001||!this.intervencao.blocos.some(b=>b.some(v=>Math.abs(v)>32))){
     this.log('vez_cancelada',{autor,turno,motivo:'sem_sinal'})
     return 'sem_sinal'
    }
    this.log('fala',{autor,turno,rito,pico,...info})
    anotada=true
   }else await pausa(this.continua&&canal?40:330)
   const retomou=cauda&&ultimoSom!==cauda.ultimoSom
   if(retomou)await pausa(Math.max(70,190-(this.agora()-cauda.inicio)))
   const canais=processo?.canais()||{}
   this.prontos={}
   // O último commit de cada canal deve vir depois do seu próprio fragmento.
   // Cada ouvinte inicia a próxima reflexão assim que o seu canal fica livre.
   if(!this.fluxo)await processo?.concluir()
   exigir(pico>.001,autor==='ceo'?'Microfone sem sinal. Fala de Alex não confirmada.':'Sem sinal de áudio de '+autor)
   src.disconnect()
   exigirAtivo(this,autor)
   if(autor==='ceo'&&anotada){
    const disponiveis=ativos(this).map(c=>c.autor)
    this.log('entrega_ceo',{turno,disponiveis,confirmacaoRemota:false})
    if(!disponiveis.length)this.log('pergunta_pendente',{turno,motivo:'sem_canais'})
   }
   if(!anotada)this.log('fala',{autor,turno,rito,pico,...info,...(vinculo?{alvo:vinculo.alvo}:{} )})
   for(const c of outros){
    if(c.isolado)continue
    const pronto=Promise.resolve(canais[c.autor]).then(async()=>{
     await c.fundo
     if(c.isolado)return
     if(cauda){
      const parcial=await cauda.recibos.get(c)
      if(!retomou){
       c.log('recebido',{...parcial,cauda:{inicio:cauda.inicio,ultimoSom}})
       return
      }
      c.log('fragmento',parcial)
     }
     try{
      const item=await c.commit(turno,autor,pico)
      if(buffer)c.sonda=item
     }catch(e){
      if(c.isolado)return
      if(c.ponte&&this.modo==='reuniao'&&['Trecho ainda indisponível','Áudio insuficiente · '+c.autor].includes(e.message)){
       this.isolar(c.autor,'pcm_local_insuficiente');return
      }
      throw e
     }
    })
    pronto.catch(e=>{if(!isolada(this,e))this.falhar(e)})
    this.prontos[c.autor]=pronto
   }
   if(!this.fluxo||['fecho','impasse','pergunta','confirmacao','explicacao'].includes(rito))
    await aguardarAtivos(this)
  }finally{
   terminar?.()
   const medicao=this.diagnostico?.resumo(turno)
   if(medicao)this.log('diagnostico',medicao)
   this.saida=null;this.oradorGemini=null;this.aguardaPCM=false;processo?.parar();clearInterval(tempo);src.disconnect();comum.disconnect();this.fonte=null;emitirNivel()}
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
  let finalizarAudio,rec,audioParado=false
  try{
   await this.ctx.resume()
   this.geracoes=0
   if(this.modo==='reuniao'&&this.gemini.privada&&this.ctx.audioWorklet){
    try{await this.ctx.audioWorklet.addModule('/reserva-audio.js');this.privada=this.gemini.privada}
    catch{this.ui({tipo:'estado',texto:'Reprodução direta disponível'})}
   }
   const {id,versao,minutos,portaVoz,objetivo,limiteAvaliacoes,origens,cartao}=await this.post('/iniciar',{modo:this.modo})
   if(cartao)this.ui({tipo:'cartao',cartao})
   this.agil=this.modo==='reuniao'&&!!versao;this.continua=this.agil;this.consenso=!!versao;this.condicoes=!!versao;this.versao=versao;this.origens=origens;this.id=id;this.minutos=minutos;this.limiteAvaliacoes=limiteAvaliacoes
   if(this.erro)throw this.erro
   this.causal=this.agil
   if(this.agil)this.impressoes=new Impressoes(this)
   rec=new MediaRecorder(this.barramento.stream,{mimeType:'audio/webm;codecs=opus',audioBitsPerSecond:96000})
   finalizarAudio=capturar(this,rec);this.inicio=performance.now()
   document.dispatchEvent(new CustomEvent('oficina:gravacao',{detail:{tipo:'inicio',id}}))
   this.log('inicio',{relogioAudio:this.ctx.currentTime,diagnostico:!!this.diagnostico,modo:this.modo,...(this.modo==='reuniao'?{protocolo:versao?12:9,...(this.condicoes?{condicoes:true,cotejo:true,continua:true,impressoes:true,causal:true,...(this.privada?{privada:true}:{})}:{})}:{})})
   this.log('estado',{texto:'Abrindo quatro sessões de voz independentes…'})
   for(const k of papeis)this.canais[k]=new Canal(k,this)
   for(let i=0;i<4;i+=2)await Promise.all(papeis.slice(i,i+2).map(async a=>{
    try{await this.canais[a].abrir()}catch(e){
     if(this.erro)throw e
     this.isolar(a,'abertura')
    }
   }))
   if(this.modo==='prova'){await this.validar();await this.debater()}
   else await deliberar(this,portaVoz,objetivo)
   if(this.erro)throw this.erro
   await Promise.all(this.analises)
   this.log('encerramento',{ok:!this.ausentes.size&&!this.semEsclarecimento&&!this.semDeliberacao})
  }catch(e){this.falhar(e)}
  finally{
   this.encerrada=true;this.discussao=false
   window.removeEventListener('pagehide',this.sair)
   this.fecharCanais()
   this.mic?.getTracks().forEach(t=>t.stop())
   if(finalizarAudio){
    document.dispatchEvent(new CustomEvent('oficina:gravacao',{detail:{tipo:'fim',id:this.id}}))
    try{await finalizarAudio();audioParado=rec.state==='inactive'}
    catch{this.log('erro',{texto:'Áudio local não confirmado. Preserve esta aba.'})}
   }
   try{
    if(this.id){
     const r=await this.post('/finalizar',{eventos:this.eventos})
     this.ui({tipo:'resultado',ms:this.agora(),...r})
    }
   }catch{this.ui({tipo:'erro',texto:'Falha ao arquivar o registro. Preserve esta aba.'})}
   this.diagnostico?.limpar();this.intervencao?.blocos.splice(0)
   this.relogio.stop()
   this.barramento.stream.getTracks().forEach(t=>t.stop())
   await this.ctx.close()
   this.gemini.caudas?.encerrar(audioParado&&this.ctx.state==='closed')
   this.ui({tipo:'fim',ms:this.agora(),id:this.id})
  }
 }
}
// Ponto de composição sem fábrica global. O painel não contém credenciais
// nem constrói uma sessão. Só o hospedeiro explícito injeta a bancada.
let fabrica
export function ligarBancada(adaptador){
 exigir(!fabrica&&typeof adaptador?.simulado==='boolean','Transporte ausente ou já vinculado')
 fabrica=adaptador
 return ()=>{if(fabrica===adaptador)fabrica=null}
}
export function iniciar(modo,ui,gemini=fabrica){
 if(typeof gemini?.simulado==='boolean'&&modo==='reuniao'){
  if(gemini===fabrica)fabrica=null
  const m=new Mesa(modo,ui,gemini)
  m.rodar()
  return {parar:()=>m.falhar(Error('Interrompido pelo operador.')),microfone:(on,motivo)=>m.microfone(on,motivo)}
 }
 ui({tipo:'erro',texto:'Sala sem transporte autorizado. Início desativado.'})
 ui({tipo:'fim',ms:0})
 return {parar(){},async microfone(){return false}}
}

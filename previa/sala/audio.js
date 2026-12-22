// Uma fonte por agente no barramento original. Cada entrada é uma cópia
// mono do som que o palco envia à gravação. O microfone continua em live.js.
export function criarAudio(c,entregar){
 const ctx=c.s.ctx,entrada=ctx.createGain(),fonte=ctx.createGain()
 const processador=ctx.createScriptProcessor(1024,1,1)
 const mudo=ctx.createGain();mudo.gain.value=0
 entrada.connect(processador);processador.connect(mudo);mudo.connect(ctx.destination)
 let fase=0,soma=0,n=0,anterior,proximo=0
 const seladas=new WeakSet(),canceladas=new WeakSet()
 let fechado=false
 const origem=new WeakMap()
 const tocando=new Set(),interrompidos=new WeakSet()
 processador.onaudioprocess=e=>{
  if(c.s.aguardaPCM||!c.s.oradorGemini||c.s.oradorGemini===c.autor||c.fechado)return
  if(anterior!==c.s.n){fase=soma=n=0;anterior=c.s.n}
  const src=e.inputBuffer.getChannelData(0),pcm=[]
  for(const x of src){
   soma+=x;n++;fase+=16000
   if(fase>=ctx.sampleRate){
    fase-=ctx.sampleRate
    pcm.push(Math.min(32767,Math.max(-32768,Math.round(soma/n*32768))))
    soma=n=0
   }
  }
  try{if(pcm.length)entregar(Int16Array.from(pcm))}catch(e){c.s.falhar(e)}
 }
 // Dois ensaios anteriores registraram déficit acumulado de até 240 ms no início da reprodução.
 // Uma espera inicial por fala pública, independente da divisão dos pacotes.
 // Só entra PCM aceito. Fim libera cedo e retirada invalida o lote.
 let espera=null
 function retirar(){
  const x=espera
  if(!x)return
  espera=null
  clearTimeout(x.timer)
  x.p.abort.signal.removeEventListener('abort',retirar)
  return x
 }
 function liberar(){
  const x=retirar()
  if(!x||x.p.abort.signal.aborted||c.fechado)return
  for(const b of x.blocos){
   if(x.p.abort.signal.aborted||c.fechado)return
   agendar(x.p,b,x.iniciar)
  }
  x.p.medicao.esperaInicialMs=Math.round((ctx.currentTime-x.desde)*1000)
 }
 function tocar(p,pcm,iniciar,rx){
  if(fechado||seladas.has(p)||canceladas.has(p))return
  if(c.s.diagnostico&&Number.isSafeInteger(rx))origem.set(pcm,rx)
  if(c.fechado||p.abort.signal.aborted)return
  if(!espera&&!p.iniciado&&!p.medicao&&p.sessao?.privada===false&&pcm.length<17280){
   espera={p,iniciar,desde:ctx.currentTime,blocos:[],n:0}
   p.abort.signal.addEventListener('abort',retirar,{once:true})
   espera.timer=setTimeout(()=>{
    try{liberar()}catch{
     if(c.s.isolar)c.s.isolar(c.autor,'audio_agendamento')
     else c.s.falhar(Error('Falha de agendamento'))
    }
   },270)
  }
  if(!espera)return agendar(p,pcm,iniciar)
  if(espera.p!==p)throw Error('Concessão concorrente')
  espera.blocos.push(pcm);espera.n+=pcm.length
  if(espera.n>=17280)return liberar() // 720 ms já disponíveis
  if(espera.blocos.length>=64){
   const lote=new Int16Array(espera.n)
   let i=0
   for(const b of espera.blocos){lote.set(b,i);i+=b.length}
   espera.blocos=[lote]
  }
 }
 function agendar(p,pcm,iniciar){
  const buf=ctx.createBuffer(1,pcm.length,24000)
  buf.copyToChannel(Float32Array.from(pcm,x=>x/32768),0)
  if(c.s.oradorGemini===c.autor)c.s.aguardaPCM=false
  const no=ctx.createBufferSource();no.buffer=buf;no.connect(fonte)
  const inicio=Math.max(proximo,ctx.currentTime+.015)
  proximo=inicio+buf.duration
  const med=p.medicao??={inicioAgendado:inicio,agendadas:0,terminadas:0}
  if(med.agendadas)med.maiorIntervaloMs=Math.max(med.maiorIntervaloMs||0,Math.round(1000*(inicio-med.fimAgendado)))
  med.amostrasAgendadas=(med.amostrasAgendadas||0)+pcm.length
  med.fimAgendado=proximo;med.agendadas++
  no.onended=()=>{
   if(!p.fontes.delete(no))return
   if(interrompidos.has(no))med.interrompidas=(med.interrompidas||0)+1
   else{
    med.terminadas++;med.ultimoFim=ctx.currentTime
    med.amostrasTerminadas=(med.amostrasTerminadas||0)+pcm.length
   }
   no.disconnect();tocando.delete(no)
   if(!p.fontes.size&&p.fimLocal&&!p.abort.signal.aborted)p.fimLocal()
  }
  p.fontes.add(no);tocando.add(no)
  no.start(inicio)
  if(origem.has(pcm)){
   // Ordem de agendamento no contexto local. Não reter o PCM ou alterar a linha após o log.
   const trilha=med.agendaRx??=[]
   if(trilha.length<256)trilha.push([origem.get(pcm),pcm.length,Math.round(ctx.currentTime*1000000),Math.round(inicio*1000000),Math.round(proximo*1000000)])
   else med.agendaOmitida=(med.agendaOmitida||0)+1
  }
  if(!p.iniciado){
   p.iniciado=true
   if(ctx.state)vigiar(p)
   iniciar()
  }
 }
 function cortar(p){
  canceladas.add(p)
  clearTimeout(p.timerGrafo);clearTimeout(p.timerSaida)
  p.fimLocal=null
  if(espera?.p===p)retirar()
  if(p.medicao)p.medicao.cancelada=true
  for(const no of p.fontes??[]){
   interrompidos.add(no);tocando.delete(no);no.disconnect()
   try{no.stop()}catch{} // fonte desconectada, start pode ter falhado
  }
  proximo=ctx.currentTime
 }
 function indisponivel(p,codigo){
  p.medicao.saida='indisponivel'
  p.causa=codigo
  if(c.s.isolar)c.s.isolar(c.autor,codigo)
  else c.s.falhar(Error('Saída de áudio indisponível'))
 }
 function vigiar(p){
  let suspenso
  function conferir(){
   if(fechado||canceladas.has(p)||c.fechado||p.abort.signal.aborted)return
   if(ctx.state==='running')suspenso=undefined
   else suspenso??=performance.now()
   if(ctx.state==='closed'||suspenso!==undefined&&performance.now()-suspenso>=1500)return indisponivel(p,'audio_suspenso')
   if(p.fontes.size&&ctx.currentTime>p.medicao.fimAgendado+2)return indisponivel(p,'audio_callback')
   p.timerGrafo=setTimeout(conferir,100)
  }
  conferir()
 }
 // onended refere-se ao grafo. Reamostrar a estimativa até o
 // horizonte de saída. O relógio de parede também avança em suspensão.
 function drenar(p,f){
  const med=p.medicao
  clearTimeout(p.timerGrafo)
  if(!med||!ctx.state){if(med)med.saida='incerta';return f()}
  const agora=()=>performance.now(),inicio=agora()
  const inicioGrafo=ctx.currentTime
  let margem=0,limite=1500,suspenso=false
  function verificar(){
   if(fechado||canceladas.has(p)||p.abort.signal.aborted||c.fechado)return
   const ms=agora()-inicio
   const valores=[ctx.baseLatency,ctx.outputLatency]
   const valida=x=>Number.isFinite(x)&&x>=0
   const conhecida=valores.every(valida)&&valores[1]>0
   const estimativa=valores.filter(valida).reduce((a,b)=>a+b,0)
   margem=Math.max(margem,Math.ceil(1000*estimativa),conhecida?0:150)
   if(!conhecida)med.latenciaDesconhecida=true
   med.margemMs=margem;med.esperaSaidaMs=Math.round(ms)
   // Suspensão não consome a margem de saída. Prazo continua na parede.
   const avancou=(ctx.currentTime-inicioGrafo)*1000
   if(ctx.state==='suspended'||ctx.state==='interrupted')suspenso=true
   // Uma única retomada, sem crédito para o relógio parado ou prorrogação em cadeia.
   if(ms>=1500&&limite===1500&&suspenso&&ctx.state==='running'&&
      avancou>0&&avancou<margem&&margem<=1500)
    limite=Math.min(1500+margem+25,ms+Math.ceil(margem-avancou-1e-6)+25)
   if(ctx.state==='running'&&ms>=margem&&avancou+1e-6>=margem&&margem<=1500){
    med.saida=med.latenciaDesconhecida?'incerta':'estimada'
    return f()
   }
   if(ms>=limite||ctx.state==='closed'){
    return indisponivel(p,'audio_saida_prazo')
   }
   p.timerSaida=setTimeout(verificar,Math.min(25,ms>=margem?25:Math.ceil(margem-ms),Math.ceil(limite-ms)))
  }
  verificar()
 }
 return {entrada,fonte,tocar,cortar,
  fim(p,f){
   if(fechado||c.fechado||p.abort.signal.aborted||seladas.has(p)||canceladas.has(p))return
   seladas.add(p)
   if(espera?.p===p)liberar()
   const fim=()=>{
    p.fimLocal=null
    if(!fechado&&!c.fechado&&!canceladas.has(p)&&!p.abort.signal.aborted)drenar(p,f)
   }
   if(p.fontes.size)p.fimLocal=fim
   else fim()
  },
  fechar(){
   fechado=true
   retirar()
   processador.onaudioprocess=null
   for(const no of tocando){interrompidos.add(no);no.disconnect();no.stop()}
   tocando.clear()
   for(const no of [entrada,processador,mudo,fonte])no.disconnect()
  }}
}

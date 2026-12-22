// Derivação silenciosa do barramento. A cópia para endereçamento pertence à sala.
// O relógio e a taxa de amostragem deste nó são os do AudioContext.
export function observar(m,no,autor,turno){
 const ctx=m.ctx
 const f={turno,orador:autor,blocos:[],amostras:0}
 if(autor==='ceo'){
  m.intervencao?.blocos.splice(0)
  // Aguardar avanço do tap além do último bloco em trânsito, sem dormir a cada soltura.
  f.drenar=()=>new Promise(ok=>{
   const alvo=ctx.currentTime+2*tap.bufferSize/ctx.sampleRate
   const timer=setTimeout(()=>fim(false),330)
   function fim(avancou){clearTimeout(timer);f.avanco=null;ok(avancou)}
   f.avanco=()=>{if(ctx.currentTime>=alvo)fim(true)}
  })
  m.intervencao=f
 }
 const tap=ctx.createScriptProcessor(1024,1,1),mudo=ctx.createGain()
 mudo.gain.value=0
 no.connect(tap);tap.connect(mudo);mudo.connect(ctx.destination)
 let fase=0,soma=0,n=0,primeiro=null,ultimo=null,pico=0,energia=0,acimaEscala=0
 tap.onaudioprocess=e=>{
  const x=e.inputBuffer.getChannelData(0),pcm=[]
  primeiro??=ctx.currentTime
  ultimo=ctx.currentTime
  for(const v of x){
   pico=Math.max(pico,Math.abs(v));energia+=v*v
   if(Math.abs(v)>1)acimaEscala++
   if(autor!=='ceo')continue
   soma+=v;n++;fase+=16000
   if(fase>=ctx.sampleRate){
    fase-=ctx.sampleRate
    pcm.push(Math.min(32767,Math.max(-32768,Math.round(soma/n*32768))))
    soma=n=0
   }
  }
  f.amostras+=x.length
  if(pcm.length&&f.amostras<=ctx.sampleRate*36)f.blocos.push(Int16Array.from(pcm))
  m.diagnostico?.adicionar(turno,'mix',x,ctx.sampleRate)
  f.avanco?.()
 }
 return ()=>{
  tap.onaudioprocess=null;tap.disconnect();mudo.disconnect()
  m.log('mix',{turno,autor,primeiro,ultimo,amostras:f.amostras,hz:ctx.sampleRate,pico,acimaEscala,
   rms:f.amostras?Math.sqrt(energia/f.amostras):null})
 }
}

// Sem armazenamento de PCM adicional em disco. Uso explícito na aba local apenas.
// Mantém no máximo três turnos, por até 90s. Exporta somente medidas de energia.
export function diagnostico(autorizado){
 if(!autorizado)return
 const mapa=new Map()
 function excluir(k){
  const t=mapa.get(k)
  if(!t)return
  clearTimeout(t.timer)
  for(const p of t.partes)p.x.fill(0)
  mapa.delete(k)
 }
 return {
  adicionar(turno,etapa,x,hz){
   if(!mapa.has(turno)){
    if(mapa.size>=3)excluir(mapa.keys().next().value)
    mapa.set(turno,{timer:setTimeout(()=>excluir(turno),90000),partes:[],bytes:0})
   }
   const t=mapa.get(turno)
   if(t.bytes+x.byteLength>20*1024*1024){t.truncado=true;return}
   t.bytes+=x.byteLength;t.partes.push({etapa,hz,x:x.slice()})
  },
  resumo(turno){
   const t=mapa.get(turno)
   if(!t)return null
   const medidas={}
   for(const {etapa,hz,x} of t.partes){
    const a=medidas[etapa]??={hz,n:0,envoltoria:[],energia:0}
    for(let v of x){
     if(x instanceof Int16Array)v/=32768
     a.energia+=v*v
     if(++a.n%Math.round(hz/100)===0){
      a.envoltoria.push(Math.round(10*Math.log10(1e-10+a.energia/Math.round(hz/100))))
      a.energia=0
     }
    }
   }
   // Janela final exata de 20 ms, inclusive quando o último pacote é curto.
   for(const [etapa,a] of Object.entries(medidas)){
    const alvo=Math.round(a.hz/50)
    let energia=0,n=0
    for(let i=t.partes.length-1;i>=0&&n<alvo;i--){
     const b=t.partes[i]
     if(b.etapa!==etapa)continue
     for(let j=b.x.length-1;j>=0&&n<alvo;j--,n++){
      const v=b.x[j]/(b.x instanceof Int16Array?32768:1)
      energia+=v*v
     }
    }
    if(n===alvo)a.fimDb=Math.round(10*Math.log10(1e-10+energia/n))
   }
   // Referência de triagem local, sem inferir palavras nem disparar reenvio.
   const fim=medidas.gemini?.fimDb
   const revisarBorda=t.truncado||fim==null?null:fim>=-30
   return {turno,truncado:!!t.truncado,medidas,revisarBorda}
  },
  limpar(){for(const k of mapa.keys())excluir(k)}
 }
}

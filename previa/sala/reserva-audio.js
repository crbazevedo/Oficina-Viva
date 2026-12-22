// A entrada é exclusivamente a faixa WebRTC deste participante. O processador
// não envia amostras à thread principal. Registro, alto-falante e demais
// sessões só recebem a saída após a concessão. Não há mudança de velocidade.
class ReservaAudio extends AudioWorkletProcessor {
 constructor(){
  super()
  this.pcm=new Float32Array(sampleRate*24)
  this.r=this.w=0
  this.port.onmessage=({data})=>{
   if(data==='descartar'){this.pcm.fill(0);this.fechada=true}
   if(this.fechada)return
   if(data==='selar')this.notificar=true
   if(data==='liberar')this.aberta=true
   if(data==='fim')this.fim=currentFrame+Math.round(sampleRate*.16)
  }
 }
 process(inputs,outputs){
  const saida=outputs[0][0]
  saida.fill(0)
  if(this.fechada)return false
  const entrada=inputs[0]?.[0],n=this.pcm.length
  if(!this.fim||currentFrame<this.fim){
   for(let i=0;i<saida.length;i++){
    const x=entrada?.[i]||0
    if(this.w-this.r>=n){
     this.pcm.fill(0);this.fechada=true;this.port.postMessage('limite');return false
    }
    this.pcm[this.w++%n]=x
    // Pico por amostra, mais conservador que a medida RMS de pausa.
    if(Math.abs(x)>=.001)this.ultimoSinal=this.w
    if(!this.sinal&&Math.abs(x)>.002){
     this.sinal=true
     // Preservar a aproximação do primeiro fonema. A espera pelo modelo
     // ocorre antes da reunião ouvir esta faixa, fora do barramento.
     this.r=Math.max(0,this.w-Math.round(sampleRate*.10))
     this.port.postMessage('pronta')
    }
   }
  }
  // Só depois do fim confirmado do RTC e da drenagem de 160 ms.
  // Um novo fonema, mesmo baixo, protege integralmente as pausas anteriores.
  // Nunca recuar o cursor de leitura nem mudar amostras já reproduzidas.
  if(this.fim&&currentFrame>=this.fim&&!this.revisada){
   this.revisada=true
   if(this.ultimoSinal&&this.sinal){
    const preservar=this.ultimoSinal+Math.ceil(sampleRate*.18)
    const limite=this.w-Math.floor(sampleRate*.32)
    this.w=Math.min(this.w,Math.max(this.r,preservar,limite))
   }
  }
  if(this.notificar&&this.fim&&currentFrame>=this.fim&&!this.selada){
   // A partir daqui não consumimos nenhuma outra amostra do WebRTC.
   this.selada=true
   this.port.postMessage('selada')
  }
  if(this.aberta&&this.sinal){
   if(!this.tocando){this.tocando=true;this.port.postMessage('inicio')}
   for(let i=0;i<saida.length&&this.r<this.w;i++){
    const k=this.r++%n
    saida[i]=this.pcm[k];this.pcm[k]=0
   }
  }
  if(this.fim&&currentFrame>=this.fim&&(!this.sinal||this.r===this.w)){
   this.pcm.fill(0);this.fechada=true;this.port.postMessage(this.sinal?'fim':'vazia')
   return false
  }
  return true
 }
}
registerProcessor('reserva-audio',ReservaAudio)

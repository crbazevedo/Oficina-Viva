import {EventEmitter} from 'node:events'
import {criarProvedor} from '../provedor.mjs'
import {Canal} from '../sala/canal.js'
import {Ponte} from '../sala/gemini.js'
import {Mesa} from '../sala/live.js'
globalThis.document=new EventTarget()
const tick=()=>new Promise(ok=>setImmediate(ok))
export const fim={turnComplete:true,interactionStatus:'IDLE'}
export const pcm={modelTurn:{parts:[{inlineData:{mimeType:'audio/pcm;rate=24000',data:Buffer.alloc(256,1).toString('base64')}}]},outputTranscription:{text:'Trecho de controle'}}
export async function preparar(t,reter=false,observar,isolada=false){
 const enviados=[],logs=[],tocados=[],pendentes=[]
 const sockets=[]
 let w,tempo=0
 class Fake extends EventEmitter{
  readyState=1;bufferedAmount=0
  constructor(){super();w=this;sockets.push(this)}
  send(str,cb){
   const x=JSON.parse(str)
   observar?.(x)
   enviados.push(x.setup?'setup':Object.keys(x.realtimeInput)[0])
   if(x.setup)queueMicrotask(()=>this.emit('message',Buffer.from('{"setupComplete":{}}')))
   if((reter===true&&x.realtimeInput?.activityStart)||(reter==='parcial'&&x.realtimeInput?.text?.startsWith('[Sala · concessão]')))pendentes.push(cb)
   else cb()
  }
  close(){this.readyState=3}
  terminate(){this.close()}
 }
 const api=criarProvedor({fornecer:()=>'SINTETICO',uso:x=>logs.push(x)},{socket:Fake,post(){throw Error('proibido')}})
 const m=Object.assign(Object.create(Mesa.prototype),{n:1,canais:{},modo:'reuniao',discussao:true,ui(){},fila:[],eventos:[],
  ausentes:new Set(),agora:()=>tempo,oradorGemini:'produto',ctx:{currentTime:0},diagnostico:{adicionar(){}},
  gemini:{simulado:false,abrirMic:async()=>({getTracks:()=>[]}),canal:c=>new Ponte(c,{
   contexto:{instrucoes:{chief:'teste'},reflexoes:{}},simulado:false,isolada:()=>isolada,
   criarAudio:()=>({fechar(){},cortar(){},tocar(p,x,iniciar){tocados.push(x.length);if(!p.iniciado){p.iniciado=true;iniciar()}},fim(p,f){f()}}),
   abrirFluxo:(autor,mensagem)=>api.abrir(autor,{mensagem,falha:codigo=>m.isolar(autor,codigo)})})}})
 const c=m.canais.chief=new Canal('chief',m)
 t.after(()=>{c.fechar();api.fechar()})
 await c.abrir()
 c.ponte.limpar();c.ponte.captar(new Int16Array(128))
 m.n=2;m.oradorGemini='chief'
 const emitir=x=>{tempo+=100;w.emit('message',Buffer.from(JSON.stringify({serverContent:x})))}
 const bruto=x=>{tempo+=100;w.emit('message',Buffer.from(JSON.stringify(x)))}
 const emitirEm=(s,x)=>s.emit('message',Buffer.from(JSON.stringify({serverContent:x})))
 return {c,m,sockets,emitirEm,logs,enviados,tocados,emitir,bruto,liberar:async()=>{pendentes.shift()();await tick()}}
}

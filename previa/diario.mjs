// Diário privado. Reconstrução estritamente local, sem retomar a execução paga.
import {appendFileSync,readFileSync,existsSync} from 'node:fs'
import {join} from 'node:path'
import {createHash} from 'node:crypto'
const digest=x=>createHash('sha256').update(x).digest('hex')
const exigir=b=>{if(!b)throw Error('diario_inconsistente')}
const linha=(p,obj,flush=true)=>appendFileSync(p,JSON.stringify(obj)+'\n',{mode:0o600,flush})
function novo(sala){
 return {sala,id:0,turno:0,confirmados:[],emAndamento:null,fila:[],ausentes:[],pendencias:{},referencias:{},votos:{},final:false}
}
function reduzir(s,e){
 exigir(e.sala===s.sala&&e.idEvento===s.id+1)
 s.id=e.idEvento
 if(e.tipo==='vez'){
  if(s.emAndamento)s.pendencias['turno'+s.turno]=s.emAndamento
  s.turno=e.turno;s.emAndamento={turno:e.turno,autor:e.autor,etapa:'concedido'}
 }
 if(e.tipo==='vez_cancelada'&&s.emAndamento?.turno===e.turno&&s.emAndamento.autor===e.autor)s.emAndamento=null
 if(e.tipo==='fim_captura'&&s.emAndamento)s.emAndamento.etapa='capturado'
 if(e.tipo==='fala'){
  exigir(!s.confirmados.includes(e.turno)&&s.emAndamento?.turno===e.turno&&s.emAndamento.autor===e.autor)
  s.confirmados.push(e.turno);s.emAndamento=null
 }
 if(e.tipo==='isolado')s.ausentes=e.ausentes
 if(e.tipo==='fila')s.fila=e.fila
 if(['revisao','conviccao','impressao','argumento','sintese','consulta','duvida','intervencao'].includes(e.tipo))
  s.referencias[e.tipo+'-'+(e.autor||'sala')]=e.idEvento
 if(e.tipo==='voto')s.votos[e.turno+'-'+e.autor]=e.idEvento
 if(e.tipo==='voz_suspensa'||e.tipo==='pergunta_pendente'||e.tipo==='prefixo'||e.tipo==='impedimento')s.pendencias[e.idEvento]=e.tipo
 if(e.tipo==='encerramento')s.final=e.ok===true
}
export function diario(dir,sala){
 const vistos=[],blocos=[],s=novo(sala)
 let bytes=0
 return {
  evento(e){
   const linhaEvento=JSON.stringify(e),hash=digest(linhaEvento)
   exigir(e.simulado===false&&linhaEvento.length<2000000)
   if(e.idEvento<=s.id){exigir(vistos[e.idEvento-1]===hash);return}
   reduzir(s,e)
   const marco=['vez','fala','isolado','fim_captura','impedimento','encerramento'].includes(e.tipo)
   linha(join(dir,'diario.jsonl'),e,marco);vistos.push(hash)
   if(marco)
    linha(join(dir,'checkpoints.jsonl'),{...s,blocos:blocos.length,bytes})
  },
  conferir(eventos){
   return vistos.length===eventos.length&&eventos.every((e,i)=>digest(JSON.stringify(e))===vistos[i])
  },
  audio(seq,b,meta){
   const hash=digest(b)
   let captura
   if(meta!==undefined){
    const {turno,ms,tempoBlob,ctxMs}=meta
    exigir(Number.isSafeInteger(turno)&&turno>=0&&Number.isFinite(ms)&&
     [tempoBlob,ctxMs].every(x=>x===null||Number.isFinite(x)))
    captura={turno,ms,tempoBlob,ctxMs}
   }
   const recibo=hash+JSON.stringify(captura)
   if(seq<=blocos.length){exigir(blocos[seq-1]===recibo);return seq}
   exigir(seq===blocos.length+1&&seq<=2000&&bytes+b.length<=32*1024*1024)
   if(!bytes)exigir(b.readUInt32BE()===0x1a45dfa3)
   appendFileSync(join(dir,'audio.webm'),b,{mode:0o600,flag:bytes?'a':'wx',flush:true})
   linha(join(dir,'blocos.jsonl'),{sala,seq,turno:s.turno,captura,offset:bytes,tamanho:b.length,hash})
   blocos.push(recibo);bytes+=b.length;return seq
  }
 }
}
export function recuperar(dir){
 const linhas=nome=>{
  const path=join(dir,nome+'.jsonl')
  if(!existsSync(path))return []
  const partes=readFileSync(path,'utf8').split('\n')
  if(partes.pop())incompleto=true
  return partes.map(x=>JSON.parse(x))
 }
 let incompleto=false
 const eventos=linhas('diario'),blocos=linhas('blocos'),s=novo(eventos[0]?.sala||blocos[0]?.sala)
 for(const e of eventos)reduzir(s,e)
 const path=join(dir,'audio.webm'),audio=existsSync(path)?readFileSync(path):Buffer.alloc(0)
 let bytes=0
 for(const [i,b] of blocos.entries()){
  exigir(b.seq===i+1&&b.offset===bytes&&b.sala===s.sala&&b.tamanho>0)
  bytes+=b.tamanho
  exigir(bytes<=audio.length&&digest(audio.subarray(b.offset,bytes))===b.hash)
 }
 const estado=join(dir,'estado.json')
 const fechado=existsSync(estado)&&JSON.parse(readFileSync(estado)).completa===true
 return {estado:s,eventos,bytesConfirmados:bytes,blocos:blocos.length,
  incompleto:!fechado||incompleto||bytes!==audio.length||!s.final||!bytes||!!s.emAndamento||!!s.ausentes.length}
}

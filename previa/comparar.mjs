// Somente leitura local. Uma comparação temporal não mede compreensão ou palavras.
import {execFileSync} from 'node:child_process'
import {fileURLToPath,pathToFileURL} from 'node:url'
import {recuperar} from './diario.mjs'
import {join} from 'node:path'
import {existsSync,readFileSync} from 'node:fs'
const ff=process.env.OFICINA_FFMPEG || 'ffmpeg'
export function energia(path){
 const pcm=execFileSync(ff,['-nostdin','-v','error','-xerror','-protocol_whitelist','file','-i',path,
  '-vn','-ac','1','-ar','24000','-f','s16le','pipe:1'],{env:{},maxBuffer:40*1024*1024})
 const a=[]
 for(let j=0;j+480<=pcm.length;j+=480){
  let soma=0
  for(let i=j;i<j+480;i+=2)soma+=(pcm.readInt16LE(i)/32768)**2
  a.push(Math.round(10*Math.log10(1e-10+soma/240)))
 }
 return a
}
// Só metadados. Uma lacuna significa ausência de evidência entre as camadas
// locais. A numeração começa depois da recepção pelo processo Node.
export function cotejar(servidor,eventos){
 const pacotes=servidor.filter(e=>e.estado==='entrada_live')
 const cliente=eventos.filter(e=>e.tipo==='fronteira_live')
 const chave=x=>x.autor+'-'+x.rx
 const entradas=new Map(pacotes.map(x=>[chave(x),x]))
 const vistos=new Set()
 let divergentes=0,descartadas=0,concedidas=0,blocosSemVez=0
 for(const e of cliente){
  const k=chave(e),p=entradas.get(k)
  if(!p||vistos.has(k)||e.lacuna||e.amostras*2!==p.bytesPcm||e.fim!==p.fim||
     ['geracaoConcluida','interrompida','legenda','concessao'].some(k=>e[k]!==p[k]))divergentes++
  if(!e.comConcessao&&e.amostras>0)blocosSemVez++
  vistos.add(k)
  if(e.comConcessao)concedidas+=e.amostras
  else descartadas+=e.amostras
 }
 const faltam=pacotes.filter(p=>!vistos.has(chave(p))).length
 const porCanal={},recibos=new Set(eventos.filter(x=>x.tipo==='reproducao').map(x=>x.autor+'-'+x.resposta))
 const faltantes=new Set()
 for(const e of cliente){
  const x=porCanal[e.autor]??={geracoes:[],fins:[],comVez:0,semVez:0,amostrasSemVez:0,semRegistroReproducao:0}
  if(e.geracaoConcluida)x.geracoes.push(e.rx)
  if(e.fim)x.fins.push(e.rx)
  if(!e.amostras)continue
  if(e.comConcessao){
   x.comVez++
   const id=e.autor+'-'+e.resposta
   if(!recibos.has(id)&&!faltantes.has(id)){x.semRegistroReproducao++;faltantes.add(id)}
  }
  else{x.semVez++;x.amostrasSemVez+=e.amostras}
 }
 const medido=pacotes.length&&cliente.length&&pacotes.every(p=>Number.isInteger(p.rx)&&Number.isInteger(p.bytesPcm))
 return {estado:!medido?'inconclusivo':divergentes||faltam||entradas.size!==pacotes.length?'divergente':'correlacionado',
  porCanal:medido?porCanal:null,
  respostasPosCancelamentoSemIdRemoto:medido&&cliente.every(e=>'canceladaSemIdRemoto' in e)?
   new Set(cliente.filter(e=>e.canceladaSemIdRemoto&&e.comConcessao&&e.amostras>0)
    .map(e=>e.autor+'-'+e.resposta)).size:null,
  geracoesConcluidas:medido?pacotes.filter(p=>p.geracaoConcluida).length:null,
  fins:medido?pacotes.filter(p=>p.fim).length:null,blocosSemVez:medido?blocosSemVez:null,
  recebidos:pacotes.length,noNavegador:cliente.length,semPar:medido?faltam:null,
  divergentes:medido?divergentes:null,amostrasComVez:medido?concedidas:null,amostrasSemVez:medido?descartadas:null}
}
export function comparar(dir,limiar=-48){
 const r=recuperar(dir)
 const trilhas=['audio.webm','integral.mp4'].map(n=>join(dir,n)).map(p=>existsSync(p)?energia(p):null)
 const fim=a=>a?.some(x=>x>=limiar)?10*(a.findLastIndex(x=>x>=limiar)+1):null
 const falas=r.eventos.filter(e=>e.tipo==='fala')
 const arquivo=join(dir,'consumo.jsonl')
 const linhas=existsSync(arquivo)?readFileSync(arquivo,'utf8').split('\n'):[]
 const cauda=linhas.pop()
 const transporte=cotejar(linhas.filter(Boolean).map(l=>JSON.parse(l)),r.eventos)
 if(cauda)transporte.estado='inconclusivo'
 return {limiar,parcial:r.incompleto,transporte,turnos:falas.map((f,i)=>{
  const porTipo=t=>r.eventos.filter(e=>e.turno===f.turno&&e.tipo===t)
  const d=porTipo('diagnostico').at(-1)
  const inicio=Math.floor(Math.max(0,f.inicio-300,i?(falas[i-1].fim+f.inicio)/2:0)/10)
  const ate=Math.floor(Math.min(f.fim+400,falas[i+1]?(f.fim+falas[i+1].inicio)/2:Infinity)/10)
  const bordas=trilhas.map(a=>{const ms=fim(a?.slice(inicio,ate));return ms===null?null:ms+inicio*10})
  return {turno:f.turno,autor:f.autor,inicio:f.inicio,fim:f.fim,corte:!!f.corte,
   diagnostico:d&&!d.truncado?'medido':'inconclusivo',
   fimRelativoMs:{pcm:fim(d?.medidas.gemini?.envoltoria),mix:fim(d?.medidas.mix?.envoltoria)},
   reproducao:porTipo('reproducao').map(e=>{
    const frames=porTipo('fronteira_live').filter(x=>x.autor===f.autor&&x.comConcessao&&x.resposta===e.resposta)
    const recebidas=frames.reduce((n,x)=>n+x.amostras,0)
    const medidas=[recebidas,e.amostras,e.amostrasAgendadas,e.amostrasTerminadas]
    const estado=e.cancelada?'cancelada':!frames.length||!medidas.every(Number.isInteger)?'inconclusivo':
     new Set(medidas).size===1&&e.agendadas===e.terminadas?'contagens_coincidem':'divergente'
    return {estado,recebidas:frames.length?recebidas:null,amostras:e.amostras,agendadas:e.agendadas,
     terminadas:e.terminadas,amostrasAgendadas:e.amostrasAgendadas,amostrasTerminadas:e.amostrasTerminadas,
     maiorIntervaloMs:e.maiorIntervaloMs,interrompidas:e.interrompidas}
   }),
   ultimoSinalMs:{webm:bordas[0],mp4:bordas[1]}}
 })}
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)
 console.log(JSON.stringify(comparar(fileURLToPath(new URL('./execucao/',import.meta.url))),null,2))

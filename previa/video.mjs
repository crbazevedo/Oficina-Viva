// Somente a aba dedicada. O único áudio do MP4 vem do mixer da sala.
import {execFile} from 'node:child_process'
import {appendFile,link,lstat,mkdir,statfs,unlink,writeFile} from 'node:fs/promises'
import {join} from 'node:path'
import {promisify} from 'node:util'
import {binarioNativo,gravadorNativo} from './video-sck.mjs'

const ffmpeg=process.env.OFICINA_FFMPEG || 'ffmpeg'
const exec=promisify(execFile)
const MAX_MS=720000,MAX_BYTES=512*1024*1024
// Motor de vídeo selecionado explicitamente. Vazio: capturas da aba (caminho atual).
// 'sck': alternativa nativa só de vídeo (video-sck.mjs). Valor desconhecido ou binário inválido
// interrompem na carga do módulo, antes da sala abrir. Não há troca automática entre motores.
const MOTOR=process.env.OFICINA_GRAVADOR??''
if(MOTOR!==''&&MOTOR!=='sck')throw Error('gravador_desconhecido')
const NATIVO=MOTOR==='sck'?binarioNativo(process.env.OFICINA_GRAVADOR_BIN):null
const novo={flag:'wx',mode:0o600}
async function espaco(pasta){
 const s=await statfs(pasta)
 if(s.bavail*s.bsize<MAX_BYTES+128*1024*1024)throw Error('disco')
}
async function ff(cwd,args){
 const {stdout}=await exec(ffmpeg,['-nostdin','-n','-hide_banner','-nostats','-v','error','-xerror',...args],
   {cwd,env:{},timeout:240000,maxBuffer:8*1024*1024})
 return stdout
}
// Um quadro de 200 ms + quantização do mux. É triagem de duração,
// não garantia de sincronia de cada palavra ou de alinhamento perceptual.
export function sincronia(video,audio,parede){
 const tempos=[video,audio,parede]
 return tempos.every(t=>Number.isFinite(t)&&t>0)&&Math.max(...tempos)-Math.min(...tempos)<=250?'dentro_da_tolerancia':'revisar'
}
async function conferir(pasta,ms){
 // WebM do navegador pode não registrar duração. Conferir as duas trilhas
 // efetivamente empacotadas, sem remontar ou truncar uma para caber na outra.
 const meta=await ff(pasta,['-i','integral.parcial.mp4','-map','0:v:0','-map','0:a:0',
  '-c','copy','-f','framecrc','-'])
 const bases=[],fins=[0,0]
 for(const linha of meta.split('\n')){
  const tb=/^#tb ([01]): (\d+)\/(\d+)/.exec(linha)
  if(tb)bases[tb[1]]=1000*Number(tb[2])/Number(tb[3])
  if(/^[01],/.test(linha)){
   const [i,,pts,dur]=linha.split(',',4).map(Number)
   fins[i]=Math.max(fins[i],(pts+Math.max(dur,0))*bases[i])
  }
 }
 if(!fins.every(t=>t>0))throw Error('duracao')
 return {video_ms:fins[0],audio_ms:fins[1],sincronia:sincronia(...fins,ms)}
}

export function gravador(page,pasta,alertar){
 return NATIVO?gravadorNativo(page,pasta,alertar,{ff,conferir,espaco,MAX_MS,MAX_BYTES,bin:NATIVO})
  :gravadorCapturas(page,pasta,alertar)
}
function gravadorCapturas(page,pasta,alertar){
 const dir=join(pasta,'quadros'),manifesto=join(dir,'tempos.jsonl')
 const quadros=[]
 let medida,inicio,fim,alarme,timer,rodando,saida,url,bytes=0,falhou=false
 function falha(){
  if(!falhou){
   falhou=true
   try{alertar('video_incompleto')}catch{}
  }
  return false
 }
 function parar(){
  if(inicio===undefined||fim!==undefined)return
  clearTimeout(alarme);clearTimeout(timer)
  fim=performance.now()-inicio
  if(fim>MAX_MS)falha()
 }
 async function capturar(){
  if(!quadros.length)await mkdir(dir,{mode:0o700})
  if(quadros.length%25===0)await espaco(pasta)
  if(fim!==undefined)return
  const t=performance.now()-inicio
  if(t>=MAX_MS||page.url()!==url)throw Error('aba')
  const jpg=await page.screenshot({type:'jpeg',quality:74,fullPage:false,scale:'css',timeout:2400})
  const recebido=performance.now()-inicio
  if(page.url()!==url||!jpg.length||(bytes+=jpg.length)>MAX_BYTES)throw Error('quadro')
  const arquivo=String(quadros.length).padStart(5,'0')+'.jpg'
  const q={arquivo,inicio_ms:t,fim_ms:recebido,bytes:jpg.length}
  await writeFile(join(dir,arquivo),jpg,novo)
  await appendFile(manifesto,JSON.stringify(q)+'\n',{mode:0o600})
  quadros.push(q)
  if(fim===undefined){
   const atraso=performance.now()-inicio-t
   timer=setTimeout(proximo,Math.max(0,200-atraso))
  }
 }
 function proximo(){
  rodando=capturar().catch(()=>{parar();falha()})
 }
 function iniciar(){
  if(inicio!==undefined||saida)return
  inicio=performance.now()
  try{
   url=page.url()
   alarme=setTimeout(()=>{parar();falha()},MAX_MS)
   proximo()
  }catch{parar();falha()}
 }
 async function montar(){
  parar()
  await rodando
  if(!quadros.length)return falha()
  const anotar=d=>appendFile(manifesto,JSON.stringify(d)+'\n')
  await anotar({duracao_ms:fim,quadros:quadros.length,bytes})
  if(falhou)return false
  const audio=await lstat(join(pasta,'audio.webm'))
  if(!audio.isFile()||!audio.size||audio.size>MAX_BYTES)return falha()
  await espaco(pasta)
  let lista='ffconcat version 1.0\n'
  for(const [i,q] of quadros.entries()){
   const duracao=(quadros[i+1]?.inicio_ms??fim)-(i===0?0:q.inicio_ms)
   if(duracao<=0)return falha()
   lista+='file '+q.arquivo+'\nduration '+(duracao/1000).toFixed(6)+'\n'
  }
  // O concat aplica a duração do último quadro apenas ao receber outro PTS.
  lista+='file '+quadros.at(-1).arquivo+'\n'
  await writeFile(join(dir,'lista.ffconcat'),lista,novo)
  await ff(pasta,['-protocol_whitelist','file','-f','concat','-safe','1','-i','quadros/lista.ffconcat',
   '-protocol_whitelist','file','-f','webm','-i','audio.webm',
   '-map','0:v:0','-map','1:a:0','-map_metadata','-1','-abort_on','empty_output_stream',
   '-vf','pad=ceil(iw/2)*2:ceil(ih/2)*2','-fps_mode','vfr','-pix_fmt','yuv420p',
   // Evita duração adicional do último quadro causada pela reordenação de B-frames no VFR.
   '-c:v','libx264','-bf','0','-threads:v','3','-preset','veryfast','-crf','19','-c:a','aac','-b:a','160k',
   '-fs',String(MAX_BYTES),'-movflags','+faststart','integral.parcial.mp4'])
  medida=await conferir(pasta,fim)
  await anotar(medida)
  const parcial=join(pasta,'integral.parcial.mp4')
  // Publicação local atômica sem substituir gravações anteriores.
  await link(parcial,join(pasta,'integral.mp4'))
  await unlink(parcial).catch(()=>{})
  return true
 }
 function exportar(){
  saida??=montar().catch(falha)
  return saida
 }
 return {iniciar,parar,exportar,medida:()=>medida}
}

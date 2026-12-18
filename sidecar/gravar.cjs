// Captura VFR em tempo real no Chrome. Só a página dedicada solicita o início.
// Node 22+, Playwright, Chrome, Python 3.9+, ffmpeg. --montar reaproveita uma captura.
'use strict'
const fs=require('node:fs')
const path=require('node:path')
const assert=require('node:assert/strict')
const {parseArgs}=require('node:util')
const {spawnSync}=require('node:child_process')
const {setTimeout:esperar}=require('node:timers/promises')

async function gravar(url,dest){
 const {chromium}=require('playwright')
 const raiz=new URL(url)
 raiz.search='?captura=1'
 fs.mkdirSync(dest,{recursive:true})
 fs.mkdirSync(path.join(dest,'frames'))
 const indice=path.join(dest,'frames.jsonl'),meta=path.join(dest,'meta.json')
 assert(!fs.existsSync(indice)&&!fs.existsSync(meta),'Captura já existe')
 const b=await chromium.launch({channel:'chrome',headless:true,args:[
  '--mute-audio','--disable-background-timer-throttling','--disable-renderer-backgrounding'
 ]})
 try{
  const p=await b.newPage({viewport:{width:1440,height:900},deviceScaleFactor:1})
  p.on('pageerror',err=>console.error('Página',err.message.slice(0,140)))
  await p.goto(raiz.href,{waitUntil:'domcontentloaded',timeout:25000})
  assert.equal(p.url(),raiz.href)
  await p.waitForFunction(()=>window.palco,null,{timeout:8000})
  // Alguns servidores só enviam o primeiro bloco SSE depois da abertura.
  await p.waitForFunction(()=>window.palco.conectado,null,{timeout:2500}).catch(()=>{})
  const ler=()=>p.evaluate(()=>({...window.palco,t:performance.now()}))
  const inicial=await ler()
  assert.equal(inicial.zero,null,'Reunião já iniciada')
  // Um quadro de espera serve de origem. Nunca adiantar a primeira legenda.
  const pre=await p.screenshot({type:'jpeg',quality:88,timeout:6000})
  const primeiroArquivo='frames/000001.jpg'
  fs.writeFileSync(path.join(dest,primeiroArquivo),pre,{flag:'wx'})
  fs.writeFileSync(indice,JSON.stringify({file:primeiroArquivo,ms:0})+'\n',{flag:'wx'})
  let n=1,falhas=0,primeiro=0,ultimo=0,requisicao=null
  const quadro=async()=>{
   let jpg
   try{jpg=await p.screenshot({type:'jpeg',quality:88,timeout:3500})}
   catch(e){
    if(e.name!=='TimeoutError'||!n)throw e
    falhas++
    return await ler()
   }
   const depois=await ler()
   const ms=depois.t
   if(depois.zero!==null&&ms-depois.zero>=0){
    const t=Math.ceil(ms-depois.zero)
    if(ultimo===null||t>ultimo){
     const file='frames/'+String(++n).padStart(6,'0')+'.jpg'
     fs.writeFileSync(path.join(dest,file),jpg,{flag:'wx'})
     fs.appendFileSync(indice,JSON.stringify({file,ms:t})+'\n')
     ultimo=t
    }
   }
   return depois
  }
  // Só um pedido por captura, mesmo se a resposta se perder.
  const abertura=await ler()
  const iniciar=p.evaluate(async()=>{
   const r=await fetch('/iniciar',{method:'POST',headers:{'X-Oficina':'codex'}})
   if(!r.ok)throw Error('POST /iniciar · HTTP '+r.status)
  }).catch(e=>{requisicao=e})
  while(true){
   const inicio=performance.now()
   const v=await quadro()
   if(v.erro)throw Error(v.erro)
   if(requisicao&&v.zero===null)throw requisicao
   assert(v.zero!==null||v.t-abertura.t<90000,'Sem confirmação de início')
   assert(v.t-abertura.t<900000,'Captura excedeu 15 minutos')
   if(v.fim!==null&&n>=2&&ultimo>=v.fim+220){
    const registro={audio_ms:0,fim_ms:v.fim,resumo_ms:16000,quadros:n,primeiro_ms:primeiro,ultimo_ms:ultimo,
      falhas,eventos:v.eventos}
    fs.writeFileSync(meta,JSON.stringify(registro,null,2)+'\n',{flag:'wx'})
    console.log('Captura encerrada',registro)
    break
   }
   await esperar(Math.max(5,164-(performance.now()-inicio)))
  }
  await Promise.race([iniciar,esperar(800)])
 }finally{await b.close()}
}
function montar(dest){
 // O montador existente preserva os PTS originais e valida a integridade.
 // O áudio WAV é o barramento do servidor. O último quadro fica visível por 16 s.
 const codigo=String.raw`
import sys, os, re, json, wave, tempfile
from pathlib import Path
from hashlib import sha256
sys.path.insert(0,sys.argv[1])
import montar as m
p=Path(sys.argv[2]).resolve()
out=p/'Conselho.mp4'
provas=p/'provas-mp4'
provas.mkdir(exist_ok=True)
meta=json.loads((p/'meta.json').read_text())
audio=p/'audio.wav'
m.check(audio.is_file() and not audio.is_symlink(),'Áudio ausente')
with wave.open(str(audio)) as wav:
    dur=round(wav.getnframes()*1000/wav.getframerate())
    m.check(wav.getnframes()>0 and wav.getnchannels()==1 and wav.getsampwidth()==2,'Formato PCM inválido')
frames=[]
h=sha256()
for s in (p/'frames.jsonl').read_text().splitlines():
    q=json.loads(s)
    file,t=q['file'],m.ms(q['ms'])
    m.check(re.fullmatch(r'frames/[0-9]+[.]jpg',file) and (p/file).resolve().parent==p/'frames','Quadro inválido')
    m.check(t>=0 and (not frames or t>frames[-1][0]),'Relógio inconsistente')
    h.update((file+' '+m.digest(p/file)+'\n').encode())
    frames.append((t,file))
m.check(len(frames)==meta['quadros'] and len(frames)>1,'Faltam quadros')
end=round(max(dur,meta['fim_ms'],frames[-1][0])+meta['resumo_ms'])
m.check(0<dur<=end<=1000000 and not out.exists(),'Duração inválida ou destino ocupado')
orig=dict(meta, audio_sha256=m.digest(audio),audio_wav_ms=dur,
          metadados_sha256=m.digest(p/'meta.json'),indice_sha256=m.digest(p/'frames.jsonl'),
          quadros_sha256=h.hexdigest(),duracao_prevista_ms=end,
          intervalo_maximo_ms=max(b[0]-a[0] for a,b in zip(frames,frames[1:])))
if frames[0][0]>0:frames.insert(0,(0,frames[0][1]))
frames.append((end-1,frames[-1][1]))
with tempfile.TemporaryDirectory(dir=p) as tmp:
    video=Path(tmp)/'Conselho.mp4'
    m.render(p,audio,0,frames,end,video)
    r=m.verify(video,frames,end,provas)
    m.check(r['volume_dBFS'].get('max_volume',-100)>-48,'Sem voz na gravação')
    (provas/'verificacao.json').write_text(json.dumps(dict(original=orig,mp4=r),indent=2)+'\n')
    os.link(video,out)
    print(str(out),r['resolucao'],r['duracao_s'],'s',r['sha256'])
`
 const r=spawnSync('python3',['-I','-B','-c',codigo,path.resolve(__dirname,'../protocolo/registro'),dest],{stdio:'inherit'})
 if(r.error)throw r.error
 assert.equal(r.status,0,'Falha ao montar o vídeo')
}
async function main(){
 process.umask(0o077)
 const {values:o}=parseArgs({options:{url:{type:'string'},saida:{type:'string'},montar:{type:'boolean'}}})
 assert(o.saida&&(o.montar||/^http:\/\/127\.0\.0\.1:\d{1,5}\/?$/.test(o.url)),'Use --url http://127.0.0.1:PORTA/ --saida PASTA')
 const dest=path.resolve(o.saida)
 assert(!fs.existsSync(path.join(dest,'Conselho.mp4')),'Vídeo já existe')
 assert.equal(spawnSync('ffmpeg',['-version']).status,0,'ffmpeg ausente')
 if(!o.montar)await gravar(o.url,dest)
 for(let i=0;!fs.existsSync(path.join(dest,'audio.wav'))&&i<100;i++)await esperar(100)
 montar(dest)
}
main().catch(e=>{console.error(e.message);process.exitCode=1})

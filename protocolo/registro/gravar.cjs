// Captura local do palco. Não modifica a conversa nem cria respostas.
'use strict'
const { parseArgs } = require('node:util')
const fs = require('node:fs')
const path = require('node:path')
const assert = require('node:assert/strict')
const {setTimeout: esperar} = require('node:timers/promises')
const uso = 'Use --modo prova|reuniao --url http://127.0.0.1:PORTA/ --saida captura-nova [--visivel]. A execução chama modelos pagos e grava a reunião.'
async function main() {
  const {values:o} = parseArgs({options:{modo:{type:'string'},url:{type:'string'},saida:{type:'string'},visivel:{type:'boolean'}}})
  assert.ok(['prova','reuniao'].includes(o.modo) && o.saida && /^http:\/\/127\.0\.0\.1:\d{1,5}\/?$/.test(o.url),uso)
  const base = new URL(o.url)
  base.search='?palco=1'
  const {chromium} = require('playwright')
  const dest = path.resolve(o.saida)
  process.umask(0o077)
  fs.mkdirSync(dest)
  fs.mkdirSync(path.join(dest,'frames'))
  const b = await chromium.launch({channel:'chrome',headless:!o.visivel,args:[
    '--disable-background-timer-throttling','--disable-renderer-backgrounding',
    '--disable-backgrounding-occluded-windows','--autoplay-policy=no-user-gesture-required',
    ...(o.visivel?[]:['--mute-audio'])
  ]})
  try {
    const p=await b.newPage({viewport:{width:1440,height:900}})
    p.on('pageerror',e=>console.log(e.message.slice(0,120)))
    await p.exposeFunction('observar',e=>fs.appendFileSync(path.join(dest,'eventos.jsonl'),JSON.stringify(e)+'\n'))
    await p.addInitScript(()=>{
      document.addEventListener('oficina:evento',e=>window.observar(e.detail))
      const marcas=[]
      document.addEventListener('oficina:gravacao',e=>{
        const {tipo,id}=e.detail
        if(tipo==='inicio'||tipo==='fim')marcas.push({tipo,id,ms:performance.now()})
      })
      window.__marcasOficina=marcas
    })
    await p.goto(base.href,{waitUntil:'domcontentloaded'})
    assert.equal(p.url(),base.href,'A sala mudou de endereço.')
    const acao=p.locator('#'+o.modo)
    await acao.waitFor({timeout:12000})
    let upload=null, erro=null
    p.on('response',r=>{
      if (r.url()!==base.origin+'/gravar' || r.request().method()!=='POST')return
      if (!r.ok() || upload) {erro='Envio de áudio recusado ou repetido.';return}
      upload=r.request().headers()['x-registro']
    })
    const agora=()=>p.evaluate(()=>performance.now())
    const inicio=await agora()
    let n=0
    async function quadro(){
      const file='frames/'+String(++n).padStart(6,'0')+'.jpg'
      const t=await agora()
      const jpeg=await p.screenshot({type:'jpeg',quality:87,timeout:6500})
      const ms=(t+await agora())/2-inicio
      fs.writeFileSync(path.join(dest,file),jpeg,{flag:'wx'})
      fs.appendFileSync(path.join(dest,'frames.jsonl'),JSON.stringify({file,ms})+'\n')
    }
    await quadro()
    await acao.click({timeout:10000})
    while (true) {
      const t=Date.now()
      await quadro()
      const m=await p.evaluate(()=>window.__marcasOficina)
      assert.ok(!erro,erro||'Falha de gravação.')
      const decorrido=await agora()-inicio
      assert.ok(m.length||decorrido<90000,'Sem confirmação de início.')
      assert.ok(decorrido<1800000,'Captura excedeu 30 minutos.')
      if(m.length>1){
        const [a,z]=m
        assert.ok(m.length===2&&a.tipo==='inicio'&&z.tipo==='fim'&&a.ms<z.ms,'Marcas de tempo inconsistentes.')
        const cauda=decorrido+inicio-z.ms
        assert.ok(cauda<60000,'Áudio não confirmado pelo servidor local.')
        if(upload && cauda>2000){
          assert.ok(/^[a-zA-Z0-9_-]{1,100}$/.test(upload)&&a.id===upload&&z.id===upload,'O áudio pertence a outra sessão.')
          const som=path.resolve(__dirname,'../../live/registros',upload,'voz.webm')
          assert.ok(fs.lstatSync(som).isFile()&&fs.statSync(som).size>0,'Áudio não disponível.')
          fs.copyFileSync(som,path.join(dest,'audio.webm'),fs.constants.COPYFILE_EXCL)
          const meta={id:upload,modo:o.modo,n,audio_ms:a.ms-inicio,fim_ms:z.ms-inicio}
          fs.writeFileSync(path.join(dest,'meta.json'),JSON.stringify(meta),{flag:'wx'})
          console.log('Captura concluída',meta)
          break
        }
      }
      await esperar(Math.max(5,195-Date.now()+t))
    }
  } finally { await b.close() }
}
main().catch(e=>{console.error(e.message);process.exitCode=1})

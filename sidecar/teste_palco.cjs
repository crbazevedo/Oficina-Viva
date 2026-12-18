// Exercita somente o fluxo da UI e do gravador, com eventos de teste e um tom local.
'use strict'
const {chromium}=require('playwright')
const fs=require('node:fs')
const os=require('node:os')
const path=require('node:path')
const http=require('node:http')
const {spawn,execFileSync}=require('node:child_process')
const {once}=require('node:events')
const assert=require('node:assert/strict')
const {setTimeout:esperar}=require('node:timers/promises')
async function main(){
 const d=fs.mkdtempSync(path.join(process.env.TMPDIR||os.tmpdir(),'teste-palco-'))
 const audio=path.join(d,'audio.wav')
 let inicio=0,ouvintes=[],dados=[],acionamentos=0,buscas=0
 const enviar=(r,n,e)=>r.write('id: '+n+'\ndata: '+JSON.stringify({...e,ms_agora:Date.now()-inicio})+'\n\n')
 function emitir(tipo,ev={}){
  const e={tipo,...ev,ms:Date.now()-inicio}
  dados.push(e)
  for(const r of ouvintes)enviar(r,dados.length,e)
 }
 async function exemplo(){
  inicio=Date.now()
  emitir('inicio',{titulo:'Reunião de demonstração · Teste do painel',contexto:'Ambiente isolado para checar a transmissão de eventos, o relógio das falas, as legendas causais e o encerramento da sessão.',leituras:['produto','chief','engenharia','qualidade']})
  for(const categoria of ['pauta','escuta','fala','negociação','voto','síntese'])emitir('codex',{categoria,autor:'produto'})
  emitir('estado',{autor:'chief',estado:'refletindo'})
  emitir('pedido',{autor:'engenharia'})
  emitir('impressao',{autor:'qualidade'})
  emitir('fala',{autor:'produto',turno:1,duracao_ms:1400,arquivo:'001.wav'})
  await esperar(1400)
  emitir('fim_fala',{autor:'produto',turno:1})
  emitir('legenda',{autor:'produto',texto:'Uma legenda de teste visível apenas depois que a frase chega ao fim.'})
  emitir('concessao',{autor:'engenharia'})
  emitir('fala',{autor:'engenharia',turno:2,duracao_ms:1450,arquivo:'002.wav'})
  await esperar(1450)
  emitir('fim_fala',{autor:'engenharia',turno:2})
  emitir('legenda',{autor:'engenharia',texto:'Segunda fala registrada.'})
  emitir('consulta',{turno:2})
  emitir('voto',{autor:'engenharia',voto:'ressalva'})
  emitir('reabertura',{turno:2,autor:'chief'})
  emitir('consulta',{turno:3})
  emitir('voto',{autor:'qualidade',voto:'sim'})
  emitir('fim',{decisao:'Resultado fictício para avaliar larguras de tela.',resumo:'A comparação é entre a linha do tempo e os sinais recebidos pelo navegador durante uma gravação local. Nenhuma chamada externa.',proximo:'Conferir a legibilidade e o tamanho dos quadros nas três larguras.',status:'Teste da interface',metricas:{turnos:2,chamadas:6}})
 }
 execFileSync('ffmpeg',['-loglevel','error','-f','lavfi','-i','sine=frequency=220:duration=2.85','-ar','24000',audio])
 const srv=http.createServer((q,r)=>{
  const url=q.url.split('?')[0]
  if(url==='/eventos'){
   r.writeHead(200,{'Content-Type':'text/event-stream'});r.write(':o\n\n')
   ouvintes.push(r);dados.forEach((x,i)=>enviar(r,i+1,x))
  }else if(url==='/iniciar'&&q.method==='POST'&&q.headers['x-oficina']==='codex'){
    acionamentos++
    r.end('{}')
    exemplo().catch(console.error)
  }else if(url==='/'){
   r.setHeader('Content-Type','text/html; charset=utf-8');r.end(fs.readFileSync(path.join(__dirname,'palco.html')))
  }else if(url==='/capa.jpg')r.end(fs.readFileSync(path.join(__dirname,'../live/capa.jpg')))
  else if(url.startsWith('/audio/')){buscas++;r.end(fs.readFileSync(audio))}
  else{r.statusCode=404;r.end()}
 })
 srv.listen(0,'127.0.0.1');await once(srv,'listening')
 const b=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']})
 try{
  const url='http://127.0.0.1:'+srv.address().port
  const p=await b.newPage({viewport:{width:1440,height:900}})
  const erros=[]
  p.on('pageerror',e=>erros.push(e.message))
  await p.goto(url)
  await p.locator('#som').click()
  const filme=spawn(process.execPath,[path.join(__dirname,'gravar.cjs'),'--url',url,'--saida',d],{stdio:'inherit'})
  const encerramento=once(filme,'close')
  await p.waitForFunction(()=>window.palco.zero!==null,null,{timeout:9000})
  await esperar(230)
  assert(!await p.locator('#frase').textContent())
  assert(await p.locator('#pulso i').evaluateAll(lista=>lista.some(k=>parseFloat(k.style.height)>2)))
  await p.waitForFunction(()=>document.querySelector('#frase').textContent.includes('Uma legenda'))
  for(const final of [false,true]){
   if(final)await p.waitForFunction(()=>window.palco.fim!==null)
   for(const width of [1440,390,320]){
    await p.setViewportSize({width,height:900})
    const [w,h]=await p.evaluate(()=>[document.body.scrollWidth,document.body.scrollHeight])
    console.log(width,w,h)
    assert(w<=width)
    if(width===1440)assert(h<=900)
    await p.screenshot({path:path.join(d,width+'-'+final+'.jpg'),fullPage:true})
   }
  }
  assert.equal((await encerramento)[0],0)
  assert.equal(acionamentos,1)
  assert.equal(buscas,4)
  assert.equal(await p.locator('#equipe time').first().textContent(),'00:01')
  assert.equal(await p.locator('#chamadas').textContent(),'6')
  assert.equal(await p.locator('#votos').textContent(),'Bia · Sim')
  assert.equal(await p.locator('#impressoes').textContent(),'1')
  assert.deepEqual(erros,[])
  const v=JSON.parse(fs.readFileSync(path.join(d,'provas-mp4/verificacao.json')))
  assert(v.mp4.duracao_s>18&&v.mp4.duracao_s<23)
  assert(v.mp4.erro_maximo_pts_ms<1)
 }finally{
  await b.close();srv.close()
  if(process.env.GUARDAR_ENSAIO)console.log(d)
  else fs.rmSync(d,{recursive:true,force:true})
 }
}
main().catch(e=>{console.error(e);process.exitCode=1})

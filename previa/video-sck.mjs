// Alternativa EXPLÍCITA de vídeo nativo (ScreenCaptureKit + AVAssetWriter), selecionada em video.mjs
// por OFICINA_GRAVADOR=sck. Substitui somente a aquisição do vídeo:
//  - o único áudio do MP4 continua sendo o audio.webm do mixer da sala;
//  - a montagem final, a medida e a publicação atômica continuam as de video.mjs (FFmpeg);
//  - o contrato {iniciar,parar,exportar,medida} e o aviso video_incompleto são os mesmos;
//  - não há fallback para screenshots: qualquer falha do motor nativo é falha explícita.
import {spawn} from 'node:child_process'
import {lstatSync} from 'node:fs'
import {appendFile,link,lstat,mkdir,unlink} from 'node:fs/promises'
import {isAbsolute,join} from 'node:path'
import {createInterface} from 'node:readline'

// Binário externo, como o FFmpeg: caminho absoluto, arquivo regular do usuário, sem link e sem
// escrita de grupo/outros. Compilado por gravador-macos/build.sh fora da árvore inventariada.
export function binarioNativo(caminho){
 if(typeof caminho!=='string'||!isAbsolute(caminho))throw Error('gravador_bin')
 const s=lstatSync(caminho)
 if(!s.isFile()||s.uid!==process.getuid()||(s.mode&0o022)||!(s.mode&0o100))throw Error('gravador_bin')
 return caminho
}

// Área útil da página dentro da janela, em pontos relativos à janela.
// Só é determinável quando a página NÃO emula o viewport: com emulação (janela.mjs atual, 1360×820)
// a área visível difere do viewport e o recorte cortaria a página sem aviso. Recusa explícita.
export async function geometria(page){
 if(page.viewportSize()!==null)throw Error('geometria_emulada')
 const g=await page.evaluate(()=>({ow:outerWidth,oh:outerHeight,iw:innerWidth,ih:innerHeight}))
 const borda=(g.ow-g.iw)/2,topo=g.oh-g.ih-borda
 if(![borda,topo,g.iw,g.ih].every(Number.isFinite)||borda<0||borda>2||topo<20||topo>200||g.iw<320||g.ih<240)
  throw Error('geometria_invalida')
 return {x:borda,y:topo,w:g.iw,h:g.ih,externa:{w:g.ow,h:g.oh}}
}

// Identidade do Chrome dedicado que o próprio Playwright iniciou: PID do processo do navegador e
// janela da página, ambos pelo CDP. Nunca por pgrep, aplicativo em primeiro plano ou só título.
export async function identidade(page){
 const browser=page.context().browser()
 if(!browser)throw Error('identidade')
 const s=await browser.newBrowserCDPSession()
 try{
  const p=(await s.send('SystemInfo.getProcessInfo')).processInfo.filter(x=>x.type==='browser')
  if(p.length!==1||!Number.isSafeInteger(p[0].id))throw Error('identidade')
  const ps=await page.context().newCDPSession(page)
  let alvo
  try{alvo=(await ps.send('Target.getTargetInfo')).targetInfo}finally{await ps.detach().catch(()=>{})}
  const {bounds}=await s.send('Browser.getWindowForTarget',{targetId:alvo.targetId})
  if(bounds.windowState!=='normal')throw Error('janela_estado')
  return {pid:p[0].id,janela:bounds,titulo:await page.title(),url:page.url()}
 }finally{await s.detach().catch(()=>{})}
}

export function gravadorNativo(page,pasta,alertar,{ff,conferir,espaco,MAX_MS,MAX_BYTES,bin,opcoes={}}){
 const {fps=30,kbps=4000,modalidade='janela',preparoMs=20000,finalMs=90000,vigiaMs=250,
  geometria:geo=geometria,identidade:ident=identidade}=opcoes
 const dir=join(pasta,'nativo'),relatorio=join(dir,'relatorio.jsonl')
 let inicio,fim,alarme,vigia,url,medida,saida,finalizado,comecou,helper,falhou=false,terminou=false,dispensado=false
 // START só é enviado se nenhum pedido de parar chegou antes (P0.3). cancelado: parar() depois de iniciar()
 // e antes do START; o helper recebe EOF, nenhum quadro é gravado e o resultado é falha explícita.
 let startEnviado=false,cancelado=false,preparado=false
 const eventos=[]
 let ouvintes=[]
 const relogio=()=>Math.round((performance.now()-(inicio??performance.now()))*1000)/1000
 // Relatório técnico local: apenas metadados de captura, nunca títulos alheios, áudio ou transcrições.
 const anotar=d=>appendFile(relatorio,JSON.stringify(d)+'\n',{mode:0o600}).catch(()=>{})
 function falha(){
  if(!falhou){
   falhou=true
   try{alertar('video_incompleto')}catch{}
  }
  return false
 }
 function receber(ev){
  eventos.push(ev)
  anotar({...ev,node_ms:relogio()})
  if(ev.ev==='FINALIZED')terminou=true
  // Encerramento pedido sem gravação iniciada (sessão terminou antes) não é falha de vídeo.
  if(!dispensado&&(ev.ev==='ERROR'||ev.ev==='SAIDA'&&!terminou))falha()
  for(const o of [...ouvintes])o(ev)
 }
 function aguardar(nome,ms){
  return new Promise((ok,nok)=>{
   const terminal=e=>e.ev==='ERROR'||e.ev==='SAIDA'
   const previo=eventos.find(e=>e.ev===nome||terminal(e))
   if(previo)return previo.ev===nome?ok(previo):nok(Error(previo.codigo||'helper'))
   const t=setTimeout(()=>{sair();nok(Error(nome+'_prazo'))},ms)
   const o=e=>{if(e.ev===nome){sair();ok(e)}else if(terminal(e)){sair();nok(Error(e.codigo||'helper'))}}
   const sair=()=>{clearTimeout(t);ouvintes=ouvintes.filter(x=>x!==o)}
   ouvintes.push(o)
  })
 }
 function enviar(linha){
  if(!helper?.stdin.writable)throw Error('helper')
  anotar({comando:linha,node_ms:relogio()})
  helper.stdin.write(linha+'\n')
 }
 function encerrarHelper(){
  // EOF: o helper aborta, preserva o parcial e sai. Só a instância criada aqui é afetada.
  try{helper?.stdin.end()}catch{}
 }
 // Preparação na criação do gravador (antes do início autorizado): verifica binário, permissão,
 // identidade e geometria e prepara o escritor. Nenhum quadro é capturado antes do START.
 const pronto=(async()=>{
  await mkdir(dir,{mode:0o700})
  await espaco(pasta)
  const g=await geo(page),id=await ident(page)
  if(Math.abs(id.janela.width-g.externa.w)>1||Math.abs(id.janela.height-g.externa.h)>1)throw Error('janela_divergente')
  url=id.url
  const args=['--pid',String(id.pid),'--titulo',id.titulo,
   '--janela',[id.janela.left,id.janela.top,id.janela.width,id.janela.height].join(','),
   '--recorte',[g.x,g.y,g.w,g.h].join(','),'--saida',join(dir,'video.mov'),'--modalidade',modalidade,
   '--fps',String(fps),'--kbps',String(kbps),'--max-ms',String(MAX_MS+5000),'--max-bytes',String(MAX_BYTES)]
  // Pedido de parar antes da criação: não lançar o helper (nenhum processo órfão, nenhuma captura).
  if(dispensado||cancelado)throw Error('cancelado_antes_do_helper')
  helper=spawn(bin,args,{env:{},stdio:['pipe','pipe','ignore']})
  helper.stdin.on('error',()=>{})
  createInterface({input:helper.stdout}).on('line',l=>{
   let ev
   try{ev=JSON.parse(l)}catch{ev={ev:'ERROR',codigo:'protocolo'}}
   if(typeof ev?.ev!=='string')ev={ev:'ERROR',codigo:'protocolo'}
   receber(ev)
  })
  helper.on('error',()=>receber({ev:'SAIDA',codigo:'spawn'}))
  helper.on('exit',(c,s)=>receber({ev:'SAIDA',codigo:'saida_'+(c??s)}))
  return aguardar('PREPARED',preparoMs)
 })()
 pronto.then(()=>{preparado=true},()=>{})
 pronto.catch(e=>{anotar({preparo:String(e.message)});encerrarHelper();if(!dispensado)falha()})
 function parar(){
  if(inicio===undefined){dispensado=true;encerrarHelper();return}
  if(fim!==undefined)return
  clearTimeout(alarme);clearInterval(vigia)
  fim=performance.now()-inicio
  if(!startEnviado){
   // Cancelamento antes do START: nunca enviar START nem STOP depois do pedido de parar.
   cancelado=true
   encerrarHelper()
   falha()
   return
  }
  if(fim>MAX_MS)falha()
  // Parada normal: o START já foi enviado; o STOP sai já, sem esperar o STARTED. Isso garante a ordem dos comandos;
  // se o helper real deixa de capturar quadros depois do pedido não está demonstrado aqui.
  // Sucesso continua exigindo STARTED confirmado e FINALIZED: sem STARTED, FINALIZED é recusado.
  finalizado=comecou.then(()=>{enviar('STOP');return Promise.all([aguardar('STARTED',preparoMs),aguardar('FINALIZED',finalMs)])}).then(([,fin])=>fin)
  finalizado.catch(()=>{encerrarHelper();falha()})
 }
 function iniciar(){
  if(inicio!==undefined||saida)return
  inicio=performance.now()
  if(dispensado){fim=0;falha();return}
  comecou=Promise.reject(Error('nao_iniciado'));comecou.catch(()=>{})
  try{
   alarme=setTimeout(()=>{parar();falha()},MAX_MS)
   const comecar=()=>{
    if(cancelado||dispensado||fim!==undefined)throw Error('cancelado')
    enviar('START');startEnviado=true
   }
   // Helper já pronto: START imediato, para que uma parada logo após o início seja parada normal.
   if(preparado){comecar();comecou=Promise.resolve()}
   else comecou=pronto.then(comecar)
   comecou.catch(()=>{parar();falha()})
   // Navegação, fechamento ou troca de página: o enquadramento deixa de ser confiável.
   vigia=setInterval(()=>{
    if(page.isClosed()||url!==undefined&&page.url()!==url){parar();falha()}
   },vigiaMs)
  }catch{parar();falha()}
 }
 async function montar(){
  parar()
  if(!finalizado)return falha()
  let fin
  try{fin=await finalizado}catch{return falha()}
  await anotar({duracao_ms:fim,quadros:fin.quadros,maior_intervalo_ms:fin.maior_intervalo_ms,
   preenchimento_inicial_ms:fin.preenchimento_inicial_ms,descartes_pressao:fin.descartes_pressao,bytes:fin.bytes})
  if(falhou)return false
  const audio=await lstat(join(pasta,'audio.webm'))
  if(!audio.isFile()||!audio.size||audio.size>MAX_BYTES)return falha()
  const video=await lstat(join(dir,'video.mov'))
  if(!video.isFile()||!video.size||video.size>MAX_BYTES)return falha()
  await espaco(pasta)
  // H.264 nativo sem B-frames copiado; áudio do mixer convertido para AAC, como no caminho atual.
  await ff(pasta,['-protocol_whitelist','file','-f','mov','-i','nativo/video.mov',
   '-protocol_whitelist','file','-f','webm','-i','audio.webm',
   '-map','0:v:0','-map','1:a:0','-map_metadata','-1','-abort_on','empty_output_stream',
   '-c:v','copy','-c:a','aac','-b:a','160k',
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
 // Prontidão para a sessão aguardar antes de autorizar: resolve com PREPARED; rejeita com erro, saída ou prazo.
 return {iniciar,parar,exportar,medida:()=>medida,preparado:()=>pronto.then(()=>true)}
}

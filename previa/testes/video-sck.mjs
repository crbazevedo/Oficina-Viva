// Contrato da alternativa nativa de vídeo, sem tela: helper e FFmpeg simulados.
// Nenhuma janela é aberta, nenhuma captura ocorre e o FFmpeg real não é executado.
import test from 'node:test'
import assert from 'node:assert/strict'
import {execFile} from 'node:child_process'
import {chmod,copyFile,mkdir,mkdtemp,readFile,rm,writeFile,lstat} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {promisify} from 'node:util'
import {gravadorNativo,geometria,binarioNativo} from '../video-sck.mjs'

const exec=promisify(execFile)
const RAIZ=new URL('..',import.meta.url).pathname

// Helper simulado: segue o protocolo PREPARED/START/STARTED/STOP/FINALIZED.
// MODO=normal|erro_gravando|morre_preparo|sem_finalizar|ignora_start|ambigua
function helper(modo){
 return `#!/bin/sh
saida=""; while [ $# -gt 0 ]; do [ "$1" = "--saida" ] && saida="$2"; shift; done
${modo==='morre_preparo'?'exit 2':''}
${modo==='ambigua'?`echo '{"ev":"ERROR","codigo":"janela_ambigua","janelas":2}'; exit 2`:''}
echo '{"ev":"PREPARED"}'
while read -r linha; do
 case "$linha" in
  START) ${modo==='ignora_start'?':':`echo '{"ev":"STARTED"}'`}; echo '{"ev":"PRIMEIRO_QUADRO","atraso_ms":40}'
   ${modo==='erro_gravando'?`echo '{"ev":"ERROR","codigo":"janela_movida_ou_redimensionada"}'; exit 2`:''};;
  STOP) ${modo==='sem_finalizar'?'sleep 5; exit 2':`printf mov > "$saida"; echo '{"ev":"FINALIZED","quadros":3,"maior_intervalo_ms":34,"preenchimento_inicial_ms":40,"descartes_pressao":0,"bytes":3}'; exit 0`};;
 esac
done
echo '{"ev":"ERROR","codigo":"eof_pai"}'; exit 2
`}

// Helper simulado com PORTÃO: só emite PREPARED (READY) quando existir <pasta>/liberar.
// Registra cada comando recebido e cada "quadro" em <pasta>/helper.log, para provar ordem e ausência.
// MODO=normal|erro_apos_start|started_atrasado
function helperPortao(modo){
 return `#!/bin/sh
saida=""; while [ $# -gt 0 ]; do [ "$1" = "--saida" ] && saida="$2"; shift; done
pasta=$(dirname "$(dirname "$saida")"); log="$pasta/helper.log"; gravando=0
# Linha do tempo com hora de parede em ms: prova quem encerrou o helper e quando (EOF do produto x TIMEOUT).
ev="$pasta/helper.eventos"
marca(){ echo "$(/usr/bin/perl -MTime::HiRes=time -e 'printf "%d", time*1000') $1" >> "$ev"; }
echo $$ > "$pasta/helper.pid"; marca "INICIO pid=$$ ppid=$PPID"
trap 'rc=$?; marca "EXIT $rc"' EXIT
echo INICIO >> "$log"
while [ ! -e "$pasta/liberar" ]; do sleep 0.01; done
echo READY >> "$log"; marca READY; echo '{"ev":"PREPARED"}'
# Sem comando nem EOF por 8 s: registra TIMEOUT (nenhum teste o aceita) e sai, para não prender o runner.
while :; do
 read -t 8 -r linha; rc=$?
 if [ $rc -gt 128 ]; then echo TIMEOUT >> "$log"; marca TIMEOUT; exit 3; fi
 [ $rc -ne 0 ] && break
 echo "CMD $linha" >> "$log"; marca "CMD $linha"
 case "$linha" in
  START) gravando=1; echo QUADRO >> "$log"; printf parcial > "$saida"
   ${modo==='started_atrasado'
    ?`( i=0; while [ ! -e "$pasta/liberar_started" ] && [ $i -lt 1000 ]; do sleep 0.01; i=$((i+1)); done; echo STARTED_EMITIDO >> "$log"; marca STARTED_EMITIDO; echo '{"ev":"STARTED"}' ) &`
    :`echo '{"ev":"STARTED"}'`}
   echo '{"ev":"PRIMEIRO_QUADRO","atraso_ms":40}'
   ${modo==='erro_apos_start'?`echo '{"ev":"ERROR","codigo":"stream_interrompido"}'; echo '{"ev":"ENCERRADO","parcial":true,"quadros":1}'; exit 2`:''};;
  STOP) ${modo==='started_atrasado'?'i=0; while [ ! -e "$pasta/liberar_started" ] && [ $i -lt 1000 ]; do sleep 0.01; i=$((i+1)); done; wait; ':''}printf mov > "$saida"; echo '{"ev":"FINALIZED","quadros":3,"maior_intervalo_ms":34,"preenchimento_inicial_ms":40,"descartes_pressao":0,"bytes":3}'; exit 0;;
 esac
done
echo EOF >> "$log"; marca EOF
echo '{"ev":"ERROR","codigo":"eof_pai"}'
[ $gravando = 1 ] && echo '{"ev":"ENCERRADO","parcial":true}'
exit 2
`}

async function preparar(t,modo='normal',{audio=true,opcoes={},page,portao=false}={}){
 const pasta=await mkdtemp(join(tmpdir(),'sck-contrato-'))
 t.after(async()=>{
  // Evidência opcional: copia logs do helper simulado e o relatório antes de apagar a pasta do teste.
  const destino=process.env.SCK_EVIDENCIA
  if(destino){
   const d=join(destino,t.name.replace(/[^a-z0-9]+/gi,'_').slice(0,90))
   await mkdir(d,{recursive:true})
   for(const f of ['helper.log','helper.eventos','helper.pid','nativo/relatorio.jsonl'])
    await copyFile(join(pasta,f),join(d,f.replace('/','_'))).catch(()=>{})
  }
  await rm(pasta,{recursive:true,force:true})
 })
 const bin=join(pasta,'..',`helper-${modo}-${Math.random().toString(36).slice(2)}.sh`)
 await writeFile(bin,portao?helperPortao(modo):helper(modo),{mode:0o700})
 t.after(()=>rm(bin,{force:true}))
 if(audio)await writeFile(join(pasta,'audio.webm'),'webm')
 const avisos=[],chamadas=[]
 page??={url:()=>'http://127.0.0.1/sala',isClosed:()=>false}
 const g=gravadorNativo(page,pasta,a=>avisos.push(a),{
  bin,MAX_MS:720000,MAX_BYTES:512*1024*1024,
  espaco:async()=>{},
  ff:async(cwd,args)=>{chamadas.push(args);await writeFile(join(cwd,'integral.parcial.mp4'),'mp4',{flag:'wx'})},
  conferir:async()=>({video_ms:1000,audio_ms:1000,sincronia:'dentro_da_tolerancia'}),
  opcoes:{vigiaMs:20,preparoMs:3000,finalMs:1500,
   geometria:async()=>({x:0,y:87,w:1000,h:513,externa:{w:1000,h:600}}),
   identidade:async()=>({pid:4242,janela:{left:10,top:40,width:1000,height:600},titulo:'Sala',url:'http://127.0.0.1/sala'}),
   ...opcoes}})
 // Teste que falhe no meio não deixa vigilância nem helper ativos (parar é idempotente).
 t.after(()=>{try{g.parar()}catch{}})
 return {g,pasta,avisos,chamadas}
}
const esperar=ms=>new Promise(r=>setTimeout(r,ms))
const liberar=pasta=>writeFile(join(pasta,'liberar'),'')
const lerLog=async pasta=>(await readFile(join(pasta,'helper.log'),'utf8').catch(()=>'')).trim().split('\n').filter(Boolean)
const relatorio=async pasta=>(await readFile(join(pasta,'nativo/relatorio.jsonl'),'utf8').catch(()=>'')).trim().split('\n').filter(Boolean).map(JSON.parse)
async function ate(cond,ms=3000){const fim=Date.now()+ms;while(!(await cond())){if(Date.now()>fim)throw Error('prazo do teste');await esperar(10)}}
const helperSaiu=async pasta=>(await relatorio(pasta)).some(e=>e.ev==='SAIDA')
const nasceu=async pasta=>(await lerLog(pasta)).includes('INICIO')
const WATCHDOG_MS=8000
async function linhaDoTempo(pasta){
 return (await readFile(join(pasta,'helper.eventos'),'utf8')).trim().split('\n').map(l=>{const i=l.indexOf(' ');return {ms:Number(l.slice(0,i)),ev:l.slice(i+1)}})
}
// Exige: EXIT com o código esperado, causa esperada (EOF do produto, STOP ou erro do próprio helper),
// nenhum TIMEOUT, saída a menos de 3 s da ação do produto (bem antes do watchdog) e PID inexistente.
async function saiuPorProduto(pasta,tAcao,{codigo,causa}){
 const lt=await linhaDoTempo(pasta)
 assert(!lt.some(e=>e.ev==='TIMEOUT'),'watchdog não disparou')
 const saida=lt.find(e=>e.ev.startsWith('EXIT '))
 assert(saida,'EXIT registrado');assert.equal(saida.ev,'EXIT '+codigo)
 const c=lt.find(e=>e.ev===causa);assert(c,'causa registrada: '+causa)
 assert(c.ms<=saida.ms,'causa antes do EXIT')
 assert(saida.ms-tAcao<3000&&saida.ms-tAcao<WATCHDOG_MS,`saída ${saida.ms-tAcao} ms após a ação`)
 const pid=Number((await readFile(join(pasta,'helper.pid'),'utf8')).trim())
 assert.throws(()=>process.kill(pid,0),{code:'ESRCH'},'PID '+pid+' não existe mais')
 return {pid,ms:saida.ms-tAcao}
}
const pronto=pasta=>ate(async()=>(await relatorio(pasta)).some(e=>e.ev==='PREPARED'))
// Garante que o caso exercitado passou de fato pelo START (evita passar pelo caminho de cancelamento).
const startSaiu=async pasta=>assert.equal((await relatorio(pasta)).filter(e=>e.comando==='START').length,1,'START enviado uma vez')

test('sck · ciclo completo: só vídeo nativo + audio.webm, publicação atômica e medida',async t=>{
 const {g,pasta,avisos,chamadas}=await preparar(t)
 await pronto(pasta)
 g.iniciar();g.iniciar()
 await esperar(150)
 g.parar();g.parar()
 const p=g.exportar()
 assert.equal(g.exportar(),p,'exportar reutiliza a mesma promessa')
 assert.equal(await p,true)
 assert.deepEqual(avisos,[])
 assert.equal(chamadas.length,1)
 const a=chamadas[0]
 assert(a.includes('nativo/video.mov')&&a.includes('audio.webm'))
 assert.deepEqual(a.slice(a.indexOf('-map'),a.indexOf('-map')+4),['-map','0:v:0','-map','1:a:0'])
 assert.equal(a[a.indexOf('-c:v')+1],'copy')
 assert.equal(await readFile(join(pasta,'integral.mp4'),'utf8'),'mp4')
 await assert.rejects(lstat(join(pasta,'integral.parcial.mp4')))
 assert.equal(g.medida().sincronia,'dentro_da_tolerancia')
 const rel=(await readFile(join(pasta,'nativo/relatorio.jsonl'),'utf8')).trim().split('\n').map(JSON.parse)
 assert.equal(rel.filter(r=>r.comando==='START').length,1,'START enviado uma única vez')
 assert.equal(rel.filter(r=>r.comando==='STOP').length,1,'STOP enviado uma única vez')
})

test('sck · erro do helper durante a gravação: aviso único e exportar=false',async t=>{
 const {g,pasta,avisos,chamadas}=await preparar(t,'erro_gravando')
 await pronto(pasta)
 g.iniciar();await esperar(150);g.parar()
 await startSaiu(pasta)
 assert.equal(await g.exportar(),false)
 assert.deepEqual(avisos,['video_incompleto'])
 assert.equal(chamadas.length,0,'sem montagem de MP4')
})

test('sck · helper morre na preparação: falha explícita, sem fallback',async t=>{
 const {g,avisos,chamadas}=await preparar(t,'morre_preparo')
 await esperar(150)
 g.iniciar();g.parar()
 assert.equal(await g.exportar(),false)
 assert.deepEqual(avisos,['video_incompleto'])
 assert.equal(chamadas.length,0)
})

test('sck · FINALIZED sem STARTED confirmado é recusado (sem sucesso falso)',async t=>{
 const {g,pasta,avisos,chamadas}=await preparar(t,'ignora_start',{opcoes:{preparoMs:500}})
 await ate(async()=>(await relatorio(pasta)).some(e=>e.ev==='PREPARED'))   // START enviado de fato
 g.iniciar();g.parar()
 assert.equal(await g.exportar(),false)
 assert.deepEqual(avisos,['video_incompleto'])
 assert.equal(chamadas.length,0)
})

test('sck · P0.3 STOP antes de READY: zero START/STOP/quadros, falha explícita única',async t=>{
 const {g,pasta,avisos,chamadas}=await preparar(t,'normal',{portao:true})
 await ate(()=>nasceu(pasta))               // helper criado, READY ainda pendente (corrida real)
 const tAcao=Date.now()
 g.iniciar();g.parar()                      // pedido de parar antes de o helper ficar pronto
 await liberar(pasta)                       // READY chega depois do pedido de parar
 await ate(()=>helperSaiu(pasta))
 await saiuPorProduto(pasta,tAcao,{codigo:2,causa:'EOF'})
 const p=g.exportar()
 assert.equal(await p,false)
 g.parar();g.iniciar()                      // idempotência depois do terminal
 assert.equal(g.exportar(),p,'resultado terminal único: mesma promessa')
 assert.deepEqual(avisos,['video_incompleto'],'aviso emitido uma única vez')
 assert.deepEqual(await lerLog(pasta),['INICIO','READY','EOF'],'nenhum comando START ou STOP, nenhum quadro')
 await assert.rejects(lstat(join(pasta,'nativo/video.mov')),'nenhum arquivo de vídeo')
 assert(!(await relatorio(pasta)).some(e=>e.ev==='FINALIZED'||e.comando),'sem FINALIZED e sem comandos')
 assert.equal(chamadas.length,0)
})

test('sck · P0.3 READY antes de parar, sem iniciar: dispensa sem START e sem aviso',async t=>{
 const {g,pasta,avisos}=await preparar(t,'normal',{portao:true})
 await liberar(pasta);await pronto(pasta)   // READY = PREPARED recebido pelo adaptador, não o log do helper
 const tAcao=Date.now()
 g.parar()
 await ate(()=>helperSaiu(pasta))
 await saiuPorProduto(pasta,tAcao,{codigo:2,causa:'EOF'})
 g.iniciar()                                // início depois da dispensa não grava
 assert.equal(await g.exportar(),false)
 assert.deepEqual(await lerLog(pasta),['INICIO','READY','EOF'])
 assert.deepEqual(avisos,['video_incompleto'],'iniciar após a dispensa é falha explícita')
})

test('sck · P0.3 parar antes de READY sem iniciar: zero START, sem aviso (sessão encerrada antes)',async t=>{
 const {g,pasta,avisos}=await preparar(t,'normal',{portao:true})
 await ate(()=>nasceu(pasta))
 const tAcao=Date.now()
 g.parar()
 await liberar(pasta)
 await ate(()=>helperSaiu(pasta))
 await saiuPorProduto(pasta,tAcao,{codigo:2,causa:'EOF'})
 assert.deepEqual(await lerLog(pasta),['INICIO','READY','EOF'])
 assert.deepEqual(avisos,[])
})

test('sck · P0.3 parar antes de o helper ser criado, sem iniciar: nenhum helper, sem aviso, sem órfão',async t=>{
 const {g,pasta,avisos}=await preparar(t,'normal',{portao:true})
 g.parar()                                  // antes de qualquer etapa assíncrona da preparação
 await liberar(pasta)
 await esperar(300)
 assert.deepEqual(await lerLog(pasta),[],'helper não é lançado')
 await assert.rejects(lstat(join(pasta,'helper.pid')),'nenhum processo de helper existiu')
 assert(!(await relatorio(pasta)).some(e=>e.ev||e.comando),'nenhum evento nem comando')
 assert.deepEqual(avisos,[])
})

test('sck · P0.3 iniciar+parar antes de o helper ser criado: nenhum helper, falha explícita única',async t=>{
 const {g,pasta,avisos}=await preparar(t,'normal',{portao:true})
 g.iniciar();g.parar()
 await liberar(pasta)
 const p=g.exportar()
 assert.equal(await p,false)
 await esperar(300)
 g.parar()
 assert.equal(g.exportar(),p)
 assert.deepEqual(await lerLog(pasta),[],'helper não é lançado: zero START e zero quadros')
 await assert.rejects(lstat(join(pasta,'helper.pid')),'nenhum processo de helper existiu')
 await assert.rejects(lstat(join(pasta,'nativo/video.mov')))
 assert.deepEqual(avisos,['video_incompleto'])
})

test('sck · P0.3 READY → iniciar → parar: finalização normal preservada (START, STOP, FINALIZED)',async t=>{
 const {g,pasta,avisos}=await preparar(t,'normal',{portao:true})
 await liberar(pasta);await pronto(pasta)   // READY = PREPARED recebido pelo adaptador, não o log do helper
 const tAcao=Date.now()
 g.iniciar();g.parar();g.parar()            // parada imediata após o START, repetida
 const p=g.exportar()
 assert.equal(await p,true)
 await ate(()=>helperSaiu(pasta))
 await saiuPorProduto(pasta,tAcao,{codigo:0,causa:'CMD STOP'})
 assert.equal(g.exportar(),p)
 assert.deepEqual(avisos,[])
 assert.deepEqual(await lerLog(pasta),['INICIO','READY','CMD START','QUADRO','CMD STOP'])
 assert.equal((await relatorio(pasta)).filter(e=>e.ev==='FINALIZED').length,1)
})

test('sck · P0.3 STARTED atrasado: STOP sai logo após o pedido de parar, sem esperar o STARTED',async t=>{
 const {g,pasta,avisos}=await preparar(t,'started_atrasado',{portao:true})
 await liberar(pasta);await pronto(pasta)
 g.iniciar()                                // START enviado; o helper segura o STARTED
 await ate(async()=>(await lerLog(pasta)).includes('CMD START'))
 const tAcao=Date.now()
 g.parar()
 // O STOP precisa chegar ao helper enquanto o STARTED ainda está retido (ordem de comandos no simulador; não prova a captura do helper real).
 await ate(async()=>(await lerLog(pasta)).includes('CMD STOP'),1500)
 assert(!(await lerLog(pasta)).includes('STARTED_EMITIDO'),'STOP chegou antes do STARTED')
 await writeFile(join(pasta,'liberar_started'),'')
 const p=g.exportar()
 assert.equal(await p,true,'fluxo normal preservado quando o STARTED chega')
 assert.equal(g.exportar(),p)
 assert.deepEqual(avisos,[])
 await ate(()=>helperSaiu(pasta))
 await saiuPorProduto(pasta,tAcao,{codigo:0,causa:'CMD STOP'})
 assert.deepEqual(await lerLog(pasta),['INICIO','READY','CMD START','QUADRO','CMD STOP','STARTED_EMITIDO'])
 assert.equal((await relatorio(pasta)).filter(e=>e.ev==='FINALIZED').length,1)
})

test('sck · P0.3 iniciar durante a preparação e parada normal depois do READY',async t=>{
 const {g,pasta,avisos}=await preparar(t,'normal',{portao:true})
 await ate(()=>nasceu(pasta))               // helper criado, READY pendente
 g.iniciar()                                // início autorizado durante a preparação
 await liberar(pasta)
 await ate(async()=>(await lerLog(pasta)).includes('CMD START'))   // START enviado quando o READY chega
 const tAcao=Date.now()
 g.parar()
 const p=g.exportar()
 assert.equal(await p,true)
 assert.equal(g.exportar(),p)
 assert.deepEqual(avisos,[])
 await ate(()=>helperSaiu(pasta))
 await saiuPorProduto(pasta,tAcao,{codigo:0,causa:'CMD STOP'})
 assert.deepEqual(await lerLog(pasta),['INICIO','READY','CMD START','QUADRO','CMD STOP'])
 assert.equal((await relatorio(pasta)).filter(e=>e.ev==='FINALIZED').length,1)
})

test('sck · P0.3 erro após START: parcial preservado, sem FINALIZED, aviso único, idempotente',async t=>{
 const {g,pasta,avisos,chamadas}=await preparar(t,'erro_apos_start',{portao:true})
 await liberar(pasta);await pronto(pasta)   // READY = PREPARED recebido pelo adaptador, não o log do helper
 const tAcao=Date.now()
 g.iniciar()
 await ate(()=>helperSaiu(pasta))
 await saiuPorProduto(pasta,tAcao,{codigo:2,causa:'CMD START'})   // o próprio helper falhou após o START
 g.parar();g.parar()
 const p=g.exportar()
 assert.equal(await p,false)
 assert.equal(g.exportar(),p)
 assert.deepEqual(avisos,['video_incompleto'])
 assert.deepEqual(await lerLog(pasta),['INICIO','READY','CMD START','QUADRO'],'nenhum STOP depois do erro')
 assert.equal(await readFile(join(pasta,'nativo/video.mov'),'utf8'),'parcial','parcial preservado')
 const rel=await relatorio(pasta)
 assert(!rel.some(e=>e.ev==='FINALIZED'),'nunca FINALIZED em erro')
 assert(rel.some(e=>e.ev==='ENCERRADO'&&e.parcial===true))
 assert.equal(chamadas.length,0)
})

test('sck · finalização sem resposta no prazo: falha explícita',async t=>{
 const {g,pasta,avisos}=await preparar(t,'sem_finalizar')
 await pronto(pasta)
 g.iniciar();await esperar(100);g.parar()
 await startSaiu(pasta)
 assert.equal(await g.exportar(),false)
 assert.deepEqual(avisos,['video_incompleto'])
})

test('sck · geometria emulada recusada na preparação (janela.mjs atual)',async t=>{
 const {g,avisos}=await preparar(t,'normal',{opcoes:{geometria}})
 await esperar(100)
 assert.deepEqual(avisos,['video_incompleto'])
 g.iniciar();g.parar()
 assert.equal(await g.exportar(),false)
 assert.deepEqual(avisos,['video_incompleto'],'aviso emitido uma única vez')
})

test('sck · sessão encerrada antes do início não acusa falha de vídeo',async t=>{
 const {g,avisos}=await preparar(t)
 await esperar(100)
 g.parar()
 await esperar(150)
 assert.deepEqual(avisos,[])
})

test('sck · navegação da página durante a gravação interrompe com falha',async t=>{
 let url='http://127.0.0.1/sala'
 const page={url:()=>url,isClosed:()=>false}
 const {g,pasta,avisos}=await preparar(t,'normal',{page})
 await pronto(pasta)
 g.iniciar();await esperar(100)
 await startSaiu(pasta)
 url='about:blank'
 await esperar(100)
 assert.equal(await g.exportar(),false)
 assert.deepEqual(avisos,['video_incompleto'])
})

test('sck · integral.mp4 preexistente não é sobrescrito',async t=>{
 const {g,pasta,avisos}=await preparar(t)
 await writeFile(join(pasta,'integral.mp4'),'ANTERIOR')
 await pronto(pasta)
 g.iniciar();await esperar(100);g.parar()
 await startSaiu(pasta)
 assert.equal(await g.exportar(),false)
 assert.equal(await readFile(join(pasta,'integral.mp4'),'utf8'),'ANTERIOR')
 assert.deepEqual(avisos,['video_incompleto'])
})

test('sck · audio.webm ausente: sem MP4',async t=>{
 const {g,pasta,avisos,chamadas}=await preparar(t,'normal',{audio:false})
 await pronto(pasta)
 g.iniciar();await esperar(100);g.parar()
 await startSaiu(pasta)
 assert.equal(await g.exportar(),false)
 assert.equal(chamadas.length,0)
 assert.deepEqual(avisos,['video_incompleto'])
})

test('sck · geometria() exige janela sem emulação e medidas coerentes',async()=>{
 const pg=(v,m)=>({viewportSize:()=>v,evaluate:async()=>m})
 await assert.rejects(geometria(pg({width:1360,height:820},{})),/geometria_emulada/)
 assert.deepEqual(await geometria(pg(null,{ow:1000,oh:600,iw:1000,ih:513})),
  {x:0,y:87,w:1000,h:513,externa:{w:1000,h:600}})
 await assert.rejects(geometria(pg(null,{ow:1000,oh:600,iw:1000,ih:600})),/geometria_invalida/)
})

test('sck · seleção explícita em video.mjs: valor inválido e binário inválido interrompem',async t=>{
 const node=process.execPath
 const carregar=env=>exec(node,['-e',`import('${RAIZ}video.mjs').then(()=>console.log('ok'))`],{env:{PATH:'/usr/bin:/bin',...env}})
 assert.equal((await carregar({})).stdout.trim(),'ok')
 await assert.rejects(carregar({OFICINA_GRAVADOR:'screenshots'}),/gravador_desconhecido/)
 await assert.rejects(carregar({OFICINA_GRAVADOR:'sck'}),/gravador_bin/)
 await assert.rejects(carregar({OFICINA_GRAVADOR:'sck',OFICINA_GRAVADOR_BIN:'relativo'}),/gravador_bin/)
 const pasta=await mkdtemp(join(tmpdir(),'sck-bin-'));t.after(()=>rm(pasta,{recursive:true,force:true}))
 const b=join(pasta,'g');await writeFile(b,'#!/bin/sh\n',{mode:0o700})
 assert.equal(binarioNativo(b),b)
 await chmod(b,0o722)
 assert.throws(()=>binarioNativo(b),/gravador_bin/)
 await chmod(b,0o700)
 assert.equal((await carregar({OFICINA_GRAVADOR:'sck',OFICINA_GRAVADOR_BIN:b})).stdout.trim(),'ok')
})

test('janela · opção B: viewport nativo só no modo sck; demais modos mantêm 1360×820 emulado',async()=>{
 const {viewport}=await import('../janela.mjs')
 assert.equal(viewport('sck'),null)
 assert.deepEqual(viewport(''),{width:1360,height:820})
 assert.deepEqual(viewport(),{width:1360,height:820})   // ambiente do teste sem OFICINA_GRAVADOR
})

test('sck · balão ainda aberto (janela_ambigua): preparo recusado, nenhum START, falha explícita única',async t=>{
 const {g,pasta,avisos,chamadas}=await preparar(t,'ambigua')
 await ate(async()=>(await relatorio(pasta)).some(e=>e.ev==='ERROR'))
 g.iniciar();g.parar()
 assert.equal(await g.exportar(),false)
 assert.deepEqual(avisos,['video_incompleto'])
 assert.equal(chamadas.length,0)
 const r=await relatorio(pasta)
 assert.equal(r.find(e=>e.ev==='ERROR').codigo,'janela_ambigua')
 assert.equal(r.filter(e=>e.comando).length,0,'nenhum comando START/STOP enviado')
})

// Pausa do operador no iniciar.py (modo SCK): executada com Popen, terminal e conferência simulados.
const PY_PAUSA=String.raw`
import builtins, json, os, sys
sys.path.insert(0, sys.argv[1])
import iniciar
cenario = sys.argv[2]; eventos = []
respostas = iter(['RECIBO35B', '' if cenario == 'prosseguir' else 'c'])
def entrada(msg=''):
    r = next(respostas); eventos.append(['input', msg[:22], r]); return r
builtins.input = entrada
builtins.print = lambda *a, **k: eventos.append(['print', ' '.join(map(str, a))])
iniciar.os.isatty = lambda i: True
iniciar.conferir = lambda: 'd'
le, es = os.pipe()
if cenario != 'cancelar': os.write(es, b'SOLICITAR\n')
class Proc:
    def __init__(self, *a, **k):
        eventos.append(['popen']); self.stdout = os.fdopen(le, 'rb'); self.stdin = open(os.devnull, 'wb'); self.vivo = True
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def poll(self): return None if self.vivo else 0
    def terminate(self): eventos.append(['terminate']); self.vivo = False
    def wait(self, timeout=None): return 0
    def kill(self): eventos.append(['kill'])
iniciar.subprocess.Popen = Proc
motor = {} if cenario == 'outro_modo' else dict(OFICINA_GRAVADOR='sck', OFICINA_GRAVADOR_BIN='/x')
try:
    iniciar.iniciar('node', 'ffmpeg', 'd', motor); fim = 'retornou'
except ValueError as e:
    fim = str(e)
sys.stdout.write(json.dumps(dict(eventos=eventos, fim=fim)))
`
async function pausa(cenario){
 const {stdout}=await promisify(execFile)('/usr/bin/python3',['-I','-S','-B','-c',PY_PAUSA,new URL('..',import.meta.url).pathname,cenario])
 return JSON.parse(stdout)
}
const tipos=r=>r.eventos.map(e=>e[0]==='print'?(e[1].startsWith('Clique')?'clique':e[1].startsWith('Na janela')?'aviso_balao':'print'):e[0]==='input'?(e[1].startsWith('Balão')?'input:pausa':'input:recibo'):e[0])

test('iniciar.py · pausa SCK: prosseguir só depois de abrir a janela; clique em Reunião Live só após confirmar',async()=>{
 const r=await pausa('prosseguir')
 const t=tipos(r)
 assert.ok(t.indexOf('popen')<t.indexOf('aviso_balao'),'janela aberta antes da pausa')
 assert.ok(t.indexOf('aviso_balao')<t.indexOf('input:pausa')&&t.indexOf('input:pausa')<t.indexOf('clique'),'instrução de clique só após confirmar')
 const clique=r.eventos.find(e=>e[0]==='print'&&e[1].startsWith('Clique'))[1]
 assert.match(clique,/prazo total de 3 min começou na inicialização e inclui a abertura da sala e esta pausa/)
 assert.doesNotMatch(clique,/em até 3 min/,'não promete 3 min novos')
 assert.ok(r.eventos.some(e=>e[0]==='print'&&/prazo total de 3 min .* já está correndo/.test(e[1])),'aviso do prazo na pausa')
 assert.equal(r.fim,'Reserva inválida.')   // seguiu até ler SOLICITAR; parou na verificação da reserva (sem execucao/ no teste)
 assert.ok(t.includes('terminate'))
})

test('iniciar.py · pausa SCK: cancelar encerra a sala antes da reserva, sem instrução de clique',async()=>{
 const r=await pausa('cancelar')
 const t=tipos(r)
 assert.equal(r.fim,'Cancelado pelo operador antes da reserva.')
 assert.ok(!t.includes('clique'))
 assert.deepEqual(t.slice(t.indexOf('popen')),['popen','aviso_balao','print','print','input:pausa','terminate'])
})

test('iniciar.py · outros modos: sem pausa, instrução de clique antes de abrir a sala (inalterado)',async()=>{
 const r=await pausa('outro_modo')
 const t=tipos(r)
 assert.ok(!t.includes('aviso_balao')&&!t.includes('input:pausa'))
 assert.ok(t.indexOf('clique')<t.indexOf('popen'))
 assert.equal(r.eventos.find(e=>e[0]==='print'&&e[1].startsWith('Clique'))[1],'Clique em Reunião Live em até 3 min. Não recarregue. Mantenha o terminal aberto.')
})


// P0: a sessão aguarda o preparo do vídeo nativo antes de autorizar (sem SOLICITAR em falha/prazo/cancelamento).
// Sessão real (sessao.mjs) com socket, motor e autorização simulados; gravador real com helper simulado.
async function sessaoSim(t,{modo='normal',portao=true,preparoMs=3000,gravador}={}){
 const raiz=await mkdtemp(join(tmpdir(),'sck-sessao-')),pasta=join(raiz,'execucao')
 t.after(()=>rm(raiz,{recursive:true,force:true}))
 const bin=join(raiz,'helper.sh')
 await writeFile(bin,portao?helperPortao(modo):helper(modo),{mode:0o700})
 const {EventEmitter}=await import('node:events')
 const {ligar}=await import('../sessao.mjs')
 const sock=new EventEmitter();sock.readyState=1
 const enviados=[];sock.send=s=>enviados.push(JSON.parse(s))
 const ordem=[],finais=[],avisos=[]
 const page={url:()=>'http://127.0.0.1/sala',isClosed:()=>false}
 const fabrica=gravador??(aviso=>{const g=gravadorNativo(page,pasta,a=>{avisos.push(a);aviso(a)},{
  bin,MAX_MS:720000,MAX_BYTES:512*1024*1024,espaco:async()=>{},ff:async()=>{throw Error('ff proibido')},conferir:async()=>({}),
  opcoes:{vigiaMs:20,preparoMs,finalMs:1500,
   geometria:async()=>({x:0,y:87,w:1000,h:513,externa:{w:1000,h:600}}),
   identidade:async()=>({pid:4242,janela:{left:10,top:40,width:1000,height:600},titulo:'Sala',url:'http://127.0.0.1/sala'})}})
  t.after(()=>{try{g.parar()}catch{}});return g})
 const sessao=ligar({socket:sock,pasta,contexto:{id:'sala-teste',instrucoes:{},reflexoes:{}},
  motor:{fechar(){},post(){throw Error('motor proibido')}},
  autorizar:async()=>{ordem.push(['SOLICITAR',Date.now()]);return {fechar(){ordem.push(['api_fechar'])},abrir(){throw Error('proibido')},pedir(){throw Error('proibido')}}},
  video:aviso=>{ordem.push(['gravador'],);return fabrica(aviso)},aoFinal:ok=>finais.push(ok)})
 // Encerrar a sessão ao fim do teste: limpa o limite de 12 min e dispensa o helper (sem processo preso).
 t.after(()=>sessao.fechar())
 const reservar=()=>sock.emit('message',Buffer.from(JSON.stringify({op:'autorizar',id:1})))
 const resposta=()=>enviados.find(m=>m.op==='resposta'&&m.id===1)
 return {pasta,sock,enviados,ordem,finais,avisos,reservar,resposta}
}
const solicitou=o=>o.some(e=>e[0]==='SOLICITAR')

test('sessão · SCK: SOLICITAR só depois do PREPARED; reserva concluída normalmente',async t=>{
 const s=await sessaoSim(t)
 s.reservar()
 await ate(()=>nasceu(s.pasta))
 await esperar(300)
 assert.equal(solicitou(s.ordem),false,'sem SOLICITAR enquanto o preparo está pendente')
 const tLiberar=Date.now();await liberar(s.pasta)
 await ate(()=>s.resposta())
 assert.deepEqual(s.resposta(),{op:'resposta',id:1,resultado:true})
 const prep=(await readFile(join(s.pasta,'helper.eventos'),'utf8')).split('\n').find(l=>l.endsWith(' READY'))
 assert.ok(Number(prep.split(' ')[0])<=s.ordem.find(e=>e[0]==='SOLICITAR')[1],'READY antes do SOLICITAR')
 assert.ok(s.ordem.find(e=>e[0]==='SOLICITAR')[1]>=tLiberar)
 assert.deepEqual(s.finais,[])
})

test('sessão · SCK: preparo recusado (janela_ambigua) aborta sem SOLICITAR, resposta de erro e final falho',async t=>{
 const s=await sessaoSim(t,{modo:'ambigua',portao:false})
 s.reservar()
 await ate(()=>s.finais.length>0)
 assert.equal(solicitou(s.ordem),false)
 assert.deepEqual(s.resposta(),{op:'resposta',id:1,erro:true})
 assert.deepEqual(s.finais,[false])
 assert.deepEqual(s.avisos,['video_incompleto'])
 assert.ok(s.enviados.some(m=>m.op==='falha'&&m.codigo==='video_incompleto'))
 assert.equal((await relatorio(s.pasta)).find(e=>e.ev==='ERROR').codigo,'janela_ambigua')
})

test('sessão · SCK: prazo de preparo esgotado aborta sem SOLICITAR',async t=>{
 const s=await sessaoSim(t,{preparoMs:300})
 s.reservar()
 await ate(()=>s.finais.length>0)
 assert.equal(solicitou(s.ordem),false)
 assert.deepEqual(s.resposta(),{op:'resposta',id:1,erro:true})
 assert.deepEqual(s.finais,[false])
 assert.ok((await relatorio(s.pasta)).some(e=>e.preparo==='PREPARED_prazo'))
 await liberar(s.pasta)            // o helper simulado sai pelo EOF já enviado pelo produto
 await ate(()=>helperSaiu(s.pasta))
 await esperar(100)
 assert.equal(solicitou(s.ordem),false,'PREPARED tardio não autoriza')
})

test('sessão · SCK: cancelamento (sala fechada) durante o preparo aborta sem SOLICITAR, mesmo com READY tardio',async t=>{
 const s=await sessaoSim(t)
 s.reservar()
 await ate(()=>nasceu(s.pasta))
 s.sock.readyState=3;s.sock.emit('close')
 assert.deepEqual(s.finais,[false])
 await liberar(s.pasta)
 await ate(()=>helperSaiu(s.pasta))
 await esperar(100)
 assert.equal(solicitou(s.ordem),false)
})

test('sessão · outros modos: gravador sem preparado() autoriza sem esperar (inalterado)',async t=>{
 const s=await sessaoSim(t,{gravador:()=>({iniciar(){},parar(){},exportar:async()=>false})})
 s.reservar()
 await ate(()=>s.resposta())
 assert.deepEqual(s.ordem.map(e=>e[0]),['gravador','SOLICITAR'])
 assert.deepEqual(s.resposta(),{op:'resposta',id:1,resultado:true})
})

import {readFileSync,existsSync,statfsSync} from 'node:fs'
import {fileURLToPath} from 'node:url'
import {criarProvedor} from './provedor.mjs'
import {local} from './local.mjs'
import {janela} from './janela.mjs'
process.umask(0o077)
const pasta=fileURLToPath(new URL('execucao',import.meta.url))
let sala,chrome,usado=false,segredo,terminou=false,fim,saindo=false
async function sair(){
 if(saindo)return
 saindo=true
 segredo?.fill(0)
 const limite=setTimeout(()=>process.exit(1),3000)
 try{sala?.fechar();await chrome?.fechar()}finally{clearTimeout(limite);process.exit(fim===true?0:1)}
}
for(const e of ['SIGTERM','SIGINT','uncaughtException','unhandledRejection'])process.on(e,sair)
if(process.stdin.isTTY||process.stdout.isTTY||process.argv.length!==2||existsSync(pasta))process.exit(1)
const disco=statfsSync('.')
if(disco.bavail*disco.bsize<1400*1024*1024)process.exit(1)
const espera=setTimeout(sair,180000)
const pauta=JSON.parse(readFileSync(new URL('./exemplo/pauta.json',import.meta.url)))
async function autorizar(uso){
 if(usado||saindo)throw Error('reserva')
 usado=true
 clearTimeout(espera)
 process.stdout.write('SOLICITAR\n')
 const partes=[]
 for await(const b of process.stdin)partes.push(b)
 segredo=Buffer.concat(partes)
 for(const b of partes)b.fill(0)
 if(segredo.length<20||segredo.length>512||saindo)throw Error('entrada')
 const api=criarProvedor({fornecer:()=>segredo.toString('ascii'),uso})
 return {...api,fechar(){segredo.fill(0);api.fechar()}}
}
function aoFinal(ok){
 if(terminou||saindo)return
 terminou=true;fim=!!ok
 segredo?.fill(0)
 process.stdout.write(ok?'SALVA\n':'PARCIAL\n')
 if(!usado||chrome.page.isClosed())return void sair()
 setTimeout(sair,20*60000)
}
chrome=await janela()
chrome.page.on('close',()=>{if(!usado||terminou)sair()})
chrome.page.on('crash',sair)
sala=await local({page:chrome.page,pasta,pauta,autorizar,aoFinal})

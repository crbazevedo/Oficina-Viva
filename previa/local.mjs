import {createServer} from 'node:http'
import {randomBytes} from 'node:crypto'
import {fileURLToPath} from 'node:url'
import {readFileSync,createReadStream,statSync} from 'node:fs'
import {join,extname} from 'node:path'
import {once} from 'node:events'
import { WebSocketServer } from 'ws'
import {configurar} from './sala/bancada.js'
import {ligarMotor} from './motor.mjs'
import {ligar} from './sessao.mjs'
import {gravador} from './video.mjs'
const base=fileURLToPath(new URL('sala/',import.meta.url))
const mime={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.css':'text/css'}
const rota=/^\/(?:estilo\.css|(?:audio|continuidade|captura|caudas|bancada|canal|chamado|cliente-real|conferencia|conselho|dialogo|escuta|gemini|impressoes|live|metricas|participantes|reserva-audio|tela)\.js)$/
function servirMidia(req,res,nome,tipo){
 const size=statSync(nome).size
 let start=0,end=size-1
 if(req.headers.range){
  const r=/^bytes=(\d+)-(\d*)$/.exec(req.headers.range)
  start=Number(r?.[1]);end=r?.[2]?Math.min(end,Number(r[2])):end
  if(!r||!Number.isSafeInteger(start)||start>end){res.writeHead(416);res.end();return}
  res.setHeader('Content-Range','bytes '+start+'-'+end+'/'+size)
  res.statusCode=206
 }
 res.setHeader('Content-Type',tipo)
 res.setHeader('Accept-Ranges','bytes')
 res.setHeader('Content-Length',end-start+1)
 const stream=createReadStream(nome,{start,end})
 res.once('close',()=>stream.destroy())
 stream.on('error',()=>res.destroy()).pipe(res)
}
export async function local({page,pasta,pauta,autorizar,aoFinal}){
 let sessao,host,ocupada=false
 const cookie={name:'oficina',value:randomBytes(32).toString('hex'),httpOnly:true,sameSite:'Strict'}
 const autorizado=req=>req.headers.host===host&&req.headers.cookie===cookie.name+'='+cookie.value
 const motor=ligarMotor(pauta,(...args)=>sessao.pedir(...args),c=>sessao?.falhar(c))
 const ctx=await motor.contexto
 if(ctx.minutos!==10||ctx.limiteAvaliacoes!==225){motor.fechar();throw Error('pauta')}
 ctx.id='recibo35b-'+randomBytes(8).toString('hex')
 const config=configurar(ctx,false)
 const servidor=createServer((req,res)=>{
  res.setHeader('Cache-Control','no-store')
  res.setHeader('X-Content-Type-Options','nosniff')
  res.setHeader('Referrer-Policy','no-referrer')
  res.setHeader('Permissions-Policy','camera=(), microphone=(self), display-capture=()')
  res.setHeader('Content-Security-Policy',"default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; connect-src 'self' ws://"+host+"; style-src 'self' 'unsafe-inline'; object-src 'none'")
  const json=x=>{res.setHeader('Content-Type','application/json; charset=utf-8');res.end(JSON.stringify(x))}
  const negar=()=>{res.writeHead(404);res.end()}
  if(req.method!=='GET'||!autorizado(req))return negar()
  try{
   const u=req.url
   if(u==='/config')return json(config)
   if(u==='/'||rota.test(u)){
    const nome=u==='/'?'index.html':u.slice(1)
    let b=readFileSync(join(base,nome))
    if(u==='/')b=b.toString().replace('src="/tela.js"','src="/cliente-real.js"')
    res.setHeader('Content-Type',mime[extname(nome)])
    res.end(b)
    return
   }
   const r=sessao?.registro()
   if(r){
    if(u==='/ultimo')return json(r)
    if(u==='/relatorio/'+r.id)return json(JSON.parse(readFileSync(join(pasta,'indice.json'))))
    if(u==='/audio/'+r.id&&r.audio)return servirMidia(req,res,join(pasta,'audio.webm'),'audio/webm')
    if(u==='/video/'+r.id&&r.video)return servirMidia(req,res,join(pasta,'integral.mp4'),'video/mp4')
   }
   negar()
  }catch{if(!res.headersSent)negar();else res.destroy()}
 })
 const wss=new WebSocketServer({noServer:true,perMessageDeflate:false,maxPayload:10*1024*1024})
 servidor.on('upgrade',(req,s,b)=>{
  if(ocupada||req.url!=='/sala'||!autorizado(req)||req.headers.origin!=='http://'+host)return s.destroy()
  wss.handleUpgrade(req,s,b,socket=>{
   ocupada=true
   sessao=ligar({socket,pasta,contexto:ctx,motor,autorizar,video:aviso=>gravador(page,pasta,aviso),aoFinal})
  })
 })
 servidor.listen(0,'127.0.0.1')
 await once(servidor,'listening')
 host='127.0.0.1:'+servidor.address().port
 const url='http://'+host+'/'
 await page.context().addCookies([{...cookie,url}])
 await page.context().route('**/*',r=>r.request().url().startsWith(url)?r.continue():r.abort())
 await page.goto(url,{timeout:15000})
 await page.locator('#reuniao:enabled').waitFor({timeout:12000})
 return {fechar(){
  sessao?.fechar();motor.fechar()
  for(const c of wss.clients)c.terminate()
  wss.close();servidor.close();servidor.closeAllConnections()
 }}
}

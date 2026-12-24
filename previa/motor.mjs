// O subprocesso recebe a pauta e o retorno das operações, nunca o cabeçalho HTTP.
import {spawn} from 'node:child_process'
import {createInterface} from 'node:readline'
export function ligarMotor(pauta,pedir,falhar){
 const p=spawn('/usr/bin/python3',['-I','-S','-B','-u','motor/worker.py'],{
  cwd:new URL('.',import.meta.url),env:{PATH:'/usr/bin:/bin',LANG:'en_US.UTF-8'},stdio:['pipe','pipe','ignore']})
 const aguardando=new Map()
 let n=0,fim=false
 function fechar(erro=false){
  if(fim)return
  fim=true
  for(const a of aguardando.values())a.reject(Error('motor_encerrado'))
  aguardando.clear()
  p.stdin.destroy()
  p.kill()
  if(erro)falhar('motor_interrompido')
 }
 function enviar(msg){
  if(fim)throw Error('motor_encerrado')
  const linha=JSON.stringify(msg)+'\n'
  if(msg.id!=='init'&&Buffer.byteLength(linha)>262144)throw Error('motor_limite')
  p.stdin.write(linha)
 }
 function post(dados,id=String(++n)){
  return new Promise((resolve,reject)=>{
   enviar({...dados,id})
   aguardando.set(id,{resolve,reject})
  })
 }
 async function ler(linha){
  const m=JSON.parse(linha)
  if(m.rpc){
   const {rpc,operacao,corpo}=m
   let retorno
   try{retorno=await pedir(operacao,corpo,{signal:AbortSignal.timeout(operacao==='decisions'?5000:12000)})}
   catch{retorno={erro:'inconclusivo'}}
   if(fim)return
   // Uma resposta grande demais para o motor só inutiliza a própria consulta.
   try{enviar({rpc,...retorno})}
   catch(e){if(e.message!=='motor_limite')throw e;enviar({rpc,erro:'inconclusivo'})}
   return
  }
  const a=aguardando.get(m.id)
  if(!a)throw Error('motor_id')
  aguardando.delete(m.id)
  if(m.erro)a.reject(Error(m.erro))
  else a.resolve(m.resultado)
 }
 createInterface({input:p.stdout}).on('line',l=>ler(l).catch(()=>fechar(true)))
 for(const e of [p.stdin,p.stdout,p])e.on('error',()=>fechar(true))
 p.on('exit',()=>fechar(true))
 return {contexto:post({pauta},'init'),post:(rota,corpo)=>post({rota,corpo}),fechar:()=>fechar()}
}

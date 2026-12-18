// Teste offline. A coordenação é a do produto. Os recibos de áudio e os modelos são sintéticos.
import {createHash} from 'node:crypto'
import fs from 'node:fs'
const src = name => fs.readFileSync(new URL('./'+name,import.meta.url),'utf8')
const js = src('canal.js')
const definir = new Function(js.slice(js.indexOf('const campos'),js.indexOf('export function conflitoDeAutor'))+';return instrumento')()
const {conduzir} = await import('data:text/javascript;base64,'+Buffer.from(src('dialogo.js')).toString('base64'))
const vozes={produto:'marin', engenharia:'cedar', qualidade:'coral', chief:'ash'}
const cfg={}, modo=process.argv[2]
const teste=modo==='conselho-sintetico'
let tempo=0,rid=0,call=0
const m={eventos:[],canais:{},n:0,minutos:12,fila:[],microfone(){},agora:()=>tempo,
 log(tipo,args){this.eventos.push({tipo,...args,ms:tempo++})},
 async post(url,{entrada}){
  return {origem:'decisions',acao:entrada.hipotese.acao,ms:1,simulacao:true}
 },
 async transmitir(autor,rito){
  const turno=++this.n, c=this.canais[autor], outros=Object.values(this.canais).filter(x=>x!==c)
  this.log('vez',{autor,rito,turno})
  for(const o of outros)o.send({type:'input_audio_buffer.clear'})
  const comando={metadata:{turno:String(turno)},output_modalities:['audio'],tool_choice:'none',max_output_tokens:1100}
  c.log('pedido_voz',{turno,comando})
  const inicio=tempo+4, fim=inicio+510, pico=.2
  const meta=c.retorno('voz',turno,comando)
  tempo=fim+10
  c.log('fala',{turno,rito,pico,...meta,inicio,fim,texto:rito==='consulta'?'Todos concordam?':'Teste <script>throw 1</script> & '+rito})
  for(const o of outros){
   o.send({type:'input_audio_buffer.commit'})
   o.log('recebido',{turno,item:'i'+tempo,pico,bytes:2000,orador:autor})
  }
 }
}
m.log('inicio',{modo:'reuniao',protocolo:teste?5:4})
for(const [id,voz] of Object.entries(vozes)){
 const c=m.canais[id]={
  id:'sess_'+id,contador:0,
  log(tipo,args){m.log(tipo,{autor:id,sessao:this.id,...args})},
  send(dados){this.log('envio',{dados})},
  retorno(operacao,turno,response){
   this.send({type:'response.create',response})
   const meta={resposta:'resp'+ ++rid,tokensAudio:500,saidaAudio:operacao==='voz'?500:0}
   this.log('retorno',{operacao,turno,status:'completed',...meta})
   return meta
  },
  async coordenar(k,turno,estado='aguardar',para='orador',ctx){
   const valor=teste?(k==='preparar'?{pronto:true}:k==='facilitar'?
     {resumo:'R',proximo:'Seguimento',proposta:'P',clara:true,acao:'consultar',movimento:'propor',alvo:0,tese:'Teste'}:
     {acao:turno===1&&id==='engenharia'?'corrigir':turno===2&&id==='produto'?'rever':'ouvir',
       motivo:'Teste',alvo:turno,conteudo:'C',pronta:true,material:false,voto:'concordo',para:'orador'}):
    k==='preparar'?{pronto:true}:k==='reagir'?{
    entendimento:id==='qualidade'&&turno===1&&modo!=='zero'?'falta_dado':'compreendido',acao:'ouvir',
    para:'engenharia',motivo:'Teste'}:k==='resolucao'?{estado:modo,motivo:'Teste'}:{
    acao:'encerrar',resumo:'Teste do resumo',proximo:'Teste da tarefa'}
   const meta=this.retorno(k,turno,{metadata:{turno:k+'-'+ ++this.contador},output_modalities:['text'],tools:[definir(k,ctx,teste?5:4)],
     tool_choice:{type:'function',name:k},max_output_tokens:1536})
   const chamada='call'+ ++call
   this.log('ferramenta',{operacao:k,turno,call:chamada,valor,...meta})
   this.send({type:'conversation.item.create',item:{type:'function_call_output',call_id:chamada,output:JSON.stringify({estado,para})}})
   return valor
  }
 }
 const modelo='gpt-realtime-2.1'
 cfg[id]={model:modelo,instructions:id,audio:{output:{voice:voz}}}
 c.log('sessao',{modelo,voz,hash:createHash('sha256').update(id).digest('hex')})
}
if(teste){
 const {deliberar}=await import('data:text/javascript;base64,'+Buffer.from(src('conselho.js')).toString('base64'))
 await deliberar(m,'engenharia','Exemplo sintético')
}else await conduzir(m,'engenharia')
m.log('encerramento',{ok:true})
process.stdout.write(JSON.stringify({ev:m.eventos,cfg}))

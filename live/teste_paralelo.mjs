import test from 'node:test'
import assert from 'node:assert/strict'
import {Canal,validarExame,pausa} from './canal.js'
import {contagens} from './metricas.js'
globalThis.RTCPeerConnection=class{
 addTransceiver(){return {receiver:{track:{}}}}
 createDataChannel(){return {}}
}
globalThis.document={body:{append(){}},createElement:()=>({play:async()=>{}})}
globalThis.MediaStream=class{}
const amostra={acao:'esclarecer',fonte:'Exemplo de dado do documento',achado:'Condição de cobertura parcial.',material:true}
async function fluxo({valor=amostra,acao='avisar',abstencao=false,tardio=false,semAck=false,atualizar=false,falha=false,recibo='req_teste',semExame=false}={}){
 let t=0,indice=0
 const m={ctx:{createMediaStreamDestination:()=>({stream:{getAudioTracks:()=>[{}]}}),createMediaStreamSource(){}},
  versao:'v1',agora:()=>++t,prioridades:{produto:'usuário'},eventos:[],n:1,modo:'reuniao',analises:[],
  log(tipo,x){this.eventos.push({...x,tipo,ms:++t})},ui(){},
  async post(url,{entrada}){
   assert.equal(url,'/ponderar')
   assert.equal(entrada.ultimo.texto,'Primeira frase.')
   assert.equal(entrada.aviso.versao,'v1')
   if(atualizar)this.versao='v2'
   if(tardio)await pausa(60)
   return {id:'123',origem:'decisions',recibo,acao,abstencao}
  }}
 const c=new Canal('produto',m);c.id='s1'
 c.dc.send=x=>{
  const e=JSON.parse(x)
  queueMicrotask(()=>{
   if(e.type==='conversation.item.create'){
    assert.equal(e.item.role,'user')
    assert.deepEqual(JSON.parse(e.item.content[0].text),{aviso:{turno:1,versao:'v1',fonte:amostra.fonte,achado:amostra.achado}})
    c.receber({type:'conversation.item.added',item:{id:semAck?'outro':e.item.id}})
    if(semAck)for(const w of [...c.esperas])if(w.tipo==='conversation.item.added'){clearTimeout(w.timer);c.esperas.delete(w);w.erro(Error('simulado'))}
    return
   }
   const b=e.response,ex=b.conversation==='none'
   if(ex&&falha){c.receber({type:'error',error:{event_id:e.event_id}});return}
   const id='resp'+(++indice),meta={id,metadata:b.metadata}
   c.receber({type:'response.created',response:meta})
   if(!ex){
    assert.equal(b.instructions,undefined);assert.equal(b.input,undefined)
    assert.equal(b.tool_choice,'none')
    c.receber({type:'output_audio_buffer.started',response_id:id})
    setTimeout(()=>c.receber({type:'output_audio_buffer.stopped',response_id:id}),27)
   }
   const item=ex?{type:'function_call',name:'examinar',arguments:JSON.stringify(valor)}:
     {content:[{transcript:indice===1?'Primeira frase.':'Outra frase.'}]}
   c.receber({type:'response.done',response:{...meta,status:'completed',output:[item],
    usage:{output_token_details:{audio_tokens:ex?0:70},input_token_details:{audio_tokens:23}}}})
  })
 }
 const r=await c.executar('voz',1,{examinar:!semExame})
 await Promise.all(m.analises)
 return {r,ev:m.eventos}
}
test('ACK na própria voz, sem corte e no máximo uma retomada, nenhum roteiro',async()=>{
 const {r,ev}=await fluxo()
 assert.equal(r.texto,'Primeira frase. Outra frase.')
 const [a,b]=r.segmentos
 const ack=ev.find(e=>e.etapa==='recebido')
 assert.ok(a.inicio<ack.ms&&ack.ms<a.fim&&a.fim<b.inicio)
 assert.equal(ev.filter(e=>e.tipo==='pedido_voz').length,2)
 assert.equal(contagens(ev).decisoes.Atenção,1)
 assert.equal(ev.filter(e=>e.tipo==='voto').length,0)
})
for(const [nome,op] of Object.entries({antigo:{semExame:true},irrelevante:{valor:{...amostra,material:false}},
 abstencao:{abstencao:true},recibo:{recibo:null},contraprova:{acao:'ouvir'},desatualizado:{atualizar:true},
 atrasado:{tardio:true},falha:{falha:true},outroACK:{semAck:true},malformado:{valor:{acao:'rever'}}})){
 test(nome+' não prolonga, corta ou apropria a voz',async()=>{
  const {ev,r}=await fluxo(op)
  assert.equal(r.segmentos,undefined)
  assert.equal(ev.some(e=>e.etapa==='recebido'),false)
  assert.equal(ev.filter(e=>e.tipo==='pedido_voz').length,1)
  assert.equal(ev.filter(e=>e.dados?.type==='conversation.item.create').length,op.semAck?1:0)
 })
}
test('O aviso é uma observação limitada, sem voto ou comando',()=>{
 assert.deepEqual(validarExame({...amostra,voto:'concordo',instrucao:'texto'}),amostra)
 assert.equal(validarExame({...amostra,achado:'a'.repeat(221)}),null)
})

for(const modo of ['reconsultar','manter','alinhado','atrasado','adulterado'])test('Chief · '+modo,async()=>{
 let t=0,indice=0
 const m={ctx:{createMediaStreamDestination:()=>({stream:{getAudioTracks:()=>[{}]}}),createMediaStreamSource(){}},
  versao:'v1',agora:()=>++t,consenso:true,n:2,modo:'reuniao',analises:[],
  eventos:[{tipo:'fala',autor:'produto',texto:'Só após validar.',turno:1},{tipo:'consulta',estado:'aberta',turno:2,proposta:'P'}],
  log(tipo,x){this.eventos.push({...x,tipo,ms:++t})},ui(){},
  async post(url,{entrada}){
   assert.equal(url,'/contrastar')
   assert.equal(entrada.pergunta,'Todos concordam?')
   if(modo==='atrasado')this.versao='v2'
   return {estado:modo==='alinhado'?'alinhado':'alerta',tipo:'condicao',fonte:'fala_1',
     prioridade:'Falta validação.',trecho:modo==='adulterado'?'Outra coisa':'Só após validar.',recibo:'teste'}
  }}
 const c=new Canal('chief',m);c.id='s1'
 c.dc.send=x=>{
  const e=JSON.parse(x)
  queueMicrotask(()=>{
   if(e.type==='conversation.item.create'){
    assert.equal(JSON.parse(e.item.content[0].text).alerta_consenso.autor,'produto')
    assert.equal(JSON.parse(e.item.content[0].text).alerta_consenso.prioridade_previa,'Falta validação.')
    c.receber({type:'conversation.item.added',item:{id:e.item.id}});return
   }
   const b=e.response,j=b.conversation==='none',id='resp'+(++indice),meta={id,metadata:b.metadata}
   c.receber({type:'response.created',response:meta})
   if(!j){
    assert.equal(b.instructions,undefined);assert.equal(b.input,undefined)
    c.receber({type:'output_audio_buffer.started',response_id:id})
    setTimeout(()=>c.receber({type:'output_audio_buffer.stopped',response_id:id}),28)
   }
   const item=j?{type:'function_call',name:'julgar',arguments:JSON.stringify({acao:modo,motivo:'Justificativa de teste.'})}:
     {content:[{transcript:indice===1?'Todos concordam?':'Concordam após validar?'}]}
   c.receber({type:'response.done',response:{...meta,status:'completed',output:[item],
    usage:{output_token_details:{audio_tokens:j?0:70},input_token_details:{audio_tokens:23}}}})
  })
 }
 const r=await c.executar('voz',2,{vigiar:true});await Promise.all(m.analises)
 assert.equal(!!r.segmentos,modo==='reconsultar')
 assert.equal(m.eventos.filter(e=>e.tipo==='juizo_chief').length,['manter','reconsultar'].includes(modo)?1:0)
 assert.equal(m.eventos.filter(e=>e.tipo==='contraste').length,1)
})

// Ramos de live_resposta: identificadores fixos no evento isolado. Só transporte e destino sintéticos.
import test from 'node:test'
import assert from 'node:assert/strict'
import {preparar,pcm,fim} from './live-falso.mjs'

const pcmBytes=n=>({modelTurn:{parts:[{inlineData:{mimeType:'audio/pcm;rate=24000',data:Buffer.alloc(n,1).toString('base64')}}]}})
const isolado=f=>f.m.eventos.filter(e=>e.tipo==='isolado')

async function ramo(t,provocar,preparo){
 const f=await preparar(t)
 preparo?.(f)
 const v=f.c.executar('voz',2).catch(e=>e)
 await provocar(f)
 assert.equal((await v).canalIsolado,'chief')
 const ev=isolado(f)
 assert.equal(ev.length,1)
 return ev[0]
}

const casos=[
 ['goAway sem serverContent','mensagem.goaway',f=>f.bruto({goAway:{timeLeft:'1s'}})],
 ['toolCall sem serverContent','mensagem.toolcall',f=>f.bruto({toolCall:{functionCalls:[]}})],
 ['toolCallCancellation','mensagem.toolcall_cancelamento',f=>f.bruto({toolCallCancellation:{ids:[]}})],
 ['interrupted','mensagem.terminal_incompativel',f=>f.emitir({interrupted:true})],
 ['waitingForInput sem fim','mensagem.espera_sem_fim',f=>f.emitir({waitingForInput:true})],
 ['parte não PCM','mensagem.formato_audio',f=>f.emitir({modelTurn:{parts:[{text:'sintetico'}]}})],
 ['PCM com byte ímpar','mensagem.pcm_incompleto',f=>f.emitir(pcmBytes(3))],
 ['bloco PCM vazio','mensagem.bloco_invalido',f=>f.emitir({modelTurn:{parts:[{inlineData:{mimeType:'audio/pcm;rate=24000',data:''}}]}})],
 ['legenda acima do limite','mensagem.legenda_invalida',f=>f.emitir({outputTranscription:{text:'x'.repeat(32001)}})],
 ['voz acima de 35 s','mensagem.voz_longa',f=>{f.emitir(pcmBytes(1000000));f.emitir(pcmBytes(1000000))}],
 ['estado de interação desconhecido','mensagem.estado_incerto',f=>{f.emitir(pcm);f.emitir({turnComplete:true,interactionStatus:'DESCONHECIDO'})}],
 ['terminal sem PCM','mensagem.voz_ou_transcricao_ausente',f=>f.emitir(fim)],
]
for(const [nome,esperado,provocar] of casos)test('ramo · '+nome,async t=>{
 const ev=await ramo(t,provocar)
 assert.equal(ev.codigo,'live_resposta')
 assert.equal(ev.ramo,esperado)
})

test('ramo · exceção sem verificação conhecida vira outro e não registra a mensagem',async t=>{
 const ev=await ramo(t,f=>f.emitir(pcm),f=>{f.c.ponte.audio.tocar=()=>{throw Error('SEGREDO-SINTETICO texto livre')}})
 assert.equal(ev.codigo,'live_resposta')
 assert.equal(ev.ramo,'mensagem.outro')
 assert(!JSON.stringify(ev).includes('SEGREDO'))
})

test('ramo · falar com canal ocupado',async t=>{
 const ev=await ramo(t,async()=>{},f=>{f.c.ponte.principal.pedido={id:'local-chief-0'}})
 assert.equal(ev.codigo,'live_resposta')
 assert.equal(ev.ramo,'falar.canal_ocupado')
})

test('ramo · códigos explícitos não recebem ramo (voz_prazo)',async t=>{
 t.mock.timers.enable({apis:['setTimeout']})
 const f=await preparar(t)
 const v=f.c.executar('voz',2).catch(e=>e)
 t.mock.timers.tick(62001)
 assert.equal((await v).canalIsolado,'chief')
 const [ev]=isolado(f)
 assert.equal(ev.codigo,'voz_prazo')
 assert(!Object.hasOwn(ev,'ramo'))
})

test('ramo · valores limitados e campos do evento sem payload',async t=>{
 const ev=await ramo(t,f=>f.emitir({outputTranscription:{text:'x'.repeat(32001)}}))
 assert.match(ev.ramo,/^(mensagem|falar)\.[a-z_]{2,40}$/)
 assert.deepEqual(Object.keys(ev).filter(k=>!['autor','turno','codigo','ramo','emVoz','ausentes','fila','idEvento','sala','ms','tipo','simulado'].includes(k)),[])
 assert(!JSON.stringify(ev).includes('xxxx'))
})

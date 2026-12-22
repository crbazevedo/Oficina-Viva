// Só transporte e destino sintéticos. Não há player físico nem conexão real.
import test from 'node:test'
import assert from 'node:assert/strict'
import {preparar,pcm,fim} from './live-falso.mjs'
import {cotejar} from '../comparar.mjs'

for(const falta of ['PCM','terminal','ambos'])test('persistente · ausência de '+falta+' não confirma fala',async t=>{
 t.mock.timers.enable({apis:['setTimeout']})
 const f=await preparar(t)
 const v=f.c.executar('voz',2).catch(e=>e)
 if(falta==='PCM')f.emitir(fim)
 if(falta==='terminal')f.emitir(pcm)
 t.mock.timers.tick(62001)
 assert.equal((await v).canalIsolado,'chief')
 f.emitir(fim);f.emitir(pcm)
 assert.equal(f.c.esperas.size,0)
 assert.equal(f.tocados.length,falta==='terminal'?1:0)
 assert(!f.m.eventos.some(e=>e.tipo==='fala'))
})
test('persistente · terminal duplicado e PCM tardio sem pedido, sem reprodução extra',async t=>{
 const f=await preparar(t)
 const v=f.c.executar('voz',2)
 f.emitir(pcm);f.emitir(fim);await v
 f.emitir(fim);f.emitir(pcm)
 assert(f.c.ponte.principal.descartando)
 f.emitir(fim)
 assert(!f.c.ponte.principal.descartando)
 assert.deepEqual(f.tocados,[128])
 assert.equal(f.m.eventos.filter(e=>e.tipo==='reproducao').length,1)
})
test('persistente · Alex interrompe, descarta PCM sem terminal e não espera indefinidamente',async t=>{
 t.mock.timers.enable({apis:['setTimeout']})
 const f=await preparar(t)
 const v=f.c.executar('voz',2).catch(e=>e)
 assert(await f.m.microfone(true))
 assert.equal((await v).motivo,'prioridade_ceo')
 f.emitir(pcm);await f.m.microfone(false)
 const espera=f.c.ponte.aguardarDescarte().catch(e=>e)
 t.mock.timers.tick(2500)
 assert.equal((await espera).motivo,'prazo')
 assert.deepEqual(f.tocados,[])
 assert(f.c.ponte.principal.descartando)
 f.emitir(fim)
 assert(!f.c.ponte.principal.descartando)
})
test('persistente · terminal antigo antes do PCM seguinte falha sem confirmar a nova fala',async t=>{
 const f=await preparar(t)
 const v=f.c.executar('voz',2)
 f.emitir(pcm);f.emitir(fim);await v
 f.m.n=3
 const novo=f.c.executar('voz',3).catch(e=>e)
 f.emitir(fim);f.emitir(pcm)
 assert.equal((await novo).canalIsolado,'chief')
 assert.deepEqual(f.tocados,[128])
})
test('persistente · mesma observação local admite duas origens após despacho',async t=>{
 const executar=async origem=>{
  const f=await preparar(t)
  const a=f.c.executar('voz',2)
  f.emitir(pcm);f.emitir(fim);await a
  f.m.n=3
  const b=f.c.executar('voz',3)
  // A origem pertence somente ao oráculo, nunca ao envelope.
  const antigo=structuredClone(pcm),atual=structuredClone(pcm)
  f.emitir(origem==='A'?antigo:atual);f.emitir(fim);await b
  const r=cotejar(f.logs,f.m.eventos)
  assert.equal(r.estado,'correlacionado') // apenas Node → navegador
  return {chegadas:f.logs.filter(e=>e.estado==='entrada_live').map(({rx,concessao,bytesPcm,fim})=>({rx,concessao,bytesPcm,fim})),
   efetivo:f.tocados,terminais:f.m.eventos.filter(e=>e.tipo==='terminal_live').map(e=>e.identidadeRemota)}
 }
 const a=await executar('A'),b=await executar('B')
 assert.deepEqual(a,b)
 assert.deepEqual(a.terminais,['nao_verificada','nao_verificada'])
 console.log('Observação comum aos dois cenários',JSON.stringify(a))
})

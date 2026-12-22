// Requisitos de liberação. Manter vermelhos se a atribuição não for garantida.
// A origem real do estímulo só existe no oráculo. Nenhum rótulo vai à Ponte.
import test from 'node:test'
import assert from 'node:assert/strict'
import {preparar,pcm,fim} from './live-falso.mjs'
for(const caso of ['PCM de A','PCM de A cancelado','terminal de A','duplicata de PCM em B']){
 test('segurança · '+caso+' após despacho de B',async t=>{
  const f=await preparar(t)
  const a=f.c.executar('voz',2).catch(e=>e)
  if(caso.includes('cancelado')){
   assert(await f.m.microfone(true));assert.equal((await a).motivo,'prioridade_ceo')
   f.emitir(fim);await f.m.microfone(false)
  }else{f.emitir(pcm);f.emitir(fim);await a}
  const antes=f.tocados.length
  f.m.n=3
  const b=f.c.executar('voz',3).catch(e=>e)
  t.after(()=>{f.c.fechar();return b})
  if(caso==='terminal de A'){
   f.emitir(pcm) // prefixo legítimo de B
   f.emitir(fim) // cópia tardia do terminal de A
   assert(!f.m.eventos.some(e=>e.turno===3&&e.tipo==='reproducao'&&!e.cancelada),'B liberado pelo terminal de A')
  }else{
   const duplicata=caso.startsWith('duplicata')
   if(duplicata)f.emitir(pcm)
   f.emitir(structuredClone(pcm))
   assert.equal(f.tocados.length-antes,Number(duplicata),'PCM sem atribuição segura chegou ao destino sintético')
  }
 })
}

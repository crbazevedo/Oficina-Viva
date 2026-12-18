import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
const {conduzir}=await import('data:text/javascript;base64,'+fs.readFileSync(new URL('./dialogo.js',import.meta.url)).toString('base64'))
function cenario(estado){
 const m={n:0,canais:{},eventos:[],fila:[],agora:()=>0,minutos:8,microfone:async()=>{},
  log(tipo,e){this.eventos.push({...e,tipo})},
  async transmitir(autor,rito){this.log('fala',{autor,rito,turno:++this.n})}}
 for(const a of ['produto','chief','qualidade','engenharia']){
  m.canais[a]={id:a,async coordenar(k,n,rito,para){
   if(k==='preparar'){assert.ok(rito);return {pronto:true}}
   if(k==='moderar')return {acao:n>4?'encerrar':'seguir',resumo:'a',proximo:'b'}
   if(k==='reagir'){
    if(a==='qualidade'&&n===1&&estado)return {entendimento:'incerto',acao:'pedir',para:'engenharia',motivo:'falta evidência'}
    if(a==='produto'&&n===4)return {acao:'pedir',para:'orador',motivo:'outra questão'}
    return {acao:'ouvir',para:'orador'}
   }
   if(k==='resolucao'){
    assert.equal(a,'qualidade')
    if(estado==='falha')throw Error('Sem avaliação')
    return {estado,motivo:'exemplo'}
   }
   throw Error('operação inesperada')
  }}
 }
 return m
}
for(const estado of ['esclarecida','pendente','falha']){
 test('Conselho segue após resposta '+estado,async()=>{
  const m=cenario(estado);await conduzir(m,'engenharia')
  const f=m.eventos.filter(e=>e.tipo==='fala')
  assert.deepEqual(f.map(e=>e.rito),['abertura','pergunta','explicacao','confirmacao','debate','fecho'])
  assert.deepEqual(f.map(e=>e.autor),['produto','qualidade','engenharia','qualidade','produto','chief'])
  const d=m.eventos.filter(e=>e.tipo==='duvida')
  assert.deepEqual(d.map(e=>e.estado),['aberta',estado==='falha'?'pendente':estado])
  assert.deepEqual([d[1].pergunta,d[1].explicacao,d[1].confirmacao],[2,3,4])
 })
}
test('Sem dúvida não há pergunta forçada',async()=>{
 const m=cenario(null);await conduzir(m,'engenharia')
 assert.deepEqual(m.eventos.filter(e=>e.tipo==='fala').map(e=>e.rito),['abertura','informe','fecho'])
})
test('Chief que já decidiu encerrar recebe um único fecho, mesmo se pedir a palavra',async()=>{
 const m=cenario(null)
 const anterior=m.canais.chief.coordenar
 m.canais.chief.coordenar=async(k,n,...args)=>{
  if(k==='reagir')return {entendimento:'compreendido',acao:'manter',para:'orador',motivo:'convergência'}
  if(k==='moderar')return {acao:'encerrar',resumo:'a',proximo:'b'}
  return anterior(k,n,...args)
 }
 await conduzir(m,'engenharia')
 assert.deepEqual(m.eventos.filter(e=>e.tipo==='fala').map(e=>e.rito),['abertura','informe','fecho'])
})
test('Dúvida no limite de tempo gera pendência e deixa espaço para o encerramento',async()=>{
 const m=cenario('esclarecida')
 m.agora=()=>m.n?450000:0
 await conduzir(m,'engenharia')
 assert.deepEqual(m.eventos.filter(e=>e.tipo==='fala').map(e=>e.rito),['abertura','fecho'])
 assert.deepEqual(m.eventos.filter(e=>e.tipo==='duvida').map(e=>e.estado),['pendente'])
})
test('Correção de um colega prevalece sobre intenção de encerrar e reserva de tempo',async()=>{
 const m=cenario(null)
 m.agora=()=>m.n>=2?450000:0
 const anterior=m.canais.qualidade.coordenar
 m.canais.qualidade.coordenar=async(k,n,...args)=>k==='reagir'&&n===2?
  {entendimento:'compreendido',acao:'corrigir',para:'engenharia',motivo:'unidade incorreta'}:anterior(k,n,...args)
 const chefe=m.canais.chief.coordenar
 m.canais.chief.coordenar=async(k,n,...args)=>k==='moderar'?{acao:'encerrar',resumo:'a',proximo:'b'}:chefe(k,n,...args)
 await conduzir(m,'engenharia')
 assert.deepEqual(m.eventos.filter(e=>e.tipo==='fala').map(e=>e.rito),['abertura','informe','correcao','fecho'])
 assert.equal(m.eventos.find(e=>e.rito==='correcao').autor,'qualidade')
 assert.ok(m.eventos.some(e=>e.tipo==='estado'))
})

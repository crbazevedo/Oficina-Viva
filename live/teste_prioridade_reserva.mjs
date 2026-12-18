import assert from 'node:assert/strict'
import test from 'node:test'
import {deliberar} from './conselho.js'

// Reprodução sintética da disputa de prioridade na confirmação de uma dúvida.
// O relógio controla apenas as respostas locais. Não há áudio ou rede.
const drenar=()=>new Promise(ok=>setImmediate(ok))
async function transicao(t,modo){
 t.mock.timers.enable({apis:['setTimeout']})
 const fim=Error('Fim da amostra'),reservas=[],areas=['produto','engenharia','qualidade']
 let soltar,recebeu,agora=0
 const posterior=new Promise(ok=>{soltar=ok})
 const avancar=async ms=>{agora+=ms;t.mock.timers.tick(ms);await drenar()}
 const espera=modo==='produto primeiro'?'engenharia':'produto'
 const foco=modo==='acordo'
 const s={agil:true,continua:true,privada:true,fluxo:true,versao:'12',n:0,minutos:8,agora:()=>agora,
  log(tipo,d){this.eventos.push({tipo,...d})},eventos:[],fila:[],canais:{},falhar(e){throw e},
  async post(url,{entrada}){
   assert.equal(url,'/ponderar')
   const {turno,autor,hipotese}=entrada
   if(turno===4&&autor===espera)await posterior
   return {acao:turno===4&&autor==='produto'&&modo==='desistiu'?'ouvir':hipotese.acao,ms:1}
  },
  async transmitir(autor,rito){
   const turno=++s.n
   if(turno===5){
    recebeu={autor,rito}
    if(modo==='acabou'){
     assert.deepEqual(reservas,[])
     soltar()
     await avancar(500)
     await Promise.all(Object.values(s.canais).map(c=>c.fundo))
    }
    throw fim
   }
   const f={turno,autor,rito,resposta:'r'+turno,texto:'Atualização',inicio:0,fim:5000}
   if(turno===4){
    assert.deepEqual([autor,rito],['qualidade','confirmacao'])
    assert.deepEqual(s.fila,modo==='tempo'?[]:['engenharia'])
    if(foco)s.impressoes={
     atual:{vez:{autor:'engenharia',acordo:'concluir'}},contexto(){},bloquear(){return true},
     escolher(n,rs){return rs.find(r=>r.autor==='engenharia')}
    }
    const c=s.canais[autor]
    c.pedido={voz:true,rid:f.resposta,estavel:f.texto}
    assert.ok(s.prever(f,()=>({})))
    await drenar()
    if(['engenharia primeiro','desistiu','expirou','acabou','CEO'].includes(modo))
     assert.deepEqual(reservas,[])
    if(modo==='CEO')s.pressionado=true
    if(modo!=='acabou'){
     if(['expirou','CEO'].includes(modo)){
      await avancar(239)
      assert.deepEqual(reservas,[])
      await avancar(1)
     }else await avancar(175)
     soltar()
     await drenar()
    }
    // Nenhuma hipótese entrou na fila pública ou virou decisão efetiva.
    assert.deepEqual(s.fila,modo==='tempo'?[]:['engenharia'])
    assert.equal(s.eventos.some(e=>e.turno===4&&['revisao','voto'].includes(e.tipo)),false)
    s.pressionado=false
    c.reproducao=null
   }
   s.log('fala',f)
   s.prontos={}
   for(const a of [...areas,'chief'])if(a!==autor)s.log('recebido',{autor:a,turno})
  }}
 for(const autor of [...areas,'chief'])s.canais[autor]={
  id:autor,resolver(){},
  prepararVoz(lote,rito,para,acao){
   assert.equal(lote.turno,4)
   assert.ok(s.eventos.some(e=>e.tipo==='decisao'&&e.turno===4&&e.autor===autor))
   assert.ok(!s.reservaVoz)
   s.reservaVoz={autor,rito,para,acao}
   reservas.push({autor,rito,ms:agora})
  },
  async coordenar(k,n){
   if(k==='preparar')return {pronto:true}
   if(k==='resolucao')return {estado:'esclarecida',motivo:'Ok'}
   if(k==='facilitar')return {acao:'seguir',resumo:'R',proposta:'P',proximo:'T',clara:true}
   assert.equal(k,'refletir')
   const acao=n===1?autor==='qualidade'?'esclarecer':modo==='tempo'?'ouvir':'pedir':
    autor==='engenharia'?modo==='tempo'?'pedir':'manter':
    ['mesma classe','tempo'].includes(modo)?'pedir':'esclarecer'
   return {acao,para:'orador',pronta:true,conteudo:'Ponto',motivo:'M',alvo:n,
    material:acao!=='ouvir'&&!(modo==='desistiu'&&autor==='produto'&&n===4)}
  }}
 await assert.rejects(deliberar(s,null,'Verificação'),err=>err===fim)
 assert.ok(recebeu)
 return {recebeu,reservas}
}

for(const modo of ['engenharia primeiro','produto primeiro'])
 test('Mesma prioridade na reserva e na palavra com '+modo,async t=>{
  const {reservas,recebeu}=await transicao(t,modo)
  assert.deepEqual(recebeu,{autor:'produto',rito:'pergunta'})
  assert.deepEqual(reservas,[{...recebeu,ms:modo==='produto primeiro'?0:175}])
 })
for(const modo of ['desistiu','mesma classe','tempo','acordo'])
 test('Respeita '+modo+' ao prever a próxima voz',async t=>{
  const {reservas,recebeu}=await transicao(t,modo)
  assert.deepEqual(recebeu,{autor:'engenharia',rito:'debate'})
  assert.deepEqual(reservas,[{...recebeu,ms:modo==='desistiu'?175:0}])
 })
test('Com confirmação lenta, o limite vale só para a reserva',async t=>{
 const {reservas,recebeu}=await transicao(t,'expirou')
 assert.deepEqual(reservas,[{autor:'engenharia',rito:'debate',ms:240}])
 assert.deepEqual(recebeu,{autor:'produto',rito:'pergunta'})
})
test('Fim do áudio libera a vez sem esperar o temporizador ou o concorrente',async t=>{
 const {reservas,recebeu}=await transicao(t,'acabou')
 assert.deepEqual(recebeu,{autor:'engenharia',rito:'debate'})
 assert.deepEqual(reservas,[])
})
test('O pedido do CEO impede até uma reserva atrasada',async t=>{
 const {reservas}=await transicao(t,'CEO')
 assert.deepEqual(reservas,[])
})

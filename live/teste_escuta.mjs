import fs from 'node:fs'
import test from 'node:test'
import assert from 'node:assert/strict'
const src=fs.readFileSync(new URL('./escuta.js',import.meta.url))
const {investigar,acompanharVoz}=await import('data:text/javascript;base64,'+src.toString('base64'))
const autor='qualidade',orador='produto',turno=3
const base={autor,orador,turno,mao:false,fragmento:1}
const v={trecho:'Preço da opção',fonte:'dados',pergunta:'Qual preço?',condicao:'Se superior',prazo_ms:4000}
function caso(acoes,achados){
 let t=0
 const eventos=[],ops=[]
 const m={agora:()=>t,eventos,ops,log:(tipo,e)=>eventos.push({tipo,...e}),post:async(path,x)=>{
  t+=50
  if(path==='/investigar')return {acao:acoes.shift(),origem:'decisions',fonte:'dados',prazo_ms:1500}
  ops.push(x.op)
  return {id:'t',...achados.shift()}
 }}
 return m
}
const parcial={estado:'em_curso',resultados:[{texto:'a'}]}
for(const acao of ['cancelar','aproveitar','esperar'])test('Decisions sobre parciais · '+acao,async()=>{
 const m=caso(['consultar',acao,'aproveitar'],[parcial,{estado:'completa',resultados:[{texto:'b'}]}])
 const x=await investigar(m,base,v)
 assert.equal(x.resultados[0]?.texto,acao==='cancelar'?undefined:acao==='esperar'?'b':'a')
 assert.equal(m.ops.at(-1),acao==='esperar'?'ler':'cancelar')
 assert.equal(m.eventos.filter(e=>e.tipo==='paralela')[1].estado,'parcial')
})
test('Prazo esgotado não permite prolongar a espera',async()=>{
 const m=caso(['consultar','esperar'],[{...parcial,estado:'prazo'}])
 const x=await investigar(m,base,v)
 assert.equal(x.estado,'prazo')
 assert.deepEqual(m.ops,['iniciar','cancelar'])
})
test('Sem consulta não dispara busca',async()=>{
 const m=caso(['sinalizar'],[])
 assert.equal((await investigar(m,base,v)).acao,'sinalizar')
 assert.equal(m.ops.length,0)
})
test('Ouvintes simultâneos enquanto o canal do orador toca, sem receber legenda',async()=>{
 let abertos=0,pico=0
 const m={agora:()=>5300,fila:['engenharia'],minutos:4,prioridades:{},eventos:[{tipo:'vez',autor:orador}],log(){},async post(path,x){
  assert.equal(x.entrada.trecho,'Trecho ouvido')
  assert.ok(!JSON.stringify(x).includes('FUTURO'))
  return {acao:'ouvir',origem:'decisions'}
 }}
 const ouvintes=['engenharia','qualidade','chief'].map(autor=>({autor,log(){},async commit(){},async acompanhar(n,ctx,cb){
  pico=Math.max(pico,++abertos)
  await new Promise(r=>setTimeout(r,35))
  await cb({trecho:'Trecho ouvido'})
  abertos--
 }}))
 const fluxo=acompanharVoz(m,{autor:orador,pedido:{voz:true,inicio:500,legenda:'FUTURO'}},ouvintes,1,'abertura',()=>.3)
 await new Promise(r=>setTimeout(r,160))
 await fluxo.concluir()
 assert.equal(pico,3)
 assert.equal(abertos,0)
})
test('Conta sem frase interrogativa é uma solicitação verificável',async()=>{
 const m=caso(['consultar','aproveitar'],[{estado:'completa',resultados:[{texto:'8'}]}])
 const contas=['5+3','(4+1)*2','2*3','1+1']
 await investigar(m,base,{...v,contas,pergunta:'',prazo_ms:500})
 assert.equal(m.eventos[0].pergunta,contas.join(' | '))
 assert.equal(m.ops[0],'iniciar')
})
test('Uma pesquisa lenta não atrasa os outros ouvintes',async()=>{
 let liberar,agora=5000
 const lenta=new Promise(r=>liberar=r),trechos={}
 const m={agora:()=>agora,fila:[],minutos:3,prioridades:{},eventos:[{tipo:'vez',autor:orador}],log(){}}
 const ouvintes=['engenharia','qualidade','chief'].map(autor=>({autor,log(){},async commit(){trechos[autor]=(trechos[autor]||0)+1},
  async acompanhar(){if(autor==='qualidade')await lenta}
 }))
 const fluxo=acompanharVoz(m,{autor:orador,pedido:{voz:true,inicio:0}},ouvintes,1,'debate',()=>.3)
 try{
  await new Promise(r=>setTimeout(r,150));agora=13100
  await new Promise(r=>setTimeout(r,150))
  assert.deepEqual(trechos,{qualidade:1,engenharia:2,chief:2})
 }finally{liberar();await fluxo.concluir()}
})
test('Novo trecho muda a utilidade durante a espera e preserva a tarefa original',async()=>{
 let agora=0
 const acoes=['consultar','esperar','cancelar'],entradas=[],ops=[]
 const m={agora:()=>agora,log(){},post:async(path,x)=>{
   agora+=150
   if(path==='/investigar'){
    entradas.push(x.entrada)
    return {acao:acoes.shift(),fonte:'dados',origem:'decisions',prazo_ms:4000}
   }
   ops.push(x)
   return {id:'unica',...parcial}
 }}
 const x=await investigar(m,base,v,async espera=>{
   assert.equal(espera.tarefa,'unica')
   agora+=1200
   return {trecho:'A proposta foi retirada',fragmento:2}
 })
 assert.equal(x.estado,'cancelada')
 assert.deepEqual(ops.map(x=>x.op),['iniciar','ler','cancelar'])
 assert.equal(entradas[2].fragmento,2)
 assert.equal(entradas[2].trecho,'A proposta foi retirada')
 assert.ok(entradas[2].restante_ms<entradas[1].restante_ms)
 assert.equal(ops[2].tarefa,'unica')
})
test('Um ouvinte da intervenção do CEO reconsidera com áudio novo no mesmo canal',async()=>{
 const fonte=fs.readFileSync(new URL('./canal.js',import.meta.url))
 const {Canal}=await import('data:text/javascript;base64,'+fonte.toString('base64'))
 let agora=5000,fragmento=0
 const entradas=[],ops=[],eventos=[],respostas=[]
 const m={agora:()=>agora,fila:[autor],minutos:3,prioridades:{},eventos:[{tipo:'vez',autor:'ceo'}],
  log(tipo,e){eventos.push({tipo,...e})},
  async post(path,x){
   agora+=100
   if(path==='/investigar'){
    entradas.push(x.entrada)
    return {acao:['consultar','esperar','cancelar'][entradas.length-1],origem:'decisions',fonte:'dados',prazo_ms:4000}
   }
   ops.push(x.op);return {id:'tarefa-inicial',...parcial}
  }
 }
 const c=Object.assign(Object.create(Canal.prototype),{autor,s:m,log:m.log,
  async commit(n,orador){assert.equal(orador,'ceo');fragmento++},
  async executar(k){
   assert.equal(k,'acompanhar')
   assert.ok(!this.pendente)
   agora+=1500
   return {valor:{...v,trecho:fragmento===1?'Peço a simulação':'Retiro o pedido'},call:'pedido-'+fragmento}
  },
  resolver(estado,para,consulta){
   if(!this.pendente)return
   respostas.push([this.pendente.call,consulta.estado])
   this.pendente=null
  }
 })
 const fluxo=acompanharVoz(m,{autor:'ceo',pedido:{voz:true,inicio:0}},[c],1,'debate',()=>.3)
 await new Promise(r=>setTimeout(r,165));await fluxo.concluir()
 assert.equal(entradas[2].trecho,'Retiro o pedido')
 assert.equal(entradas[2].mao,true)
 assert.deepEqual(ops,['iniciar','ler','cancelar'])
 assert.deepEqual(respostas,[['pedido-1','em_curso'],['pedido-2','cancelada']])
 assert.deepEqual(eventos.filter(e=>e.tipo==='paralela').map(e=>e.fragmento),[1,1,2])
})
test('Atribuição segue o canal, inclusive com citação, omissão e atribuição conflitante',async()=>{
 const fonte=fs.readFileSync(new URL('./canal.js',import.meta.url))
 const {Canal,conflitoDeAutor}=await import('data:text/javascript;base64,'+fonte.toString('base64'))
 for(const [trecho,orador,retida] of [
  ['Produto reafirma a condição anterior.','engenharia',true],
  ['Produto completa o argumento.','qualidade',true],
  ['A Engenharia afirma que revê a proposta.','produto',true],
  ['A Qualidade apoia a revisão.','qualidade',false],
  ['Engenharia cita Produto: “O prazo venceu.”','engenharia',false],
  ['Segundo Produto, o prazo acabou.','chief',false],
  ['Produto disse ontem que a entrega está pronta.','qualidade',false],
  ['Eu prefiro rever os dados.','qualidade',false]
 ]){
  assert.equal(conflitoDeAutor(trecho,orador),retida)
  const logs=[],avaliacoes=[],c=Object.assign(Object.create(Canal.prototype),{autor:'chief',s:{},
   async executar(){return {valor:{trecho},meta:{},call:'chamada'}},resolver(){this.pendente=null},
   log(tipo,x){logs.push({tipo,...x})}})
  if(orador==='chief')continue
  await c.acompanhar(1,{turno:1,orador,ordem:[orador]},async v=>{avaliacoes.push(v);return {acao:'ouvir'}})
  assert.equal(logs.find(x=>x.tipo==='autoria').retida,retida)
  assert.equal(avaliacoes.length,retida?0:1)
  assert.equal(logs[0].valor.trecho,trecho)
 }
})

test('Chamadas confirmadas, agrupadas por finalidade, sem duplicar mensagens nem buscas',async()=>{
 const fonte=fs.readFileSync(new URL('./metricas.js',import.meta.url))
 const {contagens}=await import('data:text/javascript;base64,'+fonte.toString('base64'))
 const etapas=['refletir','lapidar','facilitar','votar']
 const suite=etapas.map((etapa,i)=>({tipo:'decisao',etapa,resultado:{origem:'decisions',id:'d'+i,recibo:'req_val'+i}}))
 const inicio={tipo:'pesquisa',fonte:'dados',tarefa:'t1',estado:'iniciada'}
 const ev=[...suite,{tipo:'paralela',resultado:{origem:'decisions',abstencao:true,id:'p',recibo:'req_avaliacao'}},
   {tipo:'paralela',resultado:{origem:'fallback',id:'f',recibo:'req_fallback'}},
   {tipo:'paralela',resultado:{origem:'decisions',id:'outro',recibo:'req_avaliacao'}},
   {tipo:'paralela',resultado:{origem:'decisions',id:'p2'}},
   inicio,{...inicio,estado:'parcial'},{...inicio,estado:'cancelada'},{...inicio,tarefa:'t2',fonte:'web'}]
 assert.deepEqual(contagens([...ev,...ev]),{
   decisoes:{Escuta:1,Reflexão:1,Revisão:1,Mediação:1,Voto:1},
   ferramentas:{Documento:0,Dados:1,Web:1}})
 assert.ok(Object.values(contagens([]).decisoes).every(n=>n===0))
})
test('Nomes dos colegas e do CEO preservam a autoria de cada canal',async()=>{
 const fonte=fs.readFileSync(new URL('./canal.js',import.meta.url))
 const {conflitoDeAutor}=await import('data:text/javascript;base64,'+fonte.toString('base64'))
 for(const [nome,id] of Object.entries({Lia:'produto',Bia:'qualidade',Tom:'engenharia',Caio:'chief',Carlos:'ceo'})){
  const outro=id==='produto'?'qualidade':'produto'
  assert.ok(!conflitoDeAutor(nome+' recomenda testar',id))
  assert.ok(conflitoDeAutor(nome+' recomenda testar',outro))
  assert.ok(!conflitoDeAutor(nome+' disse na fala anterior',outro))
 }
})
test('O voto já usa a margem de recuperação na primeira tentativa',async()=>{
 const fonte=fs.readFileSync(new URL('./canal.js',import.meta.url))
 const {limiteSilencioso}=await import('data:text/javascript;base64,'+fonte.toString('base64'))
 assert.equal(limiteSilencioso(true,'acompanhar'),1024)
 assert.equal(limiteSilencioso(true,'votar'),1536)
 assert.equal(limiteSilencioso(true,'votar',true),3072)
 assert.equal(limiteSilencioso(true,'acompanhar',true),1536)
 assert.equal(limiteSilencioso(true,'lapidar',true),1536)
 assert.equal(limiteSilencioso(true,'lapidar',false),1024)
 assert.equal(limiteSilencioso(false,'acompanhar'),1536)
})
test('A leitura parcial do Chief não decide pelo grupo nem cria mãos',async()=>{
 const fonte=fs.readFileSync(new URL('./canal.js',import.meta.url))
 const {estadoIncompativel:recusar}=await import('data:text/javascript;base64,'+fonte.toString('base64'))
 assert.ok(recusar('Há consenso de manter simulação prioritária.',[]))
 assert.ok(recusar('Não apareceu evidência nova que mude a decisão; há mão levantada.',[]))
 assert.ok(!recusar('Há mão levantada.',['produto']))
 assert.ok(!recusar('Há consenso para testar?',[]))
 assert.ok(!recusar('Registrar horários de consenso, autorização e correções.',[]))
})

test('Só campos públicos completos do canal corrente aparecem durante a escuta',async()=>{
 const js=fs.readFileSync(new URL('./canal.js',import.meta.url))
 const {Canal,lerParcial}=await import('data:text/javascript;base64,'+js.toString('base64'))
 const out=[],c=Object.assign(Object.create(Canal.prototype),{pedido:{operacao:'acompanhar',turno:2,rid:'r',dados:'',orador:'produto'},
  esperas:new Set(),log:(tipo,x)=>out.push(x.campos)})
 const delta=(v,id='r')=>c.receber({type:'response.function_call_arguments.delta',response_id:id,delta:v})
 delta('{"intencao":"retirar"}','antigo')
 delta('{"intencao":"manter","ponto":"du')
 delta('vida","trecho":"parcial","outro":"abc"}')
 assert.deepEqual(out,[{intencao:'manter'},{intencao:'manter',ponto:'duvida',trecho:'parcial'}])
 assert.deepEqual(lerParcial('{"invalido":"x","ponto":"injetado"}'),{})
 c.pedido=null;delta('{}');assert.equal(out.length,2)
})

test('Espera após conclusão local devolve trechos sem afirmar adesão ou pedir a palavra',async()=>{
 for(const [fonte,escolha,abstencao,exibir] of [['documento','esperar',false,true],['dados','esperar',false,true],
  ['documento','esperar',true,false],['documento','ouvir',false,false],['web','esperar',false,false]]){
  const m=caso(['consultar','ouvir'],[{estado:'completa',resultados:[{ref:'comentario/c1',texto:'Falta confirmar.'}]}])
  const original=m.post
  m.post=async(path,dados)=>{
   const r=await original(path,dados)
   if(path==='/investigar')Object.assign(r,{fonte,escolha,abstencao:r.acao==='ouvir'&&abstencao,motivo:'sem_espera_disponivel'})
   return r
  }
  const x=await investigar(m,base,{...v,fonte})
  assert.equal(x.acao,'ouvir')
  assert.equal(x.resultados.length,exibir?1:0)
  assert.deepEqual(m.ops,['iniciar'])
 }
})
test('13R · Só antecipar transporte na cauda silenciosa de uma versão estável',async()=>{
 const {caudaSilenciosa}=await import('data:text/javascript;base64,'+src.toString('base64'))
 const voz={voz:true,estavel:'texto',inicio:500,previsaoMs:10500}
 assert.equal(caudaSilenciosa(voz,10800,10600),true)
 for(const d of [{fim:10720},{aviso:'mudou'},{estavel:''},{inicio:null},{voz:false}])
  assert.equal(caudaSilenciosa({...voz,...d},10800,10600),false)
 for(const [t,som] of [[10800,10700],[11200,10600],[10600,10200],[10800,null]])
  assert.equal(caudaSilenciosa(voz,t,som),false)
})

test('A sessão ocupada não impede as outras de iniciar a reflexão antecipada',async()=>{
 const esperas=[],recebidos=[]
 const m={continua:true,agora:()=>4000,fila:[],eventos:[],prever(f,iniciar){
  esperas.push(iniciar());return true
 }}
 const ouvir=autor=>({autor,commit:async()=>{recebidos.push(autor)}})
 const ocupada=ouvir('engenharia')
 ocupada.fundo=Promise.resolve()
 const fluxo=acompanharVoz(m,{autor:'produto',pedido:{voz:true,inicio:100,previsaoMs:9400,estavel:'Teste'}},
  [ocupada,ouvir('chief'),ouvir('qualidade')],1,'abertura',()=>.3)
 try{
  await new Promise(ok=>setTimeout(ok,220))
  assert.equal(esperas.length,1)
  assert.equal(esperas[0].engenharia,null)
  assert.deepEqual(recebidos,['chief','qualidade'])
  assert.equal(fluxo.prontoParaCauda(),false)
 }finally{await fluxo.concluir()}
})

for(const pergunta of [true,false])test('Reserva dirigida com trecho recebido e tarefa concluída · '+pergunta,async()=>{
 const a=pergunta?'produto':'qualidade',orador=pergunta?'qualidade':'produto'
 const antecipacoes=[],rit=pergunta?'pergunta':'explicacao',turno=pergunta?2:3
 let t=5100
 const m={continua:true,agil:true,privada:true,fluxo:true,minutos:4,agora:()=>t,fila:[],eventos:[],prioridades:{},
  parAberto:{origem:1,estado:'aberta',autor:'qualidade',para:'produto'}}
 let recebeu=false
 const c={autor:a,async commit(){recebeu=true},log(){},async acompanhar(){},prepararVoz(...args){
  assert.ok(recebeu)
  antecipacoes.push(args)
  m.reservaVoz={autor:a}
 }}
 const voz={voz:true,rid:'r',inicio:100,previsaoMs:12000,estavel:'Turno transmitido'}
 const fluxo=acompanharVoz(m,{autor:orador,pedido:voz},[c],turno,rit,()=>.3)
 try{
  await new Promise(ok=>setTimeout(ok,150));assert.equal(antecipacoes.length,0)
  t=8100
  await new Promise(ok=>setTimeout(ok,165))
  assert.equal(antecipacoes.length,1)
  assert.equal(antecipacoes[0][0].resposta,'r')
  assert.deepEqual(antecipacoes[0].slice(1),[pergunta?'explicacao':'confirmacao',orador,'esclarecer'])
 }finally{await fluxo.concluir()}
})

import assert from 'node:assert/strict'
import test from 'node:test'
import fs from 'node:fs'
import vm from 'node:vm'
const texto=n=>fs.readFileSync(new URL('./'+n,import.meta.url),'utf8')
const codigo=texto('live.js').replace(/^import .*$/gm,'')
const {motivoDescarte}=await import('data:text/javascript;base64,'+Buffer.from(codigo).toString('base64'))
function preparar(){
 const x={base:2,turno:3,autor:'produto',rito:'debate',versao:'abc',origem:'r',acao:'pedir',para:'engenharia',pedidoMs:20,pronta:true,rid:'r2'}
 const m={n:2,fila:[],versao:'abc',eventos:[
  {turno:2,tipo:'fala',resposta:'r',rito:'abertura'},
  {turno:2,tipo:'revisao',autor:'produto',acao:'pedir',conteudo:'evidência',para:'engenharia'}]}
 return {m,x}
}
test('A reserva segue somente a concessão real e a intenção final',()=>{
 const {m,x}=preparar()
 assert.equal(motivoDescarte(x,m,'produto','debate'),'')
 assert.equal(motivoDescarte(x,m,'qualidade','debate'),'vez')
 assert.equal(motivoDescarte(x,m,'produto','fecho'),'vez')
 m.eventos[1].acao='retirar'
 assert.equal(motivoDescarte(x,m,'produto','debate'),'intencao')
})
for(const [campo,valor] of Object.entries({pressionado:true,mic:{},finalizando:true,versao:'nova',n:3,erro:true}))
 test('Invalida voz por '+campo,()=>{
  const {m,x}=preparar();m[campo]=valor
  assert.ok(motivoDescarte(x,m,'produto','debate'))
 })
for(const tipo of ['aviso_chief','nudge'])test('Invalida por '+tipo+' posterior',()=>{
 const {m,x}=preparar()
 m.eventos.push({tipo,turno:2,ms:21,etapa:'recebido'})
 assert.equal(motivoDescarte(x,m,'produto','debate'),'aviso')
})
test('Nenhum fecho ou apuração pelo buffer',()=>{
 const {m,x}=preparar()
 x.autor='chief';x.rito='consulta'
 assert.equal(motivoDescarte(x,m,'chief','consulta'),'')
 m.fila.push('produto')
 assert.equal(motivoDescarte(x,m,'chief','consulta'),'pendencia')
 m.fila=[];m.eventos[0].rito='consulta'
 assert.ok(motivoDescarte(x,m,'chief','consulta'))
})
function pcm(){
 let Classe
 const eventos=[]
 const g={currentFrame:0,sampleRate:8000,registerProcessor:(k,c)=>Classe=c,AudioWorkletProcessor:class{port={postMessage:t=>eventos.push(t)}}}
 vm.runInNewContext(texto('reserva-audio.js'),g)
 const p=new Classe()
 const passo=x=>{
  const saida=new Float32Array(128)
  p.process([[new Float32Array(128).fill(x)]],[[saida]])
  g.currentFrame+=128
  return saida
 }
 return {eventos,passo,cmd:data=>p.port.onmessage({data}),p}
}
test('A reserva só emite silêncio antes do comando e reproduz todos os blocos em ordem',()=>{
 const {passo,eventos,cmd}=pcm()
 for(let i=1;i<=12;i++)assert.equal(passo(i).some(Boolean),false)
 assert.deepEqual(eventos,['pronta'])
 cmd('liberar')
 for(let i=1;i<=12;i++)assert.ok(passo(i+12).every(x=>x===i))
 cmd('fim')
 for(let i=13;i<=24;i++)assert.ok(passo(0).every(x=>x===i))
 for(let i=0;i<20;i++)passo(0)
 assert.deepEqual(eventos,['pronta','inicio','fim'])
})
test('Descartar apaga o áudio inclusive diante de liberação tardia',()=>{
 const {p,passo,eventos,cmd}=pcm()
 passo(.4);cmd('descartar');cmd('liberar')
 assert.ok(!p.pcm.some(Boolean)&&!passo(.5).some(Boolean))
 assert.deepEqual(eventos,['pronta'])
})

for(const responder of [true,false])test('A reserva depende do mesmo par de esclarecimento · '+responder,()=>{
 const {m,x}=preparar(),rito=responder?'explicacao':'confirmacao'
 m.parAberto={origem:1,estado:'aberta',autor:'qualidade',para:'produto'}
 if(!responder){x.turno=4;x.base=m.n=3}
 const orador=responder?'qualidade':'produto',a=responder?'produto':'qualidade'
 Object.assign(m.eventos[0],{autor:orador,rito:responder?'pergunta':'explicacao',turno:x.base})
 Object.assign(x,{autor:a,acao:'esclarecer',para:orador,rito})
 assert.equal(motivoDescarte(x,m,a,rito),'')
 m.parAberto.para='engenharia'
 assert.equal(motivoDescarte(x,m,a,rito),'interlocutor')
 m.parAberto=null
 assert.equal(motivoDescarte(x,m,a,rito),'interlocutor')
})
test('A retirada projetada nunca remove a mão ou abre a consulta',()=>{
 const {m,x}=preparar()
 Object.assign(x,{autor:'chief',rito:'consulta',acao:'consultar'})
 m.fila=['engenharia']
 assert.equal(motivoDescarte(x,m,'chief','consulta'),'pendencia')
 assert.deepEqual(m.fila,['engenharia'])
 m.fila=[]
 assert.equal(motivoDescarte(x,m,'chief','consulta'),'')
})
test('Selagem corta a captura de nova voz sem cortar a reprodução corrente',()=>{
 const {passo,eventos,cmd,p}=pcm()
 cmd('selar')
 for(let i=0;i<45;i++)passo(.2)
 cmd('fim')
 for(let i=0;i<15;i++)passo(0)
 assert.deepEqual(eventos,['pronta','selada'])
 const antes=p.w
 cmd('liberar')
 for(let i=0;i<70;i++)assert.ok(!passo(.87).some(x=>x>.3))
 assert.equal(p.w,antes)
 assert.deepEqual(eventos,['pronta','selada','inicio','fim'])
})
test('Apoios projetados nunca autorizam voz antes do consenso publicado',()=>{
 const {m,x}=preparar()
 Object.assign(x,{autor:'chief',rito:'fecho',acao:'encerrar',pergunta:'Toda a equipe concorda?',cotejo:'ok',
  apoios:['produto','engenharia','qualidade'].map(autor=>({autor,voto:'concordo',motivo:'completo'}))})
 Object.assign(m.eventos[0],{autor:'chief',rito:'consulta',texto:x.pergunta})
 const revisar=()=>motivoDescarte(x,m,'chief','fecho')
 for(const v of x.apoios)m.eventos.push({turno:2,tipo:'voto',valido:true,recebido:true,material:false,mao:false,ms:90,...v})
 m.eventos.push({tipo:'contraste',fase:'votos',turno:2,previa:true,resultado:{estado:'alinhado',recibo:'ok'}})
 assert.ok(revisar())
 m.finalizando=true
 assert.ok(revisar())
 m.eventos.push({tipo:'consulta',turno:2,ms:100,estado:'consenso',pergunta:x.pergunta})
 assert.equal(revisar(),'')
 for(const mutacao of [{valido:false},{recebido:false},{motivo:'outra'},{mao:true},{voto:'ressalva'},{material:true},{ms:101}]){
  const original=m.eventos[2]
  m.eventos[2]={...original,...mutacao};assert.ok(revisar());m.eventos[2]=original
 }
 m.fila=['produto'];assert.ok(revisar());m.fila=[]
 m.eventos.at(-1).pergunta+=' Mudou.'
 assert.ok(revisar())
})
test('Falta de cota para mais amostras não impede a passagem prioritária',async()=>{
 const {CapacidadeLive}=await import('data:text/javascript;base64,'+Buffer.from(texto('canal.js')).toString('base64'))
 let t=18000;const c=new CapacidadeLive(()=>t)
 for(let i=0;i<19;i++)c.registrar()
 assert.equal(c.opcional(),false);assert.ok(c.voz())
 c.observar({type:'response.done',response:{status_details:{error:{code:'rate_limit_exceeded'}}}})
 assert.equal(c.voz(),false)
})
test('Silêncio terminal da reserva exige fim remoto e conserva 180 ms de margem',()=>{
 const {p,passo,eventos,cmd}=pcm()
 for(let i=0;i<8;i++)passo(.3)
 const fim=p.w
 for(let i=0;i<24;i++)passo(.0008)
 assert.equal(p.w,fim+24*128)
 cmd('fim')
 for(let i=0;i<10;i++)passo(0)
 assert.equal(p.w,fim+34*128)
 passo(0)
 assert.equal(p.w,fim+Math.max(34*128-2560,1440))
 assert.deepEqual(eventos,['pronta'])
 cmd('liberar')
 for(let i=0;i<32;i++)passo(0)
 assert.deepEqual(eventos,['pronta','inicio','fim'])
})
test('Pausa interna longa e fonema tardio fraco permanecem na faixa',()=>{
 const {p,passo,cmd,eventos}=pcm()
 for(let i=0;i<12;i++)passo(.3)
 for(let i=0;i<90;i++)passo(0)
 cmd('fim')
 for(let i=0;i<9;i++)passo(0)
 passo(.0012)
 const fim=p.w
 passo(0)
 assert.equal(p.w,fim)
 cmd('liberar')
 for(let i=0;i<111;i++)passo(0)
 assert.ok(passo(0).every(x=>x>.0011))
 assert.deepEqual(eventos,['pronta','inicio','fim'])
})
test('Uma reserva quase em tempo real não recua a reprodução',()=>{
 const {p,passo,cmd,eventos}=pcm()
 passo(.2);cmd('liberar')
 for(let i=0;i<40;i++)passo(0)
 cmd('fim')
 for(let i=0;i<10;i++)passo(0)
 const jaTocou=p.r
 passo(0)
 assert.equal(p.r,jaTocou)
 assert.equal(p.w,p.r)
 assert.deepEqual(eventos,['pronta','inicio','fim'])
})

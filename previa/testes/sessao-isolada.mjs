// Opção de uma sessão por fala. O transporte é sintético, sem rede e sem voz real.
import test from 'node:test'
import assert from 'node:assert/strict'
import {EventEmitter} from 'node:events'
import {mkdtempSync,rmSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {preparar,pcm,fim} from './live-falso.mjs'
import {criarProvedor} from '../provedor.mjs'
import {ligar} from '../sessao.mjs'
import {rotasLive,setup} from '../sala/gemini.js'
const tick=()=>new Promise(ok=>setImmediate(ok))
const isolada=t=>preparar(t,false,undefined,true)
const fala=(f,n)=>{f.m.n=n;f.m.oradorGemini='chief';return f.c.executar('voz',n).catch(e=>e)}

for(const caso of ['PCM de A','PCM de A cancelado','terminal de A']){
 test('isolada · '+caso+' após despacho de B não alcança B',async t=>{
  const f=await isolada(t),a=fala(f,2),antiga=f.sockets[0]
  if(caso.includes('cancelado')){
   assert(await f.m.microfone(true));assert.equal((await a).motivo,'prioridade_ceo')
   await f.m.microfone(false)
  }else{f.emitir(pcm);f.emitir(fim);await a}
  await tick()
  assert.equal(f.sockets.length,2)
  const antes=f.tocados.length,b=fala(f,3)
  if(caso==='terminal de A')f.emitir(pcm)
  f.emitirEm(antiga,caso==='terminal de A'?fim:pcm)
  assert.equal(f.tocados.length-antes,Number(caso==='terminal de A'))
  assert(!f.m.eventos.some(e=>e.turno===3&&e.tipo==='reproducao'))
  f.emitir(pcm);f.emitir(fim)
  assert.equal((await b).texto.length>0,true,'B termina com o próprio áudio')
  assert.equal(f.m.ausentes.size,0)
 })
}

test('isolada · duplicata dentro da própria sessão de B',{todo:'uma sessão nova não identifica repetição na mesma conexão'},async t=>{
 const f=await isolada(t)
 fala(f,2);f.emitir(pcm);f.emitir(structuredClone(pcm))
 assert.equal(f.tocados.length,1)
})

test('isolada · escuta durante a reabertura chega em ordem à nova sessão',async t=>{
 const f=await isolada(t),a=fala(f,2)
 f.emitir(pcm);f.emitir(fim)
 assert.equal(f.sockets.length,2)
 const antes=f.enviados.length
 f.m.n=3;f.m.oradorGemini='produto'
 f.c.ponte.limpar();f.c.ponte.captar(new Int16Array(128));f.c.ponte.captar(new Int16Array(128))
 await a;await tick()
 assert.deepEqual(f.enviados.slice(antes).filter(x=>x!=='setup'),['activityStart','text','audio','audio'])
})

test('isolada · corte durante a reabertura retira a concessão e mantém o que foi ouvido',async t=>{
 const f=await isolada(t),a=fala(f,2)
 f.emitir(pcm);f.emitir(fim)
 const s=f.sockets[1],emitir=s.emit.bind(s),retidas=[]
 s.emit=(...x)=>{retidas.push(x);return true}
 await a;await tick()
 const antes=f.enviados.length
 f.m.n=3;f.m.oradorGemini='produto'
 f.c.ponte.limpar();f.c.ponte.captar(new Int16Array(128))
 const b=fala(f,4)
 assert(await f.m.microfone(true));assert.equal((await b).motivo,'prioridade_ceo')
 await f.m.microfone(false)
 s.emit=emitir;for(const x of retidas)emitir(...x)
 await tick()
 assert.deepEqual(f.enviados.slice(antes),['activityStart','text','audio'])
 assert.equal(f.sockets.length,2);assert.equal(f.m.ausentes.size,0)
 const c=fala(f,5);f.emitir(pcm);f.emitir(fim)
 assert((await c).texto,'a vez seguinte funciona na mesma sessão')
 assert.deepEqual(f.enviados.slice(antes+3,antes+5),['text','activityEnd'])
})

test('isolada · falha na reabertura isola só o participante',async t=>{
 const f=await isolada(t),a=fala(f,2)
 f.emitir(pcm);f.emitir(fim);f.sockets[1].emit('error',Error('rede'))
 await a;await tick()
 assert.deepEqual([...f.m.ausentes],['chief']);assert(!f.m.erro)
 assert.equal(f.sockets.length,2,'sem nova tentativa')
})

test('desligada · a mesma sessão continua depois da fala',async t=>{
 const f=await preparar(t),a=fala(f,2)
 f.emitir(pcm);f.emitir(fim);await a;await tick()
 assert.equal(f.sockets.length,1)
 assert(!f.m.eventos.some(e=>e.tipo==='sessao_trocada'))
})

test('coordenador local troca a sessão sem entregar mensagem da anterior',async t=>{
 const base=mkdtempSync(join(tmpdir(),'oficina-')),sockets=[],navegador=[],recebidas=[]
 t.after(()=>rmSync(base,{recursive:true,force:true}))
 class Fake extends EventEmitter{
  readyState=1;bufferedAmount=0
  constructor(){super();sockets.push(this)}
  send(_,ok){ok()}
  close(){this.readyState=3}
  terminate(){this.close()}
 }
 const socket=Object.assign(new EventEmitter(),{readyState:1,send:x=>navegador.push(JSON.parse(x)),close(){}})
 const instrucoes={chief:'teste'}
 ligar({socket,pasta:join(base,'sala'),contexto:{id:'teste',instrucoes,reflexoes:{}},motor:{fechar(){}},
  autorizar:async uso=>criarProvedor({fornecer:()=>'SINTETICO',uso},{socket:Fake,post(){throw Error('proibido')}}),
  video:()=>({iniciar(){},parar(){}}),aoFinal(){}})
 const mandar=(op,dados={})=>socket.emit('message',Buffer.from(JSON.stringify({op,...dados})),false)
 t.after(()=>socket.emit('close'))
 mandar('autorizar',{id:1,registrarRota:false});await tick();await tick()
 mandar('gravacao',{tipo:'inicio'});await tick()
 const rotas=rotasLive(mandar)
 const abrir=nome=>{const x=rotas.abrirFluxo('chief',()=>recebidas.push(nome),{privada:false});x.enviar(setup('chief','teste'),1);return x}
 const a=abrir('A');await tick()
 sockets[0].emit('message',Buffer.from('{"setupComplete":{}}'))
 const atrasada=navegador.findLast(m=>m.op==='live')
 assert(atrasada,'a mensagem de A já estava a caminho do navegador')
 a.fechar(true);abrir('B');await tick()
 assert.equal(sockets.length,2)
 rotas.entregar(atrasada)
 assert.deepEqual(recebidas,[])
 sockets[0].emit('message',Buffer.from('{"serverContent":{}}'))
 sockets[1].emit('message',Buffer.from('{"setupComplete":{}}'))
 rotas.entregar(navegador.findLast(m=>m.op==='live'))
 assert.deepEqual(recebidas,['B'])
 assert(!navegador.some(m=>['falha','isolado'].includes(m.op)))
})

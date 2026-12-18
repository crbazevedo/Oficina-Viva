import fs from 'node:fs'
import assert from 'node:assert/strict'
import test from 'node:test'
const source=fs.readFileSync(new URL('./conselho.js',import.meta.url))
const {deliberar,podeFechar}=await import('data:text/javascript;base64,'+source.toString('base64'))
const ids=['produto','engenharia','qualidade']
function sala(modo){
 let consultas=0
 const s={n:0,minutos:8,agora:()=>0,eventos:[],fila:[],canais:{},microfone:async()=>{},
  log(tipo,v){this.eventos.push({...v,tipo})},
  async transmitir(autor,rito){
   const turno=++this.n
   if(rito==='consulta')consultas++
   this.log('fala',{turno,autor,rito,texto:rito==='consulta'?'Concordam com a proposta ou há objeções?':'Contribuição de teste',inicio:0,fim:100})
   for(const a of [...ids,'chief'])if(autor!==a)this.log('recebido',{turno,autor:a})
  },
  async post(url,{entrada}){
   assert.equal(url,'/ponderar')
   return {acao:entrada.hipotese.acao,origem:'simulacao',ms:1}
  }}
 for(const autor of [...ids,'chief']){
  s.canais[autor]={id:autor,async coordenar(k,n,estado,para,ctx){
   if(k==='preparar')return {pronto:true}
   if(k==='facilitar')return {proposta:'P',resumo:'R',clara:true,proximo:'T',acao:'consultar',tese:'Tese',alvo:0}
   const acao=autor==='engenharia'&&n===1?'corrigir':
    autor==='qualidade'&&n===1?'pedir':
    autor==='qualidade'&&n===2?'retirar':
    autor==='produto'&&n===2?'rever':
    modo==='reabrir'&&autor==='qualidade'&&ctx.rito==='consulta'&&consultas===1?'pedir':
    modo==='refinar'&&autor==='qualidade'&&n===3&&k==='refletir'?'refinar':'ouvir'
   const material=['corrigir','rever','pedir'].includes(acao)
   return {acao,pronta:acao!=='refinar',material,voto:modo==='impasse'&&autor==='produto'?'discordo':'concordo',
     motivo:'M',conteudo:material?'C':'',para:'orador',alvo:n}
  }}
 }
 return s
}
test('Recusa silêncio, mão, intervenção, voto antigo, voto repetido ou pergunta ausente',()=>{
 const o={turno:3,voz:'Estão todos de acordo?',proposta:'X',votos:ids.map(autor=>({autor,turno:3,voto:'concordo',recebido:true})),fila:[],pendencias:[]}
 assert.ok(podeFechar(o))
 for(const v of [{voz:'Tudo resolvido'},{fila:['produto']},{pendencias:['x']},{humano:true},{proposta:''},{turno:4},{votos:o.votos.slice(1)},
  {votos:o.votos.map(()=>o.votos[0])},...['discordo','ressalva','abstenção'].map(voto=>({votos:o.votos.map(v=>({...v,voto}))}))])assert.ok(!podeFechar({...o,...v}))
})
for(const modo of ['normal','reabrir','impasse','refinar'])test(modo,async()=>{
 const s=sala(modo)
 await deliberar(s,'engenharia','Pauta')
 const eventos=t=>s.eventos.filter(e=>e.tipo===t)
 const f=eventos('fala').map(e=>e.rito)
 assert.deepEqual(f.slice(0,3),['abertura','correcao','revisao'])
 assert.equal(f.filter(x=>x==='fecho').length,modo==='impasse'?0:1)
 assert.equal(f.at(-1),modo==='impasse'?'impasse':'fecho')
 assert.ok(eventos('reflexao').some(e=>e.estado==='reconsiderando'))
 assert.ok(eventos('revisao').some(e=>e.acao==='retirar'))
 if(modo==='reabrir')assert.deepEqual(f.slice(-4),['consulta','debate','consulta','fecho'])
 if(modo==='refinar')assert.ok(eventos('reflexao').some(e=>e.estado==='refinando'))
})
test('Referencia ausente ou fora do histórico não interrompe uma resposta direta',async()=>{
 for(const alvo of [0,-1,99,null,'x']){
  const s=sala('normal'),c=s.canais.produto,original=c.coordenar
  c.coordenar=async(...args)=>({...await original(...args),alvo})
  await deliberar(s,'engenharia','Pauta')
  const r=s.eventos.find(x=>x.tipo==='revisao'&&x.autor==='produto'&&x.turno===2)
  assert.equal(r.alvo,'a2')
  assert.equal(r.para,'engenharia')
  assert.equal(s.eventos.filter(x=>x.tipo==='fala').at(-1).rito,'fecho')
 }
})
test('Perguntas de trabalho não viram votação, nem são teses do orador anterior',async()=>{
 const s=sala('normal'), original=s.transmitir
 const perguntas=['Quem fica responsável e qual é o prazo?','Produto, qual a sua ressalva?']
 s.transmitir=async function(a,r){
  await original.call(this,a,r)
  if(r==='consulta'&&perguntas.length)this.eventos.find(e=>e.tipo==='fala'&&e.turno===this.n).texto=perguntas.shift()
 }
 await deliberar(s,'engenharia','Pauta')
 const fila=s.eventos.filter(e=>e.tipo==='consulta'&&e.estado==='sem_votacao')
 assert.equal(fila.length,2)
 const votos=s.eventos.filter(e=>e.tipo==='voto')
 assert.equal(votos.length,3)
 assert.ok(votos.every(v=>v.turno>fila[1].turno))
 for(const e of s.eventos.filter(e=>e.tipo==='argumento')){
  assert.equal(e.tese,s.eventos.find(f=>f.tipo==='fala'&&f.turno===e.turno).texto)
 }
})
test('Falha técnica ao reconsiderar não retira a mão nem conta como voto',async()=>{
 const s=sala('normal'),canal=s.canais.qualidade,original=canal.coordenar
 canal.coordenar=async(k,n,...rest)=>{
  if(n>=2&&k!=='preparar')throw new Error('teste indisponível')
  return original(k,n,...rest)
 }
 await deliberar(s,'engenharia','Pauta')
 const afetados=s.eventos.filter(e=>e.autor==='qualidade'&&e.turno>=2)
 assert.ok(afetados.some(e=>e.tipo==='incidente'))
 assert.ok(afetados.some(e=>e.tipo==='revisao'&&e.inconclusiva&&e.acao==='manter'))
 assert.ok(!afetados.some(e=>e.tipo==='voto'&&e.voto!=='abstenção'))
 assert.ok(!s.eventos.some(e=>e.tipo==='vez'&&e.rito==='fecho'))
 assert.ok(s.eventos.some(e=>e.tipo==='impedimento'&&e.fila.includes('qualidade')))
 assert.equal(s.eventos.filter(e=>e.tipo==='fala').at(-1).rito,'impasse')
 assert.ok(s.fila.includes('qualidade'))
})
test('Pergunta de acordo com convite ao grupo se distingue de pergunta individual',async()=>{
 const {consultaExpressa}=await import('data:text/javascript;base64,'+source.toString('base64'))
 assert.ok(consultaExpressa('Você concorda com o parecer e alguém ainda tem algo que poderia mudar essa decisão?'))
 for(const t of ['Todo mundo concorda em manter a reserva até o segundo 8?', 'Gente, vamos votar agora. Todo o mundo está de acordo?', 'Todo mundo apoia essa recomendação?'])assert.ok(consultaExpressa(t))
 for(const t of ['Todo mundo concorda. Quem vai testar?', 'Se todo mundo concordar, podemos avançar?', 'Você concorda com a Engenharia?','Se todos concordarem, consolido a redação.','Alguém ainda tem algo a dizer?','Quem fará a tarefa?'])assert.ok(!consultaExpressa(t))
})

test('Se o voto falha, a segunda tentativa solicita um voto, nunca deduz consenso de uma revisão',async()=>{
 const s=sala('normal'),canal=s.canais.qualidade,original=canal.coordenar
 const pedidas=[]
 canal.coordenar=async(k,n,...rest)=>{
  if(rest[2]?.rito==='consulta'){
   pedidas.push(k)
   if(pedidas.length===1)throw Error('max_output_tokens')
  }
  return original(k,n,...rest)
 }
 await deliberar(s,'engenharia','Pauta')
 assert.deepEqual(pedidas,['votar','votar'])
 assert.equal(s.eventos.filter(e=>e.tipo==='voto'&&e.autor==='qualidade').length,1)
 assert.equal(s.eventos.filter(e=>e.tipo==='fala'&&e.rito==='fecho').length,1)
})

test('Não transforma manter sem pedido prévio em intervenção',async()=>{
 const s=sala('normal'),canal=s.canais.engenharia,original=canal.coordenar
 let tentativas=0
 canal.coordenar=async(k,n,...rest)=>{
  const r=await original(k,n,...rest)
  if(k==='refletir'&&n===1&&tentativas++===0)return {...r,acao:'manter'}
  return r
 }
 await deliberar(s,'engenharia','Pauta')
 assert.equal(tentativas,2)
 const r=s.eventos.filter(e=>e.autor==='engenharia'&&e.turno===1&&e.tipo==='revisao')
 assert.deepEqual(r.map(e=>e.acao),['corrigir'])
})

test('Prioridade usa a mão da frente e ignora avaliações de turnos e pessoas diferentes',async()=>{
 const {candidato}=await import('data:text/javascript;base64,'+source.toString('base64'))
 const m=sala('normal')
 m.fila=['qualidade','engenharia']
 m.canais.qualidade.pedido={operacao:'acompanhar'}
 m.eventos.push({tipo:'revisao',autor:'qualidade',turno:1,conteudo:'Critério anterior'},
  {tipo:'parcial',autor:'engenharia',turno:2,campos:{intencao:'pedir',ponto:'Outra questão'}},
  {tipo:'parcial',autor:'qualidade',turno:2,campos:{intencao:'manter',ponto:'Dados ainda ausentes'}})
 const f={autor:'produto',turno:2,rito:'debate'}
 assert.deepEqual(candidato(m,f),{autor:'qualidade',mao:true,intencao:'manter',ponto:'Dados ainda ausentes',ouvido:'',em_curso:true})
 assert.equal(candidato(m,{...f,rito:'consulta'}),undefined)
 assert.equal(candidato(m,{...f,turno:3}).ponto,'Critério anterior')
})

test('Uma consulta ignorada não manda o Chief pedir novos votos ao suspender',async()=>{
 const s=sala('normal'),original=s.transmitir
 let suspendeu=false
 s.transmitir=async function(a,r){
  if(r==='impasse'){assert.equal(this.semVotacao,false);suspendeu=true}
  await original.call(this,a,r)
  if(r==='consulta')this.eventos.find(e=>e.tipo==='fala'&&e.turno===this.n).texto='Quem cuidará da entrega?'
 }
 await deliberar(s,'engenharia','Pauta')
 assert.ok(suspendeu)
 assert.ok(!s.eventos.some(e=>e.tipo==='voto'))
})

test('Uma reflexão sem pedido em atraso cede a vez, volta a ouvir e ainda precisa votar',async()=>{
 const s=sala('normal')
 s.fluxo=true
 const area=s.canais.engenharia,original=area.coordenar
 let liberar,chamadas=0,adiamentos=0
 area.coordenar=async(k,n,...args)=>{
  if(k!=='refletir'||n!==1)return original(k,n,...args)
  chamadas++
  await new Promise(resolve=>{
   const limite=setTimeout(resolve,2200)
   liberar=()=>{clearTimeout(limite);resolve()}
  })
  throw Error('Sessão de teste cancelada')
 }
 area.adiarReflexao=n=>{assert.equal(n,1);adiamentos++;liberar()}
 await deliberar(s,null,'Pauta')
 assert.equal(chamadas,1)
 assert.equal(adiamentos,1)
 assert.equal(s.eventos.filter(e=>e.tipo==='fala')[1].autor,'qualidade')
 assert.ok(s.eventos.some(e=>e.tipo==='revisao'&&e.autor==='engenharia'&&e.inconclusiva))
 assert.ok(s.eventos.some(e=>e.tipo==='voto'&&e.autor==='engenharia'&&e.valido))
 assert.equal(s.eventos.filter(e=>e.tipo==='fala'&&e.rito==='fecho').length,1)
})

test('Uma manifestação parcial protege a tentativa de reflexão do próprio agente',async()=>{
 const s=sala('normal'),a=s.canais.engenharia,original=a.coordenar
 s.fluxo=true
 let chamadas=0
 a.coordenar=async(k,n,...args)=>{
  if(k==='refletir'&&n===1&&++chamadas===1){
   s.log('parcial',{autor:'engenharia',turno:1,campos:{intencao:'pedir'}})
   throw Error('Primeira tentativa sintética')
  }
  return original(k,n,...args)
 }
 await deliberar(s,null,'Pauta')
 assert.equal(chamadas,2)
 assert.equal(s.eventos.filter(e=>e.tipo==='fala')[1].autor,'engenharia')
})

test('Duas recusas de disponibilidade nunca liberam áudio',async()=>{
 const s=sala('normal')
 let pedidos=0
 s.canais.produto.coordenar=async()=>{pedidos++;return {pronto:false}}
 await assert.rejects(()=>deliberar(s,null,'Pauta'),/indisponível/)
 assert.equal(pedidos,2)
 assert.ok(!s.eventos.some(e=>e.tipo==='fala'))
})

test('Protocolo 10. O próximo fala enquanto a análise do colega continua sem voto obsoleto',async()=>{
 const s=sala('normal'),c=s.canais.engenharia,delegar=c.coordenar,transmitir=s.transmitir
 s.versao='v10';s.fluxo=true
 let soltar,ouviu=false,encerrado=false
 c.adiarReflexao=()=>assert.fail('Interrompeu a análise')
 c.resolver=()=>{}
 c.coordenar=async(k,n,...args)=>{
  if(k==='refletir'&&n===1){
   c.pedido={operacao:'refletir',turno:1,rid:'r1'}
   await new Promise(ok=>{soltar=ok})
   c.pedido=null;encerrado=true
  }
  return delegar(k,n,...args)
 }
 s.transmitir=async(a,r)=>{
  if(s.n===1){
   assert.equal(a,'qualidade')
   assert.ok(c.fundo&&!encerrado)
   ouviu=true;soltar()
   await c.fundo
  }
  return transmitir.call(s,a,r)
 }
 await deliberar(s,null,'Pauta')
 assert.ok(ouviu&&encerrado)
 assert.equal(s.eventos.filter(e=>e.tipo==='segundo_plano').length,1)
 assert.ok(!s.eventos.some(e=>e.tipo==='revisao'&&e.autor==='engenharia'&&e.turno===1))
 assert.ok(s.eventos.some(e=>e.tipo==='voto'&&e.autor==='engenharia'&&e.valido))
})

test('Alcance do apoio e motivos no placar. Consulta nova para condição adicional',async()=>{
 const s=sala('normal')
 s.fluxo=true;s.versao='v10';s.condicoes=true
 const placares=[]
 for(const [a,c] of Object.entries(s.canais)){
  const anterior=c.coordenar
  c.coordenar=async(k,n,...r)=>{
   const v=await anterior(k,n,...r)
   if(k==='votar'){
    const rodada=s.eventos.filter(x=>x.tipo==='consulta'&&x.estado==='aberta').length
    return {...v,acao:'ouvir',voto:'concordo',motivo:a,material:false,
      alcance:a==='engenharia'&&rodada===1?'adicional':'integral'}
   }
   if(k==='preparar'&&s.placar)placares.push(s.placar)
   return v
  }
 }
 await deliberar(s,null,'Pauta')
 const votos=s.eventos.filter(e=>e.tipo==='voto'&&e.autor==='engenharia')
 assert.equal(votos[0].material,true)
 assert.ok(votos.length>=2)
 assert.equal(votos.at(-1).material,false)
 assert.ok(placares.some(p=>p.motivos.join(',')==='produto,engenharia,qualidade'))
 assert.equal(s.eventos.filter(e=>e.tipo==='fala'&&e.rito==='fecho').length,1)
})

for(const parecer of ['reconsultar','incerto','manter','alinhado'])test('Votos após contraste · '+parecer,async()=>{
 const s=sala('normal');s.consenso=true
 const vezes=[]
 s.canais.chief.resolver=()=>{}
 s.canais.chief.contrastar=async fase=>{
  assert.equal(fase,'votos');vezes.push(s.n);return vezes.length===1?parecer:'alinhado'
 }
 await deliberar(s,'engenharia','Pauta')
 const n=['manter','alinhado'].includes(parecer)?1:2
 assert.equal(vezes.length,n)
 for(const turno of vezes)assert.equal(s.eventos.filter(e=>e.tipo==='voto'&&e.turno===turno).length,3)
 assert.equal(s.eventos.filter(e=>e.tipo==='fala'&&e.rito==='fecho').length,1)
 assert.equal(s.eventos.filter(e=>e.tipo==='consulta'&&e.estado==='reformulada').length,n-1)
})

test('12 · Voto compacto exige posição independente, mão compatível e motivo',async()=>{
 const {votoCompleto}=await import('data:text/javascript;base64,'+source.toString('base64'))
 const v={voto:'concordo',acao:'ouvir',postura:'mantem',posicao:'P',motivo:'M',ponto:'',alcance:'integral'}
 assert.ok(votoCompleto(v,false))
 for(const d of [{voto:'fora'},{motivo:''},{acao:'manter'},{alcance:''},{acao:'pedir'}])
  assert.ok(!votoCompleto({...v,...d},false))
 assert.ok(votoCompleto({...v,acao:'manter',ponto:'Falta validar'},true))
})
function rapida(){
 const s=sala('normal')
 s.agil=true;s.condicoes=true;s.fluxo=true;s.versao='v12';s.falhar=e=>{throw e}
 for(const [a,c] of Object.entries(s.canais)){
  c.resolver=()=>{}
  const rodar=c.coordenar.bind(c)
  c.coordenar=async(k,n,...rest)=>{
   if(k==='votar')return {voto:'concordo',acao:'ouvir',postura:'mantem',posicao:'P',motivo:'M',ponto:'',alcance:'integral'}
   return rodar(k,n,...rest)
  }
 }
 return s
}
test('12 · Uma contribuição avança antes de quem ainda reflete, inclusive moderação. Aguarda voto',async()=>{
 const s=rapida()
 let soltar
 const espera=new Promise(resolve=>{soltar=resolve})
 const tarde=[]
 for(const a of ['qualidade','chief']){
  const c=s.canais[a],rodar=c.coordenar.bind(c)
  c.coordenar=async(k,n,...rest)=>{
   if(n===1&&['refletir','facilitar'].includes(k)){await espera;tarde.push(a)}
   if(k==='votar')await new Promise(r=>setTimeout(r,25))
   return rodar(k,n,...rest)
  }
 }
 const falar=s.transmitir.bind(s)
 s.transmitir=async(a,k)=>{
  if(s.n===1){
   assert.equal(a,'engenharia');assert.equal(tarde.length,0)
   soltar();await Promise.all(Object.values(s.canais).map(c=>c.fundo))
  }
  if(k==='fecho')assert.equal(s.eventos.filter(e=>e.tipo==='voto'&&e.turno===s.n).length,3)
  return falar(a,k)
 }
 await deliberar(s,null,'Pauta')
 assert.equal(tarde.length,2)
 assert.equal(s.eventos.filter(e=>e.tipo==='paralelo_livre'&&e.turno===1).length,2)
 assert.equal(s.eventos.filter(e=>e.tipo==='revisao'&&e.turno===1).length,1)
 assert.equal(s.eventos.at(-1).tipo,'recebido')
})
test('12 · Esclarecimento não espera reflexão dos espectadores e exige confirmação do autor',async()=>{
 const s=rapida(),c=s.canais.engenharia,r=c.coordenar.bind(c)
 c.coordenar=async(k,n,...args)=>{
  if(n===1&&k==='refletir')return {acao:'esclarecer',pronta:true,material:true,conteudo:'Dúvida',motivo:'M',para:'produto',alvo:1}
  if(k==='resolucao')return {estado:'esclarecida',motivo:'Resposta recebida'}
  return r(k,n,...args)
 }
 const falar=s.transmitir.bind(s)
 s.transmitir=async(a,k)=>{await Promise.all(Object.values(s.canais).map(c=>c.fundo));return falar(a,k)}
 await deliberar(s,null,'Pauta')
 assert.deepEqual(s.eventos.filter(e=>e.tipo==='fala').slice(1,4).map(f=>f.rito),['pergunta','explicacao','confirmacao'])
 assert.ok(!s.eventos.some(e=>e.tipo==='decisao'&&[2,3].includes(e.turno)))
 assert.ok(s.eventos.some(e=>e.tipo==='duvida'&&e.estado==='esclarecida'))
})
for(const estagio of ['live','decisions'])for(const resposta of ['pedir','ouvir'])
test('12 · Pedido tardio em '+estagio+' volta só ao autor. Após ouvir decide '+resposta,async()=>{
 const s=rapida(), autor='qualidade'
 let soltar
 const espera=new Promise(r=>{soltar=r}),antes=s.post.bind(s)
 s.post=async(u,d)=>{
  if(d.entrada.autor===autor&&d.entrada.turno===1&&estagio==='decisions')await espera
  return antes(u,d)
 }
 const c=s.canais[autor],original=c.coordenar.bind(c)
 let checou=false
 c.coordenar=async(k,n,estado,para,ctx)=>{
  if(k==='refletir'&&n===1&&estagio==='live')await espera
  if(k==='refletir'&&n===2){
   assert.equal(ctx.reavaliar_pedido_do_turno,1)
   assert.equal(ctx.mao,false)
   checou=true
   return {acao:resposta,material:resposta==='pedir',pronta:true,conteudo:resposta==='pedir'?'Algo novo':'',motivo:'Revisado',para:'orador',alvo:n}
  }
  return original(k,n,estado,para,ctx)
 }
 const prod=s.canais.produto,base=prod.coordenar.bind(prod)
 prod.coordenar=async(k,n,estado,para,ctx)=>{
  assert.equal(ctx?.reavaliar_pedido_do_turno,undefined)
  if(k==='refletir'&&n===2)return {acao:'ouvir',motivo:'M',material:false}
  return base(k,n,estado,para,ctx)
 }
 const falar=s.transmitir.bind(s)
 s.transmitir=async(a,k)=>{
  if(s.n===1){
   assert.equal(a,'engenharia')
   soltar()
   await Promise.all(Object.values(s.canais).map(c=>c.fundo))
   assert.ok(s.eventos.some(e=>e.tipo==='retomou_escuta'&&e.autor===autor&&e.retomar))
   assert.ok(!s.fila.includes(autor))
  }
  return falar(a,k)
 }
 await deliberar(s,null,'Pauta')
 assert.ok(checou)
 assert.equal(s.eventos.some(e=>e.tipo==='fala'&&e.autor===autor),resposta==='pedir')
 assert.equal(s.eventos.filter(e=>e.tipo==='voto').length,3)
})
async function comLegenda(modo){
 const s=rapida()
 s.continua=true;s.consenso=true;s.analises=[]
 let conferencias=0, aplicacoes=0, resolucoes=0
 s.canais.chief.conferirPosicoes=()=>{conferencias++}
 s.canais.chief.contrastar=async()=>{
  assert.equal(s.eventos.filter(e=>e.tipo==='voto'&&e.turno===s.n).length,3)
  aplicacoes++
  return 'alinhado'
 }
 for(const [a,c] of Object.entries(s.canais)){
  const padrao=c.coordenar
  c.coordenar=async(k,n,estado,para,ctx)=>{
   if(modo==='duvida'&&a==='engenharia'){
    if(k==='refletir'&&n===1)return {acao:'esclarecer',pronta:true,material:true,conteudo:'Questão',motivo:'M',para:'produto',alvo:1}
    if(k==='resolucao'){
     assert.ok(!s.eventos.some(e=>e.tipo==='fala'&&e.turno===n))
     resolucoes++
     return {estado:'esclarecida',motivo:'Explicação'}
    }
   }
   if(modo==='ambigua'&&ctx?.legenda_em_reproducao==='Quem vai testar?'){
    assert.equal(ctx.rito,'debate')
    assert.notEqual(k,'votar')
    if(a==='qualidade')return {acao:'corrigir',pronta:true,material:true,conteudo:'Falta testar',motivo:'M',para:'orador',alvo:n}
   }
   if(k==='votar'&&modo==='ressalva'&&a==='qualidade'&&s.eventos.every(e=>e.tipo!=='voto'))
    return {voto:'ressalva',alcance:'adicional',acao:'pedir',postura:'mantem',posicao:'X',motivo:'M',ponto:'Falta testar'}
   return padrao(k,n,estado,para,ctx)
  }
 }
 s.transmitir=async(autor,rito)=>{
  const turno=++s.n,resposta='voz'+turno,c=s.canais[autor]
  const primeira=rito==='consulta'&&!s.eventos.some(e=>e.tipo==='fala'&&e.rito==='consulta')
  const texto=rito==='consulta'?(primeira&&modo==='ambigua'?'Quem vai testar?':'Todos concordam com o teste?'):'Intervenção '+turno
  const f={autor,rito,turno,texto,resposta,inicio:100,fim:3000}
  s.log('vez',{autor,rito,turno})
  c.pedido={voz:true,estavel:texto,rid:resposta}
  const adiar=modo==='aviso'&&turno===1||['pergunta','explicacao'].includes(rito)
  if(adiar)c.pedido.aviso='novo'
  if(rito!=='fecho'){
   const ocupada=modo==='ocupada'&&turno===1
   const aceito=s.prever(f,()=>ocupada?{qualidade:null}:{})
   assert.equal(aceito,!adiar)
   await new Promise(resolve=>setImmediate(resolve))
   const durante=s.eventos.filter(e=>e.turno===turno)
   assert.ok(!durante.some(e=>['voto','revisao','sintese','argumento'].includes(e.tipo)))
   if(!adiar)assert.equal(durante.filter(e=>e.tipo==='decisao').length,rito==='consulta'?4:ocupada?2:3)
   if(ocupada)assert.ok(!durante.some(e=>e.tipo==='decisao'&&e.autor==='qualidade'))
  }
  if(modo==='mismatch'&&turno===1)f.texto='Outro conteúdo'
  c.pedido=null;c.reproducao=null
  s.log('fala',f)
  s.prontos={}
  for(const a of [...ids,'chief'])if(autor!==a){
   s.prontos[a]=new Promise(ok=>setTimeout(()=>{
    s.log('recebido',{turno,autor:a})
    ok()
   },a==='qualidade'&&rito==='consulta'?14:0))
  }
 }
 await deliberar(s,null,'Pauta')
 for(const [i,e] of s.eventos.entries()){
  if(e.tipo==='voto'||e.tipo==='revisao')assert.ok(s.eventos.slice(0,i).some(r=>r.tipo==='recebido'&&r.turno===e.turno&&r.autor===e.autor))
 }
 assert.equal(s.eventos.filter(e=>e.tipo==='vez'&&e.rito==='fecho').length,1)
 if(modo==='ambigua'){
  const t=s.eventos.find(e=>e.tipo==='consulta'&&e.estado==='sem_votacao').turno
  assert.equal(s.eventos.filter(e=>e.tipo==='voto'&&e.turno===t).length,0)
  assert.equal(s.eventos.find(e=>e.tipo==='fala'&&e.turno===t+1).autor,'qualidade')
 }
 assert.equal(resolucoes,modo==='duvida'?1:0)
 assert.equal(conferencias,1)
 assert.equal(aplicacoes,1)
 assert.equal(s.eventos.filter(e=>e.tipo==='voto').length,modo==='ressalva'?6:3)
}
for(const caso of ['normal','aviso','ressalva','duvida','ambigua','ocupada'])
 test('13 · Avalia durante o áudio sem votar ou conceder a vez antes da entrega · '+caso,()=>comLegenda(caso))
test('13 · Legenda inconsistente bloqueia uso do resultado',()=>assert.rejects(comLegenda('mismatch'),/divergente/))
for(const permanente of [false,true])test('13R · falha de moderação não fabrica hipótese · persistente '+permanente,async()=>{
 const s=rapida()
 s.continua=true
 const c=s.canais.chief,anterior=c.coordenar
 let contador=0
 c.coordenar=async(k,n,...args)=>{
  if(k==='facilitar'&&n===3&&(++contador===1||permanente))throw Error('Falha de API simulada')
  return anterior(k,n,...args)
 }
 await deliberar(s,null,'Ensaio')
 assert.equal(contador,2)
 assert.equal(s.eventos.filter(e=>e.tipo==='decisao'&&e.autor==='chief'&&e.turno===3).length,permanente?0:1)
 assert.equal(s.eventos.filter(e=>e.tipo==='fala').at(-1).rito,permanente?'impasse':'fecho')
})

test('Convite ao grupo com proposta e pergunta, sem promover logística a voto',async()=>{
 const {consultaExpressa}=await import('data:text/javascript;base64,'+source.toString('base64'))
 for(const voz of ['Vamos adiante ou alguém tem algo que mudaria essa escolha?',
  'Alguém ainda tem uma condição específica que impediria seguir com o teste?',
  'Bom. Pessoal, podemos seguir com o teste nas duas ordens?'])assert.ok(consultaExpressa(voz),voz)
 for(const voz of ['Alguém ainda tem uma condição?', 'Pessoal, podemos seguir com a agenda?',
  'Tom, podemos seguir com o teste?', 'Pessoal, podemos seguir com o teste.'])assert.ok(!consultaExpressa(voz),voz)
})

test('Apoio condicionado não fecha a reunião e identifica a área para o Chief',async()=>{
 const s=rapida()
 s.continua=true
 const c=s.canais.engenharia, votar=c.coordenar, chief=s.canais.chief, moderar=chief.coordenar
 let primeiro=true,conferiu=false
 c.coordenar=async(k,...args)=>{
  const r=await votar(k,...args)
  if(k==='votar'&&primeiro){primeiro=false;return {...r,alcance:'adicional'}}
  return r
 }
 chief.coordenar=async(k,...args)=>{
  if(k==='preparar'&&s.placar?.estado==='reabrir'){
   assert.deepEqual(s.placar.condicionados,['engenharia'])
   conferiu=true
  }
  return moderar(k,...args)
 }
 await deliberar(s,null,'Pauta')
 assert.ok(conferiu)
 assert.equal(s.eventos.filter(e=>e.tipo==='voto').length,6)
})

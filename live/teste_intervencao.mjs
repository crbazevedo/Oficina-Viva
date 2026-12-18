import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
const js=arquivo=>import('data:text/javascript;base64,'+fs.readFileSync(new URL(arquivo,import.meta.url)).toString('base64'))
const {Impressoes,observacao,fronteira}=await js('./impressoes.js')
const {Canal}=await js('./canal.js')
const {investigar}=await js('./escuta.js')
function sala(acao='breve',tempo=30){
 let ms=5000
 const m={eventos:[],analises:[],agora:()=>ms,n:1,objetivo:'Avaliar o teste',fila:[],
  log(tipo,e){this.eventos.push({...e,tipo,ms})},
  post:async(url,{entrada:e})=>{
   if(url==='/investigar')return {id:'e'+e.fragmento,acao:'ouvir',origem:'decisions',atitude:e.impressao.proposta,recibo:'req_ok'}
   assert.equal(url,'/negociar')
   assert.equal(e.autor,'produto')
   ms+=tempo
   return {id:'n1',acao,origem:'decisions',abstencao:false,recibo:'req_titular'}
  }}
 const i=m.impressoes=new Impressoes(m)
 i.iniciar(1,'produto','debate')
 const e={autor:'qualidade',turno:1,orador:'produto',fragmento:1}
 const v={trecho:'Premissa ouvida',impressao:{tipo:'inferencia',alvo:'Nexo',posicao:'Em aberto',evidencia:'Só houve sequência',
  certeza:'alta',confianca:'media',urgencia:'alta',alternativa:'Sazonalidade',revisaria:'Contrafactual',estado:'provisoria',
  janela:'Antes do voto',perda:'Expansão prematura',proposta:'intervir'}}
 const enviar=async()=>{m.log('fragmento',e);await investigar(m,e,v);await Promise.all(m.analises)}
 const p={inicio:1000,previsaoMs:14000,estavel:'Não revelar o sufixo',voz:true,rid:'audio'}
 const c={autor:'produto',pedido:p,pararSaida(){c.cortes=(c.cortes||0)+1}}
 const g={gain:{value:1}}
 return {i,m,e,v,c,g,p,enviar}
}
test('Inferência, intenção e credibilidade são independentes',()=>{
 const {v}=sala()
 assert.equal(observacao(v).certeza,'alta')
 assert.equal(observacao(v).confianca,'media')
 v.impressao.tipo='intencao';v.impressao.estado='sustentada'
 assert.equal(observacao(v).estado,'provisoria')
 v.trecho=''
 assert.equal(observacao(v),undefined)
})
test('O mero silêncio jamais inicia a troca',()=>{
 const {i,c,g}=sala()
 i.cortar(c,4030,g);assert.equal(g.gain.value,1)
})
test('Acordo em trânsito e pausa curta preservam o titular',async()=>{
 const {m,i,c,g,p,enviar}=sala()
 await enviar();assert.ok(i.atual.vez)
 i.cortar(c,4890,g);assert.equal(g.gain.value,1)
 assert.equal(fronteira(p,14500,14000),false)
 assert.equal(m.eventos.some(x=>JSON.stringify(x).includes('revelar o sufixo')),false)
})
test('Pausa segura, uma só liberação, oferta de retorno vinculada',async()=>{
 const {i,c,g,p,enviar}=sala()
 await enviar();i.cortar(c,4500,g);i.cortar(c,4500,g)
 assert.equal(c.cortes,1);assert.equal(g.gain.value,0);assert.equal(p.corte.pedido,'e1')
 const r={autor:'qualidade',acao:'pedir',conteudo:'Controle'}
 assert.equal(i.escolher(1,[r],true),r)
 i.iniciar(2,'qualidade','debate')
 assert.deepEqual(i.contexto('produto',2),{papel:'retomar',pedido:'e1',pausa:true,acordo:'breve'})
 const titular={autor:'produto',acao:'rever',conteudo:'Comparar'}
 assert.equal(i.escolher(2,[titular],true),titular);assert.equal(i.retorno,null)
})
test('Finalização voluntária e desistência dispensam uma fala',async()=>{
 const {i,c,g,enviar}=sala('concluir');await enviar()
 i.cortar(c,4500,g);assert.equal(g.gain.value,1)
 assert.equal(i.escolher(1,[{autor:'qualidade',acao:'ouvir'}],true),undefined)
 assert.equal(i.pedidos.size,0)
})
test('Aviso do próprio falante impede corte de trecho que está sendo revisto',async()=>{
 const {i,c,g,p,enviar}=sala();await enviar();p.aviso='a'
 i.cortar(c,4500,g);assert.equal(g.gain.value,1)
})
test('Atraso de parede invalida o aceite mesmo que o servidor tenha respondido antes',async()=>{
 const {i,c,g,enviar}=sala('ceder',801);await enviar();i.cortar(c,4500,g)
 assert.equal(i.atual.vez,undefined);assert.equal(g.gain.value,1);assert.equal(i.pedidos.size,1)
})
test('Revisão altera só urgência e atitude, preserva o juízo sobre o argumento',async()=>{
 const {m,e,i,c,g,v,enviar}=sala()
 await enviar();e.fragmento++;Object.assign(v.impressao,{proposta:'esperar',urgencia:'baixa'});v.revisao_de='e1'
 await enviar()
 const rev=m.eventos.filter(x=>x.tipo==='impressao').at(-1)
 assert.deepEqual(rev.delta,['urgencia','proposta']);assert.equal(rev.anterior,'e1')
 assert.equal(i.pedidos.size,0);i.cortar(c,4500,g);assert.equal(g.gain.value,1)
})
test('Novo áudio ainda sem avaliação impede que uma permissão anterior interrompa',async()=>{
 const {m,e,i,c,g,enviar}=sala();await enviar();m.log('fragmento',e)
 i.cortar(c,4500,g);assert.equal(g.gain.value,1)
})
test('CEO e áudio já reservado estão protegidos',async()=>{
 const {i,m,c,p,g,enviar}=sala();await enviar();m.pressionado=true
 i.cortar(c,4500,g);assert.equal(g.gain.value,1)
 m.pressionado=false;p.privada=true;i.cortar(c,4500,g);assert.equal(g.gain.value,1)
})
test('Duas solicitações não obtêm a mesma vez',async()=>{
 const {i,m,e,c,g,enviar}=sala()
 await enviar();e.autor='engenharia';e.fragmento++;await enviar()
 assert.equal(i.pedidos.size,2);assert.equal(m.eventos.filter(x=>x.tipo==='negociacao').length,1)
 i.cortar(c,4500,g);assert.equal(c.cortes,1)
})
test('Uma consulta continua exigindo o voto, sem transferência condicional',async()=>{
 const {i,m,enviar}=sala();i.iniciar(1,'produto','consulta');await enviar()
 assert.equal(m.eventos.some(x=>x.tipo==='negociacao'),false)
})
test('Confirmação de saída WebRTC só conclui a voz interrompida uma vez',()=>{
 const s=[]
 const c={pedido:{rid:'r1',voz:true,corte:{instante:5500},turno:1},
  autor:'produto',s:{agora:()=>5600,ui:e=>s.push(e)},esperas:new Set()}
 Canal.prototype.receber.call(c,{type:'output_audio_buffer.cleared',response_id:'r1'})
 Canal.prototype.receber.call(c,{type:'output_audio_buffer.stopped',response_id:'r1'})
 assert.equal(s.length,1);assert.equal(c.pedido.fim,5500)
})
test('Um sinal anterior sobre a ordem dos testes não oculta o pedido urgente sobre espera',async()=>{
 const {m,e,i,v,enviar}=sala()
 v.impressao.alvo='ordem_do_teste';v.impressao.proposta='sinalizar'
 await enviar()
 e.fragmento++
 Object.assign(v.impressao,{alvo:'tempo_de_espera',proposta:'intervir'})
 await enviar()
 assert.equal(i.pedidos.size,2)
 assert.equal(i.contexto('qualidade',1).pedido,'e2')
 assert.equal(i.atual.vez.id,'e2')
 assert.equal(m.eventos.filter(x=>x.tipo==='negociacao').length,1)
 const r={autor:e.autor,acao:'pedir',conteudo:'Como preservar a opção?'}
 assert.equal(i.escolher(1,[r],true),r)
 assert.equal(m.eventos.filter(x=>x.etapa==='iniciada').length,1)
 assert.equal(i.pedidos.size,0)
})
test('A retirada seletiva libera o outro pedido do mesmo ouvinte',async()=>{
 const {e,i,v,enviar}=sala()
 v.impressao.proposta='sinalizar'
 await enviar()
 e.fragmento++;v.impressao.alvo='Prazo';v.impressao.proposta='intervir'
 await enviar()
 e.fragmento++;v.revisao_de='e2';v.impressao.proposta='retirar'
 await enviar()
 assert.equal(i.atual.vez,null)
 assert.equal(i.contexto(e.autor,1).pedido,'e1')
})
const {CapacidadeLive,semSaida}=await js('./canal.js')
test('As quatro sessões reservam capacidade para votos e voz antes do commit',()=>{
 let t=1
 const sala=new CapacidadeLive(()=>t)
 for(let i=0;i<17;i++){sala.registrar();t+=2000}
 assert.equal(sala.opcional(),true)
 sala.parciais.add('produto')
 assert.equal(sala.opcional(),false)
 assert.equal(sala.atraso(),0)
 for(let i=0;i<9;i++)sala.registrar()
 assert.equal(sala.atraso(),26010)
 t+=60010;assert.equal(sala.atraso(),0);assert.equal(sala.opcional(),true)
 sala.observar({type:'rate_limits.updated',rate_limits:[{name:'tokens',remaining:20,limit:100,reset_seconds:4}]})
 assert.equal(sala.opcional(),false)
 t+=4100;assert.equal(sala.opcional(),true)
})
test('A primeira recusa protege todos os canais, o texto do provedor permanece privado',()=>{
 let t=100
 const c=new CapacidadeLive(()=>t)
 const response={status_details:{error:{code:'rate_limit_exceeded',message:'Private. Please try again in 8.1s.'}}}
 c.observar({type:'response.done',response})
 assert.equal(c.atraso(),9000)
 assert.ok(!JSON.stringify(c).includes('Private'))
 t+=10000;assert.equal(c.atraso(),0);assert.equal(c.opcional(),false)
 t+=51000;assert.equal(c.opcional(),true)
})
test('A voz só pode ser reenviada após recusa explícita sem qualquer saída',()=>{
 const r={status:'failed',usage:{output_tokens:0},output:[],status_details:{error:{code:'rate_limit_exceeded'}}}
 assert.ok(semSaida(r,{}))
 for(const p of [{inicio:0},{fim:9},{legenda:'a'},{privada:true},{dados:'x'}])assert.ok(!semSaida(r,p))
 for(const x of [{usage:null},{output:[{}]},{status:'completed'},{status_details:null},{usage:{output_tokens:1}}])assert.ok(!semSaida({...r,...x},{}))
})
test('Uma revisão seletiva de A não retira B do mesmo ouvinte',async()=>{
 const {e,i,v,enviar}=sala()
 v.impressao.proposta='sinalizar';await enviar()
 e.fragmento++;v.impressao.alvo='B';v.impressao.proposta='intervir';await enviar()
 e.fragmento++;v.impressao.alvo='NEXO';v.impressao.proposta='retirar';await enviar()
 assert.equal(i.pedidos.size,1)
 assert.equal(i.contexto(e.autor,1).pedido,'e2')
 assert.equal(i.atual.vez.id,'e2')
})
test('Quem ouve uma explicação dirigida preserva o pedido para reavaliar após a confirmação',async()=>{
 const {i,m,e,enviar}=sala()
 m.n=3;e.turno=3;m.parAberto={autor:'engenharia',para:'produto',origem:1,id:'d1'}
 i.iniciar(3,'produto','explicacao')
 await enviar()
 assert.equal(i.pedidos.size,1)
 assert.equal(i.contexto(e.autor,3),undefined)
 assert.equal(m.eventos.find(x=>x.etapa==='solicitada').reverEm,4)
 assert.equal(m.eventos.some(x=>x.tipo==='negociacao'),false)
 i.encerrar(3);i.iniciar(4,'engenharia','confirmacao')
 assert.equal(i.bloquear(4),true)
 assert.equal(i.contexto(e.autor,4).pedido,'e1')
 assert.equal(i.escolher(4,[{autor:e.autor,acao:'ouvir'}],true),undefined)
 assert.equal(i.pedidos.size,0)
 assert.equal(m.eventos.at(-1).etapa,'retirada')
})
test('A correção da premissa durante um diálogo pode retirar um pedido anterior',async()=>{
 const {i,m,e,v,enviar}=sala()
 m.n=3;e.turno=3;m.parAberto={autor:'engenharia',para:'produto',origem:1,id:'d1'}
 i.iniciar(3,'produto','explicacao')
 await enviar()
 e.fragmento++;v.revisao_de='e1';v.impressao.proposta='esperar'
 await enviar()
 assert.equal(i.pedidos.size,0);assert.equal(i.bloquear(4),false)
 assert.equal(m.eventos.filter(x=>x.etapa==='retirada').length,1)
})
test('Acordo em reprodução local encerra o worklet antes de convidar o solicitante',async()=>{
 const {i,m,c,p,g,enviar}=sala()
 await enviar()
 p.privada=true
 const historia=[]
 p.reserva={id:'privada_1_produto',rid:p.rid,p,aberta:true,confirmada:true,encerrada:true,
   desligar(){assert.equal(g.gain.value,0);historia.push('off')},terminou(){historia.push('fim')}}
 c.log=(tipo,e)=>m.log(tipo,e);c.s={ui:e=>historia.push(e.tipo)}
 c.pararSaida=p=>Canal.prototype.pararSaida.call(c,p)
 assert.equal(i.emDisputa(1),true)
 i.cortar(c,4700,g)
 assert.deepEqual(historia,['off','voz_fim','fim'])
 assert.equal(p.fim,p.corte.instante)
 assert.equal(m.eventos.at(-1).dados.type,'audio.local.stop')
 assert.equal(i.escolher(1,[{autor:'qualidade',acao:'ouvir'}],true),undefined)
})
test('Sinal pode preparar a revisão em privado, a negociação mantém a janela de voz',async()=>{
 const {i,v,enviar}=sala()
 v.impressao.proposta='sinalizar'
 await enviar()
 assert.ok(i.bloquear(1));assert.equal(i.emDisputa(1),false)
 assert.equal(i.atual.vez,undefined)
})

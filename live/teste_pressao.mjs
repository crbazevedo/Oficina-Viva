// Offline. Só o escalonador, o recorte dos deltas e os critérios de fecho são do produto.
// Tempos deste teste são artificiais. Nada é enviado ao processo da sala ou a uma API.
import fs from 'node:fs'
import assert from 'node:assert/strict'
import test from 'node:test'
import {setTimeout as pausa} from 'node:timers/promises'
const modulo=async nome=>{
 const src=fs.readFileSync(new URL('./'+nome+'.js',import.meta.url))
 return import('data:text/javascript;base64,'+src.toString('base64'))
}
const {deliberar,candidato}=await modulo('conselho')
const {Canal}=await modulo('canal')
const areas=['produto','engenharia','qualidade']
const todos=[...areas,'chief']
const eventos=(s,t)=>s.eventos.filter(e=>e.tipo===t)
const ponto='O risco ocorre antes da entrega.'
const observado='Há uma janela curta.'
const b='qualidade'
async function ensaio(op={}){
 const zero=performance.now()
 const s={
  fluxo:true,n:0,minutos:6,agora:()=>Math.round(performance.now()-zero),
  eventos:[],fila:[],canais:{},entradas:[],votacoes:0,operacoes:[],
  async microfone(){},
  log(tipo,x){this.eventos.push({tipo,...x,ms:this.agora()})},
  async post(url,{entrada:e}){
   assert.equal(url,'/ponderar')
   this.entradas.push(e)
   if(!e.pressao)return {origem:'simulado',acao:e.hipotese.acao,ms:0}
   await pausa(op.atraso??4)
   if(op.rejeitar)throw Error('Falha sintética')
   // Valor de teste necessário para o ramo que valida origem.
   return {origem:op.origem??'decisions',simulado:true,abstencao:!!op.abster,
           acao:op.acao||e.hipotese.acao,ms:op.atraso??4}
  },
  async transmitir(autor,rito){
   const turno=++this.n
   const consulta=rito==='consulta'
   if(consulta)this.votacoes++
   const f={autor,rito,turno,inicio:this.agora(),fim:this.agora(),
     texto:consulta?'Concordam ou há ressalvas?':'Exemplo de fala de teste.'}
   this.log('vez',{autor,rito,turno,orientacao:this.orientacoes[autor]})
   const c=this.canais[b]
   if(turno===2){
    assert.equal(autor,'engenharia')
    assert.deepEqual(this.fila,op.semMao?[]:[b])
    c.pedido={operacao:'acompanhar',rid:'simulado',orador:autor,turno,dados:''}
    this.log('fragmento',{autor:b,turno})
    const enviar=(delta,id='simulado')=>Canal.prototype.receber.call(c,
     {type:'response.function_call_arguments.delta',response_id:id,delta})
    enviar('{"intencao":"pedir","ponto":"origem estranha"}','outra_resposta')
    enviar('{"intencao":"'+(op.intencao||'manter')+'","ponto":"O risco ')
    enviar('ocorre antes da entrega.","trecho":"Há uma janela curta.","pergunta":"parcial')
   }
   if(turno===2&&op.especular){
    this.agil=true
    c.pedido=null
    for(const intencao of ['pedir','avaliar']){
     this.log('ferramenta',{autor:b,turno,operacao:'acompanhar',valor:{intencao,ponto,trecho:observado}})
     this.log('autoria',{autor:b,turno,retida:false})
    }
   }
   this.antecipar(f)
   if(op.especular)this.agil=false // Demais turnos usam a simulação anterior.
   this.log('fala',f)
   this.prontos={}
   for(const id of todos)if(id!==autor){
    this.prontos[id]=(async()=>{
     if(turno===2&&id===b){
      await pausa(op.pronto??9)
      c.pedido=null
      const status=op.cancelar?'cancelled':'completed'
      this.log('retorno',{autor:b,turno,operacao:'acompanhar',status})
      if(!op.cancelar){
       const valor={ponto,trecho:observado,intencao:op.final||op.intencao||'manter'}
       this.log('ferramenta',{autor:b,turno,operacao:'acompanhar',valor})
       this.log('autoria',{autor:b,turno,retida:!!op.retida})
       c.pendente={turno,consulta:{estado:op.pesquisa?'em_curso':'sem_consulta'}}
      }
     }
     if(turno===2&&id==='chief'&&op.outro)await pausa(op.outro)
     this.log('recebido',{autor:id,turno})
    })()
   }
  }
 }
 for(const id of todos){
  s.canais[id]={id,autor:id,esperas:new Set(),
   log(tipo,x){s.log(tipo,{autor:id,...x})},
   resolver(){this.pendente=null},
   async coordenar(k,n,estado,para,ctx){
    s.operacoes.push({k,id,n,estado,ctx})
    if(k==='preparar')return {pronto:true}
    if(k==='facilitar')return {proposta:'P',resumo:'R',clara:true,proximo:'T',acao:'consultar',tese:'T',alvo:0}
    if(k==='votar'&&id===b&&op.falhasVoto-->0)throw Error('Falha simulada ao votar')
    let acao='ouvir',voto=k==='votar'?'concordo':'fora'
    if(n===1&&(id==='engenharia'||id===b&&!op.semMao))acao='pedir'
    if(k==='votar'&&id===b&&s.votacoes===1&&op.falaAposVoto)acao='pedir'
    const material=acao==='pedir'
    return {acao,voto,pronta:true,material,alvo:n,para:'orador',motivo:'Teste',
            conteudo:material?'Ponto anterior ao fragmento.':''}
   }
  }
 }
 await deliberar(s,null,'Teste local da passagem')
 const [pressao,...outras]=s.entradas.filter(e=>e.pressao)
 assert.equal(outras.length,0)
 assert.equal(pressao.autor,b)
 assert.equal(pressao.turno,2)
 assert.equal(pressao.mao,!op.semMao)
 assert.equal(pressao.consulta,false)
 assert.equal(pressao.hipotese.voto,'fora')
 assert.equal(pressao.hipotese.parecer,undefined)
 assert.deepEqual(pressao.pressao,{ponto,ouvido:observado,intencao:op.intencao||'manter',em_curso:!op.especular,...(op.especular?{pedido_anterior:true}:{})})
 assert.deepEqual(eventos(s,'parcial').map(e=>e.campos),[
    {intencao:op.intencao||'manter'},{intencao:op.intencao||'manter',ponto,trecho:observado}])
 assert.equal(eventos(s,'prioridade').length,1)
 assert.equal(eventos(s,'passagem').length,1)
 assert.ok(s.eventos.findIndex(e=>e.tipo==='prioridade')<s.eventos.findIndex(e=>e.tipo==='retorno'))
 for(const v of eventos(s,'voto')){
  assert.ok(v.turno>2&&areas.includes(v.autor))
  assert.ok(eventos(s,'fala').some(f=>f.turno===v.turno&&f.rito==='consulta'))
  assert.ok(s.operacoes.some(x=>x.k==='votar'&&x.n===v.turno&&x.id===v.autor))
 }
 const c=eventos(s,'consulta').filter(e=>e.estado==='consenso')
 const fecho=eventos(s,'fala').filter(e=>e.rito==='fecho')
 if(op.semConsenso){
  assert.equal(c.length,0)
  assert.equal(fecho.length,0)
  assert.equal(eventos(s,'fala').at(-1).rito,'impasse')
 }else{
  assert.equal(c.length,1)
  assert.equal(fecho.length,1)
  assert.equal(fecho[0].turno,c[0].turno+1)
  assert.equal(fecho[0].autor,'chief')
  assert.deepEqual(eventos(s,'voto').filter(e=>e.turno===c[0].turno&&e.valido&&!e.mao&&e.voto==='concordo').map(x=>x.autor).sort(),[...areas].sort())
 }
 return s
}
for(const [nome,op,esperada] of [
 ['confirmação',{pronto:45},'pedir'],
 ['demora',{atraso:120},'reavaliar'],
 ['abstenção',{abster:true},'reavaliar'],
 ['mudança',{final:'ouvir'},'reavaliar']
])test('12 · Passagem especulativa diante de '+nome,async()=>{
 const s=await ensaio({semMao:true,intencao:'avaliar',acao:'pedir',especular:true,...op})
 assert.equal(passagem(s).acao,esperada)
 if(nome==='demora')assert.ok(eventos(s,'vez')[2].ms<eventos(s,'pressao')[0].ms)
 assert.equal(eventos(s,'vez')[2].autor,esperada==='pedir'?b:'chief')
})
const passagem=s=>eventos(s,'passagem')[0]
test('Mão pendente e parcial confirmado por cancelamento. A vez chega sem votação ou roteiro',async()=>{
 const s=await ensaio({cancelar:true,outro:40})
 assert.equal(passagem(s).acao,'manter')
 const terceira=eventos(s,'vez')[2]
 assert.equal(terceira.autor,b)
 assert.deepEqual(terceira.orientacao,{turno:2,acao:'manter',alvo:'a2',etapa:'pressao'})
 assert.equal(eventos(s,'decisao').filter(e=>e.turno===2).length,0)
 const outra=eventos(s,'recebido').find(e=>e.turno===2&&e.autor==='chief')
 assert.ok(passagem(s).ms<outra.ms&&outra.ms<=terceira.ms)
})
test('Sem mão anterior, pedido novo com leitura concluída pode obter a vez',async()=>{
 const s=await ensaio({semMao:true,intencao:'pedir'})
 assert.equal(passagem(s).acao,'pedir')
 assert.equal(eventos(s,'vez')[2].autor,b)
})
test('Desistência confirmada remove a mão. A área vota na consulta seguinte',async()=>{
 const s=await ensaio({intencao:'retirar'})
 assert.equal(passagem(s).acao,'retirar')
 assert.equal(eventos(s,'vez')[2].rito,'consulta')
 assert.equal(eventos(s,'voto').filter(v=>v.autor===b).length,1)
})
for(const [nome,op] of Object.entries({
 'desistência incompleta':{intencao:'retirar',cancelar:true},
 'pedido sem mão e sem conclusão':{semMao:true,intencao:'pedir',cancelar:true},
 'mudança durante a reconsideração':{final:'retirar'},
 'fonte retida':{retida:true},
 'pesquisa aberta':{pesquisa:true},
 'abstenção de Decisions':{abster:true},
 'resultado local sem API':{origem:'fallback'},
 'falha no pedido':{rejeitar:true}
}))test('Reavalia sem forçar fala ou voto diante de '+nome,async()=>{
 const s=await ensaio(op)
 assert.equal(passagem(s).acao,'reavaliar')
 assert.ok(s.operacoes.some(o=>o.k==='refletir'&&o.n===2&&o.id===b))
 assert.equal(eventos(s,'vez')[2].rito,'consulta')
})
test('Resposta depois de 1.100 ms não autoriza o salto',async()=>{
 const s=await ensaio({atraso:1350})
 const r=eventos(s,'pressao')[0],p=passagem(s),t=eventos(s,'vez')[2]
 assert.ok(r.ms-r.inicio>1100)
 assert.ok(t.ms<r.ms)
 assert.equal(p.acao,'reavaliar')
 assert.equal(t.rito,'consulta')
 console.log('Tempo sintético em ms',JSON.stringify({reavaliacao:p.ms-r.inicio,resposta:r.ms-r.inicio,proximaVez:t.ms-r.inicio}))
})
test('Voto truncado aciona nova coleta e só uma resposta entra no placar',async()=>{
 const s=await ensaio({falhasVoto:1})
 assert.equal(s.operacoes.filter(o=>o.id===b&&o.k==='votar').length,2)
 assert.equal(eventos(s,'voto').filter(v=>v.autor===b).length,1)
})
test('Área vota com mão levantada e fala. Consenso exige outra votação',async()=>{
 const s=await ensaio({falaAposVoto:true})
 const votos=eventos(s,'voto').filter(v=>v.autor===b)
 assert.equal(votos.length,2)
 assert.equal(votos[0].voto,'concordo')
 assert.ok(votos[0].mao&&votos[0].valido)
 assert.ok(eventos(s,'fala').some(x=>x.autor===b&&x.turno>votos[0].turno&&x.turno<votos[1].turno))
 assert.ok(eventos(s,'consulta').some(x=>x.turno===votos[0].turno&&x.estado==='reabrir'))
})
test('Falhas persistentes impedem voto indevido e encerramento por consenso',async()=>{
 const s=await ensaio({falhasVoto:50,semConsenso:true})
 assert.ok(eventos(s,'voto').filter(v=>v.autor===b).every(v=>v.valido===false&&v.voto==='abstenção'))
})
test('Mudar o fragmento descarta o pedido parcial sem mão. A consulta nunca passa pelo atalho',()=>{
 const p={autor:b,tipo:'parcial',turno:2,campos:{intencao:'pedir',ponto}}
 const f={turno:2,autor:'engenharia',rito:'debate'}
 const m={canais:{[b]:{}},eventos:[p],fila:[]}
 assert.equal(candidato(m,f).autor,b)
 assert.equal(candidato(m,{...f,rito:'consulta'}),undefined)
 m.eventos.push({tipo:'fragmento',turno:2,autor:b})
 assert.equal(candidato(m,f),undefined)
})
test('12 · Avaliar só permite consultar a passagem após pedido completo da mesma sessão e turno',()=>{
 const f={turno:2,autor:'engenharia',rito:'debate'}
 const t=(intencao,autor=b,turno=2)=>({tipo:'ferramenta',operacao:'acompanhar',turno,autor,valor:{intencao,ponto,trecho:observado}})
 const m={agil:true,canais:{[b]:{},produto:{}},eventos:[t('pedir'),t('avaliar')],fila:[]}
 assert.equal(candidato(m,f).intencao,'avaliar')
 for(const antes of [[],[t('pedir','produto'),t('ouvir','produto')],[t('pedir',b,1)],[t('pedir'),t('ouvir')],[t('pedir'),{tipo:'autoria',turno:2,autor:b,retida:true}]]){
  m.eventos=[...antes,t('avaliar')]
  assert.equal(candidato(m,f),undefined)
 }
})

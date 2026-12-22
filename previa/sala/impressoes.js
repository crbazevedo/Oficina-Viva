// Só observações públicas estruturadas. Uma intenção nunca abre a saída de áudio.
const texto=(x,n)=>typeof x==='string'?x.replace(/\s+/gu,' ').trim().slice(0,n):''
const mesmoAlvo=(a,b)=>a.tipo===b.tipo&&a.alvo.toLowerCase()===b.alvo.toLowerCase()
const tipos=['afirmacao','premissa','inferencia','conclusao','fonte','intencao','compromisso','comportamento','indefinido']
const niveis=['baixa','media','alta','incerta']
const atitudes=['esperar','preparar','esclarecer','sinalizar','intervir','retirar']
const estados=['provisoria','sustentada','revista','retirada']
const livre=new Set(['debate','correcao','revisao','informe'])
const nivel=x=>niveis.includes(x)?x:'incerta'
export function observacao(v){
 const d=v?.impressao
 if(!d||!texto(v.trecho,300)||!texto(d.alvo,180)||!texto(d.posicao,180)||!texto(d.evidencia,240))return
 const tipo=tipos.includes(d.tipo)?d.tipo:'indefinido'
 const estado=estados.includes(d.estado)?d.estado:'provisoria'
 return {tipo,alvo:texto(d.alvo,180),posicao:texto(d.posicao,180),evidencia:texto(d.evidencia,240),
  certeza:nivel(d.certeza),confianca:nivel(d.confianca),urgencia:nivel(d.urgencia),
  alternativa:texto(d.alternativa,180),revisaria:texto(d.revisaria,180),
  estado:tipo==='intencao'&&estado==='sustentada'?'provisoria':estado,
  janela:texto(d.janela,160),perda:texto(d.perda,180),
  proposta:atitudes.includes(d.proposta)?d.proposta:'esperar'}
}
export function fronteira(p,agora,ultimoSom){
 // A pausa jamais cria um pedido. Um respiro curto ou uma previsão de fim não bastam.
 return !!(p?.estavel&&p.voz&&p.rid&&!p.aviso&&!p.corte&&p.fim==null&&
  ultimoSom>p.inicio+900&&agora-ultimoSom>=290&&p.inicio+p.previsaoMs-agora>900)
}
export class Impressoes{
 constructor(m){
  this.m=m
  this.historico=new Map()
  this.pedidos=new Map()
 }
 referencias(autor){
  return [...(this.historico.get(autor)||new Map()).values()].slice(-3).map(e=>({
   ref:e.id,alvo:e.impressao.alvo,postura:e.impressao.posicao,estado:e.impressao.estado,turno:e.turno
  }))
 }
 anexar(v,entrada){
  const i=observacao(v)
  if(!i)return
  const h=this.historico.get(entrada.autor)
  const ant=h?.get(v.revisao_de)||[...(h?.values()||[])].reverse().find(x=>x.orador===entrada.orador&&
   mesmoAlvo(x.impressao,i)&&x.impressao.estado!=='retirada')
  entrada.impressao=i
  if(ant)entrada.anterior=ant.id
 }
 iniciar(turno,orador,rito){
  this.atual={turno,orador,rito}
 }
 emitir(p,etapa,dados={}){
  this.m.log('intervencao',{autor:p.autor,orador:p.orador,turno:p.turno,pedido:p.id,etapa,...dados})
 }
 registrar(entrada,r){
  if(this.m.ausentes?.has(entrada.autor)||!entrada.impressao||!r.id||r.origem!=='decisions'||!r.recibo||!r.atitude)return
  const {autor,turno,orador,fragmento,impressao,anterior=''}=entrada
  const h=this.historico.get(autor)||new Map()
  this.historico.set(autor,h)
  if(r.superada||h.has(r.id)||[...h.values()].some(x=>x.turno>turno||
    x.turno===turno&&x.fragmento>fragmento&&mesmoAlvo(x.impressao,impressao))){
   this.m.log('escuta_superada',{autor,turno,fragmento})
   return
  }
  const ant=h.get(anterior)
  const delta=ant?Object.keys(impressao).filter(k=>ant.impressao[k]!==impressao[k]):[]
  const a=this.atual,m=this.m
  const leitura=m.eventos.findLast(x=>x.tipo==='fragmento'&&x.turno===turno&&x.autor===autor)
  const msLeitura=leitura?.ms
  const e={autor,turno,orador,fragmento,msLeitura,item:leitura?.item,id:r.id,anterior,impressao,atitude:r.atitude,delta}
  if(ant)h.delete(anterior)
  h.set(r.id,e)
  m.log('impressao',e)
  if(!a||turno!==a.turno||a.fechada||a.corte||m.canais?.[orador]?.pedido?.fim!=null||m.n!==turno||m.finalizando||m.erro||autor==='chief'||autor===orador)return
  // Uma mesma pessoa pode ter uma pergunta e descobrir uma segunda urgência.
  // Uma revisão explícita tem precedência. Só substituir uma solicitação do mesmo alvo.
  const meus=this.ativos(turno).filter(x=>x.autor===autor)
  const velho=meus.find(p=>p.id===anterior)||meus.find(p=>mesmoAlvo(p.impressao,impressao))
  if(velho){
   if(a.corte)return
   this.pedidos.delete(velho.id)
   if(a.vez===velho)a.vez=null
   this.emitir(velho,'retirada',{revisao:r.id})
  }
  if(!['intervir','sinalizar','esclarecer'].includes(r.atitude)||r.abstencao_atitude||
     impressao.estado==='retirada'||this.pedidos.has(e.id))return
  // A consulta mantém seu voto protegido. O ouvinte levará o pedido para o voto.
  // A pergunta e a resposta já têm interlocutores. O terceiro participante
  // pode sinalizar agora e reconsiderar depois da confirmação, antes do voto.
  const par=m.parAberto
  const dirigido=par&&['pergunta','explicacao','confirmacao'][turno-par.origem-1]===a.rito&&
    par.autor!==autor&&par.para!==autor
  if(!livre.has(a.rito)&&a.rito!=='consulta'&&!dirigido)return
  if(dirigido)e.reverEm=par.origem+3
  this.pedidos.set(e.id,e)
  this.emitir(e,'solicitada',dirigido?{reverEm:e.reverEm,duvida:par.id}:{})
  if(a.previa||!livre.has(a.rito)||r.atitude!=='intervir'||a.vez||m.pressionado||this.retorno)return
  e.trecho=entrada.trecho
  // Só um titular negocia por vez. Reordenar os pedidos simultâneos antes
  // da consulta; pedidos já aceitos não são roubados por uma resposta veloz.
  queueMicrotask(()=>this.despachar(a))
 }
 despachar(a){
  if(a.buscando||a.vez||a.corte||a.fechada||this.atual!==a||this.m.pressionado||this.m.erro||this.m.finalizando||this.retorno)return
  const ordem={alta:0,media:1,incerta:2,baixa:3}
  const fila=this.m.fila
  const disponiveis=this.ativos(a.turno).filter(x=>!this.m.ausentes?.has(x.autor)&&x.trecho&&!x.tentou)
  disponiveis.sort((x,y)=>ordem[x.impressao.urgencia]-ordem[y.impressao.urgencia]||
   Number(fila.includes(y.autor))-Number(fila.includes(x.autor))||x.msLeitura-y.msLeitura)
  const prox=disponiveis[0]
  if(!prox)return
  prox.tentou=true;a.buscando=true
  this.negociar(prox,a,prox.trecho)
 }
 negociar(e,a,trecho){
  const m=this.m,inicio=m.agora()
  const entrada={autor:e.orador,turno:e.turno,objetivo:m.objetivo,pedido:e.id,solicitante:e.autor,
    retomada:texto(trecho,320),fila:[...m.fila]}
  const ultimo=()=>m.eventos.findLast(x=>x.tipo==='fragmento'&&x.turno===e.turno&&x.autor===e.autor)
  const leitura=ultimo()
  let timer
  const prazo=new Promise((_,falhar)=>{timer=setTimeout(()=>falhar(Error('Prazo')),800)})
  const tarefa=Promise.race([m.post('/negociar',{entrada}),prazo]).then(resultado=>{
   const atual=!m.ausentes?.has(e.autor)&&!m.ausentes?.has(e.orador)&&this.atual===a&&!a.fechada&&m.n===e.turno&&!m.pressionado&&!m.finalizando&&
    !a.previa&&!a.vez&&!m.erro&&m.canais?.[e.orador]?.pedido?.fim==null&&this.pedidos.get(e.id)===e&&m.agora()-inicio<=800
   const ok=atual&&!resultado.superada&&ultimo()===leitura&&e.item===leitura?.item&&resultado.origem==='decisions'&&!!resultado.recibo&&!resultado.abstencao&&
    ['ceder','breve','concluir'].includes(resultado.acao)
   m.log('negociacao',{autor:e.orador,turno:e.turno,pedido:e.id,solicitante:e.autor,inicio,resultado,aplicada:!!ok})
   if(ok){
    e.acordo=resultado.acao
    a.vez=e
    this.emitir(e,'concedida',{acordo:e.acordo})
   }else if(atual)this.emitir(e,'adiada',{motivo:'sem_concessao'})
  }).catch(()=>this.emitir(e,'adiada',{motivo:'indisponivel'}))
  m.analises.push(tarefa.finally(()=>{clearTimeout(timer);a.buscando=false;this.despachar(a)}))
 }
 ativos(n){return [...this.pedidos.values()].filter(p=>p.turno===n||p.turno<n&&n<=p.reverEm)}
 bloquear(n){return !!(this.ativos(n).length||this.retorno)}
 // A fila bloqueia o atalho que concederia a vez, não a análise privada.
 emDisputa(n){
  const a=this.atual
  return !!(a?.turno===n&&(a.buscando||a.corte||a.vez&&a.vez.acordo!=='concluir'||
    this.ativos(n).some(e=>e.trecho&&!e.tentou)))
 }
 cortar(canal,ultimoSom,ganho){
  const a=this.atual,p=canal?.pedido,e=a?.vez,m=this.m
  if(!e||m.ausentes?.has(e.autor)||m.ausentes?.has(e.orador)||a.previa||a.corte||a.fechada||e.acordo==='concluir'||m.pressionado||m.mic||m.erro||m.finalizando||
    m.n!==e.turno||canal.autor!==e.orador||this.pedidos.get(e.id)!==e||
    m.reservaVoz&&!(m.causal&&m.reservaVoz.fragmento)||!fronteira(p,m.agora(),ultimoSom))return
  // Uma reserva ainda fechada nunca pode ser cortada. Na faixa local já
  // audível, exigir a prova de memória do próprio autor e desconectar a saída.
  const vivo=canal.ponte?.ativos?.get(p.rid)
  if(vivo&&(!vivo.fontes.size||vivo.medicao?.fimAgendado<=m.ctx.currentTime||
     m.ctx.state&&m.ctx.state!=='running'))return
  const x=p.reserva
  if(p.privada&&(!x?.aberta||!x.confirmada||x.p!==p||x.rid!==p.rid||x.descartada||x.erro))return
  // Não interromper se a mesma sessão acabou de enviar mais evidência para reavaliação.
  if(m.canais?.[e.autor]?.pedido||m.cota?.parciais.has(e.autor)||!Number.isFinite(e.msLeitura)||m.eventos.some(x=>x.tipo==='fragmento'&&x.autor===e.autor&&x.turno===e.turno&&x.ms>e.msLeitura))return
  if(e.item&&m.eventos.findLast(x=>x.tipo==='fragmento'&&x.autor===e.autor&&x.turno===e.turno)?.item!==e.item)return
  a.corte=true
  ganho.gain.value=0
  p.corte={pedido:e.id,instante:m.agora(),ultimoSom,...(p.privada?{local:x.id}:{})}
  this.emitir(e,'pausa',{ultimoSom,resposta:p.rid})
  canal.pararSaida(p)
 }
 contexto(autor,turno){
  const meus=this.ativos(turno).filter(x=>x.autor===autor)
  const p=meus.find(x=>x===this.atual?.vez)||meus.find(x=>x.atitude==='intervir')||meus[0]
  if(p&&(p.reverEm??p.turno)===turno)return {papel:'solicitante',pedido:p.id,acordo:p.acordo||'fila'}
  if(this.retorno?.orador===autor&&this.retorno.turno+1===turno)
   return {papel:'retomar',pedido:this.retorno.id,acordo:this.retorno.acordo||'fila',pausa:!!this.retorno.corte}
 }
 encerrar(n){if(this.atual?.turno===n)this.atual.fechada=true}
 // Revalidar após a última amostra. Se o argumento caiu, devolver sem inventar uma objeção.
 escolher(n,rs,disponivel){
  const a=this.atual,volta=this.retorno
  const valido=r=>r&&!r.inconclusiva&&r.conteudo&&!['ouvir','retirar','refinar'].includes(r.acao)
  let candidato
  if(volta&&volta.turno+1===n){
   const r=rs.find(x=>x.autor===volta.orador)
   if(disponivel&&valido(r))candidato=r
   this.emitir(volta,candidato?'retomada':r&&!r.inconclusiva&&!r.material?'resolvida':'adiada',{em:n})
   this.retorno=null
  }
  for(const e of this.ativos(n)){
   if(e.reverEm>n)continue
   const r=rs.find(x=>x.autor===e.autor)
   this.pedidos.delete(e.id)
   if(disponivel&&e===a.vez&&valido(r)&&!candidato){
    candidato=r;e.corte=!!a.corte
    this.emitir(e,'iniciada',{em:n+1})
    this.retorno=e
   }else this.emitir(e,r&&!r.inconclusiva&&!r.material&&!valido(r)?'retirada':'adiada',{em:n})
  }
  return candidato
 }
}

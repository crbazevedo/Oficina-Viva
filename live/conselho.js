// A fala nasce no canal do agente. Somente papéis, tempo e estados tipados voltam à sala.
const areas=['produto','engenharia','qualidade']
const prioridades={
 produto:'Benefício para o usuário e recomendação concreta que o titular pode sustentar.',
 engenharia:'Exatidão dos cálculos, evidência técnica, custo e rastreabilidade.',
 qualidade:'Risco de conclusão enganosa, condição de contorno e verificabilidade.',
 chief:'Proteger participação e tempo. Pedir consulta quando a proposta estiver madura. Não votar.'
}
const limpar=(x,n=420)=>typeof x==='string'?x.trim().slice(0,n):''
const acoes=['ouvir','retirar','pedir','manter','reformular','refinar','esclarecer','corrigir','rever','ceder','sustentar']
const quer=a=>!['ouvir','retirar','refinar'].includes(a)
const intencao=(x,mao)=>acoes.includes(x)?x:mao?'manter':'ouvir'
const segundos=t=>Math.max(0,Math.floor(t/1000))
const porTurno=(ts,n)=>Number.isInteger(n)&&n>0&&n<=ts.length?'a'+n:''
const ceder=(p)=>p==='ceder'||p==='rever'
// Uma pergunta individual ou logística não convoca um voto.
export function consultaExpressa(voz){
 if(typeof voz!=='string')return false
 const perguntas=voz.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().match(/[^.!?？]+[?？]/g)||[]
 return perguntas.some(pergunta=>{
  const t=pergunta.trim().replace(/\s+/g,' ')
  return /\b(concordam|todo (o )?mundo (concorda|esta de acordo|e a favor|apoia)|voce concorda\b[^?？]*\balguem (ainda )?(tem|ve) (algo|alguma ressalva|alguma objecao)|apoiam|ratificam|ha consenso|estao (todos )?de acordo|todos (de acordo|a favor|favoraveis)|ha (alguma )?objec(ao|oes)|alguem (tem|ve) (alguma )?objec(ao|oes)|alguem (ainda )?tem (algo que (mudaria|pode mudar|possa mudar) (essa|esta|a) (decisao|escolha|proposta)|uma condicao (especifica )?que (impediria|impeca|impede) (seguir|avancar) com (o teste|a proposta|a recomendacao|o plano))|^(pessoal|gente|time),? podemos (seguir|avancar) com (o teste|a proposta|a recomendacao|o plano))\b/.test(t)
 })
}
export function votoCompleto(v,mao){
 return ['concordo','discordo','ressalva','abstenção'].includes(v?.voto)&&
   ['integral','adicional','incerto'].includes(v.alcance)&&
   (mao?['manter','retirar','reformular']:['pedir','ouvir']).includes(v.acao)&&
   ['mantem','ajusta','muda','em_aberto','sem_avaliacao'].includes(v.postura)&&
   typeof v.motivo==='string'&&!!v.motivo.trim()&&typeof v.posicao==='string'&&typeof v.ponto==='string'&&
   (!quer(v.acao)||!!v.ponto.trim())
}
export function alcanceDoVoto(v){
 // Campos ausentes não permitem concluir que o apoio é irrestrito.
 return v?.voto==='concordo'&&v.alcance!=='integral'
}
export function podeFechar({turno,voz,proposta,votos,fila,humano,pendencias}){
 const consulta=consultaExpressa(voz)
 return !!(consulta&&limpar(proposta)&&!fila.length&&!humano&&!pendencias.length&&
  votos.length===areas.length&&areas.every(a=>votos.some(v=>v.autor===a&&v.turno===turno&&
   v.voto==='concordo'&&!v.mao&&!v.material&&v.recebido)))
}
// Prioriza quem já sinalizou. Só campos públicos, do mesmo turno e autor.
// Não há voto ou atualização de convicção neste atalho.
export function candidato(m,f){
 if(!['abertura','debate','revisao','correcao','informe'].includes(f.rito)||f.autor==='ceo')return
 const trechos=m.eventos.filter(e=>e.turno===f.turno&&areas.includes(e.autor)&&e.autor!==f.autor)
 const parciais=new Map()
 for(const e of trechos){
  if(e.tipo==='fragmento'||e.tipo==='autoria'&&e.retida)parciais.delete(e.autor)
  if(e.tipo==='parcial')parciais.set(e.autor,e.campos)
  if(e.tipo==='ferramenta'&&e.operacao==='acompanhar')parciais.set(e.autor,e.valor)
 }
 // Uma revisão de um pedido real pode concorrer à passagem. Nunca inferir
 // uma mão a partir de um pensamento, de outro autor ou de um turno anterior.
 const retomando=([a,p])=>{
  if(!m.agil||p.intencao!=='avaliar'||!limpar(p.ponto)||m.canais[a].pedido)return false
  const recentes=trechos.filter(e=>e.autor===a&&(e.tipo==='ferramenta'&&e.operacao==='acompanhar'||e.tipo==='autoria'&&e.retida)).slice(-2)
  return recentes[0]?.valor?.intencao==='pedir'&&!!limpar(recentes[0].valor.ponto)&&recentes[1]?.valor===p
 }
 const autor=m.fila[0]||[...parciais].find(([,p])=>p.intencao==='pedir'&&limpar(p.ponto))?.[0]||
   [...parciais].find(retomando)?.[0]
 if(!autor||autor===f.autor)return
 const mao=m.fila[0]===autor
 const anterior=mao&&m.eventos.findLast(e=>e.tipo==='revisao'&&e.autor===autor)
 const p=parciais.get(autor)||{}
 const ponto=limpar(p.ponto,180)||limpar(anterior?.conteudo,180)
 if(!ponto&&!mao)return
 const intencao=p.intencao||(mao?'avaliar':'pedir')
 return {autor,mao,ponto,intencao,ouvido:limpar(p.trecho,180),em_curso:!!m.canais[autor].pedido}
}
function pediuDurante(m,autor){
 return m.eventos.some(e=>e.turno===m.n&&e.autor===autor&&
   (e.tipo==='parcial'&&['pedir','manter','reformular'].includes(e.campos.intencao)||
    e.tipo==='paralela'&&e.resultado.acao==='sinalizar'))
}
export async function deliberar(m,portaVoz,objetivo){
 m.prioridades=prioridades;m.objetivo=objetivo
 const inicio=m.agora(),prazo=inicio+m.minutos*60000,teto=Math.min(inicio+720000,prazo+90000)
 const tempo=()=>prazo-m.agora(),teses=[],falas=[],duracao={},pendencias=new Map()
 // Uma intenção que chegou tarde continua na memória da própria sessão.
 // A referência é só ao turno. Não pode virar voto, texto da fala ou vez automática.
 const reavaliar=new Map()
 let reserva,ultimoRapido=-1,previa
 m.orientacoes={}
 if(m.fluxo)m.antecipar=f=>{
  reserva=null
  const corte=m.impressoes?.atual?.corte&&m.impressoes.atual.vez
  if((m.impressoes?.bloquear(f.turno)&&!corte)||previa?.turno===f.turno||f.turno===ultimoRapido+1||tempo()<50000||m.pressionado)return
  const c=candidato(m,f)
  if(!c||corte&&(c.autor!==corte.autor||!['pedir','manter'].includes(c.intencao)||!c.ponto))return
  const {autor,mao,ponto,intencao,ouvido,em_curso}=c
  const inicio=m.agora(),turno=f.turno
  const revisando=!mao&&intencao==='avaliar'
  const hipotese={acao:revisando?'refinar':mao?intencao==='retirar'?'retirar':'manter':'pedir',voto:'fora',para:f.autor,
    motivo:limpar(ouvido,175),alvo:'a'+turno,conteudo:ponto,pronta:!!ponto,material:false}
  const pressao={ponto,intencao,ouvido,em_curso,...(revisando?{pedido_anterior:true}:{})}
  const entrada={autor,turno,objetivo,papel:prioridades[autor],mao,consulta:false,pressao,
   ultimo:{autor:f.autor,turno,texto:limpar(f.texto,950)},argumentos:teses.slice(-4),sintese:limpar(relato.resumo,400),hipotese}
  const pedido={autor,turno,inicio,hipotese,pressao}
  m.log('prioridade',{autor,turno,mao,inicio})
  reserva={...pedido,conclusao:m.post('/ponderar',{entrada}).then(resultado=>{
    m.log('pressao',{...pedido,resultado})
    if(resultado.origem!=='decisions'||resultado.abstencao||m.agora()-inicio>1100||turno!==m.n)return
    return resultado.acao
  }).catch(()=>undefined)}
 }
 async function passar(){
  if(!reserva||reserva.turno!==m.n)return false
  const {autor,turno,inicio:inicioPressao,conclusao,hipotese,pressao}=reserva
  reserva=null
  const restante=Math.max(0,1100-(m.agora()-inicioPressao))
  // A checagem especulativa só usa o tempo já gasto no transporte de áudio.
  // Não espera a resposta se o canal do interessado já ficou disponível.
  const acao=await Promise.race([conclusao,pressao.pedido_anterior?Promise.resolve():new Promise(resolve=>setTimeout(resolve,restante))])
  if(!acao)m.pendenciaPressao=conclusao
  const ultimo=m.eventos.findLast(e=>e.tipo==='autoria'&&e.autor===autor&&e.turno===turno)
  const pronto=m.canais[autor].pendente
  const confirmada=m.fila[0]===autor&&pressao.em_curso&&m.eventos.some(e=>e.tipo==='retorno'&&e.turno===turno&&
    e.autor===autor&&e.operacao==='acompanhar'&&e.status==='cancelled')
  const leitura=m.eventos.findLast(e=>e.tipo==='ferramenta'&&e.turno===turno&&e.autor===autor&&e.operacao==='acompanhar')
  const compativel=confirmada||pronto?.turno===turno&&!ultimo?.retida&&pronto?.consulta?.estado==='sem_consulta'&&
    leitura?.valor?.intencao===pressao.intencao&&(!pressao.pedido_anterior||
      acao==='pedir'&&limpar(leitura.valor.ponto,180)===pressao.ponto)
  const manter=compativel&&['pedir','manter'].includes(acao)&&!m.pressionado&&
    (!m.fila.length||m.fila[0]===autor)&&pressao.ponto&&tempo()>40000
  const retirar=!m.impressoes?.atual?.corte&&!confirmada&&compativel&&acao==='retirar'&&m.fila[0]===autor
  const efetiva=manter?acao:retirar?'retirar':'reavaliar'
  m.log('passagem',{autor,turno,acao:efetiva,motivo:manter?'vez_disponivel':retirar?'retirada_confirmada':'ouvir_fim'})
  if(!manter&&!retirar)return false
  m.log('revisao',{autor,turno,sessao:m.canais[autor].id,acao:efetiva,para:ultima.autor,alvo:hipotese.alvo,
    motivo:hipotese.motivo,conteudo:hipotese.conteudo,material:false,inconclusiva:false,msDecisao:m.agora()-inicioPressao})
  reavaliar.delete(autor)
  if(retirar){
   await Promise.all(Object.values(m.prontos||{}))
   fila(m.fila.filter(a=>a!==autor));pendencias.delete(autor)
   // A próxima oportunidade de rever o pedido virá com áudio novo.
   return {retirou:autor}
  }
  const tese={autor:ultima.autor,turno,id:'a'+turno,tese:limpar(ultima.texto,300),alvo:ultima.alvo||'',movimento:ultima.movimento||'propor'}
  teses.push(tese);m.log('argumento',tese)
  m.orientacoes[autor]={turno,acao:efetiva,alvo:hipotese.alvo,etapa:'pressao'}
  ultimoRapido=turno
  await Promise.all(Object.values(m.prontos||{}))
  if(m.impressoes?.atual?.corte){
   const r=m.eventos.findLast(e=>e.tipo==='revisao'&&e.turno===turno&&e.autor===autor)
   if(m.impressoes.escolher(turno,[r],true)!==r)throw Error('Cessão superada')
  }
  fila([autor,...m.fila])
  m.vinculo={alvo:tese.id,movimento:'propor'}
  await falar(autor,'debate',ultima.autor)
  return true
 }
 let tentativas=0,ultima,relato={},desejo='ouvir',informou=!portaVoz,rodadas=0,fechou=false,proxima,consultaFeita=false
 const fila=lista=>{m.fila=[...new Set(lista)];m.log('fila',{fila:[...m.fila]})}
 const perguntaAtual=()=>ultima.segmentos?.at(-1)?.texto||ultima.texto
 const emVotacao=()=>ultima.rito==='consulta'&&!!proxima&&consultaExpressa(perguntaAtual())
 const chamar=(a,k,estado='aguardar',para='orador')=>{
  const contexto=['facilitar','refletir','lapidar','votar'].includes(k)?
    {turno:m.n,orador:ultima.autor,rito:ultima.rito==='consulta'&&!emVotacao()?'debate':ultima.rito,mao:m.fila.includes(a),fila:[...m.fila],segundos:segundos(tempo()),ordem:falas.map(f=>f.autor)}:undefined
  if(contexto&&previa?.turno===m.n&&!previa.liberada)contexto.legenda_em_reproducao=previa.texto
  const palavra=m.impressoes?.contexto(a,m.n)
  if(contexto&&palavra)contexto.palavra=palavra
  if(contexto&&reavaliar.has(a))contexto.reavaliar_pedido_do_turno=reavaliar.get(a)
  return m.canais[a].coordenar(k,m.n,estado,para,contexto)
 }
 async function avaliar(autor,hipotese,etapa){
  const turno=m.n
  const entrada={autor,turno:m.n,objetivo,papel:prioridades[autor],mao:m.fila.includes(autor),consulta:emVotacao(),
   ultimo:{autor:ultima.autor,turno:m.n,texto:limpar(ultima.texto,950)},argumentos:teses.slice(-6),
   sintese:limpar(relato.resumo,400),hipotese}
  let resultado
  try{resultado=await m.post('/ponderar',{entrada})}
  catch{resultado={origem:'fallback',motivo:'sem_resposta',acao:hipotese.acao,abstencao:true,ms:0}}
  m.log('decisao',{autor,turno,etapa,hipotese,resultado})
  if(hipotese.parecer&&m.origens?.[autor]){
   m.log('conviccao',{autor,turno,etapa,origem:m.origens[autor],...hipotese.parecer})
  }
  return resultado
 }
 async function ferramenta(autor,k){
  const turno=m.n
  try{return await chamar(autor,k)}
  catch(e){
   if(m.erro||m.canais[autor].pedido)throw e
   m.log('incidente',{autor,sessao:m.canais[autor].id,turno,operacao:k,texto:e.message})
   return {}
  }
 }
 function ajustar(acao,h,mao,consulta,voto){
  if(acao==='refinar')acao=h.pronta&&h.conteudo&&quer(h.acao)?h.acao:mao?'retirar':'ouvir'
  if(consulta&&voto==='concordo'&&!h.material&&!['corrigir','rever','esclarecer'].includes(acao))acao=mao?'retirar':'ouvir'
  if(quer(acao)&&(!h.pronta||!h.conteudo))acao=mao?'retirar':'ouvir'
  if(h.material&&h.pronta&&h.conteudo&&quer(h.acao)&&!quer(acao))acao=h.acao
  if(consulta&&voto!=='concordo'&&h.conteudo&&h.pronta&&!quer(acao))acao='pedir'
  if(mao&&acao==='ouvir')acao='retirar'
  return acao
 }
 // A reserva e a concessão usam a mesma ordem. Só ordenar() altera a fila.
 function comparar(a,b){
  const classe=r=>r.acao==='corrigir'?0:r.acao==='rever'&&ultima.rito==='correcao'&&falas.at(-2)?.autor===r.autor?1:
   ceder(r.acao)?2:r.acao==='esclarecer'?3:r.material?4:5
  return classe(a)-classe(b)||Number(m.fila.includes(b.autor))-Number(m.fila.includes(a.autor))||
   (duracao[a.autor]||0)-(duracao[b.autor]||0)
 }
 function reservar(t,r){
  if(!m.privada||!t?.lote||t.lote.liberada)return
  t.candidatura=r
  preverVoz(t.lote)
 }
 function preverVoz(l){
  if(l.liberada||l!==previa||l.turno!==m.n||m.falaConcluida?.turno===l.turno||
     m.impressoes?.emDisputa?.(m.n)||m.pressionado||m.mic||m.reservaVoz||m.erro||m.finalizando||m.encerrada)return
  const tarefas=[...l.tarefas.values()]
  const todas=tarefas.map(v=>v.candidatura)
  const candidatos=todas.filter(x=>x&&x.autor!=='chief'&&quer(x.acao)&&x.conteudo)
  const foco=m.impressoes?.atual?.vez?.autor||m.impressoes?.retorno?.orador
  const primeira=foco?candidatos.find(x=>x.autor===foco):candidatos.sort(comparar)[0]
  if(primeira){
   // Uma hipótese da própria área pode adiar a reserva, nunca obtê-la.
   // O prazo corre durante a fala, sem promessa na passagem da palavra.
   if(!foco&&!l.esgotada&&tarefas.some(t=>t.indicacao&&comparar(t.indicacao,primeira)<0)){
    l.esperaVoz??=setTimeout(()=>{
     l.esgotada=true
     try{preverVoz(l)}catch(e){m.falhar(e)}
    },240)
    return
   }
   if(l.esperaVoz!=null){clearTimeout(l.esperaVoz);l.esgotada=true}
   const {autor,acao,para}=primeira
   const rito=foco===autor?'debate':acao==='corrigir'?'correcao':ceder(acao)||acao==='sustentar'?'revisao':
    acao==='esclarecer'&&areas.includes(para)&&tempo()>76000&&troca<2&&m.n<=17?'pergunta':'debate'
   m.canais[autor].prepararVoz(l,rito,para,acao)
  }else if(todas.every(Boolean)&&l.autor!=='chief'&&
   m.fila.every(a=>todas.some(x=>x.autor===a&&x.acao==='retirar'))&&
   !pendencias.size&&!reavaliar.size&&todas.some(x=>x.autor==='chief'&&x.clara)&&
   todas.every(x=>x.autor==='chief'||!x.material)){
   if(m.impressoes?.retorno||m.impressoes?.atual?.vez)return
   m.canais.chief.prepararVoz(l,'consulta','orador','consultar')
  }
 }
 async function considerar(autor,trabalho){
  await (trabalho?.audio||m.prontos?.[autor])
  const mao=m.fila.includes(autor)
  const consulta=emVotacao()
  const fase=estado=>m.log('reflexao',{autor,turno:m.n,estado,mao})
  fase(mao||reavaliar.has(autor)?'reconsiderando':'pensando')
  let h,d,acao,voto,para,falha=false
  for(let i=0;i<2;i++){
   // Outra área pode receber a palavra enquanto esta aguarda nova evidência.
   // Nunca transformar um erro técnico em voto ou desistência.
   if(i&&falha&&m.fluxo&&!consulta&&!mao&&!pendencias.has(autor)&&
      ['abertura','debate','informe'].includes(ultima.rito)&&!pediuDurante(m,autor))break
   if(i)fase('refinando')
   const k=i&&!falha?'lapidar':consulta?'votar':'refletir'
   const v={...await ferramenta(autor,k)}
   if(m.agil&&trabalho){
    // Vale tanto para um retorno Live tardio quanto para Decisions ainda em voo.
    if(acoes.includes(v.acao))trabalho.retomar=v.material===true||!['ouvir','retirar'].includes(v.acao)
    if(trabalho.destacado)return null
   }
   if(m.agil&&k==='votar'){
    if(!votoCompleto(v,mao)){falha=true;continue}
    v.conteudo=v.ponto.trim()
    v.pronta=!!v.conteudo
    v.material=v.voto!=='concordo'||v.alcance!=='integral'||quer(v.acao)
    v.para='orador'
   }
   if(trabalho?.destacado){
    // O resultado permanece no histórico da sessão. Reavaliar no próximo
    // recorte de áudio em vez de reproduzir a intenção da rodada anterior.
    m.canais[autor].resolver()
    return null
   }
   if(!acoes.includes(v.acao)||!mao&&['manter','reformular','retirar'].includes(v.acao)){falha=true;continue}
   falha=false
   if(consulta&&m.condicoes&&alcanceDoVoto(v))v.material=true
   const respostaDireta=v.para==='orador'||v.para===ultima.autor
   const alvo=porTurno(falas,v.alvo)||(respostaDireta&&['rever','corrigir','sustentar','esclarecer','ceder'].includes(v.acao)?'a'+m.n:'')
   const citado=alvo&&falas[Number(alvo.slice(1))-1]?.autor
   para=Object.hasOwn(prioridades,v.para)&&v.para!==autor?v.para:citado&&citado!==autor?citado:ultima.autor
   if(!voto)voto=['concordo','discordo','ressalva'].includes(v.voto)?v.voto:'abstenção'
   h={acao:v.acao,motivo:limpar(v.motivo,250),conteudo:limpar(v.conteudo),alvo,para,pronta:v.pronta===true,material:v.material===true,voto}
   if(m.origens?.[autor]){
    const postura=['mantem','ajusta','muda','em_aberto'].includes(v.postura)?v.postura:'sem_avaliacao'
    const posicao=limpar(v.posicao,300),fundamento=limpar(v.fundamento,300)
    h.parecer={postura,posicao,fundamento}
   }
   if(trabalho?.lote&&h.pronta&&h.conteudo&&quer(h.acao))
    trabalho.indicacao={autor,acao:h.acao,material:h.material}
   d=await avaliar(autor,h,k)
   if(trabalho?.lote)trabalho.indicacao=null
   if(trabalho?.destacado)return null
   acao=intencao(d.acao,mao)
   if(m.fluxo&&consulta)break
   if(m.fluxo&&['ouvir','retirar'].includes(h.acao)&&!h.material)break
   if(acao!=='refinar'&&(!quer(acao)||h.pronta&&h.conteudo)&&!(h.material&&!quer(acao)&&!i))break
  }
  if(falha||!h){
   h={material:true,pronta:false,conteudo:'',motivo:'Avaliação inconclusiva.',alvo:'',acao:'ouvir'}
   d={ms:0};voto='abstenção';acao='refinar';para=ultima.autor
  }
  if(trabalho?.fimDoAudio){
   if(!falha)reservar(trabalho,{autor,acao:ajustar(acao,h,mao,consulta,voto),para,conteudo:h.conteudo,material:h.material,alvo:h.alvo})
   // O conteúdo do voto é provisório. Nada entra na fila, no placar ou
   // na concessão antes de o canal confirmar o restante da reprodução.
   if(consulta&&!falha&&voto==='concordo'&&!h.material&&!quer(acao)&&!mao&&m.consenso){
    trabalho.lote.apoios.add(autor)
    if(trabalho.lote.apoios.size===areas.length&&!pendencias.size&&!m.fila.length)
     m.canais.chief.conferirPosicoes?.(trabalho.lote.texto,trabalho.lote)
   }
   await trabalho.fimDoAudio
   if(trabalho.destacado)return null
  }
  acao=ajustar(acao,h,mao,consulta,voto)
  // Uma falha técnica não é retirada voluntária. Preserve a mão até nova avaliação.
  if(falha&&mao)acao='manter'
  const r={autor,sessao:m.canais[autor].id,turno:m.n,acao,para,alvo:h.alvo,motivo:h.motivo,conteudo:h.conteudo,material:h.material,inconclusiva:falha,msDecisao:d.ms}
  if(h.material&&(!quer(acao)||falha))pendencias.set(autor,r)
  else pendencias.delete(autor)
  if(!falha)reavaliar.delete(autor)
  fase('pronto')
  if(m.fluxo&&!falha)m.orientacoes[autor]={turno:m.n,acao,alvo:h.alvo||'',etapa:consulta?'votar':'refletir'}
  // Tornar a revisão disponível no mesmo instante em que entra no diário.
  // O último recibo pode liberar a fila antes do .then da tarefa.
  if(trabalho){trabalho.resposta=r;trabalho.pronto=true}
  m.log('revisao',r)
  if(consulta){
   r.voto={autor,turno:m.n,voto,valido:!falha, motivo:h.motivo,mao:quer(acao),material:h.material,
    recebido:m.eventos.some(e=>e.tipo==='recebido'&&e.turno===m.n&&e.autor===autor)}
   m.log('voto',r.voto)
  }
  return r
 }
 async function facilitar(trabalho){
  await (trabalho?.audio||m.prontos?.chief)
  const autor='chief'
  m.log('reflexao',{autor,turno:m.n,estado:'pensando',mao:false})
  let v=await ferramenta(autor,'facilitar')
  if(trabalho?.destacado)return
  if(m.continua&&!v.acao){
   // Um erro do provedor não pode se tornar hipótese do moderador.
   // Repetir só a chamada silenciosa, sem reemitir fala nem voto.
   await new Promise(resolve=>setTimeout(resolve,850))
   if(trabalho?.destacado)return
   v=await ferramenta(autor,'facilitar')
   if(trabalho?.destacado)return
   if(!v.acao){
    if(trabalho?.fimDoAudio)await trabalho.fimDoAudio
    if(trabalho?.destacado)return
    m.moderacaoIndisponivel=m.n
    m.log('estado',{texto:'Moderação indisponível. Sem autorização para encerrar por acordo.'})
    return
   }
  }
  const alvo=porTurno(teses,v.alvo)||ultima.alvo||''
  // A frase do colega tem precedência sobre a interpretação do moderador.
  const movimento=v.movimento==='perguntar'&&!/[?？]/.test(ultima.texto)?'propor':v.movimento
  const tese={autor:ultima.autor,turno:m.n,id:'a'+m.n,tese:limpar(ultima.texto,300),alvo,movimento:movimento||'propor'}
  const s={autor,sessao:m.canais.chief.id,turno:m.n,acao:v.acao||'seguir',resumo:limpar(v.resumo),proposta:limpar(v.proposta),proximo:limpar(v.proximo),clara:v.clara===true}
  const d=await avaliar(autor,{acao:v.acao==='consultar'||v.acao==='focalizar'?'pedir':'ouvir',motivo:s.resumo,
    conteudo:s.proposta,alvo:tese.id,pronta:s.clara,material:false},'facilitar')
  if(trabalho?.fimDoAudio){
   reservar(trabalho,{autor,clara:s.clara&&!!s.proposta&&!!s.proximo})
   await trabalho.fimDoAudio
  }
  if(trabalho?.destacado)return
  teses.push(tese);m.log('argumento',tese)
  if(s.resumo&&s.proximo)m.log('sintese',s)
  if(m.fluxo)m.orientacoes.chief={turno:m.n,acao:d.acao,alvo:tese.id,etapa:'facilitar'}
  if(trabalho)trabalho.pronto=true
  desejo=d.acao
  relato=s
  m.log('reflexao',{autor,turno:m.n,estado:'pronto',mao:false})
 }
 // A legenda provém exclusivamente do response.done do orador. Usá-la em
 // ferramentas silenciosas é reversível. Só um parecer pronto permite reservar áudio privado.
 if(m.continua)m.prever=(f,iniciar)=>{
  if(m.n!==f.turno||previa?.turno===f.turno||m.pressionado||
     falas.length!==m.n-1||!f.texto||f.texto.length>1500||
     !['abertura','debate','informe','correcao','revisao','confirmacao','consulta'].includes(f.rito)||
     f.rito==='consulta'&&(!proxima||m.reconsulta))return false
  const c=m.canais[f.autor],p=c.pedido
  if(!p?.voz||p.fim!=null||p.estavel!==f.texto||p.rid!==f.resposta||p.aviso)return false
  const lote=previa={...f,apoios:new Set(),tarefas:new Map(),liberada:false}
  ultima=f
  falas.push(f)
  const partes=iniciar()
  if(f.autor==='chief'||f.rito==='confirmacao'){
   // O servidor já concluiu a geração. Resta a reprodução no dispositivo.
   // Manter o identificador do áudio separado da nova solicitação silenciosa.
   c.reproducao=p;c.pedido=null
   if(f.rito==='confirmacao'){
    // A confirmação é a própria resposta do autor da dúvida. Seu juízo
    // é privado até o fim da fala e não bloqueia as reflexões dos demais.
    lote.resolucao=ferramenta(f.autor,'resolucao')
    lote.resolucao.catch(e=>m.falhar(e))
   }
  }
  for(const a of ['chief',...areas.filter(a=>a!==f.autor)]){
   const t={autor:a,turno:f.turno,lote,audio:partes[a]||Promise.resolve()}
   t.fimDoAudio=new Promise((ok,fail)=>{t.liberar=()=>Promise.resolve(m.prontos?.[a]).then(ok,fail)})
   // Uma consulta de dados ou uma leitura em curso retém apenas este canal.
   // Sem trecho entregue, ele só começa após receber o áudio integral.
   if(partes[a]===null)t.audio=t.fimDoAudio
   lote.tarefas.set(a,t)
   t.fim=(a==='chief'?facilitar(t):considerar(a,t)).then(r=>{t.pronto=true;t.resposta=r;return {autor:a,r}})
   t.fim.catch(e=>m.falhar(e))
  }
  return true
 }
 async function falar(autor,rito,para='orador'){
  if(m.prontos)await Promise.all(Object.values(m.prontos))
  if(autor==='ceo')m.emVoz=true
  else {
   await m.canais[autor].fundo
   for(let i=0;i<2;i++){
    let disponibilidade
    try{disponibilidade=await chamar(autor,'preparar',rito,para)}
    catch(e){
     if(m.erro||m.canais[autor].pedido)throw e
     m.log('incidente',{autor,sessao:m.canais[autor].id,turno:m.n,operacao:'preparar',texto:e.message})
     if(i)throw Error('Concessão indisponível para '+autor)
     continue
    }
    if(disponibilidade?.pronto===true)break
    if(i)throw Error('Canal ainda indisponível para '+autor)
   }
  }
  for(const c of Object.values(m.canais))if(!c.fundo)c.resolver?.()
  m.placar=null
  reavaliar.delete(autor)
  if(m.fila.includes(autor))fila(m.fila.filter(a=>a!==autor))
  // Um recibo fora da janela só entra na auditoria. A próxima voz segue sem esperá-lo.
  const recibo=m.pendenciaPressao
  m.pendenciaPressao=null
  await m.transmitir(autor,rito)
  if(recibo)await recibo
  if(autor==='ceo'){await m.microfone(false);m.mic=null;m.emVoz=false}
  ultima=m.eventos.find(e=>e.tipo==='fala'&&e.turno===m.n)
  if(rito==='consulta'&&m.consenso&&(ultima.segmentos||m.reconsulta)){
   m.reconsulta=false
   proxima=perguntaAtual()
   m.log('consulta',{estado:'reformulada',turno:m.n,proposta:proxima,pergunta:proxima})
  }
  if(previa?.turno===m.n){
   if(ultima.texto!==previa.texto||ultima.resposta!==previa.resposta||ultima.autor!==previa.autor||ultima.segmentos)
    throw Error('Reprodução divergente da legenda provisória')
   falas[m.n-1]=ultima
   previa.liberada=true
   clearTimeout(previa.esperaVoz)
   for(const t of previa.tarefas.values())t.liberar()
  }else falas.push(ultima)
  duracao[autor]=(duracao[autor]||0)+(ultima.segmentos||[ultima]).reduce((t,f)=>t+f.fim-f.inicio,0)
  if(autor===portaVoz)informou=true
  pendencias.delete(autor)
 }
 function ordenar(rs){
  const prev=m.fila
  const ativos=rs.filter(r=>quer(r.acao)).sort(comparar)
  const mantidas=m.agil?prev.filter(a=>!rs.some(r=>r.autor===a)):[]
  fila([...ativos.map(r=>r.autor),...mantidas])
  return ativos
 }
 // Trabalho de quem ainda não sinalizou continua na própria sessão.
 // Não pode votar, deferir uma objeção ou obter a vez com uma leitura antiga.
 // Seu próximo áudio continua sendo captado e só a análise dele aguarda o canal.
 async function ouvirEmParalelo(ativa){
  const turno=m.n, processos=new Map()
  let limite
  for(const autor of ativa){
   const c=m.canais[autor], t={autor}
   t.sinal=new Promise(ok=>t.soltar=ok)
   t.trabalho=considerar(autor,t)
   processos.set(autor,t)
   t.vista=Promise.race([t.trabalho,t.sinal]).then(r=>{
    if(!r||limite||!quer(r.acao)||r.inconclusiva||!r.conteudo)return r
    limite=setTimeout(()=>{
     if(m.n!==turno||m.erro)return
     for(const [a,x] of processos){
      const canal=m.canais[a],p=canal.pedido
      if(a===autor||a===portaVoz&&!informou||m.fila.includes(a)||pendencias.has(a)||pediuDurante(m,a)
        ||p?.turno!==turno||p.operacao!=='refletir'||!p.rid||p.cancelamento)continue
      x.destacado=true
      m.log('segundo_plano',{autor:a,turno,sessao:canal.id,resposta:p.rid})
      canal.fundo=x.trabalho.finally(()=>{canal.fundo=null})
      canal.fundo.catch(e=>m.falhar(e))
      x.soltar(null)
     }
    },900)
    return r
   })
  }
  try{
   const [, ...rs]=await Promise.all([facilitar(),...[...processos.values()].map(x=>x.vista)])
   return rs.filter(Boolean)
  }finally{clearTimeout(limite)}
 }
 // O primeiro pedido pronto pode abrir a próxima vez. Quem ainda está trabalhando
 // conclui na mesma sessão, sem alterar retroativamente voto, fila ou concessão.
 async function escutarLivre(ativa){
  const turno=m.n
  const tarefas=new Map()
  for(const autor of ['chief',...ativa]){
   if(previa?.turno===turno){
    tarefas.set(autor,previa.tarefas.get(autor));continue
   }
   const t={autor,turno}
   tarefas.set(autor,t)
   t.fim=(autor==='chief'?facilitar(t):considerar(autor,t)).then(r=>{t.pronto=true;t.resposta=r;return {autor,r}})
   t.fim.catch(e=>m.falhar?.(e))
  }
  const respostas=[]
  let escolhido
  while(tarefas.size){
   const {autor,r}=await Promise.race([...tarefas.values()].map(t=>t.fim))
   tarefas.delete(autor)
   if(r)respostas.push(r)
   const pode=r&&!r.inconclusiva&&quer(r.acao)&&r.conteudo
   if(pode&&!escolhido)escolhido=r
   // Não deixar um atraso retirar uma mão, forçar a consulta ou perder a prioridade do CEO.
   if(!escolhido||m.impressoes?.bloquear(turno)||m.pressionado||tempo()<65000||turno>=20||!informou)continue
   // Áudio e canal do próximo precisam estar prontos. Nunca aguardar o juízo dos demais.
   await Promise.all(Object.values(m.prontos||{}))
   if(m.pressionado)continue
   // Respostas que ficaram prontas durante a confirmação de transporte
   // pertencem à fila atual, jamais a um trabalho tardio.
   for(const [a,t] of tarefas)if(t.pronto){
    if(t.resposta)respostas.push(t.resposta)
    tarefas.delete(a)
   }
   m.primeiroLivre=turno
   for(const [a,t] of tarefas){
    const c=m.canais[a]
    if(a==='chief'&&!teses.some(x=>x.turno===turno)){
     const base={autor:ultima.autor,turno,id:'a'+turno,tese:limpar(ultima.texto,300),alvo:ultima.alvo||'',movimento:ultima.movimento||'propor'}
     teses.push(base);m.log('argumento',base)
    }
    t.destacado=true
    m.log('paralelo_livre',{turno,autor:a,sessao:c.id,pronto:escolhido.autor,operacao:c.pedido?.operacao||'avaliacao'})
    c.fundo=t.fim.then(()=>{
     c.resolver()
     if(t.retomar)reavaliar.set(a,turno)
     m.log('retomou_escuta',{turno,autor:a,sessao:c.id,retomar:!!t.retomar})
    }).finally(()=>{c.fundo=null})
    c.fundo.catch(e=>m.falhar(e))
   }
   break
  }
  return respostas
 }
 async function ouvir(exceto=[]){
  const adiavel=m.fluxo&&!exceto.length&&['abertura','debate','informe'].includes(ultima.rito)
  const turno=m.n,ativa=areas.filter(a=>a!==ultima.autor&&!exceto.includes(a))
  // semVotacao só lembra o Chief de pedir um voto explícito. Uma pergunta
  // ambígua continua sendo debate, inclusive nas falas que vierem a seguir.
  const livre=['abertura','debate','informe','correcao','revisao','confirmacao'].includes(ultima.rito)
    ||m.continua&&ultima.rito==='consulta'
  if(m.agil&&!emVotacao()&&!exceto.length&&livre)return escutarLivre(ativa)
  if(previa?.turno===turno){
   const rs=await Promise.all([...previa.tarefas.values()].map(t=>t.fim))
   return rs.map(x=>x.r).filter(Boolean)
  }
  if(adiavel&&m.versao)return ouvirEmParalelo(ativa)
  let limite
  const participante=async a=>{
   const r=await considerar(a)
   if(adiavel&&!limite&&quer(r.acao)&&!r.inconclusiva&&r.conteudo){
    // A vontade já confirmada de um colega não precisa aguardar uma segunda
    // tentativa de quem ainda não pediu a palavra. O voto permanece obrigatório.
    limite=setTimeout(()=>{
     if(m.n!==turno||m.erro)return
     for(const outro of ativa)if(outro!==a&&!m.fila.includes(outro)&&
        !pendencias.has(outro)&&!pediuDurante(m,outro))m.canais[outro].adiarReflexao?.(turno)
    },900)
   }
   return r
  }
  try{
   const rs=await Promise.all([facilitar(),...ativa.map(participante)])
   return rs.slice(1)
  }finally{clearTimeout(limite)}
 }
 let troca=0
 async function esclarecer(r){
  const {autor,para}=r
  const d={id:'d'+(++troca),autor,para,origem:m.n,estado:'aberta',pergunta:null,explicacao:null,confirmacao:null,motivo:r.motivo}
  m.log('duvida',d)
  // O diálogo dirigido já tem interlocutores escolhidos. O vínculo prende
  // a previsão à pergunta, sem definir o conteúdo da resposta.
  m.parAberto=d
  await falar(autor,'pergunta',para);d.pergunta=m.n
  // No par de esclarecimento a vez já foi concedida pelo pedido dirigido.
  // Todos ouvem. A revisão conjunta acontece depois de confirmada a resposta.
  if(!m.agil)ordenar(await ouvir([para]))
  await falar(para,'explicacao',autor);d.explicacao=m.n
  if(!m.agil)ordenar(await ouvir([autor]))
  await falar(autor,'confirmacao',para);d.confirmacao=m.n
  const avaliacao=await (previa?.turno===m.n&&previa.resolucao||ferramenta(autor,'resolucao'))
  m.parAberto=null
  d.estado=avaliacao.estado==='esclarecida'?'esclarecida':'pendente'
  d.motivo=limpar(avaliacao.motivo)||'Falta verificar a resposta.'
  m.log('duvida',d)
  if(d.estado==='pendente')pendencias.set(autor,d)
 }
 const humano=()=>!!(m.mic&&m.pressionado)
 m.discussao=true
 await falar('produto','abertura')
 while(m.n<24){
  const consulta=emVotacao()
  if(ultima.rito==='consulta'&&!consulta){
   // Um pedido de voto ausente deve ser comunicado explicitamente ao Chief.
   m.semVotacao=true
   m.log('consulta',{estado:'sem_votacao',turno:m.n,proposta:proxima,pergunta:ultima.texto})
  }
  if(reserva)await m.prontos?.[reserva.autor]
  const passo=await passar()
  if(passo===true)continue
  const rs=await ouvir(passo?.retirou?[passo.retirou]:[])
  if(m.prontos)await Promise.all(Object.values(m.prontos))
  // A confirmação agora inclui todo o áudio. Nem a hipótese nem um
  // acordo de devolução sobrevivem à desistência do próprio participante.
  const prioridade=m.impressoes?.escolher(m.n,rs,!consulta&&!m.pressionado&&m.n<21&&m.agora()<teto&&m.moderacaoIndisponivel!==m.n)
  const pedidos=ordenar(rs)
  if(m.moderacaoIndisponivel===m.n)break
  const limite=m.agora()>=teto||m.n>=21
  if(consulta){
   rodadas++;consultaFeita=true
   const votos=rs.map(r=>r.voto)
   const proposta=proxima
   let seguro=podeFechar({turno:m.n,voz:perguntaAtual(),proposta,votos,fila:m.fila,humano:humano()||m.pressionado,pendencias:[...pendencias.values(),...reavaliar.values()]})
   let revisao
   if(m.consenso&&seguro){
    // Conservar a ferramenta do Chief até haver uma concessão ou alerta.
    if(!m.continua)m.canais.chief.resolver()
    revisao=await m.canais.chief.contrastar('votos',perguntaAtual())
    seguro=['alinhado','manter'].includes(revisao)&&!m.pressionado&&!m.fila.length
   }
   const reabrir=!!revisao&&!seguro&&!m.pressionado
   const estado=seguro?'consenso':limite||rodadas>=3||reabrir&&tentativas>=4?'impasse':'reabrir'
   m.placar={rodada:rodadas,estado,votos:areas.map(a=>votos.find(v=>v.autor===a)?.voto||'abstenção'),maos:[...m.fila]}
   m.log('consulta',{estado,turno:m.n,proposta,pergunta:ultima.texto})
   if(m.condicoes){
    // O placar viaja junto com os motivos textuais. Só o Chief o recebe.
    m.placar.motivos=areas.map(a=>votos.find(v=>v.autor===a)?.motivo||'')
    if(m.continua)m.placar.condicionados=areas.filter(a=>votos.some(v=>v.autor===a&&v.voto==='concordo'&&v.material))
   }
   if(seguro){
    fechou=true
    m.finalizando=true;m.discussao=false
    await m.microfone(false)
    await falar('chief','fecho')
    break
   }
   if(estado==='impasse')break
   if(reabrir){
    // Não transferir votos. O texto que valerá é o da nova pergunta audível.
    m.reconsulta=true;tentativas++
    m.log('consulta',{turno:m.n+1,estado:'aberta',proposta:proxima,
      razao:revisao==='reconsultar'?'revisao_chief':'verificacao_inconclusiva'})
    await falar('chief','consulta')
    continue
   }
  }
  if(humano()){await falar('ceo','debate');continue}
  if(prioridade){
   const {autor,alvo,para}=prioridade
   m.vinculo={alvo,movimento:'propor'}
   await falar(autor,'debate',para)
   continue
  }
  if(limite&&consultaFeita)break
  const p=pedidos.find(r=>!r.inconclusiva)
  const forcarConsulta=limite||tempo()<65000&&!consultaFeita||
    (m.fluxo&&consultaFeita&&!consulta&&rodadas<3&&relato.clara&&tempo()<40000)
  const temPrioridade=p&&['corrigir','rever','sustentar','ceder'].includes(p.acao)
  if(!informou&&!temPrioridade&&!limite&&(!p||p.acao!=='esclarecer'||p.para!==portaVoz)){
   await falar(portaVoz,'informe','produto')
   continue
  }
  const checarTempo=m.fluxo&&!consulta&&informou&&relato.clara&&relato.proposta&&relato.proximo&&
   quer(desejo)&&m.n>=4&&rodadas<2&&!temPrioridade&&p?.acao!=='esclarecer'
  const consultarAgora=checarTempo||!consulta&&informou&&relato.clara&&quer(desejo)&&
   !temPrioridade&&p&&!p.material&&p.acao!=='esclarecer'&&!pendencias.size&&rodadas<2&&
   !pedidos.some(r=>r.material||r.acao==='corrigir'||r.acao==='rever')&&
   (tempo()<90000||m.n>=6)
  if(p&&(m.primeiroLivre===m.n||!forcarConsulta&&!consultarAgora)){
   const {autor,acao,para,alvo}=p
   m.vinculo={alvo,movimento:({corrigir:'corrigir',rever:'rever',ceder:'ceder',sustentar:'sustentar',esclarecer:'perguntar'})[acao]||'propor'}
   if(acao==='esclarecer'&&areas.includes(para)&&troca<2&&tempo()>76000&&m.n<=17){
    await esclarecer(p);continue
   }
   let rito=acao==='corrigir'?'correcao':ceder(acao)||acao==='sustentar'?'revisao':'debate'
   if(autor===portaVoz&&!informou&&rito==='debate')rito='informe'
   await falar(autor,rito,para)
   continue
  }
  // Consultar é distinto de encerrar. Um novo argumento invalida todos os votos.
  if(rodadas>=3||tentativas>=4||limite&&consultaFeita)break
  const clara=relato.clara&&relato.proposta&&relato.proximo
  if(!clara&&!p&&!consultaFeita&&m.n<5&&ultima.autor!=='produto'){
   await falar('produto','debate');continue
  }
  if(!clara&&(consultaFeita||tentativas)&&!p)break
  proxima=clara?relato.proposta:''
  tentativas++
  m.log('consulta',{turno:m.n+1,estado:'aberta',proposta:proxima,razao:forcarConsulta?'tempo':quer(desejo)?'chief':'fila sem novos argumentos'})
  await falar('chief','consulta')
 }
 if(!fechou){
  // Suspender substitui o aviso de que uma nova pergunta seria necessária.
  m.semVotacao=false
  m.finalizando=true;m.discussao=false;await m.microfone(false)
  for(const c of Object.values(m.canais))if(!c.fundo)c.resolver?.()
  m.log('impedimento',{turno:m.n,fila:[...m.fila],pendencias:[...pendencias.values()],motivo:'Sem unanimidade válida ou tempo para nova consulta. Retomar com a liderança.'})
  // Nenhuma concessão de fecho, nenhuma mão baixada pelo controlador.
  await falar('chief','impasse')
 }
}

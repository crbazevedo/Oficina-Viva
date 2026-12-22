// Uma avaliação pertence a um ouvinte e a um fragmento. O resto do áudio
// continua no buffer da própria conexão até a próxima confirmação.
const curta=(s,n=210)=>typeof s==='string'?s.trim().slice(0,n):''
const fontes=['documento','dados','web']
const inteiro=(x,padrao)=>Number.isFinite(x)?Math.max(0,Math.min(8000,Math.round(x))):padrao
const seguro=(acao='ouvir')=>({acao,fonte:'nenhuma',estado:'sem_consulta',resultados:[]})

export async function investigar(m,base,v,reescutar){
 const {autor,turno}=base
 const condicao=curta(v.condicao)
 const fonte=fontes.includes(v.fonte)?v.fonte:'nenhuma'
 const contas=Array.isArray(v.contas)?v.contas.slice(0,4).map(s=>curta(s,90)).filter(s=>s&&/^[0-9 +*/().,-]+$/.test(s)):[]
 const pergunta=curta(v.pergunta)||curta(contas.join(' | '),260)
 const proposta={...base,pergunta,condicao,fonte,trecho:curta(v.trecho,300),contas}
 m.impressoes?.anexar(v,proposta)
 const log=(tipo,x)=>m.log(tipo,{autor,turno,fragmento:proposta.fragmento,pergunta,condicao,...x})
 const decidir=async(estado,ms,prazo,parciais=[],origem=fonte)=>{
  const inicio=m.agora()
  const entrada={...proposta,fonte:origem,estado,prazo_ms:prazo,decorrido_ms:ms,restante_ms:Math.max(0,prazo-ms),parciais}
  // Se o trabalho alcançou o fim da reprodução, reavalie com o que
  // acabou de ser dito. Não há acesso à legenda futura da voz.
  if(estado!=='inicio'&&base.orador!=='ceo'&&m.falaConcluida?.turno===turno&&
     (!m.causal||m.eventos.some(e=>e.tipo==='recebido'&&e.autor===autor&&e.turno===turno))){
   entrada.trecho=proposta.trecho.slice(0,130)+' · Texto Live não verificado: '+m.falaConcluida.texto.slice(-275)
  }
  if(estado!=='inicio'){delete entrada.impressao;delete entrada.anterior}
  const ultimo=()=>m.eventos?.findLast(x=>x.tipo==='fragmento'&&x.autor===autor&&x.turno===turno)
  const origemLeitura=ultimo()
  const resultado=await m.post('/investigar',{entrada})
  if(resultado.superada||m.n!=null&&m.n!==turno||origemLeitura!==ultimo()){
   log('escuta_superada',{estado})
   return seguro()
  }
  if(m.ausentes?.has(autor))return seguro()
  log('paralela',{estado,inicio,trecho:entrada.trecho,resultado})
  if(entrada.impressao)m.impressoes.registrar(entrada,resultado)
  return resultado
 }
 let tarefa,origem=fonte,prazo=0,baseMs=0,parou=false
 const op=(operacao,params={})=>m.post('/pesquisa',{op:operacao,autor,turno,tarefa,...params})
 const parar=async()=>{if(tarefa&&!parou){await op('cancelar');parou=true}}
 const andamento=(estado,rs=[])=>log('pesquisa',{estado,tarefa,fonte:origem,prazo_ms:prazo,
    decorrido_ms:Math.max(0,m.agora()-baseMs),total:rs.length,amostra:curta(rs.at(-1)?.texto,142)})
 try{
  const d=await decidir('inicio',0,inteiro(v.prazo_ms,4000))
  if(m.fluxo&&m.falaConcluida?.turno===turno&&d.acao==='consultar')return seguro()
  if(d.acao!=='consultar'||d.abstencao||d.origem!=='decisions'||!fontes.includes(d.fonte))return seguro(d.acao)
  prazo=d.prazo_ms;origem=d.fonte;baseMs=m.agora()
  let x=await op('iniciar',{decisao:d.id})
  tarefa=x.id
  andamento('iniciada')
  let vistos=0,limite=baseMs+prazo,proximo=baseMs+550,reavaliar=false,reouviu=false
  for(;;){
   if(m.erro)throw m.erro
   const agora=m.agora(),rs=x.resultados.slice(0,4)
   if(m.fluxo&&m.falaConcluida?.turno===turno&&!rs.length){
    await parar();andamento('cancelada');return {...seguro(),estado:'cancelada',fonte:origem}
   }
   const final=x.estado==='completa',expirou=x.estado==='prazo'||agora>=limite
   if(x.estado==='falha'||x.estado==='cancelada'){
    andamento(x.estado,rs)
    return {...seguro(),estado:x.estado,fonte:origem}
   }
   if(final||expirou||reavaliar||rs.length>vistos||agora>=proximo){
    reavaliar=false
    const estado=expirou?'prazo':final?'completa':rs.length?'parcial':'em_curso'
    if(rs.length>vistos&&!final)andamento('parcial',rs)
    vistos=rs.length
    if(expirou)await parar()
    const r=await decidir(estado,agora-baseMs,limite-baseMs,rs.map(e=>e.ref+' · '+e.texto),origem)
    if(!expirou&&!final&&r.acao==='esperar'&&r.prazo_ms>0){
     limite=Math.min(limite,agora+r.prazo_ms)
     proximo=m.agora()+950
     // Ao esperar uma busca longa, a própria sessão pode ouvir o que
     // veio depois. O novo áudio não renova o prazo nem cria outra tarefa.
     if(reescutar&&!reouviu&&limite-m.agora()>=2400&&m.falaConcluida?.turno!==turno){
      const novo=await reescutar({tarefa,acao:'esperar',fonte:origem,estado:'em_curso',resultados:[]})
      if(novo===null){
       await parar();andamento('cancelada',rs)
       return {...seguro(),estado:'cancelada'}
      }
      if(novo){
       proposta.fragmento=novo.fragmento
       proposta.trecho=curta(novo.trecho,300)||proposta.trecho
       reavaliar=true;reouviu=true
      }
     }
    }else{
     if(!final)await parar()
     const aceito=['aproveitar','sinalizar'].includes(r.acao)&&rs.length>0
     const fim=expirou?'prazo':aceito?'aproveitada':final?'concluida':'cancelada'
     andamento(fim,rs)
     // Uma espera decidida depois da conclusão não é uma recusa de leitura.
     // Relembrar fontes locais não valida o conteúdo nem gera uma intervenção.
     const lembrar=final&&!expirou&&['dados','documento'].includes(origem)&&r.origem==='decisions'&&
       !r.abstencao&&r.escolha==='esperar'&&r.acao==='ouvir'&&r.motivo==='sem_espera_disponivel'
     return {acao:r.acao,estado:fim,fonte:origem,tarefa,resultados:aceito||lembrar?rs:[]}
    }
   }
   x=await op('ler',{desde:vistos,espera:reavaliar?0:Math.min(420,Math.max(0,limite-m.agora()))})
  }
 }catch(e){
  await parar().catch(()=>{})
  if(m.erro)throw m.erro
  andamento('falha')
  return {...seguro(),estado:'falha'}
 }
}

// O recibo de transporte pode viajar durante o silêncio final. Não dá
// concessão de fala. Qualquer sinal posterior exige confirmar o restante.
export function caudaSilenciosa(voz,agora,ultimoSom){
 if(!voz?.voz||!voz.estavel||voz.aviso||voz.fim!=null||voz.inicio==null||
    ultimoSom==null||ultimoSom<voz.inicio||agora-ultimoSom<145)return false
 const falta=voz.previsaoMs-(agora-voz.inicio)
 return falta>0&&falta<=300
}
export function acompanharVoz(m,canal,ouvintes,turno,rito,medir){
 const marcos=m.impressoes?[3100,8800,16400,25400]:m.continua?[3200,15100,28500]:m.agil?[3200,10000,18800]:m.fluxo?[2600,18200]:[4400,12200,24200,38200]
 let encerrado=false,erro
 const orador=canal.autor
 const fila=[...m.fila],ordem=m.eventos.filter(e=>e.tipo==='vez').map(e=>e.autor)
 const trilhas=ouvintes.map(c=>({c,fragmento:0,marco:0,pendente:null}))
 const ativo=()=>{
  const voz=canal.pedido
  return !encerrado&&!erro&&!voz?.corte&&voz?.voz&&voz.inicio!=null&&voz.fim==null&&medir()>.001
 }
 const analisar=async t=>{
  const {c}=t,autor=c.autor,mao=fila.includes(autor)
  const estado=valor=>c.log('escuta',{turno,fragmento:t.fragmento,estado:valor,mao})
  const ctx={turno,orador,rito,mao,fila,ordem,segundos:0}
  const confirmar=async()=>{
   m.cota?.parciais.add(autor)
   t.fragmento++
   t.ultimo=m.agora()
   ctx.segundos=Math.min(720,Math.max(0,Math.floor((m.minutos*60000-t.ultimo)/1000)))
   t.item=await c.commit(turno,orador,medir(),true)
   t.confirmado=m.agora()
   estado(mao?'reconsiderando':'avaliando')
  }
  await confirmar()
  const base={autor,turno,fragmento:t.fragmento,orador,mao,fila,objetivo:m.objetivo,papel:m.prioridades[autor]}
  await c.acompanhar(turno,ctx,(v,continuar)=>investigar(m,base,v,async espera=>{
   if(m.cota&&!m.cota.opcional())return
   if(!continuar||!ativo()||m.agora()-t.ultimo<1200||t.fragmento>=marcos.length)return
   let leitura
   try{leitura=await continuar(espera,confirmar)}
   catch(e){erro=e;return null}
   return leitura?{fragmento:t.fragmento,trecho:leitura.trecho}:null
  }))
  estado('pronto')
 }
 const tick=()=>{
  if(!ativo()||m.impressoes?.atual?.corte)return
  const voz=canal.pedido
  const par=m.parAberto
  // A estimativa só limita a janela de computação. A evidência é o
  // fragmento já entregue a este ouvinte e a leitura vinculada a ele.
  const falta=voz.previsaoMs-(m.agora()-voz.inicio)
  if(m.causal&&m.privada&&voz.estavel&&!voz.aviso&&!m.reservaVoz&&!m.pressionado&&
     !m.mic&&m.ultimaReserva!==turno&&falta>=500&&falta<=5900&&
     ['abertura','debate','informe','correcao','revisao'].includes(rito)){
   const prioridade=m.impressoes?.atual?.vez?.autor||fila[0]
   for(const t of trilhas){
    const c=t.c
    if(!t.item||c.autor==='chief'||prioridade&&c.autor!==prioridade||t.pendente||c.fundo||c.pedido||
       c.pendente?.consulta?.estado!=='sem_consulta')continue
    const ult=m.eventos.findLast(e=>e.tipo==='ferramenta'&&e.operacao==='acompanhar'&&e.autor===c.autor&&e.turno===turno)
    if(!ult?.call||ult.call!==c.pendente.call||!['pedir','manter'].includes(ult.valor?.intencao))continue
    c.prepararVoz({turno,autor:orador,rito,resposta:voz.rid,fragmento:t.item,leitura:ult.call},
                  'debate',orador,ult.valor.intencao)
    if(m.reservaVoz)break
   }
  }
  if(m.fluxo&&rito==='consulta'&&!m.impressoes)return
  const gasto=m.eventos.filter(e=>e.tipo==='paralela'||e.tipo==='decisao'||e.tipo==='pressao'||e.tipo==='atencao'||e.tipo==='negociacao').length
  if(gasto+32>m.limiteAvaliacoes)return
  const direto=par&&['pergunta','explicacao'].includes(rito)&&(rito==='pergunta'?par.para:par.autor)
  const decorrido=m.agora()-canal.pedido.inicio
  // Previsão usada só para evitar uma nova leitura no fim da reprodução.
  // Nunca libera áudio ou antecipa o voto. O fim e a entrega seguem observados.
  if(m.agil&&canal.pedido.previsaoMs&&canal.pedido.previsaoMs-decorrido<2300)return
  // Evitar uma segunda leitura parcial se a avaliação final já está próxima.
  if(m.continua&&!m.impressoes&&voz.previsaoMs&&voz.previsaoMs-decorrido<10200&&
     !['pergunta','explicacao'].includes(rito)&&trilhas.every(t=>t.fragmento))return
  // Um pedido lento só ocupa a conexão de quem o fez.
  const peso=t=>t.c.autor===direto?-1:(m.impressoes?.ativos?.(turno).some(p=>p.autor===t.c.autor)||fila.includes(t.c.autor)?0:t.c.autor==='chief'?2:1)
  for(const t of [...trilhas].sort((x,y)=>peso(x)-peso(y))){
   // O destinatário precisa do primeiro fragmento para responder.
   const prioridade=!t.fragmento&&(direto===t.c.autor||m.cota&&t.c.autor!=='chief'&&
     !direto&&rito!=='consulta'&&m.cota.ocupacao()+m.cota.parciais.size<19)
   if(m.cota&&!m.cota.opcional()&&!(prioridade&&m.cota.voz()))continue
   if(m.impressoes&&rito==='consulta'&&(t.fragmento||voz.previsaoMs-decorrido<13000))continue
   if(m.impressoes&&t.fragmento&&voz.previsaoMs-decorrido<10000&&!m.impressoes.emDisputa(turno))continue
   if(m.cota&&t.fragmento&&(t.c.autor==='chief'||m.cota.ocupacao()>=16))continue
   if(t.c.isolado||t.c.fundo||t.pendente||t.fragmento>=marcos.length||decorrido<marcos[t.marco]||m.agora()-t.ultimo<1200)continue
   while(marcos[t.marco]<=decorrido)t.marco++
   t.pendente=analisar(t).catch(e=>{if(e.canalIsolado!==t.c.autor||!t.c.isolado)erro??=e}).finally(()=>{t.pendente=null})
  }
 }
 const timer=setInterval(tick,100)
 return {
  prontoParaCauda:()=>!!(m.causal&&trilhas.length&&trilhas.every(t=>!t.c.fundo&&!t.pendente&&
     t.item&&m.agora()-t.confirmado>=650)),
  parar(){encerrado=true;m.impressoes?.encerrar(turno);clearInterval(timer)},
  canais(){return Object.fromEntries(trilhas.map(t=>[t.c.autor,Promise.resolve(t.pendente).then(()=>{if(erro)throw erro})]))},
  async concluir(){this.parar();await Promise.all(trilhas.map(t=>t.pendente));if(erro)throw erro}
 }
}

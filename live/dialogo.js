// As decisões semânticas pertencem a quem ouviu. Só circulam som, papel e destinatário.
export async function conduzir(m,portaVoz){
 const pessoas=Object.keys(m.canais),vezes=new Map(),abertas=new Map(),manifestados=new Set()
 let id=0,ultimo,mod,informou=!portaVoz
 const inicio=m.agora(),limite=inicio+m.minutos*60000
 const corrigiram=new Set()
 const tempo=()=>limite-m.agora()
 const fila=lista=>{m.fila=lista;m.log('fila',{fila:[...lista]})}
 const curto=x=>typeof x==='string'?x.trim().slice(0,480):''
 async function consultar(a,k,estado,para){
  try{return await m.canais[a].coordenar(k,m.n,estado,para)}
  catch(e){
   if(m.erro||m.canais[a].pedido)throw e
   m.log('incidente',{sessao:m.canais[a].id,autor:a,turno:m.n,operacao:k,texto:e.message})
   if(k==='preparar')return m.canais[a].coordenar(k,m.n,estado,para)
   return {}
  }
 }
 async function falar(a,rito,para='orador'){
  fila(m.fila.filter(x=>x!==a))
  if(a!=='ceo')await consultar(a,'preparar',rito,para)
  else m.emVoz=true
  await m.transmitir(a,rito)
  if(a==='ceo'){await m.microfone(false);m.mic=null;m.emVoz=false}
  ultimo=a;manifestados.add(a)
  if(a===portaVoz&&['explicacao','informe','debate'].includes(rito))informou=true
  vezes.set(a,(vezes.get(a)||0)+1)
  if(rito!=='fecho'){
   const v=await consultar('chief','moderar')
   mod=v.acao
   if(curto(v.resumo)&&curto(v.proximo))m.log('sintese',{sessao:m.canais.chief.id,autor:'chief',turno:m.n,acao:mod,resumo:curto(v.resumo),proximo:curto(v.proximo)})
  }
  return m.n
 }
 async function ouvir(reservados=[]){
  const respostas=await Promise.all(pessoas.filter(a=>a!==ultimo&&!reservados.includes(a)).map(async autor=>{
   const v=await consultar(autor,'reagir')
   const duvida=['falta_dado','incerto'].includes(v.entendimento)
   const acao=duvida?'esclarecer':['esclarecer','corrigir','pedir','ouvir','retirar','manter','reformular'].includes(v.acao)?v.acao:'ouvir'
   const para=pessoas.includes(v.para)&&v.para!==autor?v.para:ultimo
   const r={sessao:m.canais[autor].id,autor,acao,para,turno:m.n,motivo:curto(v.motivo)}
   m.log('revisao',r)
   return r
  }))
  const ativos=respostas.filter(r=>!['ouvir','retirar'].includes(r.acao))
  const ordem=r=>(r.acao==='esclarecer'&&r.para!=='ceo'&&!abertas.has(r.autor)?-20:r.acao==='corrigir'?-10:0)+(vezes.get(r.autor)||0)*2-(m.fila.includes(r.autor)?1:0)
  ativos.sort((a,b)=>ordem(a)-ordem(b))
  fila(ativos.map(x=>x.autor))
  return ativos
 }
 async function esclarecer(r){
  const {autor,para}=r
  const d={id:'d'+(++id),estado:'aberta',autor,para,origem:m.n,pergunta:null,explicacao:null,confirmacao:null,motivo:r.motivo}
  abertas.set(autor,d.id)
  m.log('duvida',d)
  d.pergunta=await falar(autor,'pergunta',para)
  await ouvir([para])
  d.explicacao=await falar(para,'explicacao',autor)
  await ouvir([autor])
  d.confirmacao=await falar(autor,'confirmacao',para)
  const v=await consultar(autor,'resolucao')
  d.estado=v.estado==='esclarecida'?'esclarecida':'pendente'
  d.motivo=curto(v.motivo)||'Confirmação inconclusiva. Retomar com o responsável.'
  m.log('duvida',d)
 }
 const adiadas=new Set()
 m.discussao=true
 await falar('produto','abertura')
 while(m.n<=14){
  const pedidos=await ouvir()
  if(m.n<14&&tempo()>50000&&m.mic&&m.pressionado){await falar('ceo','debate');continue}
  const q=pedidos.find(r=>r.acao==='esclarecer'&&r.para!=='ceo'&&!abertas.has(r.autor))
  if(q&&id<3&&tempo()>94000&&m.n<=11){await esclarecer(q);continue}
  for(const r of pedidos.filter(r=>r.acao==='esclarecer')){
   if(adiadas.has(r.autor))continue
   adiadas.add(r.autor)
   m.log('duvida',{id:'d'+(++id),estado:'pendente',autor:r.autor,para:r.para,origem:m.n,pergunta:null,explicacao:null,confirmacao:null,motivo:r.motivo})
  }
  // Um contraponto factual tem prioridade sobre o fecho. Uma extensão de até 60 s, dentro do teto.
  const correcoes=pedidos.filter(r=>r.acao==='corrigir')
  const c=correcoes.find(r=>!corrigiram.has(r.autor))
  const margem=Math.min(inicio+720000,limite+60000)-m.agora()
  if(c&&m.n<14&&margem>=46000){
   corrigiram.add(c.autor)
   if(tempo()<46000)m.log('estado',{texto:'Tempo adicional para conferir uma correção.'})
   await falar(c.autor,'correcao',c.para)
   continue
  }
  if(m.n>=14)break
  if(!informou&&tempo()>41000){await falar(portaVoz,'informe');continue}
  if(tempo()<46000)break
  const novo=pedidos.find(r=>!['corrigir','esclarecer'].includes(r.acao)&&!manifestados.has(r.autor)&&r.autor!=='chief')
  if(!novo&&mod==='encerrar')break
  if(!novo&&mod==='intervir'&&ultimo!=='chief'&&(vezes.get('chief')||0)<2){await falar('chief','debate');continue}
  const proximo=novo||pedidos.find(r=>r.autor!=='chief'&&!['corrigir','esclarecer'].includes(r.acao)&&(vezes.get(r.autor)||0)<4)
  if(!proximo)break
  await falar(proximo.autor,'debate',proximo.para)
 }
 // Pendências locais não revogam as demais contribuições nem autorizam decisões.
 m.finalizando=true;m.discussao=false;await m.microfone(false)
 await falar('chief','fecho')
 fila([])
}
